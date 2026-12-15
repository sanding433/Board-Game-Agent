"""Fixed-length features from a seat's player_view and one legal command.

The vectors use only what `player_view` already shows. Deck order and other
hands are not here. Layout is `FEATURE_VERSION`; a checkpoint from another
layout will not load.
"""

from __future__ import annotations

from birmingham.data import (
    CITIES,
    COAL_PRICES,
    INDUSTRIES,
    IRON_PRICES,
    LINKS,
    MERCHANT_CITIES,
    SLOTS,
    merchant_id,
)

FEATURE_VERSION = 1

SEATS = ("p0", "p1", "p2", "p3")
ACTION_TYPES = ("sell", "build", "network", "develop", "scout", "loan", "pass", "liquidate")
INDUSTRY_CARDS = (
    "industry:iron",
    "industry:coal",
    "industry:pottery",
    "industry:brewery",
    "industry:cotton/manufactured_goods",
)
CARD_TYPES = tuple(f"location:{city}" for city in CITIES) + INDUSTRY_CARDS + (
    "wild-location",
    "wild-industry",
)
GOODS = ("blank", "any", "cotton", "manufactured_goods", "pottery")
LOCATIONS = tuple(SLOTS)
LINK_IDS = tuple(sorted(LINKS))
MERCHANT_IDS = tuple(
    merchant_id(city, index)
    for city, info in MERCHANT_CITIES.items()
    for index in range(info["spaces"])
)

_CARD_INDEX = {card: index for index, card in enumerate(CARD_TYPES)}
_LOCATION_INDEX = {name: index for index, name in enumerate(LOCATIONS)}
_LINK_INDEX = {link: index for index, link in enumerate(LINK_IDS)}
_MERCHANT_INDEX = {merchant: index for index, merchant in enumerate(MERCHANT_IDS)}
_INDUSTRY_INDEX = {name: index for index, name in enumerate(INDUSTRIES)}

_SALE_SLOTS = 4
_SOURCE_SLOTS = 2
_SLOT_WIDTH = 14


class _Vec:
    def __init__(self) -> None:
        self.data: list[float] = []

    def add(self, *values: float) -> None:
        self.data.extend(float(value) for value in values)

    def one_hot(self, index: int | None, size: int) -> None:
        row = [0.0] * size
        if index is not None:
            row[index] = 1.0
        self.data.extend(row)

    def multi_hot(self, indexes: list[int], size: int) -> None:
        row = [0.0] * size
        for index in indexes:
            row[index] = 1.0
        self.data.extend(row)


def _relative(you: str) -> tuple[str, ...]:
    if you not in SEATS:
        raise ValueError(f"没有这个座位: {you}")
    return (you,) + tuple(seat for seat in SEATS if seat != you)


def _owner_hot(you: str, owner: str) -> list[float]:
    row = [0.0, 0.0, 0.0, 0.0]
    row[_relative(you).index(owner)] = 1.0
    return row


def _card_index(card: str) -> int:
    try:
        return _CARD_INDEX[card]
    except KeyError:
        raise ValueError(f"没有这种牌: {card}") from None


def _location_index(location: str) -> int:
    try:
        return _LOCATION_INDEX[location]
    except KeyError:
        raise ValueError(f"没有这个地点: {location}") from None


