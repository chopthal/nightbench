from __future__ import annotations

import argparse
import sys

from . import report
from .runner import load_bench, load_plan, run_plan


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="nightbench")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="run a test plan and write a report")
    r.add_argument("plan")
    r.add_argument("--seed", type=int, default=0)
    r.add_argument("--out", default="runs")
    r.add_argument("--bench", help="bench file (device, allowed tools, limits); default: built-in simulator")
    r.add_argument("--dry-run", action="store_true", help="validate and record commands, send nothing")
    sub.add_parser("mcp", help="start the MCP server on stdio")
    args = p.parse_args(argv)

    if args.cmd == "mcp":
        from .mcp_server import main as serve
        serve()
        return 0

    plan, sha = load_plan(args.plan)
    bench, bench_sha = load_bench(args.bench)
    result = run_plan(plan, sha, bench, bench_sha, seed=args.seed, dry_run=args.dry_run)
    run_dir = report.save(result, args.out)
    print((run_dir / "report.md").read_text())
    print(f"saved: {run_dir}")
    return 0 if result.passed else 1


if __name__ == "__main__":
    sys.exit(main())
