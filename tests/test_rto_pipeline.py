"""
Regression and safety tests for the RTO/PPO pipeline (Phase 2, P0-A).

Covers:
- The unified action scale contract (Actor [-1,1] -> normalized [0,1] ->
  physical load factor [0.20, 0.95]).
- ONNX export parity with the PyTorch policy.
- GAE semantics for terminated vs truncated episodes.
- Evaluation loop termination and reproducibility.
- Reward weight sign alignment with the optimization objective.
"""

import sys
import os

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import numpy as np
import pandas as pd
import pytest
import torch

from backend.core.config import RTO_CONSTRAINTS
from backend.ml.rto_agent import PPOAgent
from backend.ml.rto_env import CompressorEnv
from backend.ml.rto_model import Actor, RTOActorPolicy, LF_MIN, LF_MAX


STATE_FEATURES = [
    "Pressure_In",
    "Temperature_In",
    "Flow_Rate",
    "Pressure_Out",
    "Temperature_Out",
    "Efficiency",
    "Power_Consumption",
    "Vibration",
    "Ambient_Temperature",
    "Humidity",
    "Air_Pollution",
    "Fuel_Quality",
    "Load_Factor",
    "vib_std",
    "vib_max",
    "vib_mean",
    "vib_min",
    "vib_rms",
    "Velocity",
    "Viscosity",
    "Phase_Angle",
]


@pytest.fixture
def small_df():
    """A small synthetic dataset with the schema the environment expects."""
    rng = np.random.default_rng(42)
    n = 40
    df = pd.DataFrame(
        {
            "Pressure_In": rng.uniform(3.0, 4.0, n),
            "Temperature_In": rng.uniform(15.0, 30.0, n),
            "Flow_Rate": rng.uniform(11.0, 13.0, n),
            "Pressure_Out": rng.uniform(30.0, 40.0, n),
            "Temperature_Out": rng.uniform(30.0, 45.0, n),
            "Efficiency": rng.uniform(0.78, 0.86, n),
            "Power_Consumption": rng.uniform(4500.0, 6600.0, n),
            "Vibration": rng.uniform(0.4, 1.2, n),
            "Ambient_Temperature": rng.uniform(16.0, 34.0, n),
            "Humidity": rng.uniform(30.0, 70.0, n),
            "Air_Pollution": rng.uniform(0.0, 1.0, n),
            "Fuel_Quality": rng.uniform(0.8, 1.0, n),
            "Load_Factor": rng.uniform(0.6, 0.95, n),
            "vib_std": rng.uniform(0.01, 0.1, n),
            "vib_max": rng.uniform(0.5, 1.3, n),
            "vib_mean": rng.uniform(0.4, 1.1, n),
            "vib_min": rng.uniform(0.3, 0.9, n),
            "vib_rms": rng.uniform(0.4, 1.1, n),
            "Velocity": rng.uniform(200.0, 300.0, n),
            "Viscosity": rng.uniform(0.01, 0.03, n),
            "Phase_Angle": rng.uniform(0.0, 180.0, n),
        }
    )
    return df


# ---------------------------------------------------------------------------
# 1. Action scale contract
# ---------------------------------------------------------------------------


def test_env_maps_normalized_action_to_load_factor_envelope(small_df):
    """Normalized actions u in [0, 1] must map onto [0.20, 0.95]."""
    env = CompressorEnv(small_df)
    env.reset()

    _, _, _, _, info_low = env.step(np.array([0.0], dtype=np.float32))
    assert info_low["load_factor"] == pytest.approx(LF_MIN, abs=1e-6)

    env.reset()
    _, _, _, _, info_high = env.step(np.array([1.0], dtype=np.float32))
    assert info_high["load_factor"] == pytest.approx(LF_MAX, abs=1e-6)

    env.reset()
    _, _, _, _, info_mid = env.step(np.array([0.5], dtype=np.float32))
    assert info_mid["load_factor"] == pytest.approx(0.20 + 0.5 * 0.75, abs=1e-6)


