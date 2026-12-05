# AGENTS.md

작업 전에 `docs/agent-handbook.md`(에이전트 핸드북 v0.14 사본, 읽기 전용)를 읽는다. 이 파일은 레포 규칙만 둔다.

- 확인 명령: `scripts/check` (컴파일 + pytest, labmcp-scpi 가짜 장비 E2E 포함). "됐다"고 말하기 전에 돌린다.
- 기획: `docs/plan.md` · 용어: `docs/glossary.md` · 기능 지도: `docs/feature-map.md`
- 판정 다섯의 뜻은 `src/nightbench/verdict.py`와 핸드북 6장이 원본이다. 바꾸려면 사용자 승인.
- 장비에 가는 호출은 `Guard`만 보낸다. 우회하는 코드는 넣지 않는다. 벤치 파일은 사람이 쓰고, 계획은 좁히기만 한다.
- 실장비 어댑터를 붙이는 일은 큰 일이다(핸드북 3장). 승인 후 시작한다.
- 이 파일은 20줄 이하로 둔다.
