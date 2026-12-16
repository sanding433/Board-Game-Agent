"""Policy and value network over a variable list of legal commands."""

from __future__ import annotations

import random

import torch
from torch import nn

from birmingham import __version__ as RULES_VERSION
from train.features import ACTION_DIM, FEATURE_VERSION, STATE_DIM


class PolicyValue(nn.Module):
    def __init__(self, state_dim: int = STATE_DIM, action_dim: int = ACTION_DIM, hidden: int = 128) -> None:
        super().__init__()
        self.state_dim = state_dim
        self.action_dim = action_dim
        self.hidden = hidden
        self.trunk = nn.Sequential(
            nn.Linear(state_dim, hidden),
            nn.ReLU(),
            nn.Linear(hidden, hidden),
            nn.ReLU(),
        )
        self.action = nn.Sequential(
            nn.Linear(action_dim, hidden),
            nn.ReLU(),
            nn.Linear(hidden, hidden),
        )
        self.value_head = nn.Linear(hidden, 1)

    def forward(self, state: torch.Tensor, actions: torch.Tensor, mask: torch.Tensor):
        hidden = self.trunk(state)
        encoded = self.action(actions)
        logits = torch.einsum("bh,bah->ba", hidden, encoded)
        logits = logits.masked_fill(~mask, -1e9)
        value = torch.tanh(self.value_head(hidden).squeeze(-1))
        return logits, value


def select_index(
    net: PolicyValue,
    state: list[float],
    actions: list[list[float]],
    temperature: float,
    device: str,
    rng: random.Random,
) -> int:
    net.eval()
    state_tensor = torch.tensor(state, dtype=torch.float32, device=device).unsqueeze(0)
    action_tensor = torch.tensor(actions, dtype=torch.float32, device=device).unsqueeze(0)
    mask = torch.ones(1, action_tensor.shape[1], dtype=torch.bool, device=device)
    with torch.no_grad():
        logits, _value = net(state_tensor, action_tensor, mask)
        row = logits[0]
        if temperature <= 0:
            return int(torch.argmax(row).item())
        probs = torch.softmax(row / temperature, dim=0)
        cdf = torch.cumsum(probs, dim=0)
        draw = torch.tensor(rng.random(), device=probs.device)
        index = int(torch.searchsorted(cdf, draw).item())
    return min(index, len(actions) - 1)


def save_checkpoint(path, net: PolicyValue, iteration: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    torch.save(
        {
            "feature_version": FEATURE_VERSION,
            "rules_version": RULES_VERSION,
            "state_dim": net.state_dim,
            "action_dim": net.action_dim,
            "hidden": net.hidden,
            "iteration": iteration,
            "model": net.state_dict(),
        },
        path,
    )


def load_checkpoint(path, device: str) -> tuple[PolicyValue, dict]:
    blob = torch.load(path, map_location=device, weights_only=False)
    if blob.get("feature_version") != FEATURE_VERSION:
        raise ValueError("这个检查点的特征布局和当前代码不一致")
    if blob.get("rules_version") != RULES_VERSION:
        raise ValueError("这个检查点的规则版本和当前代码不一致")
    if blob.get("state_dim") != STATE_DIM or blob.get("action_dim") != ACTION_DIM:
        raise ValueError("这个检查点的特征长度和当前规则不一致")
    net = PolicyValue(blob["state_dim"], blob["action_dim"], blob["hidden"])
    net.load_state_dict(blob["model"])
    net.to(device)
    net.eval()
    return net, blob
