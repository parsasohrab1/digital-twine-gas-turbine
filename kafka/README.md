# Kafka

Kafka is defined as the `kafka` service in the root `docker-compose.yml`.

- Producers and consumers: `backend/data_pipeline/` (`kafka_producer.py`, `db_streamer.py`, `kafka_consumer_influx.py`, and the consumer modules).
- Shared Kafka client/security code: `backend/core/kafka_ssl.py`.
- Certificate generation: `scripts/generate_kafka_certs.sh`.
- Local certificate output/mount: `kafka/certs/` (development certificates only; keep generated private keys out of Git).
- Broker data is inside the Kafka container unless a persistent volume is explicitly configured in Compose. Do not assume it is a host folder.
