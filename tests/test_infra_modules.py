"""
Coverage tests for Kafka SSL configuration helpers and the audit logger.
All external effects are mocked; no real broker or database is touched.
"""

import sys
import os

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from unittest.mock import MagicMock, patch

import pytest


# ---------------------------------------------------------------------------
# kafka_ssl
# ---------------------------------------------------------------------------


def test_ssl_disabled_by_default(monkeypatch):
    from backend.core.kafka_ssl import get_kafka_ssl_context

    monkeypatch.delenv("KAFKA_SSL_ENABLED", raising=False)
    assert get_kafka_ssl_context() is None


def test_ssl_enabled_without_cert_falls_back(monkeypatch, tmp_path):
    from backend.core.kafka_ssl import get_kafka_ssl_context

    monkeypatch.setenv("KAFKA_SSL_ENABLED", "true")
    monkeypatch.setenv("KAFKA_CERT_DIR", str(tmp_path))  # empty dir, no ca-cert.pem
    assert get_kafka_ssl_context() is None


def test_ssl_enabled_with_valid_cert(monkeypatch, tmp_path):
    import ssl as _ssl
    from backend.core.kafka_ssl import get_kafka_ssl_context

    # Generate a real self-signed certificate with openssl if available
    cert_path = tmp_path / "ca-cert.pem"
    import subprocess

    try:
        subprocess.run(
            [
                "openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
                "-keyout", str(tmp_path / "key.pem"), "-out", str(cert_path),
                "-days", "1", "-subj", "/CN=test",
            ],
            check=True, capture_output=True, timeout=30,
        )
    except (FileNotFoundError, subprocess.SubprocessError):
        pytest.skip("openssl not available for cert generation")

    monkeypatch.setenv("KAFKA_SSL_ENABLED", "true")
    monkeypatch.setenv("KAFKA_CERT_DIR", str(tmp_path))
    ctx = get_kafka_ssl_context()
    assert isinstance(ctx, _ssl.SSLContext)


def test_ssl_config_disabled(monkeypatch):
    from backend.core.kafka_ssl import get_kafka_ssl_config

    monkeypatch.delenv("KAFKA_SSL_ENABLED", raising=False)
    config = get_kafka_ssl_config()
    assert config == {}


# ---------------------------------------------------------------------------
# AuditLogger
# ---------------------------------------------------------------------------


@pytest.fixture
def audit_logger():
    from backend.core.audit_logger import AuditLogger

    return AuditLogger()


def _patch_conn(logger_instance):
    conn = MagicMock()
    cursor = MagicMock()
    ctx = MagicMock()
    ctx.__enter__.return_value = cursor
    ctx.__exit__.return_value = False
    conn.cursor.return_value = ctx
    p = patch.object(logger_instance, "_get_connection", return_value=conn)
    return p, cursor, conn


def test_log_data_change_success(audit_logger):
    p, cursor, _ = _patch_conn(audit_logger)
    with p:
        assert audit_logger.log_data_change(
            record_id="rec-1", field_name="Pressure_In",
            original_value=3.4, corrected_value=3.5,
            algorithm_id="WLS", service_name="dvr-consumer", reason="outlier",
        ) is True
        cursor.execute.assert_called_once()


def test_log_data_change_db_failure(audit_logger):
    with patch.object(audit_logger, "_get_connection", side_effect=Exception("db")):
        assert audit_logger.log_data_change(
            "rec-1", "Pressure_In", 3.4, 3.5, "WLS", "dvr-consumer"
        ) is False


def test_log_control_action_success(audit_logger):
    p, cursor, _ = _patch_conn(audit_logger)
    with p:
        ok = audit_logger.log_control_action(
            action_id="a-1", action_type="RTO_EXECUTION", user_id=1,
            username="engineer", parameter="load_factor",
            old_value=0.5, new_value=0.6, status="executed",
            reason="optimization",
        )
        assert ok is True
        cursor.execute.assert_called_once()


def test_log_control_action_failure(audit_logger):
    with patch.object(audit_logger, "_get_connection", side_effect=Exception("db")):
        ok = audit_logger.log_control_action(
            action_id="a-1", action_type="RTO_EXECUTION", user_id=1,
            username="engineer", parameter="load_factor",
            old_value=0.5, new_value=0.6, status="executed",
        )
        assert ok is False
