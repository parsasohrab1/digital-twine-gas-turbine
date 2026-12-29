# backend/api/routes/data_routes.py
import logging
import time
from flask import Blueprint, jsonify, current_app, request
from influxdb_client import InfluxDBClient
from influxdb_client.rest import ApiException
from backend.core.database import CompressorDatabase
from backend.core.auth import require_auth
from backend.core.metrics import record_api_metrics
import pymysql

data_bp = Blueprint("data_routes", __name__)


@data_bp.route("/get_live_data", methods=["GET"])
@require_auth
def get_live_data():
    """
    Retrieve data points from InfluxDB.
    For this demo, instead of a time range, we'll fetch the latest N records.
    """
    start_time = time.time()
    config = current_app.config
    # We will ignore the 'start' and 'stop' parameters for now
    # and always fetch the last 500 records as a sample.

    try:
        with InfluxDBClient(
            url=config["INFLUXDB_URL"],
            token=config["INFLUXDB_TOKEN"],
            org=config["INFLUXDB_ORG"],
        ) as client:
            query_api = client.query_api()

            # --- THIS IS THE FIX ---
            # This new query ignores the time range and just gets the most recent data points.
            flux_query = f'''
                from(bucket: "{config["INFLUXDB_BUCKET"]}")
                |> range(start: 0)
                |> filter(fn: (r) => r["_measurement"] == "compressor_metrics")
                |> sort(columns: ["_time"], desc: true)
                |> limit(n: 500)
                |> sort(columns: ["_time"])
            '''

            tables = query_api.query(flux_query, org=config["INFLUXDB_ORG"])

            results = [
                {
                    "time": record.get_time().isoformat(),
                    "field": record.get_field(),
                    "value": record.get_value(),
                }
                for table in tables
                for record in table.records
            ]
            
            # Record metrics
            duration = time.time() - start_time
            record_api_metrics("GET", "/get_live_data", 200, duration)
            
            return jsonify(results)

    except Exception as e:
        duration = time.time() - start_time
        record_api_metrics("GET", "/get_live_data", 500, duration)
        logging.error(f"Unexpected error in /get_live_data: {e}")
        return jsonify({"error": "An internal server error occurred"}), 500


@data_bp.route("/get_all_data", methods=["GET"])
@require_auth
def get_all_data():
    db = None
    config = current_app.config
    try:
        db = CompressorDatabase(**config["DB_CONFIG"], table="compressor_data")
        if not db.connect():
            raise ConnectionError("Failed to connect to database")
        if not db.load_data():
            raise ValueError("Failed to load data")
        return jsonify(db._data)
    except (pymysql.Error, ConnectionError) as e:
        logging.error(f"Database connection error in /get_all_data: {e}")
        return jsonify(
            {"error": "Service unavailable: Could not connect to database"}
        ), 503
    except ValueError as e:
        logging.error(f"Data loading error in /get_all_data: {e}")
        return jsonify({"error": f"Bad request: {e}"}), 400
    except Exception as e:
        logging.error(f"Unexpected error in /get_all_data: {e}")
        return jsonify({"error": "An internal server error occurred"}), 500
    finally:
        if db:
            db.close()


