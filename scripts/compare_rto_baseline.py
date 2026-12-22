"""
Baseline vs optimized comparison for the RTO/PPO pipeline (Phase 2 acceptance).

Trains the SAME architecture (MLP 64-64 actor/critic PPO) from scratch under
TWO reward configurations with an IDENTICAL compute budget (rows, epochs,
timesteps per epoch, hyperparameters, seeds):
- baseline:  the OLD reward weights (efficiency 10.0, power -0.005,
  vibration -0.2) - two of them misaligned with the optimization objective
- optimized: the FIXED reward weights (efficiency 1.0, power 1.0,
  vibration 0.5), all positive and aligned

Each configuration is trained with 3 training seeds (42, 43, 44) and each
resulting policy is evaluated with 3 deterministic evaluation seeds (42, 43,
44) on the held-out temporal test split. For every policy we record:

- mean/final eval reward (3 eval seeds)
- MAE / RMSE between the policy's proposed load factor and the oracle-optimal
  load factor (the environment KPIs depend only on the load factor, so the
  oracle is an exact grid search over the [0.20, 0.95] envelope)
- constraint violations per episode: vibration > MAX_VIBRATION_LIMIT,
  power > MAX_POWER_CONSUMPTION, efficiency < MIN_EFFICIENCY, E-stops
- runtime for training and evaluation

The shipped repo artifact (artifacts/best_ppo_actor.onnx, trained before this
phase) is evaluated under its own raw-output semantics (old broken contract)
and under the new scaled contract for reference.

DECISION RULE (hard requirement): if the optimized model is not better than
the baseline, the previous model is kept. The decision is written into the
JSON so it is auditable.

Writes incremental JSON after every run to scripts/results/rto_comparison.json
so an interrupted run never loses completed results.
"""

import json
import os
import random
import sys
import time

import numpy as np
import pandas as pd
import torch

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)

from sklearn.model_selection import train_test_split  # noqa: E402
from sklearn.preprocessing import MinMaxScaler  # noqa: E402

from backend.core.config import RTO_CONSTRAINTS  # noqa: E402
from backend.ml.rto_agent import PPOAgent  # noqa: E402
from backend.ml.rto_env import CompressorEnv  # noqa: E402
from backend.ml.rto_model import RTOActorPolicy  # noqa: E402
from scripts.train_rto_model import evaluate_policy  # noqa: E402

SEED = 42
TRAIN_SEEDS = [42, 43, 44]
EVAL_SEEDS = [42, 43, 44]
N_ROWS = 30000
N_EPOCHS = 20
TIMESTEPS = 1024
ORACLE_GRID = 151  # LF grid points between 0.20 and 0.95

OUT_DIR = os.path.join(REPO, "scripts", "results")
OUT_PATH = os.path.join(OUT_DIR, "rto_comparison.json")

np.random.seed(SEED)
random.seed(SEED)
torch.manual_seed(SEED)
DEVICE = torch.device("cpu")

print("Loading dataset (sampled for experiment speed)...", flush=True)
df_full = pd.read_csv(os.path.join(REPO, "datasets", "MASTER_DATASET.csv"), nrows=N_ROWS)
temp_env = CompressorEnv(df_full.head(1))
state_features = temp_env.state_features
del temp_env

df_train, df_test = train_test_split(df_full, test_size=0.2, shuffle=False)
# Evaluation protocol: first 600 rows of the held-out split (same protocol for
# every config/seed, so the comparison budget stays identical).
df_test_eval = df_test.head(600)
scaler = MinMaxScaler()
scaler.fit(df_train[state_features])  # same leak-free preprocessing as production training
print(f"train rows={len(df_train)}, test rows={len(df_test)}, eval rows={len(df_test_eval)}", flush=True)

BASELINE_WEIGHTS = {"efficiency": 10.0, "power": -0.005, "vibration": -0.2}
OPTIMIZED_WEIGHTS = {"efficiency": 1.0, "power": 1.0, "vibration": 0.5}

results = {
    "meta": {
        "created": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "seed": SEED,
        "train_seeds": TRAIN_SEEDS,
        "eval_seeds": EVAL_SEEDS,
        "dataset_rows_sampled": N_ROWS,
        "train_rows": len(df_train),
        "test_rows": len(df_test),
        "eval_rows": len(df_test_eval),
        "n_epochs": N_EPOCHS,
        "timesteps_per_epoch": TIMESTEPS,
        "hidden_dims": [64, 64],
        "constraints": RTO_CONSTRAINTS,
        "compute_budget_note": "identical rows/epochs/timesteps/architecture/hyperparameters for both configs",
    },
}


