"""Leak-free engine-level RUL benchmark on NASA C-MAPSS run-to-failure data.

C-MAPSS is a physics-based simulated engine dataset, not field telemetry.
The official test split and RUL_FD*.txt labels are used only for final scoring.
"""
from __future__ import annotations

import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import ExtraTreesRegressor, RandomForestRegressor, HistGradientBoostingRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/raw/nasa_cmapss/extracted"
OUT = ROOT / "results/model_optimization/rul_cmapss"
ARTIFACTS = ROOT / "artifacts/rul_cmapss"
COLS = ["unit", "cycle", "setting1", "setting2", "setting3"] + [f"s{i}" for i in range(1, 22)]
SET_IDS = ["FD001", "FD002", "FD003", "FD004"]
CAP = 125
SEED = 42


def read_txt(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path, sep=r"\s+", header=None)
    df = df.dropna(axis=1, how="all")
    df.columns = COLS[:df.shape[1]]
    return df


def make_features(df: pd.DataFrame) -> pd.DataFrame:
    d = df.copy()
    sensor_cols = [f"s{i}" for i in range(1, 22)]
    group = d.groupby("unit", sort=False)
    for col in sensor_cols:
        d[f"{col}_mean10"] = group[col].transform(lambda x: x.rolling(10, min_periods=1).mean())
        d[f"{col}_std10"] = group[col].transform(lambda x: x.rolling(10, min_periods=2).std()).fillna(0.0)
    d["cycle"] = d["cycle"].astype(float)
    return d.replace([np.inf, -np.inf], np.nan).fillna(0.0)


def metrics(y, pred):
    y = np.asarray(y, dtype=float)
    pred = np.asarray(pred, dtype=float)
    err = pred - y
    abs_err = np.abs(err)
    # Standard asymmetric PHM/NASA-style score: overprediction is penalized more heavily.
    score = float(np.sum(np.where(err < 0, np.expm1(-err / 13.0), np.expm1(err / 10.0))))
    return {
        "mae": float(mean_absolute_error(y, pred)),
        "mse": float(mean_squared_error(y, pred)),
        "rmse": float(np.sqrt(mean_squared_error(y, pred))),
        "r2": float(r2_score(y, pred)),
        "median_absolute_error": float(np.median(abs_err)),
        "p90_absolute_error": float(np.percentile(abs_err, 90)),
        "p95_absolute_error": float(np.percentile(abs_err, 95)),
        "max_absolute_error": float(np.max(abs_err)),
        "mean_error_bias": float(np.mean(err)),
        "residual_std": float(np.std(err, ddof=1)) if len(err) > 1 else 0.0,
        "pearson_correlation": float(np.corrcoef(y, pred)[0, 1]) if len(y) > 1 and np.std(y) > 0 and np.std(pred) > 0 else 0.0,
        "within_10_cycles_pct": float(np.mean(abs_err <= 10) * 100),
        "within_20_cycles_pct": float(np.mean(abs_err <= 20) * 100),
        "within_30_cycles_pct": float(np.mean(abs_err <= 30) * 100),
        "phm_asymmetric_score": score,
        "n_engines": int(len(y)),
    }


def make_model_candidates():
    return {
        "random_forest": RandomForestRegressor(
            n_estimators=70, min_samples_leaf=4, max_features=0.8,
            n_jobs=-1, random_state=SEED,
        ),
        "extra_trees": ExtraTreesRegressor(
            n_estimators=70, min_samples_leaf=4, max_features=0.8,
            n_jobs=-1, random_state=SEED,
        ),
        "hist_gradient_boosting": HistGradientBoostingRegressor(
            max_iter=120, learning_rate=0.06, max_leaf_nodes=21,
            l2_regularization=1.0, early_stopping=True, random_state=SEED,
        ),
    }


def engine_last_rows(frame: pd.DataFrame) -> pd.DataFrame:
    return frame.sort_values(["unit", "cycle"]).groupby("unit", sort=False).tail(1)


def sample_engine_rows(frame: pd.DataFrame, max_per_engine: int = 120) -> pd.DataFrame:
    """Keep evenly spaced cycles per engine so long trajectories do not dominate."""
    parts = []
    for _, group in frame.groupby("unit", sort=False):
        count = min(len(group), max_per_engine)
        positions = np.linspace(0, len(group) - 1, count).astype(int)
        parts.append(group.iloc[positions])
    return pd.concat(parts, ignore_index=True)


