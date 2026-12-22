"""
Tests for the session-management and password-recovery auth flows:
logout, token refresh, active sessions, revoke-all, forgot-password and
reset-password (including expired/used token rejection paths).
"""

import json
import sys
import os
from datetime import datetime, timedelta

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from unittest.mock import MagicMock, patch

import pymysql
import pytest

from backend.core.user_manager import UserManager
from backend.core.rate_limiter import rate_limiter


@pytest.fixture(autouse=True)
def _fresh_rate_limiter():
    """The auth limiter allows 5 req/min per IP; without clearing state the
    second test in this file would trip it (429) and fail for the wrong
    reason. The limiter itself still runs on every request."""
    rate_limiter.requests.clear()
    yield
    rate_limiter.requests.clear()


def _db_conn(fetchone=None, fetchall=None):
    conn = MagicMock()
    cursor = MagicMock()
    cursor.fetchone.return_value = fetchone
    cursor.fetchall.return_value = fetchall or []
    conn.cursor.return_value = cursor
    return conn, cursor


class TestLogoutAndSessions:
    def test_logout_revokes_token(self, client, auth_headers):
        import backend.api.routes.auth_routes as ar

        with patch.object(ar.session_manager, "revoke_token", return_value=True) as rv:
            resp = client.post("/api/auth/logout", headers=auth_headers())
        assert resp.status_code == 200
        assert resp.get_json()["message"] == "Logged out successfully"
        rv.assert_called_once()

    def test_logout_reports_already_logged_out(self, client, auth_headers):
        import backend.api.routes.auth_routes as ar

        with patch.object(ar.session_manager, "revoke_token", return_value=False):
            resp = client.post("/api/auth/logout", headers=auth_headers())
        assert resp.status_code == 200
        assert resp.get_json()["message"] == "Already logged out"

    def test_refresh_with_valid_refresh_token(self, client):
        from backend.core.auth import generate_token

        token = generate_token(1, "testuser", "admin", "refresh")
        import backend.api.routes.auth_routes as ar

        with patch.object(ar.session_manager, "create_session"):
            resp = client.post("/api/auth/refresh", json={"refresh_token": token})
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["token_type"] == "Bearer"
        assert data["access_token"]

    def test_refresh_with_access_token_is_rejected(self, client):
        from backend.core.auth import generate_token

        token = generate_token(1, "testuser", "admin", "access")
        resp = client.post("/api/auth/refresh", json={"refresh_token": token})
        assert resp.status_code == 401
        assert "Not a refresh token" in resp.get_json()["error"]

    def test_refresh_with_garbage_token_is_rejected(self, client):
        resp = client.post("/api/auth/refresh", json={"refresh_token": "not.a.jwt"})
        assert resp.status_code == 401

    def test_active_sessions_listing(self, client, auth_headers):
        import backend.api.routes.auth_routes as ar

        sessions = [{"device": "a"}, {"device": "b"}]
        with patch.object(ar.session_manager, "get_user_active_sessions", return_value=sessions):
            resp = client.get("/api/auth/sessions", headers=auth_headers())
        assert resp.status_code == 200
        assert resp.get_json()["count"] == 2

    def test_revoke_all_sessions(self, client, auth_headers):
        import backend.api.routes.auth_routes as ar

        with patch.object(ar.session_manager, "revoke_all_user_sessions", return_value=True) as ra:
            resp = client.post("/api/auth/sessions/revoke-all", headers=auth_headers())
        assert resp.status_code == 200
        ra.assert_called_once_with(1)

    def test_revoke_all_sessions_failure(self, client, auth_headers):
        import backend.api.routes.auth_routes as ar

        with patch.object(ar.session_manager, "revoke_all_user_sessions", return_value=False):
            resp = client.post("/api/auth/sessions/revoke-all", headers=auth_headers())
        assert resp.status_code == 500


