import asyncio
import os
from collections.abc import Iterator
from pathlib import Path
from urllib.parse import urlparse, urlunparse
from uuid import uuid4

import asyncpg
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from app.agent.agents import get_socratic_agent
from app.agent.common import get_chat_model, get_e2b_client, get_e2b_sandbox
from app.core.config import ENV_FILE, get_settings
from app.infra.db.session import get_session_factory
from app.main import app

BACKEND_DIR = Path(__file__).resolve().parents[1]
TEST_DB_NAME = "socratic_demo_test"


def _read_test_admin_url() -> str:
    if url := os.getenv("TEST_DATABASE_URL"):
        return url
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if stripped.startswith("TEST_DATABASE_URL="):
                return stripped.split("=", 1)[1].strip()
    raise RuntimeError("TEST_DATABASE_URL is required to run PostgreSQL integration tests")


def _build_test_db_url(admin_url: str) -> str:
    parsed = urlparse(admin_url)
    return urlunparse(parsed._replace(path=f"/{TEST_DB_NAME}"))


async def _recreate_test_database(admin_url: str) -> None:
    conn = await asyncpg.connect(admin_url)
    try:
        await conn.execute(f"DROP DATABASE IF EXISTS {TEST_DB_NAME} WITH (FORCE)")
        await conn.execute(f"CREATE DATABASE {TEST_DB_NAME}")
    finally:
        await conn.close()


async def _drop_test_database(admin_url: str) -> None:
    conn = await asyncpg.connect(admin_url)
    try:
        await conn.execute(f"DROP DATABASE IF EXISTS {TEST_DB_NAME} WITH (FORCE)")
    finally:
        await conn.close()


def _clear_app_caches() -> None:
    get_settings.cache_clear()
    get_session_factory.cache_clear()
    get_chat_model.cache_clear()
    get_e2b_client.cache_clear()
    get_e2b_sandbox.cache_clear()
    get_socratic_agent.cache_clear()


@pytest.fixture(scope="session", autouse=True)
def test_database() -> Iterator[str]:
    admin_url = _read_test_admin_url()
    test_db_url = _build_test_db_url(admin_url)
    asyncio.run(_recreate_test_database(admin_url))

    mp = pytest.MonkeyPatch()
    mp.setenv("DATABASE_URL", test_db_url)
    mp.setenv("JWT_SECRET_KEY", "test-jwt-secret-key-for-pytest-only")
    mp.setenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
    mp.setenv("DEEPSEEK_API_KEY", "test-deepseek-key")
    mp.setenv("DEEPSEEK_MODEL_ID", "deepseek-chat")
    mp.setenv("LOGFIRE_TOKEN", "test-logfire-token")
    mp.setenv("LOGFIRE_SEND_TO_LOGFIRE", "false")
    mp.setenv("E2B_API_KEY", "test-e2b-api-key")
    mp.setenv("E2B_API_URL", "https://api.cn-beijing.sandbox.aliyuncs.com")
    mp.setenv("E2B_DOMAIN", "cn-beijing.sandbox.aliyuncs.com")
    _clear_app_caches()

    alembic_cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    command.upgrade(alembic_cfg, "head")

    try:
        yield test_db_url
    finally:
        _clear_app_caches()
        mp.undo()
        asyncio.run(_drop_test_database(admin_url))


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def auth_headers(client: TestClient) -> dict[str, str]:
    username = f"user_{uuid4().hex[:8]}"
    resp = client.post(
        "/api/v1/auth/register",
        json={"username": username, "password": "password123"},
    )
    assert resp.status_code == 201
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}
