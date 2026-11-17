"""Authoritative 4-player Brass: Birmingham state."""

from __future__ import annotations

import copy
import random
from collections import deque

from birmingham.command import DUAL, Illegal, parse_command
from birmingham.data import (
    CANAL_COST,
    CITIES,
    COAL_EMPTY,
    COAL_PRICES,
    FARMS,
    HAND_SIZE,
    INDUSTRIES,
    IRON_EMPTY,
    IRON_PRICES,
    LINKS,
    LINK_LIMIT,
    LOAN_MONEY,
    MERCHANT_CITIES,
    MERCHANT_TILES_4P,
    RAIL_COST,
    RAIL_DOUBLE_COST,
    RESOURCE,
    SELLABLE,
    SLOTS,
    START_INCOME_SPACE,
    START_MONEY,
    WILD_COUNT,
    deck_4p,
    fresh_mat,
    income_level,
    income_space_for_level,
    merchant_id,
)


def new_game(names: list[str], seed: int = 1) -> dict:
    if len(names) != 4:
        raise Illegal("这一版固定 4 名玩家")
    rng = random.Random(seed)
    deck = deck_4p()
    rng.shuffle(deck)
    goods = MERCHANT_TILES_4P[:]
    rng.shuffle(goods)
    merchants = []
    for city, info in MERCHANT_CITIES.items():
        for index in range(info["spaces"]):
            kind = goods.pop()
            merchants.append(
                {
                    "id": merchant_id(city, index),
                    "city": city,
                    "goods": kind,
                    "beer": 0 if kind == "blank" else 1,
                    "bonus": info["bonus"],
                    "amount": info["amount"],
                }
            )
    order = ["p0", "p1", "p2", "p3"]
    rng.shuffle(order)
    players = {}
    for index, name in enumerate(names):
        seat = f"p{index}"
        hand = [deck.pop() for _ in range(HAND_SIZE)]
        bottom = deck.pop()
        players[seat] = {
            "name": name,
            "money": START_MONEY,
            "spent": 0,
            "vp": 0,
            "income_space": START_INCOME_SPACE,
            "hand": hand,
            "discard": [],
            "discard_bottom": bottom,
            "mat": fresh_mat(),
        }
    return {
        "seed": seed,
        "era": "canal",
        "round": 1,
        "actions_left": 1,
        "turn_order": order,
        "turn_index": 0,
        "over": False,
        "winners": [],
        "next_tile": 1,
        "players": players,
        "tiles": {},
        "links": {},
        "coal_market": [False] + [True] * (len(COAL_PRICES) - 1),
        "iron_market": [False, False] + [True] * (len(IRON_PRICES) - 2),
        "merchants": merchants,
        "wild_location": WILD_COUNT,
        "wild_industry": WILD_COUNT,
        "deck": deck,
        "debtors": [],
        "log": [],
    }


def current_seat(state: dict) -> str:
    if state.get("debtors"):
        return state["debtors"][0]
    return state["turn_order"][state["turn_index"]]


def apply(state: dict, command: dict) -> dict:
    action = parse_command(command)
    if state["over"]:
        raise Illegal("这局已经结束")
    seat = current_seat(state)
    nxt = copy.deepcopy(state)
    _play(nxt, seat, action)
    nxt["log"].append({"seat": seat, "action": action})
    return nxt


