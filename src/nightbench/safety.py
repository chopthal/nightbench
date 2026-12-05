"""Every call to the instrument goes through Guard. Nothing else talks to the device.

Rules come from the bench file (written by a person). A plan can only tighten them.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, replace
from typing import Any


class InterlockError(Exception):
    """Refused before reaching the instrument."""


class InterlockTrip(Exception):
    """Tripped while running. The safe state has been applied; the whole run must stop."""


@dataclass(frozen=True)
class ArgLimit:
    tool: str
    arg: str
    max: float
    pattern: str | None = None
    label: str = ""

    def violation(self, tool: str, args: dict) -> str | None:
        if tool != self.tool:
            return None
        if self.arg not in args:
            return f"{tool} must pass '{self.arg}' because the bench limits it; got {sorted(args)}"
        raw = args[self.arg]
        values = ([float(m) for m in re.findall(self.pattern, str(raw), flags=re.I)]
                  if self.pattern else [float(raw)])
        bad = [v for v in values if v > self.max]
        return f"{tool} {self.arg}={raw!r}: {bad[0]} exceeds {self.max}" if bad else None


@dataclass(frozen=True)
class Monitor:
    tool: str
    args: dict
    max: float
    field: str = "value"


@dataclass(frozen=True)
class Rules:
    tools: frozenset[str]
    arg_limits: tuple[ArgLimit, ...] = ()
    monitor: Monitor | None = None
    safe_state: tuple[tuple[str, dict], ...] = ()

    @classmethod
    def from_bench(cls, bench: dict) -> "Rules":
        lim = bench.get("limits", {})
        mon = lim.get("monitor")
        return cls(
            tools=frozenset(bench["tools"]),
            arg_limits=tuple(ArgLimit(**a) for a in lim.get("arg_limits", [])),
            monitor=Monitor(**mon) if mon else None,
            safe_state=tuple((s["tool"], s.get("args", {})) for s in bench.get("safe_state", [])),
        )

    def narrow(self, plan_limits: dict | None) -> "Rules":
        """Tools can only be removed, arg limits only added, the monitor max only lowered."""
        p = plan_limits or {}
        unknown = set(p) - {"tools", "arg_limits", "monitor_max"}
        if unknown:
            raise ValueError(f"plan limits can only use tools, arg_limits, monitor_max; got {sorted(unknown)}")
        monitor = self.monitor
        if monitor and "monitor_max" in p:
            monitor = replace(monitor, max=min(monitor.max, float(p["monitor_max"])))
        return Rules(
            tools=self.tools & frozenset(p.get("tools", self.tools)),
            arg_limits=self.arg_limits + tuple(ArgLimit(**a) for a in p.get("arg_limits", [])),
            monitor=monitor,
            safe_state=self.safe_state,
        )


def read_number(data: dict, field: str) -> float:
    try:
        return float(str(data[field]).strip())
    except (KeyError, ValueError) as e:
        raise ValueError(f"no number in field '{field}' of {str(data)[:200]}") from e


class Guard:
    def __init__(self, device, rules: Rules, dry_run: bool = False):
        self.device = device
        self.rules = rules
        self.dry_run = dry_run
        self.planned: list[str] = []

    def check(self, tool: str, args: dict) -> None:
        if tool not in self.rules.tools:
            raise InterlockError(f"tool '{tool}' is not allowed on this bench; allowed: {sorted(self.rules.tools)}")
        for limit in self.rules.arg_limits:
            if msg := limit.violation(tool, args):
                raise InterlockError(msg)

    def call(self, tool: str, args: dict, watch: bool = False) -> dict[str, Any] | None:
        self.check(tool, args)
        self.planned.append(f"{tool} {args}")
        if self.dry_run:
            return None
        result = self.device.call(tool, args)
        if watch:
            self._watch()
        return result

    def safe_state(self) -> None:
        for tool, args in self.rules.safe_state:
            self.planned.append(f"{tool} {args}")
            if not self.dry_run:
                self.device.call(tool, args)

    def _watch(self) -> None:
        m = self.rules.monitor
        if m is None:
            return
        value = read_number(self.device.call(m.tool, m.args), m.field)
        if value > m.max:
            self.safe_state()
            raise InterlockTrip(f"{m.tool} {m.args} read {value:.4g}, above {m.max}; safe state applied")
