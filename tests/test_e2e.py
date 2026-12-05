"""End to end: plan file -> CLI -> run.json + report.md, judged from the saved files."""
import json
from pathlib import Path

from nightbench.cli import main

EXAMPLES = Path(__file__).parent.parent / "examples"


def run_cli(tmp_path, plan, *extra):
    code = main(["run", str(EXAMPLES / plan), "--out", str(tmp_path), *extra])
    run_dir = sorted(tmp_path.iterdir())[-1]
    return code, json.loads((run_dir / "run.json").read_text()), (run_dir / "report.md").read_text()


def test_demo_plan_produces_all_five_verdicts(tmp_path):
    code, data, report = run_cli(tmp_path, "demo.yaml")
    verdicts = {c["id"]: c["verdict"] for c in data["cases"]}
    assert verdicts == {
        "output_5v": "PASS",
        "output_5v_first_read_times_out": "FLAKY",
        "output_10v_with_gain_error": "FAIL",
        "output_3v_no_checks": "INCONCLUSIVE",
        "output_40v_over_bench_limit": "ERROR",
    }
    assert code == 1 and data["passed"] is False
    assert "**NOT PASSED**" in report
    attempts = {c["id"]: len(c["attempts"]) for c in data["cases"]}
    assert attempts["output_3v_no_checks"] == 1


def test_same_seed_same_result(tmp_path):
    _, a, _ = run_cli(tmp_path / "a", "demo.yaml", "--seed", "7")
    _, b, _ = run_cli(tmp_path / "b", "demo.yaml", "--seed", "7")
    assert a["cases"] == b["cases"]


def test_interlock_trip_stops_the_run(tmp_path):
    _, data, report = run_cli(tmp_path, "overcurrent.yaml")
    verdicts = [(c["id"], c["verdict"]) for c in data["cases"]]
    assert verdicts == [("output_5v_above_tightened_limit", "ERROR"), ("output_1v", "INCONCLUSIVE")]
    assert "interlock trip" in data["stopped"]
    assert "**Stopped:**" in report


def test_dry_run_sends_nothing_and_judges_nothing(tmp_path):
    _, data, report = run_cli(tmp_path, "demo.yaml", "--dry-run")
    verdicts = {c["id"]: c["verdict"] for c in data["cases"]}
    assert verdicts["output_5v"] == "INCONCLUSIVE"
    assert verdicts["output_40v_over_bench_limit"] == "ERROR"
    assert data["sent_commands"] == []
    assert "commands sent to device: 0" in report


def test_newly_broken_case_is_listed_first(tmp_path):
    run_cli(tmp_path, "demo.yaml")
    plan = (EXAMPLES / "demo.yaml").read_text().replace("expect: 0.05, tol: 0.001", "expect: 0.06, tol: 0.001")
    broken = tmp_path / "broken.yaml"
    broken.write_text(plan)
    main(["run", str(broken), "--out", str(tmp_path)])
    report = (sorted(p for p in tmp_path.iterdir() if p.is_dir())[-1] / "report.md").read_text()
    newly = report.split("## Newly broken since last run")[1].split("##")[0]
    assert "`output_5v`: PASS → FAIL" in newly


def test_dry_run_is_not_the_baseline_for_newly_broken(tmp_path):
    run_cli(tmp_path, "demo.yaml")
    run_cli(tmp_path, "demo.yaml", "--dry-run")
    plan = (EXAMPLES / "demo.yaml").read_text().replace("expect: 0.05, tol: 0.001", "expect: 0.06, tol: 0.001")
    broken = tmp_path / "broken.yaml"
    broken.write_text(plan)
    main(["run", str(broken), "--out", str(tmp_path)])
    report = (sorted(p for p in tmp_path.iterdir() if p.is_dir())[-1] / "report.md").read_text()
    newly = report.split("## Newly broken since last run")[1].split("##")[0]
    assert "`output_5v`: PASS → FAIL" in newly


def test_first_real_run_after_dry_run_has_no_baseline(tmp_path):
    run_cli(tmp_path, "demo.yaml", "--dry-run")
    _, _, report = run_cli(tmp_path, "demo.yaml")
    assert "no previous run to compare" in report


BENCHES = Path(__file__).parent.parent / "benches"


def test_runs_on_labmcp_scpi_simulator_over_mcp(tmp_path):
    """Another project's instrument MCP server, driven over stdio like an agent would."""
    code, data, report = run_cli(tmp_path, "scpi-sim.yaml", "--bench", str(BENCHES / "labmcp-scpi-sim.yaml"))
    verdicts = {c["id"]: c["verdict"] for c in data["cases"]}
    assert verdicts == {
        "output_5v_settled": "PASS",
        "output_5v_read_without_settling": "FAIL",
        "constant_current_mode": "PASS",
        "undefined_scpi_header": "ERROR",
        "output_20v_over_bench_limit": "ERROR",
    }
    assert not any("VOLT 20" in c for c in data["sent_commands"])
    assert "LabMCP SIM-DMM-PSU SIM000001" in report


def test_scpi_dry_run_does_not_start_the_server(tmp_path):
    _, data, _ = run_cli(tmp_path, "scpi-sim.yaml", "--bench", str(BENCHES / "labmcp-scpi-sim.yaml"), "--dry-run")
    assert data["sent_commands"] == []
    assert data["device"] == "labmcp-scpi-sim"


def test_runs_your_own_python_instrument_class(tmp_path):
    code, data, report = run_cli(tmp_path, "python-toy.yaml", "--bench", str(BENCHES / "python-toy-psu.yaml"))
    verdicts = {c["id"]: c["verdict"] for c in data["cases"]}
    assert verdicts == {"output_5v_settled": "PASS", "bad_argument_name": "ERROR"}
    assert not any("voltage" in c and "set_voltage" in c and "'voltage'" in c for c in data["sent_commands"])
    assert "Toy PSU-1 TOY-42" in report
