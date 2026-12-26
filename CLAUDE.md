# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 이 저장소의 성격

**문서가 먼저이고 코드가 따라온다.** 문서 자체가 계약이다.
[docs/plan.md](docs/plan.md) §7의 **1–10단계가 전부 구현돼 있다.**
(진행 상태 정본은 `plan.md` §7·§9다. 아래는 미러다.)
있는 것: `docker-compose.yml`+`Dockerfile`(db+api), `migrations/*.sql`,
`src/sillok/`(config · migrations 러너 · api · ingest·search 규칙 · workspace 걸음 ·
MCP 도구 표면 · 질의 원장 기록 · CLI `migrate`/`serve`/`ingest`/`mcp`), `tests/`.
**업무 라우트는 아홉이다** — `POST /v1/events` · `GET /v1/stats/events` · `GET /v1/status` ·
`POST /v1/ingest`(5단계, MCP 에는 노출하지 않는다) · `POST /v1/search/docs` · `POST /v1/search/events` ·
`GET /v1/events/{id}` · `GET /v1/files` · `POST /v1/docs/proposals`.
**MCP 는 `POST /mcp`(와 `/mcp/`) 하나이고 stdio 는 `sillok mcp` 다** (D43·D45). 두 세대를 섬기고 도구만 광고한다 (D73). 언제 먼저 찾고 언제 `save_event` 를 부르는지는 서버의 안내문(`mcp_server.INSTRUCTIONS`)이 말한다 (D109 · D110).
그 아래 다른 경로는 정직하게 404다. 스텁을 만들지 않는다.
**열린 Q 는 없다** — 남아 있던 Q48 을 D85 가 닫았다. `GET /v1/docs` 는 만들지 않기로 정했다 (D64).

저장소 지도는 [docs/conventions.md](docs/conventions.md). **시작점은 [docs/plan.md](docs/plan.md)다.**
협업 규칙은 [AGENTS.md](AGENTS.md).

이 파일은 Claude Code 전용 컨텍스트다. **여기에 정본은 없다 — 전부 미러다.**

### 문서 우선 (가장 중요한 규칙)

```text
docs/plan.md = adr/0001-v1-stack-decisions.md   >   docs/ 나머지
```

- 동작이 명세와 다르면 **코드가 틀린 것으로 본다.**
- 계약을 바꾸려면 [docs/plan.md](docs/plan.md)와 [adr/0001-v1-stack-decisions.md](adr/0001-v1-stack-decisions.md)를 **먼저** 고치고 나서 구현한다.
- ADR의 결정은 D1–D113 까지 확정. 임의로 뒤집지 않는다 (확정일은 ADR 머리와 각 `## Dnn` 제목이 적는다).
- 같은 값이 여러 문서에 있으면 사본에 정본 위치가 적혀 있다. 어긋나면 정본이 이긴다.
- **충돌 판정은 파일 서열보다 사실 소유권이 먼저다.** [docs/conventions.md](docs/conventions.md)의 문서 지도에서 그 사실을 소유한 파일이 이긴다.
  소유자가 지도에 없으면 위 서열로 판정하고, 판정 후 소유자를 지도에 추가한다.

### 아직 답이 없는 것

[docs/open-questions.md](docs/open-questions.md)에 **지금 열린 질문은 하나도 없다** —
U절의 Q48(D63 해시 범위)을 D85가 닫았다.
새 공백을 발견하면 추측으로 채우지 말고 거기에 다음 번호로 열고, 답을 ADR에 D114 이후로 적는다.

어느 Q가 어느 D로 닫혔는지는 [docs/open-questions.md](docs/open-questions.md)가 소유한다 —
여기에 그 이력의 사본을 두지 않는다.
**단계를 막는 Q는 하나도 남지 않았다** — 작업 순서 1–10단계를 이제 검증할 수 있다.
계약이 다 있다는 뜻이고 그 열 단계의 구현도 끝났다 (진행 상태 정본은 `plan.md` §7·§9다).

**아래 여덟은 이력이 아니라 지금 도는 규칙이라 미러로 남긴다.**

- **D86** — 임베딩 제공자를 부르지 않는다. `search_docs` 는 키워드 팔 하나이고 `score` 는 그 목록 위의 RRF 다.
  `embedding` 컬럼·`vector` 확장·`pgvector` 이미지는 **스키마에 남지만** 읽고 쓰는 코드가 없다 — **D87 이 지우지 않기로 닫았다** (옛 원장 덤프가 그 컬럼을 싣는다)
