"""Five verdicts. Only PASS counts as passing (handbook ch.6)."""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class Verdict(str, Enum):
    PASS = "PASS"                  # passed on the first attempt
    FAIL = "FAIL"                  # the product was measured wrong and never passed
    FLAKY = "FLAKY"                # passed only after a retry
    INCONCLUSIVE = "INCONCLUSIVE"  # nothing was judged: no checks, dry-run, or not run
    ERROR = "ERROR"                # the rig or environment broke, never a measured wrong value


@dataclass
class Attempt:
    checks_passed: int = 0
    failures: list[str] = field(default_factory=list)
    error: str | None = None

    @property
    def passed(self) -> bool:
        return self.error is None and not self.failures and self.checks_passed > 0


def judge(attempts: list[Attempt], n_checks: int, not_run_reason: str | None = None) -> tuple[Verdict, str]:
    if not_run_reason:
        return Verdict.INCONCLUSIVE, not_run_reason
    if n_checks == 0:
        if attempts and attempts[-1].error:
            return Verdict.ERROR, attempts[-1].error
        return Verdict.INCONCLUSIVE, "case has no checks, so nothing was judged"
    if not attempts:
        return Verdict.INCONCLUSIVE, "no attempt was made"
    if attempts[0].passed:
        return Verdict.PASS, "passed on the first attempt"
    for i, a in enumerate(attempts[1:], start=2):
        if a.passed:
            first = attempts[0].error or "; ".join(attempts[0].failures)
            return Verdict.FLAKY, f"passed on attempt {i}; attempt 1: {first}"
    measured_wrong = [a for a in attempts if a.error is None and a.failures]
    if measured_wrong:
        return Verdict.FAIL, "; ".join(measured_wrong[-1].failures)
    return Verdict.ERROR, attempts[-1].error or "unknown error"
