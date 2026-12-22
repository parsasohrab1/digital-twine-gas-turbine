"""
Tests for Digital Twin fail-closed validation (Phase 2, P0-B).

Covers: empty twin, incomplete initialization, invalid inputs (missing,
non-numeric, NaN/Infinity), invalid predictions, and the healthy path.
"""

import sys
import os

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import numpy as np
import pandas as pd
import pytest

from backend.ml.digital_twin import DigitalTwin


FEATURE_COLS = [
    "Pressure_In",
    "Temperature_In",
    "Flow_Rate",
    "Load_Factor",
    "Ambient_Temperature",
]


def _healthy_history(n: int = 200, seed: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    lf = rng.uniform(0.2, 0.95, n)
    return pd.DataFrame(
        {
            "Pressure_In": rng.uniform(3.0, 4.0, n),
            "Temperature_In": rng.uniform(15.0, 30.0, n),
            "Flow_Rate": rng.uniform(11.0, 13.0, n),
            "Load_Factor": lf,
            "Ambient_Temperature": rng.uniform(16.0, 34.0, n),
            "Efficiency": 0.78 + 0.05 * (lf - 0.2) / 0.75 + rng.normal(0, 0.005, n),
            "Power_Consumption": 4500 + 2000 * lf + rng.normal(0, 50, n),
            "Vibration": 0.5 + 0.3 * lf + rng.normal(0, 0.05, n),
            "Pressure_Out": 35.0 + rng.normal(0, 1.0, n),
        }
    )


def _default_state():
    return {
        "Pressure_In": 3.5,
        "Temperature_In": 22.0,
        "Flow_Rate": 12.0,
        "Load_Factor": 0.80,
        "Ambient_Temperature": 25.0,
    }


@pytest.fixture
def healthy_twin():
    twin = DigitalTwin()
    twin.initialize(_healthy_history())
    return twin


# ---------------------------------------------------------------------------
# Empty / uninitialized twin
# ---------------------------------------------------------------------------


def test_empty_twin_rejects_every_action():
    twin = DigitalTwin()
    assert twin.initialized is False
    predicted, is_safe, message = twin.simulate_action(_default_state(), {"Load_Factor": 0.8})
    assert is_safe is False
    assert predicted == {}
    assert "not initialized" in message.lower()


def test_initialize_with_empty_data_raises():
    twin = DigitalTwin()
    with pytest.raises(ValueError):
        twin.initialize(pd.DataFrame())
    assert twin.initialized is False
    # The twin stays unusable after the failed initialization
    _, is_safe, _ = twin.simulate_action(_default_state(), {"Load_Factor": 0.8})
    assert is_safe is False


# ---------------------------------------------------------------------------
# Incomplete initialization
# ---------------------------------------------------------------------------


def test_initialize_without_essential_outputs_is_rejected():
    """Data lacking essential output columns must not produce a usable twin."""
    df = _healthy_history().drop(columns=["Efficiency", "Power_Consumption", "Vibration"])
    twin = DigitalTwin()
    with pytest.raises(ValueError):
        twin.initialize(df)
    assert twin.initialized is False
    assert twin.models == {}


def test_initialize_with_too_few_rows_is_rejected():
    df = _healthy_history(5)
    twin = DigitalTwin()
    with pytest.raises(ValueError):
        twin.initialize(df)
    assert twin.initialized is False


def test_initialize_with_missing_feature_columns_is_rejected():
    df = _healthy_history().drop(columns=["Flow_Rate"])
    twin = DigitalTwin()
    with pytest.raises(ValueError):
        twin.initialize(df)
    assert twin.initialized is False


# ---------------------------------------------------------------------------
# Invalid inputs (fail-closed)
# ---------------------------------------------------------------------------


def test_missing_feature_is_rejected(healthy_twin):
    state = _default_state()
    del state["Flow_Rate"]
    _, is_safe, message = healthy_twin.simulate_action(state, {"Load_Factor": 0.8})
    assert is_safe is False
    assert "Flow_Rate" in message


def test_nan_input_is_rejected(healthy_twin):
    state = _default_state()
    state["Pressure_In"] = float("nan")
    _, is_safe, message = healthy_twin.simulate_action(state, {"Load_Factor": 0.8})
    assert is_safe is False
    assert "finite" in message.lower()


def test_infinite_input_is_rejected(healthy_twin):
    state = _default_state()
    state["Temperature_In"] = float("inf")
    _, is_safe, message = healthy_twin.simulate_action(state, {"Load_Factor": 0.8})
    assert is_safe is False


def test_non_numeric_input_is_rejected(healthy_twin):
    state = _default_state()
    state["Flow_Rate"] = "not-a-number"
    _, is_safe, message = healthy_twin.simulate_action(state, {"Load_Factor": 0.8})
    assert is_safe is False


def test_out_of_envelope_load_factor_is_rejected(healthy_twin):
    _, is_safe, message = healthy_twin.simulate_action(_default_state(), {"Load_Factor": 1.2})
    assert is_safe is False
    assert "envelope" in message.lower()


# ---------------------------------------------------------------------------
# Invalid predictions must not be treated as safe
# ---------------------------------------------------------------------------


def test_nan_prediction_is_not_safe(healthy_twin):
    """A model producing NaN must make the action unsafe, not safe."""
    for model_name in healthy_twin.models:
        break
    healthy_twin.models["Efficiency"].predict = lambda X: np.array([np.nan])
    _, is_safe, message = healthy_twin.simulate_action(_default_state(), {"Load_Factor": 0.8})
    assert is_safe is False
    assert "missing or invalid predictions" in message.lower() or "efficiency" in message.lower()


def test_exception_in_prediction_is_not_safe(healthy_twin):
    def broken_predict(X):
        raise RuntimeError("simulated model failure")

    healthy_twin.models["Vibration"].predict = broken_predict
    _, is_safe, message = healthy_twin.simulate_action(_default_state(), {"Load_Factor": 0.8})
    assert is_safe is False


def test_twin_without_models_is_not_safe(healthy_twin):
    healthy_twin.models = {}
    _, is_safe, message = healthy_twin.simulate_action(_default_state(), {"Load_Factor": 0.8})
    assert is_safe is False
    assert "no simulation models" in message.lower()


# ---------------------------------------------------------------------------
# Healthy path
# ---------------------------------------------------------------------------


def test_healthy_twin_validates_safe_action(healthy_twin):
    predicted, is_safe, message = healthy_twin.simulate_action(_default_state(), {"Load_Factor": 0.82})
    assert is_safe is True
    assert message == "Action validated successfully"
    for key in ["Efficiency", "Power_Consumption", "Vibration"]:
        assert key in predicted
        assert np.isfinite(predicted[key])


def test_healthy_twin_rejects_unsafe_prediction(healthy_twin):
    """Predicted vibration above the safety limit must be rejected."""
    healthy_twin.models["Vibration"].predict = lambda X: np.array([2.5])
    _, is_safe, message = healthy_twin.simulate_action(_default_state(), {"Load_Factor": 0.82})
    assert is_safe is False


def test_initialize_is_idempotent_after_failure():
    """A failed initialization followed by a good one must succeed cleanly."""
    twin = DigitalTwin()
    with pytest.raises(ValueError):
        twin.initialize(pd.DataFrame())
    twin.initialize(_healthy_history())
    assert twin.initialized is True
    _, is_safe, _ = twin.simulate_action(_default_state(), {"Load_Factor": 0.82})
    assert is_safe is True