- **D48–D52** — 로그를 남기는 표면은 검색 둘, `client` 는 `http`·`mcp`, `hit_count` 는 돌려준 행 수다
- **D88–D90** — 문서는 원격 기본값 브랜치의 **커밋 트리**에서 읽는다. 작업 트리의 파일을 열지 않는다 (D88).
  한 DSN 을 여러 PC·저장소가 같이 쓰고, 색인은 커밋 순서로만 앞으로 간다 — 뒤·모르는 커밋·갈라진 기록·다른 `origin`(D102)은 건너뛴다 (D89, D66 개정).
  `sillok mcp` 가 뜨면 뒤에서 fetch 하고 `origin/HEAD` 를 원격의 기본값 브랜치로 옮긴 뒤(D103) 색인한다. 인스턴스는 자기 라벨(`SILLOK_PROJECT`, 없으면 `origin` 이름을 소문자로)만 연다 (D90).
  가드 없는 옛 판은 색인을 되돌리는 것을 못 막는다 — DSN 을 공유하는 PC 는 모두 D89 이후의 판이어야 한다
- **D92–D95** — 공유 DB(Supabase)를 쓰는 PC 는 Service 의 DSN 하나만 든다. 그 역할이 superuser 가 아니고 `sillok_service` 를 상속하며 표의 주인 그 자체가 아니면(표가 없어도) 적용하지 않고
  도장(`kb_schema.version`)만 읽는다 — 적용은 주인의 DSN 으로 `sillok migrate` 를 한 번. 옛 마이그레이션 파일은 스키마를 바꾸지 않고만 고친다 (D92).
  `sillok mcp` 만은 DB 에 **닿지 못하면** 끝내지 않고 도구를 열어, 부를 때마다 그 확인부터 한다 — 닿은 뒤의 거절은 종료 코드 1 이다 (D104).
  러너는 파일마다 `kb_` 표의 남의 권한을 걷고(D94), Supabase 호스트는 동봉한 루트로 `verify-full` 이고 포트 `6543`(트랜잭션 모드)에는 붙지 않는다 (D93·D95). 구현 상태는 `plan.md` §7 의 실사용 2단계 목록
- **D96** — 키워드 질의는 AND 가 아니다. `plainto_tsquery` 의 렉심에서 조사·어미를 떼고(목록은 코드 상수 — 고치면 D96 의 셋으로 다시 잰다, D101) 머리 일치(`:*`)로 맞추며,
  질의 무게(IDF — 행 수는 적어도 300 으로 본다)의 40%(서로 다른 낱말을 셋 이상 맞힌 행은 30%)를 덮는 청크·이벤트만 낸다 (D112). 한글이 없는 질의는 영어 기능어를 뺀다. 맞힌 무게가 같으면 그대로 맞힌 행이 머리만 맞힌 행보다 먼저다. 낱말이 열여섯을 넘으면 `VALIDATION`. 연산자(`"` · `or` · `-낱말`)를 쓴 이벤트 질의는 websearch 그대로
- **D97** — 저장소 뿌리가 Claude Code 플러그인이다(`.claude-plugin/`). 매니페스트가 셸의 `SILLOK_DATABASE_URL` 을 서버의 `DATABASE_URL` 로 넘긴다 — 프로그램은 그 이름을 읽지 않고, 기본값을 두지 않는다. 주인의 DSN 만 주고 `DATABASE_URL` 이 없으면 러너가 멈춘다.
  사용자 범위로 깔면 여는 저장소마다 자동 색인이 돈다. 휠은 설치 길이 아니다
- **D98** — 문서 하나의 실패는 그 문서만 빠뜨리고 run 은 `partial` 로 끝난다(삭제도 반영). 다음 문서에서도 같을 실패(디스크·권한·시한·git)와 읽은 문서 0건은 `failed` 이고, 연결이 끊기면 행이 `running` 으로 남아 다음 run 이 회수한다.
  순서 가드의 S 는 마지막 `ok`·`partial` run 이다. 사유는 닫힌 코드로 `kb_status` 의 `last_run` 에 실리고 문구(`error`)는 HTTP 에 싣지 않는다. taxonomy 밖의 `doc_type`·`status` 는 적힌 그대로 싣는다
- **D99** — 자동 fetch 는 저장소 설정(`.git/config`)에 허용 목록 밖의 키가 있으면 돌지 않는다(색인은 계속). 새 git 호출은 `gitsource._run`(원격에 닿으면 `_talk`)을 거친다 — 절대 경로 · 훅 끔 · 전송 닫힘.
  함정 — `git remote set-head` 는 `core.hooksPath` 를 비워도 저장소의 훅을 돌린다 (git 2.47 실측, D103).
  허용 목록은 `gitsource._FETCH_KEYS`(키) · `_IDLE_SECTIONS`(구역)이고, 해가 없다는 것을 두 판의 git 으로 확인한 것만 더한다

