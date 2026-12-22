"""
Tests for core infrastructure modules (metrics, MLflow tracking, email,
Kafka SSL, audit logging, database access), the ONNX predictor and the
remaining RTO consumer paths (MySQL persistence, Digital Twin bootstrap,
Kafka main loop).
"""

import json
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from unittest.mock import MagicMock, patch

import numpy as np
import pytest


# ---------------------------------------------------------------------------
# backend/core/metrics.py
# ---------------------------------------------------------------------------


class TestMetrics:
    def test_all_record_helpers_increment_counters(self):
        from backend.core import metrics as m

        m.record_api_metrics("GET", "/x", 200, 0.5)
        m.record_kafka_consumption("topic", "group")
        m.record_kafka_production("topic")
        m.record_consumer_lag("topic", "group", 1.5)
        m.record_dvr_validation("rule_based", True)
        m.record_dvr_validation("rule_based", False)
        m.record_dvr_correction("wls_reconciliation")
        m.record_rtm_anomaly("isolation_forest")
        m.record_rtm_prediction_latency(0.25)
        m.record_rto_suggestion()
        m.record_rto_execution(True)
        m.record_rto_execution(False)
        m.record_rul_prediction()
        # no exception -> metrics recorded

    def test_start_metrics_server_success(self):
        from backend.core import metrics as m

        with patch.object(m, "start_http_server") as shs:
            m.start_metrics_server(9100)
        shs.assert_called_once_with(9100)

    def test_start_metrics_server_failure_is_contained(self):
        from backend.core import metrics as m

        with patch.object(m, "start_http_server", side_effect=RuntimeError("port in use")):
            m.start_metrics_server(9100)  # must not raise


# ---------------------------------------------------------------------------
# backend/core/mlflow_tracker.py
# ---------------------------------------------------------------------------


