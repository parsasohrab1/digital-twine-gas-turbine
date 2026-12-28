"""Validate a deterministic model-based RTO grid optimizer against the PPO artifact.

The optimizer is evaluated only in the project's generated/synthetic dataset
environment. It is not a real-plant operating recommendation.
"""
from __future__ import annotations
import json
import sys
from pathlib import Path
import numpy as np
import pandas as pd
import onnxruntime as ort
from sklearn.preprocessing import MinMaxScaler
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.core.config import RTO_CONSTRAINTS
from backend.ml.rto_env import CompressorEnv

DATA = ROOT / "datasets" / "MASTER_DATASET.csv"
ARTIFACT = ROOT / "artifacts" / "best_ppo_actor.onnx"
OUT = ROOT / "results" / "model_optimization" / "rto_model_based_validation.json"
WEIGHTS = {"efficiency": 1.0, "power": 1.0, "vibration": 0.5}

df = pd.read_csv(DATA)
split = int(len(df) * 0.8)
train_df, test_df = df.iloc[:split], df.iloc[split:]
scaler = MinMaxScaler().fit(train_df[CompressorEnv(train_df.head(1)).state_features])
train_env = CompressorEnv(train_df, scaler=scaler, reward_weights=WEIGHTS)
eval_df = test_df.head(600).reset_index(drop=True)
eval_env = CompressorEnv(eval_df, scaler=scaler, dynamics_models=train_env.dynamics_models)

lf_min = float(RTO_CONSTRAINTS["LOAD_FACTOR_MIN"])
lf_max = float(RTO_CONSTRAINTS["LOAD_FACTOR_MAX"])
grid = np.linspace(lf_min, lf_max, 301)

def norm(value, low, high):
    return 0.0 if high == low else (value - low) / (high - low)

grid_rows = []
for lf in grid:
    inp = pd.DataFrame({"Load_Factor": [float(lf)]})
    eff = float(train_env.models["Efficiency"].predict(inp)[0])
    power = float(train_env.models["Power_Consumption"].predict(inp)[0])
    vibration = float(train_env.models["Vibration"].predict(inp)[0])
    score = (
        WEIGHTS["efficiency"] * norm(eff, eval_env.norm_ranges["efficiency_min"], eval_env.norm_ranges["efficiency_max"])
        + WEIGHTS["power"] * (1.0 - norm(power, eval_env.norm_ranges["power_min"], eval_env.norm_ranges["power_max"]))
        + WEIGHTS["vibration"] * (1.0 - norm(vibration, eval_env.norm_ranges["vibration_min"], eval_env.norm_ranges["vibration_max"]))
    )
    violations = {
        "vibration": vibration > RTO_CONSTRAINTS["MAX_VIBRATION_LIMIT"],
        "power": power > RTO_CONSTRAINTS["MAX_POWER_CONSUMPTION"],
        "efficiency": eff < RTO_CONSTRAINTS["MIN_EFFICIENCY"],
    }
    score -= 100.0 * violations["vibration"]
    score -= 50.0 * violations["power"]
    score -= 20.0 * violations["efficiency"]
    grid_rows.append({
        "load_factor": float(lf), "score": float(score),
        "efficiency": eff, "power": power, "vibration": vibration,
        "violations": violations,
    })
best = max(grid_rows, key=lambda row: row["score"])
best_lf = best["load_factor"]
best_u = (best_lf - lf_min) / (lf_max - lf_min)