## 핵심 불변식

Sillok은 RAG 플랫폼이 아니라 **저장 위치를 강제하는 지식 원장**이다. 모든 설계 판단이 여기서 나온다.

- **Git** = 현재 진실만 (현재형 규범, 최신본 하나)
- **Postgres** = 사건 원장(`kb_events`) + Git 문서의 검색 인덱스(`kb_documents`/`kb_chunks`)
- **AI**는 MCP 도구가 반환한 행 몇 개만 본다. 문서를 대화에 통째로 넣지 않는다.
- 적재량이 늘어도 질의당 토큰은 거의 고정 — "관련 문서 전부" 반환은 설계 위반.

분류 판단은 감으로 하지 않고 [docs/skills/sillok-storage/SKILL.md](docs/skills/sillok-storage/SKILL.md)의 결정 트리를 따른다.
그 SKILL 폴더는 동시에 **배포 산출물**이다 — 플러그인이 싣고(D97), 플러그인 없는 프로젝트로는 복사한다. 사본이 아니라 원본을 고친다.

## 확정 스택 (뒤집지 말 것)

> 정본: [adr/0001-v1-stack-decisions.md](adr/0001-v1-stack-decisions.md) — 값이 다르면 정본이 이긴다.

| 항목 | 값 |
|---|---|
| 언어/프레임워크 | Python, FastAPI, MCP Python SDK |
| DB | PostgreSQL 16+, 확장 `vector`(pgvector) · `pg_trgm` — 둘 다 선언만 있고 쓰지 않는다 (D34 · D86) |
| 임베딩 | **없다 (D86).** 검색은 `tsv` 키워드만. `embedding vector(1536)` 컬럼은 채우는 코드 없이 남는다 |
| tsvector 구성 | `simple` (한·영 혼용) |
| MCP | stdio + Streamable HTTP, **같은 앱** |
| Service 주소 | `http://127.0.0.1:8080` |
| 인증 | 로컬 무인증(루프백 `Host`·`Origin`·교차 사이트 게이트, D67·D77). 외부 노출 시에만 `Authorization: Bearer` |
| 배포 | Docker Compose (db + api 2개). `api` 는 비루트·읽기 전용 루트 — `docker cp` 불가, 파일은 표준입력 (D18). 이벤트 덤프는 저장소 밖 (D37). 요청은 원장을 못 고치는 `sillok_api` 로, 러너만 주인으로 붙는다 (D80) |
| 런타임 | CPython 3.12, uv, pytest (D18) |
| 환경변수 | `DATABASE_URL` + `SILLOK_HOST`·`SILLOK_PORT`·`SILLOK_WORKSPACE`·`SILLOK_BEARER_TOKEN`·`SILLOK_MIGRATION_DATABASE_URL`·`SILLOK_PROJECT`·`SILLOK_AUTO_INGEST` (D16·D80·D90 — `OPENAI_API_KEY` 는 D86 이 뺐다) |
| 마이그레이션 | 버전 붙인 raw `.sql`, `serve` 기동 시 bind 전 멱등 적용 (D17 — Service 전용은 도장만 읽는다, D92). 인덱스·컬럼 추가는 카탈로그를 보는 DO 블록 안에만 (D81, `tests/test_schema_contract.py`) |
| CLI | `sillok ingest`, `sillok serve` (+ 러너 `sillok migrate`, stdio `sillok mcp`) |
| ingest 경로 | CLI가 Service 함수를 인프로세스 호출. CLI는 자기 SQL을 갖지 않는다 (D19) |
| 색인 경로 | `docs/**`, 루트 `README*`, `adr/**` — 이 셋만 |
| 사람 UI | JSON 현황 API만. **웹 페이지는 v1 비범위** |
| 비밀키 | `SILLOK_BEARER_TOKEN`은 env. 레포에 넣지 않음 |

임베딩을 다시 들이려면 새 결정이 필요하다 — 제공자·차원·재색인이 따라온다 (D86).

## 아키텍처

```text
Postgres          kb_documents, kb_chunks, kb_events, kb_ingest_runs, kb_query_logs
Knowledge Service FastAPI — DB를 만지는 유일한 문 (단위는 함수지 HTTP가 아니다, D19)
출구              MCP 도구 8개 + Skill + JSON 현황 API
```