class TestMlflowTracker:
    def test_init_creates_missing_experiment(self):
        import backend.core.mlflow_tracker as mt

        with patch.object(mt.mlflow, "set_tracking_uri"), patch.object(
            mt.mlflow, "get_experiment_by_name", return_value=None
        ), patch.object(mt.mlflow, "create_experiment", return_value="exp-1") as ce:
            tracker = mt.MLflowTracker()
        assert tracker.experiment_id == "exp-1"
        ce.assert_called_once_with(mt.MLFLOW_EXPERIMENT_NAME)

    def test_init_uses_existing_experiment(self):
        import backend.core.mlflow_tracker as mt

        existing = MagicMock(experiment_id="exp-9")
        with patch.object(mt.mlflow, "set_tracking_uri"), patch.object(
            mt.mlflow, "get_experiment_by_name", return_value=existing
        ), patch.object(mt.mlflow, "create_experiment") as ce:
            tracker = mt.MLflowTracker()
        assert tracker.experiment_id == "exp-9"
        ce.assert_not_called()

    def test_init_failure_leaves_experiment_none(self):
        import backend.core.mlflow_tracker as mt

        with patch.object(mt.mlflow, "set_tracking_uri"), patch.object(
            mt.mlflow, "get_experiment_by_name", side_effect=RuntimeError("no server")
        ):
            tracker = mt.MLflowTracker()
        assert tracker.experiment_id is None

    def _tracker(self):
        import backend.core.mlflow_tracker as mt

        t = mt.MLflowTracker.__new__(mt.MLflowTracker)
        t.experiment_id = "exp-1"
        return t

    def test_log_model_without_experiment_returns_none(self):
        import backend.core.mlflow_tracker as mt

        t = mt.MLflowTracker.__new__(mt.MLflowTracker)
        t.experiment_id = None
        assert t.log_model("RTM", "onnx", "/tmp/m.onnx", "v1") is None

    def test_log_model_onnx_artifact(self):
        import backend.core.mlflow_tracker as mt

        run = MagicMock()
        run.info.run_id = "run-42"
        ctx = MagicMock()
        ctx.__enter__.return_value = run
        ctx.__exit__.return_value = False
        t = self._tracker()
        with patch.object(mt.mlflow, "start_run", return_value=ctx), patch.object(
            mt.mlflow, "active_run", return_value=run
        ), patch.object(mt.mlflow, "set_tag"
        ) as st, patch.object(mt.mlflow, "log_params"), patch.object(
            mt.mlflow, "log_metrics"
        ), patch.object(mt.mlflow, "log_artifact") as la:
            run_id = t.log_model(
                "RTM", "onnx", "/tmp/m.onnx", "v2",
                metrics={"mae": 0.1}, parameters={"lr": 1e-4}, tags={"env": "test"},
            )
        assert run_id == "run-42"
        la.assert_called_once_with("/tmp/m.onnx", artifact_path="models")
        assert st.call_count >= 4  # name/type/version/timestamp + custom tag

    def test_log_model_error_returns_none(self):
        import backend.core.mlflow_tracker as mt

        t = self._tracker()
        with patch.object(mt.mlflow, "start_run", side_effect=RuntimeError("down")):
            assert t.log_model("RTM", "onnx", "/tmp/m.onnx", "v1") is None

    def test_log_data_version(self):
        import backend.core.mlflow_tracker as mt

        run = MagicMock()
        run.info.run_id = "run-7"
        ctx = MagicMock()
        ctx.__enter__.return_value = run
        ctx.__exit__.return_value = False
        t = self._tracker()
        with patch.object(mt.mlflow, "start_run", return_value=ctx), patch.object(
            mt.mlflow, "active_run", return_value=run
        ), patch.object(mt.mlflow, "set_tag"
        ), patch.object(mt.mlflow, "log_artifact") as la:
            run_id = t.log_data_version("master", "/tmp/d.csv", "abc123", description="ds")
        assert run_id == "run-7"
        la.assert_called_once_with("/tmp/d.csv", artifact_path="datasets")

    def test_log_data_version_without_experiment(self):
        import backend.core.mlflow_tracker as mt

        t = mt.MLflowTracker.__new__(mt.MLflowTracker)
        t.experiment_id = None
        assert t.log_data_version("d", "/tmp/d.csv", "h") is None

    def test_get_latest_model_version(self):
        import backend.core.mlflow_tracker as mt

        runs_df = MagicMock()
        runs_df.empty = False
        run_row = {"run_id": "r1", "tags.model_name": "RTM", "start_time": 123, "metrics.mae": 0.2}
        runs_df.iloc = [run_row]
        runs_df.__getitem__.return_value = None
        t = self._tracker()
        with patch.object(mt.mlflow, "search_runs", return_value=runs_df):
            result = t.get_latest_model_version("RTM")
        assert result["run_id"] == "r1"
        assert result["metrics"] == {"metrics.mae": 0.2}

    def test_get_latest_model_version_empty_and_error(self):
        import backend.core.mlflow_tracker as mt

        t = self._tracker()
        empty = MagicMock()
        empty.empty = True
        with patch.object(mt.mlflow, "search_runs", return_value=empty):
            assert t.get_latest_model_version("RTM") is None
        with patch.object(mt.mlflow, "search_runs", side_effect=RuntimeError("down")):
            assert t.get_latest_model_version("RTM") is None

    def test_singleton_tracker(self):
        import backend.core.mlflow_tracker as mt

        with patch.object(mt.mlflow, "set_tracking_uri"), patch.object(
            mt.mlflow, "get_experiment_by_name", return_value=None
        ), patch.object(mt.mlflow, "create_experiment", return_value="e"):
            t1 = mt.get_mlflow_tracker()
            t2 = mt.get_mlflow_tracker()
        assert t1 is t2


# ---------------------------------------------------------------------------
# backend/core/email_service.py
# ---------------------------------------------------------------------------


