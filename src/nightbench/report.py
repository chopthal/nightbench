"""Save a run as run.json + report.md. One page, newly broken cases first."""
from __future__ import annotations

import json
import platform
import subprocess
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from .runner import RunResult
from .verdict import Verdict

QUESTIONS = {
    Verdict.FLAKY: "Passed only on retry. Is the instrument or the test unstable?",
    Verdict.INCONCLUSIVE: "Nothing was judged. Should this case run, and with which checks?",
    Verdict.ERROR: "The rig broke, not the product. Fix the setup or the plan, then rerun.",
    Verdict.FAIL: "Measured wrong. Is the expected value (see source) still right?",
}


def _git_commit() -> str:
    try:
        out = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True,
                             cwd=Path(__file__).parent, timeout=5)
        return out.stdout.strip() or "unknown"
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def _previous(out_dir: Path) -> dict | None:
    """The latest real run. A dry-run judges nothing, so it is never the baseline."""
    for path in sorted(out_dir.glob("*/run.json"), reverse=True):
        data = json.loads(path.read_text())
        if not data.get("dry_run"):
            return data
    return None


def save(result: RunResult, out_dir: str | Path = "runs") -> Path:
    out_dir = Path(out_dir)
    prev = _previous(out_dir) if out_dir.exists() else None
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    run_dir = out_dir / stamp
    run_dir.mkdir(parents=True)
    meta = {"started_utc": stamp, "tool_commit": _git_commit(), "python": platform.python_version()}
    data = {"meta": meta, **asdict(result), "passed": result.passed}
    (run_dir / "run.json").write_text(json.dumps(data, indent=2, default=str))
    (run_dir / "report.md").write_text(render(result, meta, prev))
    return run_dir


def render(result: RunResult, meta: dict, prev: dict | None = None) -> str:
    counts = {v: sum(c.verdict is v for c in result.cases) for v in Verdict}
    summary = " · ".join(f"{v.value} {n}" for v, n in counts.items())
    lines = [f"# Test report: {result.plan_name}", "",
             f"**{'PASSED' if result.passed else 'NOT PASSED'}** · {summary}"
             + (" · dry-run" if result.dry_run else ""), ""]

    prev_verdicts = {c["id"]: c["verdict"] for c in (prev or {}).get("cases", [])}
    broken = [c for c in result.cases
              if prev_verdicts.get(c.id) in (Verdict.PASS, "PASS") and c.verdict is not Verdict.PASS]
    lines += ["## Newly broken since last run", ""]
    lines += [f"- `{c.id}`: PASS → {c.verdict.value} ({c.reason})" for c in broken] or [
        "- none" if prev else "- no previous run to compare"]

    lines += ["", "## Verdicts", "", "| case | verdict | attempts | reason | expected value source |",
              "|---|---|---|---|---|"]
    lines += [f"| `{c.id}` | {c.verdict.value} | {len(c.attempts)} | {c.reason} | {c.source or '—'} |"
              for c in result.cases]

    asks = [c for c in result.cases if c.verdict is not Verdict.PASS]
    lines += ["", "## Questions for a human", ""]
    lines += [f"- `{c.id}` ({c.verdict.value}): {QUESTIONS[c.verdict]}" for c in asks] or ["- none"]

    workarounds = [c for c in result.cases if len(c.attempts) > 1]
    lines += ["", "## Workarounds", ""]
    lines += [f"- `{c.id}`: retried {len(c.attempts) - 1} time(s)" for c in workarounds] or ["- none"]

    skipped = [c for c in result.cases if not c.attempts]
    lines += ["", "## Not run", ""]
    lines += [f"- `{c.id}`: {c.reason}" for c in skipped] or ["- none"]
    if result.stopped:
        lines += ["", f"**Stopped:** {result.stopped}"]

    lines += ["", "## Run info", "",
              f"- started (UTC): {meta['started_utc']}", f"- tool commit: {meta['tool_commit']}",
              f"- bench: {result.bench_name} (sha256 {result.bench_sha256[:12]})",
              f"- device: {result.device}", f"- seed: {result.seed}",
              f"- plan sha256: {result.plan_sha256[:12]}",
              f"- allowed tools: {', '.join(sorted(result.rules.tools))}",
              f"- arg limits: {'; '.join(f'{a.label or a.tool + chr(46) + a.arg} ≤ {a.max}' for a in result.rules.arg_limits) or 'none'}",
              f"- monitor: {f'{result.rules.monitor.tool} {result.rules.monitor.args} ≤ {result.rules.monitor.max}' if result.rules.monitor else 'none'}",
              f"- commands sent to device: {len(result.sent_commands)}"
              + (f" (dry-run recorded {len(result.planned_commands)})" if result.dry_run else ""), ""]
    return "\n".join(lines)