**MCP와 사람용 UI는 DB에 직접 붙지 않는다.** 사람용 UI는 HTTP API만 부르고 MCP 도구는 Service 함수를 인프로세스로 부른다 (D45·D46).
API와 MCP 도구는 **같은 Service 함수를 탄다** (도구별로 로직을 복제하지 않는다). stdio 는 별도 프로세스 `sillok mcp` 다.

### 도구 ↔ 엔드포인트 (이름 고정)

| MCP 도구 | HTTP |
|---|---|
| `search_docs` | `POST /v1/search/docs` |
| `search_events` | `POST /v1/search/events` |
| `get_event` | `GET /v1/events/{id}` |
| `get_file` | `GET /v1/files` |
| `save_event` | `POST /v1/events` |
| `save_doc` | `POST /v1/docs/proposals` |
| `event_stats` | `GET /v1/stats/events` |
| `kb_status` | `GET /v1/status` |

MCP에 노출하지 않는 HTTP: `POST /v1/ingest` 하나다 (D64).
`POST /v1/ingest`는 삭제 대상이 아니라 CLI와 **같은 Service 함수의 HTTP 얼굴**이다. 운영자 진입점은 CLI (D20).
도구 이름과 입출력 JSON 전문은 [docs/service-and-mcp.md](docs/service-and-mcp.md). MCP 도구 설명문은 짧게 — 길면 모델이 도구를 안 고른다.

공통 응답: `{ "ok": true, "data": {} }` / `{ "ok": false, "error": { "code": "...", "message": "..." } }`
에러 코드 → HTTP (D21): `VALIDATION` 422 · `UNAUTHORIZED` 401 · `NOT_FOUND` 404 · `CONFLICT` 409(D32 동시 ingest · D38 `base_hash` 불일치) · `INTERNAL` 500 · `BUSY` 503(D82 요청 DB 자리 없음) · `UNAVAILABLE` 503(D100 DB 에 닿지 못함)
`INTERNAL`의 `message`는 고정 문자열 `internal error`. 예외 문구를 싣지 않는다 — DSN·토큰·키가 새는 길이다.

## 구현 순서 (이 순서를 어기지 말 것)

열 단계의 목록은 [docs/plan.md](docs/plan.md) §7 이 소유한다 — 여기 다시 적지 않는다.
요지는 **임베딩 없이 도는 것부터** 세운다는 것이고, 단계를 막는 Q 는 그 절의 문장을 Q 게이트가 읽어 강제한다.

## 절대 금지

- 이벤트 이력을 `docs/`에 append — 이 경로가 존재하면 프로젝트가 실패한 것
- `save_doc`이 Git에 직접 커밋 — v1은 **제안 본문/diff 반환만**
- MCP에 임의 SQL 도구, 전체 덤프, 이벤트 일괄 삭제 노출
- 통계에 벡터 검색 사용 — `event_stats`는 SQL 필터 + `COUNT`/`AVG`만
- 기본 `top_k > 8` (최대 12)
- 빈 결과에 모델이 채울 문장을 API가 넣기 — `{ "results": [] }` 그대로
- 반복 원인의 Git 자동 승격 — v1은 `repeat_causes` 통계와 *제안*까지만
- 범위 확장: SCAManager, 전사 검색, 공개 라이브러리 문서(Context7류), 지식그래프, 웹 UI, n8n, 다른 IDE 의 Plugin — 비목표·미룸의 정본은 [docs/spec.md](docs/spec.md), 웹 UI·n8n 은 ADR(D12 · `나중에 바꿔도 되는 것`)

## 이벤트 검증 (거절 규칙)

`save_event`는 필수 필드가 없으면 **저장하지 않고 `VALIDATION`으로 거절**한다. 관대하게 채우지 않는다.

- 필수: `project`, `kind`, `title`, `summary`, `occurred_at`(ISO-8601, 오프셋 필수), `result` — `title`·`summary` 는 공백뿐이면 누락
- `kind`: `success` | `failure` | `incident` | `decision`
- `result`: `success` | `failure` | `partial` | `unknown`
- `severity`(선택): `low` | `medium` | `high` | `critical`
- 앞의 사건을 가리키는 `repeats`(같은 원인의 재발) · `supersedes`(거기 적힌 것이 이제 틀림)는 그 project 의 사건 id 다. `payload` 의 키로 저장되고 읽을 때 `superseded_by` 로 보인다 (D113)
- `summary` 2000자 초과 거절. 나머지 필드·검색 질의·요청 본문의 천장은 D25·D58·D68·D96

## 검색 규칙