class TestEmailService:
    def test_unconfigured_service_refuses_to_send(self):
        from backend.core.email_service import EmailService

        svc = EmailService.__new__(EmailService)
        svc.is_configured = False
        assert svc.send_email("a@b.c", "s", "<p>hi</p>") is False

    def test_send_email_success(self):
        from backend.core.email_service import EmailService

        svc = EmailService.__new__(EmailService)
        svc.is_configured = True
        svc.smtp_host = "smtp.test"
        svc.smtp_port = 587
        svc.smtp_username = "u"
        svc.smtp_password = "p"
        svc.from_email = "noreply@test"
        server = MagicMock()
        with patch("backend.core.email_service.smtplib.SMTP") as smtp_mk:
            smtp_mk.return_value.__enter__.return_value = server
            ok = svc.send_email("a@b.c", "Subject", "<p>hi</p>", body_text="hi")
        assert ok is True
        server.starttls.assert_called_once()
        server.login.assert_called_once_with("u", "p")
        server.send_message.assert_called_once()

    def test_send_email_smtp_failure_returns_false(self):
        from backend.core.email_service import EmailService

        svc = EmailService.__new__(EmailService)
        svc.is_configured = True
        svc.smtp_host = "smtp.test"
        svc.smtp_port = 587
        svc.smtp_username = "u"
        svc.smtp_password = "p"
        svc.from_email = "noreply@test"
        with patch("backend.core.email_service.smtplib.SMTP", side_effect=RuntimeError("refused")):
            assert svc.send_email("a@b.c", "s", "<p>x</p>") is False

    def test_password_reset_email_includes_link(self):
        from backend.core.email_service import EmailService

        svc = EmailService.__new__(EmailService)
        svc.is_configured = True
        svc.smtp_host = "smtp.test"
        svc.smtp_port = 587
        svc.smtp_username = "u"
        svc.smtp_password = "p"
        svc.from_email = "noreply@test"
        with patch("backend.core.email_service.smtplib.SMTP") as smtp_mk:
            smtp_mk.return_value.__enter__.return_value = MagicMock()
            ok = svc.send_password_reset_email(
                "u@x.io", "operator1", "tok-123", "https://app.example.com"
            )
        assert ok is True
        sent_msg = smtp_mk.return_value.__enter__.return_value.send_message.call_args.args[0]
        assert "tok-123" in sent_msg.as_string()

    def test_module_singleton_exists(self):
        from backend.core.email_service import email_service

        assert email_service is not None


# ---------------------------------------------------------------------------
# backend/core/kafka_ssl.py
# ---------------------------------------------------------------------------


