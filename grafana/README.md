# Grafana

- Provisioned dashboards: `grafana/dashboards/`.
- Datasource and dashboard provisioning: `grafana/provisioning/`.
- Persistent Grafana database/plugins: Docker named volume `grafana_data`.
- Service definition and admin environment variables: root `docker-compose.yml` and `.env`.
- UI: `http://localhost:3000/`.
