import pytest

from bench_verdict.safety import GuardedPSU, InterlockError, InterlockTrip, Limits, StateError
from bench_verdict.sim import SimPSU


def guarded(load_ohm=100.0, dry_run=False):
    dev = SimPSU(load_ohm=load_ohm)
    return dev, GuardedPSU(dev, Limits(12.0, 0.2), dry_run=dry_run)


def test_over_voltage_is_refused_before_reaching_device():
    dev, psu = guarded()
    with pytest.raises(InterlockError):
        psu.set_voltage(13.0)
    assert not any(c.startswith("VOLT") for c in dev.log)


def test_over_current_trips_and_switches_output_off():
    dev, psu = guarded(load_ohm=50.0)
    psu.set_voltage(12.0)
    with pytest.raises(InterlockTrip):
        psu.output_on()
    assert dev.output is False and psu.state == "OFF"


def test_measure_requires_output_on():
    _, psu = guarded()
    with pytest.raises(StateError):
        psu.measure("voltage")


def test_plan_can_tighten_but_not_loosen_limits():
    hard = Limits(30.0, 3.0)
    assert hard.narrow({"max_voltage": 100, "max_current": 0.5}) == Limits(30.0, 0.5)


def test_dry_run_sends_nothing_to_device():
    dev, psu = guarded(dry_run=True)
    psu.set_voltage(5.0)
    psu.output_on()
    psu.measure("voltage")
    psu.output_off()
    assert dev.log == []
    assert psu.planned == ["set_voltage 5.0", "output_on", "measure voltage", "output_off"]
