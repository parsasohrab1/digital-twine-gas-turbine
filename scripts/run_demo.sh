#!/usr/bin/env bash
# ============================================================
# Digital-Twine-Gas-Turbine — one-step demo launcher
# Simulation-only. Physical OPC-UA writes are rejected by
# default (OPCUA_PHYSICAL_WRITE_ENABLED=false in .env.example).
# Usage:
#   ./scripts/run_demo.sh            # full stack via docker compose
#   ./scripts/run_demo.sh --local    # backend only (no docker), models + API
# ============================================================
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

echo "== Digital-Twine-Gas-Turbine demo launcher =="
export OPCUA_PHYSICAL_WRITE_ENABLED="${OPCUA_PHYSICAL_WRITE_ENABLED:-false}"

if [ "${1:-}" = "--local" ]; then
    echo "[local mode] backend only (no docker, no MySQL/Kafka required)"
    # Without a reachable Kafka broker the SocketIO/Kafka listener greenlets
    # block the eventlet hub at import; TESTING=true skips them (models still
    # load lazily and /api/models still reports their status).
    export TESTING=true
    if [ ! -f .env ]; then cp .env.example .env; fi
    # auth.py checks JWT_SECRET_KEY at import time (before load_dotenv runs),
    # so the process env needs it explicitly in local mode.
    if [ -z "${JWT_SECRET_KEY:-}" ]; then
        ENVKEY=$(grep -E "^JWT_SECRET_KEY=" .env | cut -d= -f2- || true)
        if [ -n "$ENVKEY" ]; then export JWT_SECRET_KEY="$ENVKEY"; else
            export JWT_SECRET_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(48))')"
        fi
    fi
    python -m venv .venv-demo 2>/dev/null || true
    ./.venv-demo/bin/pip install -q pip >/dev/null 2>&1 || true
    bash scripts/install_backend_groups.sh || pip install -q -r requirements.txt
    PY=./.venv-demo/bin/python; [ -x "$PY" ] || PY=python
    echo "starting backend on http://127.0.0.1:5000 ..."
    "$PY" -m gunicorn --worker-class eventlet --workers 1 --bind 127.0.0.1:5000 backend.api.app:app &
    BACK=$!
    sleep 6
    curl -sf http://127.0.0.1:5000/ && echo " <- backend OK"
    echo "Login/DB-backed routes need the full stack (docker compose up -d)."
    echo "Safety: OPCUA_PHYSICAL_WRITE_ENABLED=false (all physical writes rejected)"
    wait $BACK
    exit 0
fi

echo "[full-stack mode] docker compose"
[ -f .env ] || { cp .env.example .env; echo ".env created from .env.example"; }
docker compose up -d --build
echo "waiting for backend health ..."
for i in $(seq 1 60); do
    curl -sf http://localhost:5000/ >/dev/null 2>&1 && break
    sleep 2
done
docker compose exec -T backend python scripts/init_demo_db.py
(cd frontend && npm ci --no-audit --no-fund && npm run dev) &
echo ""
echo "==================================================="
echo " Backend API : http://localhost:5000  (health: curl localhost:5000/)"
echo " Frontend UI : http://localhost:5173"
echo " Demo login  : demo_admin / DemoAdmin2026!   (DEMO ONLY - change it)"
echo " Safety      : OPCUA_PHYSICAL_WRITE_ENABLED=false -> physical writes rejected"
echo "==================================================="
wait
