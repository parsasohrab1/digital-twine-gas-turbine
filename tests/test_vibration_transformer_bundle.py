from types import SimpleNamespace

import joblib
import numpy as np
import pytest

from backend.ml.vibration_features import (
    TRANSFORMER_INPUT_FEATURES,
    VIBRATION_MODEL_FEATURES,
    WINDOW_SIZE,
    build_vibration_features,
)


class DummyHybridModel:
    def predict(self, values):
        assert values.shape == (1, len(VIBRATION_MODEL_FEATURES))
        return np.asarray([0.97], dtype=np.float32)


class DummySession:
    def get_inputs(self):
        return [SimpleNamespace(name="input", shape=["batch", "sequence", 6])]

    def get_outputs(self):
        return [SimpleNamespace(name="output")]

    def run(self, output_names, inputs):
        sequence = inputs["input"]
        assert sequence.shape == (1, WINDOW_SIZE, 6)
        return [np.asarray([[0.25]], dtype=np.float32)]


class DummyDatabase:
    def __init__(self, **kwargs):
        self.table = kwargs.get("table", "compressor_data")
        self.connection = None
        self._data = []

    def connect(self):
        self.connection = object()
        return True

    def load_data(self, query=None):
        rows = [make_record(index) for index in range(71)]
        if "DESC" in (query or ""):
            limit = WINDOW_SIZE + 1 if f"LIMIT {WINDOW_SIZE + 1}" in query else WINDOW_SIZE
            self._data = list(reversed(rows[-limit:]))
        else:
            self._data = rows
        return True

    def close(self):
        self.connection = None


def make_record(index):
    record = {
        name: float(index + offset + 1)
        for offset, name in enumerate(TRANSFORMER_INPUT_FEATURES)
    }
    record.update({"Time": index, "Vibration": 0.9 + index * 0.001})
    return record


def test_vibration_feature_schema_is_finite_and_ordered():
    history = np.linspace(0.8, 1.2, WINDOW_SIZE)
    values = build_vibration_features(0.15, history)
    assert values.shape == (len(VIBRATION_MODEL_FEATURES),)
    assert np.isfinite(values).all()


def test_vibration_features_reject_short_history():
    with pytest.raises(ValueError, match="historical vibration"):
        build_vibration_features(0.1, [0.9] * 10)


def test_vibration_predictor_initializes_and_predicts_next_row(tmp_path, monkeypatch):
    from backend.ml import vibration_predictor as module

    model_path = tmp_path / "transformer.onnx"
    model_path.write_bytes(b"dummy")
    mean_path = tmp_path / "mean.npy"
    scale_path = tmp_path / "scale.npy"
    np.save(mean_path, np.zeros(6, dtype=np.float32))
    np.save(scale_path, np.ones(6, dtype=np.float32))
    bundle_path = tmp_path / "vibration_hybrid_regressor.joblib"
    joblib.dump({
        "model": DummyHybridModel(),
        "feature_names": list(VIBRATION_MODEL_FEATURES),
        "window_size": WINDOW_SIZE,
    }, bundle_path)

    monkeypatch.setattr(module.ort, "InferenceSession", lambda *args, **kwargs: DummySession())
    monkeypatch.setattr(module, "CompressorDatabase", DummyDatabase)
    predictor = module.VibrationPredictor(
        db_config={"host": "test", "user": "test", "password": "test",
                   "database": "test", "port": 3306},
        model_path=str(model_path),
        scaler_mean_path=str(mean_path),
        scaler_scale_path=str(scale_path),
        hybrid_model_path=str(bundle_path),
    )
    assert predictor.initialize() is True
    result = predictor.predict_record(make_record(70))
    assert result["time"] == 70
    assert result["predicted_vibration"] == pytest.approx(0.97)
    assert result["actual_vibration"] == pytest.approx(0.97)
    assert len(predictor.data_window) == WINDOW_SIZE
    assert len(predictor.vibration_history) == WINDOW_SIZE
    predictor.close()


def test_vibration_predictor_rejects_unsafe_table_name(tmp_path, monkeypatch):
    from backend.ml import vibration_predictor as module

    with pytest.raises(ValueError, match="Unsafe database table"):
        module.VibrationPredictor(
            db_config={"host": "test", "user": "test", "password": "test",
                       "database": "test", "port": 3306, "table": "compressor; DROP TABLE"},
            model_path="missing.onnx",
            scaler_mean_path="missing.npy",
            scaler_scale_path="missing.npy",
        )


def test_vibration_predictor_predicts_latest_database_row(tmp_path, monkeypatch):
    from backend.ml import vibration_predictor as module

    model_path = tmp_path / "transformer.onnx"
    model_path.write_bytes(b"dummy")
    mean_path = tmp_path / "mean.npy"
    scale_path = tmp_path / "scale.npy"
    np.save(mean_path, np.zeros(6, dtype=np.float32))
    np.save(scale_path, np.ones(6, dtype=np.float32))
    bundle_path = tmp_path / "vibration_hybrid_regressor.joblib"
    joblib.dump({
        "model": DummyHybridModel(),
        "feature_names": list(VIBRATION_MODEL_FEATURES),
        "window_size": WINDOW_SIZE,
    }, bundle_path)
    monkeypatch.setattr(module.ort, "InferenceSession", lambda *args, **kwargs: DummySession())
    monkeypatch.setattr(module, "CompressorDatabase", DummyDatabase)
    predictor = module.VibrationPredictor(
        db_config={"host": "test", "user": "test", "password": "test",
                   "database": "test", "port": 3306},
        model_path=str(model_path), scaler_mean_path=str(mean_path),
        scaler_scale_path=str(scale_path), hybrid_model_path=str(bundle_path),
    )
    result = predictor.predict_latest()
    assert result["time"] == 70
    assert result["predicted_vibration"] == pytest.approx(0.97)
    predictor.close()


def test_pdm_batch_logs_vibration_prediction_and_closes(monkeypatch):
    from backend.data_pipeline import pdm_batch

    events = []
    result = {
        "predicted_vibration": 0.98,
        "actual_vibration": 1.0,
        "absolute_error": 0.02,
    }

    class FakePredictor:
        def __init__(self, **kwargs):
            events.append(("init", kwargs))

        def predict_latest(self):
            return result

        def close(self):
            events.append(("close",))

    monkeypatch.setattr(pdm_batch, "VibrationPredictor", FakePredictor)
    monkeypatch.setattr(
        pdm_batch, "log_vibration_to_influxdb",
        lambda prediction: events.append(("log", prediction)),
    )
    pdm_batch.run_vibration_prediction()
    assert events[0][0] == "init"
    assert events[1] == ("log", result)
    assert events[2] == ("close",)


def test_pdm_batch_closes_predictor_when_prediction_fails(monkeypatch):
    from backend.data_pipeline import pdm_batch

    closed = []

    class FakePredictor:
        def __init__(self, **kwargs):
            pass

        def predict_latest(self):
            raise RuntimeError("database unavailable")

        def close(self):
            closed.append(True)

    monkeypatch.setattr(pdm_batch, "VibrationPredictor", FakePredictor)
    pdm_batch.run_vibration_prediction()
    assert closed == [True]
