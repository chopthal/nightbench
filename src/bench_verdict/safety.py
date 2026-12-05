"""Every command to the instrument goes through GuardedPSU. Nothing else talks to the device."""
from __future__ import annotations

import math
from dataclasses import dataclass


class InterlockError(Exception):
    """Refused before reaching the instrument."""


class InterlockTrip(Exception):
    """Tripped while running. Output has been switched off; the whole run must stop."""


class StateError(Exception):
    """The command is not allowed in the current state (the test plan is wrong)."""


@dataclass(frozen=True)
class Limits:
    max_voltage: float
    max_current: float

    def narrow(self, requested: dict | None) -> "Limits":
        """A plan can only tighten limits, never loosen them."""
        requested = requested or {}
        return Limits(
            min(self.max_voltage, requested.get("max_voltage", math.inf)),
            min(self.max_current, requested.get("max_current", math.inf)),
        )


class GuardedPSU:
    """States: OFF -> ON -> OFF. In dry-run, commands are recorded and never sent."""

    def __init__(self, device, limits: Limits, dry_run: bool = False):
        self.device = device
        self.limits = limits
        self.dry_run = dry_run
        self.state = "OFF"
        self.planned: list[str] = []

    def _send(self, command: str, fn, *args):
        self.planned.append(command)
        if self.dry_run:
            return None
        return fn(*args)

    def set_voltage(self, volts: float) -> None:
        if not 0 <= volts <= self.limits.max_voltage:
            raise InterlockError(f"{volts} V is outside 0..{self.limits.max_voltage} V")
        self._send(f"set_voltage {volts}", self.device.set_voltage, volts)
        self._check_current()

    def output_on(self) -> None:
        self._send("output_on", self.device.output_on)
        self.state = "ON"
        self._check_current()

    def output_off(self) -> None:
        self._send("output_off", self.device.output_off)
        self.state = "OFF"

    def measure(self, quantity: str) -> float | None:
        if self.state != "ON":
            raise StateError(f"measure {quantity} while output is {self.state}; add output_on first")
        return self._send(f"measure {quantity}", self.device.measure, quantity)

    def _check_current(self) -> None:
        if self.dry_run or self.state != "ON":
            return
        amps = self.device.measure("current")
        if amps > self.limits.max_current:
            self.device.output_off()
            self.state = "OFF"
            raise InterlockTrip(f"{amps:.4f} A exceeds {self.limits.max_current} A; output switched off")
