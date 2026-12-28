# InfluxDB

- Service definition, ports and token/org/bucket variables: root `docker-compose.yml` and `.env`.
- Writers and query integration: `backend/data_pipeline/kafka_consumer_influx.py`, `backend/core/`.
- Persistent time-series storage: Docker named volume `influxdb_data`; this folder holds service documentation/configuration, not the live database files.
