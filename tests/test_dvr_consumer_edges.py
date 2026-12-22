"""
Additional behavioral branches for the dvr_consumer module-level loop:
empty-batch-after-invalid-JSON, all-rules-pass batches without corrections,
numpy -> native JSON type conversion, and the audit-skip paths.
Reuses the same mock harness contract as tests/test_rtm_dvr_consumers.py.
"""
import importlib
import json
from unittest.mock import MagicMock, patch

import numpy as np
import pandas as pd
import pytest


def _msg(payload: bytes):
    m = MagicMock()
    m.value = payload
    return m


def _poll_batch(messages):
    out = []
    for m in messages:
        if isinstance(m, bytes):
            out.append(_msg(m))
        else:
            out.append(_msg(json.dumps(m).encode("utf-8")))
    return {"sensors-raw": out}


def _import_dvr_consumer(poll_side_effects, processed_df):
    """Import dvr_consumer with fully mocked Kafka/processor/metrics.

    The module runs its main loop at import time; the next poll raising
    KeyboardInterrupt terminates the loop (propagates out of the import)."""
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


class TestDvrConsumerBranchEdges:
    def test_batch_of_only_invalid_json_processes_nothing(self):
        """All messages invalid -> buffer stays empty -> no processing/commit."""
        cap = _import_dvr_consumer(
            [_poll_batch([b"{not json", b"still not json"]), KeyboardInterrupt],
            pd.DataFrame({"all_rules_pass": [True]}),  # never reached
        )
        cap["producer"].send.assert_not_called()
        cap["producer"].flush.assert_not_called()
        cap["consumer"].commit.assert_not_called()
        cap["record_dvr_validation"].assert_not_called()

    def test_all_rules_pass_batch_without_corrections(self):
        """Healthy batch: no rule failures, no corrections, no audit writes;
        numpy scalars must be converted to native JSON types."""
        frame = pd.DataFrame(
            {
                "Time": np.array([1, 2], dtype=np.int64),
                "Power_Consumption": np.array([5500.0, 5600.5], dtype=np.float64),
                "Vibration": np.array([0.9, 1.0], dtype=np.float64),
                "all_rules_pass": np.array([True, True], dtype=bool),
            }
        )
        cap = _import_dvr_consumer(
            [_poll_batch([{"Time": 1}, {"Time": 2}]), KeyboardInterrupt], frame
        )
        sends = cap["producer"].send.call_args_list
        assert len(sends) == 2
        first = sends[0].args[1]
        assert isinstance(first["Time"], int)          # np.integer -> int
        assert isinstance(first["Power_Consumption"], float)  # np.floating -> float
        assert isinstance(first["all_rules_pass"], bool)      # np.bool_ -> bool
        assert first["_data_lineage"]["corrections_applied"] is False
        # no rule failures and no corrections recorded
        cap["record_dvr_correction"].assert_not_called()
        cap["audit"].log_data_change.assert_not_called()
        cap["consumer"].commit.assert_called_once()

    def test_correction_without_corrected_column_skips_audit_value_log(self):
        """Data_Corrected present but no Power_Consumption_Corrected column:
        the WLS overwrite and the audit value-log are skipped, while the
        correction metric and lineage flag still reflect the correction."""
        frame = pd.DataFrame(
            {
                "Time": np.array([7], dtype=np.int64),
                "Power_Consumption": np.array([9100.0], dtype=np.float64),
                "Vibration": np.array([1.2], dtype=np.float64),
                "all_rules_pass": np.array([False], dtype=bool),
                "Data_Corrected": np.array([True], dtype=bool),
            }
        )
        cap = _import_dvr_consumer(
            [_poll_batch([{"Time": 7}]), KeyboardInterrupt], frame
        )
        first = cap["producer"].send.call_args_list[0].args[1]
        # Power_Consumption is untouched (no corrected column available)
        assert first["Power_Consumption"] == pytest.approx(9100.0)
        assert first["_data_lineage"]["corrections_applied"] is True
        cap["record_dvr_correction"].assert_called_once_with("wls_reconciliation")
        cap["audit"].log_data_change.assert_not_called()
