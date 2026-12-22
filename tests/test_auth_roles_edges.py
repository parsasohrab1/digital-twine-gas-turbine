"""
Behavioral edge tests for backend.core.auth decorators and token handling.
Asserts the real access-control decisions: 401 for missing/expired tokens,
403 for insufficient roles/permissions, 200 for authorized calls.
"""
import jwt as pyjwt
import pytest
from flask import g, jsonify

from backend.core import auth as auth_mod
from backend.core.auth import (
    generate_token,
    get_token_from_request,
    require_auth,
    require_permissions,
    require_roles,
)


@pytest.fixture()
def secured_app(app):
    """Register throwaway endpoints exercising every guard branch."""

    @app.route("/whoami")
    @require_auth
    def whoami():
        return jsonify({"user": g.user})

    @app.route("/roles-only")
    @require_auth
    @require_roles("admin", "engineer")
    def roles_only():
        return jsonify({"ok": True})

    @app.route("/any-role-zone")
    @require_auth
    @require_roles("operator")
    def any_role_zone():
        return jsonify({"ok": True})

    @app.route("/perms")
    @require_auth
    @require_permissions("control", "write")
    def perms():
        return jsonify({"ok": True})

    @app.route("/engineer-zone")
    @require_auth
    @require_roles("engineer")
    def engineer_zone():
        return jsonify({"ok": True})

    return app


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


# ------------------------------------------------------------ token parsing

def test_token_missing_header_returns_none(app):
    with app.test_request_context("/"):
        assert get_token_from_request() is None


def test_token_non_bearer_scheme_returns_none(app):
    with app.test_request_context("/", headers={"Authorization": "Basic dXNlcjpwYXNz"}):
        assert get_token_from_request() is None


def test_token_malformed_header_returns_none(app):
    with app.test_request_context("/", headers={"Authorization": "BearerNoSpace"}):
        assert get_token_from_request() is None


def test_short_jwt_secret_is_rejected_at_construction():
    # the module-level guard must refuse weak secrets (fail-closed config)
    code = (
        "import os; os.environ.pop('JWT_SECRET_KEY', None);"
        "os.environ['JWT_SECRET_KEY'] = 'short';"
        "import backend.core.auth"
    )
    import subprocess, sys
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert r.returncode != 0
    assert "JWT_SECRET_KEY" in (r.stderr + r.stdout)


# ------------------------------------------------------------ require_auth

def test_require_auth_accepts_valid_token(secured_app):
    token = generate_token(7, "alice", "engineer")
    r = secured_app.test_client().get("/whoami", headers=_auth(token))
    assert r.status_code == 200
    assert r.get_json()["user"]["username"] == "alice"
    assert r.get_json()["user"]["role"] == "engineer"


def test_require_auth_rejects_missing_token(secured_app):
    r = secured_app.test_client().get("/whoami")
    assert r.status_code == 401


def test_require_auth_rejects_garbage_token(secured_app):
    r = secured_app.test_client().get("/whoami", headers=_auth("not-a-jwt"))
    assert r.status_code == 401
    assert r.get_json()["error"] == "Invalid or expired token"


def test_require_auth_rejects_expired_token(secured_app):
    expired = pyjwt.encode(
        {"sub": "7", "username": "alice", "role": "engineer",
         "type": "access", "exp": 1_000_000},
        auth_mod.JWT_SECRET_KEY,
        algorithm=auth_mod.JWT_ALGORITHM,
    )
    r = secured_app.test_client().get("/whoami", headers=_auth(expired))
    assert r.status_code == 401


# ------------------------------------------------------------ require_roles

def test_require_roles_without_authentication_is_401(secured_app):
    r = secured_app.test_client().get("/roles-only")
    assert r.status_code == 401
    assert r.get_json()["code"] == "AUTH_REQUIRED"


def test_require_roles_rejects_role_below_required_hierarchy(secured_app):
    token = generate_token(1, "mallory", "operator")
    # operator hierarchy (2) is below the required max (engineer=3)
    r = secured_app.test_client().get("/roles-only", headers=_auth(token))
    assert r.status_code == 403
    assert r.get_json()["code"] == "INSUFFICIENT_PERMISSIONS"
    assert r.get_json()["current"] == "operator"


def test_require_roles_rejects_unknown_role(secured_app):
    token = generate_token(9, "mallory", "superuser")  # not in ROLE_HIERARCHY
    r = secured_app.test_client().get("/roles-only", headers=_auth(token))
    assert r.status_code == 403
    assert r.get_json()["code"] == "INVALID_ROLE"


def test_require_roles_uses_max_required_hierarchy_even_for_engineer(secured_app):
    # the guard demands the HIGHEST hierarchy in the allowed set (admin=4),
    # so an engineer (3) is rejected on an admin/engineer route
    token = generate_token(2, "bob", "engineer")
    r = secured_app.test_client().get("/roles-only", headers=_auth(token))
    assert r.status_code == 403
    assert r.get_json()["code"] == "INSUFFICIENT_PERMISSIONS"


def test_require_roles_allows_operator_on_operator_route(secured_app):
    token = generate_token(8, "op", "operator")
    r = secured_app.test_client().get("/any-role-zone", headers=_auth(token))
    assert r.status_code == 200


def test_require_roles_allows_admin(secured_app):
    token = generate_token(3, "root", "admin")
    r = secured_app.test_client().get("/roles-only", headers=_auth(token))
    assert r.status_code == 200


def test_require_roles_chain_after_auth_allows_engineer(secured_app):
    token = generate_token(4, "eng", "engineer")
    r = secured_app.test_client().get("/engineer-zone", headers=_auth(token))
    assert r.status_code == 200


# ------------------------------------------------------------ require_permissions

def test_require_permissions_without_user_is_401(secured_app):
    r = secured_app.test_client().get("/perms")
    assert r.status_code == 401
    assert r.get_json()["code"] == "AUTH_REQUIRED"


def test_require_permissions_rejects_role_without_control(secured_app):
    token = generate_token(5, "op", "operator")  # operator lacks "control"
    r = secured_app.test_client().get("/perms", headers=_auth(token))
    assert r.status_code == 403
    body = r.get_json()
    assert body["code"] == "MISSING_PERMISSIONS"
    assert "control" in body.get("missing", [])


def test_require_permissions_allows_admin(secured_app):
    token = generate_token(6, "adm", "admin")
    r = secured_app.test_client().get("/perms", headers=_auth(token))
    assert r.status_code == 200