def run_policy(policy_name, action_fn):
    env = CompressorEnv(eval_df, scaler=scaler, dynamics_models=train_env.dynamics_models)
    obs, _ = env.reset(seed=42)
    rewards, load_factors = [], []
    violation_counts = {"vibration": 0, "power": 0, "efficiency": 0}
    terminated_count = 0
    done = False
    steps = 0
    while not done and steps < len(eval_df) - 1:
        normalized_action = float(np.clip(action_fn(obs, steps), 0.0, 1.0))
        physical_lf = lf_min + normalized_action * (lf_max - lf_min)
        obs, reward, terminated, truncated, info = env.step(np.array([normalized_action], dtype=np.float32))
        rewards.append(float(reward))
        load_factors.append(physical_lf)
        violation_counts["vibration"] += int(info["vibration"] > RTO_CONSTRAINTS["MAX_VIBRATION_LIMIT"])
        violation_counts["power"] += int(info["power"] > RTO_CONSTRAINTS["MAX_POWER_CONSUMPTION"])
        violation_counts["efficiency"] += int(info["efficiency"] < RTO_CONSTRAINTS["MIN_EFFICIENCY"])
        terminated_count += int(terminated)
        done = terminated or truncated
        steps += 1
    return {
        "mean_reward_per_step": float(np.mean(rewards)) if rewards else None,
        "total_reward": float(np.sum(rewards)),
        "steps": steps,
        "load_factor_min": float(np.min(load_factors)) if load_factors else None,
        "load_factor_max": float(np.max(load_factors)) if load_factors else None,
        "load_factor_mean": float(np.mean(load_factors)) if load_factors else None,
        "mae_vs_grid_optimum": float(np.mean(np.abs(np.asarray(load_factors) - best_lf))) if load_factors else None,
        "constraint_violations": violation_counts,
        "e_stops": terminated_count,
    }

grid_result = run_policy("model_based_grid", lambda obs, step: best_u)

session = ort.InferenceSession(str(ARTIFACT), providers=["CPUExecutionProvider"])
input_name = session.get_inputs()[0].name
def ppo_action(obs, step):
    output = session.run(None, {input_name: np.asarray(obs, dtype=np.float32).reshape(1, -1)})[0]
    value = float(np.asarray(output).reshape(-1)[0])
    # The shipped RTOActorPolicy ONNX wrapper emits physical LF in [LF_MIN, LF_MAX].
    # If an older raw actor is encountered, convert its tanh output to normalized u.
    if lf_min - 1e-4 <= value <= lf_max + 1e-4:
        return (value - lf_min) / (lf_max - lf_min)
    return (value + 1.0) / 2.0
ppo_result = run_policy("shipped_ppo", ppo_action)

dynamics_metrics = {}
for target in ("Efficiency", "Power_Consumption", "Vibration"):
    predicted = train_env.models[target].predict(test_df[["Load_Factor"]])
    actual = test_df[target].to_numpy(dtype=float)
    dynamics_metrics[target] = {
        "mae": float(mean_absolute_error(actual, predicted)),
        "rmse": float(np.sqrt(mean_squared_error(actual, predicted))),
        "r2": float(r2_score(actual, predicted)),
    }

checks = {
    "grid_actions_inside_physical_envelope": lf_min <= best_lf <= lf_max,
    "grid_action_is_finite": bool(np.isfinite(best_lf)),
    "grid_prediction_has_zero_constraint_violations": not any(best["violations"].values()),
    "dynamics_models_all_r2_above_0_50": all(v["r2"] > 0.50 for v in dynamics_metrics.values()),
    "grid_optimizer_has_zero_simulated_violations": sum(grid_result["constraint_violations"].values()) == 0,
    "grid_optimizer_has_zero_e_stops": grid_result["e_stops"] == 0,
}
result = {
    "dataset": "datasets/MASTER_DATASET.csv",
    "dataset_provenance": "generated/synthetic project dataset; not measured field telemetry",
    "method": "301-point constrained grid search over learned load-factor response models",
    "split": {"method": "chronological 80/20", "train_rows": int(len(train_df)), "test_rows": int(len(test_df)), "evaluation_rows": int(len(eval_df))},
    "optimal_grid_point": best,
    "dynamics_model_holdout_metrics": dynamics_metrics,
    "model_based_grid_optimizer": grid_result,
    "shipped_ppo_artifact": ppo_result,
    "checks": checks,
    "status": "PASSED" if all(checks.values()) else "FAILED",
}
OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(json.dumps(result, indent=2), encoding="utf-8")
print(json.dumps(result, indent=2))
raise SystemExit(0 if result["status"] == "PASSED" else 1)
