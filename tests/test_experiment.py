import json
import time
from pathlib import Path

import pytest

from birmingham.data import link_id
from birmingham.engine import apply, new_game
from experiment.agents import HeuristicAgent, RandomAgent
from experiment.env import BirminghamEnv
from experiment.legal import legal_commands
from experiment.report import compare_runs, write_report
from experiment.runner import _seating, load_config, run_config
from experiment.store import Store
from experiment.transcript import card_name, format_step


def test_one_beer_cannot_be_sold_twice_in_the_same_action():
    state = new_game(["甲", "乙", "丙", "丁"], seed=1)
    seat = state["turn_order"][0]
    state["tiles"] = {
        "mill-a": _mill("mill-a", seat, "伍斯特", 0),
        "mill-b": _mill("mill-b", seat, "伯明翰", 0),
        "beer": {
            "id": "beer",
            "owner": seat,
            "industry": "brewery",
            "level": 1,
            "location": "达德利",
            "slot": 0,
            "cubes": 1,
            "flipped": False,
            "vp": 4,
            "income": 4,
            "link": 2,
            "cost": 5,
        },
    }
    state["links"] = {
        link_id("canal", "伯明翰", "伍斯特"): seat,
        link_id("canal", "伯明翰", "牛津"): seat,
        link_id("canal", "伍斯特", "格洛斯特"): seat,
    }
    doubles = [
        command
        for command in legal_commands(state)
        if command["type"] == "sell" and len(command["sales"]) == 2
    ]
    assert doubles
    for command in doubles:
        apply(state, command)


def _mill(tile_id: str, owner: str, location: str, slot: int) -> dict:
    return {
        "id": tile_id,
        "owner": owner,
        "industry": "cotton",
        "level": 1,
        "location": location,
        "slot": slot,
        "cubes": 0,
        "flipped": False,
        "vp": 5,
        "income": 5,
        "link": 1,
        "cost": 12,
    }


def test_opening_legal_commands_are_stable_and_accepted():
    state = new_game(["甲", "乙", "丙", "丁"], seed=1)
    started = time.perf_counter()
    first = legal_commands(state)
    elapsed = time.perf_counter() - started
    second = legal_commands(state)
    assert first == second
    assert first
    assert elapsed < 1
    assert state["log"] == []
    for command in first:
        apply(state, command)


def test_two_iron_sources_are_named_on_the_command():
    state = new_game(["甲", "乙", "丙", "丁"], seed=1)
    seat = state["turn_order"][0]
    for ident, location in (("iron-a", "达德利"), ("iron-b", "伯明翰")):
        state["tiles"][ident] = {
            "id": ident,
            "owner": seat,
            "industry": "iron",
            "level": 1,
            "location": location,
            "slot": 0,
            "cubes": 1,
            "flipped": False,
            "vp": 3,
            "income": 3,
            "link": 1,
            "cost": 5,
        }
    card = state["players"][seat]["hand"][0]
    wanted = [
        command
        for command in legal_commands(state)
        if command["type"] == "develop" and command["card_type"] == card and command["industries"] == ["coal"]
    ]
    sources = {tuple(command["iron"]) for command in wanted}
    assert sources == {("iron-a",), ("iron-b",)}
    for command in wanted:
        apply(state, command)


def test_one_action_can_sell_two_tiles():
    state = new_game(["甲", "乙", "丙", "丁"], seed=1)
    seat = state["turn_order"][0]
    space = next(item for item in state["merchants"] if item["city"] == "牛津")
    space["goods"] = "cotton"
    space["beer"] = 2
    for ident in ("sale-a", "sale-b"):
        state["tiles"][ident] = {
            "id": ident,
            "owner": seat,
            "industry": "cotton",
            "level": 1,
            "location": "牛津",
            "slot": 0,
            "cubes": 0,
            "flipped": False,
            "vp": 5,
            "income": 5,
            "link": 1,
            "cost": 12,
        }
    card = state["players"][seat]["hand"][0]
    sales = [
        command
        for command in legal_commands(state)
        if command["type"] == "sell" and command["card_type"] == card and len(command["sales"]) == 2
    ]
    assert sales
    assert {tuple(item["tile_id"] for item in command["sales"]) for command in sales} == {
        ("sale-a", "sale-b"),
        ("sale-b", "sale-a"),
    }
    for command in sales:
        apply(state, command)


def test_rail_commands_are_accepted_and_leave_the_board_unchanged():
    state = new_game(["甲", "乙", "丙", "丁"], seed=2)
    agent = HeuristicAgent()
    while not state["over"] and state["era"] != "rail":
        legal = legal_commands(state)
        state = apply(state, agent.choose({}, legal))
    assert state["era"] == "rail"
    links = dict(state["links"])
    legal = legal_commands(state)
    assert state["links"] == links
    assert legal
    for command in legal:
        apply(state, command)


