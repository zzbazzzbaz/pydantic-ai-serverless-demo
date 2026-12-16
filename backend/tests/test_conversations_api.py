from uuid import UUID, uuid4

from fastapi.testclient import TestClient

from app.api.deps import get_conversation_service
from app.main import app
from app.services.exceptions import NotFoundError


class MissingConversationService:
    async def get_conversation(self, conversation_id: UUID):
        raise NotFoundError(f"conversation {conversation_id} not found")


def test_missing_conversation_returns_404() -> None:
    app.dependency_overrides[get_conversation_service] = MissingConversationService
    try:
        response = TestClient(app).get(f"/api/conversations/{uuid4()}")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 404
