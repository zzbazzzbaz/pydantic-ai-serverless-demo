from datetime import UTC, datetime
from uuid import UUID, uuid4

from fastapi.testclient import TestClient

from app.api.deps.common import get_current_user
from app.api.deps.services import get_project_service
from app.core.exceptions import NotFoundError
from app.infra.db.models import Project, User
from app.main import app


def _fake_user() -> User:
    return User(id=uuid4(), username="alice", password_hash="hashed", created_at=datetime.now(UTC))


class StubProjectService:
    async def list_projects(self, user_id: UUID):
        now = datetime.now(UTC)
        return [
            Project(
                id=uuid4(),
                user_id=user_id,
                name="TCP 实验项目",
                sandbox_id="sbx-123",
                created_at=now,
                updated_at=now,
            )
        ]

    async def get_project(self, user_id: UUID, project_id: UUID):
        raise NotFoundError(f"project {project_id} not found")


def test_projects_requires_auth() -> None:
    response = TestClient(app).get("/api/v1/projects")
    assert response.status_code == 401


def test_list_projects_returns_items() -> None:
    app.dependency_overrides[get_current_user] = _fake_user
    app.dependency_overrides[get_project_service] = StubProjectService
    try:
        response = TestClient(app).get("/api/v1/projects")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json()[0]["sandbox_id"] == "sbx-123"


def test_missing_project_returns_404() -> None:
    app.dependency_overrides[get_current_user] = _fake_user
    app.dependency_overrides[get_project_service] = StubProjectService
    try:
        response = TestClient(app).get(f"/api/v1/projects/{uuid4()}")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 404
