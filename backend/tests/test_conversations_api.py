import asyncio
import json

import asyncpg
import pytest
from fastapi.testclient import TestClient
from pydantic_ai.models.test import TestModel

from app.agent.agents import get_socratic_agent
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
        if event.get_project("type") == "text-delta":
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
        part.get_project("type") == "text" and reply_text in part.get_project("text", "")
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
