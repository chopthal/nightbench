"""Load a YAML test plan, run it against a guarded instrument, judge each case."""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from .safety import GuardedPSU, InterlockError, InterlockTrip, Limits, StateError
from .sim import DeviceTimeout, Faults, SimPSU
from .verdict import Attempt, Verdict, judge

HARD_LIMITS = Limits(max_voltage=30.0, max_current=3.0)
STEP_NAMES = {"set_voltage", "output_on", "output_off", "check"}


@dataclass
class CaseResult:
    id: str
    verdict: Verdict
    reason: str
    attempts: list[Attempt] = field(default_factory=list)
    source: str = ""


@dataclass
class RunResult:
    plan_name: str
    plan_sha256: str
    seed: int
    dry_run: bool
    device: str
    limits: Limits
    cases: list[CaseResult]
    planned_commands: list[str]
    sent_commands: list[str]
    stopped: str | None = None

    @property
    def passed(self) -> bool:
        return bool(self.cases) and all(c.verdict is Verdict.PASS for c in self.cases)


def load_plan(path: str | Path) -> tuple[dict, str]:
    raw = Path(path).read_bytes()
    plan = yaml.safe_load(raw)
    _validate(plan)
    return plan, hashlib.sha256(raw).hexdigest()


def _validate(plan: dict) -> None:
    if not isinstance(plan, dict) or not plan.get("cases"):
        raise ValueError("plan needs a non-empty 'cases' list")
    for case in plan["cases"]:
        if "id" not in case:
            raise ValueError(f"case without id: {case}")
        for step in case.get("steps", []):
            name = step if isinstance(step, str) else next(iter(step))
            if name not in STEP_NAMES:
                raise ValueError(f"case {case['id']}: unknown step '{name}'; use one of {sorted(STEP_NAMES)}")


def _checks(case: dict) -> list[dict]:
    return [s["check"] for s in case.get("steps", []) if isinstance(s, dict) and "check" in s]


def _run_attempt(psu: GuardedPSU, case: dict) -> Attempt:
    attempt = Attempt()
    try:
        for step in case.get("steps", []):
            name, arg = (step, None) if isinstance(step, str) else next(iter(step.items()))
            if name == "set_voltage":
                psu.set_voltage(float(arg))
            elif name == "output_on":
                psu.output_on()
            elif name == "output_off":
                psu.output_off()
            elif name == "check":
                value = psu.measure(arg["measure"])
                if value is None:
                    continue
                if abs(value - arg["expect"]) <= arg["tol"]:
                    attempt.checks_passed += 1
                else:
                    attempt.failures.append(
                        f"{arg['measure']} {value:.4f}, expected {arg['expect']} ± {arg['tol']}")
    except (DeviceTimeout, StateError, InterlockError) as e:
        attempt.error = f"{type(e).__name__}: {e}"
    finally:
        if psu.state == "ON":
            psu.output_off()
    return attempt


def run_plan(plan: dict, plan_sha256: str = "", seed: int = 0, dry_run: bool = False,
             hard_limits: Limits = HARD_LIMITS) -> RunResult:
    dev_cfg = plan.get("device", {})
    device = SimPSU(serial=dev_cfg.get("serial", "SIM-0001"), load_ohm=dev_cfg.get("load_ohm", 100.0),
                    seed=seed)
    limits = hard_limits.narrow(plan.get("limits"))
    psu = GuardedPSU(device, limits, dry_run=dry_run)
    retries = int(plan.get("retries", 2))
    result = RunResult(plan.get("name", "unnamed"), plan_sha256, seed, dry_run,
                       f"{device.model} {device.serial}", limits, [], psu.planned, device.log)

    for case in plan["cases"]:
        device.apply_faults(Faults.from_dict({**plan.get("faults", {}), **case.get("faults", {})}))
        n_checks = len(_checks(case))
        cr = CaseResult(case["id"], Verdict.INCONCLUSIVE, "", source=case.get("source", ""))
        not_run = None
        if result.stopped:
            not_run = f"not run: {result.stopped}"
        elif dry_run:
            attempt = _run_attempt(psu, case)
            if attempt.error:
                cr.attempts.append(attempt)
            else:
                not_run = "dry-run: commands recorded, nothing sent"
        else:
            for _ in range(1 + retries):
                try:
                    attempt = _run_attempt(psu, case)
                except InterlockTrip as e:
                    cr.attempts.append(Attempt(error=f"InterlockTrip: {e}"))
                    result.stopped = f"run stopped after interlock trip in case {case['id']}"
                    break
                cr.attempts.append(attempt)
                if attempt.passed or n_checks == 0 or (attempt.error or "").startswith(("InterlockError", "StateError")):
                    break
        if cr.attempts and (cr.attempts[-1].error or "").startswith("InterlockTrip"):
            cr.verdict, cr.reason = Verdict.ERROR, cr.attempts[-1].error
        else:
            cr.verdict, cr.reason = judge(cr.attempts, n_checks, not_run)
        result.cases.append(cr)
    return result
