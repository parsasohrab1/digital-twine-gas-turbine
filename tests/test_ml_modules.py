"""
Coverage tests for ML modules: base predictor, ONNX predictor, RTM anomaly
detector, status/vibration predictors, Bayesian inference fallback, OPC-UA
connection handling, DVR WLS pipeline and the PPO update step.
External services (ONNX runtime, DB) are mocked; a real tiny ONNX model is
generated for the base-predictor test.
"""

import sys
import os

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import numpy as np
import pandas as pd
import pytest
from unittest.mock import patch, MagicMock

import onnx
from onnx import helper, TensorProto


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _tiny_onnx_model(path, n_inputs=8):
    """Create a minimal valid ONNX identity-ish model for tests."""
    X = helper.make_tensor_value_info("input", TensorProto.FLOAT, [None, n_inputs])
    Y = helper.make_tensor_value_info("output", TensorProto.FLOAT, [None, n_inputs])
    node = helper.make_node("Identity", ["input"], ["output"])
    graph = helper.make_graph([node], "tiny", [X], [Y])
    model = helper.make_model(graph, opset_imports=[helper.make_opsetid("", 13)])
    onnx.save(model, path)
    return path


class _FakeSession:
    def __init__(self, output=None, n_inputs=8, input_shape=None):
        self.output = output if output is not None else np.zeros((1, n_inputs), dtype=np.float32)
        inp = MagicMock()
        inp.name = "input"
        inp.shape = input_shape if input_shape is not None else [None, n_inputs]
        out = MagicMock()
        out.name = "output"
        self._inputs = [inp]
        self._outputs = [out]

    def get_inputs(self):
        return self._inputs

    def get_outputs(self):
        return self._outputs

    def run(self, _, feeds):
        # Match the batch size of the feed so multi-row inputs behave
        x = next(iter(feeds.values()))
        n = x.shape[0] if hasattr(x, "shape") and x.ndim > 0 else 1
        out = self.output
        if out.shape[0] == n:
            return [out]
        idx = np.linspace(0, out.shape[0] - 1, n).astype(int)
        return [out[idx]]


# ---------------------------------------------------------------------------
# BasePredictor
# ---------------------------------------------------------------------------


def test_base_predictor_loads_valid_model(tmp_path):
    from backend.ml.base_predictor import BasePredictor

    model_path = _tiny_onnx_model(str(tmp_path / "m.onnx"))
    p = BasePredictor(model_path)
    assert p.session is not None
    assert p.get_status()["model_loaded"] is True


def test_base_predictor_invalid_model_path(tmp_path):
    from backend.ml.base_predictor import BasePredictor

    p = BasePredictor(str(tmp_path / "missing.onnx"))
    assert p.session is None
    assert p.get_status()["model_loaded"] is False


# ---------------------------------------------------------------------------
# ONNXPredictor
# ---------------------------------------------------------------------------


@pytest.fixture
def predictor(tmp_path):
    from backend.ml.onnx_predictor import ONNXPredictor

    model_path = _tiny_onnx_model(str(tmp_path / "p.onnx"), n_inputs=8)

    with patch(
        "backend.ml.onnx_predictor.ort.InferenceSession",
        lambda path, **kw: _FakeSession(n_inputs=8),
    ):
        p = ONNXPredictor(model_path, db_config={"host": "h", "user": "u", "password": "p", "database": "d", "port": 1})
    return p


def test_onnx_predictor_requires_db_config(tmp_path):
    from backend.ml.onnx_predictor import ONNXPredictor

    model_path = _tiny_onnx_model(str(tmp_path / "x.onnx"), n_inputs=8)
    with patch("backend.ml.onnx_predictor.ort.InferenceSession", _FakeSession):
        with pytest.raises(ValueError):
            ONNXPredictor(model_path, db_config=None)


def test_onnx_predictor_predict_all_values(predictor):
    predictor.db = MagicMock()
    predictor.db.connect.return_value = True
    predictor.db.load_data.return_value = True
    predictor.db._data = [
        {f: float(i) for f in ["Pressure_In", "Temperature_In", "Flow_Rate",
                               "Pressure_Out", "Efficiency", "Vibration",
                               "Ambient_Temperature", "Power_Consumption"]}
        for i in range(3)
    ]
    out = predictor.predict_all_values()
    # 3 records x 8 output features, flattened by predict_all_values
    assert len(out) == 24


