"""Authentication & single-owner isolation tests."""

from tests.conftest import OTHER_USER_ID, OWNER_ID, make_jwt


def test_unauthenticated_request_rejected(client):
    resp = client.get("/api/v1/overview")
    assert resp.status_code == 401


def test_expired_token_rejected(client):
    token = make_jwt(OWNER_ID, expired=True)
    resp = client.get("/api/v1/overview", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 401


def test_non_owner_user_rejected(client):
    token = make_jwt(OTHER_USER_ID)
    resp = client.get("/api/v1/overview", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 403


def test_owner_authenticated_access(client, owner_headers):
    resp = client.get("/api/v1/overview", headers=owner_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_productions"] == 0
