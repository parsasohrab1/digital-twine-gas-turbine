# Prometheus

- Main scrape configuration: `prometheus/prometheus.yml`.
- Service, port and persistent TSDB volume: root `docker-compose.yml` (`prometheus_data`).
- Targets are container service names on the Compose network; check `Status > Targets` in the UI or `/api/v1/targets`.
- UI: `http://localhost:9090/`.
