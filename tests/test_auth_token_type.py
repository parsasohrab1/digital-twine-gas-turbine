"""Security tests: access vs refresh token handling (no full app import)."""

import os

import pytest
from flask import Flask, jsonify

# Ensure JWT key before importing auth
os.environ.setdefault("JWT_SECRET_KEY", "test-secret-key-for-testing-only-32chars")
os.environ["TESTING"] = "true"

from backend.core.auth import generate_token, decode_token, require_auth


def test_generate_token_sets_type():
    access = generate_token(1, "u", "admin", "access")
    refresh = generate_token(1, "u", "admin", "refresh")
    assert decode_token(access)["type"] == "access"
    assert decode_token(refresh)["type"] == "refresh"


@pytest.fixture
def minimal_auth_client():
    app = Flask(__name__)

    @app.route("/secure")
    @require_auth
    def secure():
        return jsonify({"ok": True}), 200

    return app.test_client()


def test_require_auth_rejects_refresh_token(minimal_auth_client):
    refresh = generate_token(1, "u", "admin", "refresh")
    resp = minimal_auth_client.get(
        "/secure",
        headers={"Authorization": f"Bearer {refresh}"},
    )
    assert resp.status_code == 401
    body = resp.get_json()
    assert body.get("code") == "INVALID_TOKEN_TYPE"


def test_require_auth_accepts_access_token(minimal_auth_client):
    access = generate_token(1, "u", "admin", "access")
    resp = minimal_auth_client.get(
        "/secure",
        headers={"Authorization": f"Bearer {access}"},
    )
    assert resp.status_code == 200
    assert resp.get_json()["ok"] is True
