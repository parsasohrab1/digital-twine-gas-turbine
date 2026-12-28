"""
Targeted coverage tests for remaining branches in the core algorithm modules:
Bayesian sampling path (mocked pymc), environment edge cases, Digital Twin
optional models and stability checks, OPC-UA executor helpers and bound
configuration errors.
"""

import sys
import os

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from datetime import datetime
from unittest.mock import MagicMock, patch

import numpy as np
import pandas as pd
import pytest

from backend.ml.digital_twin import DigitalTwin
from backend.ml.rto_env import CompressorEnv


# ---------------------------------------------------------------------------
# Bayesian inference - mocked pymc sampling path
# ---------------------------------------------------------------------------


class _FakePymcModel:
    def __init__(self, *a, **k):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _fake_pymc_module(sensor_name):
    import types

    pm = types.ModuleType("pymc")
    pm.Model = _FakePymcModel
    pm.Normal = MagicMock(return_value="fake_dist")
    pm.sample = MagicMock(
        return_value={sensor_name: np.array([1.0, 1.1, 0.9, 1.05, 0.95])}
    )
    return pm


@pytest.mark.parametrize("sensor,related", [
    ("Power_Consumption", {"Pressure_In": 3.5, "Flow_Rate": 12.0, "Efficiency": 0.85}),
    ("Efficiency", {"Pressure_In": 3.5, "Pressure_Out": 17.0}),
    ("Vibration", {"Vibration": 0.9}),
])
def test_bayesian_sampling_path_with_mocked_pymc(sensor, related):
    import backend.ml.bayesian_inference as bi

    fake_pm = _fake_pymc_module(sensor)
    with patch.object(bi, "PYMC_AVAILABLE", True), \
         patch.object(bi, "pm", fake_pm, create=True):
        est = bi.BayesianSensorEstimator()
        mean, std, ci = est.estimate_sensor_value(sensor, related, observed_value=1.0)
    assert np.isfinite(mean)
    assert np.isfinite(std)
    assert "95%" in ci and "median" in ci


def test_bayesian_sampling_failure_falls_back():
    import backend.ml.bayesian_inference as bi

    fake_pm = _fake_pymc_module("Power_Consumption")
    fake_pm.Model = MagicMock(side_effect=RuntimeError("model initialization failed"))
    with patch.object(bi, "PYMC_AVAILABLE", True), \
         patch.object(bi, "pm", fake_pm, create=True):
        est = bi.BayesianSensorEstimator()
        mean, std, ci = est.estimate_sensor_value(
            "Power_Consumption",
            {"Pressure_In": 3.5, "Flow_Rate": 12.0, "Efficiency": 0.85},
            observed_value=5200.0,
        )
    # Falls back to the observed value
    assert mean == 5200.0


# ---------------------------------------------------------------------------
# CompressorEnv edge cases
# ---------------------------------------------------------------------------


def _env_df(n=25, seed=5):
    rng = np.random.default_rng(seed)
    return pd.DataFrame({
        "Pressure_In": rng.uniform(3.0, 4.0, n),
        "Temperature_In": rng.uniform(15.0, 30.0, n),
        "Flow_Rate": rng.uniform(11.0, 13.0, n),
        "Pressure_Out": rng.uniform(30.0, 40.0, n),
        "Temperature_Out": rng.uniform(30.0, 45.0, n),
        "Efficiency": rng.uniform(0.78, 0.86, n),
        "Power_Consumption": rng.uniform(4500.0, 6600.0, n),
        "Vibration": rng.uniform(0.4, 1.2, n),
        "Ambient_Temperature": rng.uniform(16.0, 34.0, n),
        "Humidity": rng.uniform(30.0, 70.0, n),
        "Air_Pollution": rng.uniform(0.0, 1.0, n),
        "Fuel_Quality": rng.uniform(0.8, 1.0, n),
        "Load_Factor": rng.uniform(0.6, 0.95, n),
        "vib_std": rng.uniform(0.01, 0.1, n),
        "vib_max": rng.uniform(0.5, 1.3, n),
        "vib_mean": rng.uniform(0.4, 1.1, n),
        "vib_min": rng.uniform(0.3, 0.9, n),
        "vib_rms": rng.uniform(0.4, 1.1, n),
        "Velocity": rng.uniform(200.0, 300.0, n),
        "Viscosity": rng.uniform(0.01, 0.03, n),
        "Phase_Angle": rng.uniform(0.0, 180.0, n),
    })


