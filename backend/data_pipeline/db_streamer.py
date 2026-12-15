import os
import json
import time
import logging
import hashlib
import uuid
from kafka import KafkaProducer
from kafka.errors import NoBrokersAvailable, KafkaTimeoutError
from dotenv import load_dotenv
from datetime import datetime, timezone
from backend.core.database import CompressorDatabase
from backend.core.metrics import (
    record_kafka_production,
    start_metrics_server,
)

# --- Configuration and Logging Setup ---
load_dotenv()
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger("DatabaseStreamer")


def create_kafka_producer():
    """Establishes a connection to Kafka, retrying if necessary."""
    producer = None
    while not producer:
        try:
            producer = KafkaProducer(
                bootstrap_servers=os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092"),
                value_serializer=lambda v: json.dumps(v, default=str).encode("utf-8"),
                acks="all",
                retries=5,
                linger_ms=50,
                max_in_flight_requests_per_connection=1,
            )
            logger.info("✅ Kafka Producer connected successfully.")
            return producer
        except NoBrokersAvailable:
            logger.warning("Kafka broker not available. Retrying in 5 seconds...")
            time.sleep(5)
        except Exception as e:
            logger.critical(f"❌ Could not connect to Kafka: {e}")
            time.sleep(5)


def _send_with_backpressure(producer, topic, record, max_block_ms=5000):
    """Block when Kafka buffer is full instead of dropping silently."""
    future = producer.send(topic, value=record)
    try:
        future.get(timeout=max_block_ms / 1000.0)
    except KafkaTimeoutError:
        logger.warning("Kafka send timeout — applying backpressure sleep")
        time.sleep(1.0)
        future = producer.send(topic, value=record)
        future.get(timeout=max_block_ms / 1000.0)


def stream_data_from_db():
    """
    Replay dataset rows to Kafka as a simulation feed.
    Controlled by DATA_MODE / SIMULATION_* env vars — not a live plant ingest path.
    """
    data_mode = os.getenv("DATA_MODE", "simulation").lower()
    if data_mode not in ("simulation", "demo"):
        logger.error(
            "db_streamer is for simulation/demo only (DATA_MODE=%s). "
            "Use live ingest services for real plant data.",
            data_mode,
        )
        return

    try:
        start_metrics_server(port=8000)
    except Exception as e:
        logger.warning(f"Could not start metrics server: {e}")

    db_config = {
        "host": os.getenv("DB_HOST"),
        "port": int(os.getenv("DB_PORT", 3306)),
        "user": os.getenv("DB_USER"),
        "password": os.getenv("DB_PASSWORD"),
        "database": os.getenv("DB_DATABASE"),
    }

    interval = float(os.getenv("STREAM_INTERVAL_SECONDS", "2.0"))
    loop_forever = os.getenv("SIMULATION_LOOP_FOREVER", "true").lower() in (
        "1",
        "true",
        "yes",
    )
    max_loops = int(os.getenv("SIMULATION_MAX_LOOPS", "0"))  # 0 = unlimited when looping
    batch_size = int(os.getenv("STREAM_BATCH_SIZE", "500"))
    batch_id = str(uuid.uuid4())

    db = CompressorDatabase(**db_config)

    while not db.connect():
        logger.warning("Failed to connect to the database. Retrying in 5 seconds...")
        time.sleep(5)

    query = "SELECT * FROM compressor_data ORDER BY Time ASC"
    # Bound memory: stream via iter_records rather than SELECT * fetchall
    producer = create_kafka_producer()
    topic = os.getenv("KAFKA_RAW_TOPIC", "sensors-raw")

    logger.info(
        "Starting SIMULATION stream to '%s' (interval=%.2fs, loop_forever=%s, batch=%s)",
        topic,
        interval,
        loop_forever,
        batch_id,
    )

    loops = 0
    try:
        while True:
            loops += 1
            count = 0
            for record in db.iter_records(query=query, batch_size=batch_size):
                payload = dict(record)
                payload["Timestamp"] = (
                    datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
                )
                payload["_data_mode"] = data_mode
                payload["_ingestion_batch_id"] = batch_id
                payload["_data_lineage"] = {
                    "source_system": "db_streamer",
                    "source_mode": data_mode,
                    "ingestion_batch_id": batch_id,
                    "record_time": record.get("Time"),
                    "content_hash": hashlib.sha256(
                        json.dumps(record, default=str, sort_keys=True).encode()
                    ).hexdigest(),
                }
                _send_with_backpressure(producer, topic, payload)
                record_kafka_production(topic)
                count += 1
                if count % 50 == 0:
                    logger.info("Streamed %s records in loop %s", count, loops)
                time.sleep(interval)

            logger.info("✅ Finished loop %s (%s records).", loops, count)
            if not loop_forever:
                break
            if max_loops and loops >= max_loops:
                logger.info("Reached SIMULATION_MAX_LOOPS=%s — stopping.", max_loops)
                break
            logger.info("Restarting dataset replay (simulation mode)...")

    except Exception as e:
        logger.error(f"❌ An error occurred during streaming: {e}")
    finally:
        producer.flush()
        producer.close()
        db.close()


if __name__ == "__main__":
    stream_data_from_db()
