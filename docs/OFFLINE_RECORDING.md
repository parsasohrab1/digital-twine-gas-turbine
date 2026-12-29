# Offline recording mode

The dashboard has an optional read-only localhost demonstration mode; it is not a plant connection.

1. Keep the normal Vite frontend listening on port 5192.
2. In the repository root run `python scripts/offline_replay.py --port 15003`.
3. Visit `http://localhost:5192/dashboard?offline=1`. Use `?offline=0` to return to the normal backend.
4. Optional: launch with `--capture` while the normal backend is available to save existing read-only model/operations evidence locally. The capture is ignored by Git.

The Python standard-library server replays up to 7200 original synthetic dataset rows in order, every two seconds, and reports original sample timestamp separately from playback timestamp. DVR checks use the existing pointwise and rate-of-change thresholds only; no statistical checks are inferred. RUL, vibration and RTO holdout artifacts are explicitly labeled as benchmark evidence, not a current SGT400 prognosis/advisory. Missing independent sensor mappings stay unavailable. Runtime service observations are not invented. Offline mode rejects writes and avoids live WebSocket and auth requests.

## Optional native observability (no Docker)

- Start the replay API first, then run `python scripts/offline_observability.py --port 15004` in another terminal.
- Run `python scripts/offline_observability.py --prepare <runtime-directory>` to generate the Prometheus scrape configuration and Grafana provisioning on a writable disk outside the repository.
- Start native Prometheus with `--config.file=<runtime-directory>/prometheus.yml --storage.tsdb.path=<runtime-directory>/prometheus-data --storage.tsdb.retention.time=1d --web.listen-address=127.0.0.1:19090`.
- Start native Grafana with `GF_SERVER_HTTP_ADDR=127.0.0.1`, `GF_SERVER_HTTP_PORT=13000`, `GF_PATHS_PROVISIONING=<runtime-directory>/provisioning`, `GF_PATHS_DATA=<runtime-directory>/grafana-data` and `GF_AUTH_ANONYMOUS_ENABLED=true`, `GF_AUTH_ANONYMOUS_ORG_ROLE=Viewer`. Set a unique admin password privately on first launch; never bind anonymous access to an external interface.
- View http://localhost:13000/d/sgt400-offline-system and http://localhost:13000/d/sgt400-offline-quality. The panels report measured local API performance and replay dataset signals, not live turbine operations or full Docker stack health.
- Prometheus readiness: http://localhost:19090/-/ready. Exporter: http://localhost:15004/metrics. The exporter omits unavailable measurements rather than inventing values.
