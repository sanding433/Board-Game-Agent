"""Legal commands for the current seat.

Commands are built from the same constraints the rules engine enforces, so the
list is not a prefix of a search that stops after a few hundred ``apply`` calls.
``apply`` remains the authority: a command this module yields is one the engine
accepts.
"""

from __future__ import annotations

import json
from itertools import combinations

from birmingham.command import Illegal
from birmingham.data import (
    CANAL_COST,
    COAL_EMPTY,
    COAL_PRICES,
    INDUSTRIES,
    IRON_EMPTY,
    IRON_PRICES,
    LINKS,
    LINK_LIMIT,
    RAIL_COST,
    RAIL_DOUBLE_COST,
    SELLABLE,
    SLOTS,
    income_level,
    tile_spec,
)
from birmingham.engine import (
    _accepts,
    _candidate_slots,
    _card_builds,
    _connected,
    _distances,
    _enumerate_beer,
    _has_presence,
    _link_touches,
    _merchant_connected,
    _needs_network,
    _player_network,
    current_seat,
)

# Past two tiles in one sale, the merchant and beer choices multiply fast.
# Shorter sales stay complete; a deeper sale is added only while the previous
# depth is still small enough to extend in full.
_DEEP_SALE_NODES = 500


def legal_commands(state: dict) -> list[dict]:
    """Return the commands ``apply`` accepts for the current seat."""
    if state["over"]:
        return []
    source = _liquidate_sets(state) if state.get("debtors") else _commands(state)
    found: list[dict] = []
    seen: set[str] = set()
    for command in source:
        key = _key(command)
        if key in seen:
            continue
        seen.add(key)
        found.append(command)
    found.sort(key=_key)
    return found


def _key(command: dict) -> str:
    return json.dumps(command, ensure_ascii=False, sort_keys=True)


def _liquidate_sets(state: dict):
    seat = current_seat(state)
    player = state["players"][seat]
    owe = -income_level(player["income_space"])
    half = {
        tile["id"]: tile["cost"] // 2
        for tile in state["tiles"].values()
        if tile["owner"] == seat
    }
    chosen: list[tuple[str, ...]] = []
    for size in range(1, len(half) + 1):
        for combo in combinations(sorted(half), size):
            if player["money"] + sum(half[tile_id] for tile_id in combo) < owe:
                continue
            if any(set(earlier) < set(combo) for earlier in chosen):
                continue
            chosen.append(combo)
            yield {"type": "liquidate", "tile_ids": list(combo)}
    if not chosen:
        yield {"type": "liquidate", "tile_ids": sorted(half)}


def _commands(state: dict):
    hand = list(state["players"][current_seat(state)]["hand"])
    seen: set[str] = set()
    for card in hand:
        if card in seen:
            continue
        seen.add(card)
        yield {"type": "pass", "card_type": card}
        if _loan_allowed(state):
            yield {"type": "loan", "card_type": card}
        yield from _sell(state, card)
        yield from _build(state, card)
        yield from _network(state, card)
        yield from _develop(state, card)
    if any(card.startswith("wild-") for card in hand):
        return
    if state["wild_location"] < 1 or state["wild_industry"] < 1:
        return
    if len(hand) < 3:
        return
    for indexes in combinations(range(len(hand)), 3):
        yield {"type": "scout", "card_types": [hand[index] for index in indexes]}


def _loan_allowed(state: dict) -> bool:
    player = state["players"][current_seat(state)]
    return income_level(player["income_space"]) - 3 >= -10


def _player(state: dict) -> dict:
    return state["players"][current_seat(state)]


def _buy_price(market: list[bool], prices: list[int], empty: int) -> tuple[int, list[bool]]:
    for index, filled in enumerate(market):
        if filled:
            nxt = list(market)
            nxt[index] = False
            return prices[index], nxt
    return empty, list(market)


def _market_cost(market: list[bool], prices: list[int], empty: int, count: int) -> int:
    spent = 0
    current = list(market)
    for _ in range(count):
        price, current = _buy_price(current, prices, empty)
        spent += price
    return spent


def _coal_cubes(state: dict) -> dict[str, int]:
    return {
        tile["id"]: tile["cubes"]
        for tile in state["tiles"].values()
        if tile["industry"] == "coal" and not tile["flipped"] and tile["cubes"] > 0
    }


