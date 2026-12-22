# MLflow

- Service definition and tracking server command: root `docker-compose.yml`.
- Tracking integration: `backend/core/mlflow_tracker.py`.
- Persistent tracking database/artifacts: Docker named volume `mlflow_data` mounted at `/mlflow`.
- UI: `http://localhost:5001/`.
