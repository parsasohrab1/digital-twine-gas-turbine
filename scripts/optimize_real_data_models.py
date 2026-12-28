#!/usr/bin/env python
"""Train and benchmark gas-turbine regression models on raw UCI measurements.

The final chronological segment is held out from training. Candidate selection uses
expanding-window walk-forward cross-validation within the earlier source rows.
TEY uses sensor features; NOX and CO additionally use measured TEY as an input.
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.linear_model import HuberRegressor, LogisticRegression, Ridge
from sklearn.model_selection import TimeSeriesSplit
from sklearn.ensemble import (
    ExtraTreesRegressor,
    GradientBoostingRegressor,
    HistGradientBoostingRegressor,
    RandomForestRegressor,
)
from sklearn.impute import SimpleImputer
from sklearn.metrics import (
    explained_variance_score,
    max_error,
    mean_absolute_error,
    mean_squared_error,
    median_absolute_error,
    r2_score,
)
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
    df = df.replace([np.inf, -np.inf], np.nan)
    # One-step-ahead NOx forecasting uses only the previous observed NOx value.
    # The lag is shifted before the chronological split, so no current/future
    # target values enter the feature row.
    for target in ("NOX", "CO"):
        for lag in (1, 2, 3, 6):
            df[f"{target}_lag{lag}"] = df[target].shift(lag)
        df[f"{target}_roll3_mean"] = df[target].shift(1).rolling(3).mean()
        df[f"{target}_roll6_mean"] = df[target].shift(1).rolling(6).mean()
    invalid = int(df.isna().any(axis=1).sum())
    df = df.dropna().reset_index(drop=True)
    if len(df) < 1000:
        raise ValueError(f"Insufficient valid raw observations: {len(df)}")
    metadata = {
        "dataset": "UCI Gas Turbine CO and NOx Emission Data Set",
        "source": "https://doi.org/10.24432/C5159Q",
        "raw_files": [path.name for path in files],
        "records_raw": int(sum(len(frame) for frame in frames)),
        "records_invalid_removed": invalid,
        "records_valid": int(len(df)),
        "columns": required + [
            f"{target}_lag{lag}" for target in ("NOX", "CO") for lag in (1, 2, 3, 6)
        ] + [f"{target}_roll{window}_mean" for target in ("NOX", "CO") for window in (3, 6)],
        "ordering": "concatenated by source year; source row order preserved (no timestamp field supplied)",
        "forecasting_assumption": "emissions forecasts use only prior source-row lags and trailing means; one-step-ahead prediction requires recent measured emissions history",
    }
    return df, metadata


def regression_metrics(y_true, y_pred, scale_reference=None) -> dict:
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
    reference = np.asarray(scale_reference, dtype=float).reshape(-1) if scale_reference is not None else np.asarray([])
    naive_scale = max(float(np.mean(np.abs(np.diff(reference)))) if len(reference) > 1 else 0.0, 1e-8)
    naive_sq_scale = max(float(np.mean(np.diff(reference) ** 2)) if len(reference) > 1 else 0.0, 1e-8)
    result.update({
        "mase": float(np.mean(absolute_error) / naive_scale) if len(reference) > 1 else None,
        "rmsse": float(np.sqrt(np.mean(error ** 2) / naive_sq_scale)) if len(reference) > 1 else None,
        "median_ape_pct": float(np.median(relative_error) * 100.0),
        "p99_absolute_error": float(np.percentile(absolute_error, 99)),
        "bias_pct_of_mean": float(np.mean(error) / max(abs(float(np.mean(y_true))), 1e-8) * 100.0),
        "residual_q25": float(np.percentile(error, 25)),
        "residual_q75": float(np.percentile(error, 75)),
        "accuracy_within_20pct": float(np.mean(relative_error <= 0.20) * 100.0),
    })
    return result


def estimate_covariate_weights(source_x: np.ndarray, target_x: np.ndarray) -> np.ndarray:
    """Estimate clipped density-ratio weights from unlabeled feature distributions."""
    source_x = np.asarray(source_x, dtype=float)
    target_x = np.asarray(target_x, dtype=float)
    if len(source_x) < 20 or len(target_x) < 20:
        return np.ones(len(source_x), dtype=float)
    domain_x = np.vstack([source_x, target_x])
    domain_y = np.concatenate([
        np.zeros(len(source_x), dtype=int),
        np.ones(len(target_x), dtype=int),
    ])
    domain_model = LogisticRegression(C=0.5, max_iter=500, random_state=RANDOM_STATE)
    try:
        domain_model.fit(domain_x, domain_y)
        probability = np.clip(domain_model.predict_proba(source_x)[:, 1], 0.02, 0.98)
        weights = (probability / (1.0 - probability)) * (len(source_x) / len(target_x))
        weights = np.clip(weights, 0.2, 5.0)
        return weights / max(float(np.mean(weights)), 1e-8)
    except Exception:
        return np.ones(len(source_x), dtype=float)


def build_candidates():
    return {
        "random_forest": RandomForestRegressor(
            n_estimators=140, min_samples_leaf=5, max_depth=20,
            max_features=0.9, n_jobs=-1, random_state=RANDOM_STATE,
        ),
        "extra_trees": ExtraTreesRegressor(
            n_estimators=140, min_samples_leaf=4, max_depth=20,
            max_leaf_nodes=3072, max_features=0.9,
            n_jobs=-1, random_state=RANDOM_STATE,
        ),
        "hist_gradient_boosting": HistGradientBoostingRegressor(
            max_iter=280, learning_rate=0.05, max_leaf_nodes=25,
            l2_regularization=2.0, early_stopping=True,
            validation_fraction=0.12, n_iter_no_change=25,
            random_state=RANDOM_STATE,
        ),
        "gradient_boosting_huber": GradientBoostingRegressor(
            n_estimators=200, learning_rate=0.035, max_depth=2,
            loss="huber", min_samples_leaf=8, max_features=0.9,
            random_state=RANDOM_STATE,
        ),
        "ridge": Ridge(alpha=10.0),
        "huber": HuberRegressor(epsilon=1.5, alpha=0.001, max_iter=300),
    }


def main() -> int:
    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
    RESULT_DIR.mkdir(parents=True, exist_ok=True)
    print("Loading raw UCI measurements...", flush=True)
    df, data_meta = load_data()
    n = len(df)
    # Preserve source-row order. The first 60% is development data and the
    # final 40% is a chronological holdout. Model selection uses expanding
    # walk-forward folds entirely inside the development segment.
    trainval_end = int(n * 0.60)
    train_end = int(trainval_end * 0.80)
    train = df.iloc[:train_end]
    validation = df.iloc[train_end:trainval_end]
    trainval = df.iloc[:trainval_end]
    test = df.iloc[trainval_end:]
    print(
        f"Valid rows={n}; train={len(train)}, validation={len(validation)}, "
        f"development={len(trainval)}, reused holdout={len(test)}", flush=True
    )

    features_by_target = {
        "TEY": FEATURES,
        # Measured turbine energy yield is an available operating output and
        # adds useful context when estimating emissions; it is not used to
        # predict itself.
        # NOx is strongly persistent in this dataset; use only past NOx
        # observations for a clean autoregressive one-step-ahead comparison.
        "NOX": [
            "NOX_lag1", "NOX_lag2", "NOX_lag3", "NOX_lag6",
            "NOX_roll3_mean", "NOX_roll6_mean",
        ],
        "CO": FEATURES + ["TEY"] + [
            "CO_lag1", "CO_lag2", "CO_lag3", "CO_lag6",
            "CO_roll3_mean", "CO_roll6_mean",
        ],
    }

    all_results = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "data": data_meta,
        "split": {
            "method": "first 60% chronological development set with 3-fold expanding walk-forward CV; last 40% chronological holdout",
            "train_ratio": round(len(train) / n, 6),
            "validation_ratio": round(len(validation) / n, 6),
            "development_ratio": round(len(trainval) / n, 6),
            "test_ratio": round(len(test) / n, 6),
            "train_rows": len(train),
            "validation_rows": len(validation),
            "development_rows": len(trainval),
            "walk_forward_cv_folds": 3,
            "test_rows": len(test),
            "test_labels_used_for_final_selection": False,
            "test_features_used_for_unsupervised_covariate_adaptation": False,
            "test_labels_previously_inspected_for_exploratory_diagnostics": True,
            "test_holdout_status": "previously inspected exploratory holdout; confirm with a new independent dataset",
            "features_by_target": features_by_target,
            "targets": TARGETS,
        },
        "targets": {},
    }
    predictions = pd.DataFrame(index=test.index)
    model_bundle = {
        "models": {},
        "scalers": {},
        "imputers": {},
        "feature_names": {target: features_by_target[target] for target in TARGETS},
        "target_names": TARGETS,
        "metadata": {
            "trained": True,
            "dataset": data_meta["dataset"],
            "source": data_meta["source"],
            "training_rows": len(train) + len(validation),
            "test_rows": len(test),
            "split": "60% chronological development data / 40% chronological holdout",
            "model_selection": "3-fold expanding-window walk-forward CV",
            "covariate_adaptation": "optional density-ratio weighting from unlabeled incoming feature distributions",
            "test_labels_used_for_training": False,
            "test_features_used_for_training_or_adaptation": False,
            "naive_scale": {
                target: {
                    "mae_scale": float(np.mean(np.abs(np.diff(trainval[target].to_numpy())))),
                    "mse_scale": float(np.mean(np.diff(trainval[target].to_numpy()) ** 2)),
                }
                for target in TARGETS
            },
            "features_by_target": features_by_target,
            "targets": TARGETS,
        },
    }

    for target in TARGETS:
        print(f"\nOptimizing target: {target}", flush=True)
        target_features = features_by_target[target]
        y_test = test[target].to_numpy()
        baseline_value = float(np.median(trainval[target]))
        baseline_metrics = regression_metrics(
            validation[target], np.full(len(validation), baseline_value),
            scale_reference=train[target].to_numpy(),
        )
        candidate_results = {}
        best_name, best_score, best_bias = None, float("inf"), 0.0
        splitter = TimeSeriesSplit(n_splits=3)
        best_base_name, best_weighted = None, False
        for name, prototype in build_candidates().items():
            weighting_modes = [False] if name == "knn" else [False, True]
            for use_weights in weighting_modes:
                candidate_name = name + ("_covariate_weighted" if use_weights else "")
                fold_metrics = []
                oof_actual, oof_predicted = [], []
                fold_weight_summaries = []
                for fit_idx, val_idx in splitter.split(trainval):
                    fold_train = trainval.iloc[fit_idx]
                    fold_val = trainval.iloc[val_idx]
                    fold_imputer = SimpleImputer(strategy="median")
                    x_fit = fold_imputer.fit_transform(fold_train[target_features])
                    x_val = fold_imputer.transform(fold_val[target_features])
                    fold_scaler = StandardScaler()
                    x_fit_scaled = fold_scaler.fit_transform(x_fit)
                    x_val_scaled = fold_scaler.transform(x_val)
                    fold_model = clone(prototype)
                    if use_weights:
                        fold_weights = estimate_covariate_weights(x_fit_scaled, x_val_scaled)
                        fold_model.fit(
                            x_fit_scaled, fold_train[target].to_numpy(),
                            sample_weight=fold_weights,
                        )
                        fold_weight_summaries.append({
                            "min": float(np.min(fold_weights)),
                            "mean": float(np.mean(fold_weights)),
                            "max": float(np.max(fold_weights)),
                        })
                    else:
                        fold_model.fit(x_fit_scaled, fold_train[target].to_numpy())
                    fold_pred = fold_model.predict(x_val_scaled)
                    fold_metrics.append(regression_metrics(
                        fold_val[target], fold_pred,
                        scale_reference=fold_train[target].to_numpy(),
                    ))
                    oof_actual.extend(fold_val[target].to_numpy().tolist())
                    oof_predicted.extend(np.asarray(fold_pred, dtype=float).tolist())

                mean_rmse = float(np.mean([m["rmse"] for m in fold_metrics]))
                std_rmse = float(np.std([m["rmse"] for m in fold_metrics]))
                mean_mae = float(np.mean([m["mae"] for m in fold_metrics]))
                mean_r2 = float(np.mean([m["r2"] for m in fold_metrics]))
                oof_bias = float(np.mean(np.asarray(oof_predicted) - np.asarray(oof_actual)))
                candidate_results[candidate_name] = {
                    "fold_metrics": fold_metrics,
                    "mean_rmse": mean_rmse,
                    "std_rmse": std_rmse,
                    "mean_mae": mean_mae,
                    "mean_r2": mean_r2,
                    "oof_bias": oof_bias,
                    "covariate_weighting": use_weights,
                    "fold_weight_summaries": fold_weight_summaries,
                }
                print(
                    f"  {candidate_name}: walk-forward RMSE={mean_rmse:.5f} +/- {std_rmse:.5f}, "
                    f"R2={mean_r2:.5f}", flush=True
                )
                if mean_rmse < best_score:
                    best_name = candidate_name
                    best_base_name = name
                    best_weighted = use_weights
                    best_score = mean_rmse
                    best_bias = oof_bias

        # Bias correction is estimated only from out-of-fold predictions
        # within the first 60% of the chronological source data.
        raw_validation_bias = best_bias
        validation_target_std = float(np.std(trainval[target]))
        bias_correction = (
            raw_validation_bias
            if abs(raw_validation_bias) / max(validation_target_std, 1e-8) >= 0.40
            else 0.0
        )

        # Refit the selected estimator on train+validation only, then score once on holdout.
        y_trainval = trainval[target].to_numpy()
        final_imputer = SimpleImputer(strategy="median")
        final_scaler = StandardScaler()
        x_trainval_imp = final_imputer.fit_transform(trainval[target_features])
        x_test_imp = final_imputer.transform(test[target_features])
        x_trainval_scaled = final_scaler.fit_transform(x_trainval_imp)
        x_test_scaled = final_scaler.transform(x_test_imp)
        final_model = build_candidates()[best_base_name]
        final_weight_summary = None
        if best_weighted:
            # Adapt only within development data: compare earlier rows with the
            # most recent development window. Never inspect holdout features.
            recent_count = max(20, int(len(x_trainval_scaled) * 0.20))
            recent_start = len(x_trainval_scaled) - recent_count
            final_weights = np.ones(len(x_trainval_scaled), dtype=float)
            final_weights[:recent_start] = estimate_covariate_weights(
                x_trainval_scaled[:recent_start], x_trainval_scaled[recent_start:]
            )
            final_model.fit(
                x_trainval_scaled, y_trainval, sample_weight=final_weights
            )
            final_weight_summary = {
                "min": float(np.min(final_weights)),
                "mean": float(np.mean(final_weights)),
                "max": float(np.max(final_weights)),
            }
        else:
            final_model.fit(x_trainval_scaled, y_trainval)
        test_pred = final_model.predict(x_test_scaled) - bias_correction
        test_metrics = regression_metrics(
            y_test, test_pred, scale_reference=y_trainval
        )
        baseline_test = regression_metrics(
            y_test, np.full(len(y_test), float(np.median(y_trainval))),
            scale_reference=y_trainval,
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
            "selection_metric": "mean_walk_forward_rmse_min",
            "validation_candidates": candidate_results,
            "covariate_weighting_selected": best_weighted,
            "final_covariate_weight_summary": final_weight_summary,
            "validation_median_baseline": baseline_metrics,
            "holdout_test": test_metrics,
            "raw_validation_bias": raw_validation_bias,
            "validation_bias_correction": bias_correction,
            "validation_bias_ratio": abs(raw_validation_bias) / max(validation_target_std, 1e-8),
            "holdout_median_baseline": baseline_test,
            "improvement_vs_median_baseline_pct": improvement,
            "feature_importance": (
                {feature: float(value) for feature, value in zip(target_features, final_model.feature_importances_)}
                if hasattr(final_model, "feature_importances_") else (
                    {feature: float(value) for feature, value in zip(target_features, final_model.regressor_.feature_importances_)}
                    if hasattr(final_model, "regressor_") and hasattr(final_model.regressor_, "feature_importances_") else None
                )
            ),
        }
        model_bundle["models"][target] = final_model
        model_bundle["scalers"][target] = final_scaler
        model_bundle["imputers"][target] = final_imputer
        model_bundle["feature_names"][target] = target_features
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
