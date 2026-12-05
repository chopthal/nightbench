# nightbench

[한국어](README.ko.md)

**Let an agent run your instrument tests overnight. Read one page in the morning that tells you what actually passed.**

Instrument MCP servers already let agents drive the bench (vendor servers, [LabMCP](https://github.com/K-Dense-AI/lab-instrument-mcps), and others).
nightbench does not replace them. It sits on top of them and does three things:

1. **Guards** every call: only allowed tools, only values within limits, a live monitor that trips to a safe state.
2. **Judges** every test case with one of five verdicts. Only PASS counts as passing.
3. **Reports** one page: newly broken cases first, then what a person needs to decide.

## Five verdicts

| verdict | meaning | example |
|---|---|---|
| PASS | passed on the first attempt | set 5 V, read 5.00 V |
| FAIL | measured, and the value was wrong every time | set 10 V, read 10.2 V three times |
| FLAKY | failed first, passed on a retry | first read timed out, second was fine |
| INCONCLUSIVE | nothing was judged | no checks, dry-run, or not run after a stop |
| ERROR | the rig or the plan broke, not the product | command refused, instrument error, safe state failed |

## How it fits together

```
agent ──MCP──> nightbench ──MCP──> instrument server ──> instrument
               (guard, judge,       (e.g. labmcp-scpi)    (or its simulator)
                report)
```

Two files, written by different people:

- **Bench file** (a person writes it once): which instrument server to start, which of its tools are allowed, limits, the monitor, and the safe state.
- **Test plan** (a person or an agent writes it): the test cases. A plan can only tighten the bench limits, never loosen them.

A test case is a list of steps: `call` a tool, `wait`, `check` a reading against an expected value.

```yaml
- id: output_5v_settled
  source: "Ohm's law, 5 V / 100 ohm"        # where the expected value comes from
  steps:
    - call: {tool: scpi_write, args: {command: "VOLT 5;CURR 0.2"}}
    - call: {tool: scpi_write, args: {command: "OUTP ON"}}
    - wait: 0.2                               # let the output settle
    - check: {tool: scpi_query, args: {command: "MEAS:VOLT:DC?"}, field: response, expect: 5.0, tol: 0.01}
```

## Try it (no hardware)

```sh
python -m venv .venv && .venv/bin/pip install -e ".[scpi,dev]"

# built-in simulator: one case per verdict
.venv/bin/nightbench run examples/demo.yaml

# rehearsal: checks the plan against the bench, sends nothing
.venv/bin/nightbench run examples/demo.yaml --dry-run

# the monitor trips, the safe state is applied, the run stops
.venv/bin/nightbench run examples/overcurrent.yaml

# on top of another project's instrument MCP server (labmcp-scpi, simulated)
.venv/bin/nightbench run examples/scpi-sim.yaml --bench benches/labmcp-scpi-sim.yaml
```

The last one shows a real-world trap: reading right after `OUTP ON`, before the output settles, gives a FAIL.
The exit code is 0 only when every case is PASS. Each run writes `runs/<time>/run.json` and `report.md`.

## Give it to an agent

```json
{ "mcpServers": { "nightbench": {
  "command": "/path/to/.venv/bin/nightbench", "args": ["mcp"],
  "env": { "NIGHTBENCH_BENCH": "/path/to/benches/labmcp-scpi-sim.yaml" } } } }
```

The agent gets four tools: `bench_info`, `dry_run`, `run`, `last_report`. It never gets raw instrument access.
The bench is chosen by whoever configures the server, not by the agent.

## The morning report

1. Newly broken since the last real run
2. Verdict table with the source of each expected value
3. Questions for a human (everything that is not PASS)
4. Workarounds (retries) and what did not run
5. Run info: tool commit, bench and plan hashes, instrument identity, seed, limits, commands sent

## Limits of this tool

nightbench is a test harness, not a certified safety system. Keep your instrument's own interlocks.
v0.2 has been run only against simulators.

## License

MIT
