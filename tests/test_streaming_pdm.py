"""
Behavior tests for the DB->Kafka streamer, the CSV Kafka producer and the
PDM batch runner (InfluxDB fetch -> ONNX RUL prediction -> persistence).

External systems (Kafka, MySQL, InfluxDB, ONNX runtime) are mocked; the data
flow, retry, timestamping and error-handling logic runs for real.
"""

import json
import sys
import os

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import numpy as np
import pytest
from kafka.errors import NoBrokersAvailable


# ---------------------------------------------------------------------------
# backend/data_pipeline/db_streamer.py
# ---------------------------------------------------------------------------


class TestDbStreamer:
    def test_create_kafka_producer_retries_then_succeeds(self):
        import backend.data_pipeline.db_streamer as mod

        producer = MagicMock()
        with patch.object(
            mod, "KafkaProducer", side_effect=[NoBrokersAvailable("down"), producer]
        ) as kp, patch.object(mod.time, "sleep") as sleep:
            result = mod.create_kafka_producer()
        assert result is producer
        assert kp.call_count == 2
        assert sleep.call_count == 1

    def test_create_kafka_producer_recovers_from_generic_error(self):
        import backend.data_pipeline.db_streamer as mod

        producer = MagicMock()
        with patch.object(
            mod, "KafkaProducer", side_effect=[ValueError("bad config"), producer]
        ), patch.object(mod.time, "sleep"):
            assert mod.create_kafka_producer() is producer

    def test_stream_aborts_when_database_load_fails(self):
        import backend.data_pipeline.db_streamer as mod

        db = MagicMock()
        db.connect.return_value = True
        db.load_data.return_value = False
        with patch.object(mod, "start_metrics_server"), patch.object(
            mod, "CompressorDatabase", return_value=db
        ), patch.object(mod, "create_kafka_producer") as ck:
            mod.stream_data_from_db()
        ck.assert_not_called()

    def test_stream_updates_timestamps_and_closes_on_send_error(self):
        import backend.data_pipeline.db_streamer as mod

        db = MagicMock()
        db.connect.return_value = True
        db.load_data.return_value = True
        db.total_records = 1
        record = {"Time": 1, "Vibration": 0.9, "Timestamp": "old"}
        db._data = [record]

        producer = MagicMock()
        # first send OK, second loop iteration fails -> except -> finally close
        producer.send.side_effect = [None, RuntimeError("broker down")]

        with patch.object(mod, "start_metrics_server"), patch.object(
            mod, "CompressorDatabase", return_value=db
        ), patch.object(mod, "create_kafka_producer", return_value=producer), patch.object(
            mod, "record_kafka_production"
        ) as rec, patch.object(mod.time, "sleep"):
            mod.stream_data_from_db()

        assert producer.send.call_count == 2
        sent_record = producer.send.call_args_list[0].kwargs["value"]
        assert sent_record["Timestamp"].endswith("Z")
        assert "T" in sent_record["Timestamp"]  # ISO live timestamp
        rec.assert_called_once()
        producer.close.assert_called_once()
        db.close.assert_called_once()


# ---------------------------------------------------------------------------
# backend/data_pipeline/kafka_producer.py
# ---------------------------------------------------------------------------


class TestKafkaCsvProducer:
    def test_create_producer_success_and_failure(self):
        import backend.data_pipeline.kafka_producer as mod

        producer = MagicMock()
        with patch.object(mod, "KafkaProducer", return_value=producer):
            assert mod.create_producer("localhost:9092") is producer
        with patch.object(mod, "KafkaProducer", side_effect=RuntimeError("down")):
            assert mod.create_producer("localhost:9092") is None

    def test_stream_data_sends_each_row_and_flushes(self, tmp_path):
        import backend.data_pipeline.kafka_producer as mod

        csv = tmp_path / "sensors.csv"
        csv.write_text("Vibration,Power_Consumption\n0.9,5500\n1.1,5600\n")
        producer = MagicMock()
        with patch.object(mod.time, "sleep"):
            mod.stream_data(producer, str(csv), "sensors-raw")
        assert producer.send.call_count == 2
        first = producer.send.call_args_list[0]
        assert first.args[0] == "sensors-raw"
        assert first.kwargs["value"]["Vibration"] == 0.9
        producer.flush.assert_called_once()

    def test_stream_data_missing_file_is_logged_not_raised(self):
        import backend.data_pipeline.kafka_producer as mod

        producer = MagicMock()
        mod.stream_data(producer, "/nonexistent/file.csv", "sensors-raw")
        producer.send.assert_not_called()

    def test_stream_data_send_error_is_contained(self, tmp_path):
        import backend.data_pipeline.kafka_producer as mod

        csv = tmp_path / "sensors.csv"
        csv.write_text("Vibration\n0.9\n")
        producer = MagicMock()
        producer.send.side_effect = RuntimeError("broker down")
        with patch.object(mod.time, "sleep"):
            mod.stream_data(producer, str(csv), "sensors-raw")  # must not raise


