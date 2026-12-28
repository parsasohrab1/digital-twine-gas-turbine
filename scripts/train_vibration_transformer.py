"""Train and validate a calibrated vibration forecaster around the shipped ONNX Transformer."""
from __future__ import annotations

import json
import time
from pathlib import Path

import joblib
import numpy as np
import onnxruntime as ort
import pandas as pd
from sklearn.ensemble import ExtraTreesRegressor, HistGradientBoostingRegressor
from sklearn.linear_model import LinearRegression, Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import TimeSeriesSplit

from backend.ml.vibration_features import (
    TRANSFORMER_INPUT_FEATURES, VIBRATION_MODEL_FEATURES,
    WINDOW_SIZE, build_vibration_features,
)

ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = ROOT / "datasets" / "MASTER_DATASET.csv"
ONNX_PATH = ROOT / "artifacts" / "farid_kaki_vibration_transformer.onnx"
SCALER_MEAN_PATH = ROOT / "artifacts" / "scaler_mean.npy"
SCALER_SCALE_PATH = ROOT / "artifacts" / "scaler_scale.npy"
MODEL_PATH = ROOT / "artifacts" / "vibration_hybrid_regressor.joblib"
REPORT_PATH = ROOT / "results" / "model_optimization" / "vibration_transformer_benchmark.json"
PREDICTIONS_PATH = ROOT / "results" / "model_optimization" / "vibration_transformer_holdout_predictions.csv"


def metrics(y_true: np.ndarray, y_pred: np.ndarray, train_y: np.ndarray) -> dict:
    diff = np.diff(train_y)
    mae = float(mean_absolute_error(y_true, y_pred))
    rmse = float(mean_squared_error(y_true, y_pred) ** 0.5)
    scale_mae = max(float(np.mean(np.abs(diff))), 1e-12)
    scale_rmse = max(float(np.mean(diff ** 2) ** 0.5), 1e-12)
    return {
        "mae": mae, "rmse": rmse, "r2": float(r2_score(y_true, y_pred)),
        "wape_pct": float(np.abs(y_true - y_pred).sum() / max(np.abs(y_true).sum(), 1e-12) * 100),
        "mase": float(mae / scale_mae), "rmsse": float(rmse / scale_rmse),
        "median_absolute_error": float(np.median(np.abs(y_true - y_pred))),
        "p95_absolute_error": float(np.quantile(np.abs(y_true - y_pred), 0.95)),
        "bias": float(np.mean(y_pred - y_true)),
        "samples": int(len(y_true)),
    }


def candidate_models() -> dict:
    return {
        "linear_regression": LinearRegression(),
        "ridge": Ridge(alpha=1.0),
        "extra_trees": ExtraTreesRegressor(
            n_estimators=100, min_samples_leaf=4, max_features=0.8,
            n_jobs=-1, random_state=42,
        ),
        "hist_gradient_boosting": HistGradientBoostingRegressor(
            max_iter=140, learning_rate=0.06, l2_regularization=1.0,
            random_state=42,
        ),
    }