- 문서: `tsv` 키워드 팔 하나, `score` 는 그 목록 위의 RRF(`k=60`) (정의는 D33 · D86). 질의는 덮음 규칙이다 — AND 가 아니다 (D96). `history`·`plans`·`releases`·`reports` 폴더와 `stale`·`superseded` 문서는 맞힌 무게에 0.9 를 곱해 순서를 정한다 (D111)
- 이벤트: **필터(project, kind, module, 기간) 안의 행만** 내고 키워드로만 찾는다 (D34). 낱말의 무게는 project 전체에서 센다 (D96)
- 식별자·에러코드·날짜·건수는 벡터로 풀지 않는다 (필터/SQL)
- 임베딩은 없다 — 문서도 이벤트도 벡터로 찾지 않는다 (D34 · D86)
- 재색인은 `(project, repo, path)` 단위로 청크 삭제 후 insert
- 검색 0건도 `kb_query_logs`에 `hit_count=0`으로 남긴다 (`plan.md` §9 의 마지막 완료 조건)

## 검증 명령

```bash
node scripts/evidence.mjs              # PR 증거를 한 번에. CI(ubuntu)도 PR 마다 같은 것을 돌고 머지를 막는다 (D74)
node scripts/check-layout.mjs          # 문서 게이트만
node scripts/check-layout.test.mjs     # 그 게이트가 실제로 무는지 (고장 주입 + 메타)
docker compose up -d --wait            # db + api (5432 미게시, 8080 만 게시)
curl -i http://127.0.0.1:8080/v1/nope  # 404 + 공통 봉투. detail 이 새면 계약 위반
node scripts/smoke.mjs                 # 10단계 스모크. 살아 있는 8080 이 필요하다 (D53)
uv run pytest -q                       # 호스트. DB 검사는 skip 된다
docker compose --profile test run --rm test   # DB 검사까지 (D22)
```

**호스트에서는 skip이 나오는 것이 정상이다.** `skip 0`은 D16이 막은 `5432`를
게시했다는 신호이지 더 나은 결과가 아니다 — 보고할 때 skip 개수를 빼지 않는다.
개수는 문서에 적지 않는다. 적으면 검사가 늘 때마다 낡는다.
DB 검사까지 돌리려면 `docker compose --profile test run --rm test` (D22, `5432`는 닫힌 채).
호스트에서 DB에 붙어야 하면(`pytest`의 DB 검사, `sillok migrate`)
`compose.override.example.yml`을 `compose.override.yml`로 복사한다.

`check-layout.mjs` 는 문서 게이트다. 문서를 옮기거나 링크를 고친 뒤 반드시 돌린다 — 실패 시 종료 코드 1.
무엇을 보는지는 [문서 게이트가 검사하는 것](docs/conventions.md#문서-게이트가-검사하는-것)이 소유한다 — 여기에 부분 목록을 다시 두지 않는다. 부분 목록은 완결 목록처럼 읽힌다.
함정 — **코드·주석만 바꿔도 붉을 수 있다**; 머지 후 뜻을 잃는 지시어(`이 PR` 등)는 커밋 해시·날짜·PR 번호로 고정한다;
`.md` 의 맨 `§N` 은 실패다 — `§N` 바로 앞에 링크·코드 스팬에 쓴 파일 이름·`Dnn`·`아래` 중 하나를 둔다.

한 변경이 나가는 절차와 PR 하나의 증거는 [AGENTS.md](AGENTS.md)가 소유한다.

## 이 저장소의 규약

- **문서 front matter**: `docs/**`와 `adr/**`의 각 문서는 `title`·`doc_type`·`status`·`module`을 YAML front matter로 갖는다. 필드는 `kb_documents` 컬럼과 1:1이다. `AGENTS.md`/`CLAUDE.md`는 색인 대상이 아니므로 예외다.
- **루트 `README*`는 반대다 (D29)**: front matter를 **갖지 않는다** — GitHub가 최상단에 표로 렌더한다. 네 값은 ingest가 경로(`readme`·`current`·`null`)와 첫 H1(`title`)에서 유도한다. 게이트가 양방향으로 본다.
- **README 어조·개행**: [docs/conventions.md](docs/conventions.md)가 소유한다. 요지는 한국어 README의 산문은 합쇼체, 제목·표 셀은 개조식, 줄은 문장 경계에서 끊고 표시폭 100칸 이내.
- **자기 색인**: 이 저장소의 배치는 Sillok 자신의 색인 경로(D9)를 따른다. 첫 ingest 스모크는 이 레포를 대상으로 돌린다.
- **작업 단위**: 모든 변경은 브랜치 + PR. `main`에 직접 커밋하지 않는다.
- 이벤트는 Git에 원본이 없는 유일한 데이터 → **백업 대상**. 문서 인덱스는 언제든 재생성 가능.
