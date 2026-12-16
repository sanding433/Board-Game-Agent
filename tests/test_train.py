import math
import random
from array import array

import pytest

from experiment.env import BirminghamEnv
from train.features import ACTION_DIM, STATE_DIM, encode_command, encode_view
from train.reward import seat_rewards
from train.selfplay import play_game, uniform_chooser


def test_opening_view_and_commands_have_fixed_width():
    env = BirminghamEnv(["甲", "乙", "丙", "丁"], seed=1)
    view = env.view()
    first = encode_view(view)
    assert first == encode_view(view)
    assert len(first) == STATE_DIM
    assert all(math.isfinite(value) for value in first)
    legal = env.legal_actions()
    assert legal
    widths = {len(encode_command(command, view)) for command in legal}
    assert widths == {ACTION_DIM}
    encoded = {tuple(encode_command(command, view)) for command in legal}
    assert len(encoded) == len(legal)


def test_rank_rewards_are_zero_sum():
    distinct = {
        "players": [
            {"seat": "p2", "rank": 1},
            {"seat": "p0", "rank": 2},
            {"seat": "p3", "rank": 3},
            {"seat": "p1", "rank": 4},
        ]
    }
    rewards = seat_rewards(distinct)
    assert rewards["p2"] == pytest.approx(1)
    assert rewards["p0"] == pytest.approx(1 / 3)
    assert rewards["p3"] == pytest.approx(-1 / 3)
    assert rewards["p1"] == pytest.approx(-1)
    assert sum(rewards.values()) == pytest.approx(0)

    tied = {
        "players": [
            {"seat": "p0", "rank": 1},
            {"seat": "p1", "rank": 1},
            {"seat": "p2", "rank": 3},
            {"seat": "p3", "rank": 4},
        ]
    }
    shared = seat_rewards(tied)
    assert shared["p0"] == pytest.approx((1 + 1 / 3) / 2)
    assert shared["p1"] == pytest.approx(shared["p0"])
    assert sum(shared.values()) == pytest.approx(0)


def test_uniform_game_writes_a_reward_on_every_decision():
    decisions, result = play_game(uniform_chooser(1), seed=2)
    assert decisions
    expected = seat_rewards(result)
    assert sum(expected.values()) == pytest.approx(0)
    for decision in decisions:
        assert decision.reward == pytest.approx(expected[decision.seat])


def test_checkpoint_updates_on_cpu(tmp_path):
    pytest.importorskip("torch")
    from train.loop import train_steps
    from train.model import PolicyValue, load_checkpoint, save_checkpoint, select_index

    env = BirminghamEnv(["甲", "乙", "丙", "丁"], seed=1)
    view = env.view()
    legal = env.legal_actions()[:6]
    state = encode_view(view)
    actions = [encode_command(command, view) for command in legal]
    from train.selfplay import Decision

    samples = []
    payoffs = (1.0, 1 / 3, -1 / 3, -1.0)
    for reward in payoffs:
        samples.append(
            Decision(
                state=array("f", state),
                actions=[array("f", row) for row in actions],
                chosen=0,
                seat="p0",
                reward=reward,
            )
        )
    net = PolicyValue(hidden=32)
    stats = train_steps(net, samples, "cpu", steps=2, batch_size=2, lr=1e-3, seed=1)
    assert math.isfinite(stats["loss"])
    path = tmp_path / "checkpoint.pt"
    save_checkpoint(path, net, 3)
    loaded, blob = load_checkpoint(path, "cpu")
    assert blob["iteration"] == 3
    import torch

    stale = torch.load(path, map_location="cpu", weights_only=False)
    stale["rules_version"] = "0.0.0"
    torch.save(stale, path)
    with pytest.raises(ValueError, match="规则版本"):
        load_checkpoint(path, "cpu")
    index = select_index(loaded, state, actions, temperature=0, device="cpu", rng=random.Random(0))
    assert 0 <= index < len(actions)
