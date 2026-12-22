"""
Tests for the analysis endpoints, governance (audit/lineage) endpoints,
model-status/overview endpoints and the app.py Kafka->WebSocket listeners.
"""

import json
import sys
import os

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pandas as pd
import pytest

from kafka.errors import NoBrokersAvailable


# ---------------------------------------------------------------------------
# /api/analysis/query
# ---------------------------------------------------------------------------


def _df(rows):
    return pd.DataFrame(rows)


class TestAnalysisQuery:
    URL = "/api/analysis/query"

    def test_missing_payload_rejected(self, client):
        resp = client.post(self.URL, data="not json", content_type="application/json")
        assert resp.status_code == 400

    def test_missing_sensor1_rejected(self, client):
        resp = client.post(self.URL, json={"analysis_type": "trend"})
        assert resp.status_code == 400
        assert "sensor1" in resp.get_json()["error"]

    def test_trend_returns_resampled_means(self, client):
        import backend.api.routes.analysis_routes as ar

        df = _df(
            {
                "time": pd.date_range("2026-01-01", periods=6, freq="5min"),
                "Vibration": [0.9, 1.0, 1.1, 0.8, 0.7, 0.9],
            }
        )
        with patch.object(ar, "query_influx_for_analysis", return_value=df) as q:
            resp = client.post(
                self.URL, json={"analysis_type": "trend", "sensor1": "Vibration"}
            )
        assert resp.status_code == 200
        data = resp.get_json()
        assert isinstance(data, list) and len(data) >= 1
        assert "Vibration" in data[0]
        q.assert_called_once()

    def test_trend_with_non_numeric_values_cleans_then_returns(self, client):
        import backend.api.routes.analysis_routes as ar

        df = _df(
            {
                "time": ["2026-01-01T00:00:00", "2026-01-01T00:05:00", "2026-01-01T00:10:00"],
                "Vibration": ["oops", 1.0, 1.1],
            }
        )
        with patch.object(ar, "query_influx_for_analysis", return_value=df):
            resp = client.post(self.URL, json={"analysis_type": "trend", "sensor1": "Vibration"})
        assert resp.status_code == 200  # bad value coerced to NaN and dropped

    def test_trend_all_invalid_values_returns_empty_list(self, client):
        import backend.api.routes.analysis_routes as ar

        df = _df({"time": pd.date_range("2026-01-01", periods=3, freq="5min"), "Vibration": ["x", "y", "z"]})
        with patch.object(ar, "query_influx_for_analysis", return_value=df):
            resp = client.post(self.URL, json={"analysis_type": "trend", "sensor1": "Vibration"})
        assert resp.status_code == 200
        assert resp.get_json() == []

    def test_trend_empty_dataframe_returns_empty_list(self, client):
        import backend.api.routes.analysis_routes as ar

        with patch.object(ar, "query_influx_for_analysis", return_value=pd.DataFrame()):
            resp = client.post(self.URL, json={"analysis_type": "trend", "sensor1": "Vibration"})
        assert resp.get_json() == []

    def test_correlation_requires_sensor2(self, client):
        resp = client.post(
            self.URL, json={"analysis_type": "correlation", "sensor1": "Vibration"}
        )
        assert resp.status_code == 400

    def test_correlation_returns_coefficient(self, client):
        import backend.api.routes.analysis_routes as ar

        df = _df(
            {
                "time": pd.date_range("2026-01-01", periods=4, freq="5min"),
                "Vibration": [0.9, 1.0, 1.1, 1.2],
                "Power_Consumption": [5000, 5100, 5200, 5300],
            }
        )
        with patch.object(ar, "query_influx_for_analysis", return_value=df):
            resp = client.post(
                self.URL,
                json={"analysis_type": "correlation", "sensor1": "Vibration", "sensor2": "Power_Consumption"},
            )
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["correlation_coefficient"] == pytest.approx(1.0)
        assert len(data["plot_data"]) == 4

    def test_correlation_with_too_few_rows_returns_none(self, client):
        import backend.api.routes.analysis_routes as ar

        df = _df({"time": pd.date_range("2026-01-01", periods=1, freq="5min"), "Vibration": [0.9], "Power_Consumption": [5000]})
        with patch.object(ar, "query_influx_for_analysis", return_value=df):
            resp = client.post(
                self.URL,
                json={"analysis_type": "correlation", "sensor1": "Vibration", "sensor2": "Power_Consumption"},
            )
        assert resp.get_json()["correlation_coefficient"] is None

    def test_distribution_returns_histogram_bins(self, client):
        import backend.api.routes.analysis_routes as ar

        df = _df(
            {
                "time": pd.date_range("2026-01-01", periods=10, freq="5min"),
                "Vibration": [0.8, 0.9, 1.0, 1.1, 1.2, 0.85, 0.95, 1.05, 1.15, 1.25],
            }
        )
        with patch.object(ar, "query_influx_for_analysis", return_value=df):
            resp = client.post(
                self.URL, json={"analysis_type": "distribution", "sensor1": "Vibration"}
            )
        assert resp.status_code == 200
        data = resp.get_json()
        assert len(data) == 20  # 20 histogram bins
        assert sum(b["count"] for b in data) == 10

    def test_distribution_all_invalid_values_returns_empty(self, client):
        import backend.api.routes.analysis_routes as ar

        df = _df({"time": pd.date_range("2026-01-01", periods=2, freq="5min"), "Vibration": ["a", "b"]})
        with patch.object(ar, "query_influx_for_analysis", return_value=df):
            resp = client.post(self.URL, json={"analysis_type": "distribution", "sensor1": "Vibration"})
        assert resp.get_json() == []

    def test_invalid_analysis_type_rejected(self, client):
        resp = client.post(
            self.URL, json={"analysis_type": "quantum", "sensor1": "Vibration"}
        )
        assert resp.status_code == 400

    def test_query_failure_returns_500(self, client):
        import backend.api.routes.analysis_routes as ar

        with patch.object(ar, "query_influx_for_analysis", side_effect=RuntimeError("influx down")):
            resp = client.post(self.URL, json={"analysis_type": "trend", "sensor1": "Vibration"})
        assert resp.status_code == 500

    def test_query_influx_builds_dataframe_from_records(self):
        import backend.api.routes.analysis_routes as ar

        rec = MagicMock()
        rec.values = {"_time": "2026-01-01T00:00:00", "Vibration": 0.9}
        table = MagicMock()
        table.records = [rec]
        client_cm = MagicMock()
        client_cm.query_api().query.return_value = [table]
        client_cm.__enter__.return_value = client_cm
        cfg = {
            "INFLUXDB_URL": "u", "INFLUXDB_TOKEN": "t",
            "INFLUXDB_ORG": "o", "INFLUXDB_BUCKET": "b",
        }
        with patch.object(ar, "InfluxDBClient", return_value=client_cm) as mk:
            df = ar.query_influx_for_analysis(cfg, "-24h", ["Vibration"])
        mk.assert_called_once_with(url="u", token="t", org="o")
        assert "time" in df.columns  # _time renamed
        assert df.iloc[0]["Vibration"] == 0.9

    def test_query_influx_no_tables_returns_empty(self):
        import backend.api.routes.analysis_routes as ar

        client_cm = MagicMock()
        client_cm.query_api().query.return_value = []
        client_cm.__enter__.return_value = client_cm
        cfg = {
            "INFLUXDB_URL": "u", "INFLUXDB_TOKEN": "t",
            "INFLUXDB_ORG": "o", "INFLUXDB_BUCKET": "b",
        }
        with patch.object(ar, "InfluxDBClient", return_value=client_cm):
            df = ar.query_influx_for_analysis(cfg, "-24h", ["Vibration"])
        assert df.empty