def player_view(state: dict, seat: str) -> dict:
    you = state["players"][seat]
    return {
        "you": seat,
        "name": you["name"],
        "era": state["era"],
        "round": state["round"],
        "actions_left": state["actions_left"] if seat == current_seat(state) else 0,
        "current": current_seat(state),
        "over": state["over"],
        "winners": list(state["winners"]),
        "hand": list(you["hand"]),
        "money": you["money"],
        "vp": you["vp"],
        "income": income_level(you["income_space"]),
        "mat": {industry: [tile["level"] for tile in tiles] for industry, tiles in you["mat"].items()},
        "others": {
            other: {
                "name": player["name"],
                "hand": len(player["hand"]),
                "money": player["money"],
                "vp": player["vp"],
                "income": income_level(player["income_space"]),
                "spent": player["spent"],
            }
            for other, player in state["players"].items()
            if other != seat
        },
        "tiles": list(state["tiles"].values()),
        "links": dict(state["links"]),
        "coal_market": list(state["coal_market"]),
        "iron_market": list(state["iron_market"]),
        "merchants": list(state["merchants"]),
        "deck": len(state["deck"]),
        "wild_location": state["wild_location"],
        "wild_industry": state["wild_industry"],
        "debtors": list(state.get("debtors") or []),
    }


def _play(state: dict, seat: str, action: dict) -> None:
    player = state["players"][seat]
    kind = action["type"]
    if state.get("debtors"):
        if kind != "liquidate":
            raise Illegal("先拆产业抵负收入")
        _liquidate(state, seat, action["tile_ids"])
        return
    if kind == "liquidate":
        raise Illegal("现在不用拆产业")
    if kind == "build":
        _build(state, player, action)
    elif kind == "network":
        _network(state, player, action)
    elif kind == "develop":
        _develop(state, player, action)
    elif kind == "sell":
        _sell(state, player, action)
    elif kind == "loan":
        _discard(state, player, action["card_type"])
        level = income_level(player["income_space"])
        if level - 3 < -10:
            raise Illegal("贷款会把收入降到 -10 以下")
        player["income_space"] = income_space_for_level(level - 3)
        player["money"] += LOAN_MONEY
    elif kind == "scout":
        _scout(state, player, action["card_types"])
    elif kind == "pass":
        _discard(state, player, action["card_type"])
    else:
        raise Illegal("没有这种行动")
    _after_action(state)


def _discard(state: dict, player: dict, card: str) -> None:
    try:
        player["hand"].remove(card)
    except ValueError:
        raise Illegal("手牌里没有这张牌") from None
    if card == "wild-location":
        state["wild_location"] += 1
    elif card == "wild-industry":
        state["wild_industry"] += 1
    else:
        player["discard"].append(card)


def _spend(player: dict, amount: int) -> None:
    if amount < 0:
        raise Illegal("费用不对")
    if player["money"] < amount:
        raise Illegal("钱不够")
    player["money"] -= amount
    player["spent"] += amount


def _locations() -> list[str]:
    return list(SLOTS) + list(MERCHANT_CITIES)


def _graph(state: dict) -> dict[str, set[str]]:
    graph = {name: set() for name in _locations()}
    for link in state["links"]:
        info = LINKS[link]
        graph[info["a"]].add(info["b"])
        graph[info["b"]].add(info["a"])
        if info["farm"]:
            graph[info["a"]].add(info["farm"])
            graph[info["farm"]].add(info["a"])
            graph[info["b"]].add(info["farm"])
            graph[info["farm"]].add(info["b"])
    return graph


def _distances(state: dict, origins: set[str]) -> dict[str, int]:
    dist = {origin: 0 for origin in origins}
    queue = deque(origins)
    graph = _graph(state)
    while queue:
        current = queue.popleft()
        for nxt in graph[current]:
            if nxt not in dist:
                dist[nxt] = dist[current] + 1
                queue.append(nxt)
    return dist


def _connected(state: dict, origins: set[str], location: str) -> bool:
    return location in _distances(state, origins)


def _merchant_connected(state: dict, origins: set[str]) -> bool:
    dist = _distances(state, origins)
    return any(city in dist for city in MERCHANT_CITIES)


def _player_network(state: dict, player: dict) -> set[str]:
    seat = _seat_of(state, player)
    locs = set()
    for tile in state["tiles"].values():
        if tile["owner"] == seat:
            locs.add(tile["location"])
    for link, owner in state["links"].items():
        if owner != seat:
            continue
        info = LINKS[link]
        locs.add(info["a"])
        locs.add(info["b"])
        if info["farm"]:
            locs.add(info["farm"])
    return locs


