"""Play Birmingham batches. One failed game stays recorded; later games still run."""

from __future__ import annotations

import copy
import json
import os
import platform
import subprocess
import sys
import threading
import time
import uuid
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

from birmingham import __version__ as RULES_VERSION
from birmingham.command import Illegal

from experiment.agents import build_agent
from experiment.env import BirminghamEnv
from experiment.store import Store
from experiment.transcript import format_result, format_setup, format_step, write_game_log

MAX_CONCURRENCY = 4


class AgentFailure(Exception):
    def __init__(self, kind: str, detail: str) -> None:
        super().__init__(detail)
        self.kind = kind
        self.detail = detail


def load_config(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("game") != "birmingham":
        raise ValueError("这一版只接伯明翰")
    agents = data.get("agents")
    if not isinstance(agents, list) or len(agents) != 4:
        raise ValueError("伯明翰实验需要 4 个代理")
    if int(data.get("games", 0)) < 1:
        raise ValueError("对局数至少为 1")
    if data.get("seat_rotation", "cycle") not in {"cycle", "fixed"}:
        raise ValueError("座位策略只能是 cycle 或 fixed")
    concurrency = int(data.get("concurrency", 1))
    if concurrency < 1 or concurrency > MAX_CONCURRENCY:
        raise ValueError(f"concurrency 必须在 1 到 {MAX_CONCURRENCY} 之间，默认 1")
    if data.get("on_error", "record") != "record":
        raise ValueError("本阶段的失败策略只有 record：记下该局并继续后面的对局")
    if data.get("log_level", "info") not in {"debug", "info", "warning"}:
        raise ValueError("log_level 只能是 debug、info 或 warning")
    return data


def git_commit(root: Path) -> str:
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            cwd=root,
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def run_config(path: Path, run_dir: Path | None = None) -> Path:
    root = Path(__file__).resolve().parents[2]
    store: Store | None = None
    if run_dir is not None and (run_dir / "meta.sqlite").exists():
        store = Store(run_dir)
        saved = store.get_meta("run")
        config = None if saved is None else json.loads(saved)["config"]
    else:
        config = None
    if config is None:
        config = load_config(path)
        if run_dir is None:
            output = config.get("output")
            if output:
                run_dir = Path(output)
            else:
                stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
                run_dir = root / "experiments" / "runs" / f"{config.get('name', 'experiment')}-{stamp}"
        if store is None:
            store = Store(run_dir)
        store.init_run(
            {
                "schema": 1,
                "experiment_id": uuid.uuid4().hex,
                "experiment_name": config.get("name", "experiment"),
                "description": config.get("description", ""),
                "control": config.get("control", ""),
                "game_id": "birmingham",
                "game": "birmingham",
                "rules_version": RULES_VERSION,
                "commit": git_commit(root),
                "config": config,
                "config_path": str(path),
                "planned_games": int(config["games"]),
                "completed_games": 0,
                "failed_games": 0,
                "status": "running",
                "started_at": _now(),
                "finished_at": None,
                "environment": {
                    "python": sys.version.split()[0],
                    "platform": platform.platform(),
                },
                "log_level": config.get("log_level", "info"),
                "concurrency": int(config.get("concurrency", 1)),
            }
        )
    assert store is not None and run_dir is not None
    try:
        _run_pending(config, store, run_dir)
        _refresh_run(config, store)
    finally:
        store.close()
    return run_dir


def _run_pending(config: dict, store: Store, run_dir: Path) -> None:
    experiment_id = json.loads(store.get_meta("run") or "{}").get("experiment_id", "unknown")
    pending = []
    for index in range(int(config["games"])):
        if store.game_status(index) in {"complete", "failed"}:
            continue
        seating = _seating(config, index)
        game_id = f"{experiment_id}-{index:04d}"
        store.begin_game(index, game_id, int(config.get("seed", 1)) + index, seating, _now())
        pending.append(index)
    if not pending:
        return
    workers = min(int(config.get("concurrency", 1)), len(pending))
    level = config.get("log_level", "info")
    if workers == 1:
        for index in pending:
            _commit(store, run_dir, play_one(config, index, experiment_id, level), level)
        return
    src = str(Path(__file__).resolve().parents[1])
    os.environ["PYTHONPATH"] = src + os.pathsep + os.environ.get("PYTHONPATH", "")
    with ProcessPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(play_one, config, index, experiment_id, level): index for index in pending}
        for future in as_completed(futures):
            index = futures[future]
            try:
                outcome = future.result()
            except Exception as exc:
                store.finish_game(index, "failed", 0, None, f"{type(exc).__name__}: {exc}", _now())
                _log(level, f"对局 {index} 失败：{type(exc).__name__}: {exc}", failure=True)
                continue
            _commit(store, run_dir, outcome, level)