def encode_view(view: dict) -> list[float]:
    """Encode the seat view. Same view, same list."""
    you = view["you"]
    relative = _relative(you)
    vec = _Vec()
    era = view["era"]
    if era not in {"canal", "rail"}:
        raise ValueError(f"没有这个时代: {era}")
    vec.add(
        1.0 if era == "rail" else 0.0,
        view["round"] / 10,
        view["actions_left"] / 2,
        1.0 if view["current"] == you else 0.0,
        1.0 if view["over"] else 0.0,
        1.0 if you in view.get("debtors", []) else 0.0,
        view["money"] / 40,
        view["vp"] / 40,
        view["income"] / 30,
        len(view["hand"]) / 8,
        view["deck"] / 80,
        view["wild_location"] / 4,
        view["wild_industry"] / 4,
    )
    counts = [0] * len(CARD_TYPES)
    for card in view["hand"]:
        counts[_card_index(card)] += 1
    vec.add(*(count / 8 for count in counts))
    for industry in INDUSTRIES:
        levels = view["mat"][industry]
        vec.add(len(levels) / 8, (levels[0] / 8) if levels else 0.0)
    for seat in relative[1:]:
        other = view["others"][seat]
        vec.add(
            other["money"] / 40,
            other["vp"] / 40,
            other["income"] / 30,
            other["hand"] / 8,
            other["spent"] / 40,
        )
    coal = view["coal_market"]
    iron = view["iron_market"]
    if len(coal) != len(COAL_PRICES) or len(iron) != len(IRON_PRICES):
        raise ValueError("煤铁市场长度和特征表不一致")
    vec.add(*(1.0 if space else 0.0 for space in coal))
    vec.add(*(1.0 if space else 0.0 for space in iron))
    merchants = {space["id"]: space for space in view["merchants"]}
    if set(merchants) != set(MERCHANT_IDS):
        raise ValueError("商人数量和特征表不一致")
    for merchant_id_ in MERCHANT_IDS:
        space = merchants[merchant_id_]
        goods = space["goods"]
        if goods not in GOODS:
            raise ValueError(f"没有这种货物: {goods}")
        vec.one_hot(GOODS.index(goods), len(GOODS))
        vec.add(1.0 if space["beer"] else 0.0)
    occupied: dict[tuple[str, int], dict] = {}
    for tile in view["tiles"]:
        occupied[(tile["location"], tile["slot"])] = tile
    for location in LOCATIONS:
        for slot in range(len(SLOTS[location])):
            tile = occupied.get((location, slot))
            if tile is None:
                vec.add(*([0.0] * _SLOT_WIDTH))
                continue
            industry = tile["industry"]
            if industry not in _INDUSTRY_INDEX:
                raise ValueError(f"没有这种产业: {industry}")
            industry_hot = [0.0] * len(INDUSTRIES)
            industry_hot[_INDUSTRY_INDEX[industry]] = 1.0
            vec.add(
                1.0,
                *_owner_hot(you, tile["owner"]),
                *industry_hot,
                tile["level"] / 8,
                1.0 if tile["flipped"] else 0.0,
                tile["cubes"] / 6,
            )
    for link in LINK_IDS:
        owner = view["links"].get(link)
        if owner is None:
            vec.add(0.0, 0.0, 0.0, 0.0)
        else:
            vec.add(*_owner_hot(you, owner))
    return vec.data


def _tile_map(view: dict) -> dict[str, dict]:
    return {tile["id"]: tile for tile in view["tiles"]}


def _industry_indexes(command: dict, tiles: dict[str, dict]) -> list[int]:
    found: list[int] = []
    if "industry" in command:
        found.append(_INDUSTRY_INDEX[command["industry"]])
    for sale in command.get("sales") or []:
        tile = tiles.get(sale["tile_id"])
        if tile is not None:
            found.append(_INDUSTRY_INDEX[tile["industry"]])
    for tile_id in command.get("tile_ids") or []:
        tile = tiles.get(tile_id)
        if tile is not None:
            found.append(_INDUSTRY_INDEX[tile["industry"]])
    return found


def _location_indexes(command: dict, tiles: dict[str, dict]) -> list[int]:
    found: list[int] = []
    if "location_id" in command:
        found.append(_location_index(command["location_id"]))
    for sale in command.get("sales") or []:
        tile = tiles.get(sale["tile_id"])
        if tile is not None:
            found.append(_location_index(tile["location"]))
    for tile_id in command.get("tile_ids") or []:
        tile = tiles.get(tile_id)
        if tile is not None:
            found.append(_location_index(tile["location"]))
    return found


def _add_sources(vec: _Vec, command: dict, view: dict, tiles: dict[str, dict]) -> None:
    you = view["you"]
    coal = list(command.get("coal_ties") or [])
    iron = list(command.get("iron") or [])
    beer = list(command.get("beer") or [])
    for index in range( _SOURCE_SLOTS):
        if index >= len(coal):
            vec.add(0.0)
            vec.one_hot(None, len(LOCATIONS))
            vec.add(0.0, 0.0, 0.0, 0.0)
            continue
        tile = tiles.get(coal[index]["tile_id"])
        vec.add(1.0)
        if tile is None:
            vec.one_hot(None, len(LOCATIONS))
            vec.add(0.0, 0.0, 0.0, 0.0)
        else:
            vec.one_hot(_location_index(tile["location"]), len(LOCATIONS))
            vec.add(*_owner_hot(you, tile["owner"]))
    for index in range(_SOURCE_SLOTS):
        if index >= len(iron):
            vec.add(0.0)
            vec.one_hot(None, len(LOCATIONS))
            vec.add(0.0, 0.0, 0.0, 0.0)
            continue
        tile = tiles.get(iron[index])
        vec.add(1.0)
        if tile is None:
            vec.one_hot(None, len(LOCATIONS))
            vec.add(0.0, 0.0, 0.0, 0.0)
        else:
            vec.one_hot(_location_index(tile["location"]), len(LOCATIONS))
            vec.add(*_owner_hot(you, tile["owner"]))
    for index in range(_SOURCE_SLOTS):
        if index >= len(beer):
            vec.add(0.0, 0.0)
            vec.one_hot(None, len(LOCATIONS))
            continue
        piece = beer[index]
        vec.add(1.0 if piece["kind"] == "merchant" else 0.0, 1.0 if piece["kind"] == "brewery" else 0.0)
        tile = tiles.get(piece.get("tile_id", ""))
        if tile is None:
            vec.one_hot(None, len(LOCATIONS))
        else:
            vec.one_hot(_location_index(tile["location"]), len(LOCATIONS))
    sale_breweries: list[int] = []
    for sale in command.get("sales") or []:
        for piece in sale.get("beer") or []:
            if piece["kind"] != "brewery":
                continue
            tile = tiles.get(piece.get("tile_id", ""))
            if tile is not None:
                sale_breweries.append(_location_index(tile["location"]))
    vec.multi_hot(sale_breweries, len(LOCATIONS))


