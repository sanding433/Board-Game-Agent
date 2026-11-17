"""Summaries from completed games. Hidden state is not read back from the trace."""

from __future__ import annotations

import csv
import json
import math
from collections import defaultdict
from pathlib import Path

from experiment.store import Store


def compare_runs(run_dirs: list[Path]) -> str:
    """Put several finished experiments side by side."""
    lines = ["# 实验对比", "", "| 实验 | 状态 | 完成 | 失败 | 代理 | 独胜 | 平均胜利分 | 平均名次 |", "|---|---|---:|---:|---|---:|---:|---:|"]
    for run_dir in run_dirs:
        store = Store(run_dir)
        try:
            payload = json.loads(store.get_meta("run") or "{}")
            done = [game for game in store.games() if game["status"] == "complete" and game["result"]]
            failed = [game for game in store.games() if game["status"] == "failed"]
            name = payload.get("experiment_name") or run_dir.name
            status = payload.get("status") or ""
            if not done:
                lines.append(f"| {name} | {status} | 0 | {len(failed)} | | | | |")
                continue
            totals: dict[str, list] = {}
            for game in done:
                for player in game["result"]["players"]:
                    totals.setdefault(player["name"], []).append((player, game))
            for agent, rows in sorted(totals.items()):
                sole = 0
                for player, game in rows:
                    winners = game["result"]["winners"]
                    if player["seat"] in winners and len(winners) == 1:
                        sole += 1
                count = len(rows)
                mean_vp = sum(player["vp"] for player, _game in rows) / count
                mean_rank = sum(player["rank"] for player, _game in rows) / count
                lines.append(
                    f"| {name} | {status} | {len(done)} | {len(failed)} | {agent} | {sole} | {mean_vp:.2f} | {mean_rank:.2f} |"
                )
        finally:
            store.close()
    lines.append("")
    return "\n".join(lines)


def write_report(run_dir: Path) -> Path:
    store = Store(run_dir)
    try:
        text = render(store)
        _write_tables(run_dir, store)
    finally:
        store.close()
    path = run_dir / "report.md"
    path.write_text(text, encoding="utf-8")
    return path


