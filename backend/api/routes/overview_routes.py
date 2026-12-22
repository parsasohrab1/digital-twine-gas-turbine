# backend/api/routes/overview_routes.py

import logging
import os

from flask import Blueprint, jsonify

# Create a Blueprint
overview_bp = Blueprint("overview_routes", __name__)


@overview_bp.route("/overview", methods=["GET"])
def get_system_overview():
    """
    Provides a high-level overview of the system's status.

    Fail-closed and honest by design:
    - ``model_status`` reflects the real loading state of the production
      models (no stubs).
    - KPI values (efficiency, vibration) are served only when the InfluxDB
      data source is actually reachable; otherwise they are omitted and
      ``status`` is ``unavailable``.
    - ``simulation`` is always true while the pipeline streams the simulated
      dataset, so the UI can label the numbers accordingly. Mock values are
      never presented as live data.
    """
    model_status = {}
    try:
        from backend.ml.rtm_module import AnomalyDetector

        model_status["rtm_anomaly_detector"] = AnomalyDetector().get_status()
    except Exception as e:
        logging.error(f"Overview model probe failed (rtm): {e}")
        model_status["rtm_anomaly_detector"] = {"model_loaded": False}
    try:
        from backend.core.config import RUL_MODEL_PATH, RTO_MODEL_PATH
        from backend.ml.base_predictor import BasePredictor

        model_status["pdm_rul_predictor"] = BasePredictor(RUL_MODEL_PATH).get_status()
        model_status["rto_optimizer"] = BasePredictor(RTO_MODEL_PATH).get_status()
    except Exception as e:
        logging.error(f"Overview model probe failed: {e}")
        model_status.setdefault("pdm_rul_predictor", {"model_loaded": False})
        model_status.setdefault("rto_optimizer", {"model_loaded": False})

    kpis = {}
    data_source = "unavailable"
    influx_url = os.getenv("INFLUXDB_URL")
    influx_token = os.getenv("INFLUXDB_TOKEN")
    influx_org = os.getenv("INFLUXDB_ORG")
    influx_bucket = os.getenv("INFLUXDB_BUCKET")
    if influx_url and influx_token and influx_org and influx_bucket:
        try:
            from influxdb_client import InfluxDBClient

            flux = (
                f'from(bucket: "{influx_bucket}")'
                " |> range(start: -1h)"
                ' |> filter(fn: (r) => r._measurement == "compressor_metrics")'
                " |> last()"
            )
            with InfluxDBClient(url=influx_url, token=influx_token, org=influx_org) as client:
                tables = client.query_api().query(flux)
                values = {rec.get_field(): rec.get_value() for t in tables for rec in t.records}
            if values:
                data_source = "influxdb"
                if "Efficiency" in values:
                    kpis["efficiency"] = values["Efficiency"]
                if "Vibration" in values:
                    kpis["vibration"] = values["Vibration"]
        except Exception as e:
            logging.warning(f"Overview: InfluxDB unavailable ({e}); KPIs omitted")

    all_models_loaded = all(s.get("model_loaded", False) for s in model_status.values())
    status = "Normal" if (all_models_loaded and data_source != "unavailable") else "unavailable"
    return jsonify({
        "status": status,
        "data_source": data_source,
        "simulation": True,  # pipeline currently streams the simulated dataset
        "model_status": model_status,
        **kpis,
    })
