import asyncio

import logfire
from fastapi import APIRouter

router = APIRouter()


@router.get("/healthz")
async def healthz() -> dict[str, str]:
    return {"status": "ok"}


# 供阿里云 FC 3.0 PreFreeze 生命周期回调调用：在容器 CPU 冻结前刷出 Logfire 缓冲队列中的 Span。
# 迁移到常驻服务器部署时不会被调用，无需修改。
@router.post("/pre-freeze")
async def pre_freeze() -> dict[str, str]:
    await asyncio.to_thread(logfire.force_flush)
    return {"status": "ok"}
