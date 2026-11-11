"""Hot-seat CLI. Humans and agents submit the same JSON command."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from birmingham.command import Illegal
from birmingham.data import COAL_EMPTY, COAL_PRICES, IRON_EMPTY, IRON_PRICES
from birmingham.engine import apply, current_seat, new_game, player_view


def main() -> None:
    parser = argparse.ArgumentParser(prog="birmingham")
    sub = parser.add_subparsers(dest="cmd", required=True)
    new = sub.add_parser("new")
    new.add_argument("--seed", type=int, default=1)
    new.add_argument("--save", type=Path, default=Path("saves") / "current.json")
    new.add_argument("names", nargs=4)
    show = sub.add_parser("show")
    show.add_argument("--save", type=Path, default=Path("saves") / "current.json")
    play = sub.add_parser("play")
    play.add_argument("--save", type=Path, default=Path("saves") / "current.json")
    args = parser.parse_args()
    if args.cmd == "new":
        state = new_game(list(args.names), args.seed)
        _write(args.save, state)
        repl(state, args.save)
        return
    state = json.loads(args.save.read_text(encoding="utf-8"))
    if args.cmd == "show":
        _print_view(state)
        return
    repl(state, args.save)


def repl(state: dict, path: Path, read=input) -> dict:
    """Read one JSON command per line from the person at the keyboard."""
    previous = None
    while not state["over"]:
        seat = current_seat(state)
        if seat != previous:
            if previous is not None:
                os.system("cls" if os.name == "nt" else "clear")
            name = state["players"][seat]["name"]
            read(f"轮到 {name}（{seat}）。回车后显示手牌。")
            os.system("cls" if os.name == "nt" else "clear")
            previous = seat
        _print_view(state)
        try:
            line = read("> ").strip()
        except EOFError:
            break
        if line in {"quit", "exit", "q"}:
            break
        if line in {"市场", "market"}:
            print(format_market(state))
            continue
        if not line:
            continue
        try:
            command = json.loads(line)
            state = apply(state, command)
        except json.JSONDecodeError:
            print("这不是一条 JSON 指令")
            continue
        except Illegal as exc:
            print(f"非法: {exc}")
            continue
        _write(path, state)
    if state["over"]:
        _print_view(state)
    _write(path, state)
    return state


def _write(path: Path, state: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def _print_view(state: dict) -> None:
    if state["over"]:
        names = [state["players"][seat]["name"] for seat in state["winners"]]
        print("终局: " + "、".join(names))
        return
    seat = current_seat(state)
    view = player_view(state, seat)
    print(f"轮到 {view['name']}（{seat}） {view['era']} 第 {view['round']} 轮，剩余 {view['actions_left']} 个行动")
    print(f"钱 {view['money']}  胜利分 {view['vp']}  收入 {view['income']}")
    if state["log"]:
        print("已发生的行动:")
        for entry in state["log"]:
            print("  " + format_action(state, entry))
    print("手牌: " + "、".join(view["hand"]))
    if view["tiles"]:
        print("棋盘:")
        for tile in view["tiles"]:
            if tile["flipped"]:
                status = "已翻面"
            elif tile["cubes"]:
                status = f"剩余{tile['cubes']}"
            else:
                status = "未翻面"
            print(
                f"  {tile['id']} {tile['owner']} {tile['industry']}{tile['level']} "
                f"@ {tile['location']}/{tile['slot']} {status}"
            )
    if view["links"]:
        print("线路: " + "、".join(f"{link}={owner}" for link, owner in view["links"].items()))


_GOODS = {
    "blank": "空白",
    "any": "任意货物",
    "cotton": "棉",
    "manufactured_goods": "制造",
    "pottery": "陶",
}


def format_action(state: dict, entry: dict) -> str:
    name = state["players"][entry["seat"]]["name"]
    action = entry["action"]
    kind = action["type"]
    if kind == "build":
        return f"{name} 建造 {action['industry']}，{action['location_id']} 第 {action['slot']} 格，打出 {action['card_type']}"
    if kind == "network":
        return f"{name} 连接 {'、'.join(action['links'])}，打出 {action['card_type']}"
    if kind == "develop":
        return f"{name} 研发 {'、'.join(action['industries'])}，打出 {action['card_type']}"
    if kind == "sell":
        sold = "、".join(f"{sale['tile_id']} 卖给 {sale['merchant_id']}" for sale in action["sales"])
        return f"{name} 出售 {sold}，打出 {action['card_type']}"
    if kind == "loan":
        return f"{name} 贷款，打出 {action['card_type']}"
    if kind == "scout":
        return f"{name} 侦查，弃掉 {'、'.join(action['card_types'])}"
    return f"{name} 跳过，打出 {action['card_type']}"


def format_market(state: dict) -> str:
    lines = ["煤市场"]
    for price, filled in zip(COAL_PRICES, state["coal_market"]):
        lines.append(f"  £{price} {'有' if filled else '空'}")
    lines.append(f"  卖空后每份 £{COAL_EMPTY}")
    lines.append("铁市场")
    for price, filled in zip(IRON_PRICES, state["iron_market"]):
        lines.append(f"  £{price} {'有' if filled else '空'}")
    lines.append(f"  卖空后每份 £{IRON_EMPTY}")
    lines.append("商人")
    for space in state["merchants"]:
        goods = _GOODS.get(space["goods"], space["goods"])
        if space["goods"] == "blank":
            lines.append(f"  {space['id']} {goods}")
            continue
        beer = "有啤酒" if space["beer"] else "啤酒已用"
        bonus = _bonus(space)
        lines.append(f"  {space['id']} {goods} {beer} {bonus}")
    return "\n".join(lines)


def _bonus(space: dict) -> str:
    amount = space["amount"]
    if space["bonus"] == "vp":
        return f"{amount}分"
    if space["bonus"] == "develop":
        return "免费研发"
    if space["bonus"] == "income":
        return f"收入+{amount}"
    return f"£{amount}"
