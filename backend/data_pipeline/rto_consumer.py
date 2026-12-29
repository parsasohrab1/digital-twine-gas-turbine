# backend/data_pipeline/rto_consumer.py

import os
import json
import logging
import time
import math
import numpy as np
import pandas as pd
import onnxruntime as ort
import pymysql
import pickle

# Add KafkaProducer
from kafka import KafkaConsumer, KafkaProducer

try:  # kafka-python < 3.0
    from kafka.errors import NoBrokersAvailable
except ImportError:  # kafka-python >= 3.0 renamed the error
    from kafka.errors import BrokerNotAvailableError as NoBrokersAvailable
from dotenv import load_dotenv
from backend.core import config
from backend.ml.digital_twin import DigitalTwin
from influxdb_client import InfluxDBClient
from typing import Optional, Dict, Tuple

# --- 1. Setup Logging and Load Env ---
load_dotenv()
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger("RTO_Consumer")

# --- 2. Use Config Variables ---
DB_CONFIG = {
    "host": os.getenv("DB_HOST"),
    "port": int(os.getenv("DB_PORT", 3306)),
    "user": os.getenv("DB_USER"),
    "password": os.getenv("DB_PASSWORD"),
    "database": os.getenv("DB_DATABASE"),
}

# Operational envelope for RTO outputs (project-defined hard limits).
LOAD_FACTOR_MIN = float(config.RTO_CONSTRAINTS["LOAD_FACTOR_MIN"])
LOAD_FACTOR_MAX = float(config.RTO_CONSTRAINTS["LOAD_FACTOR_MAX"])

# Validation statuses published to Kafka / stored in the DB so downstream
# consumers can trace exactly how an RTO suggestion was produced.
STATUS_VALIDATED = "validated"
STATUS_REJECTED = "rejected"
STATUS_NOT_VALIDATED = "not_validated"
STATUS_INVALID_OUTPUT = "invalid_rto_output"


def save_suggestion_to_mysql(suggestion: str):
    # This function remains unchanged
    logger.info(f"Saving suggestion: '{suggestion}' to MySQL...")
    conn = None
    try:
        conn = pymysql.connect(**DB_CONFIG)
        with conn.cursor() as cursor:
            cursor.execute("DELETE FROM rto_suggestions")
            sql = "INSERT INTO rto_suggestions (suggestion_text) VALUES (%s)"
            cursor.execute(sql, (suggestion,))
        conn.commit()
        logger.info("✅ Suggestion saved successfully.")
    except Exception as e:
        logger.error(f"❌ Failed to save suggestion to MySQL: {e}")
        raise
    finally:
        if conn:
            conn.close()


def initialize_digital_twin() -> Optional[DigitalTwin]:
    """Initialize Digital Twin with historical data from InfluxDB."""
    try:
        influx_url = os.getenv("INFLUXDB_URL")
        influx_token = os.getenv("INFLUXDB_TOKEN")
        influx_org = os.getenv("INFLUXDB_ORG")
        influx_bucket = os.getenv("INFLUXDB_BUCKET")

        if not all([influx_url, influx_token, influx_org, influx_bucket]):
            logger.warning("InfluxDB config missing, Digital Twin will not be initialized")
            return None

        twin = DigitalTwin()

        # Fetch recent historical data for training
        with InfluxDBClient(url=influx_url, token=influx_token, org=influx_org) as client:
            query_api = client.query_api()
            flux_query = f'''
                from(bucket: "{influx_bucket}")
                  |> range(start: -7d)
                  |> filter(fn: (r) => r["_measurement"] == "compressor_metrics")
                  |> pivot(rowKey:["_time"], columnKey: ["_field"], valueColumn: "_value")
                  |> limit(n: 1000)
            '''

            tables = query_api.query(flux_query)

            records = []
            for table in tables:
                for record in table.records:
                    records.append(record.values)

            if records:
                df = pd.DataFrame(records)
                twin.initialize(df)
                logger.info("✅ Digital Twin initialized with historical data")
                return twin
            else:
                logger.warning("No historical data found for Digital Twin initialization")
                return None

    except Exception as e:
        logger.error(f"Failed to initialize Digital Twin: {e}")
        return None


