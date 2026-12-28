# Kubernetes deployment (local judging environment)

Namespace: `gas-turbine` (k3d single-node cluster, 4 GiB RAM).

## Verified running workloads
- `gas-turbine-frontend` Deployment: 1/1 Ready; ClusterIP Service port 80 -> container port 8000.
- `influxdb` Deployment: 1/1 Ready; health endpoint returned HTTP 200 during the latest check.
- Frontend image: `gas-turbine-frontend:local`, built from `frontend/dist` with `k8s/frontend.Dockerfile` and imported into the k3d node's containerd image store.

## Other workloads / limitations
- MySQL 8.0 image was pulled and its data directory initialized, but the Pod did not pass readiness during the latest check; do not treat MySQL as available.
- Backend API is responding on the Windows host at `http://localhost:5000/`, but its Kubernetes Pod was scaled back to zero after the cluster became unresponsive during image pulling.
- Kafka, Prometheus, Grafana, and MLflow Deployments exist in the namespace but are scaled to zero; they are not operational.
- This cluster is resource constrained. The project `.env` is absent; `.env.example` contains placeholders. Do not use placeholder credentials as deployment secrets.
- The InfluxDB and MySQL manifests/state have not yet been converted into durable, reviewed deployment configuration in this repository. Do not treat the separate `dof-demo` namespace as this product.

## Local access
Run `kubectl port-forward -n gas-turbine service/gas-turbine-frontend 8180:80`, then open:
- http://localhost:8180/
- http://localhost:8180/evidence.html

Run `kubectl port-forward -n gas-turbine service/influxdb 8086:8086`, then open:
- http://localhost:8086/health