class TestKafkaSsl:
    def test_ssl_disabled_returns_empty_config(self):
        from backend.core import kafka_ssl

        with patch.dict(os.environ, {"KAFKA_SSL_ENABLED": "false"}):
            assert kafka_ssl.get_kafka_ssl_context() is None
            assert kafka_ssl.get_kafka_ssl_config() == {}

    def test_ssl_enabled_but_missing_cert_falls_back(self):
        from backend.core import kafka_ssl

        with patch.dict(os.environ, {"KAFKA_SSL_ENABLED": "true", "KAFKA_CERT_DIR": "/nonexistent"}):
            assert kafka_ssl.get_kafka_ssl_context() is None
            assert kafka_ssl.get_kafka_ssl_config() == {}

    def test_ssl_enabled_with_valid_cert(self, tmp_path):
        from backend.core import kafka_ssl

        cert = tmp_path / "ca-cert.pem"
        cert.write_bytes(b"-----BEGIN CERTIFICATE-----\nfake\n-----END CERTIFICATE-----\n")
        # a fake PEM will fail loading -> the error branch returns None
        with patch.dict(os.environ, {"KAFKA_SSL_ENABLED": "true", "KAFKA_CERT_DIR": str(tmp_path)}):
            ctx = kafka_ssl.get_kafka_ssl_context()
        assert ctx is None  # invalid cert content -> fallback (fail-safe)

    def test_ssl_context_success_with_real_cert(self, tmp_path):
        from backend.core import kafka_ssl

        # generate a self-signed CA cert with openssl if available
        import subprocess

        cert = tmp_path / "ca-cert.pem"
        try:
            subprocess.run(
                ["openssl", "req", "-x509", "-newkey", "rsa:1024", "-nodes",
                 "-keyout", str(tmp_path / "k.pem"), "-out", str(cert),
                 "-days", "1", "-subj", "/CN=test"],
                check=True, capture_output=True, timeout=30,
            )
        except Exception:
            pytest.skip("openssl not available")
        with patch.dict(os.environ, {"KAFKA_SSL_ENABLED": "true", "KAFKA_CERT_DIR": str(tmp_path)}):
            ctx = kafka_ssl.get_kafka_ssl_context()
        assert ctx is not None
        assert ctx.verify_mode == __import__("ssl").CERT_REQUIRED

    def test_secure_consumer_and_producer_with_ssl_config(self):
        from backend.core import kafka_ssl

        consumer = MagicMock()
        producer = MagicMock()
        with patch.object(kafka_ssl, "get_kafka_ssl_config", return_value={"security_protocol": "SSL", "ssl_context": MagicMock()}), patch.object(
            kafka_ssl, "KafkaConsumer", return_value=consumer
        ) as kc, patch.object(
            kafka_ssl, "KafkaProducer", return_value=producer
        ) as kp:
            c = kafka_ssl.create_secure_kafka_consumer("t", "b:9092", "g", auto_offset_reset="latest")
            p = kafka_ssl.create_secure_kafka_producer("b:9092", client_id="x")
        assert c is consumer and p is producer
        cfg = kc.call_args.kwargs
        assert cfg["security_protocol"] == "SSL"
        assert cfg["auto_offset_reset"] == "latest"
        assert kp.call_args.kwargs["client_id"] == "x"

    def test_secure_consumer_kafka_error_is_raised(self):
        from backend.core import kafka_ssl
        from kafka.errors import KafkaError

        with patch.object(kafka_ssl, "get_kafka_ssl_config", return_value={}), patch.object(
            kafka_ssl, "KafkaConsumer", side_effect=KafkaError("boom")
        ):
            with pytest.raises(KafkaError):
                kafka_ssl.create_secure_kafka_consumer("t", "b:9092", "g")

    def test_secure_producer_kafka_error_is_raised(self):
        from backend.core import kafka_ssl
        from kafka.errors import KafkaError

        with patch.object(kafka_ssl, "get_kafka_ssl_config", return_value={}), patch.object(
            kafka_ssl, "KafkaProducer", side_effect=KafkaError("boom")
        ):
            with pytest.raises(KafkaError):
                kafka_ssl.create_secure_kafka_producer("b:9092")


# ---------------------------------------------------------------------------
# backend/core/audit_logger.py
# ---------------------------------------------------------------------------


