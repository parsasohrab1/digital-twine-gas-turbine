"""
Integration test for the PPO rollout collector + GAE (audit P0 fix).

Proves numerically that the mid-episode bootstrap value passed to
compute_gae comes from the observation AFTER the last transition, not from
the last collected input. Uses the REAL CompressorEnv dynamics and a REAL
PPOAgent (tiny nets) - only observation bookkeeping is spied, no behaviour
is mocked.
"""

import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import numpy as np
import pandas as pd
import pytest
import torch

from backend.ml.rto_agent import PPOAgent
from backend.ml.rto_env import CompressorEnv
from scripts.train_rto_model import collect_rollout


def make_env(n_rows):
    """A small but complete CompressorEnv: all 21 state features present."""
    rng = np.random.default_rng(7)
    df = pd.DataFrame(
        {
            "Pressure_In": rng.uniform(3, 4, n_rows),
            "Temperature_In": rng.uniform(15, 25, n_rows),
            "Flow_Rate": rng.uniform(11, 13, n_rows),
            "Pressure_Out": rng.uniform(12, 16, n_rows),
            "Temperature_Out": rng.uniform(600, 800, n_rows),
            "Efficiency": rng.uniform(0.7, 0.95, n_rows),
            "Power_Consumption": rng.uniform(4000, 7000, n_rows),
            "Vibration": rng.uniform(0.5, 1.3, n_rows),
            "Ambient_Temperature": rng.uniform(15, 35, n_rows),
            "Humidity": rng.uniform(20, 80, n_rows),
            "Air_Pollution": rng.uniform(0, 1, n_rows),
            "Fuel_Quality": rng.uniform(0.8, 1.0, n_rows),
            "Load_Factor": rng.uniform(0.3, 0.9, n_rows),
            "vib_std": rng.uniform(0.05, 0.3, n_rows),
            "vib_max": rng.uniform(1.0, 1.4, n_rows),
            "vib_mean": rng.uniform(0.6, 1.2, n_rows),
            "vib_min": rng.uniform(0.3, 0.7, n_rows),
            "vib_rms": rng.uniform(0.6, 1.2, n_rows),
            "Velocity": rng.uniform(100, 300, n_rows),
            "Viscosity": rng.uniform(0.01, 0.05, n_rows),
            "Phase_Angle": rng.uniform(0, 360, n_rows),
        }
    )
    return CompressorEnv(df)


def make_agent(state_dim, seed=5):
    torch.manual_seed(seed)
    np.random.seed(seed)
    return PPOAgent(
        state_dim=state_dim,
        action_dim=1,
        actor_hidden_dims=[8, 8],
        critic_hidden_dims=[8, 8],
        actor_lr=1e-4,
        critic_lr=5e-4,
        gamma=0.9,
        eps_clip=0.2,
        device=torch.device("cpu"),
    )


class CriticSpy:
    """Records every critic call (input tensor -> output) without changing
    the underlying module behaviour."""

    def __init__(self, critic):
        self.critic = critic
        self.calls = []  # list of (input_tensor_1d, output_scalar)

    def __call__(self, x):
        out = self.critic(x)
        self.calls.append((x.detach().clone().squeeze(0), out.detach().clone().squeeze(0)))
        return out


def _wrap_step(env, log):
    """Record (input_state, next_state) for every real env.step call."""
    orig_step = env.step

    def wrapped(action):
        before = env._get_state(env.current_step).copy()
        result = orig_step(action)
        log.append((before, np.asarray(result[0]).copy()))
        return result

    env.step = wrapped
    return env


def test_mid_episode_bootstrap_uses_post_transition_observation():
    env = make_env(60)  # 59 steps possible -> 10-step rollout ends mid-episode
    agent = make_agent(len(env.state_features))

    spy = CriticSpy(agent.critic)
    agent.critic = spy
    step_log = []
    _wrap_step(env, step_log)

    rollout = collect_rollout(agent, env, seed=11, timesteps=10, device=torch.device("cpu"))

    assert rollout["ended_on_boundary"] is False
    assert rollout["final_value"] is not None

    # The last real transition's successor observation:
    last_before, last_next = step_log[-1]
    # The last collected INPUT is the state BEFORE that transition:
    last_input = rollout["states"][-1].detach().numpy()

    # the collector must NOT confuse the two
    assert not np.allclose(last_before, last_next)

    bootstrap_input, bootstrap_out = spy.calls[-1]
    # 1) the bootstrap query is the successor of the last transition
    assert np.allclose(bootstrap_input.numpy(), last_next, atol=1e-6)
    # 2) the returned final_value is that critic evaluation
    assert torch.allclose(bootstrap_out, rollout["final_value"].cpu(), atol=1e-6)
    # 3) it is NOT the last collected input's value (audit bug would match this)
    prev_out = spy.critic(torch.tensor(last_input, dtype=torch.float32).unsqueeze(0))
    assert not torch.allclose(prev_out.squeeze(0).detach(), rollout["final_value"].cpu(), atol=1e-5)


