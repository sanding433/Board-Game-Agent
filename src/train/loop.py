"""One on-policy update: terminal reward minus the value baseline."""

from __future__ import annotations

import random

import torch

from train.model import PolicyValue
from train.selfplay import Decision


def _batch(samples: list[Decision], device: str):
    state = torch.tensor([sample.state.tolist() for sample in samples], dtype=torch.float32, device=device)
    width = max(len(sample.actions) for sample in samples)
    action_dim = len(samples[0].actions[0])
    actions = torch.zeros(len(samples), width, action_dim, device=device)
    mask = torch.zeros(len(samples), width, dtype=torch.bool, device=device)
    for index, sample in enumerate(samples):
        rows = torch.tensor([row.tolist() for row in sample.actions], dtype=torch.float32, device=device)
        actions[index, : rows.shape[0]] = rows
        mask[index, : rows.shape[0]] = True
    chosen = torch.tensor([sample.chosen for sample in samples], dtype=torch.long, device=device)
    reward = torch.tensor([sample.reward for sample in samples], dtype=torch.float32, device=device)
    return state, actions, mask, chosen, reward


def train_steps(
    net: PolicyValue,
    samples: list[Decision],
    device: str,
    steps: int,
    batch_size: int,
    lr: float,
    seed: int,
) -> dict[str, float]:
    if not samples:
        raise ValueError("没有可以学习的决策")
    if any(sample.reward is None for sample in samples):
        raise ValueError("还有决策没有终局奖励")
    net.to(device)
    net.train()
    optimizer = torch.optim.Adam(net.parameters(), lr=lr)
    rng = random.Random(seed)
    order = list(range(len(samples)))
    rng.shuffle(order)
    cursor = 0
    width = min(batch_size, len(samples))
    last = {"loss": 0.0, "policy": 0.0, "value": 0.0}
    for _step in range(steps):
        if cursor + width > len(order):
            rng.shuffle(order)
            cursor = 0
        batch = [samples[index] for index in order[cursor : cursor + width]]
        cursor += width
        state, actions, mask, chosen, reward = _batch(batch, device)
        optimizer.zero_grad()
        logits, value = net(state, actions, mask)
        log_probs = torch.log_softmax(logits, dim=-1).masked_fill(~mask, 0.0)
        probs = torch.softmax(logits, dim=-1).masked_fill(~mask, 0.0)
        chosen_log = log_probs.gather(1, chosen[:, None]).squeeze(1)
        advantage = reward - value.detach()
        policy_loss = -(chosen_log * advantage).mean()
        value_loss = (value - reward).pow(2).mean()
        entropy = -(probs * log_probs).sum(dim=-1).mean()
        loss = policy_loss + value_loss - 0.01 * entropy
        loss.backward()
        torch.nn.utils.clip_grad_norm_(net.parameters(), 1.0)
        optimizer.step()
        last = {
            "loss": float(loss.detach().item()),
            "policy": float(policy_loss.detach().item()),
            "value": float(value_loss.detach().item()),
        }
    net.eval()
    return last