def save_results():
    os.makedirs(OUT_DIR, exist_ok=True)
    tmp = OUT_PATH + ".tmp"
    with open(tmp, "w") as f:
        json.dump(results, f, indent=2)
    os.replace(tmp, OUT_PATH)


def oracle_load_factor(weights):
    """Exact optimal load factor: env KPIs depend only on LF, so grid-search
    the reward over the full [LF_MIN, LF_MAX] envelope (vectorized)."""
    lfs = np.linspace(RTO_CONSTRAINTS["LOAD_FACTOR_MIN"], RTO_CONSTRAINTS["LOAD_FACTOR_MAX"], ORACLE_GRID)
    # Extract the linear dynamics models from a probe env
    probe = CompressorEnv(df_train.head(1), reward_weights=weights)
    eff = probe.models["Efficiency"].predict(pd.DataFrame({"Load_Factor": lfs}))
    pwr = probe.models["Power_Consumption"].predict(pd.DataFrame({"Load_Factor": lfs}))
    vib = probe.models["Vibration"].predict(pd.DataFrame({"Load_Factor": lfs}))

    def norm(v, lo, hi):
        return np.where(hi - lo == 0, 0.0, (v - lo) / (hi - lo))

    r = (
        weights["efficiency"] * norm(eff, probe.norm_ranges["efficiency_min"], probe.norm_ranges["efficiency_max"])
        + weights["power"] * (1 - norm(pwr, probe.norm_ranges["power_min"], probe.norm_ranges["power_max"]))
        + weights["vibration"] * (1 - norm(vib, probe.norm_ranges["vibration_min"], probe.norm_ranges["vibration_max"]))
    )
    r = r - 100.0 * (vib > RTO_CONSTRAINTS["MAX_VIBRATION_LIMIT"])
    r = r - 50.0 * (pwr > RTO_CONSTRAINTS["MAX_POWER_CONSUMPTION"])
    r = r - 20.0 * (eff < RTO_CONSTRAINTS["MIN_EFFICIENCY"])
    del probe
    return float(lfs[int(np.argmax(r))]), float(r.max())


def eval_with_metrics(agent, env, seed):
    """Deterministic evaluation that also returns per-episode constraint stats."""
    state, _ = env.reset(seed=seed)
    total_reward = 0.0
    steps = 0
    done = False
    vib_viol = pwr_viol = eff_viol = estops = 0
    max_steps = 100000
    while not done and steps < max_steps:
        state_t = torch.tensor(state, dtype=torch.float32).to(agent.device)
        action, _, _ = agent.select_action(state_t, deterministic=True)
        state, reward, terminated, truncated, info = env.step(action.cpu().numpy())
        total_reward += float(reward)
        vib_viol += int(info["vibration"] > RTO_CONSTRAINTS["MAX_VIBRATION_LIMIT"])
        pwr_viol += int(info["power"] > RTO_CONSTRAINTS["MAX_POWER_CONSUMPTION"])
        eff_viol += int(info["efficiency"] < RTO_CONSTRAINTS["MIN_EFFICIENCY"])
        estops += int(terminated)
        done = terminated or truncated
        steps += 1
    return {
        "reward": total_reward,
        "steps": steps,
        "vibration_violations": vib_viol,
        "power_violations": pwr_viol,
        "efficiency_violations": eff_viol,
        "e_stops": estops,
    }


def proposed_lf_series(agent, env, n_obs, seed=42):
    """Proposed PHYSICAL load factor for the first n_obs observations (deterministic).

    The agent speaks normalized u in [0, 1]; the physical load factor is
    LF_MIN + u * (LF_MAX - LF_MIN) - the same mapping the env applies."""
    obs, _ = env.reset(seed=seed)
    out = []
    lf_min, lf_max = RTO_CONSTRAINTS["LOAD_FACTOR_MIN"], RTO_CONSTRAINTS["LOAD_FACTOR_MAX"]
    for _ in range(min(n_obs, len(env.df) - 1)):
        obs_t = torch.tensor(obs, dtype=torch.float32)
        with torch.no_grad():
            u = float(agent.select_action(obs_t, deterministic=True)[0].item())
        lf = lf_min + min(max(u, 0.0), 1.0) * (lf_max - lf_min)
        out.append(lf)
        obs, _, _, _, _ = env.step(np.array([min(max(u, 0.0), 1.0)], dtype=np.float32))
    return np.array(out)


