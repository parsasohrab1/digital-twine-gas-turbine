"""
Behavior tests for the RTM streaming consumer (anomaly detection pipeline)
and the DVR batch consumer (import-time main loop).

Kafka, MySQL and the ONNX anomaly detector are mocked; windowing, feature
engineering, alert de-duplication, DB persistence and error handling run for
real.
"""

import json
import sys
import os
import types
import importlib

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from unittest.mock import MagicMock, patch

import numpy as np
import pandas as pd
import pytest


def _msg(value):
    m = MagicMock()
    m.value = value
    return m


def _sensor_row(**overrides):
    row = {
        "Timestamp": "2026-01-01T00:00:0Z",
        "Time": 1,
        "Vibration": 0.9,
        "Power_Consumption": 5500.0,
    }
    row.update(overrides)
    return row


# ---------------------------------------------------------------------------
# backend/data_pipeline/rtm_consumer.py
# ---------------------------------------------------------------------------


class TestRtmSaveAlertToMysql:
    def test_save_alert_success_with_causes(self):
        import backend.data_pipeline.rtm_consumer as mod

        conn = MagicMock()
        cursor = MagicMock()
        conn.cursor.return_value.__enter__.return_value = cursor
        alert = {
            "time_id": 42,
            "timestamp": "2026-01-01T00:00:00Z",
            "alert_type": "Anomaly Detected",
            "details": "d",
            "causes": ["vibration", "power"],
        }
        with patch.object(mod, "pymysql", MagicMock(connect=MagicMock(return_value=conn))):
            mod.save_alert_to_mysql(alert)
        args = cursor.execute.call_args.args[1]
        assert args[0] == 42
        assert json.loads(args[4]) == ["vibration", "power"]
        conn.commit.assert_called_once()
        conn.close.assert_called_once()

    def test_save_alert_defaults_missing_causes(self):
        import backend.data_pipeline.rtm_consumer as mod

        conn = MagicMock()
        cursor = MagicMock()
        conn.cursor.return_value.__enter__.return_value = cursor
        alert = {
            "time_id": 7,
            "timestamp": "2026-01-01T00:00:00Z",
            "alert_type": "t",
            "details": "d",
        }
        with patch.object(mod, "pymysql", MagicMock(connect=MagicMock(return_value=conn))):
            mod.save_alert_to_mysql(alert)
        assert json.loads(cursor.execute.call_args.args[1][4]) == []
        assert alert["causes"] == []

    def test_save_alert_db_error_is_contained(self):
        import backend.data_pipeline.rtm_consumer as mod

        alert = {"time_id": 1, "timestamp": "bad-date", "alert_type": "t", "details": "d"}
        with patch.object(
            mod, "pymysql", MagicMock(connect=MagicMock(side_effect=RuntimeError("no db")))
        ):
            mod.save_alert_to_mysql(alert)  # must not raise


class _StubDetector:
    """Stub AnomalyDetector with configurable predictions."""

    def __init__(self, results):
        self.session = object()
        self._results = list(results)
        self._i = 0

    def predict(self, row):
        res = self._results[min(self._i, len(self._results) - 1)]
        self._i += 1
        return res


def _run_rtm_main(detector_results, rows, detector_factory=None):
    import backend.data_pipeline.rtm_consumer as mod

    consumer = MagicMock()
    consumer.__iter__.return_value = iter([_msg(r) for r in rows])
    producer = MagicMock()

    if detector_factory is None:
        detector_factory = lambda: _StubDetector(detector_results)  # noqa: E731

    with patch.object(mod, "AnomalyDetector", detector_factory), patch.object(
        mod, "connect_to_kafka", return_value=(consumer, producer)
    ), patch.object(mod, "log_prediction") as log_pred, patch.object(
        mod, "save_alert_to_mysql"
    ) as save_alert:
        mod.main()
    return producer, log_pred, save_alert