# ---------------------------------------------------------------------------
# /api/governance
# ---------------------------------------------------------------------------


class TestGovernanceRoutes:
    def test_audit_history_returns_entries(self, client, auth_headers):
        import backend.api.routes.governance_routes as gr

        logger_mock = MagicMock()
        logger_mock.get_audit_history.return_value = [{"record_id": "1", "field": "Power"}]
        with patch.object(gr, "get_audit_logger", return_value=logger_mock):
            resp = client.get(
                "/api/governance/audit/history?record_id=1&limit=10",
                headers=auth_headers(),
            )
        assert resp.status_code == 200
        assert resp.get_json()["audit_history"][0]["record_id"] == "1"
        kwargs = logger_mock.get_audit_history.call_args.kwargs
        assert kwargs["limit"] == 10

    def test_lineage_found(self, client, auth_headers):
        import backend.api.routes.governance_routes as gr

        conn, cursor = MagicMock(), MagicMock()
        cursor.fetchall.return_value = [{"record_id": "R1", "source": "sensors-raw"}]
        conn.cursor.return_value.__enter__.return_value = cursor
        with patch.object(gr, "_get_db_connection", return_value=conn):
            resp = client.get("/api/governance/lineage/R1", headers=auth_headers())
        assert resp.status_code == 200
        assert resp.get_json()["lineage"][0]["record_id"] == "R1"
        conn.close.assert_called_once()

    def test_lineage_not_found_returns_404(self, client, auth_headers):
        import backend.api.routes.governance_routes as gr

        conn, cursor = MagicMock(), MagicMock()
        cursor.fetchall.return_value = []
        conn.cursor.return_value.__enter__.return_value = cursor
        with patch.object(gr, "_get_db_connection", return_value=conn):
            resp = client.get("/api/governance/lineage/UNKNOWN", headers=auth_headers())
        assert resp.status_code == 404

    def test_lineage_db_error_returns_500(self, client, auth_headers):
        import backend.api.routes.governance_routes as gr

        with patch.object(gr, "_get_db_connection", side_effect=RuntimeError("db down")):
            resp = client.get("/api/governance/lineage/R1", headers=auth_headers())
        assert resp.status_code == 500

    def test_list_lineage_with_filters(self, client, auth_headers):
        import backend.api.routes.governance_routes as gr

        conn, cursor = MagicMock(), MagicMock()
        cursor.fetchall.return_value = [{"record_id": "R2"}]
        conn.cursor.return_value.__enter__.return_value = cursor
        with patch.object(gr, "_get_db_connection", return_value=conn):
            resp = client.get(
                "/api/governance/lineage?source_topic=sensors-raw&processing_service=dvr-consumer",
                headers=auth_headers(),
            )
        assert resp.status_code == 200
        sql, params = cursor.execute.call_args.args
        assert "source_topic = %s" in sql
        assert "processing_service = %s" in sql
        assert params[0] == "sensors-raw"

    def test_list_lineage_db_error_returns_500(self, client, auth_headers):
        import backend.api.routes.governance_routes as gr

        with patch.object(gr, "_get_db_connection", side_effect=RuntimeError("db down")):
            resp = client.get("/api/governance/lineage", headers=auth_headers())
        assert resp.status_code == 500

    def test_endpoints_require_auth(self, client):
        assert client.get("/api/governance/audit/history").status_code == 401
        assert client.get("/api/governance/lineage/R1").status_code == 401


