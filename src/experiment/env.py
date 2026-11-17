"""Birmingham as a seat-scoped environment. Agents never receive this object."""

from __future__ import annotations

from birmingham import __version__ as RULES_VERSION
from birmingham.data import income_level
from birmingham.engine import apply, current_seat, new_game, player_view
from experiment.legal import legal_commands


class BirminghamEnv:
    def __init__(self, names: list[str], seed: int) -> None:
        if len(names) != 4:
            raise ValueError("伯明翰实验需要 4 名玩家")
        self.names = list(names)
        self.seed = seed
        self.rules_version = RULES_VERSION
        self.state = new_game(self.names, seed)

    def seats(self) -> list[str]:
        return ["p0", "p1", "p2", "p3"]

    def current(self) -> str:
        return current_seat(self.state)

    def view(self, seat: str | None = None) -> dict:
        return player_view(self.state, seat or self.current())

    def legal_actions(self, seat: str | None = None) -> list[dict]:
        seat = seat or self.current()
        if self.state["over"] or seat != self.current():
            return []
        return legal_commands(self.state)

    def step(self, command: dict) -> dict:
        self.state = apply(self.state, command)
        return self.state

    @property
    def over(self) -> bool:
        return bool(self.state["over"])

    @property
    def reason(self) -> str:
        if self.over:
            return "终局"
        return ""

    def result(self) -> dict:
        return standings(self.state, self.reason or "进行中")


def standings(state: dict, reason: str) -> dict:
    rows = []
    for seat, player in state["players"].items():
        rows.append(
            {
                "seat": seat,
                "name": player["name"],
                "vp": player["vp"],
                "income": income_level(player["income_space"]),
                "money": player["money"],
            }
        )
    rows.sort(key=lambda row: (row["vp"], row["income"], row["money"]), reverse=True)
    rank = 1
    for index, row in enumerate(rows):
        if index > 0 and (row["vp"], row["income"], row["money"]) != (
            rows[index - 1]["vp"],
            rows[index - 1]["income"],
            rows[index - 1]["money"],
        ):
            rank = index + 1
        row["rank"] = rank
    return {"reason": reason, "winners": list(state["winners"]), "players": rows}
