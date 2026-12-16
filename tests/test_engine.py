import json

import pytest

from birmingham.cli import format_market, repl
from birmingham.command import Illegal, parse_command
from birmingham.data import LINKS, deck_4p, income_level, income_place, link_id
from birmingham.engine import _candidate_slots, _score_era, apply, current_seat, new_game


def test_deck_has_64_cards():
    assert len(deck_4p()) == 64


def test_link_id_uses_chinese_names_in_code_order():
    assert link_id("rail", "达德利", "伯明翰") == "rail:伯明翰--达德利"
    assert "rail:伯明翰--达德利" in LINKS
    assert "canal:伍尔弗汉普顿--达德利" in LINKS


def test_parse_uses_card_type_not_card_id():
    command = parse_command(
        {
            "type": "build",
            "card_type": "location:伯明翰",
            "location_id": "伯明翰",
            "industry": "cotton",
            "slot": 0,
        }
    )
    assert command["card_type"] == "location:伯明翰"
    assert command["slot"] == 0


def test_parse_rejects_a_card_number():
    with pytest.raises(Illegal):
        parse_command({"type": "pass", "card_type": "card-1"})


def test_parse_rejects_seat():
    with pytest.raises(Illegal):
        parse_command({"seat": "p0", "type": "pass", "card_type": "location:德比"})


def test_income_track_reports_the_cell_inside_the_level():
    assert income_place(10) == (0, 1, 1)
    assert income_place(9) == (-1, 1, 1)
    assert income_place(11) == (1, 1, 2)
    assert income_place(12) == (1, 2, 2)
    assert income_place(31) == (11, 1, 3)


def test_new_game_deals_four_players():
    state = new_game(["甲", "乙", "丙", "丁"], seed=1)
    assert len(state["deck"]) == 28
    for seat in ("p0", "p1", "p2", "p3"):
        assert len(state["players"][seat]["hand"]) == 8
        assert state["players"][seat]["money"] == 17
        assert income_level(state["players"][seat]["income_space"]) == 0
    assert state["era"] == "canal"
    assert state["actions_left"] == 1
    assert len(state["merchants"]) == 9
    goods = [space["goods"] for space in state["merchants"]]
    assert goods.count("blank") == 3
    assert goods.count("any") == 1
    assert goods.count("cotton") == 2
    assert goods.count("manufactured_goods") == 2
    assert goods.count("pottery") == 1
    assert sum(space["beer"] == 0 for space in state["merchants"]) == 3


def test_loan_pays_thirty_and_drops_three_income_levels():
    state = new_game(["甲", "乙", "丙", "丁"], seed=2)
    seat = current_seat(state)
    card = state["players"][seat]["hand"][0]
    nxt = apply(state, {"type": "loan", "card_type": card})
    player = nxt["players"][seat]
    assert player["money"] == 47
    assert income_level(player["income_space"]) == -3
    assert card not in player["hand"]


def test_affordable_negative_income_is_deducted_at_round_end():
    state = new_game(["甲", "乙", "丙", "丁"], seed=1)
    seat = current_seat(state)
    others = [item for item in ("p0", "p1", "p2", "p3") if item != seat]
    state["turn_order"] = others + [seat]
    state["turn_index"] = 3
    state["round"] = 2
    state["actions_left"] = 1
    player = state["players"][seat]
    player["income_space"] = 9
    player["money"] = 10
    state["players"][others[0]]["income_space"] = 16
    state["players"][others[0]]["money"] = 0
    card = player["hand"][0]
    nxt = apply(state, {"type": "pass", "card_type": card})
    assert nxt["round"] == 3
    assert nxt["players"][seat]["money"] == 9
    assert nxt["players"][others[0]]["money"] == 3


def test_player_chooses_which_industry_covers_unpaid_income():
    state = new_game(["甲", "乙", "丙", "丁"], seed=1)
    seat = current_seat(state)
    others = [item for item in ("p0", "p1", "p2", "p3") if item != seat]
    state["turn_order"] = others + [seat]
    state["turn_index"] = 3
    state["round"] = 2
    state["actions_left"] = 1
    player = state["players"][seat]
    player["income_space"] = 9
    player["money"] = 0
    state["tiles"] = {
        "tile-1": _tile("tile-1", seat, 5),
        "tile-2": _tile("tile-2", seat, 8),
    }
    card = player["hand"][0]
    owed = apply(state, {"type": "pass", "card_type": card})
    assert owed["round"] == 2
    assert owed["debtors"] == [seat]
    with pytest.raises(Illegal):
        apply(owed, {"type": "liquidate", "tile_ids": ["tile-9"]})
    nxt = apply(owed, {"type": "liquidate", "tile_ids": ["tile-2"]})
    assert "tile-2" not in nxt["tiles"]
    assert "tile-1" in nxt["tiles"]
    assert nxt["players"][seat]["money"] == 3
    assert nxt["round"] == 3
    assert nxt["debtors"] == []