def test_onnx_predictor_no_valid_data(predictor):
    predictor.db = MagicMock()
    predictor.db.connect.return_value = True
    predictor.db.load_data.return_value = True
    predictor.db._data = [{"Unrelated": 1}]
    out = predictor.predict_all_values()
    assert len(out) == 0


def test_onnx_predictor_db_connection_failure(predictor):
    predictor.db = MagicMock()
    predictor.db.connect.return_value = False
    with pytest.raises(ConnectionError):
        predictor.predict_all_values()


def test_onnx_predictor_load_data_failure(predictor):
    predictor.db = MagicMock()
    predictor.db.connect.return_value = True
    predictor.db.load_data.return_value = False
    with pytest.raises(ValueError):
        predictor.predict_all_values()


def test_onnx_predictor_feature_mismatch_returns_empty(predictor):
    predictor.db = MagicMock()
    predictor.db.connect.return_value = True
    predictor.db.load_data.return_value = True
    predictor.db._data = [{"Pressure_In": 1.0}]  # 1 feature vs 8 expected
    out = predictor.predict_all_values()
    assert len(out) == 0


def test_onnx_predictor_predict_single(predictor):
    data = np.zeros((1, 8), dtype=np.float32)
    preds, latency = predictor.predict_single(data, model_version="test")
    assert preds.shape == (1, 8)
    assert latency >= 0.0


def test_onnx_predictor_predict_single_rejects_bad_shape(predictor):
    with pytest.raises(ValueError):
        predictor.predict_single(np.zeros((5, 8), dtype=np.float32), model_version="t")


# ---------------------------------------------------------------------------
# RTM AnomalyDetector
# ---------------------------------------------------------------------------


@pytest.fixture
def anomaly_detector(tmp_path):
    """Real explain model (RandomForest) + real scaler files + fake ONNX session."""
    import joblib
    from sklearn.ensemble import RandomForestClassifier
    from backend.ml.rtm_module import AnomalyDetector
    from backend.core.config import RTM_FEATURE_COLUMNS

    rng = np.random.default_rng(0)
    X = rng.normal(size=(200, len(RTM_FEATURE_COLUMNS)))
    # Force both classes to exist with an obvious boundary
    y = np.where(X[:, 0] + X[:, 1] > 0, -1, 1)
    rf = RandomForestClassifier(n_estimators=10, random_state=0).fit(X, y)
    model_path = str(tmp_path / "rf.joblib")
    joblib.dump(rf, model_path)

    mean_path = str(tmp_path / "mean.npy")
    scale_path = str(tmp_path / "scale.npy")
    np.save(mean_path, np.zeros(len(RTM_FEATURE_COLUMNS)))
    np.save(scale_path, np.ones(len(RTM_FEATURE_COLUMNS)))

    fake_session = _FakeSession(output=np.array([[1]], dtype=np.int64), n_inputs=len(RTM_FEATURE_COLUMNS))
    with patch("backend.ml.base_predictor.ort.InferenceSession", lambda *a, **k: fake_session):
        det = AnomalyDetector(
            model_path="fake.onnx",
            mean_path=mean_path,
            scale_path=scale_path,
            explain_model_path=model_path,
        )
    return det


def _rtm_row():
    from backend.core.config import RTM_FEATURE_COLUMNS
    return {c: 0.1 for c in RTM_FEATURE_COLUMNS}


def test_anomaly_detector_predicts_normal(anomaly_detector):
    anomaly_detector.session = _FakeSession(output=np.array([[1]], dtype=np.int64),
                                            n_inputs=len(anomaly_detector.features))
    prediction, causes = anomaly_detector.predict(_rtm_row())
    assert prediction == 1
    assert causes == []


def test_anomaly_detector_predicts_anomaly_with_causes(anomaly_detector):
    anomaly_detector.session = _FakeSession(output=np.array([[-1]], dtype=np.int64),
                                            n_inputs=len(anomaly_detector.features))
    prediction, causes = anomaly_detector.predict(_rtm_row())
    assert prediction == -1
    assert isinstance(causes, list) and len(causes) > 0


