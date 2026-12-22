"""
Behavioral edge tests for auth_routes user management and the shared
prediction error mapper.
"""
import pytest

from backend.api.routes.prediction_routes import handle_prediction_errors
from backend.core.auth import generate_token


@pytest.fixture()
def admin_headers():
    token = generate_token(1, "root", "admin")
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def viewer_headers():
    token = generate_token(2, "watcher", "viewer")
    return {"Authorization": f"Bearer {token}"}


# ------------------------------------------------------------ prediction error mapping

def test_connection_error_maps_to_503(app):
    with app.app_context():
        resp, code = handle_prediction_errors(ConnectionError("db down"), "ep")
    assert code == 503
    assert "Service error" in resp.get_json()["error"]


def test_runtime_error_maps_to_503(app):
    with app.app_context():
        _, code = handle_prediction_errors(RuntimeError("model missing"), "ep")
    assert code == 503


def test_value_error_maps_to_400(app):
    with app.app_context():
        resp, code = handle_prediction_errors(ValueError("bad shape"), "ep")
    assert code == 400
    assert "Invalid data for prediction" in resp.get_json()["error"]


def test_key_error_maps_to_400(app):
    with app.app_context():
        _, code = handle_prediction_errors(KeyError("feature"), "ep")
    assert code == 400


def test_unexpected_error_maps_to_500(app):
    with app.app_context():
        _, code = handle_prediction_errors(Exception("boom"), "ep")
    assert code == 500


# ------------------------------------------------------------ admin user management

def test_register_rejects_invalid_role(app, client, admin_headers):
    r = client.post(
        "/api/auth/register",
        json={"username": "newuser", "email": "u1@x.io", "password": "Str0ngPass",
              "role": "superuser"},
        headers=admin_headers,
    )
    assert r.status_code == 400
    # the request schema validates the role enum before the route's own check
    assert r.get_json()["error"] == "Validation failed"


def test_register_reports_failure_when_user_manager_returns_none(
    app, client, admin_headers, monkeypatch
):
    from backend.api.routes import auth_routes

    class FakeUM:
        def create_user(self, *a, **k):
            return None

    monkeypatch.setattr(auth_routes, "user_manager", FakeUM())
    r = client.post(
        "/api/auth/register",
        json={"username": "newuser", "email": "u2@x.io", "password": "Str0ngPass",
              "role": "viewer"},
        headers=admin_headers,
    )
    assert r.status_code == 400
    assert "User creation failed" in r.get_json()["error"]


def test_register_rejects_short_username_via_schema(app, client, admin_headers):
    r = client.post(
        "/api/auth/register",
        json={"username": "u1", "email": "u3@x.io", "password": "Str0ngPass",
              "role": "viewer"},
        headers=admin_headers,
    )
    assert r.status_code == 400
    assert r.get_json()["error"] == "Validation failed"
    assert "username" in r.get_json()["details"]


def test_register_forbidden_for_non_admin(app, client, viewer_headers):
    r = client.post(
        "/api/auth/register",
        json={"username": "newuser", "email": "u4@x.io", "password": "Str0ngPass",
              "role": "viewer"},
        headers=viewer_headers,
    )
    assert r.status_code == 403
    assert "Admin access required" in r.get_json()["error"]


def test_me_without_token_is_401(app, client):
    r = client.get("/api/auth/me")
    assert r.status_code == 401


def test_me_with_unknown_user_is_404(app, client, monkeypatch):
    from backend.api.routes import auth_routes

    token = generate_token(999, "ghost", "viewer")

    class FakeUM:
        def get_user_by_id(self, uid):
            return None

    monkeypatch.setattr(auth_routes, "user_manager", FakeUM())
    r = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 404
    assert "User not found" in r.get_json()["error"]


def test_role_update_rejects_missing_role_via_schema(app, client, admin_headers):
    r = client.put("/api/auth/users/2/role", json={}, headers=admin_headers)
    assert r.status_code == 400
    assert r.get_json()["error"] == "Validation failed"


def test_role_update_rejects_invalid_new_role_via_schema(app, client, admin_headers):
    r = client.put(
        "/api/auth/users/2/role", json={"role": "wizard"}, headers=admin_headers
    )
    assert r.status_code == 400
    assert r.get_json()["error"] == "Validation failed"


def test_role_update_reports_failure_when_store_rejects(
    app, client, admin_headers, monkeypatch
):
    from backend.api.routes import auth_routes

    class FakeUM:
        def update_user_role(self, uid, role):
            return False

    monkeypatch.setattr(auth_routes, "user_manager", FakeUM())
    r = client.put(
        "/api/auth/users/2/role", json={"role": "viewer"}, headers=admin_headers
    )
    assert r.status_code == 500
    assert "Failed to update user role" in r.get_json()["error"]


def test_role_update_forbidden_for_non_admin(app, client, viewer_headers):
    r = client.put(
        "/api/auth/users/2/role", json={"role": "viewer"}, headers=viewer_headers
    )
    assert r.status_code == 403


def test_refresh_with_stale_token_is_401(app, client):
    from backend.core.rate_limiter import rate_limiter

    rate_limiter.requests.clear()  # the refresh endpoint is rate limited 5/min
    r = client.post("/api/auth/refresh", json={"refresh_token": "stale-token"})
    assert r.status_code == 401
    assert "Invalid or expired refresh token" in r.get_json()["error"]


def test_logout_without_token_is_401(app, client):
    r = client.post("/api/auth/logout")
    assert r.status_code == 401
    # require_auth guards the route before its own header check
    assert r.get_json()["error"] == "Authentication required"
