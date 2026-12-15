"""Local or server entry for Birmingham self-play training."""

from __future__ import annotations

import argparse
import random
from pathlib import Path

from train.features import ACTION_DIM, FEATURE_VERSION, STATE_DIM


def _torch():
    try:
        import torch
    except ImportError as exc:
        raise SystemExit(
            '还没有 PyTorch。在要训练的机器上执行 py -3.12 -m pip install -e ".[train]"'
        ) from exc
    return torch


def resolve_device(name: str) -> str:
    torch = _torch()
    if name == "auto":
        return "cuda" if torch.cuda.is_available() else "cpu"
    if name == "cuda" and not torch.cuda.is_available():
        raise SystemExit("这台机器没有可用的 CUDA。")
    if name not in {"cpu", "cuda"}:
        raise SystemExit("device 只能是 auto、cpu 或 cuda")
    return name


def _net_chooser(net, device: str, temperature: float, seed: int):
    from train.model import select_index

    rng = random.Random(seed)

    def choose(state, actions) -> int:
        return select_index(net, state, actions, temperature, device, rng)

    return choose


def run_iterations(args, device: str) -> Path:
    from train.loop import train_steps
    from train.model import PolicyValue, save_checkpoint
    from train.selfplay import play_game

    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    net = PolicyValue(hidden=args.hidden).to(device)
    last = out / "checkpoint.pt"
    for iteration in range(1, args.iterations + 1):
        samples = []
        for game_index in range(args.games):
            seed = args.seed + (iteration - 1) * args.games + game_index
            choose = _net_chooser(net, device, args.temperature, seed)
            decisions, result = play_game(choose, seed)
            samples.extend(decisions)
            winners = "、".join(result["winners"]) or "无"
            print(f"第 {iteration} 轮 第 {game_index + 1} 局 种子 {seed} 步数 {len(decisions)} 胜者 {winners}")
        stats = train_steps(
            net,
            samples,
            device,
            steps=args.train_steps,
            batch_size=args.batch,
            lr=args.lr,
            seed=args.seed + iteration,
        )
        save_checkpoint(last, net, iteration)
        print(
            f"第 {iteration} 轮更新 {args.train_steps} 步 "
            f"loss {stats['loss']:.4f} policy {stats['policy']:.4f} value {stats['value']:.4f}"
        )
        print(f"检查点 {last}")
    return last


def run_eval(checkpoint: Path, games: int, seed: int, device: str) -> None:
    from experiment.agents import HeuristicAgent
    from train.agent import NetAgent
    from train.reward import seat_rewards
    from train.selfplay import play_match

    net = NetAgent(str(checkpoint), device)
    heuristic = HeuristicAgent()

    def choose(view, legal):
        if view["you"] == "p0":
            return net.choose(view, legal)
        return heuristic.choose(view, legal)

    for index in range(games):
        game_seed = seed + 10_000 + index
        result = play_match(choose, game_seed)
        rewards = seat_rewards(result)
        row = next(player for player in result["players"] if player["seat"] == "p0")
        print(
            f"评估种子 {game_seed} 网络座位 p0 名次 {row['rank']} "
            f"胜利分 {row['vp']} 奖励 {rewards['p0']:.3f}"
        )


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="train")
    sub = parser.add_subparsers(dest="cmd", required=True)

    smoke = sub.add_parser("smoke", help="在本机用 CPU 走完一局自我对弈和几次更新")
    smoke.add_argument("--games", type=int, default=1)
    smoke.add_argument("--iterations", type=int, default=1)
    smoke.add_argument("--train-steps", type=int, default=4)
    smoke.add_argument("--batch", type=int, default=32)
    smoke.add_argument("--lr", type=float, default=1e-3)
    smoke.add_argument("--hidden", type=int, default=128)
    smoke.add_argument("--temperature", type=float, default=1.0)
    smoke.add_argument("--device", default="cpu")
    smoke.add_argument("--seed", type=int, default=1)
    smoke.add_argument("--out", type=Path, default=Path("train/runs/smoke"))
    smoke.add_argument("--eval", type=int, default=0)

    run = sub.add_parser("run", help="自我对弈并更新。有 CUDA 时 --device auto 会用 GPU")
    run.add_argument("--games", type=int, default=8)
    run.add_argument("--iterations", type=int, default=5)
    run.add_argument("--train-steps", type=int, default=40)
    run.add_argument("--batch", type=int, default=64)
    run.add_argument("--lr", type=float, default=1e-3)
    run.add_argument("--hidden", type=int, default=256)
    run.add_argument("--temperature", type=float, default=1.0)
    run.add_argument("--device", default="auto")
    run.add_argument("--seed", type=int, default=1)
    run.add_argument("--out", type=Path, default=Path("train/runs/run"))
    run.add_argument("--eval", type=int, default=0)

    args = parser.parse_args(argv)
    if args.games < 1 or args.iterations < 1 or args.train_steps < 1:
        raise SystemExit("对局数、轮数和更新步数都至少为 1")
    if args.eval < 0:
        raise SystemExit("评估局数不能为负")
    device = resolve_device(args.device)
    print(f"特征版本 {FEATURE_VERSION} 局面 {STATE_DIM} 着法 {ACTION_DIM} 设备 {device}")
    checkpoint = run_iterations(args, device)
    if args.eval:
        run_eval(checkpoint, args.eval, args.seed, device)


if __name__ == "__main__":
    main()