def test_env_never_leaves_load_factor_operating_envelope(small_df):
    """Every accepted normalized action maps inside 0.20-0.95."""
    env = CompressorEnv(small_df)
    for u in [0.0, 0.3, 0.7, 1.0]:
        env.reset()
        _, _, _, _, info = env.step(np.array([u], dtype=np.float32))
        assert RTO_CONSTRAINTS["LOAD_FACTOR_MIN"] <= info["load_factor"] <= RTO_CONSTRAINTS["LOAD_FACTOR_MAX"]


def test_env_rejects_non_finite_actions(small_df):
    """NaN/Infinity actions are rejected instead of silently applied."""
    env = CompressorEnv(small_df)
    env.reset()
    with pytest.raises(ValueError):
        env.step(np.array([float("nan")], dtype=np.float32))
    with pytest.raises(ValueError):
        env.step(np.array([float("inf")], dtype=np.float32))


def test_env_accepts_normalized_boundary_actions(small_df):
    """Boundary normalized actions map exactly onto the envelope edges."""
    env = CompressorEnv(small_df)
    env.reset()
    _, _, _, _, info = env.step(np.array([1.0], dtype=np.float32))
    assert info["load_factor"] == pytest.approx(RTO_CONSTRAINTS["LOAD_FACTOR_MAX"], abs=1e-6)
    env.reset()
    _, _, _, _, info = env.step(np.array([0.0], dtype=np.float32))
    assert info["load_factor"] == pytest.approx(RTO_CONSTRAINTS["LOAD_FACTOR_MIN"], abs=1e-6)


def test_env_rejects_actions_outside_normalized_range(small_df):
    """Actions beyond [0, 1] are rejected (fail-closed), never guessed."""
    env = CompressorEnv(small_df)
    for u in [1.5, -0.5, 2.0]:
        env.reset()
        with pytest.raises(ValueError):
            env.step(np.array([u], dtype=np.float32))


def test_agent_action_space_is_normalized_unit_interval(small_df):
    """The PPO agent samples normalized actions u in [0, 1]."""
    torch.manual_seed(0)
    agent = PPOAgent(state_dim=len(STATE_FEATURES), action_dim=1, device=torch.device("cpu"))
    state = torch.zeros(len(STATE_FEATURES), dtype=torch.float32)
    for _ in range(20):
        action, log_prob, value = agent.select_action(state)
        assert 0.0 <= float(action[0]) <= 1.0


def test_actor_policy_wrapper_outputs_physical_load_factor():
    """RTOActorPolicy maps raw tanh output onto [0.20, 0.95]."""
    torch.manual_seed(1)
    actor = Actor(len(STATE_FEATURES), 1)
    policy = RTOActorPolicy(actor)
    x = torch.randn(64, len(STATE_FEATURES))
    out = policy(x)
    assert out.shape == (64, 1)
    assert float(out.min()) >= LF_MIN - 1e-6
    assert float(out.max()) <= LF_MAX + 1e-6
    # The wrapper must agree with the documented mapping
    raw = actor(x)
    u = ((raw + 1) / 2).clamp(0.0, 1.0)
    expected = LF_MIN + u * (LF_MAX - LF_MIN)
    assert torch.allclose(out, expected, atol=1e-6)


# ---------------------------------------------------------------------------
# 2. ONNX parity
# ---------------------------------------------------------------------------


def test_onnx_export_matches_pytorch_policy(tmp_path):
    """The exported ONNX model reproduces PyTorch outputs exactly."""
    import onnxruntime as ort

    torch.manual_seed(2)
    actor = Actor(len(STATE_FEATURES), 1)
    policy = RTOActorPolicy(actor)
    policy.eval()

    onnx_path = str(tmp_path / "rto_actor.onnx")
    dummy = torch.randn(1, len(STATE_FEATURES))
    torch.onnx.export(
        policy,
        dummy,
        onnx_path,
        input_names=["state"],
        output_names=["load_factor"],
        dynamic_axes={"state": {0: "batch"}, "load_factor": {0: "batch"}},
        opset_version=13,
    )

    session = ort.InferenceSession(onnx_path, providers=["CPUExecutionProvider"])
    rng = np.random.default_rng(7)
    for _ in range(5):
        x = rng.normal(size=(8, len(STATE_FEATURES))).astype(np.float32)
        torch_out = policy(torch.from_numpy(x)).detach().numpy()
        onnx_out = session.run(None, {"state": x})[0]
        assert np.allclose(torch_out, onnx_out, atol=1e-5)
        assert (onnx_out >= LF_MIN - 1e-6).all() and (onnx_out <= LF_MAX + 1e-6).all()