def is_valid_rto_output(action_value, current_load_factor) -> Tuple[bool, str]:
    """
    Check the RTO model output is usable: finite and inside the operating
    envelope. Fail-closed: any NaN/Infinity/out-of-range output is rejected.
    """
    try:
        value = float(action_value)
        current = float(current_load_factor)
    except (TypeError, ValueError):
        return False, "RTO output or current load factor is not numeric"
    if not math.isfinite(value):
        return False, "RTO output is not finite (NaN/Infinity)"
    if not math.isfinite(current):
        return False, "Current load factor is not finite (NaN/Infinity)"
    if not LOAD_FACTOR_MIN <= value <= LOAD_FACTOR_MAX:
        return (
            False,
            f"RTO output {value:.3f} outside operating envelope "
            f"[{LOAD_FACTOR_MIN}, {LOAD_FACTOR_MAX}]",
        )
    return True, "RTO output within operating envelope"


def build_rto_suggestion(
    data_row: Dict,
    action_value,
    current_load_factor,
    digital_twin: Optional[DigitalTwin],
) -> Dict:
    """
    Build the RTO suggestion payload for one validated sensor message.

    Fail-closed contract:
    - Non-finite or out-of-envelope RTO outputs are published as
      ``invalid_rto_output`` with ``action_value=None`` (never as a usable
      setpoint).
    - A rejected suggestion is published as ``rejected`` with its original
      value; it is never replaced by an unvalidated fallback.
    - Without an initialized Digital Twin the status stays ``not_validated``;
      the suggestion is never marked validated.
    """
    data_row = dict(data_row or {})

    # 1. Validate the raw RTO output
    output_ok, output_message = is_valid_rto_output(action_value, current_load_factor)
    if not output_ok:
        logger.warning(f"⚠️ RTO output rejected: {output_message}")
        suggestion_text = (
            "RTO suggestion rejected: invalid model output "
            f"({output_message}). No action proposed."
        )
        payload = {
            "suggestion_text": suggestion_text,
            "generated_at": pd.Timestamp.now(tz="UTC").isoformat(),
            "validated": False,
            "validation_status": STATUS_INVALID_OUTPUT,
            "validation_message": output_message,
            "action_value": None,
            "current_load_factor": float(current_load_factor)
            if math.isfinite(float(current_load_factor))
            else None,
        }
        return payload

    action_value = float(action_value)

    # 2. Digital Twin validation
    if digital_twin is None or not getattr(digital_twin, "initialized", False):
        validated = False
        validation_status = STATUS_NOT_VALIDATED
        validation_message = "Digital Twin validation skipped (not initialized)"
        logger.warning(f"⚠️ {validation_message}")
        predicted_state = None
    else:
        proposed_action = {"Load_Factor": action_value}
        current_state = {
            "Pressure_In": data_row.get("Pressure_In", 0),
            "Temperature_In": data_row.get("Temperature_In", 0),
            "Flow_Rate": data_row.get("Flow_Rate", 0),
            "Load_Factor": current_load_factor,
            "Ambient_Temperature": data_row.get("Ambient_Temperature", 25),
        }

        predicted_state, is_safe, validation_message = digital_twin.simulate_action(
            current_state, proposed_action
        )

        if is_safe:
            validated = True
            validation_status = STATUS_VALIDATED
            logger.info(f"✅ Digital Twin validated action: {validation_message}")
            if predicted_state:
                logger.info(f"Predicted outcomes: {predicted_state}")
        else:
            # Rejected by the safety gate. No fallback substitution: the
            # suggestion is published as rejected with its original value so
            # nothing unvalidated can pass as approved.
            validated = False
            validation_status = STATUS_REJECTED
            logger.warning(f"⚠️ Digital Twin rejected action: {validation_message}")

    # 3. Human-readable suggestion text
    if validation_status == STATUS_VALIDATED:
        efficiency_gain = (action_value - current_load_factor) * 10
        suggestion_text = (
            f"Adjust Load Factor to {action_value:.2%} for a potential "
            f"efficiency gain of {efficiency_gain:.1f}%."
        )
        suggestion_text += f" [Digital Twin Validated: {validation_message}]"
    elif validation_status == STATUS_REJECTED:
        suggestion_text = (
            f"RTO suggested Load Factor {action_value:.2%} but the Digital Twin "
            f"rejected it ({validation_message}). No change proposed."
        )
    elif validation_status == STATUS_NOT_VALIDATED:
        suggestion_text = (
            f"RTO suggested Load Factor {action_value:.2%} "
            f"[{validation_message}]. Treat as unvalidated."
        )
    else:  # invalid output
        suggestion_text = (
            "RTO suggestion rejected: invalid model output "
            f"({output_message}). No action proposed."
        )

    payload = {
        "suggestion_text": suggestion_text,
        "generated_at": pd.Timestamp.now(tz="UTC").isoformat(),
        "validated": validated,
        "validation_status": validation_status,
        "validation_message": validation_message,
        "action_value": action_value,
        "current_load_factor": float(current_load_factor),
    }
    return payload


