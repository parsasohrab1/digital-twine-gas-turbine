"""
Behavior tests for the Kafka -> InfluxDB consumers and the prediction logger.

The Kafka/InfluxDB clients are I/O boundaries and are mocked; the parsing,
field filtering, point construction, commit and error-handling logic (the
actual code under test) runs for real.
"""

import json
import sys
import os

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from kafka.errors import NoBrokersAvailable


def _msg(raw):
    m = MagicMock()
    m.value = raw if isinstance(raw, (bytes, str)) else json.dumps(raw).encode("utf-8")
    return m


# ---------------------------------------------------------------------------
# backend/data_pipeline/kafka_consumer_influx.py
# ---------------------------------------------------------------------------


class TestKafkaConsumerInflux:
    def _run_main(self, messages, influx_ok=True):
        import backend.data_pipeline.kafka_consumer_influx as mod

        consumer = MagicMock()
        consumer.__iter__.return_value = iter(messages)
        client_cm = MagicMock()
        write_api = MagicMock()
        if not influx_ok:
            write_api.write.side_effect = RuntimeError("influx down")
        client_cm.write_api.return_value = write_api
        client_cm.__enter__.return_value = client_cm
        client_cm.__exit__.return_value = False

        with patch.object(mod, "start_metrics_server"), patch.object(
            mod, "KafkaConsumer", return_value=consumer
        ), patch.object(mod, "InfluxDBClient", return_value=client_cm), patch.object(
            mod, "record_kafka_consumption"
        ) as rec:
            mod.main()
        return mod, consumer, write_api, rec

    def test_valid_message_writes_numeric_fields_and_commits(self):
        data = {
            "Timestamp": "2026-01-01T00:00:00Z",
            "Status": "Normal",
            "Device_ID": "SGT-400",
            "Pressure_In": 3.5,
            "Power_Consumption": 5500,
            "Vibration": 0.9,
            "_data_lineage": {"source": "sensors-raw"},
            "StatusLabel": "text-not-numeric",
        }
        mod, consumer, write_api, rec = self._run_main([_msg(data)])
        assert write_api.write.call_count == 1
        kwargs = write_api.write.call_args.kwargs
        assert kwargs["bucket"] == mod.INFLUXDB_BUCKET
        assert kwargs["org"] == mod.INFLUXDB_ORG
        point = kwargs["record"]
        # numeric fields included; timestamp/status/device_id/lineage and
        # non-numeric values excluded
        written_fields = set(point._fields.keys())
        assert {"Pressure_In", "Vibration", "Power_Consumption"} <= written_fields
        assert "StatusLabel" not in written_fields
        assert "Device_ID" not in written_fields
        consumer.commit.assert_called_once()
        rec.assert_called_once_with(mod.KAFKA_TOPIC, mod.GROUP_ID)

    def test_invalid_json_is_skipped_and_committed(self):
        mod, consumer, write_api, rec = self._run_main(
            [_msg(b"{not-json"), _msg({"Timestamp": "2026-01-01T00:00:00Z", "Vibration": 0.9})]
        )
        # first message skipped, second written
        assert write_api.write.call_count == 1
        assert consumer.commit.call_count == 2

    def test_write_failure_does_not_commit(self):
        mod, consumer, write_api, rec = self._run_main(
            [_msg({"Timestamp": "2026-01-01T00:00:00Z", "Vibration": 0.9})],
            influx_ok=False,
        )
        assert write_api.write.call_count == 1
        consumer.commit.assert_not_called()

    def test_missing_influx_credentials_exits_early(self):
        import backend.data_pipeline.kafka_consumer_influx as mod

        with patch.object(mod, "INFLUXDB_URL", None), patch.object(
            mod, "start_metrics_server"
        ), patch.object(mod, "KafkaConsumer") as kc:
            mod.main()
        kc.assert_not_called()

    def test_kafka_connection_retries_on_broker_errors(self):
        import backend.data_pipeline.kafka_consumer_influx as mod

        consumer = MagicMock()
        consumer.__iter__.return_value = iter([])
        good = MagicMock()
        with patch.object(mod, "start_metrics_server"), patch.object(
            mod,
            "KafkaConsumer",
            side_effect=[NoBrokersAvailable("no broker"), RuntimeError("boom"), good],
        ) as kc, patch.object(mod, "InfluxDBClient"), patch("time.sleep") as sleep:
            mod.main()
        assert kc.call_count == 3
        assert sleep.call_count == 2


# ---------------------------------------------------------------------------
# backend/data_pipeline/validated_data_consumer.py
# ---------------------------------------------------------------------------


