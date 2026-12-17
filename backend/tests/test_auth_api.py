from uuid import uuid4

from fastapi.testclient import TestClient


def test_register_login_and_me(client: TestClient) -> None:
    username = f"alice_{uuid4().hex[:8]}"

    reg = client.post(
        "/api/v1/auth/register",
        json={"username": username, "password": "secret123"},
    )
    assert reg.status_code == 201
    assert reg.json()["user"]["username"] == username

    dup = client.post(
        "/api/v1/auth/register",
        json={"username": username, "password": "secret123"},
    )
    assert dup.status_code == 409

    bad_login = client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": "wrong-password"},
    )
    assert bad_login.status_code == 401

    login = client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": "secret123"},
    )
    assert login.status_code == 200
    token = login.json()["access_token"]

    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["username"] == username


def test_me_requires_token(client: TestClient) -> None:
    resp = client.get("/api/v1/auth/me")
    assert resp.status_code == 401