def run_one(set_id: str):
    train_raw = read_txt(DATA / f"train_{set_id}.txt")
    test_raw = read_txt(DATA / f"test_{set_id}.txt")
    true_rul = np.loadtxt(DATA / f"RUL_{set_id}.txt").reshape(-1)
    train_raw["rul"] = (train_raw.groupby("unit")["cycle"].transform("max") - train_raw["cycle"]).clip(upper=CAP)
    train_feat = make_features(train_raw)
    test_feat = make_features(test_raw)
    feature_cols = [c for c in train_feat.columns if c not in ("unit", "rul")]
    units = np.sort(train_feat["unit"].unique())
    n_val = max(1, int(round(len(units) * 0.20)))
    val_units = set(units[-n_val:])
    fit_mask = ~train_feat["unit"].isin(val_units)
    fit_rows = sample_engine_rows(train_feat.loc[fit_mask])

    # Validate at an intermediate engine cycle, not at the final failure row.
    # The final row has RUL=0 for every training engine and creates a
    # degenerate validation target. Each validation engine is held out in full;
    # its selected cutoff uses only features available up to that cycle.
    rng = np.random.default_rng(SEED + int(set_id[-1]))
    validation_rows = []
    for unit in sorted(val_units):
        trajectory = train_feat[train_feat["unit"] == unit].sort_values("cycle")
        max_cycle = int(trajectory["cycle"].max())
        max_rul = min(CAP, max_cycle - 1)
        target_rul = int(rng.integers(10, max_rul + 1))
        cutoff_cycle = max_cycle - target_rul
        cutoff_row = trajectory[trajectory["cycle"] == cutoff_cycle].tail(1).copy()
        cutoff_row["rul"] = min(max_cycle - cutoff_cycle, CAP)
        validation_rows.append(cutoff_row)
    val_rows = pd.concat(validation_rows, ignore_index=True)

    X_fit = fit_rows[feature_cols]
    y_fit = fit_rows["rul"].to_numpy()
    X_val = val_rows[feature_cols]
    y_val = val_rows["rul"].to_numpy()
    val_results = {}
    best_name, best_rmse = None, float("inf")
    for name, model in make_model_candidates().items():
        model.fit(X_fit, y_fit)
        pred = np.clip(model.predict(X_val), 0, CAP)
        val_metrics = metrics(y_val, pred)
        val_results[name] = val_metrics
        if val_metrics["rmse"] < best_rmse:
            best_name, best_rmse = name, val_metrics["rmse"]
    final_model = make_model_candidates()[best_name]
    final_rows = sample_engine_rows(train_feat)
    final_model.fit(final_rows[feature_cols], final_rows["rul"].to_numpy())
    test_last = engine_last_rows(test_feat)
    if len(test_last) != len(true_rul):
        raise ValueError(f"{set_id}: test engine count does not match RUL labels")
    y_test = np.minimum(true_rul, CAP)
    pred = np.clip(final_model.predict(test_last[feature_cols]), 0, CAP)
    test_metrics = metrics(y_test, pred)
    return {
        "selected_model": best_name,
        "validation_candidates": val_results,
        "official_test": test_metrics,
        "train_engines": int(train_raw["unit"].nunique()),
        "validation_engines": int(len(val_units)),
        "test_engines": int(len(true_rul)),
        "feature_count": int(len(feature_cols)),
        "feature_names": feature_cols,
    }, final_model, feature_cols, pd.DataFrame({
        "unit": test_last["unit"].to_numpy(),
        "actual_rul_capped": y_test,
        "predicted_rul": pred,
        "absolute_error": np.abs(pred - y_test),
    })


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    results = {
        "dataset": "NASA PCoE C-MAPSS FD001-FD004",
        "dataset_type": "physics-based simulated run-to-failure engine trajectories; not field telemetry",
        "rul_cap_cycles": CAP,
        "split_policy": "engine-level validation split within official training trajectories; official test trajectories and RUL labels held out for final evaluation",
        "sets": {},
    }
    bundle = {"models": {}, "feature_names": {}, "metadata": {"dataset": results["dataset"], "rul_cap_cycles": CAP}}
    for set_id in SET_IDS:
        print(f"Benchmarking {set_id}...", flush=True)
        result, model, feature_cols, pred_frame = run_one(set_id)
        results["sets"][set_id] = result
        bundle["models"][set_id] = model
        bundle["feature_names"][set_id] = feature_cols
        pred_frame.to_csv(OUT / f"{set_id}_test_predictions.csv", index=False)
        # Persist after each benchmark so completed subsets survive a later failure.
        (OUT / "benchmark.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
        joblib.dump(bundle, ARTIFACTS / "nasa_cmapss_rul_models.partial.joblib", compress=3)
        print(f"{set_id}: {result['selected_model']} | MAE={result['official_test']['mae']:.2f} | RMSE={result['official_test']['rmse']:.2f} | R2={result['official_test']['r2']:.3f} | PHM={result['official_test']['phm_asymmetric_score']:.1f}", flush=True)
    (OUT / "benchmark.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    joblib.dump(bundle, ARTIFACTS / "nasa_cmapss_rul_models.joblib", compress=3)
    partial_bundle = ARTIFACTS / "nasa_cmapss_rul_models.partial.joblib"
    if partial_bundle.exists():
        partial_bundle.unlink()
    print("RUL_BENCHMARK_COMPLETE", flush=True)


if __name__ == "__main__":
    main()
