from uuid import uuid4

from fastapi.testclient import TestClient


def test_project_crud_and_isolation(client: TestClient, auth_headers: dict[str, str]) -> None:
    create = client.post("/api/v1/projects", json={"name": "计算机网络实验"}, headers=auth_headers)
    assert create.status_code == 201
    project_id = create.json()["id"]
    assert create.json()["sandbox_id"] is None

    listing = client.get("/api/v1/projects", headers=auth_headers)
    assert listing.status_code == 200
    assert any(item["id"] == project_id for item in listing.json())

    detail = client.get(f"/api/v1/projects/{project_id}", headers=auth_headers)
    assert detail.status_code == 200
    assert detail.json()["name"] == "计算机网络实验"

    other_reg = client.post(
        "/api/v1/auth/register",
        json={"username": f"other_{uuid4().hex[:8]}", "password": "password123"},
    )
    other_headers = {"Authorization": f"Bearer {other_reg.json()['access_token']}"}
    assert client.get(f"/api/v1/projects/{project_id}", headers=other_headers).status_code == 404

    deleted = client.delete(f"/api/v1/projects/{project_id}", headers=auth_headers)
    assert deleted.status_code == 204
    assert client.get(f"/api/v1/projects/{project_id}", headers=auth_headers).status_code == 404
