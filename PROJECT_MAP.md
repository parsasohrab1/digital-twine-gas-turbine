# Project structure and navigation

Start here when locating any code, data, service configuration, or test.

| Area | Folder | What belongs here |
|---|---|---|
| Backend application | `backend/` | Python application modules and shared runtime code |
| HTTP API service | `backend/api/` | Flask app, routes, API endpoints and request handling |
| Backend core | `backend/core/` | Authentication, configuration, database, metrics, logging and shared services |
| Data pipeline | `backend/data_pipeline/` | Kafka producers/consumers, streaming, database import and PdM batch pipeline |
| ML and Digital Twin | `backend/ml/` | Predictors, DVR, RTM, RTO, RUL and digital-twin logic |
| OPC UA | `backend/opcua/` | OPC UA client integration |
| Frontend | `frontend/` | React/Vite source, assets, tests and build output |
| Historical source data | `data/raw/` | Original UCI source files; see `data/README.md` |
| Synthetic/combined dataset | `datasets/` | Generated `MASTER_DATASET.csv`; see `datasets/README.md` |
| Model files | `artifacts/` | ONNX, pickle/joblib models and scalers |
| Model/test results | `results/` and `scripts/results/` | Validation outputs and experiment comparisons |
| Kafka | `kafka/` | Kafka-specific local files and certificates (`kafka/certs/`) |
| MySQL | `mysql/` | MySQL initialization SQL (`mysql/init/`) |
| InfluxDB | `influxdb/` | InfluxDB service notes; persistent data is in Docker volume `influxdb_data` |
| MLflow | `mlflow/` | MLflow service notes; persistent data is in Docker volume `mlflow_data` |
| Prometheus | `prometheus/` | `prometheus.yml` scrape configuration |
| Grafana | `grafana/` | Provisioning and dashboard JSON files |
| Tests | `tests/` | Unit, module, edge and integration tests |
| Scripts | `scripts/` | Dataset generation, import, training, validation and utilities |
| Research | `research/` | Research-only code and experiments |
| Notebooks | `notebooks/` | Jupyter analysis and validation notebooks |
| Documentation | `docs/` | Architecture, setup, standards and subsystem guides |
| Windows operations | `operations/windows/` | Start/stop, Docker setup and CI verification scripts |

## Runtime and infrastructure entry points

- `docker-compose.yml` is the single source of truth for service definitions, networks, ports, mounts and named volumes. It remains in the repository root so `docker compose` works without extra flags.
- `Dockerfile`, `entrypoint.sh`, `.env`, `.env.example`, `requirements*.txt` and `pytest.ini` remain in the root because Docker, Compose, Python packaging and pytest use these conventional locations.
- Never place credentials in source folders. `.env` is local and ignored by Git; use `.env.example` as the safe variable-name reference.
- Docker-managed persistent data is not stored as ordinary project files. Inspect it through the relevant service or Docker volumes; do not delete volumes to clean up the repository.

## Data classification

- `data/raw/`: source/historical records downloaded from public datasets.
- `datasets/MASTER_DATASET.csv`: prepared/generated project dataset used by the current pipeline. It is not live telemetry from a physical turbine.
- `results/` and `artifacts/`: derived outputs and trained model files, not raw source data.
