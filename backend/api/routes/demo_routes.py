"""Public, fixed illustrative SGT-400 dashboard fixtures. No plant or command access."""
from flask import Blueprint, Flask, jsonify
from datetime import datetime, timezone
from math import sin
import os

demo_bp = Blueprint("twin_demo", __name__)
# A fixed historical example, never stamped with the current time or called live data.
_SAMPLE_TIME = "2024-01-01T00:00:00Z"
_FIXTURES = {
    "dvr": [{"_time": _SAMPLE_TIME, "Pressure_In": 1.0, "Temperature_In": 20,
             "Pressure_Out": 9.0, "all_rules_pass": True, "Data_Corrected": False}],
    "rul": {"prediction_time": _SAMPLE_TIME, "rul_value": 28},
    "rto": {"generated_at": _SAMPLE_TIME, "validated": False,
            "validation_status": "example_only",
            "suggestion_text": "Illustrative advisory: review data quality before optimization."},
    "pdm": {"prediction_time": _SAMPLE_TIME,
            "recommendations": [{"id": "example-1", "component": "System",
                                 "action": "Example inspection checklist review",
                                 "urgency": "Illustrative only"}]},
}


# Independent illustrative signal generator. These are design examples, not OEM
# setpoints, measurements, calibrated health scores or maintenance predictions.
_COMPONENT_MODEL = {
    "inlet": (("temperature", "°C", 20, 2), ("pressure", "bar", 1.0, .03), ("flow", "kg/s", 45, 2)),
    "comp1": (("temperature", "°C", 90, 4), ("pressure", "bar", 2.5, .15), ("vibration", "mm/s", 2.1, .25)),
    "comp2": (("temperature", "°C", 310, 8), ("pressure", "bar", 9, .4), ("vibration", "mm/s", 2.3, .3)),
    "combustion": (("temperature", "°C", 850, 20), ("pressure", "bar", 8.5, .25), ("temperature_spread", "°C", 12, 2)),
    "turbine1": (("temperature", "°C", 720, 15), ("shaft_speed", "rpm", 7000, 120), ("vibration", "mm/s", 2.4, .3)),
    "turbine2": (("temperature", "°C", 520, 12), ("shaft_speed", "rpm", 4500, 90), ("vibration", "mm/s", 2.1, .2)),
    "exhaust": (("temperature", "°C", 440, 10), ("pressure", "bar", 1.05, .03), ("flow", "kg/s", 45, 2)),
    "shaft": (("temperature", "°C", 75, 3), ("shaft_speed", "rpm", 4500, 90), ("vibration", "mm/s", 1.8, .2)),
    "bearings": (("temperature", "°C", 65, 3), ("vibration", "mm/s", 1.5, .2), ("oil_pressure", "bar", 3.2, .15)),
}


def component_snapshot(now=None):
    now = now or datetime.now(timezone.utc)
    phase = now.timestamp() / 12.0
    rows = {}
    for index, (component, specs) in enumerate(_COMPONENT_MODEL.items()):
        channels = {}
        deviation = abs(sin(phase + index * .7))
        for offset, (name, unit, center, amplitude) in enumerate(specs):
            value = center + amplitude * sin(phase + index * .7 + offset * .8)
            channels[name] = {"value": round(value, 3), "unit": unit}
        rows[component] = {
            "channels": channels,
            # This is a synthetic indicator, not failure probability or plant health.
            "simulation_health": round(100 - 8 * deviation, 1),
        }
    return {"generated_at": now.isoformat(), "components": rows}


@demo_bp.get("/components")
def live_components():
    response = jsonify(mode="demo", source="synthetic_live_model", read_only=True,
                       plant_data=False, data=component_snapshot())
    response.headers["Cache-Control"] = "no-store"
    return response


@demo_bp.get("/<module>")
def demo_module(module):
    if module not in _FIXTURES:
        return jsonify(error="Unknown demo module"), 404
    response = jsonify(mode="demo", source="static_synthetic_fixture",
                       read_only=True, plant_data=False, data=_FIXTURES[module])
    response.headers["Cache-Control"] = "no-store"
    return response


def create_demo_app():
    """Isolated preview backend: no auth, database, Kafka, OPC-UA or control imports."""
    app = Flask(__name__)
    app.register_blueprint(demo_bp, url_prefix="/api/demo")
    return app


if __name__ == "__main__":
    create_demo_app().run(host=os.getenv("DEMO_BIND", "127.0.0.1"), port=5181, debug=False)