def _closest(state: dict, origins: set[str], cubes: dict[str, int]) -> list[str]:
    dist = _distances(state, origins)
    best: int | None = None
    mines: list[str] = []
    for tile_id, left in cubes.items():
        if left <= 0:
            continue
        location = state["tiles"][tile_id]["location"]
        if location not in dist:
            continue
        distance = dist[location]
        if best is None or distance < best:
            best = distance
            mines = [tile_id]
        elif distance == best:
            mines.append(tile_id)
    mines.sort()
    return mines


def _multi_coal(state: dict, steps: list[set[str]], budget: int) -> list[tuple[list[dict], int]]:
    """Coal taken for each step, in order. Ties are included only when several mines tie."""
    if not steps:
        return [([], 0)]
    cubes = _coal_cubes(state)
    found: list[tuple[list[dict], int]] = []

    def walk(index: int, market: list[bool], spent: int, ties: list[dict]) -> None:
        if spent > budget:
            return
        if index == len(steps):
            found.append((list(ties), spent))
            return
        mines = _closest(state, steps[index], cubes)
        if not mines:
            if not _merchant_connected(state, steps[index]):
                return
            price, nxt = _buy_price(market, COAL_PRICES, COAL_EMPTY)
            if spent + price > budget:
                return
            walk(index + 1, nxt, spent + price, ties)
            return
        tied = len(mines) > 1
        for mine in mines:
            cubes[mine] -= 1
            if tied:
                ties.append({"cube": index, "tile_id": mine})
            walk(index + 1, market, spent, ties)
            if tied:
                ties.pop()
            cubes[mine] += 1

    walk(0, list(state["coal_market"]), 0, [])
    return found


def _iron_plans(state: dict, count: int) -> list[tuple[list[str] | None, int]]:
    if count <= 0:
        return [(None, 0)]
    tiles = [
        tile
        for tile in state["tiles"].values()
        if tile["industry"] == "iron" and not tile["flipped"] and tile["cubes"] > 0
    ]
    total = sum(tile["cubes"] for tile in tiles)
    from_board = min(count, total)
    spent = _market_cost(state["iron_market"], IRON_PRICES, IRON_EMPTY, count - from_board)
    if not (len(tiles) > 1 and from_board < total):
        return [(None, spent)]
    copies: list[str] = []
    for tile in tiles:
        copies.extend([tile["id"]] * tile["cubes"])
    seen: set[tuple[str, ...]] = set()
    plans: list[tuple[list[str] | None, int]] = []
    for indexes in combinations(range(len(copies)), from_board):
        sequence = tuple(copies[index] for index in indexes)
        if sequence in seen:
            continue
        seen.add(sequence)
        plans.append((list(sequence), spent))
    return plans


def _develop(state: dict, card: str):
    player = _player(state)
    mat = player["mat"]
    available = [industry for industry in INDUSTRIES if mat[industry] and mat[industry][0]["develop"]]
    money = player["money"]
    for size in (1, 2):
        for industries in combinations(available, size):
            for iron, spent in _iron_plans(state, size):
                if money < spent:
                    continue
                command: dict = {
                    "type": "develop",
                    "card_type": card,
                    "industries": list(industries),
                }
                if iron:
                    command["iron"] = iron
                yield command


def _touches(link: str, places: set[str]) -> bool:
    return any(_link_touches(link, location) for location in places)


def _link_origins(link: str) -> set[str]:
    info = LINKS[link]
    origins = {info["a"], info["b"]}
    if info["farm"]:
        origins.add(info["farm"])
    return origins


def _beer_payload(sequence: list[tuple[str, str]]) -> list[dict]:
    payload = []
    for kind, ident in sequence:
        if kind == "merchant":
            payload.append({"kind": "merchant"})
        else:
            payload.append({"kind": "brewery", "tile_id": ident})
    return payload


def _network(state: dict, card: str):
    era_links = [
        link
        for link, info in LINKS.items()
        if info["era"] == state["era"] and link not in state["links"]
    ]
    player = _player(state)
    seat = current_seat(state)
    owned = sum(1 for owner in state["links"].values() if owner == seat)
    if owned >= LINK_LIMIT:
        return
    present = _has_presence(state, player)
    network = _player_network(state, player) if present else set()
    placed = []
    singles = []
    for link in era_links:
        if present and not _touches(link, network):
            continue
        placed.append(link)
        singles.append([link])
    bundles = singles
    if state["era"] == "rail" and owned + 2 <= LINK_LIMIT:
        for left in placed:
            info = LINKS[left]
            grown = set(network)
            grown.update((info["a"], info["b"]))
            if info["farm"]:
                grown.add(info["farm"])
            for right in era_links:
                if right == left or not _touches(right, grown):
                    continue
                bundles.append([left, right])
    money = player["money"]
    for links in bundles:
        yield from _priced_network(state, card, links, money)


