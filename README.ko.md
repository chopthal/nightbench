# nightbench

[English](README.md)

**에이전트에게 장비 시험을 밤새 맡기고, 아침에 "그래서 뭐가 진짜 통과했나"를 한 장으로 받습니다.**

에이전트가 장비를 조종하게 해 주는 MCP 서버(리모컨)는 이미 많습니다. 장비 회사 공식 서버도 있고 [LabMCP](https://github.com/K-Dense-AI/lab-instrument-mcps) 같은 오픈소스도 있습니다.
nightbench는 리모컨을 새로 만들지 않습니다. 그 위에 얹혀서 세 가지를 합니다.

1. **지킵니다.** 허용된 도구만, 한계 안의 값만 보냅니다. 돌던 중 감시값이 한계를 넘으면 안전 상태로 돌리고 멈춥니다.
2. **채점합니다.** 시험 케이스마다 판정 다섯 중 하나를 매깁니다. PASS만 통과로 셉니다.
3. **보고합니다.** 리포트 한 장을 남깁니다. 새로 깨진 것이 맨 위에 오고, 그다음이 사람이 정할 것입니다.

## 판정 다섯

| 판정 | 뜻 | 예 |
|---|---|---|
| PASS | 첫 번째에 바로 통과 | 5 V 걸고 5.00 V 측정 |
| FAIL | 측정은 됐는데 값이 매번 틀림 | 10 V 걸었는데 세 번 다 10.2 V |
| FLAKY | 처음엔 실패, 다시 하니 통과 (flaky: 들쭉날쭉한) | 첫 측정은 응답 없음, 두 번째는 정상 |
| INCONCLUSIVE | 판정할 거리가 없었음 | 확인 항목 없음, 리허설, 앞에서 멈춰서 못 돌림 |
| ERROR | 제품이 아니라 시험 쪽이 고장 | 명령 거부, 장비 오류, 안전 상태 실패 |

## 어떻게 연결되나

```
에이전트 ──MCP──> nightbench ──MCP──> 장비 서버(리모컨) ──> 장비
                  (지킴·채점·보고)     (예: labmcp-scpi)    (또는 가짜 장비)
```

장비에 닿는 길은 셋입니다: 내장 가짜 장비, 남이 만든 장비 MCP 서버, 내가 가진 Python 클래스.

파일은 두 개이고, 쓰는 사람이 다릅니다.

- **벤치 파일** (사람이 한 번 씀): 어떤 장비 서버를 띄울지, 그 서버의 어떤 도구를 허용할지, 한계값, 감시값, 안전 상태.
- **시험 계획** (사람이나 에이전트가 씀): 시험 케이스들. 계획은 벤치의 한계를 좁히기만 할 수 있고, 넓힐 수는 없습니다.

케이스 하나는 단계의 목록입니다: 도구 부르기(`call`), 기다리기(`wait`), 측정값을 기대값과 비교하기(`check`).

```yaml
- id: output_5v_settled
  source: "옴의 법칙, 5 V / 100 Ω"          # 기대값의 출처
  steps:
    - call: {tool: scpi_write, args: {command: "VOLT 5;CURR 0.2"}}   # 5 V, 전류 한계 0.2 A
    - call: {tool: scpi_write, args: {command: "OUTP ON"}}           # 출력 켜기
    - wait: 0.2                                                      # 출력이 안정될 때까지 기다리기
    - check: {tool: scpi_query, args: {command: "MEAS:VOLT:DC?"}, field: response, expect: 5.0, tol: 0.01}
```

`VOLT`, `OUTP`, `MEAS` 같은 명령은 SCPI입니다. 계측기들이 쓰는 공용 명령어입니다.

## 돌려 보기 (장비 없이)

```sh
python -m venv .venv && .venv/bin/pip install -e ".[scpi,dev]"

# 내장 가짜 장비: 판정 다섯이 하나씩 나오는 예제
.venv/bin/nightbench run examples/demo.yaml

# 리허설: 계획을 벤치 규칙에 비춰 보기만 하고, 장비에는 아무것도 안 보냄
.venv/bin/nightbench run examples/demo.yaml --dry-run

# 감시값이 한계를 넘음 → 안전 상태로 돌리고 전체를 멈춤
.venv/bin/nightbench run examples/overcurrent.yaml

# 남이 만든 장비 MCP 서버(labmcp-scpi의 가짜 장비 모드) 위에서 돌리기
.venv/bin/nightbench run examples/scpi-sim.yaml --bench benches/labmcp-scpi-sim.yaml
```

마지막 예제에는 실제 시험에서 흔한 함정이 들어 있습니다. 출력을 켜자마자 재면 전압이 아직 다 안 올라와서 FAIL이 나옵니다.
모든 케이스가 PASS일 때만 종료 코드 0(성공 신호)을 냅니다. 실행마다 `runs/<시각>/run.json`과 `report.md`가 남습니다.

## 내 장비 코드 바로 연결하기

이미 장비를 다루는 Python 클래스가 있다면 벤치 파일에서 그 클래스를 가리키면 됩니다. MCP 서버는 필요 없습니다.

```yaml
# benches/python-toy-psu.yaml
device:
  python: drivers.toy_psu:ToyPSU   # 이미 가진 모듈:클래스
  path: ../examples                # import 경로 (벤치 파일 기준)
  kwargs: {load_ohm: 100}          # 생성자 인자
tools: [idn, set_voltage, output_on, output_off, read_voltage, read_current]
limits:
  arg_limits: [{tool: set_voltage, arg: volts, max: 12}]
  monitor: {tool: read_current, args: {}, max: 0.2}
safe_state: [{tool: output_off}]
```

허용한 도구 하나가 메서드 하나입니다. 인자는 이름을 붙여 넘깁니다. 메서드는 숫자, dict, 또는 아무것도 안 돌려줘도 됩니다.
메서드에서 난 예외는 모두 ERROR가 됩니다. 한계가 걸린 메서드는 그 인자를 반드시 넘겨야 합니다. 그래서 인자 이름을 바꿔서 한계를 피해 갈 수 없습니다.

```sh
.venv/bin/nightbench run examples/python-toy.yaml --bench benches/python-toy-psu.yaml
```

장비 코드와 벤치 파일은 내 저장소에 두고, nightbench는 패키지로 가져다 쓰기만 합니다.

## 에이전트에게 맡기기

```json
{ "mcpServers": { "nightbench": {
  "command": "/path/to/.venv/bin/nightbench", "args": ["mcp"],
  "env": { "NIGHTBENCH_BENCH": "/path/to/benches/labmcp-scpi-sim.yaml" } } } }
```

에이전트가 쓰는 버튼은 네 개입니다: 벤치 보기(`bench_info`), 리허설(`dry_run`), 실행(`run`), 지난 리포트(`last_report`). 장비를 직접 만지는 버튼은 없습니다.
어떤 벤치를 쓸지는 서버를 설정하는 사람이 정하고, 에이전트는 바꿀 수 없습니다.

## 아침 리포트

1. 지난 실제 실행 대비 새로 깨진 것
2. 판정 표 (기대값의 출처 포함)
3. 사람에게 묻는 질문 (PASS가 아닌 것 전부)
4. 재시도한 것, 돌리지 못한 것
5. 실행 정보: 도구 커밋, 벤치·계획 해시, 장비 식별, seed, 한계값, 보낸 명령 수

## 한계

nightbench는 시험 도구이지, 인증된 안전 장치가 아닙니다. 장비 자체의 인터록은 그대로 두세요.
v0.2는 아직 가짜 장비에서만 돌려 봤습니다.

## 라이선스

MIT