# ===== Persist and Expose Validated DVR Data ======
@data_bp.route("/dvr/latest", methods=["GET"])
@require_auth
def get_latest_validated_data():
    """
    Fetches the latest validated records from the DVR module via InfluxDB.
    Accepts a 'limit' query parameter to specify the number of records.
    """
    config = current_app.config
    # Fetch 'limit' from query parameters, default to 10.
    # Also add a simple validation to keep the number reasonable.
    try:
        limit = int(request.args.get("limit", 10))
        if not 1 <= limit <= 100:
            limit = 10  # Reset to default if out of bounds
    except (ValueError, TypeError):
        limit = 10  # Reset to default if not a valid integer

    # The name of the new bucket for validated data.
    validated_bucket = "compressor-data-validated"

    try:
        with InfluxDBClient(
            url=config["INFLUXDB_URL"],
            token=config["INFLUXDB_TOKEN"],
            org=config["INFLUXDB_ORG"],
        ) as client:
            query_api = client.query_api()

            # This Flux query fetches the latest data and pivots it into a more
            # API-friendly format (one JSON object per timestamp).
            flux_query = f'''
                from(bucket: "{validated_bucket}")
                  |> range(start: -1h) 
                  |> filter(fn: (r) => r["_measurement"] == "validated_sensors")
                  |> sort(columns: ["_time"], desc: true)
                  |> limit(n: {limit})
                  |> pivot(rowKey:["_time"], columnKey: ["_field"], valueColumn: "_value")
            '''

            logging.info(f"Executing Flux query on bucket '{validated_bucket}'")
            tables = query_api.query(flux_query, org=config["INFLUXDB_ORG"])

            # Convert query result to a list of dictionaries
            results = [record.values for table in tables for record in table.records]

            return jsonify(results)

    except ApiException as e:
        logging.error(f"InfluxDB API Error in /dvr/latest: {e.body}")
        return jsonify(
            {
                "error": f"Service unavailable: Could not connect to InfluxDB bucket '{validated_bucket}'"
            }
        ), 503
    except Exception as e:
        logging.error(f"Unexpected error in /dvr/latest: {e}")
        return jsonify({"error": "An internal server error occurred"}), 500


@data_bp.get("/real-time")
@require_auth
def get_latest_replay_snapshot():
    """Latest finite readings from the replay stream, with explicit provenance."""
    import json
    import math

    start_time = time.monotonic()
    config = current_app.config
    try:
        with InfluxDBClient(
            url=config["INFLUXDB_URL"],
            token=config["INFLUXDB_TOKEN"],
            org=config["INFLUXDB_ORG"],
            timeout=8000,
        ) as client:
            bucket = json.dumps(config["INFLUXDB_BUCKET"])
            query = (
                f"from(bucket: {bucket}) |> range(start: -2m)"
                ' |> filter(fn: (r) => r._measurement == "compressor_metrics")'
                ' |> group(columns: ["_field"]) |> last()'
            )
            records = [r for t in client.query_api().query(query) for r in t.records]
        readings = {}
        for r in records:
            value = r.get_value()
            timestamp = r.get_time()
            if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
                field = r.get_field()
                if field not in readings or timestamp > readings[field][0]:
                    readings[field] = (timestamp, value)
        latest = max((v[0] for v in readings.values()), default=None)
        record_api_metrics("GET", "/real-time", 200, time.monotonic() - start_time)
        return jsonify({
            "status": "available" if readings else "unavailable",
            "source": "influxdb_replay",
            "simulation": True,
            "timestamp": latest.isoformat() if latest else None,
            "signals": {k: v[1] for k, v in readings.items()},
        })
    except Exception:
        record_api_metrics("GET", "/real-time", 503, time.monotonic() - start_time)
        logging.exception("Replay snapshot unavailable")
        return jsonify({"status": "unavailable", "simulation": True, "signals": {}}), 503


@data_bp.get("/series")
@require_auth
def get_replay_series():
    """Bounded, single-channel historical values; never fabricate absent samples."""
    import json
    import math
    import re
    field = request.args.get("field", "Pressure_In")
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,63}", field):
        return jsonify({"error": "Invalid field"}), 400
    config = current_app.config
    try:
        with InfluxDBClient(url=config["INFLUXDB_URL"], token=config["INFLUXDB_TOKEN"],
                            org=config["INFLUXDB_ORG"], timeout=8000) as client:
            query = (
                f'from(bucket: {json.dumps(config["INFLUXDB_BUCKET"])}) |> range(start: -10m)'
                ' |> filter(fn: (r) => r._measurement == "compressor_metrics"'
                f' and r._field == {json.dumps(field)})'
                ' |> group() |> sort(columns: ["_time"], desc: true) |> limit(n: 120)'
                ' |> sort(columns: ["_time"])'
            )
            rows = []
            for table in client.query_api().query(query):
                for record in table.records:
                    value = record.get_value()
                    if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
                        rows.append({"time": record.get_time().isoformat(), "value": value})
        return jsonify({"field": field, "source": "influxdb_replay", "simulation": True,
                        "records": rows, "status": "available" if rows else "unavailable"})
    except Exception:
        logging.exception("Replay series unavailable")
        return jsonify({"status": "unavailable", "simulation": True, "records": []}), 503


