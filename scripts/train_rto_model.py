import torch
import pandas as pd
import numpy as np
import random
import pickle
import os
import sys

project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from sklearn.preprocessing import MinMaxScaler
from sklearn.model_selection import train_test_split
from backend.ml.rto_env import CompressorEnv
from backend.ml.rto_agent import PPOAgent
from backend.ml.rto_model import RTOActorPolicy


def evaluate_policy(agent: PPOAgent, eval_env: CompressorEnv, seed: int, max_steps: int = 100000) -> float:
    """Deterministic, reproducible evaluation of the current policy.

    - The environment is reset with a fixed seed so results are reproducible.
    - Actions are the deterministic policy mean (no exploration noise).
    - The loop ends on ``terminated`` OR ``truncated`` so it can never run
      forever at the end of the dataset, and a hard ``max_steps`` guard is
      applied as a final safety net.
    """
    state, _ = eval_env.reset(seed=seed)
    total_eval_reward = 0.0
    steps = 0
    eval_done = False
    while not eval_done and steps < max_steps:
        state_tensor = torch.tensor(state, dtype=torch.float32).to(agent.device)
        action, _, _ = agent.select_action(state_tensor, deterministic=True)
        next_state, reward, terminated, truncated, _ = eval_env.step(
            action.cpu().numpy()
        )
        total_eval_reward += float(reward)
        eval_state = next_state
        eval_done = terminated or truncated
        state = eval_state
        steps += 1
    return total_eval_reward


def collect_rollout(agent, train_env, seed, timesteps, device):
    """Collects one PPO rollout from ``train_env``.

    Extracted (behaviour-preserving) from ``train_rto_model`` so the
    collector + GAE interplay can be integration-tested.

    Returns a dict with the transition batches and the bootstrap value:
      states/actions/log_probs/values  - per-step tensors
      rewards                          - per-step reward tensors
      dones/truncations                - terminated/truncated flags
      boundary_next_values             - critic value of the successor at
        episode boundaries (zeros elsewhere)
      final_value                      - critic value of the observation AFTER
        the last transition (used only when the rollout ends mid-episode)
      ended_on_boundary                - True if the last step terminated or
        truncated
    """
    state, _ = train_env.reset(seed=seed)
    states, actions, log_probs, rewards, values = [], [], [], [], []
    dones, truncations, boundary_next_values = [], [], []

    steps_collected = 0
    while steps_collected < timesteps:
        state_tensor = torch.tensor(state, dtype=torch.float32).to(device)
        action, log_prob, value = agent.select_action(state_tensor)

        next_state, reward, terminated, truncated, _ = train_env.step(
            action.cpu().numpy()
        )

        # Store experience
        states.append(state_tensor)
        actions.append(action)
        log_probs.append(log_prob)
        values.append(value)
        rewards.append(torch.tensor(reward, dtype=torch.float32).to(device))
        # GAE masking uses 'terminated' only (bootstrap cut at real
        # episode ends), while 'truncated' only stops the recursion.
        dones.append(torch.tensor(float(terminated), dtype=torch.float32).to(device))
        truncations.append(
            torch.tensor(float(truncated), dtype=torch.float32).to(device)
        )

        next_state_tensor = torch.tensor(next_state, dtype=torch.float32).to(device)
        if terminated or truncated:
            # Value of the actual successor observation at the boundary:
            # used to bootstrap truncated episodes (V of the real next
            # state); irrelevant for terminated episodes (masked).
            with torch.no_grad():
                v_next = agent.critic(next_state_tensor.unsqueeze(0)).squeeze(0)
            boundary_next_values.append(v_next.detach())
            state, _ = train_env.reset(seed=seed + steps_collected + 1)
        else:
            boundary_next_values.append(torch.zeros(1, device=device))
            state = next_state
        steps_collected += 1

    # Bootstrap for a rollout that ended mid-episode.
    # FIX (audit P0): the value must be computed for the observation AFTER
    # the last transition. `state_tensor` is the last collected INPUT (the
    # state before the final step); `state` holds the true successor because
    # the non-boundary path assigns state = next_state. If the rollout ended
    # exactly on a boundary, `state` is a freshly reset observation and
    # final_value is unused (ended_on_boundary -> None), so the boundary
    # behaviour is unchanged.
    with torch.no_grad():
        final_value = agent.critic(
            torch.tensor(state, dtype=torch.float32, device=device).unsqueeze(0)
        ).squeeze(0).detach()
    ended_on_boundary = bool(dones[-1].item()) or bool(truncations[-1].item())

    return {
        "states": states,
        "actions": actions,
        "log_probs": log_probs,
        "rewards": rewards,
        "values": values,
        "dones": dones,
        "truncations": truncations,
        "boundary_next_values": boundary_next_values,
        "final_value": final_value,
        "ended_on_boundary": ended_on_boundary,
    }