def _has_presence(state: dict, player: dict) -> bool:
    seat = _seat_of(state, player)
    if any(tile["owner"] == seat for tile in state["tiles"].values()):
        return True
    return any(owner == seat for owner in state["links"].values())


def _seat_of(state: dict, player: dict) -> str:
    for seat, body in state["players"].items():
        if body is player:
            return seat
    raise Illegal("找不到玩家")


def _link_touches(link: str, location: str) -> bool:
    info = LINKS[link]
    return location in {info["a"], info["b"], info["farm"]}


def _flip(state: dict, tile: dict) -> None:
    if tile["flipped"]:
        return
    tile["flipped"] = True
    owner = state["players"][tile["owner"]]
    owner["income_space"] = min(99, owner["income_space"] + tile["income"])


def _buy(state: dict, player: dict, market: str) -> None:
    prices = COAL_PRICES if market == "coal" else IRON_PRICES
    empty = COAL_EMPTY if market == "coal" else IRON_EMPTY
    spaces = state[f"{market}_market"]
    for index, filled in enumerate(spaces):
        if filled:
            spaces[index] = False
            _spend(player, prices[index])
            return
    _spend(player, empty)


def _sell_cube(state: dict, player: dict, market: str) -> bool:
    prices = COAL_PRICES if market == "coal" else IRON_PRICES
    spaces = state[f"{market}_market"]
    for index in range(len(spaces) - 1, -1, -1):
        if not spaces[index]:
            spaces[index] = True
            player["money"] += prices[index]
            return True
    return False


def _iron_tiles(state: dict) -> list[dict]:
    return [
        tile
        for tile in state["tiles"].values()
        if tile["industry"] == "iron" and not tile["flipped"] and tile["cubes"] > 0
    ]


def _consume_iron(state: dict, player: dict, count: int, specified: list[str] | None) -> None:
    if count == 0:
        if specified:
            raise Illegal("这次不用铁")
        return
    tiles = _iron_tiles(state)
    total = sum(tile["cubes"] for tile in tiles)
    from_board = min(count, total)
    choose = len(tiles) > 1 and from_board < total
    if choose:
        if specified is None or len(specified) != from_board:
            raise Illegal("需要指明铁的来源")
        sequence = specified
    else:
        if specified:
            raise Illegal("铁的来源是确定的")
        sequence = []
        if from_board:
            if len(tiles) == 1:
                sequence = [tiles[0]["id"]] * from_board
            else:
                for tile in sorted(tiles, key=lambda item: item["id"]):
                    sequence.extend([tile["id"]] * tile["cubes"])
    for tile_id in sequence:
        tile = state["tiles"].get(tile_id)
        if tile is None or tile["industry"] != "iron" or tile["flipped"] or tile["cubes"] <= 0:
            raise Illegal("这块铁厂没有铁")
        tile["cubes"] -= 1
        if tile["cubes"] == 0:
            _flip(state, tile)
    for _ in range(count - from_board):
        _buy(state, player, "iron")


def _closest_mines(state: dict, origins: set[str]) -> list[str]:
    dist = _distances(state, origins)
    found: list[tuple[int, str]] = []
    for tile in state["tiles"].values():
        if tile["industry"] != "coal" or tile["flipped"] or tile["cubes"] <= 0:
            continue
        if tile["location"] not in dist:
            continue
        found.append((dist[tile["location"]], tile["id"]))
    if not found:
        return []
    best = min(item[0] for item in found)
    return [tile_id for distance, tile_id in found if distance == best]