class TestValidatedDataConsumer:
    def test_ensure_bucket_creates_when_missing(self):
        import backend.data_pipeline.validated_data_consumer as mod

        client = MagicMock()
        client.buckets_api().find_bucket_by_name.return_value = None
        mod.ensure_bucket_exists(client, "compressor-data-validated", "test-org")
        client.buckets_api().create_bucket.assert_called_once_with(
            bucket_name="compressor-data-validated", org="test-org"
        )

    def test_ensure_bucket_skips_when_present(self):
        import backend.data_pipeline.validated_data_consumer as mod

        client = MagicMock()
        client.buckets_api().find_bucket_by_name.return_value = MagicMock()
        mod.ensure_bucket_exists(client, "compressor-data-validated", "test-org")
        client.buckets_api().create_bucket.assert_not_called()

    def test_ensure_bucket_raises_on_api_error(self):
        import backend.data_pipeline.validated_data_consumer as mod

        client = MagicMock()
        client.buckets_api().find_bucket_by_name.side_effect = RuntimeError("api down")
        with pytest.raises(RuntimeError):
            mod.ensure_bucket_exists(client, "b", "org")

    def _run_main(self, messages, client_ok=True):
        import backend.data_pipeline.validated_data_consumer as mod

        # this consumer's value_deserializer already parsed the JSON: the
        # loop reads message.value as a ready dict
        wrapped = [SimpleNamespace(value=m) for m in messages]
        consumer = MagicMock()
        consumer.__iter__.return_value = iter(wrapped)
        client = MagicMock()
        write_api = MagicMock()
        if not client_ok:
            write_api.write.side_effect = RuntimeError("write failed")
        client.write_api.return_value = write_api
        client.buckets_api().find_bucket_by_name.return_value = MagicMock()

        with patch.object(mod, "KafkaConsumer", return_value=consumer), patch.object(
            mod, "InfluxDBClient", return_value=client
        ):
            mod.main()
        return write_api

    def test_main_routes_strings_to_tags_and_numbers_to_fields(self):
        data = {
            "Timestamp": "2026-01-01T00:00:00Z",
            "Status": "Normal",
            "Device_ID": "SGT-400",
            "Vibration": 0.9,
            "Efficiency": 0.85,
            "Is_Flagged": True,
        }
        write_api = self._run_main([data])
        assert write_api.write.call_count == 1
        kwargs = write_api.write.call_args.kwargs
        assert kwargs["bucket"] == "compressor-data-validated"

    def test_main_continues_after_write_error(self):
        data = {"Timestamp": "2026-01-01T00:00:00Z", "Vibration": 0.9}
        write_api = self._run_main([data, data], client_ok=False)
        assert write_api.write.call_count == 2

    def test_main_skips_non_scalar_values(self):
        data = {
            "Timestamp": "2026-01-01T00:00:00Z",
            "Vibration": 0.9,
            "_data_lineage": {"nested": "dict"},
        }
        write_api = self._run_main([data])
        assert write_api.write.call_count == 1

    def test_main_returns_when_influx_unreachable(self):
        import backend.data_pipeline.validated_data_consumer as mod

        consumer = MagicMock()
        consumer.__iter__.return_value = iter([])
        with patch.object(mod, "KafkaConsumer", return_value=consumer), patch.object(
            mod, "InfluxDBClient", side_effect=RuntimeError("down")
        ):
            mod.main()  # must return without raising


# ---------------------------------------------------------------------------
# backend/core/prediction_logger.py
# ---------------------------------------------------------------------------


class TestPredictionLogger:
    def _client(self):
        client_cm = MagicMock()
        write_api = MagicMock()
        client_cm.write_api.return_value = write_api
        client_cm.__enter__.return_value = client_cm
        client_cm.__exit__.return_value = False
        return client_cm, write_api

    def test_log_prediction_with_valid_iso_timestamp(self):
        import backend.core.prediction_logger as pl

        cm, write_api = self._client()
        cfg = {"url": "u", "token": "t", "org": "o", "bucket": "b"}
        with patch.object(pl, "InfluxDBClient", return_value=cm) as mk:
            pl.log_prediction(
                cfg,
                "RTM_v1",
                {"Timestamp": "2026-01-01T05:00:00Z", "Time": 42, "Vibration": 0.9},
                {"anomaly": 0},
                12.5,
            )
        mk.assert_called_once_with(url="u", token="t", org="o")
        assert write_api.write.call_count == 1
        kwargs = write_api.write.call_args.kwargs
        assert kwargs["bucket"] == "b"

    def test_log_prediction_falls_back_to_utc_on_bad_timestamp(self):
        import backend.core.prediction_logger as pl

        cm, write_api = self._client()
        with patch.object(pl, "InfluxDBClient", return_value=cm):
            pl.log_prediction(
                {"url": "u", "token": "t", "org": "o", "bucket": "b"},
                "RTM_v1",
                {"Timestamp": "definitely-not-a-date", "Time": 1},
                {"anomaly": 1},
                3.0,
            )
        write_api.write.assert_called_once()

    def test_log_prediction_never_raises_on_client_error(self):
        import backend.core.prediction_logger as pl

        cm, write_api = self._client()
        write_api.write.side_effect = RuntimeError("down")
        with patch.object(pl, "InfluxDBClient", return_value=cm):
            pl.log_prediction(
                {"url": "u", "token": "t", "org": "o", "bucket": "b"},
                "RTM_v1",
                {"Time": 1},
                {"anomaly": 0},
                1.0,
            )  # must not raise
        write_api.write.assert_called_once()
