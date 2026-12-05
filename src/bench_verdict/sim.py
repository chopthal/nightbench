"""A fake bench power supply driving a resistive load, with a built-in DMM."""
from __future__ import annotations

import random
from dataclasses import dataclass, fields


class DeviceTimeout(Exception):
    """The instrument did not answer in time."""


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

    def __init__(self, serial: str = "SIM-0001", load_ohm: float = 100.0,
                 faults: Faults | None = None, seed: int = 0):
        self.serial = serial
        self.load_ohm = load_ohm
        self.rng = random.Random(seed)
        self.setpoint_v = 0.0
        self.output = False
        self.log: list[str] = []
        self._reads = 0
        self.apply_faults(faults or Faults())

    def apply_faults(self, faults: Faults) -> None:
        self.faults = faults
        self._timeouts_left = faults.timeouts_first_reads

    def identify(self) -> str:
        self.log.append("*IDN?")
        return f"{self.model},{self.serial}"

    def set_voltage(self, volts: float) -> None:
        self.log.append(f"VOLT {volts}")
        self.setpoint_v = volts

    def output_on(self) -> None:
        self.log.append("OUTP ON")
        self.output = True

    def output_off(self) -> None:
        self.log.append("OUTP OFF")
        self.output = False

    def measure(self, quantity: str) -> float:
        self.log.append(f"MEAS:{quantity.upper()}?")
        if self._timeouts_left > 0:
            self._timeouts_left -= 1
            raise DeviceTimeout(f"{quantity} read timed out")
        if self.rng.random() < self.faults.timeout_rate:
            raise DeviceTimeout(f"{quantity} read timed out")
        self._reads += 1
        v = self.setpoint_v * (1 + self.faults.gain_error) if self.output else 0.0
        v += self.faults.drift_v_per_read * self._reads + self.rng.gauss(0, self.faults.noise_v)
        if quantity == "voltage":
            return v
        if quantity == "current":
            return v / self.load_ohm
        raise ValueError(f"unknown quantity: {quantity}")
