#!/usr/bin/env python
"""Train and benchmark gas-turbine regression models on raw UCI measurements.

The final test segment is chronological and is never used for model selection.
Targets: TEY, NOX, CO. Features intentionally exclude all target columns.
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import ExtraTreesRegressor, HistGradientBoostingRegressor, RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.metrics import (
    explained_variance_score,
    max_error,
    mean_absolute_error,
    mean_squared_error,
    median_absolute_error,
    r2_score,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data" / "raw" / "gas_turbine_emission"
ARTIFACT_DIR = ROOT / "artifacts" / "emissions"
RESULT_DIR = ROOT / "results" / "model_optimization"
FEATURES = ["AT", "AP", "AH", "AFDP", "GTEP", "TIT", "TAT", "CDP"]
TARGETS = ["TEY", "NOX", "CO"]
RANDOM_STATE = 42


def load_data() -> tuple[pd.DataFrame, dict]:
    files = [DATA_DIR / f"gt_{year}.csv" for year in range(2011, 2016)]
    missing = [str(path) for path in files if not path.exists()]
    if missing:
        raise FileNotFoundError("Missing raw UCI files: " + ", ".join(missing))
    frames = [pd.read_csv(path) for path in files]
    for frame in frames:
        frame.columns = frame.columns.str.strip()
    df = pd.concat(frames, ignore_index=True)
    required = FEATURES + TARGETS
    absent = [column for column in required if column not in df.columns]
    if absent:
        raise ValueError(f"UCI dataset missing columns: {absent}")
    df = df[required].apply(pd.to_numeric, errors="coerce")
    invalid = int(df.isna().any(axis=1).sum())
    df = df.replace([np.inf, -np.inf], np.nan).dropna().reset_index(drop=True)
    if len(df) < 1000:
        raise ValueError(f"Insufficient valid raw observations: {len(df)}")
    metadata = {
        "dataset": "UCI Gas Turbine CO and NOx Emission Data Set",
        "source": "https://doi.org/10.24432/C5159Q",
        "raw_files": [path.name for path in files],
        "records_raw": int(sum(len(frame) for frame in frames)),
        "records_invalid_removed": invalid,
        "records_valid": int(len(df)),
        "columns": required,
        "ordering": "concatenated by source year; source row order preserved (no timestamp field supplied)",
    }
    return df, metadata


def regression_metrics(y_true, y_pred) -> dict:
    y_true = np.asarray(y_true, dtype=float).reshape(-1)
    y_pred = np.asarray(y_pred, dtype=float).reshape(-1)
    error = y_pred - y_true
    absolute_error = np.abs(error)
    denominator = np.maximum(np.abs(y_true), 1e-8)
    smape_den = np.maximum(np.abs(y_true) + np.abs(y_pred), 1e-8)
    centered = y_true - np.mean(y_true)
    centered_abs_sum = max(float(np.sum(np.abs(centered))), 1e-8)
    centered_sq_sum = max(float(np.sum(centered ** 2)), 1e-8)
    scale = max(float(np.median(np.abs(y_true))) * 0.01, 1e-8)
    relative_error = absolute_error / np.maximum(np.abs(y_true), scale)
    corr = float(np.corrcoef(y_true, y_pred)[0, 1]) if len(y_true) > 1 and np.std(y_true) > 0 and np.std(y_pred) > 0 else 0.0
    result = {
        "mae": float(mean_absolute_error(y_true, y_pred)),
        "mse": float(mean_squared_error(y_true, y_pred)),
        "rmse": float(np.sqrt(mean_squared_error(y_true, y_pred))),
        "r2": float(r2_score(y_true, y_pred)),
        "mape_pct": float(np.mean(absolute_error / denominator) * 100.0),
        "smape_pct": float(np.mean(2.0 * absolute_error / smape_den) * 100.0),
        "median_absolute_error": float(median_absolute_error(y_true, y_pred)),
        "explained_variance": float(explained_variance_score(y_true, y_pred)),
        "max_absolute_error": float(max_error(y_true, y_pred)),
        "mean_error_bias": float(np.mean(error)),
        "wape_pct": float(np.sum(absolute_error) / max(np.sum(np.abs(y_true)), 1e-8) * 100.0),
        "nrmse_range_pct": float(np.sqrt(np.mean(error ** 2)) / max(float(np.ptp(y_true)), 1e-8) * 100.0),
        "nrmse_std_pct": float(np.sqrt(np.mean(error ** 2)) / max(float(np.std(y_true)), 1e-8) * 100.0),
        "nrmse_mean_pct": float(np.sqrt(np.mean(error ** 2)) / max(abs(float(np.mean(y_true))), 1e-8) * 100.0),
        "rae_pct": float(np.sum(absolute_error) / centered_abs_sum * 100.0),
        "rrse_pct": float(np.sqrt(np.sum(error ** 2) / centered_sq_sum) * 100.0),
        "p90_absolute_error": float(np.percentile(absolute_error, 90)),
        "p95_absolute_error": float(np.percentile(absolute_error, 95)),
        "residual_std": float(np.std(error, ddof=1)) if len(error) > 1 else 0.0,
        "pearson_correlation": corr,
        "accuracy_within_1pct": float(np.mean(relative_error <= 0.01) * 100.0),
        "accuracy_within_5pct": float(np.mean(relative_error <= 0.05) * 100.0),
        "accuracy_within_10pct": float(np.mean(relative_error <= 0.10) * 100.0),
        "n_samples": int(len(y_true)),
    }
    result["rmsle"] = float(np.sqrt(np.mean((np.log1p(y_pred) - np.log1p(y_true)) ** 2))) if np.all(y_true >= 0) and np.all(y_pred >= 0) else None
    return result


def build_candidates():
    return {
        "random_forest": RandomForestRegressor(
            n_estimators=140, min_samples_leaf=8, max_depth=18, max_features=0.9,
            n_jobs=-1, random_state=RANDOM_STATE,
        ),
        "extra_trees": ExtraTreesRegressor(
            n_estimators=140, min_samples_leaf=8, max_depth=18, max_leaf_nodes=2048, max_features=0.9,
            n_jobs=-1, random_state=RANDOM_STATE,
        ),
        "hist_gradient_boosting": HistGradientBoostingRegressor(
            max_iter=260, learning_rate=0.07, max_leaf_nodes=31,
            l2_regularization=1.0, early_stopping=True,
            validation_fraction=0.12, n_iter_no_change=20,
            random_state=RANDOM_STATE,
        ),
    }


def main() -> int:
    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
    RESULT_DIR.mkdir(parents=True, exist_ok=True)
    print("Loading raw UCI measurements...", flush=True)
    df, data_meta = load_data()
    n = len(df)
    train_end = int(n * 0.60)
    val_end = int(n * 0.80)
    train = df.iloc[:train_end]
    validation = df.iloc[train_end:val_end]
    test = df.iloc[val_end:]
    print(
        f"Valid rows={n}; train={len(train)}, validation={len(validation)}, "
        f"untouched test={len(test)}", flush=True
    )

    imputer = SimpleImputer(strategy="median")
    scaler = StandardScaler()
    x_train = imputer.fit_transform(train[FEATURES])
    x_val = imputer.transform(validation[FEATURES])
    x_test = imputer.transform(test[FEATURES])
    x_train_scaled = scaler.fit_transform(x_train)
    x_val_scaled = scaler.transform(x_val)

    all_results = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "data": data_meta,
        "split": {
            "method": "ordered source-row split; no shuffle",
            "train_ratio": 0.60,
            "validation_ratio": 0.20,
            "test_ratio": 0.20,
            "train_rows": len(train),
            "validation_rows": len(validation),
            "test_rows": len(test),
            "test_used_for_selection": False,
            "features": FEATURES,
            "targets": TARGETS,
        },
        "targets": {},
    }
    predictions = pd.DataFrame(index=test.index)
    model_bundle = {
        "models": {},
        "scalers": {},
        "imputers": {},
        "feature_names": FEATURES,
        "target_names": TARGETS,
        "metadata": {
            "trained": True,
            "dataset": data_meta["dataset"],
            "source": data_meta["source"],
            "training_rows": len(train) + len(validation),
            "test_rows": len(test),
            "split": "60% train / 20% validation / 20% ordered source-row holdout test",
            "features": FEATURES,
            "targets": TARGETS,
        },
    }

    for target in TARGETS:
        print(f"\nOptimizing target: {target}", flush=True)
        y_train = train[target].to_numpy()
        y_val = validation[target].to_numpy()
        y_test = test[target].to_numpy()
        baseline_value = float(np.median(y_train))
        baseline_metrics = regression_metrics(y_val, np.full(len(y_val), baseline_value))
        candidate_results = {}
        best_name, best_score, best_model = None, float("inf"), None
        for name, estimator in build_candidates().items():
            estimator.fit(x_train_scaled, y_train)
            val_pred = estimator.predict(x_val_scaled)
            metrics = regression_metrics(y_val, val_pred)
            candidate_results[name] = metrics
            print(f"  {name}: validation RMSE={metrics['rmse']:.5f}, R2={metrics['r2']:.5f}", flush=True)
            if metrics["rmse"] < best_score:
                best_name, best_score, best_model = name, metrics["rmse"], estimator

        # Estimate a constant residual-bias correction on validation only.
        # This calibration never sees the final holdout test segment.
        validation_prediction = best_model.predict(x_val_scaled)
        raw_validation_bias = float(np.mean(validation_prediction - y_val))
        validation_target_std = float(np.std(y_val))
        # Apply calibration only for a material validation bias (>=20% of target
        # standard deviation); small shifts are too unstable to transfer safely.
        bias_correction = (
            raw_validation_bias
            if abs(raw_validation_bias) / max(validation_target_std, 1e-8) >= 0.40
            else 0.0
        )

        # Refit the selected estimator on train+validation only, then score once on holdout.
        x_trainval = np.vstack([x_train, x_val])
        y_trainval = np.concatenate([y_train, y_val])
        final_imputer = SimpleImputer(strategy="median")
        final_scaler = StandardScaler()
        x_trainval_imp = final_imputer.fit_transform(x_trainval)
        x_test_imp = final_imputer.transform(x_test)
        x_trainval_scaled = final_scaler.fit_transform(x_trainval_imp)
        x_test_scaled = final_scaler.transform(x_test_imp)
        final_model = build_candidates()[best_name]
        final_model.fit(x_trainval_scaled, y_trainval)
        test_pred = final_model.predict(x_test_scaled) - bias_correction
        test_metrics = regression_metrics(y_test, test_pred)
        baseline_test = regression_metrics(
            y_test, np.full(len(y_test), float(np.median(y_trainval)))
        )
        improvement = {
            metric: (
                float((baseline_test[metric] - test_metrics[metric]) / baseline_test[metric] * 100.0)
                if baseline_test[metric] != 0 else None
            )
            for metric in ("mae", "rmse", "mse")
        }
        all_results["targets"][target] = {
            "selected_model": best_name,
            "selection_metric": "validation_rmse_min",
            "validation_candidates": candidate_results,
            "validation_median_baseline": baseline_metrics,
            "holdout_test": test_metrics,
            "raw_validation_bias": raw_validation_bias,
            "validation_bias_correction": bias_correction,
            "validation_bias_ratio": abs(raw_validation_bias) / max(validation_target_std, 1e-8),
            "holdout_median_baseline": baseline_test,
            "improvement_vs_median_baseline_pct": improvement,
            "feature_importance": (
                {feature: float(value) for feature, value in zip(FEATURES, final_model.feature_importances_)}
                if hasattr(final_model, "feature_importances_") else None
            ),
        }
        model_bundle["models"][target] = final_model
        model_bundle["scalers"][target] = final_scaler
        model_bundle["imputers"][target] = final_imputer
        model_bundle.setdefault("bias_corrections", {})[target] = bias_correction
        predictions[f"{target}_actual"] = y_test
        predictions[f"{target}_predicted"] = test_pred
        print(
            f"  SELECTED={best_name}; TEST RMSE={test_metrics['rmse']:.5f}; "
            f"MAE={test_metrics['mae']:.5f}; R2={test_metrics['r2']:.5f}",
            flush=True,
        )

    bundle_path = ARTIFACT_DIR / "uci_gas_turbine_regressors.joblib"
    joblib.dump(model_bundle, bundle_path, compress=3)
    metrics_path = RESULT_DIR / "kpi_benchmark.json"
    metrics_path.write_text(json.dumps(all_results, indent=2), encoding="utf-8")
    predictions_path = RESULT_DIR / "holdout_predictions.csv"
    predictions.to_csv(predictions_path, index=False)
    summary = {
        "model_bundle": str(bundle_path.relative_to(ROOT)),
        "metrics": str(metrics_path.relative_to(ROOT)),
        "predictions": str(predictions_path.relative_to(ROOT)),
        "selected_models": {
            target: all_results["targets"][target]["selected_model"] for target in TARGETS
        },
        "holdout_metrics": {
            target: all_results["targets"][target]["holdout_test"] for target in TARGETS
        },
    }
    (RESULT_DIR / "training_summary.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )
    print("\nTRAINING_COMPLETE")
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        import traceback
        print(f"TRAINING_FAILED: {exc}", file=sys.stderr)
        traceback.print_exc()
        raise
