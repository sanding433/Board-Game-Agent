"""Baseline agents. They only see the seat view and the legal commands."""

from __future__ import annotations

import json
import random


_ORDER = {
    "sell": 0,
    "build": 1,
    "network": 2,
    "develop": 3,
    "scout": 4,
    "loan": 5,
    "pass": 6,
    "liquidate": 7,
}

_BUILD = {
    "coal": 0,
    "iron": 1,
    "cotton": 2,
    "manufactured_goods": 3,
    "pottery": 4,
    "brewery": 5,
}


def _key(command: dict) -> str:
    return json.dumps(command, ensure_ascii=False, sort_keys=True)


class RandomAgent:
    """Pick uniformly from the legal commands. Same seed, same choices."""

    name = "random"
    version = "1"

    def __init__(self, seed: int) -> None:
        self.seed = seed
        self._rng = random.Random(seed)

    def choose(self, view: dict, legal: list[dict]) -> dict:
        del view
        return self._rng.choice(legal)

    def describe(self) -> dict:
        return {"name": self.name, "version": self.version, "seed": self.seed}


class HeuristicAgent:
    """Prefer selling, then building coal or iron, then linking, then passing.

    The order is fixed so a run can be repeated. It is a baseline, not a strong player.
    """

    name = "heuristic"
    version = "1"

    def choose(self, view: dict, legal: list[dict]) -> dict:
        del view
        return min(legal, key=self._rank)

    def describe(self) -> dict:
        return {"name": self.name, "version": self.version}

    @staticmethod
    def _rank(command: dict) -> tuple:
        industry = _BUILD.get(command.get("industry", ""), 9)
        return (_ORDER[command["type"]], industry, _key(command))


def build_agent(spec: dict, game_index: int, seat_index: int):
    name = spec["name"]
    params = spec.get("params") or {}
    if name == "random":
        base = int(params.get("seed", 0))
        return RandomAgent(base + game_index * 4 + seat_index)
    if name == "heuristic":
        return HeuristicAgent()
    if name == "net":
        from train.agent import NetAgent

        checkpoint = params.get("checkpoint")
        if not checkpoint:
            raise ValueError("net 代理需要 params.checkpoint")
        return NetAgent(checkpoint, params.get("device", "cpu"))
    raise ValueError(f"没有这个基准代理: {name}")