def train_and_eval(reward_weights, label):
    """Train with a given reward config for every training seed, evaluate."""
    runs = []
    oracle_lf, oracle_reward = oracle_load_factor(reward_weights)
    print(f"[{label}] oracle optimal LF={oracle_lf:.4f} (grid reward {oracle_reward:.4f})", flush=True)
    for train_seed in TRAIN_SEEDS:
        t0 = time.perf_counter()
        np.random.seed(train_seed)
        random.seed(train_seed)
        torch.manual_seed(train_seed)

        train_env = CompressorEnv(df_train, scaler=scaler, reward_weights=reward_weights)
        eval_env = CompressorEnv(df_test_eval, scaler=scaler, dynamics_models=train_env.dynamics_models)

        agent = PPOAgent(
            state_dim=len(state_features),
            action_dim=1,
            actor_hidden_dims=[64, 64],
            critic_hidden_dims=[64, 64],
            actor_lr=1e-4,
            critic_lr=5e-4,
            gamma=0.995,
            eps_clip=0.2,
            device=DEVICE,
        )

        epoch_rewards = []
        for epoch in range(N_EPOCHS):
            state, _ = train_env.reset(seed=train_seed + epoch)
            states, actions, log_probs, rewards, values = [], [], [], [], []
            dones, truncations, boundary_next_values = [], [], []
            steps = 0
            while steps < TIMESTEPS:
                state_tensor = torch.tensor(state, dtype=torch.float32)
                action, log_prob, value = agent.select_action(state_tensor)
                next_state, reward, terminated, truncated, _ = train_env.step(action.cpu().numpy())
                states.append(state_tensor)
                actions.append(action)
                log_probs.append(log_prob)
                values.append(value)
                rewards.append(torch.tensor(reward, dtype=torch.float32))
                dones.append(torch.tensor(float(terminated), dtype=torch.float32))
                truncations.append(torch.tensor(float(truncated), dtype=torch.float32))
                next_state_tensor = torch.tensor(next_state, dtype=torch.float32)
                if terminated or truncated:
                    with torch.no_grad():
                        v_next = agent.critic(next_state_tensor.unsqueeze(0)).squeeze(0)
                    boundary_next_values.append(v_next.detach())
                    state, _ = train_env.reset(seed=train_seed + epoch + steps + 1)
                else:
                    boundary_next_values.append(torch.zeros(1))
                    state = next_state
                steps += 1
            with torch.no_grad():
                final_value = agent.critic(state_tensor.unsqueeze(0)).squeeze(0).detach()
            last_boundary = bool(dones[-1].item()) or bool(truncations[-1].item())
            returns, advantages = agent.compute_gae(
                rewards, values, dones,
                truncations=truncations,
                boundary_next_values=boundary_next_values,
                final_value=None if last_boundary else final_value,
            )
            agent.update(states, actions, log_probs, returns, advantages)
            er = eval_with_metrics(agent, eval_env, seed=train_seed)["reward"]
            epoch_rewards.append(round(er, 4))
            if (epoch + 1) % 5 == 0 or epoch == N_EPOCHS - 1:
                print(f"[{label}|seed{train_seed}] epoch {epoch + 1}/{N_EPOCHS} eval_reward={er:.4f}", flush=True)

        train_time = time.perf_counter() - t0
        t1 = time.perf_counter()
        seed_stats = [eval_with_metrics(agent, eval_env, seed=s) for s in EVAL_SEEDS]
        eval_time = time.perf_counter() - t1

        # Proposed load factor vs oracle (MAE / RMSE) on fixed observations
        lf_prop = proposed_lf_series(agent, eval_env, n_obs=500)
        mae = float(np.mean(np.abs(lf_prop - oracle_lf)))
        rmse = float(np.sqrt(np.mean((lf_prop - oracle_lf) ** 2)))

        run = {
            "train_seed": train_seed,
            "epoch_eval_rewards": epoch_rewards,
            "final_eval": seed_stats,
            "mean_eval_reward": round(float(np.mean([s["reward"] for s in seed_stats])), 4),
            "reward_std_across_eval_seeds": round(float(np.std([s["reward"] for s in seed_stats])), 4),
            "total_constraint_violations": int(sum(
                s["vibration_violations"] + s["power_violations"] + s["efficiency_violations"] for s in seed_stats
            )),
            "e_stops": int(sum(s["e_stops"] for s in seed_stats)),
            "proposed_lf_mean": round(float(lf_prop.mean()), 4),
            "proposed_lf_min": round(float(lf_prop.min()), 4),
            "proposed_lf_max": round(float(lf_prop.max()), 4),
            "mae_vs_oracle_lf": round(mae, 5),
            "rmse_vs_oracle_lf": round(rmse, 5),
            "oracle_load_factor": round(oracle_lf, 4),
            "train_runtime_sec": round(train_time, 1),
            "eval_runtime_sec": round(eval_time, 1),
        }
        runs.append(run)
        print(f"[{label}] seed={train_seed} mean_eval_reward={run['mean_eval_reward']} "
              f"viol={run['total_constraint_violations']} mae={run['mae_vs_oracle_lf']} "
              f"train={train_time:.0f}s eval={eval_time:.0f}s", flush=True)
        results[label] = {
            "label": label,
            "reward_weights": reward_weights,
            "oracle_load_factor": round(oracle_lf, 4),
            "runs": runs,
        }
        save_results()
    return runs


