"""Train leak-free next-step RTO dynamics models on the project's generated dataset.

Inputs are current-step sensor/state values plus the next-step load-factor action.
Targets are next-step efficiency, power consumption and vibration.
This is a synthetic-data simulation model, not field-validated turbine dynamics.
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
from sklearn.ensemble import ExtraTreesRegressor, HistGradientBoostingRegressor, RandomForestRegressor
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import TimeSeriesSplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.ml.rto_env import CompressorEnv

DATA = ROOT / "datasets" / "MASTER_DATASET.csv"
ARTIFACT = ROOT / "artifacts" / "rto_dynamics_models.joblib"
OUT = ROOT / "results" / "model_optimization" / "rto_dynamics_benchmark.json"
TARGETS = ["Efficiency", "Power_Consumption", "Vibration"]
SEED = 42


def candidates():
    return {
        "linear_regression": LinearRegression(),
        "random_forest": RandomForestRegressor(
            n_estimators=80, max_depth=18, min_samples_leaf=8,
            max_features=0.9, n_jobs=-1, random_state=SEED,
        ),
        "extra_trees": ExtraTreesRegressor(
            n_estimators=80, max_depth=18, min_samples_leaf=8,
            max_features=0.9, n_jobs=-1, random_state=SEED,
        ),
        "hist_gradient_boosting": HistGradientBoostingRegressor(
            max_iter=180, learning_rate=0.05, max_leaf_nodes=25,
            l2_regularization=1.0, early_stopping=True, random_state=SEED,
        ),
    }


def metric(y, pred):
    return {
        "mae": float(mean_absolute_error(y, pred)),
        "rmse": float(np.sqrt(mean_squared_error(y, pred))),
        "r2": float(r2_score(y, pred)),
    }


def main():
    df = pd.read_csv(DATA)
    state_features = CompressorEnv(df.head(1)).state_features
    split = int(len(df) * 0.8)
    train, test = df.iloc[:split].reset_index(drop=True), df.iloc[split:].reset_index(drop=True)

    # Each row t contains the observed state; the action is the load factor
    # applied at t+1 and the target is the measured KPI at t+1.
    def make_xy(frame):
        X = frame[state_features].iloc[:-1].copy()
        X["Load_Factor"] = frame["Load_Factor"].iloc[1:].to_numpy()
        y = {target: frame[target].iloc[1:].to_numpy(dtype=float) for target in TARGETS}
        return X, y

    X_train, y_train = make_xy(train)
    X_test, y_test = make_xy(test)
    splitter = TimeSeriesSplit(n_splits=3)
    models, feature_names, target_results = {}, list(X_train.columns), {}

    for target in TARGETS:
        print(f"Training dynamics target: {target}", flush=True)
        candidate_results = {}
        best_name, best_rmse = None, float("inf")
        for name, prototype in candidates().items():
            folds = []
            for fit_idx, val_idx in splitter.split(X_train):
                model = clone(prototype)
                model.fit(X_train.iloc[fit_idx], y_train[target][fit_idx])
                prediction = model.predict(X_train.iloc[val_idx])
                folds.append(metric(y_train[target][val_idx], prediction))
            mean_rmse = float(np.mean([fold["rmse"] for fold in folds]))
            candidate_results[name] = {
                "fold_metrics": folds,
                "mean_rmse": mean_rmse,
                "mean_r2": float(np.mean([fold["r2"] for fold in folds])),
            }
            print(f"  {name}: CV RMSE={mean_rmse:.5f}", flush=True)
            if mean_rmse < best_rmse:
                best_name, best_rmse = name, mean_rmse

        final_model = clone(candidates()[best_name])
        final_model.fit(X_train, y_train[target])
        test_prediction = final_model.predict(X_test)
        target_results[target] = {
            "selected_model": best_name,
            "candidate_results": candidate_results,
            "holdout": metric(y_test[target], test_prediction),
        }
        models[target] = final_model
        print(
            f"  SELECTED={best_name}; HOLDOUT R2={target_results[target]['holdout']['r2']:.4f}",
            flush=True,
        )

    bundle = {
        "models": models,
        "feature_names": feature_names,
        "target_names": TARGETS,
        "metadata": {
            "dataset": str(DATA.relative_to(ROOT)),
            "dataset_provenance": "generated/synthetic project dataset; not measured field telemetry",
            "target_definition": "next-row KPI from current state plus next-row load-factor action",
            "train_rows": int(len(X_train)),
            "holdout_rows": int(len(X_test)),
            "split": "chronological 80/20; no shuffle",
        },
    }
    ARTIFACT.parent.mkdir(parents=True, exist_ok=True)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(bundle, ARTIFACT, compress=3)
    report = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "dataset": bundle["metadata"]["dataset"],
        "dataset_provenance": bundle["metadata"]["dataset_provenance"],
        "split": bundle["metadata"]["split"],
        "train_rows": len(X_train),
        "holdout_rows": len(X_test),
        "feature_count": len(feature_names),
        "targets": target_results,
        "artifact": str(ARTIFACT.relative_to(ROOT)),
    }
    OUT.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("RTO_DYNAMICS_TRAINING_COMPLETE", flush=True)
    print(json.dumps(report, indent=2), flush=True)


if __name__ == "__main__":
    main()
