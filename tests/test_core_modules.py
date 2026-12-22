"""
Unit tests for backend core modules (session manager, user manager,
validators, rate limiter). All database access is mocked.
"""

import sys
import os

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from datetime import datetime, timedelta
from unittest.mock import patch, MagicMock

import pytest

from backend.core.session_manager import SessionManager
from backend.core.user_manager import UserManager
from backend.core.validators import Validator, ValidationError
from backend.core import rate_limiter


# ---------------------------------------------------------------------------
# SessionManager
# ---------------------------------------------------------------------------


def _mock_db_conn(dict_cursor=False):
    conn = MagicMock()
    cursor = MagicMock()
    conn.cursor.return_value = cursor
    return conn, cursor


@pytest.fixture
def session_manager():
    return SessionManager()


def test_session_manager_hash_is_deterministic(session_manager):
    assert session_manager._hash_token("abc") == session_manager._hash_token("abc")
    assert session_manager._hash_token("abc") != session_manager._hash_token("abd")


def test_create_session_success(session_manager):
    conn, cursor = _mock_db_conn()
    with patch("backend.core.session_manager.get_db_connection", return_value=conn):
        assert session_manager.create_session(1, "token", datetime.utcnow()) is True
        cursor.execute.assert_called_once()


def test_create_session_db_failure_returns_false(session_manager):
    with patch(
        "backend.core.session_manager.get_db_connection", side_effect=Exception("db down")
    ):
        assert session_manager.create_session(1, "token", datetime.utcnow()) is False


def test_is_token_valid_active_session(session_manager):
    conn, cursor = _mock_db_conn(dict_cursor=True)
    cursor.fetchone.return_value = {"expires_at": datetime.utcnow() + timedelta(hours=1)}
    with patch("backend.core.session_manager.get_db_connection", return_value=conn):
        assert session_manager.is_token_valid("tok") is True


def test_is_token_valid_expired(session_manager):
    conn, cursor = _mock_db_conn(dict_cursor=True)
    cursor.fetchone.return_value = {"expires_at": datetime.utcnow() - timedelta(hours=1)}
    with patch("backend.core.session_manager.get_db_connection", return_value=conn):
        assert session_manager.is_token_valid("tok") is False


def test_is_token_valid_unknown_token(session_manager):
    conn, cursor = _mock_db_conn(dict_cursor=True)
    cursor.fetchone.return_value = None
    with patch("backend.core.session_manager.get_db_connection", return_value=conn):
        assert session_manager.is_token_valid("tok") is False


def test_is_token_valid_db_error(session_manager):
    with patch(
        "backend.core.session_manager.get_db_connection", side_effect=Exception("boom")
    ):
        assert session_manager.is_token_valid("tok") is False


def test_revoke_token_success_and_missing(session_manager):
    conn, cursor = _mock_db_conn()
    cursor.rowcount = 1
    with patch("backend.core.session_manager.get_db_connection", return_value=conn):
        assert session_manager.revoke_token("tok") is True
    cursor.rowcount = 0
    with patch("backend.core.session_manager.get_db_connection", return_value=conn):
        assert session_manager.revoke_token("tok") is False


def test_revoke_all_user_sessions(session_manager):
    conn, cursor = _mock_db_conn()
    cursor.rowcount = 3
    with patch("backend.core.session_manager.get_db_connection", return_value=conn):
        assert session_manager.revoke_all_user_sessions(7) is True


def test_cleanup_expired_sessions_returns_count(session_manager):
    conn, cursor = _mock_db_conn()
    cursor.rowcount = 5
    with patch("backend.core.session_manager.get_db_connection", return_value=conn):
        assert session_manager.cleanup_expired_sessions() == 5


def test_cleanup_expired_sessions_error_returns_zero(session_manager):
    with patch(
        "backend.core.session_manager.get_db_connection", side_effect=Exception("x")
    ):
        assert session_manager.cleanup_expired_sessions() == 0


def test_get_user_active_sessions(session_manager):
    conn, cursor = _mock_db_conn(dict_cursor=True)
    cursor.fetchall.return_value = [{"id": 1}]
    with patch("backend.core.session_manager.get_db_connection", return_value=conn):
        assert session_manager.get_user_active_sessions(1) == [{"id": 1}]


def test_get_user_active_sessions_error(session_manager):
    with patch(
        "backend.core.session_manager.get_db_connection", side_effect=Exception("x")
    ):
        assert session_manager.get_user_active_sessions(1) == []


# ---------------------------------------------------------------------------
# UserManager
# ---------------------------------------------------------------------------


@pytest.fixture
def user_manager():
    return UserManager()


def _patch_um(user_manager, cursor):
    conn = MagicMock()
    ctx = MagicMock()
    ctx.__enter__.return_value = cursor
    ctx.__exit__.return_value = False
    conn.cursor.return_value = ctx
    p = patch.object(user_manager, "_get_connection", return_value=conn)
    return p


def test_authenticate_user_success(user_manager):
    from backend.core.auth import hash_password

    cursor = MagicMock()
    cursor.fetchone.return_value = {
        "id": 1,
        "username": "u",
        "email": "u@x.com",
        "password_hash": hash_password("Secret1!"),
        "role": "admin",
        "is_active": 1,
    }
    with _patch_um(user_manager, cursor):
        user = user_manager.authenticate_user("u", "Secret1!")
        assert user is not None
        assert "password_hash" not in user


def test_authenticate_user_not_found(user_manager):
    cursor = MagicMock()
    cursor.fetchone.return_value = None
    with _patch_um(user_manager, cursor):
        assert user_manager.authenticate_user("ghost", "pw") is None


