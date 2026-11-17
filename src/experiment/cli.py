"""Command line for serial Birmingham experiments."""

from __future__ import annotations

import argparse
from pathlib import Path

from experiment.report import compare_runs, write_report
from experiment.runner import run_config


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="experiment")
    sub = parser.add_subparsers(dest="cmd", required=True)
    run = sub.add_parser("run", help="运行或续跑一批串行对局")
    run.add_argument("config", type=Path)
    run.add_argument("--run-dir", type=Path)
    report = sub.add_parser("report", help="根据已保存的对局写汇总")
    report.add_argument("run_dir", type=Path)
    compare = sub.add_parser("compare", help="把几次实验的结果放在一起")
    compare.add_argument("run_dirs", type=Path, nargs="+")
    args = parser.parse_args(argv)
    if args.cmd == "compare":
        print(compare_runs(args.run_dirs), end="")
        return
    if args.cmd == "run":
        run_dir = run_config(args.config, args.run_dir)
        path = write_report(run_dir)
        print(f"结果目录 {run_dir}")
        print(f"汇总 {path}")
        return
    path = write_report(args.run_dir)
    print(f"汇总 {path}")