def test_view_given_to_an_agent_hides_other_hands(tmp_path: Path):
    config = _config(tmp_path, games=1, max_steps=1)
    path = tmp_path / "config.json"
    path.write_text(json.dumps(config), encoding="utf-8")
    # one built-in agent is replaced by running through the public runner with heuristic only
    run_dir = run_config(path, tmp_path / "run")
    store = Store(run_dir)
    try:
        actions = store.actions()
    finally:
        store.close()
    assert actions
    view = actions[0]["view"]
    own = set(view["hand"])
    state = new_game(["heuristic#0", "heuristic#1", "heuristic#2", "heuristic#3"], seed=1)
    seat = actions[0]["seat"]
    hidden = []
    for other, player in state["players"].items():
        if other == seat:
            continue
        for card in player["hand"]:
            if card not in own:
                hidden.append(card)
    blob = json.dumps(view, ensure_ascii=False)
    assert hidden
    assert all(card not in blob for card in hidden)
    for other in view["others"].values():
        assert isinstance(other["hand"], int)


def test_step_log_shows_every_hand_while_the_trace_hides_them(tmp_path: Path):
    config = _config(tmp_path, games=1, max_steps=1)
    config["log_level"] = "warning"
    path = tmp_path / "config.json"
    path.write_text(json.dumps(config), encoding="utf-8")
    run_dir = run_config(path, tmp_path / "run")
    store = Store(run_dir)
    try:
        action = store.actions()[0]
    finally:
        store.close()
    state = new_game(["heuristic#0", "heuristic#1", "heuristic#2", "heuristic#3"], seed=1)
    seat = action["seat"]
    hidden = next(
        card
        for other, player in state["players"].items()
        if other != seat
        for card in player["hand"]
        if card not in action["view"]["hand"]
    )
    log = (run_dir / "steps.log").read_text(encoding="utf-8")
    assert "手牌（行动前）" in log
    assert log.count("开局市场") == 1
    assert "空 1 2 2 3 3 4 4 5 5 6 6 7 7；下一份 £1；卖空后 £8" in log
    assert "空 空 2 2 3 3 4 4 5 5；下一份 £2；卖空后 £6" in log
    assert log.split("第 1 步", 1)[0].count("空白") == 3
    assert log.split("第 1 步", 1)[0].count("任意货物") == 1
    assert "← 本步" in log
    assert "行动后：" in log
    assert "煤价 £" in log
    assert "铁价 £" in log
    assert card_name(hidden) in log
    assert hidden not in json.dumps(action, ensure_ascii=False)


def test_free_develop_names_the_removed_level():
    state = new_game(["甲", "乙", "丙", "丁"], seed=1)
    seat = "p0"
    text = format_step(
        0,
        state,
        seat,
        {
            "type": "sell",
            "card_type": "industry:cotton/manufactured_goods",
            "sales": [{"tile_id": "tile-1", "merchant_id": "格洛斯特/0", "bonus_industry": "manufactured_goods"}],
        },
        None,
    )
    assert "免费研发 箱 1 级" in text
    assert "棉花/箱" in text


def test_heuristic_prefers_sell_over_pass():
    agent = HeuristicAgent()
    chosen = agent.choose({}, [{"type": "pass", "card_type": "industry:coal"}, {"type": "sell", "card_type": "industry:coal", "sales": []}])
    assert chosen["type"] == "sell"


def test_board_agent_picks_the_coal_closer_to_a_merchant():
    from experiment.agents import BoardAgent

    agent = BoardAgent()
    view = {"era": "canal", "money": 17, "you": "p0", "tiles": [], "links": {}}
    near = {
        "type": "build",
        "card_type": "industry:coal",
        "location_id": "柯尔布鲁德尔",
        "industry": "coal",
        "slot": 2,
    }
    far = {
        "type": "build",
        "card_type": "industry:coal",
        "location_id": "达德利",
        "industry": "coal",
        "slot": 0,
    }
    assert agent.choose(view, [far, near]) == near
    assert agent.choose(view, [far, near]) == agent.choose(view, [near, far])


def test_board_agent_links_an_unconnected_coal_mine_instead_of_building_another():
    from birmingham.data import link_id
    from experiment.agents import BoardAgent

    agent = BoardAgent()
    view = {
        "era": "canal",
        "money": 17,
        "you": "p0",
        "tiles": [
            {
                "id": "tile-1",
                "owner": "p0",
                "location": "柯尔布鲁德尔",
                "industry": "coal",
                "flipped": False,
                "level": 1,
            }
        ],
        "links": {},
    }
    build = {
        "type": "build",
        "card_type": "industry:coal",
        "location_id": "达德利",
        "industry": "coal",
        "slot": 0,
    }
    link = {
        "type": "network",
        "card_type": "industry:coal",
        "links": [link_id("canal", "柯尔布鲁德尔", "舒兹伯利")],
    }
    assert agent.choose(view, [build, link])["type"] == "network"


