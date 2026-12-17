from datetime import UTC, datetime
from uuid import uuid4

from fastapi.testclient import TestClient

from app.api.deps.services import get_auth_service
from app.core.exceptions import ConflictError, UnauthorizedError
from app.infra.db.models import User
from app.main import app


class StubAuthService:
    async def register(self, username: str, password: str):
        if username == "taken":
            raise ConflictError("username taken already exists")
        user = User(
            id=uuid4(),
            username=username,
            password_hash="hashed",
            created_at=datetime.now(UTC),
        )
        return "jwt-token", user

    async def login(self, username: str, password: str):
        raise UnauthorizedError("invalid username or password")


def test_register_returns_201() -> None:
    app.dependency_overrides[get_auth_service] = StubAuthService
    try:
        response = TestClient(app).post(
            "/api/v1/auth/register", json={"username": "alice", "password": "secret123"}
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 201
    body = response.json()
    assert body["access_token"] == "jwt-token"
    assert body["user"]["username"] == "alice"


def test_register_duplicate_returns_409() -> None:
    app.dependency_overrides[get_auth_service] = StubAuthService
    try:
        response = TestClient(app).post(
            "/api/v1/auth/register", json={"username": "taken", "password": "secret123"}
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 409


def test_login_invalid_returns_401() -> None:
    app.dependency_overrides[get_auth_service] = StubAuthService
    try:
        response = TestClient(app).post(
            "/api/v1/auth/login", json={"username": "alice", "password": "wrong123"}
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 401
