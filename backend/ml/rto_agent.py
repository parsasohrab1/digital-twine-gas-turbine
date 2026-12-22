import torch
import torch.nn.functional as F
from torch.distributions import Normal
from typing import List, Tuple, Optional
from backend.ml.rto_model import Actor, Critic


class PPOAgent:
    """
    PPO Agent with Actor-Critic architecture.
    Handles action selection, GAE computation, and network updates.
    """

    # CHANGED: Added type hints and options for model architecture
    def __init__(
        self,
        state_dim: int,
        action_dim: int,
        actor_hidden_dims: List[int] = [64, 64],
        critic_hidden_dims: List[int] = [64, 64],
        actor_lr: float = 1e-4,
        critic_lr: float = 1e-3,
        gamma: float = 0.99,
        eps_clip: float = 0.2,
        device: Optional[torch.device] = None,
    ):
        self.device = (
            device
            if device
            else torch.device("cuda" if torch.cuda.is_available() else "cpu")
        )

        # CHANGED: Pass the architecture configuration to the models
        self.actor = Actor(state_dim, action_dim, actor_hidden_dims).to(self.device)
        self.critic = Critic(state_dim, critic_hidden_dims).to(self.device)

        self.actor_optimizer = torch.optim.Adam(self.actor.parameters(), lr=actor_lr)
        self.critic_optimizer = torch.optim.Adam(self.critic.parameters(), lr=critic_lr)

        self.gamma = gamma
        self.eps_clip = eps_clip

    def select_action(
        self, state: torch.Tensor, deterministic: bool = False
    ) -> Tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
        """Selects an action based on the current policy and state.

        Returns a normalized action u in [0, 1]. The environment maps u to the
        physical load factor range [LOAD_FACTOR_MIN, LOAD_FACTOR_MAX].

        Args:
            state: Current observation tensor.
            deterministic: If True, use the policy mean (evaluation). If False,
                sample from the Gaussian policy (exploration).
        """
        with torch.no_grad():
            state = state.unsqueeze(0).to(self.device)
            mean = self.actor(state)
            mean = (mean + 1) / 2  # Scale from [-1, 1] to [0, 1]

            if deterministic:
                action = mean.clamp(0.0, 1.0)
                # Log-prob under the deterministic action is not meaningful for
                # updates; evaluation ignores it. Report the sampled-distribution
                # log-prob at the mean for API compatibility.
                std = torch.full_like(mean, 0.1)
                dist = Normal(mean, std)
                log_prob = dist.log_prob(action).sum(dim=-1)
            else:
                # A fixed standard deviation for exploration
                std = torch.full_like(mean, 0.1)
                dist = Normal(mean, std)
                action = dist.sample().clamp(0.0, 1.0)
                log_prob = dist.log_prob(action).sum(dim=-1)
            value = self.critic(state)

        return action.squeeze(0), log_prob.squeeze(0), value.squeeze(0)

    def compute_gae(
        self,
        rewards: List[torch.Tensor],
        values: List[torch.Tensor],
        dones: List[torch.Tensor],
        lam: float = 0.95,
        truncations: Optional[List[torch.Tensor]] = None,
        boundary_next_values: Optional[List[torch.Tensor]] = None,
        final_value: Optional[torch.Tensor] = None,
    ) -> Tuple[torch.Tensor, torch.Tensor]:
        """Computes Generalized Advantage Estimation (GAE) and returns.

        Follows real Gymnasium semantics where ``terminated`` and ``truncated``
        mean different things:

        - ``dones[t]`` (terminated): the episode ended in a terminal state. The
          bootstrap term is cut (no value beyond the terminal state) and the
          advantage recursion stops.
        - ``truncations[t]`` (truncated): the episode hit a time limit. The
          recursion stops (returns must not flow into the next episode) but the
          last delta still bootstraps from the value of the actual next
          observation, supplied by the caller in ``boundary_next_values[t]``.
        - If the rollout ends mid-episode (no boundary at the last step), the
          tail is bootstrapped with ``final_value`` (value of the observation
          the collector stopped on).
        """
        num_steps = len(rewards)
        if truncations is None:
            truncations = [
                torch.tensor(0.0, device=self.device) for _ in range(num_steps)
            ]
        if boundary_next_values is None:
            boundary_next_values = [torch.tensor(0.0, device=self.device)] * num_steps
        if final_value is None:
            # Legacy callers only terminate on episode end; bootstrapping with
            # the last collected value is the previous behaviour.
            final_value = values[-1].detach()

        returns = []
        gae = 0
        for step in reversed(range(num_steps)):
            boundary = (
                dones[step].to(self.device) + truncations[step].to(self.device)
            ) > 0
            if bool(boundary):
                # Value of the actual next observation at an episode boundary.
                v_next = boundary_next_values[step].to(self.device).detach()
            elif step == num_steps - 1:
                v_next = final_value.to(self.device).detach()
            else:
                v_next = values[step + 1].detach()

            # Bootstrap is cut only on true termination (not on truncation).
            delta = (
                rewards[step].to(self.device)
                + self.gamma * v_next * (1 - dones[step].to(self.device))
                - values[step].detach().to(self.device)
            )
            # Advantage recursion stops at any episode boundary.
            gae = delta + self.gamma * lam * (1 - boundary.float()) * gae
            returns.insert(0, gae + values[step].detach().to(self.device))

        advantages = [ret - val.detach().to(self.device) for ret, val in zip(returns, values)]

        return torch.stack(returns).to(self.device), torch.stack(advantages).to(
            self.device
        )

    def update(
        self,
        states: List[torch.Tensor],
        actions: List[torch.Tensor],
        log_probs_old: List[torch.Tensor],
        returns: torch.Tensor,
        advantages: torch.Tensor,
    ):
        """Updates the actor and critic networks based on a batch of experience."""
        # Convert lists of tensors to a single tensor
        states = torch.stack(states).to(self.device)
        actions = torch.stack(actions).to(self.device)
        log_probs_old = torch.stack(log_probs_old).to(self.device)

        returns = returns.detach()
        advantages = advantages.detach()

        # Update Critic
        values = self.critic(states)
        critic_loss = F.mse_loss(values, returns)

        self.critic_optimizer.zero_grad()
        critic_loss.backward()
        self.critic_optimizer.step()

        # Update Actor using PPO-Clip objective
        mean = self.actor(states)
        mean = (mean + 1) / 2  # Also scale here to match action distribution
        std = torch.full_like(mean, 0.1)
        dist = Normal(mean, std)

        log_probs_new = dist.log_prob(actions).sum(dim=-1)
        ratios = torch.exp(log_probs_new - log_probs_old)

        surr1 = ratios * advantages
        surr2 = torch.clamp(ratios, 1 - self.eps_clip, 1 + self.eps_clip) * advantages
        actor_loss = -torch.min(surr1, surr2).mean()

        self.actor_optimizer.zero_grad()
        actor_loss.backward()
        self.actor_optimizer.step()