def test_board_agent_sells_a_connected_mill_instead_of_building_coal():
    from experiment.agents import BoardAgent

    agent = BoardAgent()
    view = {
        "era": "canal",
        "money": 17,
        "you": "p0",
        "tiles": [
            {
                "id": "tile-1",
                "owner": "p0",
                "location": "伯明翰",
                "industry": "cotton",
                "flipped": False,
                "level": 1,
                "vp": 5,
                "income": 5,
            }
        ],
        "links": {},
        "merchants": [{"id": "牛津/0", "city": "牛津", "goods": "cotton", "bonus": "income", "amount": 2}],
    }
    build = {
        "type": "build",
        "card_type": "location:达德利",
        "location_id": "达德利",
        "industry": "coal",
        "slot": 0,
    }
    sell = {
        "type": "sell",
        "card_type": "location:伯明翰",
        "sales": [{"tile_id": "tile-1", "merchant_id": "牛津/0"}],
    }
    assert agent.choose(view, [build, sell])["type"] == "sell"


def test_random_agent_repeats_with_the_same_seed():
    legal = [{"type": "pass", "card_type": "a"}, {"type": "loan", "card_type": "b"}]
    assert RandomAgent(3).choose({}, legal) == RandomAgent(3).choose({}, legal)


def test_failed_game_does_not_drop_the_next_one(tmp_path: Path):
    path = tmp_path / "config.json"
    path.write_text(json.dumps(_config(tmp_path, games=2, max_steps=1)), encoding="utf-8")
    run_dir = run_config(path, tmp_path / "run")
    store = Store(run_dir)
    try:
        games = store.games()
    finally:
        store.close()
    assert [game["status"] for game in games] == ["failed", "failed"]
    assert all(game["error"].startswith("step_limit") for game in games)
    again = run_config(path, run_dir)
    assert again == run_dir
    store = Store(run_dir)
    try:
        games = store.games()
        actions = store.actions()
    finally:
        store.close()
    assert len(games) == 2
    assert len(actions) == 2
    report = write_report(run_dir).read_text(encoding="utf-8")
    assert "失败 2 局" in report


def test_illegal_choice_is_recorded(tmp_path: Path, monkeypatch):
    def boom(spec, game_index, seat_index):
        class Bad:
            def choose(self, view, legal):
                return {"type": "pass", "card_type": "missing"}

            def describe(self):
                return {"name": "bad", "version": "1"}

        return Bad()

    monkeypatch.setattr("experiment.runner.build_agent", boom)
    path = tmp_path / "config.json"
    path.write_text(json.dumps(_config(tmp_path, games=1, max_steps=5)), encoding="utf-8")
    run_dir = run_config(path, tmp_path / "run")
    store = Store(run_dir)
    try:
        game = store.games()[0]
        action = store.actions()[0]
    finally:
        store.close()
    assert game["status"] == "failed"
    assert action["error"] == "illegal"
    assert action["ok"] is False


def test_timeout_is_written_before_the_game_fails(tmp_path: Path, monkeypatch):
    def slow(spec, game_index, seat_index):
        class Slow:
            def choose(self, view, legal):
                time.sleep(0.2)
                return legal[0]

            def describe(self):
                return {"name": "slow", "version": "1"}

        return Slow()

    monkeypatch.setattr("experiment.runner.build_agent", slow)
    config = _config(tmp_path, games=1, max_steps=5)
    config["timeout_seconds"] = 0.05
    path = tmp_path / "config.json"
    path.write_text(json.dumps(config), encoding="utf-8")
    run_dir = run_config(path, tmp_path / "run")
    store = Store(run_dir)
    try:
        game = store.games()[0]
        action = store.actions()[0]
    finally:
        store.close()
    assert game["status"] == "failed"
    assert action["error"] == "timeout"
    assert "deck" not in action["view"] or isinstance(action["view"]["deck"], int)


def test_same_seed_records_the_same_choices(tmp_path: Path):
    path = tmp_path / "config.json"
    path.write_text(json.dumps(_config(tmp_path, games=1, max_steps=2)), encoding="utf-8")
    first = run_config(path, tmp_path / "one")
    second = run_config(path, tmp_path / "two")
    with Store(first) as left, Store(second) as right:
        assert [item["chosen"] for item in left.actions()] == [item["chosen"] for item in right.actions()]
        assert left.games()[0]["seed"] == right.games()[0]["seed"] == 1