class TestRtmConsumerMain:
    def test_buffer_fills_before_window_is_processed(self):
        rows = [_sensor_row(Time=i) for i in range(5)]
        producer, log_pred, save_alert = _run_rtm_main([(0, [])], rows)
        # window of 5 -> only the 5th message is processed and forwarded
        assert producer.send.call_count == 1
        topic, kwargs = producer.send.call_args.args[0], producer.send.call_args.kwargs
        assert topic == "sensors-processed"
        sent = kwargs["value"]
        assert "Vibration_roll_mean" in sent
        assert "Power_Consumption_roll_std" in sent
        log_pred.assert_called_once()
        save_alert.assert_not_called()

    def test_anomaly_publishes_alert_and_saves_to_db(self):
        rows = [_sensor_row(Time=i) for i in range(5)]
        producer, log_pred, save_alert = _run_rtm_main([(-1, ["vibration"])], rows)
        # 1 data send + 1 alert send
        topics = [c.args[0] for c in producer.send.call_args_list]
        assert topics == ["sensors-processed", "alerts"]
        alert = producer.send.call_args_list[1].kwargs["value"]
        assert alert["alert_type"] == "Anomaly Detected"
        assert alert["causes"] == ["vibration"]
        save_alert.assert_called_once()

    def test_duplicate_causes_are_not_re_alerted(self):
        rows = [_sensor_row(Time=i) for i in range(6)]
        producer, log_pred, save_alert = _run_rtm_main([(-1, ["vibration"])], rows)
        alert_sends = [c for c in producer.send.call_args_list if c.args[0] == "alerts"]
        assert len(alert_sends) == 1  # second anomaly suppressed

    def test_processing_error_is_contained(self):
        rows = [_sensor_row(Time=i) for i in range(5)]

        failing = MagicMock()
        failing.session = object()
        failing.predict.side_effect = RuntimeError("detector exploded")
        producer, log_pred, save_alert = _run_rtm_main(
            None, rows, detector_factory=lambda: failing
        )
        # prediction failure is logged, no alert is published, loop completes
        data_sends = [c for c in producer.send.call_args_list if c.args[0] == "sensors-processed"]
        assert len(data_sends) == 1  # the 5-row window is forwarded before predict fails
        save_alert.assert_not_called()
        log_pred.assert_not_called()

    def test_main_returns_when_detector_cannot_load(self):
        import backend.data_pipeline.rtm_consumer as mod

        stub = MagicMock()
        stub.session = None
        with patch.object(mod, "AnomalyDetector", return_value=stub), patch.object(
            mod, "connect_to_kafka"
        ) as ck:
            mod.main()
        ck.assert_not_called()


# ---------------------------------------------------------------------------
# backend/data_pipeline/dvr_consumer.py (module-level loop)
# ---------------------------------------------------------------------------


def _poll_batch(messages):
    out = []
    for m in messages:
        if isinstance(m, bytes):
            out.append(_msg(m))  # raw (possibly invalid) JSON payload
        else:
            out.append(_msg(json.dumps(m).encode("utf-8")))
    return {"sensors-raw": out}


def _processed_frame():
    """A processed frame like DVRProcessor.run_all_checks would return."""
    return pd.DataFrame(
        {
            "Time": np.array([1, 2], dtype=np.int64),
            "Power_Consumption": np.array([5500.0, 9500.5], dtype=np.float64),
            "Power_Consumption_Corrected": np.array([np.nan, 6000.5], dtype=np.float64),
            "Data_Corrected": np.array([False, True], dtype=bool),
            "all_rules_pass": np.array([True, False], dtype=bool),
            "Vibration": np.array([0.9, 1.1], dtype=np.float64),
        }
    )


def _import_dvr_consumer(poll_side_effects, processed_df):
    """Import dvr_consumer with fully mocked Kafka/processor/metrics.

    The module runs its main loop at import time; the second poll raises
    KeyboardInterrupt to terminate the loop, which propagates out of the
    import (the loop has no surrounding try)."""
    consumer = MagicMock()
    consumer.poll.side_effect = poll_side_effects
    producer = MagicMock()

    stub_processor = MagicMock()
    stub_processor.run_all_checks.return_value = processed_df
    audit = MagicMock()

    metrics_mocks = {
        "start_metrics_server": MagicMock(),
        "record_dvr_validation": MagicMock(),
        "record_dvr_correction": MagicMock(),
    }

    captured = {}
    with patch("kafka.KafkaConsumer", return_value=consumer), patch(
        "kafka.KafkaProducer", return_value=producer
    ), patch("backend.ml.dvr_processor.DVRProcessor", lambda: stub_processor), patch(
        "backend.core.metrics.start_metrics_server", metrics_mocks["start_metrics_server"]
    ), patch(
        "backend.core.metrics.record_dvr_validation", metrics_mocks["record_dvr_validation"]
    ), patch(
        "backend.core.metrics.record_dvr_correction", metrics_mocks["record_dvr_correction"]
    ), patch(
        "backend.core.audit_logger.get_audit_logger", return_value=audit
    ):
        try:
            importlib.import_module("backend.data_pipeline.dvr_consumer")
        except KeyboardInterrupt:
            pass
    captured.update(
        consumer=consumer,
        producer=producer,
        audit=audit,
        **metrics_mocks,
    )
    return captured


