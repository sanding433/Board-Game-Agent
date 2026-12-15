"""Seat rewards from a finished standings table.

Four distinct ranks pay +1, +1/3, -1/3, -1. Tied seats split the payoffs of
the places they occupy, so the four rewards still add up to zero.
"""

from __future__ import annotations

_SCALE = (1.0, 1.0 / 3.0, -1.0 / 3.0, -1.0)


def seat_rewards(result: dict) -> dict[str, float]:
    players = sorted(result["players"], key=lambda row: row["rank"])
    if len(players) != 4:
        raise ValueError("伯明翰训练需要 4 名玩家的终局")
    rewards = [0.0, 0.0, 0.0, 0.0]
    start = 0
    while start < 4:
        end = start + 1
        while end < 4 and players[end]["rank"] == players[start]["rank"]:
            end += 1
        share = sum(_SCALE[start:end]) / (end - start)
        for index in range(start, end):
            rewards[index] = share
        start = end
    return {players[index]["seat"]: rewards[index] for index in range(4)}
