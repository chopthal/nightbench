# 기능 지도

| 기능 | 확인 방법 | 자동 |
|---|---|---|
| 판정 다섯 | `nightbench run examples/demo.yaml` → 케이스마다 판정이 하나씩 다르게 나온다 | `tests/test_e2e.py` |
| dry-run | `--dry-run` → 리포트에 `commands sent to device: 0`, run.json `sent_commands` 비어 있음 | 자동 |
| 인터록 트립 | `examples/overcurrent.yaml` → 첫 케이스 ERROR, 나머지 INCONCLUSIVE, `Stopped:` 표시 | 자동 |
| 남의 장비 MCP | `run examples/scpi-sim.yaml --bench benches/labmcp-scpi-sim.yaml` → PASS 2, FAIL 1(안정 대기 없음), ERROR 2, 리포트에 `LabMCP SIM-DMM-PSU SIM000001` | 자동 |
| 내 Python 클래스 | `run examples/python-toy.yaml --bench benches/python-toy-psu.yaml` → PASS 1, ERROR 1(인자 이름 바꿔 한계 우회 시도), 리포트에 `Toy PSU-1 TOY-42` | 자동 |
| 벤치 한계 | 벤치보다 큰 값·허용 안 된 도구 → 장비에 안 가고 ERROR | 자동 |
| 새로 깨진 것 | 같은 폴더에 두 번 돌리고 두 번째에 기대값을 틀리게 → 맨 위 섹션에 `PASS → FAIL` | 자동 |
| 같은 seed 같은 결과 | `--seed 7` 두 번 → 케이스 결과 같음 | 자동 |
| MCP 도구 | MCP 클라이언트에 등록 → `bench_info`, `dry_run`, `run`, `last_report` 호출 | 수동 (stdio 스모크) |
| 사람만: | 실제 에이전트(Claude Code)에 붙여 "밤새 돌려 줘"로 써 보기 | 사람 |
