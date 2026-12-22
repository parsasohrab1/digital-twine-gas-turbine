# Backend

- HTTP API: `api/`.
- Shared services and infrastructure adapters: `core/`.
- Kafka/database/InfluxDB data movement: `data_pipeline/`.
- ML and Digital Twin algorithms: `ml/`.
- Industrial protocol integration: `opcua/`.

The API is a backend module, not a separate top-level source tree. The container/service is named `backend` in root `docker-compose.yml`.