def test_authenticate_user_inactive(user_manager):
    cursor = MagicMock()
    cursor.fetchone.return_value = {
        "id": 1, "username": "u", "password_hash": "h", "is_active": 0,
    }
    with _patch_um(user_manager, cursor):
        assert user_manager.authenticate_user("u", "pw") is None


def test_authenticate_user_wrong_password(user_manager):
    from backend.core.auth import hash_password

    cursor = MagicMock()
    cursor.fetchone.return_value = {
        "id": 1, "username": "u", "password_hash": hash_password("Right1!"), "is_active": 1,
    }
    with _patch_um(user_manager, cursor):
        assert user_manager.authenticate_user("u", "Wrong1!") is None


def test_authenticate_user_db_error(user_manager):
    with patch.object(
        user_manager, "_get_connection", side_effect=Exception("db")
    ):
        assert user_manager.authenticate_user("u", "pw") is None


def test_get_user_by_id(user_manager):
    cursor = MagicMock()
    cursor.fetchone.return_value = {"id": 1, "username": "u"}
    with _patch_um(user_manager, cursor):
        assert user_manager.get_user_by_id(1)["id"] == 1


def test_get_user_by_id_error(user_manager):
    with patch.object(user_manager, "_get_connection", side_effect=Exception("db")):
        assert user_manager.get_user_by_id(1) is None


def test_get_user_by_email_and_username(user_manager):
    cursor = MagicMock()
    cursor.fetchone.return_value = {"id": 2}
    with _patch_um(user_manager, cursor):
        assert user_manager.get_user_by_email("a@b.c")["id"] == 2
        assert user_manager.get_user_by_username("bob")["id"] == 2


def test_create_user_success(user_manager):
    cursor = MagicMock()
    cursor.lastrowid = 42
    with _patch_um(user_manager, cursor):
        assert user_manager.create_user("u", "u@x.com", "Password1!") == 42


def test_create_user_duplicate(user_manager):
    import pymysql

    cursor = MagicMock()
    cursor.execute.side_effect = pymysql.IntegrityError("dup")
    with _patch_um(user_manager, cursor):
        assert user_manager.create_user("u", "u@x.com", "Password1!") is None


def test_update_user_role(user_manager):
    cursor = MagicMock()
    cursor.rowcount = 1
    with _patch_um(user_manager, cursor):
        assert user_manager.update_user_role(1, "admin") is True


def test_list_users(user_manager):
    cursor = MagicMock()
    cursor.fetchall.return_value = [{"id": 1}, {"id": 2}]
    with _patch_um(user_manager, cursor):
        assert len(user_manager.list_users()) == 2


def test_deactivate_user(user_manager):
    cursor = MagicMock()
    cursor.rowcount = 1
    with _patch_um(user_manager, cursor):
        assert user_manager.deactivate_user(1) is True


# ---------------------------------------------------------------------------
# Validators
# ---------------------------------------------------------------------------


def test_validate_email_valid_and_invalid():
    assert Validator.validate_email("user@example.com") == "user@example.com"
    with pytest.raises(ValidationError):
        Validator.validate_email("not-an-email")


def test_validate_username_rules():
    assert Validator.validate_username("engineer_1") == "engineer_1"
    with pytest.raises(ValidationError):
        Validator.validate_username("x")  # too short
    with pytest.raises(ValidationError):
        Validator.validate_username("bad name!")


def test_validate_password_policy():
    assert Validator.validate_password("GoodPass1") == "GoodPass1"
    with pytest.raises(ValidationError):
        Validator.validate_password("short1A")  # < 8
    with pytest.raises(ValidationError):
        Validator.validate_password("nouppercase1")
    with pytest.raises(ValidationError):
        Validator.validate_password("NOLOWERCASE1")
    with pytest.raises(ValidationError):
        Validator.validate_password("NoDigitsHere")


def test_validate_number_and_integer():
    assert Validator.validate_number(5.0, min_value=0, max_value=10) == 5.0
    with pytest.raises(ValidationError):
        Validator.validate_number("abc")
    with pytest.raises(ValidationError):
        Validator.validate_number(11, min_value=0, max_value=10)
    assert Validator.validate_integer(3, min_value=0) == 3
    assert Validator.validate_integer(3.5) == 3  # int() coercion
    with pytest.raises(ValidationError):
        Validator.validate_integer("abc")


def test_validate_enum_and_boolean():
    assert Validator.validate_enum("admin", ["admin", "viewer"]) == "admin"
    with pytest.raises(ValidationError):
        Validator.validate_enum("root", ["admin", "viewer"])
    assert Validator.validate_boolean(True) is True
    assert Validator.validate_boolean("true") is True
    assert Validator.validate_boolean("0") is False
    with pytest.raises(ValidationError):
        Validator.validate_boolean("maybe")


def test_validate_string_rules():
    assert Validator.validate_string("hello", min_length=2) == "hello"
    with pytest.raises(ValidationError):
        Validator.validate_string("", min_length=1)


# ---------------------------------------------------------------------------
# Rate limiter helpers
# ---------------------------------------------------------------------------


def test_rate_limiter_window_allows_burst():
    limiter = rate_limiter.RateLimiter()
    for _ in range(5):
        limited, _ = limiter.is_rate_limited("ip1", max_requests=5, window_seconds=60)
        assert limited is False
    limited, retry_after = limiter.is_rate_limited("ip1", max_requests=5, window_seconds=60)
    assert limited is True
    assert retry_after > 0


def test_rate_limiter_independent_clients():
    limiter = rate_limiter.RateLimiter()
    assert limiter.is_rate_limited("a", 1, 60)[0] is False
    assert limiter.is_rate_limited("b", 1, 60)[0] is False
    assert limiter.is_rate_limited("a", 1, 60)[0] is True