def train_rto_model(config: dict):
    """
    Main function to run the PPO training and evaluation loop based on a config dictionary.
    """
    # -------- 1. Setup and Reproducibility --------
    SEED = config.get("seed", 42)
    np.random.seed(SEED)
    random.seed(SEED)
    torch.manual_seed(SEED)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"Using device: {device}")

    # -------- 2. Load and Preprocess Data --------
    print("Loading and preprocessing data...")
    SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
    PROJECT_ROOT = os.path.abspath(os.path.join(SCRIPT_DIR, ".."))
    DATASET_PATH = os.path.join(PROJECT_ROOT, "datasets", "MASTER_DATASET.csv")
    df = pd.read_csv(DATASET_PATH)

    # Define state features from the environment class for consistency
    temp_env = CompressorEnv(df.head(1))
    state_features = temp_env.state_features
    del temp_env

    # Split data BEFORE scaling (temporal split, no shuffling)
    df_train, df_test = train_test_split(df, test_size=0.2, shuffle=False)

    # Fit scaler ONLY on training data to prevent data leakage
    scaler = MinMaxScaler()
    scaler.fit(df_train[state_features])
    print("Data loaded and scaler fitted on training data.")

    # -------- 3. Initialize Environments and Agent --------
    print("Initializing environments and agent...")
    # Create the training environment
    train_env = CompressorEnv(
        df_train, scaler=scaler, reward_weights=config["reward_weights"]
    )

    # Create the evaluation environment, injecting the dynamics models from the training env
    eval_env = CompressorEnv(
        df_test, scaler=scaler, dynamics_models=train_env.dynamics_models
    )

    agent = PPOAgent(
        state_dim=len(state_features),
        action_dim=1,
        actor_hidden_dims=config["actor_hidden_dims"],
        critic_hidden_dims=config["critic_hidden_dims"],
        actor_lr=config["actor_lr"],
        critic_lr=config["critic_lr"],
        gamma=config["gamma"],
        eps_clip=config["eps_clip"],
        device=device,
    )
    print("Initialization complete.")

    # CHANGED: an optional "artifacts_subdir" config lets candidate runs train
    # without touching the production artifacts in artifacts/ (e.g.
    # "candidates/v1"). Production runs keep the original behaviour.
    artifacts_subdir = config.get("artifacts_subdir")
    if artifacts_subdir:
        artifacts_dir = os.path.join(PROJECT_ROOT, "artifacts", artifacts_subdir)
    else:
        artifacts_dir = os.path.join(PROJECT_ROOT, "artifacts")
    os.makedirs(artifacts_dir, exist_ok=True)

    # -------- 4. Training and Evaluation Loop --------
    best_eval_reward = float("-inf")

    print("\n--- Starting Training & Evaluation Loop ---")
    for epoch in range(config["n_epochs"]):
        # --- Training Phase ---
        rollout = collect_rollout(
            agent,
            train_env,
            seed=SEED + epoch,
            timesteps=config["timesteps_per_epoch"],
            device=device,
        )
        states = rollout["states"]
        actions = rollout["actions"]
        log_probs = rollout["log_probs"]
        rewards = rollout["rewards"]
        values = rollout["values"]
        dones = rollout["dones"]
        truncations = rollout["truncations"]
        boundary_next_values = rollout["boundary_next_values"]
        final_value = rollout["final_value"]
        last_was_boundary = rollout["ended_on_boundary"]

        # Learn from the collected experience
        returns, advantages = agent.compute_gae(
            rewards,
            values,
            dones,
            truncations=truncations,
            boundary_next_values=boundary_next_values,
            final_value=None if last_was_boundary else final_value,
        )
        agent.update(states, actions, log_probs, returns, advantages)

        # --- Evaluation Phase (deterministic, seeded, bounded) ---
        total_eval_reward = evaluate_policy(agent, eval_env, seed=SEED)

        print(
            f"Epoch {epoch + 1}/{config['n_epochs']} | Evaluation Reward: {total_eval_reward:.2f}"
        )

        # Save best model based on evaluation reward
        if total_eval_reward > best_eval_reward:
            best_eval_reward = total_eval_reward

            best_model_data = {
                "actor": agent.actor.state_dict(),
                "critic": agent.critic.state_dict(),
                "scaler": scaler,
            }
            best_pkl_path = os.path.join(artifacts_dir, "best_ppo_model.pkl")
            with open(best_pkl_path, "wb") as f:
                pickle.dump(best_model_data, f)
            print(
                f"  -> New best model (.pkl) saved with reward: {best_eval_reward:.2f}"
            )

            # Export the deployment policy: raw actor + normalization +
            # load-factor mapping, so the ONNX output is the physical load
            # factor in [LOAD_FACTOR_MIN, LOAD_FACTOR_MAX] and matches PyTorch
            # inference exactly.
            policy = RTOActorPolicy(agent.actor).to(device)
            policy.eval()
            dummy_input = torch.randn(1, len(state_features), device=device)
            onnx_path = os.path.join(artifacts_dir, "best_ppo_actor.onnx")
            torch.onnx.export(
                policy,
                dummy_input,
                onnx_path,
                input_names=["state"],
                output_names=["load_factor"],
                dynamic_axes={
                    "state": {0: "batch"},
                    "load_factor": {0: "batch"},
                },
                # CHANGED: pin the legacy TorchScript exporter so the artifact
                # is a single self-contained .onnx file. The torch>=2.9 dynamo
                # exporter writes external .onnx.data files by default, which
                # breaks the single-file deployment contract (rto_consumer and
                # the Docker artifacts copy assume one file).
                dynamo=False,
            )
            print(f"  -> Best policy exported to {onnx_path}")
    print("\n--- Saving Scaler Separately ---")
    scaler_only_path = os.path.join(artifacts_dir, "rto_scaler.pkl")
    with open(scaler_only_path, "wb") as f:
        pickle.dump(scaler, f)
    print(f"✅ Scaler ONLY saved to {scaler_only_path}")
    print("\n--- Training complete. ---")

    return {
        "best_eval_reward": best_eval_reward,
        "scaler": scaler,
        "agent": agent,
    }


if __name__ == "__main__":
    CONFIG = {
        "seed": 42,
        "n_epochs": 200,
        "timesteps_per_epoch": 4096,
        "actor_lr": 1e-4,
        "critic_lr": 5e-4,
        "gamma": 0.995,
        "eps_clip": 0.2,
        "actor_hidden_dims": [256, 128, 64],
        "critic_hidden_dims": [256, 128, 64],
        # Reward weights aligned with the objective: the environment already
        # inverts power and vibration (higher normalized value = lower
        # consumption / vibration), so every weight must be POSITIVE to reward
        # improvement. The previous configuration (power: -0.005,
        # vibration: -0.2) rewarded higher power consumption and vibration and
        # contradicted the optimization goal - verified numerically in
        # tests/test_rto_pipeline.py::test_reward_weight_sign_alignment.
        "reward_weights": {
            "efficiency": 1.0,
            "power": 1.0,
            "vibration": 0.5,
        },
    }
    train_rto_model(CONFIG)
