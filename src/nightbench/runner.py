"""Load a bench and a test plan, run the plan through the guard, judge each case."""
from __future__ import annotations

import hashlib
import shutil
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from .devices import DeviceError, MCPDevice, PythonDevice
from .safety import Guard, InterlockError, InterlockTrip, Rules, read_number
from .sim import Faults, SimPSU
from .verdict import Attempt, Verdict, judge

STEP_NAMES = {"call", "wait", "check"}
BUILTIN_BENCH = Path(__file__).parent / "benches" / "sim-psu.yaml"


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
    bench_name: str
    bench_sha256: str
    seed: int
    dry_run: bool
    device: str
    rules: Rules
    cases: list[CaseResult]
    planned_commands: list[str]
    sent_commands: list[str]
    stopped: str | None = None

    @property
    def passed(self) -> bool:
        return bool(self.cases) and all(c.verdict is Verdict.PASS for c in self.cases)


def _load(path: str | Path) -> tuple[dict, str]:
    raw = Path(path).read_bytes()
    return yaml.safe_load(raw), hashlib.sha256(raw).hexdigest()


def load_plan(path: str | Path) -> tuple[dict, str]:
    plan, sha = _load(path)
    if not isinstance(plan, dict) or not plan.get("cases"):
        raise ValueError("plan needs a non-empty 'cases' list")
    for case in plan["cases"]:
        if "id" not in case:
            raise ValueError(f"case without id: {case}")
        for step in case.get("steps", []):
            name = next(iter(step)) if isinstance(step, dict) else step
            if name not in STEP_NAMES:
                raise ValueError(f"case {case['id']}: unknown step '{name}'; use one of {sorted(STEP_NAMES)}")
    return plan, sha


def load_bench(path: str | Path | None = None) -> tuple[dict, str]:
    path = Path(path or BUILTIN_BENCH)
    bench, sha = _load(path)
    bench["_dir"] = str(path.resolve().parent)
    for key in ("name", "device", "tools"):
        if key not in bench:
            raise ValueError(f"bench file needs '{key}'")
    return bench, sha


def _resolve(command: str) -> str:
    local = Path(sys.executable).parent / command
    return str(local) if local.exists() else (shutil.which(command) or command)


def open_device(bench: dict, seed: int):
    dev = bench["device"]
    if dev.get("builtin") == "sim-psu":
        return SimPSU(serial=dev.get("serial", "SIM-0001"), load_ohm=dev.get("load_ohm", 100.0), seed=seed)
    if "mcp" in dev:
        m = dev["mcp"]
        device = MCPDevice(_resolve(m["command"]), m.get("args"), m.get("env"), ok_field=dev.get("ok_field"))
    elif "python" in dev:
        path = dev.get("path")
        if path:
            path = str((Path(bench.get("_dir", ".")) / path).resolve())
        device = PythonDevice(dev["python"], dev.get("kwargs"), path)
    else:
        raise ValueError("bench device needs 'builtin: sim-psu', 'mcp: {command, args}' or 'python: module:Class'")
    missing = set(bench["tools"]) - device.tool_names
    if missing:
        device.close()
        raise DeviceError(f"bench allows tools the device does not have: {sorted(missing)}")
    return device


def _describe(identity: dict) -> str:
    parts = [str(identity[k]) for k in ("manufacturer", "model", "serial") if k in identity]
    return " ".join(parts) if parts else str(identity)[:120]


def _run_attempt(guard: Guard, case: dict, dry_run: bool) -> Attempt:
    attempt = Attempt()
    try:
        for step in case.get("steps", []):
            (name, arg), = step.items()
            if name == "call":
                guard.call(arg["tool"], arg.get("args", {}), watch=True)
            elif name == "wait":
                if not dry_run:
                    time.sleep(float(arg))
            elif name == "check":
                data = guard.call(arg["tool"], arg.get("args", {}))
                if data is None:
                    continue
                value = read_number(data, arg.get("field", "value"))
                if abs(value - arg["expect"]) <= arg["tol"]:
                    attempt.checks_passed += 1
                else:
                    attempt.failures.append(
                        f"{arg['tool']} {arg.get('args', {})} read {value:.6g}, expected {arg['expect']} ± {arg['tol']}")
    except (DeviceError, InterlockError, ValueError) as e:
        attempt.error = f"{type(e).__name__}: {e}"
    return attempt


def run_plan(plan: dict, plan_sha256: str = "", bench: dict | None = None, bench_sha256: str = "",
             seed: int = 0, dry_run: bool = False) -> RunResult:
    if bench is None:
        bench, bench_sha256 = load_bench()
    rules = Rules.from_bench(bench).narrow(plan.get("limits"))
    device = None if dry_run else open_device(bench, seed)
    uses_faults = "faults" in plan or any("faults" in c for c in plan["cases"])
    if device is not None and uses_faults and not hasattr(device, "apply_faults"):
        device.close()
        raise ValueError("faults only work with the built-in simulator bench")
    guard = Guard(device, rules, dry_run=dry_run)
    retries = int(plan.get("retries", 2))
    result = RunResult(plan.get("name", "unnamed"), plan_sha256, bench["name"], bench_sha256, seed, dry_run,
                       bench["name"], rules, [], guard.planned, getattr(device, "log", []))
    try:
        if device is not None and "identify" in bench:
            ident = bench["identify"]
            result.device = _describe(guard.call(ident["tool"], ident.get("args", {})))
        for case in plan["cases"]:
            result.cases.append(_run_case(guard, device, plan, case, retries, result, dry_run))
    finally:
        if device is not None:
            device.close()
    return result


def _run_case(guard, device, plan, case, retries, result, dry_run) -> CaseResult:
    if device is not None and hasattr(device, "apply_faults"):
        device.apply_faults(Faults.from_dict({**plan.get("faults", {}), **case.get("faults", {})}))
    n_checks = sum(1 for s in case.get("steps", []) if "check" in s)
    cr = CaseResult(case["id"], Verdict.INCONCLUSIVE, "", source=case.get("source", ""))
    if result.stopped:
        cr.reason = f"not run: {result.stopped}"
        return cr
    if dry_run:
        attempt = _run_attempt(guard, case, dry_run=True)
        guard.safe_state()
        if attempt.error:
            cr.attempts.append(attempt)
        cr.verdict, cr.reason = judge(cr.attempts, n_checks, None if attempt.error else "dry-run: recorded, nothing sent")
        return cr
    for _ in range(1 + retries):
        try:
            attempt = _run_attempt(guard, case, dry_run=False)
        except InterlockTrip as e:
            cr.attempts.append(Attempt(error=f"InterlockTrip: {e}"))
            result.stopped = f"interlock trip in case {case['id']}"
            cr.verdict, cr.reason = Verdict.ERROR, cr.attempts[-1].error
            return cr
        try:
            guard.safe_state()
        except DeviceError as e:
            attempt.error = attempt.error or f"safe state failed: {e}"
            cr.attempts.append(attempt)
            result.stopped = f"safe state failed in case {case['id']}"
            cr.verdict, cr.reason = Verdict.ERROR, attempt.error
            return cr
        cr.attempts.append(attempt)
        if attempt.passed or n_checks == 0 or (attempt.error or "").startswith("InterlockError"):
            break
    cr.verdict, cr.reason = judge(cr.attempts, n_checks)
    return cr
