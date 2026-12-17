from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.config import Settings

ENV_EXAMPLE = Path(__file__).resolve().parents[2] / ".env.example"


def test_health_ok(client: TestClient) -> None:
    resp = client.get("/healthz")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_pre_freeze_ok(client: TestClient) -> None:
    resp = client.post("/pre-freeze")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_settings_reject_missing_required_vars(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in (
        "DATABASE_URL",
        "JWT_SECRET_KEY",
        "DEEPSEEK_BASE_URL",
        "DEEPSEEK_API_KEY",
        "DEEPSEEK_MODEL_ID",
        "LOGFIRE_TOKEN",
        "E2B_API_KEY",
        "E2B_API_URL",
        "E2B_DOMAIN",
    ):
        monkeypatch.delenv(key, raising=False)
    with pytest.raises(ValidationError):
        Settings(_env_file=None)  # type: ignore[call-arg]


def test_settings_reject_empty_value(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)  # type: ignore[call-arg]


def test_env_example_matches_settings() -> None:
    keys = {
        line.split("=", 1)[0].strip().lower()
        for line in ENV_EXAMPLE.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.startswith("#")
    }
    backend_keys = {
        key for key in keys if not key.startswith("vite_") and key != "test_database_url"
    }
    assert backend_keys == set(Settings.model_fields)