def summarize(label):
    runs = results[label]["runs"]
    rewards = [r["mean_eval_reward"] for r in runs]
    viol = [r["total_constraint_violations"] for r in runs]
    mae = [r["mae_vs_oracle_lf"] for r in runs]
    return {
        "mean_eval_reward": round(float(np.mean(rewards)), 4),
        "std_eval_reward_across_train_seeds": round(float(np.std(rewards)), 4),
        "mean_constraint_violations": round(float(np.mean(viol)), 2),
        "mean_mae_vs_oracle": round(float(np.mean(mae)), 5),
        "total_train_runtime_sec": round(sum(r["train_runtime_sec"] for r in runs), 1),
    }


def eval_shipped_artifact():
    """Evaluate the shipped ONNX artifact under its own raw-output semantics
    (old contract) and under the new scaled contract."""
    import onnxruntime as ort

    sess = ort.InferenceSession(
        os.path.join(REPO, "artifacts", "best_ppo_actor.onnx"),
        providers=["CPUExecutionProvider"],
    )
    input_name = sess.get_inputs()[0].name
    eval_env = CompressorEnv(df_test_eval, scaler=scaler, reward_weights=OPTIMIZED_WEIGHTS)

    def run_episode(mode, seed):
        obs, _ = eval_env.reset(seed=seed)
        total, steps, done = 0.0, 0, False
        vib_viol = pwr_viol = eff_viol = estops = 0
        while not done and steps < 100000:
            out = sess.run(None, {input_name: obs.reshape(1, -1).astype(np.float32)})[0]
            raw = float(out[0][0])
            if mode == "raw":  # old broken semantics: raw output IS the load factor
                lf = raw
            else:  # new scaled contract applied to the same raw actor
                lf = float(RTO_CONSTRAINTS["LOAD_FACTOR_MIN"] + min(max((raw + 1.0) / 2.0, 0.0), 1.0)
                           * (RTO_CONSTRAINTS["LOAD_FACTOR_MAX"] - RTO_CONSTRAINTS["LOAD_FACTOR_MIN"]))
            try:
                obs, reward, terminated, truncated, info = eval_env.step(np.array([lf], dtype=np.float32))
            except ValueError:
                # raw semantics can propose LF outside [0,1] -> env rejects (fail-closed)
                total -= 100.0
                estops += 1
                obs, _ = eval_env.reset(seed=seed)
                break
            total += float(reward)
            vib_viol += int(info["vibration"] > RTO_CONSTRAINTS["MAX_VIBRATION_LIMIT"])
            pwr_viol += int(info["power"] > RTO_CONSTRAINTS["MAX_POWER_CONSUMPTION"])
            eff_viol += int(info["efficiency"] < RTO_CONSTRAINTS["MIN_EFFICIENCY"])
            estops += int(terminated)
            done = terminated or truncated
            steps += 1
        return {
            "reward": total, "steps": steps,
            "vibration_violations": vib_viol, "power_violations": pwr_viol,
            "efficiency_violations": eff_viol, "e_stops": estops,
        }

    oracle_lf, _ = oracle_load_factor(OPTIMIZED_WEIGHTS)
    out = {}
    for mode in ["raw", "scaled"]:
        stats = [run_episode(mode, s) for s in EVAL_SEEDS]
        # MAE of proposed LF vs oracle on fixed observations
        obs, _ = eval_env.reset(seed=SEED)
        lfs = []
        for _ in range(500):
            o = sess.run(None, {input_name: obs.reshape(1, -1).astype(np.float32)})[0]
            raw = float(o[0][0])
            if mode == "raw":
                lf = raw
            else:
                lf = float(RTO_CONSTRAINTS["LOAD_FACTOR_MIN"] + min(max((raw + 1.0) / 2.0, 0.0), 1.0)
                           * (RTO_CONSTRAINTS["LOAD_FACTOR_MAX"] - RTO_CONSTRAINTS["LOAD_FACTOR_MIN"]))
            lfs.append(lf)
            obs, _, _, _, _ = eval_env.step(np.array([min(max(lf, 0.0), 1.0)], dtype=np.float32))
        lfs = np.array(lfs)
        out[f"shipped_artifact_{mode}_semantics"] = {
            "label": f"shipped artifact (artifacts/best_ppo_actor.onnx), {mode} output used as load factor",
            "final_eval": stats,
            "mean_eval_reward": round(float(np.mean([s["reward"] for s in stats])), 4),
            "total_constraint_violations": int(sum(
                s["vibration_violations"] + s["power_violations"] + s["efficiency_violations"] for s in stats
            )),
            "e_stops": int(sum(s["e_stops"] for s in stats)),
            "mae_vs_oracle_lf": round(float(np.mean(np.abs(lfs - oracle_lf))), 5),
            "rmse_vs_oracle_lf": round(float(np.sqrt(np.mean((lfs - oracle_lf) ** 2))), 5),
            "proposed_lf_min": round(float(lfs.min()), 4),
            "proposed_lf_max": round(float(lfs.max()), 4),
        }
        print(f"[shipped:{mode}] mean_eval_reward={out[f'shipped_artifact_{mode}_semantics']['mean_eval_reward']}", flush=True)
        results.update(out)
        save_results()
    return out