def test_cycle_moves_the_first_agent_around_the_table():
    config = _config(Path("."), games=2, max_steps=1)
    assert _seating(config, 0)[0]["label"] == "heuristic#0"
    assert _seating(config, 1)[0]["label"] == "heuristic#1"
    config["seat_rotation"] = "fixed"
    assert _seating(config, 1)[0]["label"] == "heuristic#0"


def test_summary_files_match_the_database(tmp_path: Path):
    path = tmp_path / "config.json"
    path.write_text(json.dumps(_config(tmp_path, games=2, max_steps=1)), encoding="utf-8")
    run_dir = run_config(path, tmp_path / "run")
    write_report(run_dir)
    summary = json.loads((run_dir / "summary.json").read_text(encoding="utf-8"))
    store = Store(run_dir)
    try:
        games = store.games()
        saved = json.loads(store.get_meta("run"))
    finally:
        store.close()
    assert summary["failed_games"] == saved["failed_games"] == 2
    assert summary["experiment_id"]
    game_rows = (run_dir / "games.csv").read_text(encoding="utf-8").strip().splitlines()
    assert len(game_rows) == len(games) + 1
    assert games[0]["game_id"].endswith("-0000")
    assert games[1]["game_id"].endswith("-0001")


def test_environment_hides_other_seats_actions():
    env = BirminghamEnv(["甲", "乙", "丙", "丁"], seed=1)
    current = env.current()
    other = next(seat for seat in env.seats() if seat != current)
    assert env.legal_actions(current)
    assert env.legal_actions(other) == []
    view = env.view(current)
    for info in view["others"].values():
        assert isinstance(info["hand"], int)


def test_controller_state_is_separate_from_the_agent_view(tmp_path: Path):
    path = tmp_path / "config.json"
    path.write_text(json.dumps(_config(tmp_path, games=1, max_steps=1)), encoding="utf-8")
    run_dir = run_config(path, tmp_path / "run")
    store = Store(run_dir)
    try:
        game_id = store.games()[0]["game_id"]
        view = store.actions()[0]["view"]
    finally:
        store.close()
    saved = json.loads((run_dir / "controller" / f"{game_id}.json").read_text(encoding="utf-8"))
    assert isinstance(saved["deck"], list)
    assert isinstance(view["deck"], int)


def test_two_games_can_run_with_a_small_pool(tmp_path: Path):
    config = _config(tmp_path, games=2, max_steps=1)
    config["concurrency"] = 2
    path = tmp_path / "config.json"
    path.write_text(json.dumps(config), encoding="utf-8")
    run_dir = run_config(path, tmp_path / "run")
    store = Store(run_dir)
    try:
        statuses = [game["status"] for game in store.games()]
    finally:
        store.close()
    assert statuses == ["failed", "failed"]


def test_compare_places_two_runs_side_by_side(tmp_path: Path):
    left = _config(tmp_path, games=1, max_steps=1)
    left["name"] = "left"
    right = _config(tmp_path, games=1, max_steps=1)
    right["name"] = "right"
    left_path = tmp_path / "left.json"
    right_path = tmp_path / "right.json"
    left_path.write_text(json.dumps(left), encoding="utf-8")
    right_path.write_text(json.dumps(right), encoding="utf-8")
    left_dir = run_config(left_path, tmp_path / "left")
    right_dir = run_config(right_path, tmp_path / "right")
    text = compare_runs([left_dir, right_dir])
    assert "left" in text and "right" in text


def test_output_directory_can_come_from_the_config(tmp_path: Path, monkeypatch):
    config = _config(tmp_path, games=1, max_steps=1)
    config["output"] = str(tmp_path / "from-config")
    path = tmp_path / "config.json"
    path.write_text(json.dumps(config), encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    run_dir = run_config(path, None)
    assert run_dir == tmp_path / "from-config"
    assert (run_dir / "meta.sqlite").exists()


def test_load_config_rejects_parallel_mode(tmp_path: Path):
    config = _config(tmp_path, games=1, max_steps=1)
    config["concurrency"] = 8
    path = tmp_path / "config.json"
    path.write_text(json.dumps(config), encoding="utf-8")
    with pytest.raises(ValueError):
        load_config(path)


def _config(tmp_path: Path, games: int, max_steps: int) -> dict:
    del tmp_path
    return {
        "name": "test",
        "game": "birmingham",
        "games": games,
        "seed": 1,
        "seat_rotation": "cycle",
        "concurrency": 1,
        "max_steps": max_steps,
        "agents": [
            {"name": "heuristic"},
            {"name": "heuristic"},
            {"name": "heuristic"},
            {"name": "heuristic"},
        ],
    }
