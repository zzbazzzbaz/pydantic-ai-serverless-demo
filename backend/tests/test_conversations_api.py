import asyncio
import json
from collections.abc import AsyncIterator, MutableMapping
from typing import Any

import asyncpg
import pytest
from fastapi.testclient import TestClient
from pydantic_ai.messages import ModelMessage, ToolReturnPart
from pydantic_ai.models.function import AgentInfo, DeltaToolCall, DeltaToolCalls, FunctionModel
from pydantic_ai.models.test import TestModel

from app.agent.agents import get_socratic_agent
from app.main import app
from app.services.conversations import ConversationService


def _extract_streamed_text(sse_body: str) -> str:
    chunks: list[str] = []
    for line in sse_body.splitlines():
        if not line.startswith("data: "):
            continue
        payload = line.removeprefix("data: ").strip()
        if payload == "[DONE]":
            continue
        event = json.loads(payload)
        if event.get("type") == "text-delta":
            chunks.append(event["delta"])
    return "".join(chunks)


def _create_project(client: TestClient, headers: dict[str, str], name: str = "测试项目") -> str:
    resp = client.post("/api/v1/projects", json={"name": name}, headers=headers)
    assert resp.status_code == 201
    return resp.json()["id"]


def test_conversation_crud(client: TestClient, auth_headers: dict[str, str]) -> None:
    project_id = _create_project(client, auth_headers)

    created = client.post(
        f"/api/v1/projects/{project_id}/conversations",
        json={"title": "三次握手讨论"},
        headers=auth_headers,
    )
    assert created.status_code == 201
    conv_id = created.json()["id"]
    assert created.json()["title"] == "三次握手讨论"

    listing = client.get(f"/api/v1/projects/{project_id}/conversations", headers=auth_headers)
    assert listing.status_code == 200
    assert [item["id"] for item in listing.json()] == [conv_id]

    detail = client.get(
        f"/api/v1/projects/{project_id}/conversations/{conv_id}", headers=auth_headers
    )
    assert detail.status_code == 200
    assert detail.json()["ui_messages"] == []

    deleted = client.delete(
        f"/api/v1/projects/{project_id}/conversations/{conv_id}", headers=auth_headers
    )
    assert deleted.status_code == 204

    missing = client.get(
        f"/api/v1/projects/{project_id}/conversations/{conv_id}", headers=auth_headers
    )
    assert missing.status_code == 404


