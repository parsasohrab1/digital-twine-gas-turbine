# Data pipeline

- `db_streamer.py`: reads prepared records and publishes streaming messages to Kafka.
- `kafka_producer.py`: shared Kafka producer utilities.
- `kafka_consumer_influx.py`: consumes Kafka records and writes time-series data to InfluxDB.
- `dvr_consumer.py`: data validation/reconciliation consumer.
- `rtm_consumer.py`: real-time monitoring consumer.
- `rto_consumer.py`: real-time optimization consumer.
- `pdm_batch.py`: predictive-maintenance batch pipeline.
- `validated_data_consumer.py`: validated stream consumer.

Compose service commands are declared in the root `docker-compose.yml`.
