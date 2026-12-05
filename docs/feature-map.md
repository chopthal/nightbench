# 기능 지도

| 기능 | 확인 방법 | 자동 |
|---|---|---|
| 판정 다섯 | `bench-verdict run examples/demo.yaml` → 케이스마다 판정이 하나씩 다르게 나온다 | `tests/test_e2e.py` |
| dry-run | `--dry-run` → 리포트에 `commands sent to device: 0`, run.json `sent_commands` 비어 있음 | 자동 |
| 인터록 트립 | `examples/overcurrent.yaml` → 첫 케이스 ERROR, 나머지 INCONCLUSIVE, `Stopped:` 표시 | 자동 |
| 새로 깨진 것 | 같은 폴더에 두 번 돌리고 두 번째에 기대값을 틀리게 → 맨 위 섹션에 `PASS → FAIL` | 자동 |
| 같은 seed 같은 결과 | `--seed 7` 두 번 → 케이스 결과 같음 | 자동 |
| MCP 도구 | MCP 클라이언트에 등록 → `dry_run`, `run`, `last_report` 호출 | 수동 (stdio 스모크) |
| 사람만: | 실제 에이전트(Claude Code)에 붙여 "밤새 돌려 줘"로 써 보기 | 사람 |