def _consume_coal(state: dict, player: dict, origins: set[str], count: int, ties: dict[int, str]) -> None:
    if count == 0:
        if ties:
            raise Illegal("这次不用煤")
        return
    for index in range(count):
        mines = _closest_mines(state, origins)
        if not mines:
            if index in ties:
                raise Illegal("这里没有煤矿可以选择")
            if not _merchant_connected(state, origins):
                raise Illegal("没有煤")
            _buy(state, player, "coal")
            continue
        if len(mines) == 1:
            if index in ties:
                raise Illegal("这份煤没有并列")
            chosen = mines[0]
        else:
            if index not in ties:
                raise Illegal("这份煤有并列的煤矿")
            if ties[index] not in mines:
                raise Illegal("选中的不是并列最近的煤矿")
            chosen = ties[index]
        tile = state["tiles"][chosen]
        tile["cubes"] -= 1
        if tile["cubes"] == 0:
            _flip(state, tile)


def _beer_options(state: dict, seat: str, where: set[str], merchant: str | None) -> list[tuple[str, str]]:
    options = []
    for tile in state["tiles"].values():
        if tile["industry"] != "brewery" or tile["flipped"] or tile["cubes"] <= 0:
            continue
        own = tile["owner"] == seat
        if own or _connected(state, where, tile["location"]):
            options.append(("brewery", tile["id"]))
    if merchant:
        space = _merchant(state, merchant)
        if space["beer"] > 0:
            options.append(("merchant", merchant))
    return options


def _enumerate_beer(state: dict, seat: str, where: set[str], count: int, merchant: str | None) -> list[list[tuple[str, str]]]:
    found: list[list[tuple[str, str]]] = []

    def walk(prefix: list[tuple[str, str]], tiles: dict[str, int], beer: int) -> None:
        if len(prefix) == count:
            found.append(list(prefix))
            return
        for kind, ident in _beer_options_from(tiles, beer, seat, state, where, merchant):
            nxt_tiles = dict(tiles)
            nxt_beer = beer
            if kind == "brewery":
                nxt_tiles[ident] -= 1
            else:
                nxt_beer -= 1
            prefix.append((kind, ident))
            walk(prefix, nxt_tiles, nxt_beer)
            prefix.pop()

    cubes = {
        tile["id"]: tile["cubes"]
        for tile in state["tiles"].values()
        if tile["industry"] == "brewery" and not tile["flipped"]
    }
    start_beer = _merchant(state, merchant)["beer"] if merchant else 0
    walk([], cubes, start_beer)
    return found


def _beer_options_from(tiles, beer, seat, state, where, merchant):
    options = []
    for tile_id, cubes in tiles.items():
        if cubes <= 0:
            continue
        tile = state["tiles"][tile_id]
        if tile["owner"] == seat or _connected(state, where, tile["location"]):
            options.append(("brewery", tile_id))
    if merchant and beer > 0:
        options.append(("merchant", merchant))
    return options


def _apply_beer(state: dict, sequence: list[tuple[str, str]]) -> bool:
    used_merchant = False
    for kind, ident in sequence:
        if kind == "brewery":
            tile = state["tiles"][ident]
            tile["cubes"] -= 1
            if tile["cubes"] == 0:
                _flip(state, tile)
        else:
            space = _merchant(state, ident)
            space["beer"] -= 1
            used_merchant = True
    return used_merchant


def _beer_sequence(action_beer: list[dict] | None, merchant: str | None) -> list[tuple[str, str]] | None:
    if action_beer is None:
        return None
    sequence = []
    for item in action_beer:
        if item["kind"] == "merchant":
            if merchant is None:
                raise Illegal("这里不能喝商人啤酒")
            sequence.append(("merchant", merchant))
        else:
            sequence.append(("brewery", item["tile_id"]))
    return sequence


def _resolve_beer(state: dict, player: dict, where: set[str], count: int, merchant: str | None, given: list[dict] | None) -> bool:
    if count == 0:
        if given:
            raise Illegal("这次不用啤酒")
        return False
    options = _enumerate_beer(state, _seat_of(state, player), where, count, merchant)
    if not options:
        raise Illegal("没有啤酒")
    wanted = _beer_sequence(given, merchant)
    if len(options) == 1:
        if wanted is not None:
            raise Illegal("啤酒的来源是确定的")
        return _apply_beer(state, options[0])
    if wanted not in options:
        raise Illegal("需要指明啤酒的来源")
    return _apply_beer(state, wanted)


