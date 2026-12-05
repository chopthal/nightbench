# bench-verdict

Instrument MCP servers already exist (vendor ones, LabMCP, labmcp-scpi). They let an agent drive the bench.
**bench-verdict answers the next question: after a night of agent-driven runs, what actually passed?**

It runs a YAML test plan against an instrument behind interlocks, retries, and gives every case one of five verdicts.
Only PASS counts as passing.

| verdict | meaning |
|---|---|
| PASS | passed on the first attempt |
| FAIL | measured wrong, never passed |
| FLAKY | passed only after a retry |
| INCONCLUSIVE | nothing was judged (no checks, dry-run, not run) |
| ERROR | the rig or the plan broke, not the product |

Then it writes one page: newly broken cases first, questions for a human, workarounds, what did not run, and the run info (tool commit, device serial, seed, plan hash).

No hardware needed. v0.1 ships a simulated power supply + DMM with fault injection (noise, drift, gain error, timeouts).

## Try it

```sh
python -m venv .venv && .venv/bin/pip install -e ".[mcp,dev]"
.venv/bin/bench-verdict run examples/demo.yaml          # one case per verdict
.venv/bin/bench-verdict run examples/demo.yaml --dry-run # records commands, sends nothing
.venv/bin/bench-verdict run examples/overcurrent.yaml   # interlock trips, run stops
```

Exit code is 0 only when every case is PASS.

## As an MCP server

```json
{ "mcpServers": { "bench-verdict": {
  "command": "/path/to/.venv/bin/bench-verdict", "args": ["mcp"],
  "env": { "BENCH_VERDICT_MAX_V": "12", "BENCH_VERDICT_MAX_A": "0.5" } } } }
```

Tools: `dry_run`, `run`, `last_report`. The agent never gets raw instrument access.
Hard limits come from the server environment; a plan can only tighten them.

## Safety model

- Every command goes through one guard. Over-limit setpoints are refused before they reach the device.
- Over-current trips the interlock: output off, the run stops, remaining cases are INCONCLUSIVE.
- `measure` with output off is a state error (ERROR, no retry).
- Dry-run is verified by observation: the device command log stays empty.

This is a test harness, not a certified safety system. Keep your instrument's own interlocks.

## Status

v0.1, simulated instrument only. Planned: adapters to existing instrument MCP servers, MCP Apps status panel. See `docs/plan.md`.

## License

MIT
