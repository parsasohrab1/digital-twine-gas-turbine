# Edge Computing Module Dockerfile

FROM python:3.11-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    g++ \
    curl \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --system --gid 10001 appuser \
    && useradd --system --uid 10001 --gid appuser --create-home appuser

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY edge/ ./edge/
COPY artifacts/ ./artifacts/

RUN mkdir -p /app/edge_data \
    && chown -R appuser:appuser /app

ENV PYTHONPATH=/app \
    EDGE_MODE=auto \
    EDGE_RTM_ENABLED=true \
    EDGE_DVR_ENABLED=true \
    EDGE_ALERTS_ENABLED=true \
    CLOUD_SYNC_ENABLED=true \
    CLOUD_SYNC_INTERVAL=60 \
    ENABLE_EQUIPMENT_WRITE=false \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

USER appuser

EXPOSE 8080

CMD ["python", "-m", "edge.main"]