def _merchant(state: dict, ident: str) -> dict:
    for space in state["merchants"]:
        if space["id"] == ident:
            return space
    raise Illegal("没有这个商人")


def _card_builds(card: str, location: str, industry: str) -> bool:
    if card == "wild-location":
        return location in CITIES
    if card == "wild-industry":
        return True
    if card.startswith("location:"):
        return card.split(":", 1)[1] == location
    if card == DUAL:
        return industry in {"cotton", "manufactured_goods"}
    if card.startswith("industry:"):
        return card.split(":", 1)[1] == industry
    return False


def _needs_network(card: str) -> bool:
    return card == "wild-industry" or card.startswith("industry:")


def _candidate_slots(state: dict, player: dict, location: str, industry: str) -> list[int]:
    seat = _seat_of(state, player)
    icons = SLOTS[location]
    pure = [index for index, slot in enumerate(icons) if slot == (industry,)]
    mixed = [index for index, slot in enumerate(icons) if industry in slot and slot != (industry,)]
    own_here = [tile for tile in state["tiles"].values() if tile["owner"] == seat and tile["location"] == location]

    def open_slot(index: int) -> bool:
        occupied = _tile_at(state, location, index)
        if occupied is not None:
            return False
        if state["era"] == "canal" and own_here:
            return False
        return True

    empty_pure = [index for index in pure if open_slot(index)]
    empty_mixed = [index for index in mixed if open_slot(index)]
    if empty_pure:
        return empty_pure
    if empty_mixed:
        return empty_mixed
    return _overbuild_slots(state, player, location, industry)


def _tile_at(state: dict, location: str, index: int) -> dict | None:
    for tile in state["tiles"].values():
        if tile["location"] == location and tile["slot"] == index:
            return tile
    return None


def _overbuild_slots(state: dict, player: dict, location: str, industry: str) -> list[int]:
    seat = _seat_of(state, player)
    spec = _next_tile(player, industry)
    found = []
    for index, icons in enumerate(SLOTS[location]):
        if industry not in icons:
            continue
        tile = _tile_at(state, location, index)
        if tile is None or tile["industry"] != industry or tile["level"] >= spec["level"]:
            continue
        if tile["owner"] == seat:
            found.append(index)
            continue
        if state["era"] == "canal" and any(
            item["owner"] == seat and item["location"] == location for item in state["tiles"].values()
        ):
            continue
        if industry not in {"coal", "iron"}:
            continue
        if _resource_anywhere(state, industry):
            continue
        found.append(index)
    return found


def _next_tile(player: dict, industry: str) -> dict:
    mat = player["mat"][industry]
    if not mat:
        raise Illegal("这种产业已经没有板块")
    spec = mat[0]
    return spec


def _resource_anywhere(state: dict, industry: str) -> bool:
    if any(tile["industry"] == industry and tile["cubes"] > 0 for tile in state["tiles"].values()):
        return True
    market = state["coal_market"] if industry == "coal" else state["iron_market"]
    return any(market)


