"""Parse the shared JSON command."""

from __future__ import annotations

from birmingham.data import (
    CITIES,
    INDUSTRIES,
    LINKS,
    MERCHANT_CITIES,
    SLOTS,
)


class Illegal(Exception):
    """The command is not a legal play."""


WILD = {"wild-location", "wild-industry"}
DUAL = "industry:cotton/manufactured_goods"


def is_card(value: object) -> bool:
    if not isinstance(value, str):
        return False
    if value in WILD or value == DUAL:
        return True
    if value.startswith("location:"):
        return value.split(":", 1)[1] in CITIES
    if value.startswith("industry:"):
        return value.split(":", 1)[1] in INDUSTRIES
    return False


def _need(data: dict, key: str):
    if key not in data:
        raise Illegal(f"缺少 {key}")
    return data[key]


def _beer(value: object) -> dict:
    if not isinstance(value, dict) or "kind" not in value:
        raise Illegal("啤酒格式不对")
    kind = value["kind"]
    if kind == "merchant":
        if "tile_id" in value:
            raise Illegal("商人啤酒没有板块")
        return {"kind": "merchant"}
    if kind == "brewery":
        if not isinstance(value.get("tile_id"), str):
            raise Illegal("啤酒厂需要 tile_id")
        return {"kind": "brewery", "tile_id": value["tile_id"]}
    raise Illegal("啤酒来源不对")


def _coal_ties(value: object, key: str) -> list[dict]:
    if not isinstance(value, list):
        raise Illegal(f"{key} 格式不对")
    out = []
    for item in value:
        if not isinstance(item, dict) or not isinstance(item.get("tile_id"), str):
            raise Illegal(f"{key} 格式不对")
        if key == "cube":
            if not isinstance(item.get("cube"), int):
                raise Illegal("coal_ties 需要 cube")
            out.append({"cube": item["cube"], "tile_id": item["tile_id"]})
        else:
            if not isinstance(item.get("link"), int):
                raise Illegal("coal_ties 需要 link")
            out.append({"link": item["link"], "tile_id": item["tile_id"]})
    return out


def parse_command(data: object) -> dict:
    if not isinstance(data, dict):
        raise Illegal("指令必须是对象")
    if "seat" in data or "action" in data:
        raise Illegal("不用写 seat")
    action = data
    if "type" not in action:
        raise Illegal("缺少 type")
    kind = action["type"]
    if kind not in _ALLOWED:
        raise Illegal("没有这种行动")
    extra = set(action) - _ALLOWED[kind]
    if extra:
        raise Illegal(f"多余字段: {', '.join(sorted(extra))}")
    parsed = {"type": kind}
    if kind == "scout":
        cards = _need(action, "card_types")
        if not isinstance(cards, list) or len(cards) != 3 or not all(is_card(c) for c in cards):
            raise Illegal("card_types 必须是三张牌")
        parsed["card_types"] = list(cards)
    elif kind == "liquidate":
        tile_ids = _need(action, "tile_ids")
        if not isinstance(tile_ids, list) or not tile_ids or not all(isinstance(item, str) for item in tile_ids):
            raise Illegal("tile_ids 需要产业编号")
        parsed["tile_ids"] = list(tile_ids)
    elif kind != "build":
        card = _need(action, "card_type")
        if not is_card(card):
            raise Illegal("卡牌类型不对")
        parsed["card_type"] = card

    if kind == "build":
        card = _need(action, "card_type")
        if not is_card(card):
            raise Illegal("卡牌类型不对")
        parsed["card_type"] = card
        location = _need(action, "location_id")
        industry = _need(action, "industry")
        slot = _need(action, "slot")
        if location not in SLOTS:
            raise Illegal("没有这个地点")
        if industry not in INDUSTRIES:
            raise Illegal("没有这种产业")
        if isinstance(slot, bool) or not isinstance(slot, int):
            raise Illegal("slot 是格子序号")
        if slot < 0 or slot >= len(SLOTS[location]):
            raise Illegal("没有这个产业格")
        parsed.update({"location_id": location, "industry": industry, "slot": slot})
        if "coal_ties" in action:
            parsed["coal_ties"] = _coal_ties(action["coal_ties"], "cube")
        if "iron" in action:
            iron = action["iron"]
            if not isinstance(iron, list) or not all(isinstance(x, str) for x in iron):
                raise Illegal("iron 格式不对")
            parsed["iron"] = list(iron)
    elif kind == "network":
        links = _need(action, "links")
        if not isinstance(links, list) or not links or not all(isinstance(x, str) for x in links):
            raise Illegal("links 格式不对")
        if any(link not in LINKS for link in links):
            raise Illegal("没有这条线路")
        parsed["links"] = list(links)
        if "coal_ties" in action:
            parsed["coal_ties"] = _coal_ties(action["coal_ties"], "link")
        if "beer" in action:
            beer = action["beer"]
            if not isinstance(beer, list):
                raise Illegal("beer 格式不对")
            parsed["beer"] = [_beer(item) for item in beer]
    elif kind == "develop":
        industries = _need(action, "industries")
        if (
            not isinstance(industries, list)
            or len(industries) not in (1, 2)
            or any(item not in INDUSTRIES for item in industries)
        ):
            raise Illegal("industries 必须是 1 个或 2 个产业")
        parsed["industries"] = list(industries)
        if "iron" in action:
            iron = action["iron"]
            if not isinstance(iron, list) or not all(isinstance(x, str) for x in iron):
                raise Illegal("iron 格式不对")
            parsed["iron"] = list(iron)
    elif kind == "sell":
        sales = _need(action, "sales")
        if not isinstance(sales, list) or not sales:
            raise Illegal("sales 至少一笔")
        parsed_sales = []
        for sale in sales:
            if not isinstance(sale, dict):
                raise Illegal("出售格式不对")
            allowed = {"tile_id", "merchant_id", "beer", "bonus_industry"}
            if set(sale) - allowed or "tile_id" not in sale or "merchant_id" not in sale:
                raise Illegal("出售格式不对")
            city, _, index = str(sale["merchant_id"]).partition("/")
            if city not in MERCHANT_CITIES or not index.isdigit():
                raise Illegal("没有这个商人")
            if int(index) >= MERCHANT_CITIES[city]["spaces"]:
                raise Illegal("没有这个商人")
            item = {"tile_id": sale["tile_id"], "merchant_id": sale["merchant_id"]}
            if "beer" in sale:
                if not isinstance(sale["beer"], list):
                    raise Illegal("beer 格式不对")
                item["beer"] = [_beer(piece) for piece in sale["beer"]]
            if "bonus_industry" in sale:
                if sale["bonus_industry"] not in INDUSTRIES:
                    raise Illegal("没有这种产业")
                item["bonus_industry"] = sale["bonus_industry"]
            parsed_sales.append(item)
        parsed["sales"] = parsed_sales
    return parsed


_ALLOWED = {
    "build": {"type", "card_type", "location_id", "industry", "slot", "coal_ties", "iron"},
    "network": {"type", "card_type", "links", "coal_ties", "beer"},
    "develop": {"type", "card_type", "industries", "iron"},
    "sell": {"type", "card_type", "sales"},
    "loan": {"type", "card_type"},
    "scout": {"type", "card_types"},
    "pass": {"type", "card_type"},
    "liquidate": {"type", "tile_ids"},
}
