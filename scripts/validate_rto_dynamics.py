"""Evaluate learned next-step RTO dynamics and constrained model-based optimization."""
from __future__ import annotations
import json
from pathlib import Path
import joblib
import numpy as np
import pandas as pd
import onnxruntime as ort
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.preprocessing import MinMaxScaler
from backend.ml.rto_env import CompressorEnv
from backend.core.config import RTO_CONSTRAINTS

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "datasets" / "MASTER_DATASET.csv"
BUNDLE = ROOT / "artifacts" / "rto_dynamics_models.joblib"
PPO = ROOT / "artifacts" / "best_ppo_actor.onnx"
OUT = ROOT / "results" / "model_optimization" / "rto_dynamics_validation.json"
WEIGHTS = {"efficiency": 1.0, "power": 1.0, "vibration": 0.5}
TARGETS = ["Efficiency", "Power_Consumption", "Vibration"]

df = pd.read_csv(DATA)
state_features = CompressorEnv(df.head(1)).state_features
split = int(len(df) * 0.8)
train = df.iloc[:split].reset_index(drop=True)
test = df.iloc[split:].reset_index(drop=True)
bundle = joblib.load(BUNDLE)
models = bundle["models"]
feature_names = bundle["feature_names"]
lf_min = float(RTO_CONSTRAINTS["LOAD_FACTOR_MIN"])
lf_max = float(RTO_CONSTRAINTS["LOAD_FACTOR_MAX"])
grid = np.linspace(lf_min, lf_max, 151)

def norm(v, lo, hi):
    return (v - lo) / max(float(hi - lo), 1e-8)

def score_outputs(eff, power, vibration):
    score = (
        WEIGHTS["efficiency"] * norm(eff, train["Efficiency"].min(), train["Efficiency"].max())
        + WEIGHTS["power"] * (1.0 - norm(power, train["Power_Consumption"].min(), train["Power_Consumption"].max()))
        + WEIGHTS["vibration"] * (1.0 - norm(vibration, train["Vibration"].min(), train["Vibration"].max()))
    )
    violations = {
        "vibration": vibration > RTO_CONSTRAINTS["MAX_VIBRATION_LIMIT"],
        "power": power > RTO_CONSTRAINTS["MAX_POWER_CONSUMPTION"],
        "efficiency": eff < RTO_CONSTRAINTS["MIN_EFFICIENCY"],
    }
    score -= 100.0 * violations["vibration"]
    score -= 50.0 * violations["power"]
    score -= 20.0 * violations["efficiency"]
    return float(score), violations

# Validate next-step dynamics on a strictly later time segment.
X_test = test[state_features].iloc[:-1].copy()
X_test["Load_Factor"] = test["Load_Factor"].iloc[1:].to_numpy()
dynamics_metrics = {}
for target in TARGETS:
    actual = test[target].iloc[1:].to_numpy(dtype=float)
    predicted = models[target].predict(X_test[feature_names])
    dynamics_metrics[target] = {
        "mae": float(mean_absolute_error(actual, predicted)),
        "rmse": float(np.sqrt(mean_squared_error(actual, predicted))),
        "r2": float(r2_score(actual, predicted)),
    }