def _build(state: dict, player: dict, action: dict) -> None:
    card = action["card_type"]
    location = action["location_id"]
    industry = action["industry"]
    if location in FARMS and industry != "brewery":
        raise Illegal("农场只能建造啤酒厂")
    if not _card_builds(card, location, industry):
        raise Illegal("这张牌不能这样建造")
    if _needs_network(card) and _has_presence(state, player) and location not in _player_network(state, player):
        raise Illegal("这个地点不在你的网络里")
    index = action["slot"]
    if index not in _candidate_slots(state, player, location, industry):
        raise Illegal("不能放在这个产业格")
    spec = _next_tile(player, industry)
    era = state["era"]
    if era == "canal" and not spec["canal"]:
        raise Illegal("运河时代不能建造这块板块")
    if era == "rail" and not spec["rail"]:
        raise Illegal("铁路时代不能建造这块板块")
    _discard(state, player, card)
    _spend(player, spec["cost"])
    coal_ties = {item["cube"]: item["tile_id"] for item in action.get("coal_ties", [])}
    _consume_coal(state, player, {location}, spec["coal"], coal_ties)
    _consume_iron(state, player, spec["iron"], action.get("iron"))
    old = _tile_at(state, location, index)
    if old is not None:
        del state["tiles"][old["id"]]
    player["mat"][industry].pop(0)
    tile_id = f"tile-{state['next_tile']}"
    state["next_tile"] += 1
    cubes = spec["cubes"]
    if industry == "brewery":
        cubes = 1 if era == "canal" else spec["cubes"]
        if era == "rail" and spec["level"] < 4:
            cubes = 1
    tile = {
        "id": tile_id,
        "owner": _seat_of(state, player),
        "industry": industry,
        "level": spec["level"],
        "location": location,
        "slot": index,
        "cubes": cubes,
        "flipped": False,
        "vp": spec["vp"],
        "income": spec["income"],
        "link": spec["link"],
        "cost": spec["cost"],
    }
    state["tiles"][tile_id] = tile
    if industry == "coal" and _merchant_connected(state, {location}):
        _ship(state, player, tile, "coal")
    elif industry == "iron":
        _ship(state, player, tile, "iron")


def _ship(state: dict, player: dict, tile: dict, market: str) -> None:
    while tile["cubes"] > 0 and _sell_cube(state, player, market):
        tile["cubes"] -= 1
    if tile["cubes"] == 0:
        _flip(state, tile)


def _network(state: dict, player: dict, action: dict) -> None:
    links = action["links"]
    if any(link not in LINKS or LINKS[link]["era"] != state["era"] for link in links):
        raise Illegal("这条线路不属于当前时代")
    if state["era"] == "canal" and len(links) != 1:
        raise Illegal("运河时代只能放一条运河")
    if state["era"] == "rail" and len(links) not in (1, 2):
        raise Illegal("铁路时代可以放一条或两条铁路")
    if len(set(links)) != len(links):
        raise Illegal("同一条线路不能放两次")
    seat = _seat_of(state, player)
    owned = sum(1 for owner in state["links"].values() if owner == seat)
    if owned + len(links) > LINK_LIMIT:
        raise Illegal("场上的连接不能超过14条")
    _discard(state, player, action["card_type"])
    cost = CANAL_COST if state["era"] == "canal" else RAIL_COST if len(links) == 1 else RAIL_DOUBLE_COST
    _spend(player, cost)
    ties = {item["link"]: item["tile_id"] for item in action.get("coal_ties", [])}
    for index, link in enumerate(links):
        if link in state["links"]:
            raise Illegal("这条线路上已经有连接")
        if _has_presence(state, player):
            network = _player_network(state, player)
            if not any(_link_touches(link, location) for location in network):
                raise Illegal("这条线路不挨着你的网络")
        state["links"][link] = _seat_of(state, player)
        if state["era"] == "rail":
            info = LINKS[link]
            origins = {info["a"], info["b"]}
            if info["farm"]:
                origins.add(info["farm"])
            one = {0: ties[index]} if index in ties else {}
            _consume_coal(state, player, origins, 1, one)
    if set(ties) - set(range(len(links))):
        raise Illegal("这份煤没有并列")
    if len(links) == 2:
        info = LINKS[links[1]]
        where = {info["a"], info["b"]}
        if info["farm"]:
            where.add(info["farm"])
        _resolve_beer(state, player, where, 1, None, action.get("beer"))
    elif action.get("beer"):
        raise Illegal("这次不用啤酒")
    if state["era"] == "canal" and action.get("coal_ties"):
        raise Illegal("运河不用煤")