def _priced_network(state: dict, card: str, links: list[str], money: int):
    if state["era"] == "canal":
        cost = CANAL_COST
        coal_plans = [([], 0)]
    else:
        cost = RAIL_COST if len(links) == 1 else RAIL_DOUBLE_COST
        coal_plans = _rail_coal(state, links, money - cost)
    if money < cost:
        return
    seat = current_seat(state)
    for ties, coal_spent in coal_plans:
        if money < cost + coal_spent:
            continue
        command: dict = {"type": "network", "card_type": card, "links": list(links)}
        if ties:
            command["coal_ties"] = ties
        if len(links) < 2:
            yield command
            continue
        for link in links:
            state["links"][link] = seat
        try:
            options = _enumerate_beer(state, seat, _link_origins(links[1]), 1, None)
        finally:
            for link in links:
                del state["links"][link]
        if not options:
            continue
        if len(options) == 1:
            yield command
            continue
        for sequence in options:
            nxt = dict(command)
            nxt["beer"] = _beer_payload(sequence)
            yield nxt


def _rail_coal(state: dict, links: list[str], budget: int) -> list[tuple[list[dict], int]]:
    if budget < 0:
        return []
    cubes = _coal_cubes(state)
    found: list[tuple[list[dict], int]] = []
    seat = current_seat(state)

    def walk(index: int, market: list[bool], spent: int, ties: list[dict]) -> None:
        if spent > budget:
            return
        if index == len(links):
            found.append((list(ties), spent))
            return
        link = links[index]
        # The engine lays the rail before taking its coal, so the new link counts.
        state["links"][link] = seat
        try:
            origins = _link_origins(link)
            mines = _closest(state, origins, cubes)
            if not mines:
                if not _merchant_connected(state, origins):
                    return
                price, nxt = _buy_price(market, COAL_PRICES, COAL_EMPTY)
                if spent + price > budget:
                    return
                walk(index + 1, nxt, spent + price, ties)
                return
            tied = len(mines) > 1
            for mine in mines:
                cubes[mine] -= 1
                if tied:
                    ties.append({"link": index, "tile_id": mine})
                walk(index + 1, market, spent, ties)
                if tied:
                    ties.pop()
                cubes[mine] += 1
        finally:
            del state["links"][link]

    walk(0, list(state["coal_market"]), 0, [])
    return found


def _build(state: dict, card: str):
    player = _player(state)
    era = state["era"]
    present = _has_presence(state, player)
    network = _player_network(state, player) if present else set()
    needs_network = _needs_network(card)
    money = player["money"]
    for location, slots in SLOTS.items():
        if needs_network and present and location not in network:
            continue
        for industry in INDUSTRIES:
            if not _card_builds(card, location, industry):
                continue
            if not any(industry in icons for icons in slots):
                continue
            mat = player["mat"][industry]
            if not mat:
                continue
            spec = mat[0]
            if era == "canal" and not spec["canal"]:
                continue
            if era == "rail" and not spec["rail"]:
                continue
            try:
                indexes = _candidate_slots(state, player, location, industry)
            except Illegal:
                continue
            if money < spec["cost"]:
                continue
            coal_steps = [{location}] * spec["coal"]
            coal_plans = _multi_coal(state, coal_steps, money - spec["cost"])
            iron_plans = _iron_plans(state, spec["iron"])
            for index in indexes:
                for ties, coal_spent in coal_plans:
                    for iron, iron_spent in iron_plans:
                        if money < spec["cost"] + coal_spent + iron_spent:
                            continue
                        command: dict = {
                            "type": "build",
                            "card_type": card,
                            "location_id": location,
                            "industry": industry,
                            "slot": index,
                        }
                        if ties:
                            command["coal_ties"] = ties
                        if iron:
                            command["iron"] = iron
                        yield command


