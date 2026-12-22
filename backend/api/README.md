# HTTP API service

This directory contains the Flask API application and HTTP route modules.

- Application entry point: `app.py` (`backend.api.app:app`).
- Route modules: `routes/`.
- Shared authentication/configuration/database/metrics helpers: `../core/`.
- Docker service and published port: `backend`, `http://localhost:5000/`, configured in root `docker-compose.yml`.
- API tests: `../../tests/` (especially `test_*routes*.py` and `test_api_analysis_governance.py`).