def _develop(state: dict, player: dict, action: dict) -> None:
    _discard(state, player, action["card_type"])
    _consume_iron(state, player, len(action["industries"]), action.get("iron"))
    for industry in action["industries"]:
        spec = _next_tile(player, industry)
        if not spec["develop"]:
            raise Illegal("这块板块不能研发")
        player["mat"][industry].pop(0)


def _sell(state: dict, player: dict, action: dict) -> None:
    _discard(state, player, action["card_type"])
    seen = set()
    for sale in action["sales"]:
        tile = state["tiles"].get(sale["tile_id"])
        if tile is None or tile["owner"] != _seat_of(state, player) or tile["flipped"]:
            raise Illegal("不能出售这块板块")
        if tile["industry"] not in SELLABLE or tile["id"] in seen:
            raise Illegal("不能出售这块板块")
        seen.add(tile["id"])
        space = _merchant(state, sale["merchant_id"])
        if not _accepts(space["goods"], tile["industry"]):
            raise Illegal("这个商人不收这种货物")
        if not _connected(state, {tile["location"]}, space["city"]):
            raise Illegal("没有连到这个商人")
        spec = _tile_on_mat_stats(tile)
        beer_count = 0 if spec["beer"] is None else spec["beer"]
        used = _resolve_beer(
            state,
            player,
            {tile["location"]},
            beer_count,
            space["id"],
            sale.get("beer"),
        )
        if used and space["bonus"] == "develop":
            industry = sale.get("bonus_industry")
            if industry is None:
                raise Illegal("需要写明免费移除的产业")
            lowest = _next_tile(player, industry)
            if not lowest["develop"]:
                raise Illegal("这块板块不能研发")
            player["mat"][industry].pop(0)
        elif sale.get("bonus_industry"):
            raise Illegal("这次奖励不用选择产业")
        elif used and space["bonus"] == "income":
            player["income_space"] = min(99, player["income_space"] + space["amount"])
        elif used and space["bonus"] == "vp":
            player["vp"] += space["amount"]
        elif used and space["bonus"] == "money":
            player["money"] += space["amount"]
        _flip(state, tile)


def _tile_on_mat_stats(tile: dict) -> dict:
    from birmingham.data import tile_spec

    return tile_spec(tile["industry"], tile["level"])


def _accepts(goods: str, industry: str) -> bool:
    if goods == "blank":
        return False
    if goods == "any":
        return industry in SELLABLE
    return goods == industry


def _scout(state: dict, player: dict, cards: list[str]) -> None:
    if any(card.startswith("wild-") for card in player["hand"]):
        raise Illegal("手牌里已经有百搭")
    if state["wild_location"] < 1 or state["wild_industry"] < 1:
        raise Illegal("百搭牌不够")
    for card in cards:
        _discard(state, player, card)
    state["wild_location"] -= 1
    state["wild_industry"] -= 1
    player["hand"].extend(["wild-location", "wild-industry"])


def _after_action(state: dict) -> None:
    state["actions_left"] -= 1
    if state["actions_left"] > 0:
        return
    _refill(state, state["players"][current_seat(state)])
    if state["turn_index"] < 3:
        state["turn_index"] += 1
        state["actions_left"] = _actions_this_round(state)
        return
    _end_round(state)


def _actions_this_round(state: dict) -> int:
    if state["era"] == "canal" and state["round"] == 1:
        return 1
    return 2


def _refill(state: dict, player: dict) -> None:
    while len(player["hand"]) < HAND_SIZE and state["deck"]:
        player["hand"].append(state["deck"].pop())


def _end_round(state: dict) -> None:
    _pay_income(state)
    if state["debtors"]:
        return
    _open_next_round(state)