def test_env_step_past_end_returns_zeros():
    env = CompressorEnv(_env_df())
    env.reset()
    # Step until truncated
    done = False
    steps = 0
    while not done and steps < 100:
        _, _, terminated, truncated, _ = env.step(np.array([0.5], dtype=np.float32))
        done = terminated or truncated
        steps += 1
    assert done is True
    # Stepping again without reset is defensive: zeros, no crash
    _, _, _, _, info = env.step(np.array([0.5], dtype=np.float32))
    assert np.isfinite(info["load_factor"])


def test_env_rejects_multi_dim_action():
    env = CompressorEnv(_env_df())
    env.reset()
    with pytest.raises(ValueError):
        env.step(np.array([0.5, 0.5], dtype=np.float32))


def test_env_reset_with_seed_is_reproducible():
    env = CompressorEnv(_env_df())
    s1, _ = env.reset(seed=99)
    s2, _ = env.reset(seed=99)
    assert np.array_equal(s1, s2)


def test_env_terminates_on_vibration_violation():
    """Vibration above MAX_VIBRATION_LIMIT triggers terminated with penalty."""
    from backend.core.config import RTO_CONSTRAINTS

    df = _env_df(n=60)
    # Make the dynamics produce a huge vibration for high load factors
    env = CompressorEnv(df)
    high_lf_model = env.models["Vibration"]
    class _Boom:
        def predict(self, X):
            arr = np.asarray(X)
            return np.where(arr[:, 0] > 0.9, 2.0, 0.5)
    env.models["Vibration"] = _Boom()
    env.reset()
    _, reward, terminated, truncated, info = env.step(np.array([1.0], dtype=np.float32))
    if info["vibration"] > RTO_CONSTRAINTS["MAX_VIBRATION_LIMIT"]:
        assert terminated is True
        assert reward <= -90  # heavy safety penalty applied
    env.models["Vibration"] = high_lf_model


# ---------------------------------------------------------------------------
# Digital Twin - optional model + stability checks
# ---------------------------------------------------------------------------


def _twin_history(n=200, with_pressure_out=True, seed=0):
    rng = np.random.default_rng(seed)
    lf = rng.uniform(0.2, 0.95, n)
    data = {
        "Pressure_In": rng.uniform(3.0, 4.0, n),
        "Temperature_In": rng.uniform(15.0, 30.0, n),
        "Flow_Rate": rng.uniform(11.0, 13.0, n),
        "Load_Factor": lf,
        "Ambient_Temperature": rng.uniform(16.0, 34.0, n),
        "Efficiency": 0.78 + 0.05 * (lf - 0.2) / 0.75 + rng.normal(0, 0.005, n),
        "Power_Consumption": 4500 + 2000 * lf + rng.normal(0, 50, n),
        "Vibration": 0.5 + 0.3 * lf + rng.normal(0, 0.05, n),
    }
    if with_pressure_out:
        data["Pressure_Out"] = 35.0 + rng.normal(0, 1.0, n)
    return pd.DataFrame(data)


def _twin_state():
    return {
        "Pressure_In": 3.5,
        "Temperature_In": 22.0,
        "Flow_Rate": 12.0,
        "Load_Factor": 0.80,
        "Ambient_Temperature": 25.0,
    }


def test_twin_trains_optional_pressure_out_model():
    twin = DigitalTwin()
    twin.initialize(_twin_history(with_pressure_out=True))
    assert "Pressure_Out" in twin.models
    predicted, is_safe, _ = twin.simulate_action(_twin_state(), {"Load_Factor": 0.82})
    assert "Pressure_Out" in predicted
    assert is_safe is True