@data_bp.get("/operations")
@require_auth
def get_operations():
    """Read-only, bounded evidence for system pages; no Docker socket or credentials."""
    import datetime
    import requests
    from kafka import KafkaConsumer
    result = {"source": "runtime_service_probes", "simulation": True,
              "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
              "services": {}, "counts": {}, "alarms": None, "metrics": {}, "kafka_offsets": None}
    config = current_app.config
    # All destinations and SQL statements are fixed, never supplied by a caller.
    for name, url in {
        "Grafana": "http://grafana:3000/api/health",
        "Prometheus": "http://prometheus:9090/-/ready",
        "InfluxDB": "http://influxdb:8086/health",
        "MLflow": "http://mlflow:5000/health",
    }.items():
        try:
            response = requests.get(url, timeout=2)
            result["services"][name] = "up" if response.ok else "down"
        except requests.RequestException:
            result["services"][name] = "unavailable"
    result["services"]["Backend API"] = "up"
    try:
        with pymysql.connect(**config["DB_CONFIG"], cursorclass=pymysql.cursors.DictCursor,
                             connect_timeout=3, read_timeout=4) as conn:
            with conn.cursor() as cursor:
                for table in ("compressor_data", "alarms", "rul_predictions", "rto_suggestions", "prediction_logs"):
                    cursor.execute("SELECT COUNT(*) AS count FROM " + table)
                    result["counts"][table] = cursor.fetchone()["count"]
                cursor.execute("SELECT id, time_id, timestamp, alert_type, details, urgency, acknowledged "
                               "FROM alarms ORDER BY timestamp DESC, id DESC LIMIT 100")
                result["alarms"] = cursor.fetchall()
        result["services"]["MySQL"] = "up"
    except Exception:
        result["services"]["MySQL"] = "unavailable"
        logging.exception("Operations database probe unavailable")
    try:
        response = requests.get("http://prometheus:9090/api/v1/targets", timeout=3)
        response.raise_for_status()
        for target in response.json()["data"]["activeTargets"]:
            name = target.get("labels", {}).get("job")
            if name:
                result["services"][name] = target.get("health", "unknown")
        for metric in ("sum(kafka_messages_produced_total)", "sum(kafka_messages_consumed_total)",
                       "sum(dvr_validations_total)", "sum(rtm_prediction_latency_seconds_count)",
                       "sum(rto_suggestions_generated_total)"):
            response = requests.get("http://prometheus:9090/api/v1/query", params={"query": metric}, timeout=2)
            response.raise_for_status()
            vector = response.json()["data"]["result"]
            if vector:
                import math
                value = float(vector[0]["value"][1])
                if math.isfinite(value):
                    result["metrics"][metric] = value
    except Exception:
        logging.exception("Operations metrics probe unavailable")
    consumer = None
    try:
        from kafka import TopicPartition
        import os
        consumer = KafkaConsumer(bootstrap_servers=os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092"),
                                 request_timeout_ms=4000, api_version_auto_timeout_ms=2000,
                                 enable_auto_commit=False)
        topics = consumer.topics()
        offsets = {}
        for name in ("sensors-raw", "sensors-validated", "sensors-processed", "alerts", "rto-suggestions"):
            if name in topics:
                partitions = consumer.partitions_for_topic(name) or set()
                if partitions:
                    offsets[name] = sum(consumer.end_offsets([TopicPartition(name, part) for part in partitions]).values())
        result["kafka_offsets"] = offsets
        result["services"]["Kafka"] = "up"
    except Exception:
        result["services"]["Kafka"] = "unavailable"
        logging.exception("Operations Kafka probe unavailable")
    finally:
        if consumer is not None:
            consumer.close(autocommit=False)
    return jsonify(result)