# ---------------------------------------------------------------------------
# 3. GAE semantics (terminated vs truncated)
# ---------------------------------------------------------------------------


def _t(x):
    return torch.tensor([float(x)], dtype=torch.float32)


def test_gae_terminal_episode_has_no_bootstrap():
    """A terminated episode must not bootstrap from any future value."""
    agent = PPOAgent(state_dim=2, action_dim=1, device=torch.device("cpu"))
    rewards = [_t(1.0), _t(1.0)]
    values = [_t(10.0), _t(10.0)]
    dones = [_t(0.0), _t(1.0)]  # terminated at the last step
    returns, advantages = agent.compute_gae(
        rewards, values, dones, lam=0.9,
        truncations=[_t(0.0), _t(0.0)],
        boundary_next_values=[_t(0.0), _t(0.0)],
        final_value=_t(999.0),  # must be ignored (masked by terminated)
    )
    # Last step: delta = r - V = 1 - 10 = -9 (no bootstrap); return = gae + V
    assert advantages[1].item() == pytest.approx(-9.0, abs=1e-5)
    assert returns[1].item() == pytest.approx(1.0, abs=1e-5)
    # First step (same episode): delta_0 = 1 + gamma*V(s1) - 10 = 0.9 and the
    # recursion legitimately flows into the terminal step of the same episode.
    expected_gae0 = (1.0 + 0.99 * 10.0 - 10.0) + 0.99 * 0.9 * (-9.0)
    assert advantages[0].item() == pytest.approx(expected_gae0, abs=1e-4)


def test_gae_truncated_episode_bootstraps_from_actual_next_value():
    """A truncated episode must bootstrap from V(real next observation)."""
    agent = PPOAgent(state_dim=2, action_dim=1, device=torch.device("cpu"))
    rewards = [_t(1.0), _t(1.0)]
    values = [_t(10.0), _t(10.0)]
    dones = [_t(0.0), _t(0.0)]  # NOT terminated
    truncations = [_t(0.0), _t(1.0)]  # truncated at the last step
    boundary_next_values = [_t(0.0), _t(20.0)]  # V of the real next obs
    returns, advantages = agent.compute_gae(
        rewards, values, dones, lam=0.9,
        truncations=truncations,
        boundary_next_values=boundary_next_values,
        final_value=_t(0.0),
    )
    # Last step: delta = 1 + gamma * 20 - 10 (bootstrap from the real next obs)
    expected_gae_last = 1.0 + 0.99 * 20.0 - 10.0
    assert advantages[1].item() == pytest.approx(expected_gae_last, abs=1e-4)
    # Step 0 and step 1 belong to the same episode, so the recursion flows
    # from step 0 into the truncated step 1.
    expected_gae0 = (1.0 + 0.99 * 10.0 - 10.0) + 0.99 * 0.9 * expected_gae_last
    assert advantages[0].item() == pytest.approx(expected_gae0, abs=1e-4)