def _sale_beer_counts(command: dict) -> tuple[float, float]:
    merchant = 0
    brewery = 0
    for sale in command.get("sales") or []:
        for piece in sale.get("beer") or []:
            if piece["kind"] == "merchant":
                merchant += 1
            elif piece["kind"] == "brewery":
                brewery += 1
    return merchant / 4, brewery / 4


def encode_command(command: dict, view: dict) -> list[float]:
    """Encode one legal command against the view used to tell its tiles apart."""
    tiles = _tile_map(view)
    vec = _Vec()
    kind = command["type"]
    if kind not in ACTION_TYPES:
        raise ValueError(f"没有这种行动: {kind}")
    vec.one_hot(ACTION_TYPES.index(kind), len(ACTION_TYPES))
    if kind == "scout":
        cards = list(command["card_types"])
    elif "card_type" in command:
        cards = [command["card_type"]]
    else:
        cards = []
    for index in range(3):
        if index >= len(cards):
            vec.one_hot(None, len(CARD_TYPES))
        else:
            vec.one_hot(_card_index(cards[index]), len(CARD_TYPES))
    vec.multi_hot(_location_indexes(command, tiles), len(LOCATIONS))
    vec.multi_hot(_industry_indexes(command, tiles), len(INDUSTRIES))
    slot = command.get("slot")
    vec.add((slot / 4) if isinstance(slot, int) else 0.0)
    industries = list(command.get("industries") or [])
    for index in range(2):
        if index >= len(industries):
            vec.one_hot(None, len(INDUSTRIES))
        else:
            vec.one_hot(_INDUSTRY_INDEX[industries[index]], len(INDUSTRIES))
    vec.multi_hot([_LINK_INDEX[link] for link in command.get("links") or []], len(LINK_IDS))
    sales = list(command.get("sales") or [])
    vec.multi_hot(
        [_MERCHANT_INDEX[sale["merchant_id"]] for sale in sales if sale["merchant_id"] in _MERCHANT_INDEX],
        len(MERCHANT_IDS),
    )
    for index in range(_SALE_SLOTS):
        if index >= len(sales):
            vec.one_hot(None, len(MERCHANT_IDS))
            vec.one_hot(None, len(INDUSTRIES))
            continue
        sale = sales[index]
        merchant = sale["merchant_id"]
        vec.one_hot(_MERCHANT_INDEX[merchant] if merchant in _MERCHANT_INDEX else None, len(MERCHANT_IDS))
        tile = tiles.get(sale["tile_id"])
        vec.one_hot(None if tile is None else _INDUSTRY_INDEX[tile["industry"]], len(INDUSTRIES))
    bonuses = [
        _INDUSTRY_INDEX[sale["bonus_industry"]]
        for sale in sales
        if "bonus_industry" in sale
    ]
    vec.multi_hot(bonuses, len(INDUSTRIES))
    _add_sources(vec, command, view, tiles)
    merchant_beer, brewery_beer = _sale_beer_counts(command)
    vec.add(
        len(sales) / 4,
        merchant_beer,
        brewery_beer,
        len(command.get("coal_ties") or []) / 4,
        len(command.get("iron") or []) / 4,
        len(command.get("tile_ids") or []) / 8,
    )
    return vec.data


def _blank_view() -> dict:
    merchants = [
        {"id": merchant, "goods": "blank", "beer": 0}
        for merchant in MERCHANT_IDS
    ]
    return {
        "you": "p0",
        "era": "canal",
        "round": 1,
        "actions_left": 1,
        "current": "p0",
        "over": False,
        "debtors": [],
        "hand": [],
        "money": 0,
        "vp": 0,
        "income": 0,
        "mat": {industry: [] for industry in INDUSTRIES},
        "others": {
            seat: {"money": 0, "vp": 0, "income": 0, "hand": 0, "spent": 0}
            for seat in SEATS
            if seat != "p0"
        },
        "tiles": [],
        "links": {},
        "coal_market": [False] * len(COAL_PRICES),
        "iron_market": [False] * len(IRON_PRICES),
        "merchants": merchants,
        "deck": 0,
        "wild_location": 0,
        "wild_industry": 0,
    }


STATE_DIM = len(encode_view(_blank_view()))
ACTION_DIM = len(encode_command({"type": "pass", "card_type": CARD_TYPES[0]}, _blank_view()))