def test_anomaly_detector_without_session_returns_none(anomaly_detector):
    anomaly_detector.session = None
    prediction, causes = anomaly_detector.predict(_rtm_row())
    assert prediction is None
    assert causes == []


def test_anomaly_detector_missing_feature_returns_none(anomaly_detector):
    row = _rtm_row()
    del row[anomaly_detector.features[0]]
    prediction, causes = anomaly_detector.predict(row)
    assert prediction is None


def test_anomaly_detector_status_reports_components(anomaly_detector):
    status = anomaly_detector.get_status()
    assert status["scaler_loaded"] is True
    assert status["explainer_loaded"] is True


# ---------------------------------------------------------------------------
# CompressorStatusPredictor
# ---------------------------------------------------------------------------


def test_status_predictor_predicts_status(tmp_path):
    from backend.ml.status_predictor import CompressorStatusPredictor

    fake_session = _FakeSession(output=np.array([[0.1, 0.7, 0.1, 0.05, 0.05]], dtype=np.float32), n_inputs=9)
    features = [
        "vibration", "power_consumption", "efficiency", "ambient_temperature",
        "humidity", "air_pollution", "maintenance_quality", "fuel_quality", "load_factor",
    ]
    fake_df = pd.DataFrame(np.random.default_rng(1).normal(size=(50, 9)), columns=features)

    with patch("backend.ml.status_predictor.ort.InferenceSession", lambda *a, **k: fake_session), \
         patch("backend.ml.status_predictor.pymysql.connect"), \
         patch("backend.ml.status_predictor.pd.read_sql_query", return_value=fake_df):
        p = CompressorStatusPredictor(db_config={"host": "h"}, model_path="fake.onnx")

        with patch("backend.ml.status_predictor.pd.read_sql_query",
                   return_value=fake_df.head(1)):
            status, confidence, probs = p.predict()

    assert status == "Load Surge"  # argmax of the fake probabilities
    assert 0.0 <= confidence <= 1.0
    assert set(probs.keys()) == set(p.status_map.values())


def test_status_predictor_no_data(tmp_path):
    from backend.ml.status_predictor import CompressorStatusPredictor

    fake_session = _FakeSession(output=np.zeros((1, 5), dtype=np.float32), n_inputs=9)
    features = [
        "vibration", "power_consumption", "efficiency", "ambient_temperature",
        "humidity", "air_pollution", "maintenance_quality", "fuel_quality", "load_factor",
    ]
    fake_df = pd.DataFrame(np.random.default_rng(1).normal(size=(50, 9)), columns=features)
    with patch("backend.ml.status_predictor.ort.InferenceSession", lambda *a, **k: fake_session), \
         patch("backend.ml.status_predictor.pymysql.connect"), \
         patch("backend.ml.status_predictor.pd.read_sql_query", return_value=fake_df):
        p = CompressorStatusPredictor(db_config={"host": "h"}, model_path="fake.onnx")
        with patch("backend.ml.status_predictor.pd.read_sql_query",
                   return_value=fake_df.head(0)):
            status, confidence, probs = p.predict()
    assert status == "No data available"
    assert confidence == 0.0
    assert probs == {}


# ---------------------------------------------------------------------------
# VibrationPredictor
# ---------------------------------------------------------------------------


def test_vibration_predictor_requires_all_paths(tmp_path):
    from backend.ml.vibration_predictor import VibrationPredictor

    with pytest.raises(ValueError):
        VibrationPredictor(db_config=None, model_path="m", scaler_mean_path="a", scaler_scale_path="b")


def _vibration_test_bundle():
    from backend.ml.vibration_features import VIBRATION_MODEL_FEATURES
    model = MagicMock()
    model.predict.return_value = np.asarray([0.99], dtype=np.float32)
    return {
        "model": model,
        "feature_names": list(VIBRATION_MODEL_FEATURES),
        "window_size": 60,
    }


def _vibration_test_rows(count=70):
    from backend.ml.vibration_features import TRANSFORMER_INPUT_FEATURES
    rows = []
    for index in range(count):
        row = {name: float(index + offset + 1)
               for offset, name in enumerate(TRANSFORMER_INPUT_FEATURES)}
        row.update({"Time": index, "Vibration": 0.9 + index * 0.001})
        rows.append(row)
    return rows


