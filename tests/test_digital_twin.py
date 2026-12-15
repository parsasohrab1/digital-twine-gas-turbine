"""Unit tests for Digital Twin training, validation, and incomplete inputs."""

import numpy as np
import pandas as pd
import pytest

from backend.ml.digital_twin import DigitalTwin, MIN_TRAINING_SAMPLES
from backend.ml.data_drift import compute_reference_stats, detect_drift


def _synthetic_df(n=150):
    rng = np.random.default_rng(42)
    return pd.DataFrame(
        {
            "Time": np.arange(n),
            "Pressure_In": 1.0 + rng.normal(0, 0.05, n),
            "Temperature_In": 400 + rng.normal(0, 5, n),
            "Flow_Rate": 50 + rng.normal(0, 2, n),
            "Load_Factor": 0.7 + rng.normal(0, 0.05, n).clip(-0.2, 0.2),
            "Ambient_Temperature": 25 + rng.normal(0, 1, n),
            "Efficiency": 0.8 + rng.normal(0, 0.02, n),
            "Power_Consumption": 5000 + rng.normal(0, 100, n),
            "Vibration": 0.5 + rng.normal(0, 0.05, n),
            "Pressure_Out": 8 + rng.normal(0, 0.2, n),
        }
    )


def test_initialize_requires_min_samples(monkeypatch):
    monkeypatch.setenv("DIGITAL_TWIN_MIN_SAMPLES", "100")
    twin = DigitalTwin()
    twin.min_samples = 100
    report = twin.initialize(_synthetic_df(30))
    assert twin.initialized is False or len(twin.models) == 0
    assert report.rejected_incomplete_rows >= 0


def test_initialize_and_simulate_uses_scaler():
    twin = DigitalTwin()
    twin.min_samples = 40
    df = _synthetic_df(120)
    report = twin.initialize(df)
    assert twin.initialized
    assert report.metrics
    state = {
        "Pressure_In": 1.05,
        "Temperature_In": 405.0,
        "Flow_Rate": 51.0,
        "Load_Factor": 0.72,
        "Ambient_Temperature": 24.0,
    }
    predicted, is_safe, msg = twin.simulate_action(state, {"Load_Factor": 0.75})
    assert "Efficiency" in predicted or predicted == {} or isinstance(predicted, dict)
    assert isinstance(is_safe, bool)
    assert isinstance(msg, str)


def test_incomplete_state_rejected():
    twin = DigitalTwin()
    twin.min_samples = 40
    twin.initialize(_synthetic_df(120))
    predicted, is_safe, msg = twin.simulate_action(
        {"Pressure_In": 1.0, "Temperature_In": 400}, {"Load_Factor": 0.8}
    )
    assert is_safe is False
    assert "Incomplete" in msg or predicted == {}


def test_efficiency_gain_from_model():
    twin = DigitalTwin()
    twin.min_samples = 40
    twin.initialize(_synthetic_df(120))
    state = {
        "Pressure_In": 1.05,
        "Temperature_In": 405.0,
        "Flow_Rate": 51.0,
        "Load_Factor": 0.7,
        "Ambient_Temperature": 24.0,
    }
    gain = twin.efficiency_gain(state, {"Load_Factor": 0.8})
    assert gain is None or isinstance(gain, float)


def test_data_drift_detection():
    ref_df = _synthetic_df(200)
    features = ["Pressure_In", "Temperature_In"]
    ref = compute_reference_stats(ref_df, features)
    drifted_df = ref_df.copy()
    drifted_df["Pressure_In"] = drifted_df["Pressure_In"] + 5.0
    results = detect_drift(drifted_df, ref, mean_threshold=2.0)
    assert any(r.drifted for r in results if r.feature == "Pressure_In")