def play_one(config: dict, index: int, experiment_id: str, log_level: str = "warning") -> dict:
    """Play one game and return records. Safe to run in a child process."""
    seed = int(config.get("seed", 1)) + index
    seating = _seating(config, index)
    names = [seat["label"] for seat in seating]
    agents = {seat["seat"]: build_agent(seat["spec"], index, position) for position, seat in enumerate(seating)}
    game_id = f"{experiment_id}-{index:04d}"
    timeout = config.get("timeout_seconds")
    env = BirminghamEnv(names, seed)
    actions: list[dict] = []
    transcript: list[str] = [format_setup(env.state)]
    steps = 0
    try:
        while not env.over:
            if steps >= int(config.get("max_steps", 400)):
                raise AgentFailure("step_limit", "超过步数上限")
            seat = env.current()
            view = env.view(seat)
            legal = env.legal_actions(seat)
            if not legal:
                raise AgentFailure("no_legal", "没有合法行动")
            began = time.perf_counter()
            try:
                choice = _choose(agents[seat], view, legal, None if timeout is None else float(timeout))
            except AgentFailure as exc:
                if exc.kind == "timeout":
                    actions.append(
                        _action_record(
                            experiment_id, game_id, index, steps, seat, agents[seat], view, legal,
                            None, time.perf_counter() - began, False, "timeout",
                        )
                    )
                    _note(transcript, log_level, steps, env.state, seat, None, "timeout")
                raise
            elapsed = time.perf_counter() - began
            record = _action_record(
                experiment_id, game_id, index, steps, seat, agents[seat], view, legal,
                choice, elapsed, True, None,
            )
            if _canonical(choice) not in {_canonical(item) for item in legal}:
                record["ok"] = False
                record["error"] = "illegal"
                actions.append(record)
                _note(transcript, log_level, steps, env.state, seat, choice, "illegal")
                raise AgentFailure("illegal", "代理提交了合法集合之外的行动")
            text = format_step(steps, env.state, seat, choice, None)
            env.step(choice)
            text += "\n" + format_result(env.state, seat)
            transcript.append(text)
            if log_level in {"info", "debug"}:
                print(text, flush=True)
                print(flush=True)
            actions.append(record)
            steps += 1
        return _outcome(
            index, game_id, seed, seating, steps, "complete", None, env.result(), actions, transcript, env.state
        )
    except AgentFailure as exc:
        return _outcome(
            index, game_id, seed, seating, steps, "failed", f"{exc.kind}: {exc.detail}", None, actions, transcript, env.state
        )
    except Illegal as exc:
        return _outcome(
            index, game_id, seed, seating, steps, "failed", f"engine: {exc}", None, actions, transcript, env.state
        )
    except Exception as exc:
        return _outcome(
            index, game_id, seed, seating, steps, "failed", f"{type(exc).__name__}: {exc}", None, actions, transcript, env.state
        )


def _note(transcript: list[str], log_level: str, step: int, state: dict, seat: str, command, error: str | None) -> None:
    text = format_step(step, state, seat, command, error)
    transcript.append(text)
    if log_level in {"info", "debug"}:
        print(text, flush=True)
        print(flush=True)


