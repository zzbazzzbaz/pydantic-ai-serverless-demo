from datetime import UTC, datetime
from uuid import UUID, uuid4

from fastapi.testclient import TestClient

from app.api.deps.common import get_current_user
from app.api.deps.services import get_conversation_service
from app.core.exceptions import NotFoundError
from app.infra.db.models import User
from app.main import app


def _fake_user() -> User:
    return User(id=uuid4(), username="alice", password_hash="hashed", created_at=datetime.now(UTC))


class MissingConversationService:
    async def get_conversation(self, user_id: UUID, project_id: UUID, conversation_id: str):
        raise NotFoundError(f"conversation {conversation_id} not found")


def test_missing_conversation_returns_404() -> None:
    app.dependency_overrides[get_current_user] = _fake_user
    app.dependency_overrides[get_conversation_service] = MissingConversationService
    try:
        response = TestClient(app).get(f"/api/v1/projects/{uuid4()}/conversations/conv-missing")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 404