class TestAuditLogger:
    def _logger(self):
        from backend.core.audit_logger import AuditLogger

        return AuditLogger()

    def test_log_data_change_success(self):
        al = self._logger()
        conn, cursor = MagicMock(), MagicMock()
        conn.cursor.return_value.__enter__.return_value = cursor
        with patch.object(al, "_get_connection", return_value=conn):
            ok = al.log_data_change("R1", "Power", 9500.0, {"v": 6000.0}, "WLS", "dvr-consumer", reason="rc")
        assert ok is True
        params = cursor.execute.call_args.args[1]
        assert params[0] == "R1"
        assert json.loads(params[3]) == {"v": 6000.0}  # dict serialized to JSON
        conn.commit.assert_called_once()
        conn.close.assert_called_once()

    def test_log_data_change_failure_rolls_back(self):
        al = self._logger()
        conn, cursor = MagicMock(), MagicMock()
        cursor.execute.side_effect = RuntimeError("insert failed")
        conn.cursor.return_value.__enter__.return_value = cursor
        with patch.object(al, "_get_connection", return_value=conn):
            ok = al.log_data_change("R1", "Power", 1.0, 2.0, "WLS", "svc")
        assert ok is False
        conn.rollback.assert_called_once()
        conn.close.assert_called_once()

    def test_log_control_action_success(self):
        al = self._logger()
        conn, cursor = MagicMock(), MagicMock()
        conn.cursor.return_value.__enter__.return_value = cursor
        with patch.object(al, "_get_connection", return_value=conn):
            ok = al.log_control_action("A1", "RTO_EXECUTION", 7, "admin", "load_factor", 0.8, 0.85, "executed")
        assert ok is True
        params = cursor.execute.call_args.args[1]
        assert params[0] == "A1"
        assert params[7] == 7  # user_id
        conn.commit.assert_called_once()

    def test_log_control_action_failure_returns_false(self):
        al = self._logger()
        conn, cursor = MagicMock(), MagicMock()
        cursor.execute.side_effect = RuntimeError("db down")
        conn.cursor.return_value.__enter__.return_value = cursor
        with patch.object(al, "_get_connection", return_value=conn):
            assert al.log_control_action("A1", "T", 1, "u", "p", 1, 2, "rejected") is False

    def test_get_audit_history_with_filters(self):
        al = self._logger()
        conn, cursor = MagicMock(), MagicMock()
        cursor.fetchall.return_value = [{"record_id": "R1"}]
        conn.cursor.return_value.__enter__.return_value = cursor
        with patch.object(al, "_get_connection", return_value=conn):
            rows = al.get_audit_history(record_id="R1", service_name="dvr-consumer", limit=5)
        assert rows == [{"record_id": "R1"}]
        sql, params = cursor.execute.call_args.args
        assert "record_id = %s" in sql and "service_name = %s" in sql
        assert params[-1] == 5

    def test_get_audit_history_error_returns_empty(self):
        al = self._logger()
        with patch.object(al, "_get_connection", side_effect=RuntimeError("down")):
            assert al.get_audit_history() == []

    def test_get_audit_history_without_filters(self):
        al = self._logger()
        conn, cursor = MagicMock(), MagicMock()
        cursor.fetchall.return_value = []
        conn.cursor.return_value.__enter__.return_value = cursor
        with patch.object(al, "_get_connection", return_value=conn):
            sql, params = cursor.execute.call_args.args if al.get_audit_history() is not None else ("", [])
        assert "WHERE 1=1" in sql
        assert len(params) == 1  # only LIMIT

    def test_singleton(self):
        from backend.core.audit_logger import get_audit_logger

        assert get_audit_logger() is get_audit_logger()


# ---------------------------------------------------------------------------
# backend/core/database.py
# ---------------------------------------------------------------------------


class TestDatabase:
    def test_get_db_connection_uses_env_config(self):
        from backend.core import database as db_mod

        with patch.object(db_mod.pymysql, "connect") as pc:
            db_mod.get_db_connection()
        kwargs = pc.call_args.kwargs
        assert kwargs["cursorclass"] == db_mod.pymysql.cursors.DictCursor

    def test_connect_success_and_failure(self):
        import backend.core.database as db_mod
        from backend.core.database import CompressorDatabase

        db = CompressorDatabase("h", "u", "p", "d", 3306)
        with patch.object(db_mod.pymysql, "connect", return_value=MagicMock()) as pc:
            assert db.connect() is True
            assert db.cursor is not None
        with patch.object(db_mod.pymysql, "connect", side_effect=db_mod.pymysql.Error("refused")):
            assert db.connect() is False

    def test_load_data_requires_connection(self):
        from backend.core.database import CompressorDatabase

        db = CompressorDatabase("h", "u", "p", "d", 3306)
        assert db.load_data() is False  # no connection yet

    def test_load_data_success_and_error(self):
        import backend.core.database as db_mod
        from backend.core.database import CompressorDatabase

        db = CompressorDatabase("h", "u", "p", "d", 3306)
        db.connection = MagicMock()
        db.cursor = MagicMock()
        db.cursor.fetchall.return_value = [{"Time": 1}, {"Time": 2}]
        assert db.load_data("SELECT 1") is True
        assert db.total_records == 2
        db.cursor.execute.side_effect = db_mod.pymysql.Error("bad query")
        assert db.load_data("SELECT * FROM nope") is False

    def test_record_iteration_and_reset_and_close(self):
        from backend.core.database import CompressorDatabase

        db = CompressorDatabase("h", "u", "p", "d", 3306)
        db._data = [{"Time": 1}, {"Time": 2}]
        assert db.get_next_record() == {"Time": 1}
        assert db.get_next_record() == {"Time": 2}
        assert db.get_next_record() is None
        db.reset_cursor()
        assert db.get_next_record() == {"Time": 1}
        conn = MagicMock()
        db.connection = conn
        db.close()
        conn.close.assert_called_once()

    def test_load_data_default_query_targets_table(self):
        from backend.core.database import CompressorDatabase

        db = CompressorDatabase("h", "u", "p", "d", 3306, table="compressor_data")
        db.connection = MagicMock()
        db.cursor = MagicMock()
        db.cursor.fetchall.return_value = []
        db.load_data()
        sql = db.cursor.execute.call_args.args[0]
        assert "compressor_data" in sql