def _outcome(index, game_id, seed, seating, steps, status, error, result, actions, transcript, state) -> dict:
    return {
        "index": index,
        "game_id": game_id,
        "seed": seed,
        "seating": seating,
        "steps": steps,
        "status": status,
        "error": error,
        "result": result,
        "actions": actions,
        "transcript": transcript,
        "final_state": state,
        "finished": _now(),
    }


def _commit(store: Store, run_dir: Path, outcome: dict, level: str) -> None:
    for record in outcome["actions"]:
        if level == "debug":
            chosen = record.get("chosen") or {}
            _log(level, f"  {record['game_id']} {record['seat']} {chosen.get('type', record.get('error'))}")
        store.append_action(record)
    write_game_log(run_dir / "steps.log", outcome)
    controller = run_dir / "controller"
    controller.mkdir(parents=True, exist_ok=True)
    (controller / f"{outcome['game_id']}.json").write_text(
        json.dumps(outcome["final_state"], ensure_ascii=False),
        encoding="utf-8",
    )
    store.finish_game(
        outcome["index"],
        outcome["status"],
        outcome["steps"],
        outcome["result"],
        outcome["error"],
        outcome["finished"],
    )
    if outcome["status"] == "complete":
        winners = ", ".join(outcome["result"]["winners"])
        _log(level, f"对局 {outcome['index']} 完成，{outcome['steps']} 步，胜者 {winners}")
    else:
        _log(level, f"对局 {outcome['index']} 失败：{outcome['error']}", failure=True)


def _log(level: str, message: str, failure: bool = False) -> None:
    if level == "warning" and not failure:
        return
    print(message, flush=True)


def _choose(agent, view: dict, legal: list[dict], timeout: float | None):
    view = copy.deepcopy(view)
    legal = copy.deepcopy(legal)

    def call():
        return agent.choose(view, legal)

    if timeout is None:
        return call()
    box: dict = {}

    def run() -> None:
        try:
            box["value"] = call()
        except Exception as exc:
            box["error"] = exc

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    thread.join(timeout)
    if thread.is_alive():
        raise AgentFailure("timeout", "代理超时")
    if "error" in box:
        raise box["error"]
    return box["value"]


def _seating(config: dict, game_index: int) -> list[dict]:
    specs = config["agents"]
    shift = game_index if config.get("seat_rotation", "cycle") == "cycle" else 0
    seating = []
    for position in range(4):
        spec = specs[(position + shift) % 4]
        seating.append(
            {
                "seat": f"p{position}",
                "label": f"{spec['name']}#{(position + shift) % 4}",
                "spec": spec,
            }
        )
    return seating


def _refresh_run(config: dict, store: Store) -> None:
    games = store.games()
    completed = sum(1 for game in games if game["status"] == "complete")
    failed = sum(1 for game in games if game["status"] == "failed")
    running = sum(1 for game in games if game["status"] == "running")
    planned = int(config["games"])
    if running or completed + failed < planned:
        status = "partial"
    elif failed:
        status = "finished_with_failures"
    else:
        status = "complete"
    store.update_run(
        planned_games=planned,
        completed_games=completed,
        failed_games=failed,
        status=status,
        finished_at=None if status == "partial" else _now(),
    )


def _action_record(experiment_id, game_id, index, step, seat, agent, view, legal, chosen, elapsed, ok, error) -> dict:
    return {
        "schema": 1,
        "experiment_id": experiment_id,
        "game_id": game_id,
        "game_index": index,
        "step": step,
        "seat": seat,
        "agent": agent.describe(),
        "view": view,
        "legal": legal,
        "chosen": chosen,
        "seconds": round(elapsed, 6),
        "ok": ok,
        "error": error,
    }


def _canonical(command: dict) -> str:
    return json.dumps(command, ensure_ascii=False, sort_keys=True)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()
