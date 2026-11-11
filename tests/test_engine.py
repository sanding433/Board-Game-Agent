import json

import pytest

from birmingham.cli import format_market, repl
from birmingham.command import Illegal, parse_command
from birmingham.data import LINKS, deck_4p, income_level, link_id
from birmingham.engine import apply, current_seat, new_game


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


def test_loan_pays_thirty_and_drops_three_income_levels():
    state = new_game(["甲", "乙", "丙", "丁"], seed=2)
    seat = current_seat(state)
    card = state["players"][seat]["hand"][0]
    nxt = apply(state, {"type": "loan", "card_type": card})
    player = nxt["players"][seat]
    assert player["money"] == 47
    assert income_level(player["income_space"]) == -3
    assert card not in player["hand"]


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
    assert "什鲁斯伯里/0" in text
    assert "格洛斯特/0" in text
    assert "格洛斯特/1" in text