def _open_next_round(state: dict) -> None:
    state["turn_order"] = _next_order(state)
    for player in state["players"].values():
        player["spent"] = 0
    state["turn_index"] = 0
    if state["deck"] or any(player["hand"] for player in state["players"].values()):
        state["round"] += 1
        state["actions_left"] = _actions_this_round(state)
        return
    _score_era(state)
    if state["era"] == "rail":
        state["over"] = True
        state["winners"] = _winners(state)
        state["actions_left"] = 0
        return
    _enter_rail(state)


def _next_order(state: dict) -> list[str]:
    ranked = list(enumerate(state["turn_order"]))
    ranked.sort(key=lambda item: (state["players"][item[1]]["spent"], item[0]))
    return [seat for _, seat in ranked]


def _pay_income(state: dict) -> None:
    debtors = []
    for seat in state["turn_order"]:
        player = state["players"][seat]
        level = income_level(player["income_space"])
        if level >= 0:
            player["money"] += level
            continue
        owe = -level
        if player["money"] >= owe:
            player["money"] -= owe
            continue
        if not any(tile["owner"] == seat for tile in state["tiles"].values()):
            player["vp"] = max(0, player["vp"] - (owe - player["money"]))
            player["money"] = 0
            continue
        debtors.append(seat)
    state["debtors"] = debtors


def _liquidate(state: dict, seat: str, tile_ids: list[str]) -> None:
    if not state["debtors"] or state["debtors"][0] != seat:
        raise Illegal("现在不用拆产业")
    player = state["players"][seat]
    owe = -income_level(player["income_space"])
    owned = {tile["id"]: tile for tile in state["tiles"].values() if tile["owner"] == seat}
    if len(tile_ids) != len(set(tile_ids)) or any(tile_id not in owned for tile_id in tile_ids):
        raise Illegal("不能拆这块产业")
    gain = sum(owned[tile_id]["cost"] // 2 for tile_id in tile_ids)
    covers = player["money"] + gain >= owe
    if not covers and set(tile_ids) != set(owned):
        raise Illegal("这些产业不够抵负收入")
    for tile_id in tile_ids:
        del state["tiles"][tile_id]
    player["money"] += gain
    if player["money"] >= owe:
        player["money"] -= owe
    else:
        player["vp"] = max(0, player["vp"] - (owe - player["money"]))
        player["money"] = 0
    state["debtors"].pop(0)
    if not state["debtors"]:
        _open_next_round(state)


def _score_era(state: dict) -> None:
    for link, owner in list(state["links"].items()):
        info = LINKS[link]
        places = {info["a"], info["b"]}
        if info["farm"]:
            places.add(info["farm"])
        points = sum(tile["link"] for tile in state["tiles"].values() if tile["location"] in places)
        state["players"][owner]["vp"] += points
    state["links"].clear()
    for tile in state["tiles"].values():
        if tile["flipped"]:
            state["players"][tile["owner"]]["vp"] += tile["vp"]


def _enter_rail(state: dict) -> None:
    for tile_id, tile in list(state["tiles"].items()):
        if tile["level"] == 1:
            del state["tiles"][tile_id]
    for space in state["merchants"]:
        if space["goods"] != "blank":
            space["beer"] = 1
    deck = []
    for player in state["players"].values():
        deck.extend(player["discard"])
        if player["discard_bottom"]:
            deck.append(player["discard_bottom"])
        player["discard"] = []
        player["discard_bottom"] = None
    random.Random(state["seed"] + 1).shuffle(deck)
    state["deck"] = deck
    for seat in state["turn_order"]:
        _refill(state, state["players"][seat])
    state["era"] = "rail"
    state["round"] = 1
    state["actions_left"] = 2


def _winners(state: dict) -> list[str]:
    def key(seat: str):
        player = state["players"][seat]
        return (player["vp"], income_level(player["income_space"]), player["money"])

    best = max(key(seat) for seat in state["players"])
    return [seat for seat in state["players"] if key(seat) == best]
