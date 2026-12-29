# SGT400 local deployment (isolated demo)

The profile binds HTTP ports to loopback, has a distinct Compose project, and does not enable physical controller commands. The master dataset is generated/synthetic replay, not field telemetry.

1. Create .env from .env.example with project-specific database, JWT, Grafana and Influx credentials. Keep them untracked.
2. Set SGT400_INFLUX_PASSWORD in the shell via a private generated secret. Choose Docker Desktop's disk storage drive before pulling.
3. From the repository root in PowerShell:

       $compose = @('-p','sgt400official','-f','docker-compose.yml','-f','docker-compose.sgt400-local.yml')
       docker compose @compose pull --ignore-buildable
       docker compose @compose build backend
       docker compose @compose up -d --no-build
       docker compose @compose ps -a

Build the shared app image once. Importer and initial PdM runner are one-shot jobs; Exited (0) is expected. All ongoing services need health and data verification.

4. Run the frontend:

       cd frontend
       npm ci
       $env:VITE_API_BASE_URL = 'http://localhost:15000/api'
       $env:VITE_SOCKET_URL = 'http://localhost:15000'
       npm run dev -- --host 127.0.0.1 --port 5192 --strictPort

| Service | Local address |
|---|---|
| Dashboard | http://localhost:5192 |
| Backend | http://localhost:15000 |
| Metrics | http://localhost:18000/metrics |
| Grafana | http://localhost:13000 |
| Prometheus | http://localhost:19090 |
| InfluxDB | http://localhost:18086 |
| MySQL | 127.0.0.1:13307 |
| MLflow | http://localhost:15001 |
| Kafka | Compose network only, kafka:9092 |

Guest access is restricted to an explicit GET-only demo allowlist. The flag defaults off outside this profile. Control, write, and user-management endpoints remain authenticated. Keep physical writes disabled.

## Verify data after replay and prediction-window warmup

    docker compose @compose exec -T backend python scripts/verify_sgt400_stack.py

The checker reports database counts, Kafka offsets, Influx measurement counts, Prometheus targets and metrics, Grafana datasource and dashboard information, API records, and MLflow runs. Empty/missing data is not success; alarms may legitimately be absent if no anomaly is detected.

To populate MLflow with historical repository validation evidence, not new training results:

    docker compose @compose exec -T backend python scripts/verify_sgt400_stack.py --import-validation-evidence

Import is idempotent by source-report SHA256; validation provenance distinguishes public data from synthetic project data. Inspect actual stack evidence before declaring it operational.


### Optional legacy DART model limitation

The bundled DART ONNX artifact defines five numeric input columns, whereas the
repository predictor lists eight sensor features. The model contains no feature-order
metadata and its training contract could not be located. The endpoint deliberately
returns HTTP 503 / MODEL_CONTRACT_MISMATCH rather than guessing feature order or
inventing a prediction. This is separate from the operating DVR reconciliation,
RUL, RTO and PdM services. Restore the authenticated training-time feature and target
contract (or train a documented replacement) before enabling DART inference.
