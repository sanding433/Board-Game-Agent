"""Human-readable step log. This is the controller's copy, not an agent observation."""

from __future__ import annotations

import re
from pathlib import Path

from birmingham.data import COAL_EMPTY, COAL_PRICES, IRON_EMPTY, IRON_PRICES, income_place

_TYPE = {
    "build": "建造",
    "network": "连接",
    "develop": "研发",
    "sell": "出售",
    "loan": "贷款",
    "scout": "侦查",
    "pass": "跳过",
    "liquidate": "抵债",
}
_INDUSTRY = {
    "coal": "煤",
    "iron": "铁",
    "brewery": "啤酒厂",
    "cotton": "棉花",
    "manufactured_goods": "箱",
    "pottery": "陶器",
}
_ERA = {"canal": "运河", "rail": "铁路"}
_GOODS = {
    "blank": "空白",
    "any": "任意货物",
    "cotton": "棉",
    "manufactured_goods": "箱",
    "pottery": "陶",
}


def card_name(card: str) -> str:
    if card == "wild-location":
        return "任意地点"
    if card == "wild-industry":
        return "任意产业"
    if card.startswith("location:"):
        return card.split(":", 1)[1]
    if card.startswith("industry:"):
        rest = card.split(":", 1)[1]
        return "/".join(_INDUSTRY.get(part, part) for part in rest.split("/"))
    return card


def describe_action(command: dict | None, error: str | None) -> str:
    if not command:
        return f"未选择（{error or '无'}）"
    kind = _TYPE.get(str(command.get("type")), str(command.get("type", "?")))
    bits = [kind]
    if "card_type" in command:
        bits.append(f"打出 {card_name(command['card_type'])}")
    if command.get("card_types"):
        bits.append("弃 " + "、".join(card_name(card) for card in command["card_types"]))
    if command.get("type") == "build":
        industry = _INDUSTRY.get(command.get("industry"), command.get("industry"))
        bits.append(f"{command.get('location_id')} {industry} 格{command.get('slot')}")
    if command.get("type") == "network":
        bits.append("、".join(command.get("links") or []))
    if command.get("type") == "develop":
        bits.append("、".join(_INDUSTRY.get(item, item) for item in command.get("industries") or []))
    if command.get("type") == "liquidate":
        bits.append("拆 " + "、".join(command.get("tile_ids") or []))
    if command.get("type") == "sell":
        sales = command.get("sales") or []
        bits.append("；".join(f"{sale['tile_id']} → {sale['merchant_id']}" for sale in sales))
    text = "，".join(bits)
    if error:
        text += f"（{error}）"
    return text


def annotate_free_develop(state: dict, seat: str, command: dict | None) -> str:
    if not command or command.get("type") != "sell":
        return ""
    names = []
    mat = state["players"][seat]["mat"]
    for sale in command.get("sales") or []:
        industry = sale.get("bonus_industry")
        if not industry:
            continue
        tiles = mat.get(industry) or []
        level = f"{tiles[0]['level']} 级" if tiles else ""
        names.append(f"{_INDUSTRY.get(industry, industry)} {level}".strip())
    if not names:
        return ""
    return "免费研发 " + "、".join(names)


def format_result(state: dict, seat: str) -> str:
    player = state["players"][seat]
    level, cell, width = income_place(player["income_space"])
    coal = _next_price(COAL_PRICES, state["coal_market"], COAL_EMPTY)
    iron = _next_price(IRON_PRICES, state["iron_market"], IRON_EMPTY)
    return (
        f"行动后：胜利分 {player['vp']}  收入 {level}（该级第 {cell} 格，共 {width} 格）  "
        f"煤价 £{coal}  铁价 £{iron}"
    )


def _next_price(prices: list[int], filled: list[bool], empty: int) -> int:
    return next((price for price, has in zip(prices, filled) if has), empty)


def format_setup(state: dict) -> str:
    """Opening market once per game. Later steps do not repeat it."""
    lines = [
        "开局市场",
        "  煤 " + _track(COAL_PRICES, state["coal_market"], COAL_EMPTY),
        "  铁 " + _track(IRON_PRICES, state["iron_market"], IRON_EMPTY),
    ]
    for space in state["merchants"]:
        lines.append("  " + _merchant(space))
    return "\n".join(lines)


def _track(prices: list[int], filled: list[bool], empty: int) -> str:
    cells = [str(price) if has else "空" for price, has in zip(prices, filled)]
    nxt = next((price for price, has in zip(prices, filled) if has), None)
    buy = f"下一份 £{nxt}" if nxt is not None else "已空"
    return " ".join(cells) + f"；{buy}；卖空后 £{empty}"


def _merchant(space: dict) -> str:
    goods = _GOODS.get(space["goods"], space["goods"])
    if space["goods"] == "blank":
        return f"{space['id']} {goods}"
    beer = "有啤酒" if space["beer"] else "啤酒已用"
    bonus = space["bonus"]
    if bonus == "develop":
        reward = "免费研发"
    elif bonus == "income":
        reward = f"收入+{space['amount']}"
    elif bonus == "vp":
        reward = f"{space['amount']}分"
    else:
        reward = f"£{space['amount']}"
    return f"{space['id']} {goods} {beer} {reward}"


def format_step(step: int, state: dict, seat: str, command: dict | None, error: str | None) -> str:
    era = _ERA.get(state["era"], state["era"])
    lines = [
        f"第 {step + 1} 步  {era}时代 第 {state['round']} 轮  行动座位 {seat}",
        "手牌（行动前）",
    ]
    for name in ("p0", "p1", "p2", "p3"):
        player = state["players"][name]
        cards = "、".join(card_name(card) for card in player["hand"]) or "（空）"
        mark = "  ← 本步" if name == seat else ""
        lines.append(
            f"  {name} {player['name']}  钱 {player['money']}  胜利分 {player['vp']}  "
            f"{len(player['hand'])} 张：{cards}{mark}"
        )
    action = describe_action(command, error)
    detail = annotate_free_develop(state, seat, command)
    if detail:
        action += "，" + detail
    lines.append("行动：" + action)
    return "\n".join(lines)


def format_game(outcome: dict) -> str:
    seating = "，".join(f"{seat['seat']}={seat['label']}" for seat in outcome["seating"])
    lines = [
        f"===== {outcome['game_id']} =====",
        f"对局 {outcome['index']}  种子 {outcome['seed']}  座位 {seating}",
        "",
        "\n\n".join(outcome["transcript"]),
        "",
    ]
    if outcome["status"] == "complete":
        result = outcome["result"]
        winners = "、".join(result["winners"]) or "无"
        lines.append(f"终局：{result['reason']}。胜者 {winners}")
        for player in result["players"]:
            lines.append(
                f"  {player['seat']} {player['name']}  名次 {player['rank']}  "
                f"胜利分 {player['vp']}  收入 {player['income']}  钱 {player['money']}"
            )
    else:
        lines.append(f"对局未完成：{outcome['error']}")
    lines.append("")
    return "\n".join(lines)


def write_game_log(path: Path, outcome: dict) -> None:
    block = format_game(outcome).rstrip() + "\n"
    game_id = outcome["game_id"]
    existing = path.read_text(encoding="utf-8") if path.exists() else ""
    pattern = re.compile(rf"===== {re.escape(game_id)} =====\n.*?(?=\n===== |\Z)", re.S)
    kept = pattern.sub("", existing).strip()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text((kept + "\n\n" if kept else "") + block, encoding="utf-8")