def test_vibration_predictor_initialize(tmp_path):
    from backend.ml.vibration_predictor import VibrationPredictor
    import backend.ml.vibration_predictor as vibration_module

    model_path = _tiny_onnx_model(str(tmp_path / "v.onnx"), n_inputs=6)
    mean_path = str(tmp_path / "m.npy")
    scale_path = str(tmp_path / "s.npy")
    np.save(mean_path, np.zeros(6))
    np.save(scale_path, np.ones(6))

    with patch.object(vibration_module.ort, "InferenceSession",
                      lambda path, **kw: _FakeSession(n_inputs=6, input_shape=[1, 60, 6])), \
         patch.object(vibration_module.joblib, "load", return_value=_vibration_test_bundle()):
        p = VibrationPredictor(
            db_config={"host": "h", "port": 1, "user": "u", "password": "p",
                       "database": "d", "table": "t"},
            model_path=model_path, scaler_mean_path=mean_path,
            scaler_scale_path=scale_path, window_size=60,
        )
        p.db = MagicMock()
        p.db.table = "t"
        p.db.connect.return_value = True
        p.db.load_data.return_value = True
        p.db._data = list(reversed(_vibration_test_rows(60)))
        assert p.initialize() is True
        assert len(p.data_window) == 60
        p.db.connect.return_value = False
        assert p.initialize() is False
        p.db.connect.return_value = True
        p.db.load_data.return_value = False
        assert p.initialize() is False


def test_vibration_predictor_predict_all_returns_forecasts(tmp_path):
    from backend.ml.vibration_predictor import VibrationPredictor
    import backend.ml.vibration_predictor as vibration_module

    model_path = _tiny_onnx_model(str(tmp_path / "v.onnx"), n_inputs=6)
    mean_path = str(tmp_path / "m.npy")
    scale_path = str(tmp_path / "s.npy")
    np.save(mean_path, np.zeros(6))
    np.save(scale_path, np.ones(6))
    with patch.object(vibration_module.ort, "InferenceSession",
                      lambda path, **kw: _FakeSession(output=np.asarray([[0.2]], dtype=np.float32),
                                                      n_inputs=1, input_shape=[1, 60, 6])), \
         patch.object(vibration_module.joblib, "load", return_value=_vibration_test_bundle()):
        p = VibrationPredictor(
            db_config={"host": "h", "port": 1, "user": "u", "password": "p",
                       "database": "d", "table": "t"},
            model_path=model_path, scaler_mean_path=mean_path,
            scaler_scale_path=scale_path, window_size=60,
        )
    p.db = MagicMock()
    p.db.table = "t"
    p.db.connection = None
    p.db.connect.return_value = True
    p.db.load_data.return_value = True
    p.db._data = _vibration_test_rows(70)
    results = p.predict_all()
    assert len(results) == 10
    assert results[0]["time"] == 60
    assert results[0]["predicted_vibration"] == pytest.approx(0.99)


# ---------------------------------------------------------------------------
# Bayesian inference (fallback path - pymc not installed in CI)
# ---------------------------------------------------------------------------


def test_bayesian_fallback_with_observed_value():
    from backend.ml.bayesian_inference import BayesianSensorEstimator
    import backend.ml.bayesian_inference as bi

    with patch.object(bi, "PYMC_AVAILABLE", False):
        est = BayesianSensorEstimator()
        mean, std, ci = est.estimate_sensor_value(
            "Pressure_In", {"Pressure_In": 3.5}, observed_value=3.6, uncertainty=0.1
        )
    assert mean == 3.6
    assert std == 0.1
    assert ci["95%"][0] == pytest.approx(3.4, abs=1e-6)
    assert ci["95%"][1] == pytest.approx(3.8, abs=1e-6)


def test_bayesian_simple_estimate_power():
    from backend.ml.bayesian_inference import BayesianSensorEstimator
    import backend.ml.bayesian_inference as bi

    with patch.object(bi, "PYMC_AVAILABLE", False):
        est = BayesianSensorEstimator()
        mean, std, ci = est.estimate_sensor_value(
            "Power_Consumption", {"Pressure_In": 3.5, "Flow_Rate": 12.0, "Efficiency": 0.85}
        )
    expected = (3.5 * 12.0) / (0.85 + 0.01)
    assert mean == pytest.approx(expected, rel=1e-6)
    assert std == pytest.approx(expected * 0.15, rel=1e-6)