def render(store: Store) -> str:
    games = store.games()
    done = [game for game in games if game["status"] == "complete" and game["result"]]
    failed = [game for game in games if game["status"] == "failed"]
    lines = ["# 实验汇总", ""]
    finished = len(done) + len(failed)
    failure_rate = (len(failed) / finished) if finished else 0
    lines.append(f"已完成 {len(done)} 局，失败 {len(failed)} 局，失败率 {failure_rate:.0%}。")
    if len(done) < 20:
        lines.append("已完成对局少于 20，下面的比例只描述这批样本，不报告置信区间。")
    lines.append("")
    if not done:
        lines.append("没有完成的对局。")
        return "\n".join(lines) + "\n"

    by_agent = defaultdict(list)
    by_seat = defaultdict(list)
    for game in done:
        for player in game["result"]["players"]:
            by_agent[player["name"]].append((player, game))
            by_seat[player["seat"]].append(player)

    lines.extend(
        [
            "## 代理",
            "",
            "| 代理 | 完成局数 | 独胜 | 并列第一 | 未获胜 | 平均胜利分 | 平均名次 | 名次分布 1/2/3/4 |",
            "|---|---:|---:|---:|---:|---:|---:|---|",
        ]
    )
    intervals = []
    for name in sorted(by_agent):
        rows = by_agent[name]
        sole = 0
        shared = 0
        for player, game in rows:
            winners = game["result"]["winners"]
            if player["seat"] not in winners:
                continue
            if len(winners) == 1:
                sole += 1
            else:
                shared += 1
        count = len(rows)
        losses = count - sole - shared
        mean_vp = sum(player["vp"] for player, _game in rows) / count
        mean_rank = sum(player["rank"] for player, _game in rows) / count
        ranks = [sum(1 for player, _game in rows if player["rank"] == place) for place in (1, 2, 3, 4)]
        spread = "/".join(str(item) for item in ranks)
        lines.append(
            f"| {name} | {count} | {sole} | {shared} | {losses} | {mean_vp:.2f} | {mean_rank:.2f} | {spread} |"
        )
        if count >= 20:
            low, high = _interval(sole / count, count)
            intervals.append(f"{name} 的独胜比例 95% 区间为 {low:.0%}–{high:.0%}（正态近似）。")

    if intervals:
        lines.extend(["", *intervals])

    lines.extend(["", "## 座位", "", "| 座位 | 完成局数 | 独胜 | 平均胜利分 | 平均名次 |", "|---|---:|---:|---:|---:|"])
    for seat in ("p0", "p1", "p2", "p3"):
        rows = by_seat.get(seat, [])
        if not rows:
            continue
        sole = sum(1 for game in done if game["result"]["winners"] == [seat])
        mean_vp = sum(player["vp"] for player in rows) / len(rows)
        mean_rank = sum(player["rank"] for player in rows) / len(rows)
        lines.append(f"| {seat} | {len(rows)} | {sole} | {mean_vp:.2f} | {mean_rank:.2f} |")

    lines.extend(["", "## 两两比较", "", "比较的是同一局里的胜利分，其次收入，其次现金。", ""])
    lines.append("| | " + " | ".join(sorted(by_agent)) + " |")
    lines.append("|---|" + "|".join("---:" for _ in by_agent) + "|")
    names = sorted(by_agent)
    for left in names:
        cells = []
        for right in names:
            if left == right:
                cells.append("—")
                continue
            wins = ties = losses = 0
            for game in done:
                players = {player["name"]: player for player in game["result"]["players"]}
                if left not in players or right not in players:
                    continue
                outcome = _compare(players[left], players[right])
                if outcome > 0:
                    wins += 1
                elif outcome < 0:
                    losses += 1
                else:
                    ties += 1
            cells.append(f"{wins}-{ties}-{losses}")
        lines.append(f"| {left} | " + " | ".join(cells) + " |")

    actions = store.actions()
    illegal = sum(1 for record in actions if record.get("error") == "illegal")
    timeouts = sum(1 for record in actions if record.get("error") == "timeout")
    lengths = [game["steps"] for game in done if game["steps"] is not None]
    mean_len = sum(lengths) / len(lengths) if lengths else 0
    times = [record["seconds"] for record in actions if isinstance(record.get("seconds"), (int, float))]
    mean_time = sum(times) / len(times) if times else 0
    illegal_rate = illegal / len(actions) if actions else 0
    lines.extend(
        [
            "",
            "## 过程",
            "",
            f"平均对局步数 {mean_len:.2f}。",
            f"平均决策耗时 {mean_time:.3f} 秒。",
            f"记录到的非法行动 {illegal} 次，占已记录决策的 {illegal_rate:.0%}；超时 {timeouts} 次。",
        ]
    )
    if failed:
        lines.extend(["", "## 失败对局", ""])
        for game in failed:
            lines.append(f"- 第 {game['game_index']} 局：{game['error']}")
    lines.append("")
    return "\n".join(lines)


def _write_tables(run_dir: Path, store: Store) -> None:
    games = store.games()
    with (run_dir / "games.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["game_id", "game_index", "seed", "status", "steps", "reason", "winners", "error"])
        for game in games:
            result = game["result"] or {}
            winners = result.get("winners") or []
            writer.writerow(
                [
                    game["game_id"],
                    game["game_index"],
                    game["seed"],
                    game["status"],
                    game["steps"] if game["steps"] is not None else "",
                    result.get("reason", ""),
                    " ".join(winners),
                    game["error"] or "",
                ]
            )
    with (run_dir / "players.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["game_id", "game_index", "seat", "name", "vp", "income", "money", "rank"])
        for game in games:
            result = game["result"] or {}
            for player in result.get("players") or []:
                writer.writerow(
                    [
                        game["game_id"],
                        game["game_index"],
                        player["seat"],
                        player["name"],
                        player["vp"],
                        player["income"],
                        player["money"],
                        player["rank"],
                    ]
                )
    payload = json.loads(store.get_meta("run") or "{}")
    (run_dir / "summary.json").write_text(
        json.dumps(
            {
                "schema": 1,
                "experiment_id": payload.get("experiment_id"),
                "status": payload.get("status"),
                "planned_games": payload.get("planned_games"),
                "completed_games": payload.get("completed_games"),
                "failed_games": payload.get("failed_games"),
                "commit": payload.get("commit"),
                "rules_version": payload.get("rules_version"),
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )


def _interval(rate: float, count: int) -> tuple[float, float]:
    spread = 1.96 * math.sqrt(rate * (1 - rate) / count)
    return max(0.0, rate - spread), min(1.0, rate + spread)


def _compare(left: dict, right: dict) -> int:
    a = (left["vp"], left["income"], left["money"])
    b = (right["vp"], right["income"], right["money"])
    return (a > b) - (a < b)
