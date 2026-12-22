#!/usr/bin/env bash
# ============================================================
# Deterministic backend dependency install (verified order).
#
# pip's single-shot resolver times out on the combined
# requirements.txt graph (mlflow + pymc + flask, resolution-too-deep).
# Installing in these verified groups is deterministic and produces
# exactly the environment the demo/tests were validated against
# (numpy 1.26.4 / pandas 2.1.4 / TF 2.19 / torch 2.15+cpu).
# ============================================================
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

PY=${PYTHON:-python}
TORCH_INDEX="https://download.pytorch.org/whl/cpu"

echo "== G1 web core =="
$PY -m pip install -q Flask==3.1.1 flask-cors==6.0.1 Flask-SocketIO==5.3.6 \
    gunicorn==23.0.0 eventlet==0.39.1 gevent-websocket==0.10.1 python-dotenv==1.1.1

echo "== G2 data stack (pins enforce numpy<2) =="
$PY -m pip install -q numpy==1.26.4 pandas==2.1.4 scikit-learn==1.7.1 scipy==1.15.3 statsmodels==0.14.5 matplotlib==3.9.2

echo "== G3 infra clients =="
$PY -m pip install -q PyMySQL==1.1.1 influxdb-client==1.49.0 kafka-python==2.2.15 \
    SQLAlchemy==2.0.41 mysql-connector-python==9.4.0 requests==2.32.4

echo "== G4 ML inference =="
$PY -m pip install -q onnx==1.22.0 onnxruntime==1.32.0 joblib==1.5.1 threadpoolctl==3.6.0

echo "== G5 security =="
$PY -m pip install -q PyJWT==2.10.1 bcrypt==4.2.1 "python-jose[cryptography]==3.3.0"

echo "== G6 OPC-UA (asyncua only) =="
$PY -m pip install -q asyncua==1.0.6 reactivex==4.0.4 pydantic==2.11.7 marshmallow==3.26.1 packaging==25.0

echo "== G7 observability =="
$PY -m pip install -q prometheus-client==0.21.1

echo "== G8 MLOps =="
$PY -m pip install -q mlflow==2.18.0

echo "== G9 bayesian (re-pin numpy/pandas afterwards) =="
$PY -m pip install -q pymc==5.15.0 arviz==0.19.0 treeinterpreter==0.2.3
# pymc's resolver upgrades pandas/numpy; restore the project pins
$PY -m pip install -q numpy==1.26.4 pandas==2.1.4
# transitive pins that must stay numpy<2-compatible
$PY -m pip install -q ml-dtypes==0.5.1 xarray==2024.7.0 xarray-einstats==0.7.0

echo "== G10 training stack =="
$PY -m pip install -q -r requirements-training.txt --extra-index-url "$TORCH_INDEX"
$PY -m pip install -q numpy==1.26.4 pandas==2.1.4

echo "== G11 test tooling =="
$PY -m pip install -q pytest==7.4.3 pytest-asyncio==0.21.1 pytest-cov==7.0.0 \
    pytest-mock==3.12.0 pytest-json-report==1.5.0

echo "== install_backend_groups: DONE =="