def test_truncated_boundary_bootstraps_successor_and_stops_recursion():
    env = make_env(10)  # truncates after 9 steps
    agent = make_agent(len(env.state_features))
    spy = CriticSpy(agent.critic)
    agent.critic = spy

    # exactly one episode: the 9th step triggers truncation, so the rollout
    # ENDS on a truncated boundary
    rollout = collect_rollout(agent, env, seed=3, timesteps=9, device=torch.device("cpu"))

    assert rollout["ended_on_boundary"] is True
    dones = [bool(d.item()) for d in rollout["dones"]]
    truncs = [bool(t.item()) for t in rollout["truncations"]]
    assert truncs[-1] is True and dones[-1] is False  # truncated, not terminated

    # the boundary bootstrap carries the critic value of the real successor:
    # match it against the recorded calls AND the recorded step transition
    v_boundary = rollout["boundary_next_values"][-1]
    step_log = []
    # re-run deterministically with step recording to identify the successor
    env2 = make_env(10)
    agent2 = make_agent(len(env2.state_features))
    spy2 = CriticSpy(agent2.critic)
    agent2.critic = spy2
    _wrap_step(env2, step_log)
    rollout2 = collect_rollout(agent2, env2, seed=3, timesteps=9, device=torch.device("cpu"))
    _, last_next = step_log[-1]
    match = [
        (inp, out)
        for inp, out in spy2.calls
        if np.allclose(inp.numpy(), last_next, atol=1e-6)
    ]
    assert match, "no critic call at the truncation successor observation"
    assert torch.allclose(match[0][1].cpu(), rollout2["boundary_next_values"][-1].cpu(), atol=1e-6)

    # GAE recursion must stop at the boundary: returns of the final segment
    # equal reward + gamma * v_successor (bootstrap), not flow further
    gamma = agent.gamma
    lam = agent.gae_lambda if hasattr(agent, "gae_lambda") else 0.95
    r_last = float(rollout["rewards"][-1])
    expected_last_return = r_last + gamma * float(v_boundary) * (1 - float(rollout["dones"][-1]))
    returns, advantages = agent.compute_gae(
        rollout["rewards"],
        rollout["values"],
        rollout["dones"],
        truncations=rollout["truncations"],
        boundary_next_values=rollout["boundary_next_values"],
        final_value=None if rollout["ended_on_boundary"] else rollout["final_value"],
    )
    assert returns[-1].item() == pytest.approx(expected_last_return, abs=1e-5)


def test_collector_gae_numeric_scenario_distinct_critic_values():
    """Hand-computed GAE on the collected rollout with distinct critic values
    for the pre- and post-transition observations."""
    env = make_env(60)
    agent = make_agent(len(env.state_features))
    spy = CriticSpy(agent.critic)
    agent.critic = spy
    step_log = []
    _wrap_step(env, step_log)

    rollout = collect_rollout(agent, env, seed=21, timesteps=8, device=torch.device("cpu"))
    assert rollout["ended_on_boundary"] is False

    gamma, lam = agent.gamma, 0.95
    rewards = [float(r) for r in rollout["rewards"]]
    values = [float(v) for v in rollout["values"]]
    v_final = float(rollout["final_value"])

    # the final bootstrap value must equal the critic value at the successor
    _, last_next = step_log[-1]
    v_successor = float(
        spy.critic(torch.tensor(last_next, dtype=torch.float32).unsqueeze(0)).squeeze(0)
    )
    assert v_final == pytest.approx(v_successor, abs=1e-6)

    # hand-computed GAE recursion (mid-episode tail bootstraps with v_final)
    expected_returns = [0.0] * len(rewards)
    gae = 0.0
    for t in reversed(range(len(rewards))):
        if t == len(rewards) - 1:
            v_next = v_final
        else:
            v_next = values[t + 1]
        delta = rewards[t] + gamma * v_next - values[t]
        gae = delta + gamma * lam * gae
        expected_returns[t] = gae + values[t]

    returns, _ = agent.compute_gae(
        rollout["rewards"],
        rollout["values"],
        rollout["dones"],
        truncations=rollout["truncations"],
        boundary_next_values=rollout["boundary_next_values"],
        final_value=rollout["final_value"],
    )
    for t, er in enumerate(expected_returns):
        assert returns[t].item() == pytest.approx(er, abs=1e-4), f"step {t}"

    # the WRONG bootstrap (pre-transition value) would give a different tail
    v_wrong = float(
        spy.critic(torch.tensor(rollout["states"][-1]).unsqueeze(0)).squeeze(0)
    )
    gae_wrong = (rewards[-1] + gamma * v_wrong - values[-1]) + values[-1]
    assert gae_wrong != pytest.approx(returns[-1].item(), abs=1e-6)