# ---------------------------------------------------------------------------
# backend/ml/onnx_predictor.py
# ---------------------------------------------------------------------------


def _session(num_features, name="input"):
    s = MagicMock()
    inp = MagicMock()
    inp.name = name
    inp.shape = [None, num_features]
    s.get_inputs.return_value = [inp]
    return s


class TestOnnxPredictor:
    def _db_config(self):
        return {"host": "h", "user": "u", "password": "p", "database": "d", "port": 3306}

    def test_feature_count_warning(self):
        from backend.ml.onnx_predictor import ONNXPredictor, DART_MODEL_FEATURES

        with patch("backend.ml.onnx_predictor.ort.InferenceSession", return_value=_session(3)), patch(
            "backend.ml.onnx_predictor.CompressorDatabase"
        ):
            p = ONNXPredictor("m.onnx", self._db_config())
        assert p.expected_features == 3  # != 8 features -> warning logged

    def test_model_load_failure_raises(self):
        from backend.ml.onnx_predictor import ONNXPredictor

        with patch(
            "backend.ml.onnx_predictor.ort.InferenceSession", side_effect=RuntimeError("bad file")
        ):
            with pytest.raises(RuntimeError):
                ONNXPredictor("m.onnx", self._db_config())

    def test_missing_db_config_raises(self):
        from backend.ml.onnx_predictor import ONNXPredictor

        with patch("backend.ml.onnx_predictor.ort.InferenceSession", return_value=_session(8)):
            with pytest.raises(ValueError):
                ONNXPredictor("m.onnx", None)

    def test_predict_all_values_connection_and_load_failures(self):
        from backend.ml.onnx_predictor import ONNXPredictor

        with patch("backend.ml.onnx_predictor.ort.InferenceSession", return_value=_session(8)):
            p = ONNXPredictor("m.onnx", self._db_config())
        p.db = MagicMock()
        p.db.connect.return_value = False
        with pytest.raises(ConnectionError):
            p.predict_all_values()
        p.db.connect.return_value = True
        p.db.load_data.return_value = False
        with pytest.raises(ValueError):
            p.predict_all_values()

    def test_predict_all_values_skips_records_with_missing_features(self):
        from backend.ml.onnx_predictor import ONNXPredictor, DART_MODEL_FEATURES

        sess = _session(len(DART_MODEL_FEATURES))
        sess.run.return_value = [np.array([[1.0]])]
        with patch("backend.ml.onnx_predictor.ort.InferenceSession", return_value=sess), patch(
            "backend.ml.onnx_predictor.CompressorDatabase"
        ):
            p = ONNXPredictor("m.onnx", self._db_config())
        p.db = MagicMock()
        p.db.connect.return_value = True
        p.db.load_data.return_value = True
        p.db._data = [
            {f: 1.0 for f in DART_MODEL_FEATURES},  # valid
            {"Pressure_In": 3.5},  # missing features -> skipped
        ]
        out = p.predict_all_values()
        assert out.shape == (1,)  # only the valid record predicted

    def test_predict_all_values_feature_mismatch_returns_empty(self):
        from backend.ml.onnx_predictor import ONNXPredictor, DART_MODEL_FEATURES

        with patch("backend.ml.onnx_predictor.ort.InferenceSession", return_value=_session(len(DART_MODEL_FEATURES))):
            p = ONNXPredictor("m.onnx", self._db_config())
        p.expected_features = 99  # simulate a differently-shaped model
        p.db = MagicMock()
        p.db.connect.return_value = True
        p.db.load_data.return_value = True
        p.db._data = [{f: 1.0 for f in DART_MODEL_FEATURES}]
        assert p.predict_all_values().shape == (0,)

    def test_predict_single_shape_validation_and_success(self):
        from backend.ml.onnx_predictor import ONNXPredictor

        sess = _session(3)
        sess.run.return_value = [np.array([[1.0, 2.0, 3.0]])]
        with patch("backend.ml.onnx_predictor.ort.InferenceSession", return_value=sess), patch(
            "backend.ml.onnx_predictor.CompressorDatabase"
        ):
            p = ONNXPredictor("m.onnx", self._db_config())
        with pytest.raises(ValueError):
            p.predict_single(np.array([[1.0, 2.0], [3.0, 4.0]]), "v1")
        with pytest.raises(ValueError):
            p.predict_single(np.array([1.0, 2.0, 3.0]), "v1")
        preds, latency = p.predict_single(np.array([[1.0, 2.0, 3.0]]), "v1")
        assert preds.shape == (1, 3)
        assert latency >= 0.0