class TestForgotPassword:
    def test_unknown_email_returns_generic_success(self, client):
        with patch.object(UserManager, "get_user_by_email", return_value=None):
            resp = client.post("/api/auth/forgot-password", json={"email": "nobody@x.io"})
        assert resp.status_code == 200
        assert "If email exists" in resp.get_json()["message"]

    def test_known_email_stores_token_and_sends_email(self, client):
        import backend.api.routes.auth_routes as ar

        user = {"id": 3, "username": "op1", "email": "op1@x.io"}
        conn, cursor = _db_conn()
        with patch.object(UserManager, "get_user_by_email", return_value=user), patch(
            "backend.api.routes.auth_routes.get_db_connection", return_value=conn
        ), patch.object(
            ar.email_service, "send_password_reset_email", return_value=True
        ) as send_mail:
            resp = client.post("/api/auth/forgot-password", json={"email": "op1@x.io"})
        assert resp.status_code == 200
        conn.commit.assert_called_once()
        # token stored: INSERT with (user_id, token_hash, expires_at)
        sql, params = cursor.execute.call_args.args
        assert params[0] == 3
        assert len(params[1]) == 64  # sha256 hex digest
        assert isinstance(params[2], datetime)
        send_mail.assert_called_once()
        assert send_mail.call_args.args[0] == "op1@x.io"

    def test_email_send_failure_still_generic_success(self, client):
        import backend.api.routes.auth_routes as ar

        user = {"id": 3, "username": "op1", "email": "op1@x.io"}
        conn, cursor = _db_conn()
        with patch.object(UserManager, "get_user_by_email", return_value=user), patch(
            "backend.api.routes.auth_routes.get_db_connection", return_value=conn
        ), patch.object(ar.email_service, "send_password_reset_email", return_value=False):
            resp = client.post("/api/auth/forgot-password", json={"email": "op1@x.io"})
        assert resp.status_code == 200  # never reveals whether the email exists

    def test_db_error_returns_500(self, client):
        with patch.object(UserManager, "get_user_by_email", return_value={"id": 1, "username": "u"}), patch(
            "backend.api.routes.auth_routes.get_db_connection",
            side_effect=RuntimeError("db down"),
        ):
            resp = client.post("/api/auth/forgot-password", json={"email": "u@x.io"})
        assert resp.status_code == 500


class TestResetPassword:
    def _post(self, client):
        return client.post(
            "/api/auth/reset-password",
            json={"token": "some-reset-token", "new_password": "NewPass123!"},
        )

    def test_invalid_token_rejected(self, client):
        conn, cursor = _db_conn(fetchone=None)
        with patch(
            "backend.api.routes.auth_routes.get_db_connection", return_value=conn
        ):
            resp = self._post(client)
        assert resp.status_code == 400
        assert "Invalid or expired" in resp.get_json()["error"]

    def test_expired_token_rejected(self, client):
        record = {"user_id": 3, "expires_at": datetime.utcnow() - timedelta(hours=2), "used": False}
        conn, cursor = _db_conn(fetchone=record)
        with patch(
            "backend.api.routes.auth_routes.get_db_connection", return_value=conn
        ):
            resp = self._post(client)
        assert resp.status_code == 400
        assert "expired" in resp.get_json()["error"]

    def test_already_used_token_rejected(self, client):
        record = {"user_id": 3, "expires_at": datetime.utcnow() + timedelta(hours=1), "used": True}
        conn, cursor = _db_conn(fetchone=record)
        with patch(
            "backend.api.routes.auth_routes.get_db_connection", return_value=conn
        ):
            resp = self._post(client)
        assert resp.status_code == 400
        assert "already been used" in resp.get_json()["error"]

    def test_valid_token_resets_password_and_revokes_sessions(self, client):
        import backend.api.routes.auth_routes as ar

        record = {"user_id": 3, "expires_at": datetime.utcnow() + timedelta(hours=1), "used": False}
        conn, cursor = _db_conn(fetchone=record)
        with patch(
            "backend.api.routes.auth_routes.get_db_connection", return_value=conn
        ), patch.object(ar.session_manager, "revoke_all_user_sessions") as revoke:
            resp = self._post(client)
        assert resp.status_code == 200
        assert conn.commit.call_count == 1
        # password UPDATE + token marked used
        executed_sql = [c.args[0] for c in cursor.execute.call_args_list]
        assert any("UPDATE users" in s for s in executed_sql)
        assert any("used = TRUE" in s for s in executed_sql)
        revoke.assert_called_once_with(3)

    def test_db_error_returns_500(self, client):
        with patch(
            "backend.api.routes.auth_routes.get_db_connection",
            side_effect=RuntimeError("db down"),
        ):
            resp = self._post(client)
        assert resp.status_code == 500
