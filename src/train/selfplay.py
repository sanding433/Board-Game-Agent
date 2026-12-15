"""Self-play that records seat views, legal commands, and the terminal reward."""

from __future__ import annotations

import random
from array import array
from dataclasses import dataclass

from experiment.env import BirminghamEnv
from train.features import encode_command, encode_view
from train.reward import seat_rewards

_NAMES = ["甲", "乙", "丙", "丁"]
_STEP_LIMIT = 500


@dataclass
class Decision:
    """One seat's choice. `state` and each action row are float32 arrays."""

    state: array
    actions: list[array]
    chosen: int
    seat: str
    reward: float | None = None


def uniform_chooser(seed: int):
    rng = random.Random(seed)

    def choose(state: list[float], actions: list[list[float]]) -> int:
        del state
        return rng.randrange(len(actions))

    return choose


def play_game(choose_index, seed: int) -> tuple[list[Decision], dict]:
    """Play one game. `choose_index(state, action_rows)` returns an index into the legal list."""
    env = BirminghamEnv(_NAMES, seed)
    decisions: list[Decision] = []
    steps = 0
    while not env.over:
        if steps >= _STEP_LIMIT:
            raise RuntimeError(f"对局超过 {_STEP_LIMIT} 步，没有结束")
        view = env.view()
        legal = env.legal_actions()
        if not legal:
            raise RuntimeError(f"{env.current()} 没有合法指令")
        state = encode_view(view)
        actions = [encode_command(command, view) for command in legal]
        chosen = choose_index(state, actions)
        if not isinstance(chosen, int) or chosen < 0 or chosen >= len(legal):
            raise RuntimeError("策略返回的着法序号不在合法列表里")
        decisions.append(
            Decision(
                state=array("f", state),
                actions=[array("f", row) for row in actions],
                chosen=chosen,
                seat=env.current(),
            )
        )
        env.step(legal[chosen])
        steps += 1
    rewards = seat_rewards(env.result())
    for decision in decisions:
        decision.reward = rewards[decision.seat]
    return decisions, env.result()


def play_match(choose_command, seed: int) -> dict:
    """Play one game. `choose_command(view, legal)` returns the command to apply."""
    env = BirminghamEnv(_NAMES, seed)
    steps = 0
    while not env.over:
        if steps >= _STEP_LIMIT:
            raise RuntimeError(f"对局超过 {_STEP_LIMIT} 步，没有结束")
        legal = env.legal_actions()
        if not legal:
            raise RuntimeError(f"{env.current()} 没有合法指令")
        command = choose_command(env.view(), legal)
        env.step(command)
        steps += 1
    return env.result()
