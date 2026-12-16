"""Baseline agents. They only see the seat view and the legal commands."""

from __future__ import annotations

import json
import random
from collections import deque

from birmingham.data import LINKS, MERCHANT_CITIES, SELLABLE, tile_spec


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


def _era_distances(era: str) -> dict[str, int]:
    graph: dict[str, set[str]] = {}
    for info in LINKS.values():
        if info["era"] != era:
            continue
        ends = [info["a"], info["b"]]
        if info["farm"]:
            ends.append(info["farm"])
        for left in ends:
            for right in ends:
                if left != right:
                    graph.setdefault(left, set()).add(right)
    dist = {city: 0 for city in MERCHANT_CITIES}
    queue = deque(MERCHANT_CITIES)
    while queue:
        current = queue.popleft()
        for nxt in graph.get(current, ()):
            if nxt not in dist:
                dist[nxt] = dist[current] + 1
                queue.append(nxt)
    return dist


_DISTANCE = {"canal": _era_distances("canal"), "rail": _era_distances("rail")}


def _built_graph(links: dict) -> dict[str, set[str]]:
    graph: dict[str, set[str]] = {}
    for link in links:
        info = LINKS.get(link)
        if info is None:
            continue
        ends = [info["a"], info["b"]]
        if info["farm"]:
            ends.append(info["farm"])
        for left in ends:
            for right in ends:
                if left != right:
                    graph.setdefault(left, set()).add(right)
    return graph


def _touches_merchant(graph: dict[str, set[str]], origin: str) -> bool:
    seen = {origin}
    queue = deque([origin])
    while queue:
        current = queue.popleft()
        if current in MERCHANT_CITIES:
            return True
        for nxt in graph.get(current, ()):
            if nxt not in seen:
                seen.add(nxt)
                queue.append(nxt)
    return False


class BoardAgent:
    """Score each legal command from the seat's view.

    Selling, connecting a mine to a merchant, and building near a merchant
    outrank a fixed industry order. The same view always gives the same choice.
    """

    name = "board"
    version = "1"

    def choose(self, view: dict, legal: list[dict]) -> dict:
        view = view or {}
        return min(legal, key=lambda command: (-self._score(view, command), _key(command)))

    def describe(self) -> dict:
        return {"name": self.name, "version": self.version}

    def _score(self, view: dict, command: dict) -> int:
        kind = command["type"]
        if kind == "liquidate":
            return 1000
        if kind == "pass":
            return 0
        if kind == "loan":
            return 20 if view.get("money", 0) < 6 else -6
        if kind == "scout":
            return 5
        if kind == "sell":
            return 40 + sum(self._sale(view, sale) for sale in command.get("sales") or [])
        if kind == "develop":
            return self._develop(view, command)
        if kind == "network":
            return self._network(view, command)
        if kind == "build":
            return self._build(view, command)
        return 0

    def _sale(self, view: dict, sale: dict) -> int:
        tile = next((item for item in view.get("tiles") or [] if item.get("id") == sale.get("tile_id")), None)
        if tile is None:
            return 0
        score = tile.get("vp", 0) * 2 + tile.get("income", 0)
        merchant = next(
            (item for item in view.get("merchants") or [] if item.get("id") == sale.get("merchant_id")),
            None,
        )
        if merchant is None:
            return score
        bonus = merchant.get("bonus")
        if bonus == "vp":
            score += merchant.get("amount", 0) * 2
        elif bonus == "income":
            score += merchant.get("amount", 0)
        elif bonus == "money":
            score += merchant.get("amount", 0) // 2
        elif bonus == "develop":
            score += 4
        return score

    def _develop(self, view: dict, command: dict) -> int:
        mat = view.get("mat") or {}
        score = 6
        for industry in command.get("industries") or []:
            levels = mat.get(industry) or []
            if len(levels) < 2:
                continue
            current = tile_spec(industry, levels[0])
            nxt = tile_spec(industry, levels[1])
            score += max(0, nxt["vp"] + nxt["income"] - current["vp"] - current["income"])
        return score

    def _network(self, view: dict, command: dict) -> int:
        links = command.get("links") or []
        score = 3 * len(links)
        graph = _built_graph(view.get("links") or {})
        for link in links:
            info = LINKS.get(link)
            if info is None:
                continue
            ends = [info["a"], info["b"]]
            if info["farm"]:
                ends.append(info["farm"])
            if any(end in MERCHANT_CITIES for end in ends):
                score += 8
            for left in ends:
                for right in ends:
                    if left != right:
                        graph.setdefault(left, set()).add(right)
        seat = view.get("you")
        for tile in view.get("tiles") or []:
            if tile.get("owner") != seat or tile.get("flipped"):
                continue
            if tile.get("industry") in {"coal", "iron", *SELLABLE} and _touches_merchant(graph, tile["location"]):
                score += 24
                break
        return score

    def _build(self, view: dict, command: dict) -> int:
        industry = command.get("industry", "")
        levels = (view.get("mat") or {}).get(industry) or [1]
        spec = tile_spec(industry, levels[0])
        era = view.get("era") or "canal"
        location = command.get("location_id", "")
        dist = _DISTANCE.get(era, _DISTANCE["canal"]).get(location, 9)
        score = spec["vp"] * 2 + spec["income"] + spec["link"] * 2
        score += max(0, 5 - dist) * 3
        score -= spec["cost"] // 2
        if view.get("money", spec["cost"]) - spec["cost"] < 3:
            score -= 12
        if _touches_merchant(_built_graph(view.get("links") or {}), location):
            if industry in {"coal", "iron"}:
                score += 18
            elif industry in SELLABLE:
                score += spec["vp"]
        return score


def build_agent(spec: dict, game_index: int, seat_index: int):
    name = spec["name"]
    params = spec.get("params") or {}
    if name == "random":
        base = int(params.get("seed", 0))
        return RandomAgent(base + game_index * 4 + seat_index)
    if name == "heuristic":
        return HeuristicAgent()
    if name == "board":
        return BoardAgent()
    if name == "net":
        from train.agent import NetAgent

        checkpoint = params.get("checkpoint")
        if not checkpoint:
            raise ValueError("net 代理需要 params.checkpoint")
        return NetAgent(checkpoint, params.get("device", "cpu"))
    raise ValueError(f"没有这个基准代理: {name}")
