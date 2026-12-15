"""A seat agent that plays a saved checkpoint. It only sees the seat view."""

from __future__ import annotations

import random

from train.features import encode_command, encode_view
from train.model import load_checkpoint, select_index


class NetAgent:
    name = "net"
    version = "1"

    def __init__(self, checkpoint: str, device: str = "cpu") -> None:
        self.checkpoint = checkpoint
        self.device = device
        self._net, blob = load_checkpoint(checkpoint, device)
        self.iteration = int(blob.get("iteration", 0))
        self._rng = random.Random(0)

    def choose(self, view: dict, legal: list[dict]) -> dict:
        state = encode_view(view)
        actions = [encode_command(command, view) for command in legal]
        index = select_index(self._net, state, actions, temperature=0, device=self.device, rng=self._rng)
        return legal[index]

    def describe(self) -> dict:
        return {
            "name": self.name,
            "version": self.version,
            "checkpoint": self.checkpoint,
            "iteration": self.iteration,
            "device": self.device,
        }