def main() -> None:
    started = time.time()
    required = list(TRANSFORMER_INPUT_FEATURES) + ["Vibration"]
    frame = pd.read_csv(DATA_PATH, usecols=lambda name: name in required or name in {"Time", "Timestamp"})
    missing = set(required) - set(frame.columns)
    if missing:
        raise ValueError(f"Dataset is missing required columns: {sorted(missing)}")
    frame = frame.dropna(subset=required).reset_index(drop=True)
    raw_x = frame[list(TRANSFORMER_INPUT_FEATURES)].to_numpy(dtype=np.float32)
    y = frame["Vibration"].to_numpy(dtype=np.float32)
    mean = np.load(SCALER_MEAN_PATH).astype(np.float32)
    scale = np.load(SCALER_SCALE_PATH).astype(np.float32)
    if mean.shape != (len(TRANSFORMER_INPUT_FEATURES),) or scale.shape != mean.shape:
        raise ValueError("The shipped Transformer scaler does not match its six input features.")
    if not np.isfinite(mean).all() or not np.isfinite(scale).all() or np.any(scale <= 0):
        raise ValueError("Invalid Transformer input scaler values.")
    x = (raw_x - mean) / scale

    session = ort.InferenceSession(str(ONNX_PATH), providers=["CPUExecutionProvider"])
    model_input = session.get_inputs()[0]
    model_output = session.get_outputs()[0]
    if len(model_input.shape) != 3 or model_input.shape[-1] != len(TRANSFORMER_INPUT_FEATURES):
        raise ValueError(f"Unexpected Transformer input shape: {model_input.shape}")
    transformer_output = np.empty(len(y) - WINDOW_SIZE, dtype=np.float32)
    for index, target_index in enumerate(range(WINDOW_SIZE, len(y))):
        sequence = x[target_index - WINDOW_SIZE:target_index][None, :, :]
        # The shipped ONNX graph has an internal batch=1 reshape; inference is intentionally single-row.
        value = session.run([model_output.name], {model_input.name: sequence})[0]
        transformer_output[index] = float(np.asarray(value).reshape(-1)[0])
        if (index + 1) % 20000 == 0:
            print(f"Transformer inference: {index + 1}/{len(transformer_output)}", flush=True)

    features = np.empty((len(transformer_output), len(VIBRATION_MODEL_FEATURES)), dtype=np.float32)
    for index, target_index in enumerate(range(WINDOW_SIZE, len(y))):
        features[index] = build_vibration_features(
            float(transformer_output[index]), y[target_index - WINDOW_SIZE:target_index]
        )
    targets = y[WINDOW_SIZE:]
    if len(targets) < 1000:
        raise ValueError("At least 1,000 valid post-window samples are required.")

    development_size = int(len(targets) * 0.8)
    x_dev, y_dev = features[:development_size], targets[:development_size]
    x_test, y_test = features[development_size:], targets[development_size:]
    test_target_indices = np.arange(WINDOW_SIZE + development_size, len(y))
    splitter = TimeSeriesSplit(n_splits=3)
    cv_results = {}
    for name, prototype in candidate_models().items():
        fold_results = []
        for fold, (train_idx, valid_idx) in enumerate(splitter.split(x_dev), start=1):
            candidate = __import__("sklearn.base", fromlist=["clone"]).clone(prototype)
            candidate.fit(x_dev[train_idx], y_dev[train_idx])
            prediction = candidate.predict(x_dev[valid_idx])
            fold_results.append({
                "fold": fold,
                "rmse": float(mean_squared_error(y_dev[valid_idx], prediction) ** 0.5),
                "mae": float(mean_absolute_error(y_dev[valid_idx], prediction)),
                "r2": float(r2_score(y_dev[valid_idx], prediction)),
                "train_samples": int(len(train_idx)),
                "validation_samples": int(len(valid_idx)),
            })
        cv_results[name] = {
            "folds": fold_results,
            "mean_rmse": float(np.mean([item["rmse"] for item in fold_results])),
            "mean_mae": float(np.mean([item["mae"] for item in fold_results])),
        }
        print(f"{name}: CV RMSE={cv_results[name]['mean_rmse']:.6f}", flush=True)

    selected_name = min(cv_results, key=lambda key: cv_results[key]["mean_rmse"])
    selected_model = candidate_models()[selected_name]
    selected_model.fit(x_dev, y_dev)
    prediction = selected_model.predict(x_test).astype(np.float32)
    persistence = y[test_target_indices - 1]
    holdout = metrics(y_test, prediction, y_dev)
    baseline = metrics(y_test, persistence, y_dev)
    checks = {
        "three_temporal_cv_folds": all(len(value["folds"]) == 3 for value in cv_results.values()),
        "all_candidate_metrics_finite": all(
            np.isfinite(value["mean_rmse"]) and np.isfinite(value["mean_mae"])
            for value in cv_results.values()
        ),
        "holdout_metrics_finite": all(np.isfinite(value) for value in holdout.values() if isinstance(value, (int, float))),
        "r2_above_0_85": holdout["r2"] > 0.85,
        "mae_beats_persistence": holdout["mae"] < baseline["mae"],
        "rmse_beats_persistence": holdout["rmse"] < baseline["rmse"],
        "mase_below_naive": holdout["mase"] < 1.0,
        "rmsse_below_naive": holdout["rmsse"] < 1.0,
    }
    report = {
        "status": "PASSED" if all(checks.values()) else "FAILED",
        "dataset": "datasets/MASTER_DATASET.csv",
        "dataset_provenance": "generated/synthetic project dataset; not measured field telemetry",
        "target": "one-step-ahead Vibration",
        "transformer_artifact": "artifacts/farid_kaki_vibration_transformer.onnx",
        "transformer_input_features": list(TRANSFORMER_INPUT_FEATURES),
        "transformer_window_size": WINDOW_SIZE,
        "hybrid_features": list(VIBRATION_MODEL_FEATURES),
        "split": "chronological 80/20; first 80% used for 3-fold expanding-window CV and final fit",
        "candidate_count": len(cv_results),
        "selected_model": selected_name,
        "cv": cv_results,
        "holdout": holdout,
        "persistence_baseline": baseline,
        "checks": checks,
        "runtime_seconds": round(time.time() - started, 3),
    }
    bundle = {
        "model": selected_model,
        "model_name": selected_name,
        "feature_names": list(VIBRATION_MODEL_FEATURES),
        "transformer_input_features": list(TRANSFORMER_INPUT_FEATURES),
        "window_size": WINDOW_SIZE,
        "input_mean": mean,
        "input_scale": scale,
        "dataset_provenance": report["dataset_provenance"],
    }
    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(bundle, MODEL_PATH, compress=3)
    REPORT_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")
    output = pd.DataFrame({
        "target_index": test_target_indices,
        "actual_vibration": y_test,
        "predicted_vibration": prediction,
        "persistence_baseline": persistence,
        "absolute_error": np.abs(y_test - prediction),
    })
    if "Time" in frame.columns:
        output.insert(1, "Time", frame["Time"].to_numpy()[test_target_indices])
    if "Timestamp" in frame.columns:
        output.insert(1, "Timestamp", frame["Timestamp"].to_numpy()[test_target_indices])
    output.to_csv(PREDICTIONS_PATH, index=False)
    print(json.dumps(report, indent=2), flush=True)
    if not all(checks.values()):
        raise SystemExit("Vibration Transformer acceptance gates failed.")


if __name__ == "__main__":
    main()
