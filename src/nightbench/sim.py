"""Built-in simulated bench: a power supply driving a resistive load, with a DMM.

Exposed as tools, like an instrument MCP server: identify, set_voltage, output, measure.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, fields
from typing import Any

from .devices import DeviceError


@dataclass
class Faults:
    noise_v: float = 0.002
    drift_v_per_read: float = 0.0
    gain_error: float = 0.0
    timeout_rate: float = 0.0
    timeouts_first_reads: int = 0

    @classmethod
    def from_dict(cls, d: dict | None) -> "Faults":
        d = d or {}
        known = {f.name for f in fields(cls)}
        unknown = set(d) - known
        if unknown:
            raise ValueError(f"unknown fault(s): {sorted(unknown)}; known: {sorted(known)}")
        return cls(**d)


class SimPSU:
    model = "SIM-PSU-30V3A"
    tool_names = {"identify", "set_voltage", "output", "measure"}

    def __init__(self, serial: str = "SIM-0001", load_ohm: float = 100.0, seed: int = 0):
        self.serial = serial
        self.load_ohm = load_ohm
        self.rng = random.Random(seed)
        self.setpoint_v = 0.0
        self.output_on = False
        self.log: list[str] = []
        self._reads = 0
        self.apply_faults(Faults())

    def apply_faults(self, faults: Faults) -> None:
        self.faults = faults
        self._timeouts_left = faults.timeouts_first_reads

    def call(self, tool: str, args: dict[str, Any]) -> dict:
        self.log.append(f"{tool} {args}")
        try:
            return self._call(tool, args)
        except (KeyError, TypeError, ValueError) as e:
            raise DeviceError(f"{tool}: bad arguments {args}: {e!r}") from e

    def _call(self, tool: str, args: dict[str, Any]) -> dict:
        if tool == "identify":
            return {"model": self.model, "serial": self.serial}
        if tool == "set_voltage":
            self.setpoint_v = float(args["volts"])
            return {"ok": True}
        if tool == "output":
            self.output_on = bool(args["enabled"])
            return {"ok": True}
        if tool == "measure":
            return {"value": self._measure(args["quantity"])}
        raise DeviceError(f"unknown tool: {tool}")

    def _measure(self, quantity: str) -> float:
        if self._timeouts_left > 0:
            self._timeouts_left -= 1
            raise DeviceError(f"{quantity} read timed out")
        if self.rng.random() < self.faults.timeout_rate:
            raise DeviceError(f"{quantity} read timed out")
        self._reads += 1
        v = self.setpoint_v * (1 + self.faults.gain_error) if self.output_on else 0.0
        v += self.faults.drift_v_per_read * self._reads + self.rng.gauss(0, self.faults.noise_v)
        if quantity == "voltage":
            return v
        if quantity == "current":
            return v / self.load_ohm
        raise DeviceError(f"unknown quantity: {quantity}")

    def close(self) -> None:
        pass