# Optimize each next-step action independently using only current state and
# the trained next-step dynamics. The target row's outputs are never inputs.
grid_actions, grid_scores, grid_violations = [], [], []
ppo_actions, ppo_scores, ppo_violations = [], [], []
session = ort.InferenceSession(str(PPO), providers=["CPUExecutionProvider"])
input_name = session.get_inputs()[0].name
scaler = MinMaxScaler().fit(train[state_features])
eval_count = min(600, len(test) - 1)
for idx in range(eval_count):
    current_state = test.loc[idx, state_features].to_dict()
    candidates = pd.DataFrame([{**current_state, "Load_Factor": float(lf)} for lf in grid])
    pred_eff = models["Efficiency"].predict(candidates[feature_names])
    pred_power = models["Power_Consumption"].predict(candidates[feature_names])
    pred_vibration = models["Vibration"].predict(candidates[feature_names])
    scores = []
    for j in range(len(grid)):
        s, v = score_outputs(float(pred_eff[j]), float(pred_power[j]), float(pred_vibration[j]))
        scores.append(s)
    best_idx = int(np.argmax(scores))
    grid_lf = float(grid[best_idx])
    grid_actions.append(grid_lf)
    grid_scores.append(float(scores[best_idx]))
    grid_violations.append({
        "vibration": bool(pred_vibration[best_idx] > RTO_CONSTRAINTS["MAX_VIBRATION_LIMIT"]),
        "power": bool(pred_power[best_idx] > RTO_CONSTRAINTS["MAX_POWER_CONSUMPTION"]),
        "efficiency": bool(pred_eff[best_idx] < RTO_CONSTRAINTS["MIN_EFFICIENCY"]),
    })

    scaled_state = scaler.transform(pd.DataFrame([current_state], columns=state_features)).astype(np.float32)
    out = session.run(None, {input_name: scaled_state})[0]
    raw = float(np.asarray(out).reshape(-1)[0])
    if lf_min - 1e-4 <= raw <= lf_max + 1e-4:
        ppo_lf = raw
    else:
        ppo_u = float(np.clip((raw + 1.0) / 2.0, 0.0, 1.0))
        ppo_lf = lf_min + ppo_u * (lf_max - lf_min)
    ppo_actions.append(ppo_lf)
    ppo_input = pd.DataFrame([{**current_state, "Load_Factor": ppo_lf}])
    p_eff = float(models["Efficiency"].predict(ppo_input[feature_names])[0])
    p_power = float(models["Power_Consumption"].predict(ppo_input[feature_names])[0])
    p_vib = float(models["Vibration"].predict(ppo_input[feature_names])[0])
    p_score, p_viol = score_outputs(p_eff, p_power, p_vib)
    ppo_scores.append(p_score)
    ppo_violations.append(p_viol)

def count_violations(items):
    return {key: int(sum(int(item[key]) for item in items)) for key in ("vibration", "power", "efficiency")}

grid_actions = np.asarray(grid_actions)
ppo_actions = np.asarray(ppo_actions)
grid_result = {
    "mean_reward_per_step": float(np.mean(grid_scores)),
    "load_factor_min": float(grid_actions.min()),
    "load_factor_max": float(grid_actions.max()),
    "load_factor_mean": float(grid_actions.mean()),
    "mean_predicted_constraint_violations": count_violations(grid_violations),
    "e_stops": int(sum(int(v["vibration"]) for v in grid_violations)),
}
ppo_result = {
    "mean_reward_per_step": float(np.mean(ppo_scores)),
    "load_factor_min": float(ppo_actions.min()),
    "load_factor_max": float(ppo_actions.max()),
    "load_factor_mean": float(ppo_actions.mean()),
    "mae_vs_grid_optimizer": float(np.mean(np.abs(ppo_actions - grid_actions))),
    "mean_predicted_constraint_violations": count_violations(ppo_violations),
    "e_stops": int(sum(int(v["vibration"]) for v in ppo_violations)),
}
checks = {
    "all_dynamics_r2_above_0_50": all(item["r2"] > 0.50 for item in dynamics_metrics.values()),
    "grid_optimizer_action_envelope": bool(np.all((grid_actions >= lf_min) & (grid_actions <= lf_max))),
    "grid_optimizer_zero_predicted_violations": sum(grid_result["mean_predicted_constraint_violations"].values()) == 0,
    "grid_optimizer_reward_beats_ppo": grid_result["mean_reward_per_step"] > ppo_result["mean_reward_per_step"],
    "ppo_action_envelope": bool(np.all((ppo_actions >= lf_min) & (ppo_actions <= lf_max))),
    "all_dynamics_metrics_finite": all(
        np.isfinite(value) for item in dynamics_metrics.values() for value in item.values()
    ),
}
report = {
    "dataset": str(DATA.relative_to(ROOT)),
    "dataset_provenance": "generated/synthetic project dataset; not measured field telemetry",
    "method": "next-step supervised dynamics + 151-point per-state constrained action grid",
    "split": "chronological 80/20; 600 held-out next-step observations for policy evaluation",
    "dynamics_holdout_metrics": dynamics_metrics,
    "model_based_grid_optimizer": grid_result,
    "shipped_ppo_artifact": ppo_result,
    "checks": checks,
    "status": "PASSED" if all(checks.values()) else "FAILED",
}
OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(json.dumps(report, indent=2), encoding="utf-8")
print(json.dumps(report, indent=2))
raise SystemExit(0 if report["status"] == "PASSED" else 1)