def test_canal_player_cannot_overbuild_an_opponent_in_their_own_city():
    state = new_game(["甲", "乙", "丙", "丁"], seed=1)
    state["players"]["p0"]["mat"]["iron"].pop(0)
    state["iron_market"] = [False] * len(state["iron_market"])
    state["tiles"] = {
        "tile-9": _tile("tile-9", "p1", 5, industry="iron", level=1, location="伯明翰", slot=2),
        "tile-8": _tile("tile-8", "p0", 12, industry="cotton", level=1, location="伯明翰", slot=0),
    }
    assert 2 not in _candidate_slots(state, state["players"]["p0"], "伯明翰", "iron")
    del state["tiles"]["tile-8"]
    assert 2 in _candidate_slots(state, state["players"]["p0"], "伯明翰", "iron")
    state["tiles"]["tile-9"]["owner"] = "p0"
    state["tiles"]["tile-8"] = _tile("tile-8", "p0", 12, industry="cotton", level=1, location="伯明翰", slot=0)
    assert 2 in _candidate_slots(state, state["players"]["p0"], "伯明翰", "iron")


def _tile(tile_id, owner, cost, industry="coal", level=1, location="达德利", slot=0):
    return {
        "id": tile_id,
        "owner": owner,
        "industry": industry,
        "level": level,
        "location": location,
        "slot": slot,
        "cubes": 0,
        "flipped": True,
        "vp": 1,
        "income": 1,
        "link": 1,
        "cost": cost,
    }


def test_a_player_cannot_keep_more_than_14_links_on_the_board():
    state = new_game(["甲", "乙", "丙", "丁"], seed=1)
    seat = current_seat(state)
    owned, extra = _connected_canals(14)
    state["links"] = {link: seat for link in owned}
    card = state["players"][seat]["hand"][0]
    command = {"type": "network", "card_type": card, "links": [extra]}
    with pytest.raises(Illegal, match="14"):
        apply(state, command)
    del state["links"][owned[-1]]
    nxt = apply(state, command)
    assert sum(1 for owner in nxt["links"].values() if owner == seat) == 14


def _connected_canals(count: int) -> tuple[list[str], str]:
    canals = [link for link, info in LINKS.items() if info["era"] == "canal"]
    start = next(link for link in canals if "伯明翰" in link)
    chosen = [start]
    while len(chosen) < count:
        places = set()
        for link in chosen:
            places.add(LINKS[link]["a"])
            places.add(LINKS[link]["b"])
        nxt = next(
            link
            for link in canals
            if link not in chosen and (LINKS[link]["a"] in places or LINKS[link]["b"] in places)
        )
        chosen.append(nxt)
    places = set()
    for link in chosen:
        places.add(LINKS[link]["a"])
        places.add(LINKS[link]["b"])
    extra = next(
        link
        for link in canals
        if link not in chosen and (LINKS[link]["a"] in places or LINKS[link]["b"] in places)
    )
    return chosen, extra


def test_loan_cannot_drop_below_minus_ten():
    state = new_game(["甲", "乙", "丙", "丁"], seed=2)
    seat = current_seat(state)
    state["players"][seat]["income_space"] = 2
    card = state["players"][seat]["hand"][0]
    with pytest.raises(Illegal):
        apply(state, {"type": "loan", "card_type": card})


def test_log_records_who_acted():
    state = new_game(["甲", "乙", "丙", "丁"], seed=2)
    seat = current_seat(state)
    card = state["players"][seat]["hand"][0]
    nxt = apply(state, {"type": "pass", "card_type": card})
    assert nxt["log"][-1]["seat"] == seat
    assert nxt["log"][-1]["action"] == {"type": "pass", "card_type": card}


def test_build_coal_with_an_industry_card_on_an_empty_board():
    state = new_game(["甲", "乙", "丙", "丁"], seed=3)
    seat = current_seat(state)
    state["players"][seat]["hand"][0] = "industry:coal"
    nxt = apply(
        state,
        {
            "type": "build",
            "card_type": "industry:coal",
            "location_id": "达德利",
            "industry": "coal",
            "slot": 0,
        },
    )
    tile = next(iter(nxt["tiles"].values()))
    assert tile["industry"] == "coal"
    assert tile["level"] == 1
    assert tile["cubes"] == 2
    assert nxt["players"][seat]["money"] == 12
    assert nxt["players"][seat]["spent"] == 5


def test_location_card_cannot_build_in_another_city():
    state = new_game(["甲", "乙", "丙", "丁"], seed=3)
    seat = current_seat(state)
    state["players"][seat]["hand"][0] = "location:伯明翰"
    with pytest.raises(Illegal):
        apply(
            state,
            {
                "type": "build",
                "card_type": "location:伯明翰",
                "location_id": "达德利",
                "industry": "coal",
                "slot": 0,
            },
        )