# ---------------------------------------------------------------------------
# /api/models/status and /api/status/overview
# ---------------------------------------------------------------------------


class TestMlopsAndOverview:
    def test_models_status_all_ok(self, client):
        import backend.api.routes.mlops_routes as mr

        det = MagicMock()
        det.get_status.return_value = {"model_loaded": True, "scaler_loaded": True}
        pred = MagicMock()
        pred.get_status.return_value = {"model_loaded": True}
        with patch.object(mr, "AnomalyDetector", return_value=det), patch.object(
            mr, "BasePredictor", return_value=pred
        ):
            resp = client.get("/api/models/status")
        assert resp.status_code == 200
        assert resp.get_json()["rtm_anomaly_detector"]["model_loaded"] is True

    def test_models_status_degraded_returns_503(self, client):
        import backend.api.routes.mlops_routes as mr

        det = MagicMock()
        det.get_status.return_value = {"model_loaded": False}
        pred = MagicMock()
        pred.get_status.return_value = {"model_loaded": True}
        with patch.object(mr, "AnomalyDetector", return_value=det), patch.object(
            mr, "BasePredictor", return_value=pred
        ):
            resp = client.get("/api/models/status")
        assert resp.status_code == 503

    def test_models_status_error_returns_500(self, client):
        import backend.api.routes.mlops_routes as mr

        with patch.object(mr, "AnomalyDetector", side_effect=RuntimeError("boom")):
            resp = client.get("/api/models/status")
        assert resp.status_code == 500

    def test_overview_endpoint(self, client):
        resp = client.get("/api/status/overview")
        assert resp.status_code == 200
        data = resp.get_json()
        # Fail-closed contract: no mock KPIs are ever served. Without a
        # reachable InfluxDB the KPI fields are omitted and status is
        # "unavailable"; the real model loading state is always reported.
        assert data["status"] == "unavailable"
        assert data["data_source"] == "unavailable"
        assert data["simulation"] is True
        assert "model_status" in data
        assert "rul" not in data and "alerts_24h" not in data

    def test_home_endpoint(self, client):
        resp = client.get("/")
        assert resp.status_code == 200
        assert "running" in resp.get_json()["message"]


