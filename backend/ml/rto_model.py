import torch
import torch.nn as nn
from typing import List

from backend.core.config import RTO_CONSTRAINTS


# NEW: A helper function to dynamically create a network from a list of layer sizes
def create_mlp(
    layer_dims: List[int],
    activation: nn.Module = nn.ReLU,
    output_activation: nn.Module = nn.Identity(),
) -> nn.Sequential:
    """Creates a Multi-Layer Perceptron (MLP) dynamically."""
    layers = []
    for i in range(len(layer_dims) - 1):
        layers.append(nn.Linear(layer_dims[i], layer_dims[i + 1]))
        if i < len(layer_dims) - 2:
            layers.append(activation())
    layers.append(output_activation)
    return nn.Sequential(*layers)


# Single source of truth for the action scale contract:
#   raw Actor output (tanh) in [-1, 1]
#   -> normalized action u = (raw + 1) / 2 in [0, 1]      (PPO policy space)
#   -> physical load factor = LF_MIN + u * (LF_MAX - LF_MIN)  (env/control space)
# The environment (rto_env.step), the PPO agent (select_action), PyTorch
# inference and the exported ONNX model all speak "physical load factor" at
# their boundary, so every consumer gets identical semantics.
LF_MIN = float(RTO_CONSTRAINTS["LOAD_FACTOR_MIN"])
LF_MAX = float(RTO_CONSTRAINTS["LOAD_FACTOR_MAX"])


def normalized_to_load_factor(u: torch.Tensor) -> torch.Tensor:
    """Maps a normalized action u in [0, 1] to the physical load factor range."""
    return LF_MIN + u.clamp(0.0, 1.0) * (LF_MAX - LF_MIN)


class RTOActorPolicy(nn.Module):
    """
    Deployment policy wrapper around the Actor network.

    Chains the raw Actor (tanh output in [-1, 1]) with the normalization and
    load-factor mapping so that the module output - and therefore the exported
    ONNX output - is the physical load factor in [LOAD_FACTOR_MIN,
    LOAD_FACTOR_MAX]. This guarantees the ONNX model keeps exactly the same
    output semantics as the PyTorch model.
    """

    def __init__(self, actor: "Actor"):
        super().__init__()
        self.actor = actor
        self.register_buffer("lf_min", torch.tensor(LF_MIN, dtype=torch.float32))
        self.register_buffer("lf_max", torch.tensor(LF_MAX, dtype=torch.float32))

    def forward(self, state: torch.Tensor) -> torch.Tensor:
        raw = self.actor(state)  # tanh, [-1, 1]
        u = (raw + 1.0) / 2.0  # normalized action, [0, 1]
        u = u.clamp(0.0, 1.0)
        return self.lf_min + u * (self.lf_max - self.lf_min)


class Actor(nn.Module):
    """
    Neural network for policy approximation (Actor).
    Maps a state to an action.
    """

    # CHANGED: Now accepts a list of hidden layer dimensions
    def __init__(
        self, input_dim: int, output_dim: int, hidden_dims: List[int] = [64, 64]
    ):
        """
        Args:
            input_dim (int): Dimension of the state space.
            output_dim (int): Dimension of the action space.
            hidden_dims (List[int]): A list containing the size of each hidden layer.
        """
        super(Actor, self).__init__()

        # Define the dimensions of all layers
        layer_dims = [input_dim] + hidden_dims + [output_dim]

        # Create the network dynamically with a Tanh output activation
        self.net = create_mlp(layer_dims, output_activation=nn.Tanh())

    def forward(self, state: torch.Tensor) -> torch.Tensor:
        """
        Performs a forward pass through the network.

        Args:
            state (torch.Tensor): The input state.

        Returns:
            torch.Tensor: The output action, in the range [-1, 1].
        """
        return self.net(state)


class Critic(nn.Module):
    """
    Neural network for value function approximation (Critic).
    Maps a state to its estimated value.
    """

    # CHANGED: Now accepts a list of hidden layer dimensions
    def __init__(self, input_dim: int, hidden_dims: List[int] = [64, 64]):
        """
        Args:
            input_dim (int): Dimension of the state space.
            hidden_dims (List[int]): A list containing the size of each hidden layer.
        """
        super(Critic, self).__init__()

        # The output of the critic is always a single value
        output_dim = 1
        layer_dims = [input_dim] + hidden_dims + [output_dim]

        # Create the network dynamically with no output activation (Identity)
        self.net = create_mlp(layer_dims)

    def forward(self, state: torch.Tensor) -> torch.Tensor:
        """
        Performs a forward pass through the network.

        Args:
            state (torch.Tensor): The input state.

        Returns:
            torch.Tensor: The estimated value of the state.
        """
        return self.net(state)