class TestDvrConsumerScript:
    def test_batch_flow_validate_correct_lineage_commit(self):
        batch = _poll_batch(
            [
                {"Time": 1, "Vibration": 0.9, "Power_Consumption": 5500.0},
                b"{not json",  # invalid message must be skipped
                {"Time": 2, "Vibration": 1.1, "Power_Consumption": 9500.5},
            ]
        )
        cap = _import_dvr_consumer([batch, KeyboardInterrupt], _processed_frame())

        sends = cap["producer"].send.call_args_list
        assert len(sends) == 2  # invalid JSON skipped
        first = sends[0].args[1]
        assert first["Time"] == 1
        assert isinstance(first["Data_Corrected"], bool)  # numpy bool -> bool
        assert first["_data_lineage"]["source"] == "sensors-raw"
        assert first["_data_lineage"]["processing_service"] == "dvr-consumer"
        assert first["_data_lineage"]["corrections_applied"] is False

        second = sends[1].args[1]
        assert second["_data_lineage"]["corrections_applied"] is True
        # corrected power value is applied back onto the record
        assert second["Power_Consumption"] == pytest.approx(6000.5)
        # audit trail written for the corrected record
        cap["audit"].log_data_change.assert_called_once()
        audit_kwargs = cap["audit"].log_data_change.call_args.kwargs
        assert audit_kwargs["record_id"] == "2"
        assert audit_kwargs["field_name"] == "Power_Consumption"
        assert audit_kwargs["algorithm_id"] == "WLS"

        cap["producer"].flush.assert_called_once()
        cap["consumer"].commit.assert_called_once()
        assert cap["record_dvr_validation"].call_count >= 1
        cap["record_dvr_correction"].assert_called_with("wls_reconciliation")

    def test_empty_poll_loops_then_exits_on_interrupt(self):
        cap = _import_dvr_consumer([{}, {}, KeyboardInterrupt], _processed_frame())
        cap["producer"].send.assert_not_called()
        cap["consumer"].commit.assert_not_called()

    def test_processing_error_does_not_commit(self):
        batch = _poll_batch([{"Time": 1, "Vibration": 0.9, "Power_Consumption": 5500.0}])
        broken = MagicMock()
        broken.run_all_checks.side_effect = RuntimeError("pca exploded")
        # reuse helper with a broken processor
        consumer = MagicMock()
        consumer.poll.side_effect = [batch, KeyboardInterrupt]
        producer = MagicMock()
        with patch("kafka.KafkaConsumer", return_value=consumer), patch(
            "kafka.KafkaProducer", return_value=producer
        ), patch(
            "backend.ml.dvr_processor.DVRProcessor", lambda: broken
        ), patch("backend.core.metrics.start_metrics_server"), patch(
            "backend.core.metrics.record_dvr_validation"
        ), patch("backend.core.metrics.record_dvr_correction"), patch(
            "backend.core.audit_logger.get_audit_logger", return_value=MagicMock()
        ):
            try:
                importlib.import_module("backend.data_pipeline.dvr_consumer")
            except KeyboardInterrupt:
                pass
        producer.send.assert_not_called()
        consumer.commit.assert_not_called()

    def test_init_failure_exits_with_error(self):
        with patch(
            "kafka.KafkaConsumer", side_effect=RuntimeError("no broker reachable")
        ), patch("backend.core.metrics.start_metrics_server"):
            with pytest.raises(SystemExit):
                importlib.import_module("backend.data_pipeline.dvr_consumer")