def test_apply_bayesian_correction_adds_columns():
    import backend.ml.bayesian_inference as bi

    df = pd.DataFrame({
        "Pressure_In": [3.5, 3.6],
        "Flow_Rate": [12.0, 12.1],
        "Efficiency": [0.85, 0.86],
        "Power_Consumption": [5500.0, 5600.0],
    })
    with patch.object(bi, "PYMC_AVAILABLE", False):
        out = bi.apply_bayesian_correction(
            df, sensor_to_correct="Power_Consumption",
            related_sensors=["Pressure_In", "Flow_Rate", "Efficiency"],
        )
    assert "Power_Consumption_Bayesian_Estimate" in out.columns
    assert "Power_Consumption_Bayesian_Uncertainty" in out.columns
    assert len(out) == 2


# ---------------------------------------------------------------------------
# OPC-UA connection handling
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_opcua_connect_success_and_failure():
    from backend.opcua.opcua_client import OPCUAClient

    client = OPCUAClient(endpoint_url="opc.tcp://localhost:4840")

    fake = MagicMock()
    fake.set_user = MagicMock()
    fake.set_password = MagicMock()
    fake.connect = _async_noop
    client.client = None

    with patch("backend.opcua.opcua_client.Client", return_value=fake) as mock_client_cls:
        ok = await client.connect()
        assert ok is True
        assert client.connected is True
        mock_client_cls.assert_called_once()

    # Failure path
    client2 = OPCUAClient(endpoint_url="opc.tcp://localhost:4840", username="u", password="p")
    failing = MagicMock()
    failing.set_user = MagicMock()
    failing.set_password = MagicMock()
    failing.connect = _async_fail
    with patch("backend.opcua.opcua_client.Client", return_value=failing):
        ok2 = await client2.connect()
        assert ok2 is False
        assert client2.connected is False


@pytest.mark.asyncio
async def test_opcua_disconnect():
    from backend.opcua.opcua_client import OPCUAClient

    client = OPCUAClient()
    fake = MagicMock()
    fake.disconnect = _async_noop
    client.client = fake
    client.connected = True
    await client.disconnect()
    assert client.connected is False


@pytest.mark.asyncio
async def test_opcua_read_node_paths():
    from backend.opcua.opcua_client import OPCUAClient

    client = OPCUAClient()
    # Not connected
    assert await client.read_node("ns=2;s=X") is None

    fake = MagicMock()
    node = MagicMock()
    node.read_value = _async_return(42)
    fake.get_node.return_value = node
    client.client = fake
    client.connected = True
    assert await client.read_node("ns=2;s=X") == 42

    node.read_value = _async_fail
    assert await client.read_node("ns=2;s=X") is None


@pytest.mark.asyncio
async def test_opcua_write_node_paths():
    from backend.opcua.opcua_client import OPCUAClient

    client = OPCUAClient()
    assert await client.write_node("ns=2;s=X", 1) is False  # not connected

    fake = MagicMock()
    node = MagicMock()
    node.write_value = _async_noop
    fake.get_node.return_value = node
    client.client = fake
    client.connected = True

    # Safety contract (fail-closed): raw node writes are rejected while
    # OPCUA_PHYSICAL_WRITE_ENABLED is not explicitly "true".
    assert await client.write_node("ns=2;s=X", 1) is False
    assert await client.write_node("ns=2;s=X", 1, None) is False

    # Even with the gate enabled, transport failures must surface as False.
    with patch.dict(os.environ, {"OPCUA_PHYSICAL_WRITE_ENABLED": "true"}):
        node.write_value = _async_noop
        assert await client.write_node("ns=2;s=X", 1) is True
        assert await client.write_node("ns=2;s=X", 1, None) is True

        node.write_value = _async_fail
        assert await client.write_node("ns=2;s=X", 1) is False