# ---------------------------------------------------------------------------
# backend/api/app.py Kafka -> WebSocket listeners
# ---------------------------------------------------------------------------


def _listener_consumer(messages):
    consumer = MagicMock()
    consumer.__iter__.return_value = iter(messages)
    return consumer


class TestAppKafkaListeners:
    def test_alert_listener_retries_then_emits(self):
        import backend.api.app as app_mod

        msg = SimpleNamespace(value={"alert_type": "Anomaly Detected", "time_id": 5})
        consumer = _listener_consumer([msg])
        socketio = MagicMock()
        with patch.object(app_mod, "is_testing", False), patch.object(
            app_mod, "KafkaConsumer",
            side_effect=[NoBrokersAvailable("down"), consumer],
        ), patch.object(app_mod, "socketio", socketio), patch.object(
            app_mod, "eventlet", MagicMock(), create=True
        ):
            app_mod.kafka_alert_listener()
        socketio.emit.assert_called_once_with(
            "new_alert", {"alert_type": "Anomaly Detected", "time_id": 5}
        )

    def test_processed_data_listener_emits_new_data(self):
        import backend.api.app as app_mod

        msg = SimpleNamespace(value={"Time": 42, "Vibration": 0.9})
        consumer = _listener_consumer([msg])
        socketio = MagicMock()
        with patch.object(app_mod, "is_testing", False), patch.object(
            app_mod, "KafkaConsumer", return_value=consumer
        ), patch.object(app_mod, "socketio", socketio), patch.object(
            app_mod, "eventlet", MagicMock(), create=True
        ):
            app_mod.kafka_processed_data_listener()
        socketio.emit.assert_called_once_with("new_data", {"Time": 42, "Vibration": 0.9})

    def test_rto_listener_emits_suggestion(self):
        import backend.api.app as app_mod

        msg = SimpleNamespace(value={"load_factor": 0.85})
        consumer = _listener_consumer([msg])
        socketio = MagicMock()
        with patch.object(app_mod, "is_testing", False), patch.object(
            app_mod, "KafkaConsumer", return_value=consumer
        ), patch.object(app_mod, "socketio", socketio), patch.object(
            app_mod, "eventlet", MagicMock(), create=True
        ):
            app_mod.rto_suggestion_listener()
        socketio.emit.assert_called_once_with("new_rto_suggestion", {"load_factor": 0.85})

    def test_listener_message_error_is_contained(self):
        import backend.api.app as app_mod

        class BadMessage:
            @property
            def value(self):
                raise RuntimeError("bad payload")

        consumer = _listener_consumer([BadMessage()])
        socketio = MagicMock()
        with patch.object(app_mod, "is_testing", False), patch.object(
            app_mod, "KafkaConsumer", return_value=consumer
        ), patch.object(app_mod, "socketio", socketio), patch.object(
            app_mod, "eventlet", MagicMock(), create=True
        ):
            app_mod.kafka_alert_listener()
        socketio.emit.assert_not_called()