def _sell(state: dict, card: str):
    seat = current_seat(state)
    tiles = [
        tile
        for tile in state["tiles"].values()
        if tile["owner"] == seat and not tile["flipped"] and tile["industry"] in SELLABLE
    ]
    merchants: dict[str, list[str]] = {}
    for tile in tiles:
        stalls = [
            space["id"]
            for space in state["merchants"]
            if _accepts(space["goods"], tile["industry"]) and _connected(state, {tile["location"]}, space["city"])
        ]
        if stalls:
            merchants[tile["id"]] = stalls
    sellable = [tile for tile in tiles if tile["id"] in merchants]
    if not sellable:
        return
    # Each node is the sales so far, the beer sequences already drunk, the
    # develop bonuses already removed, and the tiles still available.
    nodes: list[tuple[list[dict], list[list[tuple[str, str]]], list[str | None], list[dict]]] = [
        ([], [], [], sellable)
    ]
    for depth in range(len(sellable)):
        if depth >= 2 and len(nodes) > _DEEP_SALE_NODES:
            return
        nxt: list[tuple[list[dict], list[list[tuple[str, str]]], list[str | None], list[dict]]] = []
        for sales, plans, bonuses, remaining in nodes:
            undo = _replay(state, plans, bonuses)
            try:
                extensions = list(_sale_extensions(state, remaining, merchants))
            finally:
                _restore(state, undo)
            for sale, plan, bonus, rest in extensions:
                command = {"type": "sell", "card_type": card, "sales": sales + [sale]}
                yield command
                nxt.append((sales + [sale], plans + [plan], bonuses + [bonus], rest))
        nodes = nxt


def _sale_extensions(state: dict, remaining: list[dict], merchants: dict[str, list[str]]):
    seat = current_seat(state)
    mat = _player(state)["mat"]
    for index, tile in enumerate(remaining):
        spec = tile_spec(tile["industry"], tile["level"])
        beer_count = 0 if spec["beer"] is None else spec["beer"]
        where = {tile["location"]}
        for merchant in merchants[tile["id"]]:
            if beer_count:
                options = _enumerate_beer(state, seat, where, beer_count, merchant)
                if not options:
                    continue
            else:
                options = [[]]
            explicit = beer_count > 0 and len(options) != 1
            for option in options:
                used = any(kind == "merchant" for kind, _ident in option)
                space = _merchant_space(state, merchant)
                if used and space["bonus"] == "develop":
                    choices = [
                        industry
                        for industry in INDUSTRIES
                        if mat[industry] and mat[industry][0]["develop"]
                    ]
                    if not choices:
                        continue
                else:
                    choices = [None]
                for bonus in choices:
                    sale: dict = {"tile_id": tile["id"], "merchant_id": merchant}
                    if explicit:
                        sale["beer"] = _beer_payload(option)
                    if bonus:
                        sale["bonus_industry"] = bonus
                    rest = remaining[:index] + remaining[index + 1 :]
                    yield sale, list(option), bonus, rest


def _merchant_space(state: dict, ident: str) -> dict:
    for space in state["merchants"]:
        if space["id"] == ident:
            return space
    raise KeyError(ident)


def _replay(state: dict, plans: list[list[tuple[str, str]]], bonuses: list[str | None]) -> list[tuple]:
    undo: list[tuple] = []
    mat = _player(state)["mat"]
    for plan, bonus in zip(plans, bonuses):
        undo.extend(_drink(state, plan))
        if bonus:
            undo.append(("mat", bonus, mat[bonus].pop(0)))
    return undo


def _drink(state: dict, plan: list[tuple[str, str]]) -> list[tuple]:
    undo = []
    for kind, ident in plan:
        if kind == "brewery":
            tile = state["tiles"][ident]
            undo.append(("cubes", ident, tile["cubes"]))
            tile["cubes"] -= 1
        else:
            space = _merchant_space(state, ident)
            undo.append(("beer", ident, space["beer"]))
            space["beer"] -= 1
    return undo


def _restore(state: dict, undo: list[tuple]) -> None:
    mat = _player(state)["mat"]
    for item in reversed(undo):
        kind = item[0]
        if kind == "cubes":
            state["tiles"][item[1]]["cubes"] = item[2]
        elif kind == "beer":
            _merchant_space(state, item[1])["beer"] = item[2]
        else:
            mat[item[1]].insert(0, item[2])