# ---------------------------------------------------------------------------
# backend/data_pipeline/pdm_batch.py
# ---------------------------------------------------------------------------


def _influx_client_mock(tables):
    client_cm = MagicMock()
    query_api = MagicMock()
    query_api.query.return_value = tables
    client_cm.query_api.return_value = query_api
    client_cm.__enter__.return_value = client_cm
    client_cm.__exit__.return_value = False
    return client_cm


class TestPdmBatch:
    def test_fetch_raises_when_no_tables(self):
        import backend.data_pipeline.pdm_batch as mod

        with patch.object(mod, "InfluxDBClient", return_value=_influx_client_mock([])):
            with pytest.raises(ValueError, match="Not enough data"):
                mod.fetch_latest_sensor_data_sequence(5)

    def test_fetch_raises_when_fewer_rows_than_window(self):
        import backend.data_pipeline.pdm_batch as mod

        table = MagicMock()
        table.records = [MagicMock() for _ in range(3)]
        with patch.object(mod, "InfluxDBClient", return_value=_influx_client_mock([table])):
            with pytest.raises(ValueError):
                mod.fetch_latest_sensor_data_sequence(5)

    def test_fetch_returns_dataframe_when_enough_rows(self):
        import backend.data_pipeline.pdm_batch as mod

        recs = [SimpleNamespace(values={"Vibration": 0.9, "_time": i}) for i in range(5)]
        table = MagicMock()
        table.records = recs
        with patch.object(mod, "InfluxDBClient", return_value=_influx_client_mock([table])):
            df = mod.fetch_latest_sensor_data_sequence(5)
        assert len(df) == 5

    def test_save_prediction_to_mysql_success(self):
        import backend.data_pipeline.pdm_batch as mod

        conn = MagicMock()
        cursor = MagicMock()
        conn.cursor.return_value.__enter__.return_value = cursor
        with patch.object(mod, "pymysql", connect=MagicMock(return_value=conn)) as pm:
            pm.connect.return_value = conn
            mod.save_prediction_to_mysql(1234.5)
        assert cursor.execute.call_count == 2  # DELETE + INSERT
        conn.commit.assert_called_once()
        conn.close.assert_called_once()

    def test_save_prediction_to_mysql_error_is_raised(self):
        import backend.data_pipeline.pdm_batch as mod

        with patch.object(mod.pymysql, "connect", side_effect=RuntimeError("no db")):
            with pytest.raises(RuntimeError):
                mod.save_prediction_to_mysql(10.0)

    def test_log_rul_to_influxdb_success(self):
        import backend.data_pipeline.pdm_batch as mod

        client = _influx_client_mock([])
        write_api = MagicMock()
        client.write_api.return_value = write_api
        with patch.object(mod, "InfluxDBClient", return_value=client):
            mod.log_rul_to_influxdb(777.0)
        assert write_api.write.call_count == 1

    def test_log_rul_to_influxdb_never_raises(self):
        import backend.data_pipeline.pdm_batch as mod

        client = MagicMock()
        client.__enter__.side_effect = RuntimeError("down")
        with patch.object(mod, "InfluxDBClient", return_value=client):
            mod.log_rul_to_influxdb(777.0)  # must not raise

    def test_main_end_to_end_prediction_flow(self):
        import backend.data_pipeline.pdm_batch as mod

        # ONNX session mock: one input named "X", shape (1, 5, 3)
        session = MagicMock()
        inp = MagicMock()
        inp.name = "X"
        inp.shape = [None, 5, 3]
        session.get_inputs.return_value = [inp]
        session.run.return_value = [[[432.1]]]

        scaler = MagicMock()
        scaler.get_feature_names_out.return_value = ["Vibration", "Power_Consumption", "Efficiency"]
        scaler.transform.return_value = np.full((5, 3), 0.1)

        df = MagicMock(columns=["Vibration", "Power_Consumption", "Efficiency"])
        df.__getitem__.return_value = "features-df"

        with patch.object(mod.ort, "InferenceSession", return_value=session), patch.object(
            mod, "pickle", load=MagicMock(return_value=scaler)
        ), patch.object(
            mod, "fetch_latest_sensor_data_sequence", return_value=df
        ) as fetch, patch.object(
            mod, "save_prediction_to_mysql"
        ) as save_mysql, patch.object(
            mod, "log_rul_to_influxdb"
        ) as log_influx:
            mod.main()

        fetch.assert_called_once_with(5)
        save_mysql.assert_called_once_with(432.1)
        log_influx.assert_called_once_with(432.1)
        # reshape must produce (1, window, features)
        sent = session.run.call_args.args[1]["X"]
        assert sent.shape == (1, 5, 3)

    def test_main_error_is_contained(self):
        import backend.data_pipeline.pdm_batch as mod

        with patch.object(mod.ort, "InferenceSession", side_effect=RuntimeError("no model")):
            mod.main()  # critical logged, no raise
