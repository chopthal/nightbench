import pytest

from nightbench.runner import load_bench
from nightbench.safety import ArgLimit, Guard, InterlockError, InterlockTrip, Rules
from nightbench.sim import SimPSU


def guarded(dry_run=False, plan_limits=None):
    bench, _ = load_bench()
    dev = SimPSU()
    return dev, Guard(dev, Rules.from_bench(bench).narrow(plan_limits), dry_run=dry_run)


def test_over_limit_argument_is_refused_before_reaching_device():
    dev, guard = guarded()
    with pytest.raises(InterlockError):
        guard.call("set_voltage", {"volts": 31})
    assert dev.log == []


def test_tool_outside_bench_allowlist_is_refused():
    dev, guard = guarded()
    with pytest.raises(InterlockError):
        guard.call("factory_reset", {})
    assert dev.log == []


def test_monitor_trip_applies_safe_state():
    dev, guard = guarded(plan_limits={"monitor_max": 0.04})
    guard.call("set_voltage", {"volts": 5}, watch=True)
    with pytest.raises(InterlockTrip):
        guard.call("output", {"enabled": True}, watch=True)
    assert dev.output_on is False
    assert dev.log[-1] == "output {'enabled': False}"


def test_plan_can_tighten_but_not_loosen():
    bench, _ = load_bench()
    rules = Rules.from_bench(bench).narrow({"monitor_max": 99, "tools": ["measure", "factory_reset"]})
    assert rules.monitor.max == 3.0
    assert rules.tools == {"measure"}


def test_plan_cannot_replace_the_monitor():
    bench, _ = load_bench()
    with pytest.raises(ValueError):
        Rules.from_bench(bench).narrow({"monitor": {"tool": "identify", "args": {}, "max": 1}})


def test_pattern_limit_reads_numbers_inside_scpi_strings():
    limit = ArgLimit("scpi_write", "command", 12, pattern=r"VOLT\w*\s+([0-9.eE+-]+)")
    assert limit.violation("scpi_write", {"command": "VOLT 5;CURR 0.2"}) is None
    assert limit.violation("scpi_write", {"command": "CURR 0.1;VOLT 20"})
    assert limit.violation("scpi_write", {"command": "VOLTAGE 1.3E1"})


def test_dry_run_sends_nothing_to_device():
    dev, guard = guarded(dry_run=True)
    guard.call("set_voltage", {"volts": 5}, watch=True)
    guard.call("output", {"enabled": True}, watch=True)
    guard.call("measure", {"quantity": "voltage"})
    guard.safe_state()
    assert dev.log == []
    assert len(guard.planned) == 4


def test_limited_tool_must_pass_the_limited_argument():
    """Renaming the argument must not slip past the limit."""
    dev, guard = guarded()
    with pytest.raises(InterlockError):
        guard.call("set_voltage", {"voltage": 40})
    assert dev.log == []
