<div align="center">

# Sillok · 실록

**로컬 지식 원장: 현재 진실은 Git 에, 무슨 일이 있었는지는 Postgres 에.
에이전트에는 파일이 아니라 행 몇 개만 갑니다.**

[![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16%20%2B%20pgvector-4169E1?logo=postgresql&logoColor=white)](https://github.com/pgvector/pgvector)
[![Docker Compose](https://img.shields.io/badge/Docker%20Compose-2496ED?logo=docker&logoColor=white)](https://docs.docker.com/compose/)
[![uv](https://img.shields.io/badge/uv-managed-DE5FE9?logo=astral&logoColor=white)](https://docs.astral.sh/uv/)
[![MCP](https://img.shields.io/badge/MCP-stdio%20%2B%20HTTP-000000?logo=modelcontextprotocol&logoColor=white)](https://modelcontextprotocol.io/)
[![License: Apache-2.0](https://img.shields.io/badge/License-Apache--2.0-blue)](LICENSE)

공개된 개인 도구입니다 — 지원도, 하위호환 약속도 없습니다.

[English README](README.md) · 정본은 영문입니다. **어긋나면 영문이 이깁니다 (D27).**

</div>

---

## 무엇인가

Sillok 은 작고 완고한 저장소입니다. Git 작업 나무 하나에 겨눠 씁니다.
프로젝트의 **규범**과 **이력**을 일부러 다른 곳에 둡니다 — 위키가 로그가 되지 않게요.
RAG 플랫폼이 **아닙니다.**

- **Git**은 현재 진실을 담습니다. 현재형으로 쓴 최신본 하나면 됩니다.
- **Postgres**는 사건 원장과 Git 문서의 검색 인덱스를 담습니다.
- **에이전트**는 좁은 도구 표면을 통해서만 닿고, 파일이 아니라 **행**을 받습니다.
  `get_file` 도 색인된 경로 하나의 창이지 통째 덤프가 아닙니다.

핵심은 **적재량이 늘어도 질의당 토큰 비용이 거의 고정**이라는 점입니다 —
에이전트가 받는 것은 맞는 파일이 아니라 행 몇 개입니다.
"관련 문서 전부" 반환은 기능이 아니라 설계 위반으로 봅니다.

## 왜

| 증상 | Sillok의 답 |
|---|---|
| 위키가 로그가 된다 | 규범은 Git, "언제 무엇이 있었는지"는 이벤트 원장. 섞이는 경로 자체가 없다 |
| 모델이 큰 파일을 읽고 틀린다 | 도구가 문서가 아니라 **행**을 돌려준다 |
| 건수·재발을 글에서 셀 수 없다 | 이벤트를 SQL로 집계한다. `repeat_causes`가 반복 원인을 센다 |

## 도구

| 도구 | 하는 일 |
|---|---|
| `search_docs` | 질의에 대한 문서 행 — 순위 매김 |
| `search_events` | 사건 검색 — 필터 먼저, 그다음 키워드 |
| `get_event` | 이벤트 하나를 id 로 |
| `get_file` | 색인된 파일의 창 하나 |
| `save_event` | 사건을 원장에 남김. 빠진 필드가 있으면 거절 |
| `save_doc` | 문서 본문 제안. Git 에 쓰지 않음 |
| `event_stats` | SQL 집계 — 모듈별 반복 포함 |
| `kb_status` | project 라벨 하나의 현황 |

에이전트는 이 여덟을 MCP 로 부르고, 각각은 HTTP 얼굴도 갖습니다.
이름은 [docs/plan.md](docs/plan.md) §5 가 소유하고, 요청·응답 JSON 은
[docs/service-and-mcp.md](docs/service-and-mcp.md)에 있습니다.
색인은 이 여덟이 아닙니다. 운영자 진입점은 `sillok ingest` 입니다.

## 빠른 시작

아래 예제는 HTTP 입니다. 에이전트는 같은 기능을 MCP 로 부릅니다.
여기의 이벤트는 라벨 `demo` 를, 색인은 `sillok` 을 씁니다 — 둘 다 원장의 라벨이지
디렉터리가 아니고, 같을 필요도 없습니다.

Docker만 있으면 됩니다. api 컨테이너가 자기 파이썬을 들고 있습니다.
첫 `up`이 그 이미지를 굽기 때문에 빌드 샌드박스가 PyPI·Docker Hub·`ghcr.io`에 닿아야 합니다.
api는 비루트 사용자로 돕니다.
그래서 Linux에서는 api가 마운트하는 나무를 다른 사용자도 읽을 수 있어야 합니다.
파일은 `o+r`, 디렉터리는 `o+rx`입니다.

아래 셸 예제는 POSIX 셸 기준입니다 — Git Bash · WSL · macOS · Linux.
Windows PowerShell에서는 적힌 그대로 돌지 않습니다 — `curl`이 `Invoke-WebRequest`의 별칭이고,
`curl.exe`로 바꿔도 JSON 본문의 인용이 깨집니다.

```bash
docker compose up -d --wait
curl -s "http://127.0.0.1:8080/v1/status?project=demo"
```

게시되는 포트는 `8080` 하나입니다.
Postgres는 내부 네트워크에 남으므로 Service 말고는 DB에 닿지 않습니다.

```json
{ "ok": true, "data": { "documents": 0, "chunks": 0, "events": 0, "last_ingest_at": null,
                        "zero_hit_queries": 0, "chunks_without_embedding": 0 } }
```

### 이벤트는 채워 주지 않고 거절한다

필수 필드가 여섯입니다. 하나라도 없으면 **저장하지 않습니다.**

```bash
curl -s -X POST http://127.0.0.1:8080/v1/events \
  -H 'Content-Type: application/json' -d '{"project":"demo"}'
```

```json
{ "ok": false, "error": { "code": "VALIDATION",
  "message": "missing required field: kind, title, summary, occurred_at, result" } }
```

같은 실패를 `auth`에 두 번, `billing`에 두 번 남겨 봅니다.

```bash
for m in auth auth billing billing; do
  curl -s -X POST http://127.0.0.1:8080/v1/events \
    -H 'Content-Type: application/json' \
    -d "{\"project\":\"demo\",\"kind\":\"failure\",
         \"title\":\"pool exhausted after deploy\",
         \"summary\":\"connection pool ran out\",
         \"occurred_at\":\"2026-08-31T09:00:00Z\",
         \"resolved_at\":\"2026-08-31T10:00:00Z\",
         \"result\":\"failure\",\"module\":\"$m\",
         \"root_cause\":\"pool exhausted\"}"
done
```

네 번 부르면 응답도 넷입니다. 빈 DB 기준으로 `id`는 1부터 증가합니다.

```json
{ "ok": true, "data": { "id": 1 } }
{ "ok": true, "data": { "id": 2 } }
{ "ok": true, "data": { "id": 3 } }
{ "ok": true, "data": { "id": 4 } }
```

성공이든 실패든 **앱이 보내는 `/v1` 본문은 언제나 같은 봉투**입니다.
프레임워크 기본 응답이 새어 나오지 않습니다.

### 반복은 모듈까지 갈라서 센다

같은 `root_cause`라도 모듈이 다르면 다른 반복입니다.
합치면 **있지도 않은 네 번의 반복**을 보고하게 됩니다.

```bash
curl -s "http://127.0.0.1:8080/v1/stats/events?project=demo"
```

```json
{ "ok": true, "data": {
  "total": 4,
  "by_kind":   { "failure": 4 },
  "by_result": { "failure": 4 },
  "by_module": { "auth": 2, "billing": 2 },
  "by_module_omitted": 0,
  "repeat_causes": [
    { "module": "auth",    "root_cause": "pool exhausted", "count": 2 },
    { "module": "billing", "root_cause": "pool exhausted", "count": 2 }
  ],
  "avg_resolution_seconds": 3600
} }
```

통계는 **벡터를 쓰지 않고** 필터와 `COUNT`/`AVG`만 씁니다.
미해결 건은 평균에서 빠지므로 전부 미해결이면 `0`이 아니라 `null`입니다.
`by_*`는 JSON 객체라 키 순서는 보장하지 않습니다.

### 이벤트는 Postgres에만 남는다

위의 네 건은 Postgres에만 있습니다. Git이 다시 만들어 주지 못합니다.
`docker compose down -v`는 볼륨을 지우고 원장도 함께 지웁니다.
백업·복구·재기동은 [docs/operations.md](docs/operations.md)에 있습니다.

### 색인은 경로가 아니라 라벨로 한다

위 예제는 이벤트를 `demo` 아래에 씁니다. 문서는 따로 넣습니다.

```bash
docker compose exec api sillok ingest --project sillok
```

`--project`는 디렉터리가 아니라 **원장의 라벨**입니다.
한 인스턴스는 한 workspace를 섬기고, 색인하는 경로는 언제나 셋입니다 —
`docs/**`, 루트 `README*`, `adr/**`.
그 셋이 없는 나무를 색인하면 run 이 `failed` 로 끝나고 본 파일이 없습니다.

검색과 `get_file`과 통계가 모두 같은 라벨을 받습니다.
색인하지 않은 라벨로 검색하거나 세면 빈 결과가 돌아오고,
그것이 올바른 답입니다.
`get_file`은 경로 하나를 지목하므로 대신 `NOT_FOUND`로 답합니다.

### 검색은 행을 돌려준다

색인은 `sillok` 에 있습니다. 한 행만 물어봅니다.

```bash
curl -s -X POST http://127.0.0.1:8080/v1/search/docs \
  -H 'Content-Type: application/json' \
  -d '{"project":"sillok","query":"Sillok","top_k":1}'
```

```json
{ "ok": true, "data": { "results": [
  { "path": "docs/plan.md",
    "heading_path": "Sillok — 구현 계약 > 0. 한 줄",
    "excerpt": "Sillok — 구현 계약 > 0. 한 줄 Git에는 현재 진실만. …",
    "commit_sha": "", "status": "current", "score": 0.016393 } ] } }
```

`OPENAI_API_KEY` 가 없는 설치 — 이 예제가 그렇습니다 — 는 키워드로 순위를 매깁니다.
`score`는 유사도가 아니며 이 응답 안에서만 비교되고, 키가 있으면 달라집니다.
`excerpt`는 페이지 폭 때문에 여기서 줄인 것이고 `…` 도 서비스가 아니라 이 페이지가 붙였습니다.
서비스는 800자에서 자릅니다.
`excerpt` 는 heading 경로로 시작합니다 — 서비스가 그렇게 돌려주는 것이지 중복이 아닙니다.
`commit_sha`는 v1 내내 빈 문자열입니다. 나머지 필드는
[docs/service-and-mcp.md](docs/service-and-mcp.md)에 있습니다.

## 어떻게 도는가

```text
[1] PostgreSQL + pgvector   kb_documents · kb_chunks · kb_events · 로그
[2] Knowledge Service       FastAPI. DB를 만지는 유일한 문
[3] 접근                    MCP 도구 · Skill (저장 위치 결정 트리) · JSON 현황 API
```

[1]과 [2]가 도는 부분이고, [3]은 그것에 닿는 길입니다 —
JSON API 와 MCP 도구 여덟입니다.

- **DB 에 말을 거는 코드는 Service 뿐입니다.** 사람용 UI는 HTTP API를 거치고,
  MCP 도구와 CLI는 같은 함수를 인프로세스로 부릅니다.
  금지되는 것은 어디서든 **두 번째 SQL 계층**이 생기는 것입니다.
- **임베딩은 설계상 선택입니다.** `OPENAI_API_KEY`가 없으면 `embedding`은 NULL이고
  문서 검색은 키워드 대조만 씁니다. 이벤트 검색은 키가 있어도 키워드만입니다 —
  v1 은 이벤트를 임베딩하지 않습니다.
  키가 있으면 벡터 검색이 켜지고, 없으면 병합이 키워드 목록 하나 위에서만 돕니다.
  켜려면 `.env.example` 을 `.env` 로 복사해 `OPENAI_API_KEY` 를 넣고,
  api 컨테이너가 다시 만들어지도록 `up` 을 한 번 더 돌리십시오.
  이미 색인된 청크는 ingest 가 백필할 때까지 NULL 로 남으므로,
  그다음에 색인을 한 번 더 돌리십시오.
- **비밀은 환경변수로만 옵니다.** [.env.example](.env.example)을 참조하십시오.

### 에이전트를 붙이는 곳

도구 여덟은 HTTP 입구 하나 — `POST http://127.0.0.1:8080/mcp` 이고
`serve` 와 같은 프로세스라 스택이 떠 있어야 합니다 — 또는 stdio 로 닿습니다.

```bash
# 별도 프로세스입니다. 파이프가 파이프로 남도록 -T 를 빼지 마십시오
docker compose exec -T api sillok mcp
```

stdio 에서는 **stdout 이 프로토콜만 나르고** 기동 로그는 stderr 로 갑니다.
어느 입구든 MCP 의 두 세대에 답합니다 —
`initialize` 핸드셰이크와, `server/discover` 로 찾는 2026-07-28 의 요청별 형식입니다.
광고하는 것은 도구뿐이고, 모든 도구가 `project` 라벨을 받습니다.
에이전트는 ingest run 이 끝난 뒤에 붙이십시오.
그 전까지는 인덱스를 완료된 것으로 보지 마십시오.

## 상태

| 영역 | 상태 |
|---|---|
| Compose · 마이그레이션 · FastAPI 골격 | 된다 |
| `POST /v1/events` · `GET /v1/stats/events` · `GET /v1/status` | 된다 |
| 검색 — `POST /v1/search/docs` 와 `/v1/search/events` | 된다. 키가 없으면 벡터 검색이 비는데 그것이 설계상 정상이다 |
| `get_event` · `get_file` · `save_doc` | 된다. `get_file`은 색인된 행만 열고 4000자 창으로 답하며, `save_doc`은 제안만 돌려주고 Git을 건드리지 않는다 |
| 색인 — `sillok ingest` 와 `POST /v1/ingest` | 된다. 임베딩은 키가 있어야 하고, 없으면 벡터가 NULL 로 남는다 |
| MCP 도구 | 된다. `POST /mcp` 와 stdio(`sillok mcp`)로 여덟 개. 각 도구는 HTTP 얼굴과 같은 봉투로 답한다 |
| 검색 로그 — `kb_query_logs` | 된다. 검색 도구 둘이 질의마다 한 행을 남기고, `kb_status` 가 0건 질의를 그 표에서 센다 |

> 진행 상태의 정본은 [docs/plan.md](docs/plan.md) §7·§9입니다.

**스텁은 만들지 않습니다.**
뜨기만 하는 라우트를 완료 조건 자리에 올려 두면 진척처럼 보입니다.

열린 설계 질문이 있을 때는 [docs/open-questions.md](docs/open-questions.md)에 적습니다.
**답이 없는 질문이 막는 단계는 실제로 막힙니다** — 관례가 아니라 검사가 강제합니다.

## 문서

설계 문서는 한국어로 씁니다.

| 문서 | 소유하는 것 |
|---|---|
| [docs/plan.md](docs/plan.md) | 구현 계약. 작업 순서, v1 완료 조건 |
| [adr/0001-v1-stack-decisions.md](adr/0001-v1-stack-decisions.md) | 모든 확정값 — 스택, 차원, 경로, 인증, 에러 매핑, 라이선스 |
| [docs/conventions.md](docs/conventions.md) | 문서 지도, 충돌 판정, 문서 게이트 |
| [docs/spec.md](docs/spec.md) · [docs/data-model.md](docs/data-model.md) · [docs/service-and-mcp.md](docs/service-and-mcp.md) | 문제 정의 · 스키마 · API와 MCP 계약 |
| [docs/skills/sillok-storage/SKILL.md](docs/skills/sillok-storage/SKILL.md) | 저장 위치 결정 트리 — 무엇이 문서가 되고 무엇이 이벤트가 되는가 |
| [docs/operations.md](docs/operations.md) | 백업·복구·재기동. 백업 대상은 이벤트 원장뿐 |
| [docs/open-questions.md](docs/open-questions.md) | 아직 답이 없는 것 |
| [AGENTS.md](AGENTS.md) | 한 변경이 나가는 절차와 무엇이 증거인가 |

**여기서는 문서가 코드를 이깁니다.** 동작이 계약과 어긋나면 코드가 틀린 것입니다.

## 개발

```bash
node scripts/evidence.mjs   # 변경 하나가 보여야 할 것을 한 명령으로 전부
```

GitHub Actions 가 PR 마다 같은 명령을 Ubuntu 에서 돌립니다.
`main` 은 그것이 통과해야 머지를 받습니다 (ADR D74).

| 명령 | 무엇을 보는가 |
|---|---|
| `node scripts/check-layout.mjs` | 문서 게이트. 코드·설정도 읽는다 — Q 게이트, `pg_trgm` 금지, 폐기 문구, 비밀 — 코드만 바꿔도 실패할 수 있다 |
| `node scripts/check-layout.test.mjs` | **그 게이트가 실제로 무는지.** 저장소를 임시로 복사해 복사본에 고장을 주입한다 |
| `node scripts/check-index-parity.mjs` | 게이트의 색인 목록과 ingest 의 스캔이 집는 것이 같은지. `test` 이미지에서 돌고 DB 에 아무것도 쓰지 않는다 |
| `uv run pytest -q` | 호스트 테스트. DB 검사는 skip된다 |
| `docker compose --profile test run --rm test` | DB 검사까지 전부. `5432`는 닫힌 채로 돈다 |

호스트에서 `skip 0`이 보이면 포트 오버라이드가 켜졌다는 뜻입니다.
더 나은 결과가 아니라 신호입니다.
커밋된 Compose는 `5432`를 게시하지 않습니다.
호스트에서 DB에 닿아야 하면 `compose.override.example.yml`을 복사합니다.

<details>
<summary><code>docker compose build</code>가 DNS로 실패한다면</summary>

런타임 컨테이너에는 프록시가 붙지만 **빌드 샌드박스에는 붙지 않는** 환경이 있습니다.
그럴 때만 넘깁니다.

```bash
docker compose build \
  --build-arg HTTP_PROXY="$HTTP_PROXY" \
  --build-arg HTTPS_PROXY="$HTTPS_PROXY" api
```

환경 문제이므로 **이미지에 굽지 않습니다.**

`pypi.org`는 해석되는데 휠을 받아 오는 `files.pythonhosted.org`만 막히는 경우가 있습니다.
그 호스트를 고정합니다. `compose.override.yml`에 둡니다 — gitignore된 파일입니다.
주소는 옮겨 다니므로 커밋하지 않습니다. `test` 서비스도 따로 빌드하므로 같은 항목이 필요합니다.

```yaml
services:
  api:
    build:
      # 지금 주소를 직접 조회해서 넣는다.
      # 203.0.113.10 은 문서용 자리표시자이지 실제 호스트가 아니다.
      extra_hosts: ["files.pythonhosted.org:203.0.113.10"]
  test:
    build:
      extra_hosts: ["files.pythonhosted.org:203.0.113.10"]
```

</details>

두 번째 저장소를 섬기려면 **스택 전체**를 복제합니다 — 자체 DB와 나무와 포트입니다.

<details>
<summary>다른 저장소용 스택을 띄우기</summary>

커밋된 Compose 파일은 고치지 않습니다. 로컬 오버라이드로 다른 나무를 가리킵니다.

```yaml
services:
  api:
    ports: !override
      - "127.0.0.1:8090:8080"
    volumes: !override
      - /다른/저장소/절대경로:/workspace:ro
```

```bash
docker compose -p other-repo \
  -f /경로/sillok/docker-compose.yml \
  -f other-repo.override.yml \
  up -d --wait
```

`!override` 가 무게를 지고 있습니다.
Compose 는 `ports` 와 `volumes` 를 바꿔치지 않고 **이어 붙이므로**,
없으면 커밋된 `127.0.0.1:8080` 이 살아남아 포트가 이미 잡혀 있습니다.

`-f` 를 하나라도 명시하면 `compose.override.yml` 의 자동 로드도 꺼집니다.
그 파일은 이 레시피의 일부가 아니라 머신별 예외입니다 —
체인에 넣으면 `db` 를 포함한 스택 전체에 적용되고,
없는 경로를 적으면 Compose 가 아예 기동을 거절합니다.

`-p` 가 그 스택에 자체 네트워크와 볼륨과 DB를 줍니다 — 둘을 갈라 두는 것은 라벨이 아니라
그 분리입니다. 검색과 파일과 통계와 MCP 입구가 그 나무를 답하고,
첫 스택은 그대로 돕니다.

그 스택을 백업·복원하려면 먼저 `COMPOSE_PROJECT_NAME` 과 `COMPOSE_FILE` 을 내보냅니다.
그러면 운영 절차의 블록이 그 스택을 따릅니다 — [docs/operations.md](docs/operations.md) 를 봅니다.

</details>

## 코드 배치

| 경로 | 역할 |
|---|---|
| `docker-compose.yml` · `Dockerfile` | `db` + `api`. `test` 서비스는 Compose 프로필 뒤에 있다 |
| `migrations/` | 버전 붙인 raw SQL. 서버가 bind하기 전에 적용된다 |
| `src/sillok/service.py` | DB를 만지는 유일한 문. 검증은 DDL 제약이 아니라 여기 있다 |
| `src/sillok/api.py` | HTTP 어댑터 — 공통 봉투, 루프백 Host 게이트, Bearer 게이트. SQL을 갖지 않는다 |
| `src/sillok/cli.py` | `sillok migrate` · `sillok serve` · `sillok ingest` · `sillok mcp` |
| `scripts/` | 문서 게이트, 그 게이트의 고장 주입, 증거 수집기, 색인 목록 대조, 10단계 스모크와 그 고장 주입 |
| `.github/workflows/evidence.yml` | CI. 증거 수집기 하나만 돈다 |
| `tests/` | pytest |

## 라이선스

[Apache-2.0](LICENSE).

공개돼 있지만 **개인 도구**입니다.
기여 절차도, 이슈 템플릿도, 하위호환 약속도 없습니다.
