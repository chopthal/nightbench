"""MCP tools for an agent: dry-run a plan, run it, read the last report.

The agent never gets raw instrument access. Hard limits come from the server's
environment; a plan can only tighten them.
"""
from __future__ import annotations

import os
from pathlib import Path

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from . import report
from .runner import HARD_LIMITS, load_plan, run_plan
from .safety import Limits

OUT_DIR = Path(os.environ.get("BENCH_VERDICT_OUT", "runs"))
LIMITS = Limits(
    float(os.environ.get("BENCH_VERDICT_MAX_V", HARD_LIMITS.max_voltage)),
    float(os.environ.get("BENCH_VERDICT_MAX_A", HARD_LIMITS.max_current)),
)

server = MCPServer(
    "bench-verdict",
    instructions="Always call dry_run before run. Only PASS counts as passing. "
                 "Report FLAKY, INCONCLUSIVE and ERROR to the human instead of rerunning until green.",
)


def _execute(plan_path: str, seed: int, dry_run: bool) -> dict:
    plan, sha = load_plan(plan_path)
    result = run_plan(plan, sha, seed=seed, dry_run=dry_run, hard_limits=LIMITS)
    run_dir = report.save(result, OUT_DIR)
    return {
        "passed": result.passed,
        "verdicts": {c.id: c.verdict.value for c in result.cases},
        "report_path": str(run_dir / "report.md"),
        "report": (run_dir / "report.md").read_text(),
    }


@server.tool(annotations=ToolAnnotations(readOnlyHint=True))
def dry_run(plan_path: str, seed: int = 0) -> dict:
    """Validate a plan against limits and the state machine. Sends nothing to the instrument."""
    return _execute(plan_path, seed, dry_run=True)


@server.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=False))
def run(plan_path: str, seed: int = 0) -> dict:
    """Run a plan on the (simulated) instrument and write run.json + report.md."""
    return _execute(plan_path, seed, dry_run=False)


@server.tool(annotations=ToolAnnotations(readOnlyHint=True))
def last_report() -> str:
    """Return the most recent report.md."""
    reports = sorted(OUT_DIR.glob("*/report.md"))
    return reports[-1].read_text() if reports else "no runs yet"


def main() -> None:
    server.run("stdio")