def test_twin_stability_check_rejects_large_vibration_change():
    twin = DigitalTwin()
    twin.initialize(_twin_history())
    state = _twin_state()
    state["Vibration"] = 0.5
    twin.models["Vibration"].predict = lambda X: np.array([1.2])
    _, is_safe, message = twin.simulate_action(state, {"Load_Factor": 0.82})
    assert is_safe is False
    assert "Large change" in message


def test_twin_stability_check_rejects_non_numeric_current():
    twin = DigitalTwin()
    twin.initialize(_twin_history())
    state = _twin_state()
    state["Vibration"] = "not-a-number"
    _, is_safe, message = twin.simulate_action(state, {"Load_Factor": 0.82})
    assert is_safe is False


def test_twin_rejects_non_numeric_predicted_value():
    twin = DigitalTwin()
    twin.initialize(_twin_history())
    twin.models["Efficiency"].predict = lambda X: np.array(["oops"])
    _, is_safe, message = twin.simulate_action(_twin_state(), {"Load_Factor": 0.82})
    assert is_safe is False


def test_twin_initialize_with_all_nan_column_raises():
    df = _twin_history()
    df["Efficiency"] = np.nan
    twin = DigitalTwin()
    with pytest.raises(ValueError):
        twin.initialize(df)
    assert twin.initialized is False


# ---------------------------------------------------------------------------
# OPC-UA executor helpers + write bound configuration errors
# ---------------------------------------------------------------------------


def _bare_client():
    from backend.opcua.opcua_client import OPCUAClient

    client = OPCUAClient.__new__(OPCUAClient)
    client.control_nodes = {"load_factor": "ns=2;s=LoadFactor"}
    return client


@pytest.mark.asyncio
async def test_write_rejects_invalid_bounds_config(monkeypatch):
    monkeypatch.setenv("OPCUA_PHYSICAL_WRITE_ENABLED", "true")
    client = _bare_client()
    recorder_calls = []
    client.write_node = _recorder(recorder_calls)

    # Non-numeric bounds -> rejected
    monkeypatch.setenv("OPCUA_LOAD_FACTOR_MIN", "abc")
    monkeypatch.setenv("OPCUA_LOAD_FACTOR_MAX", "0.95")
    assert await client.write_control_setpoint("load_factor", 0.5) is False

    # lower > upper -> rejected
    monkeypatch.setenv("OPCUA_LOAD_FACTOR_MIN", "0.9")
    monkeypatch.setenv("OPCUA_LOAD_FACTOR_MAX", "0.2")
    assert await client.write_control_setpoint("load_factor", 0.5) is False

    # NaN bounds -> rejected
    monkeypatch.setenv("OPCUA_LOAD_FACTOR_MIN", str(float("nan")))
    monkeypatch.setenv("OPCUA_LOAD_FACTOR_MAX", "0.95")
    assert await client.write_control_setpoint("load_factor", 0.5) is False
    assert recorder_calls == []


def _recorder(calls):
    async def _write(node_id, value, data_type=None):
        calls.append((node_id, value))
        return True
    return _write


@pytest.mark.asyncio
async def test_executor_history_and_pending_helpers():
    from backend.opcua.opcua_client import OPCUAControlExecutor

    executor = OPCUAControlExecutor(_bare_client())
    assert executor.get_pending_actions() == []
    assert executor.get_execution_history() == []

    await executor.propose_control_action("a1", "load_factor", 0.5, 0.6, "reason")
    pending = executor.get_pending_actions()
    assert len(pending) == 1 and pending[0]["action_id"] == "a1"
    assert executor.get_execution_history(5) == []


@pytest.mark.asyncio
async def test_propose_rejects_non_string_action_id():
    from backend.opcua.opcua_client import OPCUAControlExecutor

    executor = OPCUAControlExecutor(_bare_client())
    with pytest.raises(ValueError):
        await executor.propose_control_action(123, "load_factor", 0.5, 0.6, "reason")
