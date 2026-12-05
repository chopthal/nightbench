"""Stand-in for the instrument class you already have (for example a PyVISA wrapper).

It knows nothing about nightbench. Replace the bodies with real instrument I/O.
"""
import random
import time


class ToyPSU:
    def __init__(self, load_ohm: float = 100.0, settle_s: float = 0.05):
        self.load_ohm = load_ohm
        self.settle_s = settle_s
        self._setpoint = 0.0
        self._on_since = None
        self._rng = random.Random(0)

    def idn(self) -> dict:
        return {"manufacturer": "Toy", "model": "PSU-1", "serial": "TOY-42"}

    def set_voltage(self, volts: float) -> None:
        self._setpoint = volts

    def output_on(self) -> None:
        self._on_since = time.monotonic()

    def output_off(self) -> None:
        self._on_since = None

    def read_voltage(self) -> float:
        if self._on_since is None:
            return 0.0
        settled = min(1.0, (time.monotonic() - self._on_since) / self.settle_s)
        return self._setpoint * settled + self._rng.gauss(0, 0.001)

    def read_current(self) -> float:
        return self.read_voltage() / self.load_ohm

    def close(self) -> None:
        self.output_off()