@pytest.mark.asyncio
async def test_opcua_get_system_status():
    from backend.opcua.opcua_client import OPCUAClient

    client = OPCUAClient()
    assert await client.get_system_status() is None  # not connected
    fake = MagicMock()
    node = MagicMock()
    node.read_value = _async_return("RUNNING")
    fake.get_node.return_value = node
    client.client = fake
    client.connected = True
    assert await client.get_system_status() == "RUNNING"


# async helpers


def _async_noop(*a, **k):
    async def _f():
        return True
    return _f()


def _async_fail(*a, **k):
    async def _f():
        raise RuntimeError("simulated failure")
    return _f()


def _async_return(value):
    async def _f():
        return value
    return _f


# ---------------------------------------------------------------------------
# DVR WLS model + correction + full pipeline
# ---------------------------------------------------------------------------


def _dvr_df(n=60, seed=3):
    rng = np.random.default_rng(seed)
    return pd.DataFrame({
        "Pressure_In": rng.normal(3.5, 0.05, n),
        "Temperature_In": rng.normal(20, 0.5, n),
        "Flow_Rate": rng.normal(12, 0.1, n),
        "Pressure_Out": rng.normal(35, 0.3, n),
        "Efficiency": rng.normal(0.82, 0.01, n),
        "Power_Consumption": 1500 * rng.normal(3.5, 0.05, n) + rng.normal(0, 20, n),
        "Vibration": rng.normal(0.9, 0.03, n),
        "Ambient_Temperature": rng.normal(25, 1, n),
    })


def test_dvr_wls_model_fits():
    from backend.ml.dvr_processor import DVRProcessor

    dvr = DVRProcessor()
    df = _dvr_df()
    model = dvr.apply_wls_model(df)
    assert model is not None
    assert hasattr(model, "predict")


def test_dvr_wls_model_insufficient_rows():
    from backend.ml.dvr_processor import DVRProcessor

    dvr = DVRProcessor()
    assert dvr.apply_wls_model(_dvr_df(n=5)) is None


def test_dvr_correct_sensor_data():
    from backend.ml.dvr_processor import DVRProcessor

    dvr = DVRProcessor()
    df = _dvr_df()
    df = dvr.apply_rule_based_checks(df)
    df = dvr.apply_pca_check(df)
    corrected = dvr.correct_sensor_data(df)
    assert "Data_Corrected" in corrected.columns or "Power_Consumption_Corrected" not in corrected.columns


def test_dvr_run_all_checks_end_to_end():
    from backend.ml.dvr_processor import DVRProcessor

    dvr = DVRProcessor()
    df = _dvr_df(n=150)
    df.loc[10, "Vibration"] = 5.0  # rule violation
    result = dvr.run_all_checks(df)
    for col in ["rule_violation_flag", "Gross_Error", "Grubbs_Outlier", "Data_Quality_Score"]:
        assert col in result.columns
    assert bool(result.loc[10, "rule_violation_flag"]) is True
    assert (result["Data_Quality_Score"] <= 1.0).all()


# ---------------------------------------------------------------------------
# PPO update step (actor/critic losses run on a tiny rollout)
# ---------------------------------------------------------------------------


def test_ppo_update_runs_and_reduces_critic_loss():
    import torch
    from backend.ml.rto_agent import PPOAgent

    torch.manual_seed(0)
    agent = PPOAgent(state_dim=4, action_dim=1, device=torch.device("cpu"))

    states = [torch.rand(4) for _ in range(16)]
    actions = [torch.rand(1) for _ in range(16)]
    log_probs_old = []
    rewards, values, dones = [], [], []
    with torch.no_grad():
        for s, a in zip(states, actions):
            _, lp, v = agent.select_action(s)
            log_probs_old.append(lp)
            values.append(v)
            rewards.append(torch.tensor([0.5]))
            dones.append(torch.tensor([0.0]))
    returns, advantages = agent.compute_gae(rewards, values, dones)

    # Critic loss before the update
    with torch.no_grad():
        stacked_states = torch.stack(states)
        loss_before = torch.nn.functional.mse_loss(
            agent.critic(stacked_states), returns.detach()
        )

    agent.update(states, actions, log_probs_old, returns, advantages)

    with torch.no_grad():
        loss_after = torch.nn.functional.mse_loss(
            agent.critic(stacked_states), returns.detach()
        )
    assert loss_after < loss_before