def process_message(
    data_row: Dict,
    session,
    scaler,
    input_name: str,
    digital_twin: Optional[DigitalTwin],
) -> Dict:
    """
    Run the full RTO inference + validation pipeline for one message and
    return the payload ready for Kafka/DB publication. Kept separate from the
    Kafka loop so the safety behavior is unit-testable without brokers.
    """
    df_point = pd.DataFrame([data_row])

    # Use feature list from config
    feature_names = scaler.get_feature_names_out()
    input_features_df = df_point[feature_names]

    input_scaled = scaler.transform(input_features_df).astype(np.float32)

    prediction = session.run(None, {input_name: input_scaled})[0]
    action_value = prediction[0][0]

    current_load_factor = data_row.get("Load_Factor", 0.8)

    payload = build_rto_suggestion(
        data_row, action_value, current_load_factor, digital_twin
    )

    # Data lineage + traceability
    payload["_data_lineage"] = {
        "source": "sensors-validated",
        "processing_service": "rto-consumer",
        "processed_at": pd.Timestamp.now(tz="UTC").isoformat(),
        "digital_twin_validated": bool(payload["validated"]),
        "validation_status": payload["validation_status"],
    }
    return payload


def publish_suggestion(producer, payload: Dict):
    """Persist the suggestion in MySQL and publish it to Kafka."""
    save_suggestion_to_mysql(payload["suggestion_text"])
    producer.send(config.KAFKA_RTO_SUGGESTIONS_TOPIC, value=payload)
    producer.flush()

    # Record metrics
    from backend.core.metrics import (
        record_rto_suggestion,
        record_kafka_production,
    )
    record_rto_suggestion()
    record_kafka_production(config.KAFKA_RTO_SUGGESTIONS_TOPIC)

    logger.info(
        f"✅ Suggestion sent to Kafka topic '{config.KAFKA_RTO_SUGGESTIONS_TOPIC}'."
    )


def main():
    from backend.core.metrics import start_metrics_server
    start_metrics_server(port=8000)
    # Initialize Digital Twin (FR-342)
    digital_twin = initialize_digital_twin()

    try:
        # Use Config Variables for Model Paths and Features
        logger.info(f"Loading RTO model from {config.RTO_MODEL_PATH}...")
        session = ort.InferenceSession(config.RTO_MODEL_PATH)
        input_name = session.get_inputs()[0].name

        logger.info(f"Loading scaler from {config.RTO_SCALER_PATH}...")
        with open(config.RTO_SCALER_PATH, "rb") as f:
            scaler = pickle.load(f)

    except Exception as e:
        logger.critical(f"❌ Failed to load model or scaler. Exiting. Error: {e}")
        return

    # --- Connect to Kafka Consumer & Producer ---
    consumer = None
    producer = None
    kafka_server = os.getenv("KAFKA_BROKER_URL", "kafka:9092")

    while not consumer or not producer:
        try:
            if not consumer:
                consumer = KafkaConsumer(
                    config.KAFKA_VALIDATED_TOPIC,
                    bootstrap_servers=[kafka_server],
                    auto_offset_reset="latest",
                    metadata_max_age_ms=10000,
                    value_deserializer=lambda x: json.loads(x.decode("utf-8")),
                )
                logger.info("✅ RTO Kafka Consumer connected.")

            if not producer:
                producer = KafkaProducer(
                    bootstrap_servers=[kafka_server],
                    value_serializer=lambda v: json.dumps(v).encode("utf-8"),
                )
                logger.info("✅ RTO Kafka Producer connected.")

        except NoBrokersAvailable:
            logger.warning("Could not connect to Kafka. Retrying...")
            time.sleep(5)

    logger.info("Listening for validated sensor data to generate optimizations...")
    for message in consumer:
        try:
            payload = process_message(
                message.value,
                session,
                scaler,
                input_name,
                digital_twin,
            )
            publish_suggestion(producer, payload)
        except KeyError as e:
            logger.warning(f"Skipping message due to missing feature: {e}")
        except Exception as e:
            logging.error(f"An error occurred in the RTO consumer loop: {e}")


if __name__ == "__main__":
    main()