# ---------------------------------------------------------------------------
# backend/data_pipeline/rto_consumer.py - remaining paths
# ---------------------------------------------------------------------------


class TestRtoConsumerRemaining:
    def test_save_suggestion_to_mysql_success(self):
        import backend.data_pipeline.rto_consumer as rc

        conn = MagicMock()
        cursor = MagicMock()
        conn.cursor.return_value.__enter__.return_value = cursor
        with patch.object(rc, "pymysql", MagicMock(connect=MagicMock(return_value=conn))):
            rc.save_suggestion_to_mysql("Adjust Load Factor to 85%")
        assert cursor.execute.call_count == 2  # DELETE + INSERT
        conn.commit.assert_called_once()
        conn.close.assert_called_once()

    def test_save_suggestion_to_mysql_error_raises(self):
        import backend.data_pipeline.rto_consumer as rc

        with patch.object(rc, "pymysql", MagicMock(connect=MagicMock(side_effect=RuntimeError("no db")))):
            with pytest.raises(RuntimeError):
                rc.save_suggestion_to_mysql("x")

    def test_initialize_digital_twin_without_config(self):
        import backend.data_pipeline.rto_consumer as rc

        with patch.dict(os.environ):
            os.environ.pop("INFLUXDB_URL", None)
            assert rc.initialize_digital_twin() is None

    def test_initialize_digital_twin_with_data(self):
        import backend.data_pipeline.rto_consumer as rc

        rec = MagicMock()
        rec.values = {"Vibration": 0.9, "Load_Factor": 0.8}
        table = MagicMock()
        table.records = [rec]
        client_cm = MagicMock()
        client_cm.query_api().query.return_value = [table]
        client_cm.__enter__.return_value = client_cm
        twin = MagicMock()
        with patch.object(rc, "InfluxDBClient", return_value=client_cm), patch.object(
            rc, "DigitalTwin", return_value=twin
        ):
            result = rc.initialize_digital_twin()
        assert result is twin
        twin.initialize.assert_called_once()

    def test_initialize_digital_twin_without_data(self):
        import backend.data_pipeline.rto_consumer as rc

        client_cm = MagicMock()
        client_cm.query_api().query.return_value = []
        client_cm.__enter__.return_value = client_cm
        with patch.object(rc, "InfluxDBClient", return_value=client_cm), patch.object(
            rc, "DigitalTwin"
        ):
            assert rc.initialize_digital_twin() is None

    def test_initialize_digital_twin_error_returns_none(self):
        import backend.data_pipeline.rto_consumer as rc

        with patch.object(rc, "InfluxDBClient", side_effect=RuntimeError("down")):
            assert rc.initialize_digital_twin() is None

    def test_invalid_output_branch_builds_rejected_payload(self):
        import backend.data_pipeline.rto_consumer as rc
        import math

        payload = rc.build_rto_suggestion(
            {"Load_Factor": 0.8}, float("nan"), 0.8, digital_twin=None
        )
        assert payload["validation_status"] == rc.STATUS_INVALID_OUTPUT
        assert payload["action_value"] is None
        assert payload["validated"] is False
        assert "invalid model output" in payload["suggestion_text"]

    def test_main_model_load_failure_returns(self):
        import backend.data_pipeline.rto_consumer as rc

        with patch.object(rc, "initialize_digital_twin", return_value=None), patch.object(
            rc.ort, "InferenceSession", side_effect=RuntimeError("no model")
        ):
            rc.main()  # returns early, no raise

    def test_main_kafka_retry_and_message_loop(self, tmp_path):
        import backend.data_pipeline.rto_consumer as rc
        from types import SimpleNamespace
        from kafka.errors import NoBrokersAvailable

        model_file = tmp_path / "model.onnx"
        model_file.write_bytes(b"dummy")
        scaler_file = tmp_path / "scaler.pkl"
        scaler_file.write_bytes(b"dummy")

        session = MagicMock()
        session.get_inputs.return_value = [SimpleNamespace(name="state")]
        scaler = MagicMock()
        scaler.get_feature_names_out.return_value = ["Load_Factor"]
        scaler.transform.return_value = np.array([[0.8]], dtype=np.float32)

        consumer = MagicMock()
        consumer.__iter__.return_value = iter(
            [SimpleNamespace(value={"Load_Factor": 0.8, "Vibration": 0.9})]
        )
        producer = MagicMock()

        with patch.object(rc, "initialize_digital_twin", return_value=None), patch.object(
            rc.ort, "InferenceSession", return_value=session
        ), patch.object(rc, "pickle", load=MagicMock(return_value=scaler)), patch.object(
            rc, "KafkaConsumer", side_effect=[NoBrokersAvailable("x"), consumer]
        ), patch.object(
            rc, "KafkaProducer", return_value=producer
        ), patch.object(rc.time, "sleep"), patch.object(
            rc, "publish_suggestion"
        ) as pub, patch.object(
            rc.config, "RTO_MODEL_PATH", str(model_file)
        ), patch.object(
            rc.config, "RTO_SCALER_PATH", str(scaler_file)
        ):
            rc.main()
        pub.assert_called_once()

    def test_main_skips_message_missing_feature(self, tmp_path):
        import backend.data_pipeline.rto_consumer as rc
        from types import SimpleNamespace

        model_file = tmp_path / "model.onnx"
        model_file.write_bytes(b"dummy")
        scaler_file = tmp_path / "scaler.pkl"
        scaler_file.write_bytes(b"dummy")

        session = MagicMock()
        session.get_inputs.return_value = [SimpleNamespace(name="state")]
        scaler = MagicMock()
        scaler.get_feature_names_out.return_value = ["Load_Factor", "Missing_Feature"]

        consumer = MagicMock()
        consumer.__iter__.return_value = iter(
            [SimpleNamespace(value={"Load_Factor": 0.8})]
        )
        producer = MagicMock()

        with patch.object(rc, "initialize_digital_twin", return_value=None), patch.object(
            rc.ort, "InferenceSession", return_value=session
        ), patch.object(rc, "pickle", load=MagicMock(return_value=scaler)), patch.object(
            rc, "KafkaConsumer", return_value=consumer
        ), patch.object(
            rc, "KafkaProducer", return_value=producer
        ), patch.object(rc, "publish_suggestion") as pub, patch.object(
            rc.config, "RTO_MODEL_PATH", str(model_file)
        ), patch.object(
            rc.config, "RTO_SCALER_PATH", str(scaler_file)
        ):
            rc.main()
        pub.assert_not_called()  # KeyError branch skipped the message