def test_first_canal_does_not_ask_for_coal():
    state = new_game(["甲", "乙", "丙", "丁"], seed=4)
    seat = current_seat(state)
    card = state["players"][seat]["hand"][0]
    nxt = apply(
        state,
        {"type": "network", "card_type": card, "links": ["canal:伯明翰--达德利"]},
    )
    assert nxt["links"]["canal:伯明翰--达德利"] == seat
    assert nxt["players"][seat]["money"] == 14


def test_iron_without_coal_or_a_merchant_is_illegal():
    state = new_game(["甲", "乙", "丙", "丁"], seed=4)
    seat = current_seat(state)
    state["players"][seat]["hand"][0] = "industry:iron"
    with pytest.raises(Illegal):
        apply(
            state,
            {
                "type": "build",
                "card_type": "industry:iron",
                "location_id": "德比",
                "industry": "iron",
                "slot": 2,
            },
        )


def test_scout_exchanges_three_cards_for_both_wilds():
    state = new_game(["甲", "乙", "丙", "丁"], seed=5)
    seat = current_seat(state)
    cards = state["players"][seat]["hand"][:3]
    nxt = apply(state, {"type": "scout", "card_types": cards})
    hand = nxt["players"][seat]["hand"]
    assert "wild-location" in hand
    assert "wild-industry" in hand
    assert nxt["wild_location"] == 3
    assert nxt["wild_industry"] == 3


def test_develop_buys_the_only_iron_from_the_market():
    state = new_game(["甲", "乙", "丙", "丁"], seed=5)
    seat = current_seat(state)
    card = state["players"][seat]["hand"][0]
    nxt = apply(state, {"type": "develop", "card_type": card, "industries": ["coal"]})
    assert nxt["players"][seat]["mat"]["coal"][0]["level"] == 2
    assert nxt["players"][seat]["money"] == 15


def test_canal_brewery_holds_one_beer_and_rail_brewery_holds_two():
    state = new_game(["甲", "乙", "丙", "丁"], seed=6)
    seat = current_seat(state)
    state["players"][seat]["hand"][0] = "industry:brewery"
    canal = apply(
        state,
        {
            "type": "build",
            "card_type": "industry:brewery",
            "location_id": "坎诺克农场",
            "industry": "brewery",
            "slot": 0,
        },
    )
    canal_tile = next(iter(canal["tiles"].values()))
    assert canal_tile["level"] == 1
    assert canal_tile["cubes"] == 1

    state["era"] = "rail"
    state["players"][seat]["mat"]["brewery"] = state["players"][seat]["mat"]["brewery"][2:]
    rail = apply(
        state,
        {
            "type": "build",
            "card_type": "industry:brewery",
            "location_id": "坎诺克农场",
            "industry": "brewery",
            "slot": 0,
        },
    )
    rail_tile = next(iter(rail["tiles"].values()))
    assert rail_tile["level"] == 2
    assert rail_tile["cubes"] == 2


def test_link_scores_flipped_industries_only():
    state = new_game(["甲", "乙", "丙", "丁"], seed=7)
    state["links"] = {link_id("canal", "伯明翰", "伍斯特"): "p0"}
    state["tiles"] = {
        "flipped": {
            "owner": "p1",
            "location": "伍斯特",
            "flipped": True,
            "link": 2,
            "vp": 5,
        },
        "face-down": {
            "owner": "p0",
            "location": "伯明翰",
            "flipped": False,
            "link": 2,
            "vp": 4,
        },
    }
    _score_era(state)
    assert state["players"]["p0"]["vp"] == 2
    assert state["players"]["p1"]["vp"] == 5
    assert state["links"] == {}


def test_repl_accepts_a_typed_json_line(tmp_path):
    state = new_game(["甲", "乙", "丙", "丁"], seed=5)
    seat = current_seat(state)
    card = state["players"][seat]["hand"][0]
    lines = iter(
        [
            "",
            json.dumps({"type": "pass", "card_type": card}, ensure_ascii=False),
            "",
            "quit",
        ]
    )
    nxt = repl(state, tmp_path / "game.json", read=lambda _prompt="": next(lines))
    assert card not in nxt["players"][seat]["hand"]
    assert current_seat(nxt) != seat


def test_market_lists_prices_and_merchants():
    text = format_market(new_game(["甲", "乙", "丙", "丁"], seed=1))
    assert "煤市场" in text
    assert "£8" in text
    assert "铁市场" in text
    assert "£6" in text
    assert "舒兹伯利/0" in text
    assert "格洛斯特/0" in text
    assert "格洛斯特/1" in text