print("=== BASELINE (old reward weights) ===", flush=True)
train_and_eval(BASELINE_WEIGHTS, "baseline_old_config")
print("=== OPTIMIZED (fixed reward weights) ===", flush=True)
train_and_eval(OPTIMIZED_WEIGHTS, "optimized_new_config")
print("=== SHIPPED ARTIFACT ===", flush=True)
eval_shipped_artifact()

results["summary"] = {
    "baseline_old_config": summarize("baseline_old_config"),
    "optimized_new_config": summarize("optimized_new_config"),
}
for mode in ["raw", "scaled"]:
    key = f"shipped_artifact_{mode}_semantics"
    if key in results:
        results["summary"][key] = {
            "mean_eval_reward": results[key]["mean_eval_reward"],
            "total_constraint_violations": results[key]["total_constraint_violations"],
            "mae_vs_oracle_lf": results[key]["mae_vs_oracle_lf"],
        }

# ---- Decision rule: keep the previous model unless the new one is better ----
b = results["summary"]["baseline_old_config"]
o = results["summary"]["optimized_new_config"]
better_reward = o["mean_eval_reward"] > b["mean_eval_reward"]
not_more_violations = o["mean_constraint_violations"] <= b["mean_constraint_violations"]
stable = o["std_eval_reward_across_train_seeds"] <= max(0.5, 2.0 * b["std_eval_reward_across_train_seeds"])
adopted = bool(better_reward and not_more_violations and stable)
results["decision"] = {
    "rule": "adopt optimized model only if mean eval reward is higher, constraint violations are not worse, and results are stable across training seeds; otherwise keep the previous model",
    "optimized_better_reward": bool(better_reward),
    "optimized_not_more_violations": bool(not_more_violations),
    "optimized_stable_across_seeds": bool(stable),
    "adopt_new_model": adopted,
    "action": "export optimized artifact as best_ppo_actor replacement" if adopted
              else "KEEP the previous model (artifacts/best_ppo_actor.onnx unchanged)",
}
save_results()

print("\n=== SUMMARY ===", flush=True)
print(json.dumps(results["summary"], indent=2))
print(json.dumps(results["decision"], indent=2))
print(f"saved -> {OUT_PATH}", flush=True)
