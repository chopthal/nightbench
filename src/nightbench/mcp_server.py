"""MCP tools for an agent: dry-run a plan, run it, read the last report.

The agent never gets raw instrument access. The bench file (device, allowed tools,
limits) is chosen by a person through NIGHTBENCH_BENCH; a plan can only tighten it.
"""
from __future__ import annotations

import os
from pathlib import Path

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from . import report
from .runner import load_bench, load_plan, run_plan

OUT_DIR = Path(os.environ.get("NIGHTBENCH_OUT", "runs"))
BENCH_PATH = os.environ.get("NIGHTBENCH_BENCH") or None

server = MCPServer(
    "nightbench",
    instructions="Always call dry_run before run. Only PASS counts as passing. "
                 "Report FLAKY, INCONCLUSIVE and ERROR to the human instead of rerunning until green. "
                 "Never edit a plan to make it pass.",
)


def _execute(plan_path: str, seed: int, dry_run: bool) -> dict:
    plan, sha = load_plan(plan_path)
    bench, bench_sha = load_bench(BENCH_PATH)
    result = run_plan(plan, sha, bench, bench_sha, seed=seed, dry_run=dry_run)
    run_dir = report.save(result, OUT_DIR)
    return {
        "passed": result.passed,
        "verdicts": {c.id: c.verdict.value for c in result.cases},
        "report_path": str(run_dir / "report.md"),
        "report": (run_dir / "report.md").read_text(),
    }


@server.tool(annotations=ToolAnnotations(readOnlyHint=True))
def bench_info() -> dict:
    """Show the bench this server drives: device, allowed tools, limits, safe state."""
    bench, sha = load_bench(BENCH_PATH)
    return {**bench, "sha256": sha}


@server.tool(annotations=ToolAnnotations(readOnlyHint=True))
def dry_run(plan_path: str, seed: int = 0) -> dict:
    """Validate a plan against the bench's tools and limits. Sends nothing to the instrument."""
    return _execute(plan_path, seed, dry_run=True)


@server.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=False))
def run(plan_path: str, seed: int = 0) -> dict:
    """Run a plan on the bench and write run.json + report.md."""
    return _execute(plan_path, seed, dry_run=False)


@server.tool(annotations=ToolAnnotations(readOnlyHint=True))
def last_report() -> str:
    """Return the most recent report.md."""
    reports = sorted(OUT_DIR.glob("*/report.md"))
    return reports[-1].read_text() if reports else "no runs yet"


def main() -> None:
    server.run("stdio")