def test_streaming_chat_persists_and_replays_history(
    client: TestClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    async def _no_sandbox(*_args: object, **_kwargs: object) -> None:
        return None

    monkeypatch.setattr(ConversationService, "_ensure_sandbox", _no_sandbox)

    project_id = _create_project(client, auth_headers, name="苏格拉底对话项目")
    conv_resp = client.post(
        f"/api/v1/projects/{project_id}/conversations",
        json={"title": "TCP 握手"},
        headers=auth_headers,
    )
    assert conv_resp.status_code == 201
    conv_id = conv_resp.json()["id"]

    reply_text = "如果只有两次握手，客户端发出的延迟连接请求到达服务端会发生什么？"
    with get_socratic_agent().override(
        model=TestModel(call_tools=[], custom_output_text=reply_text)
    ):
        chat_resp = client.post(
            f"/api/v1/projects/{project_id}/conversations/{conv_id}/chat",
            json={
                "id": conv_id,
                "trigger": "submit-message",
                "messages": [
                    {
                        "id": "msg-1",
                        "role": "user",
                        "parts": [{"type": "text", "text": "TCP 为什么需要三次握手？"}],
                    }
                ],
            },
            headers=auth_headers,
        )

    assert chat_resp.status_code == 200
    assert "text/event-stream" in chat_resp.headers["content-type"]
    assert _extract_streamed_text(chat_resp.text) == reply_text

    detail = client.get(
        f"/api/v1/projects/{project_id}/conversations/{conv_id}", headers=auth_headers
    )
    assert detail.status_code == 200
    ui_messages = detail.json()["ui_messages"]
    assert [msg["role"] for msg in ui_messages] == ["user", "assistant"]
    assert any(
        part.get("type") == "text" and reply_text in part.get("text", "")
        for part in ui_messages[1]["parts"]
    )


async def test_streaming_chat_rejects_concurrent_run_with_409(
    client: TestClient, auth_headers: dict[str, str], test_database: str
) -> None:
    project_id = _create_project(client, auth_headers, name="并发锁项目")
    conv_resp = client.post(
        f"/api/v1/projects/{project_id}/conversations",
        json={"title": "并发测试"},
        headers=auth_headers,
    )
    assert conv_resp.status_code == 201
    conv_id = conv_resp.json()["id"]

    conn = await asyncpg.connect(test_database)
    try:
        async with conn.transaction():
            locked = await conn.fetchval("SELECT pg_try_advisory_xact_lock(hashtext($1))", conv_id)
            assert locked is True
            resp = await asyncio.to_thread(
                client.post,
                f"/api/v1/projects/{project_id}/conversations/{conv_id}/chat",
                json={
                    "id": conv_id,
                    "trigger": "submit-message",
                    "messages": [
                        {
                            "id": "msg-1",
                            "role": "user",
                            "parts": [{"type": "text", "text": "并发消息"}],
                        }
                    ],
                },
                headers=auth_headers,
            )
            assert resp.status_code == 409
    finally:
        await conn.close()


def test_deferred_quiz_tool_suspend_reload_and_resume(
    client: TestClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    async def _no_sandbox(*_args: object, **_kwargs: object) -> None:
        return None

    monkeypatch.setattr(ConversationService, "_ensure_sandbox", _no_sandbox)

    project_id = _create_project(client, auth_headers, name="HITL 出题项目")
    conv_resp = client.post(
        f"/api/v1/projects/{project_id}/conversations",
        json={"title": "三次握手测验"},
        headers=auth_headers,
    )
    assert conv_resp.status_code == 201
    conv_id = conv_resp.json()["id"]

    async def fake_quiz_stream(
        messages: list[ModelMessage], _info: AgentInfo
    ) -> AsyncIterator[str | DeltaToolCalls]:
        for msg in messages:
            for part in msg.parts:
                if isinstance(part, ToolReturnPart) and part.tool_name == "ask_understanding_quiz":
                    yield f"答对了！你的选择是：{part.content}"
                    return
        yield "来做一道小题检验一下："
        yield {
            0: DeltaToolCall(
                name="ask_understanding_quiz",
                json_args=json.dumps(
                    {
                        "question": "TCP 三次握手为什么需要第三次？",
                        "options": ["A. 防止旧连接请求失效", "B. 加密传输数据"],
                        "hint": "想想迟到的 SYN 包到达服务端会发生什么",
                    },
                    ensure_ascii=False,
                ),
                tool_call_id="call_quiz_1",
            )
        }

    with get_socratic_agent().override(model=FunctionModel(stream_function=fake_quiz_stream)):
        turn1 = client.post(
            f"/api/v1/projects/{project_id}/conversations/{conv_id}/chat",
            json={
                "id": conv_id,
                "trigger": "submit-message",
                "messages": [
                    {
                        "id": "msg-1",
                        "role": "user",
                        "parts": [{"type": "text", "text": "出题考考我"}],
                    }
                ],
            },
            headers=auth_headers,
        )
        assert turn1.status_code == 200
        assert "来做一道小题检验一下：" in _extract_streamed_text(turn1.text)

        # Simulate page refresh: deferred quiz card must be preserved
        detail1 = client.get(
            f"/api/v1/projects/{project_id}/conversations/{conv_id}", headers=auth_headers
        )
        assert detail1.status_code == 200
        ui_messages = detail1.json()["ui_messages"]
        quiz_parts = [
            p for p in ui_messages[-1]["parts"] if p.get("type") == "tool-ask_understanding_quiz"
        ]
        assert len(quiz_parts) == 1
        assert quiz_parts[0]["state"] == "approval-requested"
        assert quiz_parts[0]["toolCallId"] == "call_quiz_1"

        # Simulate frontend chat.addToolOutput(...) submitting user's selected answer
        quiz_parts[0]["state"] = "output-available"
        quiz_parts[0]["output"] = {"selected": "A. 防止旧连接请求失效"}

        turn2 = client.post(
            f"/api/v1/projects/{project_id}/conversations/{conv_id}/chat",
            json={
                "id": conv_id,
                "trigger": "submit-message",
                "messages": ui_messages,
            },
            headers=auth_headers,
        )
        assert turn2.status_code == 200
        resumed_text = _extract_streamed_text(turn2.text)
        assert "答对了！" in resumed_text
        assert "A. 防止旧连接请求失效" in resumed_text

    # Verify final persisted history after resume
    detail2 = client.get(
        f"/api/v1/projects/{project_id}/conversations/{conv_id}", headers=auth_headers
    )
    assert detail2.status_code == 200
    final_messages = detail2.json()["ui_messages"]
    assert [m["role"] for m in final_messages] == ["user", "assistant", "assistant"]
    quiz_part_final = next(
        p for p in final_messages[1]["parts"] if p.get("type") == "tool-ask_understanding_quiz"
    )
    assert quiz_part_final["state"] == "output-available"
    assert quiz_part_final["output"] == {"selected": "A. 防止旧连接请求失效"}


async def test_step_persistence_records_runs_and_snapshots(
    client: TestClient,
    auth_headers: dict[str, str],
    test_database: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _no_sandbox(*_args: object, **_kwargs: object) -> None:
        return None

    monkeypatch.setattr(ConversationService, "_ensure_sandbox", _no_sandbox)

    project_id = _create_project(client, auth_headers, name="步骤持久化项目")
    conv_resp = client.post(
        f"/api/v1/projects/{project_id}/conversations",
        json={"title": "步骤快照测试"},
        headers=auth_headers,
    )
    assert conv_resp.status_code == 201
    conv_id = conv_resp.json()["id"]

    with get_socratic_agent().override(
        model=TestModel(call_tools=[], custom_output_text="请先说说 SYN 报文的作用。")
    ):
        resp = await asyncio.to_thread(
            client.post,
            f"/api/v1/projects/{project_id}/conversations/{conv_id}/chat",
            json={
                "id": conv_id,
                "trigger": "submit-message",
                "messages": [
                    {
                        "id": "msg-1",
                        "role": "user",
                        "parts": [{"type": "text", "text": "什么是 SYN 报文？"}],
                    }
                ],
            },
            headers=auth_headers,
        )
    assert resp.status_code == 200

    conn = await asyncpg.connect(test_database)
    try:
        runs = await conn.fetch(
            "SELECT run_id, agent_name FROM step_persistence_runs WHERE agent_name = $1",
            "socratic_tutor",
        )
        assert len(runs) >= 1
        snapshots = await conn.fetch(
            "SELECT run_id FROM step_persistence_snapshots WHERE run_id = $1",
            runs[-1]["run_id"],
        )
        assert len(snapshots) >= 1
    finally:
        await conn.close()


async def test_disconnect_cancellation_saves_partial_and_allows_resume(
    client: TestClient,
    auth_headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _no_sandbox(*_args: object, **_kwargs: object) -> None:
        return None

    monkeypatch.setattr(ConversationService, "_ensure_sandbox", _no_sandbox)

    project_id = _create_project(client, auth_headers, name="断连取消项目")
    conv_resp = client.post(
        f"/api/v1/projects/{project_id}/conversations",
        json={"title": "中途打断测试"},
        headers=auth_headers,
    )
    assert conv_resp.status_code == 201
    conv_id = conv_resp.json()["id"]

    partial_text = "第一段半截回答"
    first_chunk_sent = asyncio.Event()
    disconnect_event = asyncio.Event()

    async def slow_stream(_messages: list[ModelMessage], _info: AgentInfo) -> AsyncIterator[str]:
        yield partial_text
        await asyncio.sleep(10)
        yield "不应该被生成出来的尾巴"

    body_bytes = json.dumps(
        {
            "id": conv_id,
            "trigger": "submit-message",
            "messages": [
                {
                    "id": "msg-1",
                    "role": "user",
                    "parts": [{"type": "text", "text": "讲讲拥塞控制"}],
                }
            ],
        }
    ).encode("utf-8")

    request_sent = False

    async def receive() -> dict[str, object]:
        nonlocal request_sent
        if not request_sent:
            request_sent = True
            return {"type": "http.request", "body": body_bytes, "more_body": False}
        await disconnect_event.wait()
        return {"type": "http.disconnect"}

    received_chunks: list[bytes] = []

    async def send(message: MutableMapping[str, Any]) -> None:
        if message["type"] == "http.response.body":
            chunk = message.get("body", b"")
            if isinstance(chunk, bytes) and chunk:
                received_chunks.append(chunk)
                if partial_text in b"".join(received_chunks).decode("utf-8", errors="ignore"):
                    first_chunk_sent.set()
                    disconnect_event.set()

    scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.3"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": f"/api/v1/projects/{project_id}/conversations/{conv_id}/chat",
        "raw_path": f"/api/v1/projects/{project_id}/conversations/{conv_id}/chat".encode(),
        "query_string": b"",
        "headers": [
            (b"content-type", b"application/json"),
            (b"authorization", auth_headers["Authorization"].encode("utf-8")),
        ],
        "client": ("127.0.0.1", 12345),
        "server": ("testserver", 80),
    }

    with get_socratic_agent().override(model=FunctionModel(stream_function=slow_stream)):
        await asyncio.wait_for(app(scope, receive, send), timeout=5.0)

    assert first_chunk_sent.is_set()

    # Partial assistant text must be persisted via on_cancel
    detail = client.get(
        f"/api/v1/projects/{project_id}/conversations/{conv_id}", headers=auth_headers
    )
    assert detail.status_code == 200
    ui_messages = detail.json()["ui_messages"]
    assert [m["role"] for m in ui_messages] == ["user", "assistant"]
    assert any(
        part.get("type") == "text" and partial_text in part.get("text", "")
        for part in ui_messages[1]["parts"]
    )

    # Conversation lock must be released and subsequent turn must resume cleanly
    resumed_reply = "好的，我们接着上一轮继续讨论慢启动。"
    with get_socratic_agent().override(
        model=TestModel(call_tools=[], custom_output_text=resumed_reply)
    ):
        next_turn = client.post(
            f"/api/v1/projects/{project_id}/conversations/{conv_id}/chat",
            json={
                "id": conv_id,
                "trigger": "submit-message",
                "messages": [
                    *ui_messages,
                    {
                        "id": "msg-2",
                        "role": "user",
                        "parts": [{"type": "text", "text": "继续讲慢启动"}],
                    },
                ],
            },
            headers=auth_headers,
        )
    assert next_turn.status_code == 200
    assert _extract_streamed_text(next_turn.text) == resumed_reply
