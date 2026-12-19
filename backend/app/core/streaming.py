"""基于 detached-run 模式的 SSE 断连取消封装。

背景与解决的问题：
    Pydantic AI 的 `VercelAIAdapter.dispatch_request()` 将客户端断连（点击「停止」、
    关闭浏览器或网络中断）视为外部 `asyncio.CancelledError`，不会触发一等取消
    （`RunCancelled`）和 `on_cancel` 回调，导致该轮已生成的半截回复无法落库
    （详见 pydantic/pydantic-ai#12502）。

实现原理：
    将上游流（Agent 运行）放入独立的 `asyncio.Task`（producer）中，通过 `asyncio.Queue`
    向 HTTP 响应流（consumer）转发分片。当客户端断连打断 consumer 时，在 `finally` 中
    触发 `cancellation_token.cancel()`，并用 `anyio.CancelScope(shield=True)` 提供短暂
    宽限窗口等待 producer 执行完 `on_cancel` 落库，避免 Serverless（FC 3.0）提前释放
    数据库连接池或冻结实例；超时仍未退出时再强杀兜底。流结束或取消收尾时顺带触发
    `logfire.force_flush()`，确保 OTLP Span 在 FC 3.0 冻结 CPU 前完成上报。
"""

import asyncio
from collections.abc import AsyncIterable, AsyncIterator
from contextlib import suppress
from typing import Any

import anyio
import logfire
from fastapi import Response
from fastapi.responses import StreamingResponse
from pydantic_ai import CancellationToken

DEFAULT_CANCEL_GRACE_SECONDS = 3.0
LOGFIRE_FLUSH_TIMEOUT_MS = 2000
_STREAM_END = object()


async def _flush_logfire() -> None:
    with anyio.CancelScope(
        shield=True,
        deadline=anyio.current_time() + LOGFIRE_FLUSH_TIMEOUT_MS / 1000 + 0.5,
    ):
        with suppress(Exception):
            await asyncio.to_thread(logfire.force_flush, LOGFIRE_FLUSH_TIMEOUT_MS)


async def _detach_stream(
    stream: AsyncIterable[Any],
    cancellation_token: CancellationToken,
    grace_seconds: float,
) -> AsyncIterator[Any]:
    queue: asyncio.Queue[Any] = asyncio.Queue()

    async def producer() -> None:
        try:
            async for chunk in stream:
                await queue.put(chunk)
        finally:
            await queue.put(_STREAM_END)

    task = asyncio.create_task(producer())
    try:
        while True:
            item = await queue.get()
            if item is _STREAM_END:
                break
            yield item
    finally:
        if not task.done():
            cancellation_token.cancel()
            with anyio.CancelScope(
                shield=True,
                deadline=anyio.current_time() + grace_seconds,
            ):
                with suppress(asyncio.CancelledError):
                    await task
            if not task.done():
                task.cancel()
                with anyio.CancelScope(shield=True), suppress(asyncio.CancelledError):
                    await task
        await _flush_logfire()


def detach_streaming_response(
    response: Response,
    cancellation_token: CancellationToken,
    *,
    grace_seconds: float = DEFAULT_CANCEL_GRACE_SECONDS,
) -> Response:
    if not isinstance(response, StreamingResponse):
        return response
    return StreamingResponse(
        _detach_stream(response.body_iterator, cancellation_token, grace_seconds),
        status_code=response.status_code,
        headers=dict(response.headers),
        media_type=response.media_type,
        background=response.background,
    )
