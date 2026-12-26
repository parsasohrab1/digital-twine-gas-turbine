"""Validate the vibration Transformer/hybrid bundle and its temporal holdout gates."""
from __future__ import annotations

import json
from pathlib import Path

import joblib
import numpy as np
import onnxruntime as ort
import pandas as pd

from backend.ml.vibration_features import (
    TRANSFORMER_INPUT_FEATURES, VIBRATION_MODEL_FEATURES, WINDOW_SIZE,
    build_vibration_features,
)

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results" / "model_optimization"
REPORT_PATH = RESULTS / "vibration_transformer_benchmark.json"
MODEL_PATH = ROOT / "artifacts" / "vibration_hybrid_regressor.joblib"
ONNX_PATH = ROOT / "artifacts" / "farid_kaki_vibration_transformer.onnx"
MEAN_PATH = ROOT / "artifacts" / "scaler_mean.npy"
SCALE_PATH = ROOT / "artifacts" / "scaler_scale.npy"


def main() -> int:
    report = json.loads(REPORT_PATH.read_text(encoding="utf-8"))
    bundle = joblib.load(MODEL_PATH)
    session = ort.InferenceSession(str(ONNX_PATH), providers=["CPUExecutionProvider"])
    mean = np.load(MEAN_PATH).astype(np.float32)
    scale = np.load(SCALE_PATH).astype(np.float32)
    checks = dict(report["checks"])
    checks["bundle_feature_schema_matches"] = (
        bundle.get("feature_names") == list(VIBRATION_MODEL_FEATURES)
        and bundle.get("transformer_input_features") == list(TRANSFORMER_INPUT_FEATURES)
    )
    checks["bundle_window_size_matches"] = bundle.get("window_size") == WINDOW_SIZE
    checks["scaler_shape_matches"] = mean.shape == scale.shape == (6,)
    checks["onnx_input_schema_matches"] = (
        len(session.get_inputs()[0].shape) == 3
        and session.get_inputs()[0].shape[-1] == 6
    )
    sample_frame = pd.read_csv(
        ROOT / "datasets" / "MASTER_DATASET.csv",
        usecols=list(TRANSFORMER_INPUT_FEATURES) + ["Vibration"],
        nrows=WINDOW_SIZE,
    )
    vibration_history = sample_frame["Vibration"].to_numpy(dtype=np.float32)
    sample = sample_frame[list(TRANSFORMER_INPUT_FEATURES)].to_numpy(dtype=np.float32)
    normalized = (sample - mean) / scale
    sample_output = session.run(
        [session.get_outputs()[0].name],
        {session.get_inputs()[0].name: normalized[None, :, :]},
    )[0]
    checks["onnx_single_window_inference_finite"] = bool(np.isfinite(sample_output).all())
    checks["hybrid_model_is_loadable"] = hasattr(bundle.get("model"), "predict")
    hybrid_features = build_vibration_features(float(sample_output.reshape(-1)[0]), vibration_history)[None, :]
    hybrid_prediction = bundle["model"].predict(hybrid_features)
    checks["hybrid_single_window_inference_finite"] = bool(np.isfinite(hybrid_prediction).all())
    result = {
        "status": "PASSED" if all(checks.values()) else "FAILED",
        "dataset_provenance": report["dataset_provenance"],
        "selected_model": report["selected_model"],
        "holdout": report["holdout"],
        "persistence_baseline": report["persistence_baseline"],
        "checks": checks,
    }
    report["validation"] = result
    REPORT_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")
    (RESULTS / "vibration_transformer_validation.json").write_text(
        json.dumps(result, indent=2), encoding="utf-8"
    )
    print(json.dumps(result, indent=2))
    return 0 if result["status"] == "PASSED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