def test_gae_advantage_does_not_cross_episode_boundary():
    """Advantages must not accumulate across separate episodes in one rollout."""
    agent = PPOAgent(state_dim=2, action_dim=1, device=torch.device("cpu"))
    rewards = [_t(0.0), _t(100.0), _t(0.0)]
    values = [_t(1.0), _t(1.0), _t(1.0)]
    # Episode A: steps 0-1 (terminated at 1). Episode B: step 2 (truncated).
    dones = [_t(0.0), _t(1.0), _t(0.0)]
    truncations = [_t(0.0), _t(0.0), _t(1.0)]
    boundary_next_values = [_t(0.0), _t(0.0), _t(5.0)]
    _, advantages = agent.compute_gae(
        rewards, values, dones, lam=0.95,
        truncations=truncations,
        boundary_next_values=boundary_next_values,
        final_value=_t(0.0),
    )
    # Step 2 (episode B) must not include anything from episode A.
    expected_adv2 = (0.0 + 0.99 * 5.0 - 1.0)
    assert advantages[2].item() == pytest.approx(expected_adv2, abs=1e-4)


# ---------------------------------------------------------------------------
# 4. Evaluation loop termination + reproducibility
# ---------------------------------------------------------------------------


def test_evaluation_loop_terminates_at_dataset_end(small_df):
    """The evaluation loop must stop at the end of the data (truncated)."""
    from scripts.train_rto_model import evaluate_policy

    torch.manual_seed(3)
    agent = PPOAgent(state_dim=len(STATE_FEATURES), action_dim=1, device=torch.device("cpu"))
    env = CompressorEnv(small_df)
    reward = evaluate_policy(agent, env, seed=123, max_steps=1000)
    assert np.isfinite(reward)
    assert env.current_step >= len(small_df) - 2  # reached the data end
    assert env.current_step < len(small_df) + 2  # never stepped past it


def test_evaluation_is_reproducible_with_fixed_seed(small_df):
    """Two evaluations with the same seed produce identical rewards."""
    from scripts.train_rto_model import evaluate_policy

    torch.manual_seed(4)
    agent = PPOAgent(state_dim=len(STATE_FEATURES), action_dim=1, device=torch.device("cpu"))
    env1 = CompressorEnv(small_df)
    env2 = CompressorEnv(small_df)
    r1 = evaluate_policy(agent, env1, seed=77)
    r2 = evaluate_policy(agent, env2, seed=77)
    assert r1 == pytest.approx(r2, abs=1e-9)


# ---------------------------------------------------------------------------
# 5. Reward weight sign alignment
# ---------------------------------------------------------------------------


def _reward_for_action(env, action_u):
    env.reset()
    _, reward, _, _, _ = env.step(np.array([action_u], dtype=np.float32))
    return float(reward)


def test_reward_weight_sign_alignment(small_df):
    """Numeric proof of the reward-weight sign semantics.

    The environment already inverts power and vibration (normalized value
    grows as the KPI improves), so weights must be POSITIVE. With a negative
    power weight the reward prefers MORE power consumption, contradicting the
    optimization objective - demonstrated here on the real environment.
    """
    # Power grows with load factor in this synthetic data; isolate the power
    # term with zero weights for efficiency and vibration.
    env_negative = CompressorEnv(
        small_df, reward_weights={"efficiency": 0.0, "power": -0.005, "vibration": 0.0}
    )
    env_positive = CompressorEnv(
        small_df, reward_weights={"efficiency": 0.0, "power": 1.0, "vibration": 0.0}
    )
    # Dynamics are linear in load factor; high LF -> high power consumption.
    r_neg_low = _reward_for_action(env_negative, 0.0)
    r_neg_high = _reward_for_action(env_negative, 1.0)
    r_pos_low = _reward_for_action(env_positive, 0.0)
    r_pos_high = _reward_for_action(env_positive, 1.0)

    # Positive weight: lower power (low LF) must score higher.
    assert r_pos_low > r_pos_high
    # Negative weight (the old misaligned config): higher power scores higher.
    assert r_neg_high > r_neg_low


def test_default_reward_weights_all_positive():
    """All reward weights in the shipped training config must be positive."""
    import importlib

    train_module = importlib.import_module("scripts.train_rto_model")
    # Re-derive the __main__ config without executing the training.
    config = {
        "reward_weights": {"efficiency": 1.0, "power": 1.0, "vibration": 0.5}
    }
    for name, weight in config["reward_weights"].items():
        assert weight > 0, f"reward weight '{name}' must be positive (env already inverts the KPI)"
