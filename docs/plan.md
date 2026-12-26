---
title: Sillok 구현 계약
doc_type: other
status: current
module: null
---

# Sillok — 구현 계약

상위: [README](../README.md) · 협업 규칙: [AGENTS.md](../AGENTS.md)

이 파일이 **구현 에이전트가 먼저 읽는 문서**다. 사람용 기획서가 아니라 계약이다.

## 우선순위

```text
docs/plan.md = adr/0001-v1-stack-decisions.md   (이 둘이 이긴다)
        >  spec.md, data-model.md, service-and-mcp.md, conventions.md, skills/**
```

**충돌 판정은 두 단계다.**

1. **사실 소유권이 먼저다.** [conventions.md](conventions.md)의 문서 지도에서 그 사실을 정본으로 소유한 파일이 이긴다.
2. **소유자가 지도에 없으면** 위 서열로 판정하고 — 이 파일과 [adr/0001-v1-stack-decisions.md](../adr/0001-v1-stack-decisions.md)가 이긴다 — 판정 후 **그 사실의 소유자를 문서 지도에 추가한다.**

서열만으로 판정하면 문서가 늘 때마다 서열을 다시 협상해야 한다.
계약을 바꾸려면 이 파일과 ADR을 먼저 고치고 나서 하위 문서와 구현을 맞춘다.

어느 하위 문서가 무엇을 정본으로 소유하는지는 [conventions.md 의 문서 지도](conventions.md#문서-지도)가 정한다 — 여기에 사본을 두지 않는다.

---

## 0. 한 줄

Git에는 현재 진실만. Postgres에는 사건 원장과 문서 인덱스만.
AI는 MCP로 행 몇 개만 읽고 쓴다. 문서를 대화에 통째로 넣지 않는다.

이름: **Sillok**. SCAManager는 범위 밖.

## 1. 푸는 문제

프로젝트 md에 규칙과 성공/실패 이력이 같이 쌓이면:

- 위키가 로그가 된다
- 모델이 큰 파일을 읽어 토큰을 쓰고 틀린다
- 건수·재발을 글에서 집계할 수 없다

만들지 않는 것: 범용 RAG SaaS, 전사 검색, 공개 라이브러리 문서 MCP, 지식그래프 — 문제와 비목표의 정본은 [spec.md](spec.md)다.

## 2. 확정 스택 (뒤집지 말 것)

> 정본: [adr/0001-v1-stack-decisions.md](../adr/0001-v1-stack-decisions.md) — 값이 다르면 정본이 이긴다.

| 항목 | 값 |
|---|---|
| 구현 언어 | Python, FastAPI, MCP Python SDK |
| DB | PostgreSQL 16+, 확장 `vector`(pgvector) · `pg_trgm` — 둘 다 선언만 있고 쓰지 않는다 (D34 · D86) |
| 임베딩 | **없다 (D86).** 검색은 `tsv` 만. `embedding vector(1536)` 컬럼은 채우는 코드 없이 스키마에 남는다 |
| Git 쓰기 | `save_doc`는 제안 본문만. 커밋 없음 |
| 원문 | 행의 커밋에서 `get_file` — 작업 트리를 열지 않는다 (D88) |
| 프로젝트 | `project` 문자열 필수 — CLI `ingest` 만 빼면 인스턴스의 라벨 (D90) |
| MCP | stdio + Streamable HTTP, 같은 앱 |
| 인증 | 로컬 없음(루프백 `Host`·`Origin`·교차 사이트 게이트, D67·D77). 외부 HTTP면 Bearer |
| 색인 | CLI `sillok ingest`, 그리고 `sillok mcp` 가 뜰 때 자동으로 (D90). 원천은 원격 기본값 브랜치의 커밋이다 (D88) |
| 색인 경로 | `docs/**`, 루트 `README*`, `adr/**` |
| 이벤트 | 필수 필드 없으면 거절 |
| 승격 | `repeat_causes` 통계와 제안까지만 |
| 사람 UI | `GET /v1/status` 등 JSON. **웹 페이지 없음** |
| 배포 | Docker Compose (db + api 2개). 테스트용 `test`는 `profiles` 게이트라 기본 `up`에 없다 (D22) |
| 본문 언어 | 한·영 혼용, tsvector `simple` |
| 공개 | 공개 저장소 (D26). `개인 도구`라는 성격은 그대로다 |
| 런타임 | CPython 3.12, uv, pytest (D18) |
| 환경변수 | `DATABASE_URL` 하나 + `SILLOK_*` 7개 (D16·D80·D90 — `OPENAI_API_KEY` 는 D86 이 뺐다) → [.env.example](../.env.example) |
| 마이그레이션 | 버전 붙인 raw `.sql`, `serve` 기동 시 bind 전에 멱등 적용 (D17) |
| ingest 경로 | CLI가 Service 함수를 인프로세스 호출. **CLI는 자기 SQL을 갖지 않는다** (D19) |

## 3. 세 층

```text
Postgres          kb_documents, kb_chunks, kb_events, ingest/query logs
Knowledge Service FastAPI. DB의 유일한 문 — 단위는 함수지 HTTP가 아니다 (D19)
출구              MCP 도구 + Skill + JSON 현황
```

상세: [spec.md](spec.md). n8n은 v1에서 안 만든다. Claude Code 플러그인은 D97 이 만든다.

## 4. 저장 규칙 (모델이 매 저장에 적용)

전문: [skills/sillok-storage/SKILL.md](skills/sillok-storage/SKILL.md).

- 내일 구현이 달라지는 현재 규칙 → Git 후보 → `save_doc` (제안)
- 날짜·시도·성공실패가 핵심 → `save_event`
- 한 글에 둘 다 있으면 결론만 제안, 과정은 이벤트
- 레포에 md를 임의 append 하지 않음

이벤트 필수: `project`, `kind`, `title`, `summary`, `occurred_at`, `result`
`kind`: success | failure | incident | decision
`result`: success | failure | partial | unknown
`summary` 2000자 초과 거절 — 나머지 필드·검색 질의·요청 본문의 천장은 ADR D25·D58·D68·D96

## 5. 구현해야 하는 표면

도구 이름 고정. 바꾸지 않음. 이름과 입출력 계약의 정본은 [service-and-mcp.md](service-and-mcp.md)다 — 아래 표의 두 열은 그 [MCP 도구](service-and-mcp.md#mcp-도구) 표에서 도구 이름과 대응 API 열의 사본이다.

| MCP | HTTP |
|---|---|
| `search_docs` | `POST /v1/search/docs` |
| `search_events` | `POST /v1/search/events` |
| `get_event` | `GET /v1/events/{id}` |
| `get_file` | `GET /v1/files` |
| `save_event` | `POST /v1/events` |
| `save_doc` | `POST /v1/docs/proposals` |
| `event_stats` | `GET /v1/stats/events` |
| `kb_status` | `GET /v1/status` |

MCP에 노출하지 않는 HTTP: `POST /v1/ingest` 하나다 (D64 가 `GET /v1/docs` 를 뺐다).
MCP 는 도구 여덟 말고 아무것도 광고하지 않고, `initialize` 핸드셰이크 세대와 2026-07-28 세대를 다 섬긴다 (D73).

추가로 CLI: `sillok ingest`, `sillok serve`. 인자 계약은 D19 — 색인 경로는 플래그가 아니라 항상 D9다.
`POST /v1/ingest`는 삭제 대상이 아니라 같은 함수의 HTTP 얼굴이다 (D20). 운영자 진입점은 CLI.
마이그레이션 러너 `sillok migrate`는 D17이 정한 별도 명령이고 D8이 정한 CLI 두 개에 포함되지 않는다.
stdio 표면 `sillok mcp` 도 마찬가지다 — D45가 정한 별도 명령이고 그 둘에 들어가지 않는다.

금지: 임의 SQL 도구, 전체 덤프, 기본 `top_k` > 8 (최대 12), 통계에 벡터.

빈 검색은 `{ "results": [] }`. 모델이 채울 문장을 API가 넣지 않음.
Service 기본 `http://127.0.0.1:8080`.

## 6. 데이터 (요약)

테이블: `kb_documents`, `kb_chunks`, `kb_events`, `kb_ingest_runs`, `kb_query_logs`.
DDL은 [data-model.md](data-model.md)를 그대로 쓴다. 단 **v1 은 HNSW 를 만들지 않는다 (D33)** —
행이 적어 이득이 없고, `kb_events` 쪽은 채울 값이 아예 없다 (D34).

- 문서 원본은 Git. DB는 해시·청크 인덱스
- 이벤트는 Git에 없는 원장. **백업 대상** — 절차는 [operations.md](operations.md)가 소유한다 (D54)
- 재색인: `(project, repo, path)` 단위로 청크 삭제 후 insert
- 검색: `tsv` 키워드. 식별자·날짜·건수는 필터/SQL
- 임베딩은 없다 — 문서도 이벤트도 벡터로 찾지 않는다 (D34 · D86)

## 7. 작업 순서 (이 순서를 어기지 말 것)

**단계를 막는 Q 는 하나도 남지 않았다 — 1–10단계를 이제 검증할 수 있다.**
검증할 수 있다는 것은 **계약이 다 있다**는 뜻이다. 진행 상태는 아래 §9가 소유하고, 열 단계가 다 구현돼 있다.
어느 Q 가 어느 D 로 닫혔는지는 [open-questions.md](open-questions.md)가 소유한다 —
그 이력의 사본을 여기 두지 않는다. 여기가 소유하는 것은 **아래 한 줄**, 즉 어느 단계가 어느 Q에 걸리는가다.
공백은 단계별로 걸린다 — **4단계 전에 Q16·Q18·Q21**, 5단계 전에 Q6·Q7·Q10,
6단계 전에 Q8·Q9, 7단계 전에 Q12·Q15·Q19·Q20, 8단계 전에 Q17, 9단계 전에 Q32가 필요하다.
[open-questions.md](open-questions.md)를 참조하고, 답이 없는 항목을 추측으로 채우지 않는다.

> **위 문장은 `scripts/check-layout.mjs`가 읽어 강제한다.** Q가 다 풀려도 절을 지우지 않는다 —
> 해결 표시는 [open-questions.md](open-questions.md)가 하고, 여기서 절이 사라지면 그 단계가 무방비가 된다.
> 절이 없으면 검사가 실패한다.

1. Compose: Postgres + pgvector. `5432`는 호스트에 게시하지 않는다 (D16)
2. 마이그레이션 — `001` 확장 → `002` 스키마, 전부 멱등 ([data-model.md](data-model.md) DDL, D17)
3. FastAPI 골격, 공통 `{ok, data|error}`. 상태 매핑과 기본 응답 덮기는 D21.
   `serve`는 bind 전에 마이그레이션을 돌린다 (D17 — 2026-12-22 D92 의 Service 전용은 도장만 읽는다). 업무 라우트는 아직 붙이지 않는다
4. `save_event` / `event_stats` / `kb_status` (임베딩 없이도 동작)
5. ingest: 경로 스캔, 해시, 청크, tsv. ~~키 있으면 임베딩~~ — 임베딩 패스는 D86 이 걷어냈다
6. `search_docs` / `search_events` (키워드만 — D86 이 벡터 팔을 걷어냈다)
7. `get_file` (workspace), `get_event`, `save_doc` 제안
8. MCP 도구를 같은 함수에 연결 (stdio + HTTP)
9. `kb_query_logs` 기록
10. 스모크: 필드 없는 이벤트 거절, ingest 후 검색, stats

웹 UI, n8n, GitHub App, 자동 승격은 이 목록 밖이다.

**열 단계 뒤의 작업 — 실사용 1단계 (D88–D90, 2026-12-21 계약).** 문서를 커밋 트리에서 읽고, 한 DB 를 여러 PC 가 커밋 순서로 같이 쓰며,
`sillok mcp` 가 뜨면 색인한다. Windows·macOS·Linux 에서 Docker 없이 돈다. 진행 상태:

- [x] 계약 — D88–D90 · Q53
- [x] 커밋 트리에서 읽기 (D88) · 라벨 (D89 ⑤ · D90 ③④⑤) — 두 환경변수는 `.env.example` · compose `api` 에 함께 들어왔다
- [x] 순서 가드 · `force` (D89 ①–④) — D19 블록의 `--force`, README · operations 의 D66 사본과 "`0` 은 `ok` 일 때만" 사본(건너뜀도 `0`)을 함께 고쳤다
- [x] 세션 시작 자동 색인 (D90 ①②) — README 두 개의 환경변수 표에 `SILLOK_AUTO_INGEST` 를 함께 넣었다
- [x] 세 OS 네이티브 CI (D91) — `native` 작업 · `scripts/native_smoke.py`

**실사용 2단계 — 공유 DB(Supabase) 보강 (D92–D95, 2026-12-22 계약).** PC 는 Service 의 DSN 하나만 들고, 주인이 업그레이드 때 한 번 적용한다. 진행 상태:

- [x] 계약 — D92–D95 · Q55
- [x] 풀러의 역할 이름 · `current_user` 확인 (D93) · 남의 권한 걷기 (D94) · Supabase 인증서 검증 (D95)
- [x] 도장 `kb_schema` · Service 전용 기동 (D92)

**실사용 3단계 — 한국어 질의 (D96, 2026-12-22 계약).** 질의 쪽에서 조사·어미를 떼고, 질의 무게의 45%(→ D112 의 문턱)를 덮는 행만 낸다. 스키마는 그대로다. 진행 상태:

- [x] 계약 — D96 · Q56
- [x] `search_docs` · `search_events` 의 덮음 규칙과 낱말 상한 (D96 ①–⑥)

**실사용 4단계 — 설치 한 줄 (D97, 2026-12-23 계약).** 저장소 뿌리가 Claude Code 플러그인이다. 진행 상태:

- [x] 계약 — D97 · Q57
- [x] 매니페스트 둘 · 매니페스트로 띄우는 스모크 (D97 ①–④ · ⑥)
- [x] README 의 설치 절 · operations 의 공유 DB 세우기와 백업 (D97 ⑤ · ⑦)

**실사용 5단계 — 2026-12-23 전체 감사의 후속 (D98–).** 남의 저장소와 공유 DB 에서 조용히 어긋나는 자리를 차례로 닫는다. 진행 상태:

- [x] 문서 하나의 실패가 색인을 멈추지 않고 `kb_status` 가 마지막 run 을 말한다 (D98 · Q58)
- [x] 자동 fetch 가 저장소 설정이 시키는 명령을 돌리지 않고 git 을 절대 경로로 부른다 (D99 · Q59)
- [x] DB 왕복마다 시한이 있고 DB 에 닿지 못한 것을 `UNAVAILABLE` 로 말한다 (D100 · Q60)
- [x] 질의의 꼬리 떼기가 `결과는` 을 `결` 로 줄이지 않고 흔한 어미를 뗀다 (D101 · Q61)
- [x] 라벨이 같은 다른 저장소와 포크가 색인을 가져가지 않고 `kb_status` 가 색인의 저장소를 말한다 (D102 · Q62)
- [x] 자동 fetch 가 원격의 기본값 브랜치를 따라가고, 저장소를 열지 못한 까닭을 말하고, 행이 적은 이름으로 파일을 열지 않는다 (D103 · Q63)
- [x] `sillok mcp` 가 DB 에 닿지 못한 채 떠도 닿으면 그 세션에서 도구와 색인이 돌아오고, 프로그램이 제 판을 말한다 (D104 · Q64)
- [x] 저장소 하나가 공유 DB 를 채우지 않는다 — 문서 하나와 자동 색인 한 번의 크기에 상한이 있다 (D105 · Q65)
- [x] 구분선으로 시작하는 문서의 글이 색인에서 빠지지 않는다 (D106 · Q66)
- [x] 플러그인이 도는 플랫폼이 적혀 있고, 의존성을 올려 하나가 빠지면 검사가 운다 (D107 · Q67)
- [x] 저장소 이름을 적힌 대로 준 `project` 가 소문자 라벨과 갈라지지 않는다 (D108 · Q68)
- [x] 서버가 언제 사건을 남기는지 말한다 — 시키지 않은 장애와 결정도 모델이 남긴다 (D109 · Q69)
- [x] 서버가 언제 먼저 찾는지 말한다 — 전에 되돌린 방식을 다시 시키면 모델이 그 기록부터 찾는다 (D110 · Q70)
- [x] 지난 일을 적은 문서를 지금의 문서 뒤에 낸다 (D111 · Q71)
- [x] 답이 있는 문서를 문턱이 덜 빼고, 영어 문장 질의를 거절하지 않는다 (D112 · Q72)
- [x] 같은 원인의 재발이 글이 달라도 세어지고, 틀렸다고 밝혀진 사건을 찾으면 지금 따를 사건이 보인다 (D113 · Q73)
- [x] 원장의 백업이 지난 세대를 남기고, 행이 없거나 잘린 덤프는 옮기지도 붓지도 않는다 (D37 · D54, [operations.md](operations.md#이벤트-백업))

## 8. 협업

규칙 전문: [AGENTS.md](../AGENTS.md).

- 코드가 이 문서와 다르면 코드가 틀린다
- 계약을 바꾸려면 이 파일과 [adr/0001-v1-stack-decisions.md](../adr/0001-v1-stack-decisions.md)를 먼저 고친다
- 비밀키를 레포에 넣지 않는다. `SILLOK_BEARER_TOKEN`은 env

## 9. v1 완료 조건

- [x] Compose로 DB가 뜬다 — 2026-08-31 실측. `pgvector/pgvector:pg16` healthy,
      `001`·`002` 적용 후 확장 `vector`·`pg_trgm`, 테이블 5개,
      `kb_chunks.embedding`·`kb_events.embedding` 모두 `vector(1536)`
- [x] 필수 필드 없는 `save_event`가 `VALIDATION`으로 거절된다 — 2026-08-31 실측.
      `POST /v1/events {}` → 422 `{"code":"VALIDATION","message":"missing required field: project, kind, …"}`.
      오프셋 없는 `occurred_at`도 같은 코드로 거절된다 (D25)
- [x] ingest가 `docs/**`, 루트 `README*`, `adr/**`만 먹는다 — 2026-09-01 실측.
      이 저장소를 대상으로 돌아 게이트의 색인 목록과 **같은 파일을 먹었고**,
      두 번째 run 은 아무것도 바꾸지 않았다(해시가 유일한 변경 판정이다).
      대조는 `scripts/check-index-parity.mjs` 가 매번 한다 — 파일 수를 여기 적지 않는다. 문서가 자라면 낡는다
- [x] `search_docs`, `search_events`, `event_stats`가 한 project에서 돈다 — 2026-09-01 실측.
      키가 없어 벡터 팔은 비어 있고 그것이 D2 의 정상 상태다. RRF 는 한 목록 위에서
      그 순위의 단조 재표기이므로 순서는 키워드 순서와 같다.
      **2026-09-04 에 키를 넣고 같은 자리를 다시 쟀다** — 위 문장은 키가 없을 때의 것이고
      여전히 참이다. 두 팔이 다 찬 상태는 아래 `키가 있던 상태` 절이 적는다.
      **2026-12-20 D86 이 벡터 팔을 걷어냈다** — 지금은 키 없던 그 상태가 유일한 상태다
- [x] `get_file`이 workspace의 해당 path를 돌려준다 — 2026-09-02 실측.
      살아 있는 Service 에 대고 `docs/plan.md`를 열었고 응답은 파일이 아니라 4000자 창이었다.
      창을 이어 붙이면 파일 전체이고, 색인 밖(`docker-compose.yml`·`.env`)과 `./`가 붙은 경로는 404다 —
      **색인이 곧 허용 목록이다** (D36)
- [x] `save_doc`이 Git을 변경하지 않는다 — 2026-09-02 실측.
      CRLF로 저장된 `docs/spec.md`에 LF 본문을 제안하니 `diff`가 빈 문자열이었고(D41),
      `base_hash` 불일치는 409, 접두사 없는 해시는 422였다. 응답이 전부이고 파일은 그대로다
- [x] MCP 도구 8개가 Service와 동일 동작 — 2026-09-03 실측.
      같은 인자로 두 얼굴을 태워 **봉투를 글자까지 대조**하는 검사가 판정한다 (D46).
      성공과 `VALIDATION`·`NOT_FOUND`·`CONFLICT`·`INTERNAL` 을 덮는다.
      `POST /mcp` 는 살아 있는 스택에서도 도구 여덟을 돌려주었다
- [x] 검색 0건이 `kb_query_logs`에 `hit_count=0`으로 남는다 — 2026-09-03 실측.
      살아 있는 8080 에 0건 확정 질의를 던지니 `{"results": []}` 였고 `zero_hit_queries` 가 0 에서 1 이 됐다.
      행은 `hit_count=0` · `hit_paths={}` · `filters={}` 였다. 히트 있는 질의에서는
      `hit_paths` 에 `README.md` 가 **두 번** 들어온다 — 문서당 상한이 2이고 중복을 접지 않기 때문이다 (D49).
      MCP 얼굴로 같은 인자를 보내면 `client` 만 `mcp` 로 다르고 `filters`·`hit_count` 는 같다.
      ~~**문서 벡터가 있으면 조건이 붙는다** (D65)~~ — D86 이후로는 벡터 팔이 없어 그 조건이 없다.
      `search_docs` 의 0건은 다시 키워드가 찾지 못한 질의다 — D96 이후로는 질의 무게의 문턱(D112)을 넘은 청크가 없는 질의다

이 저장소 자신이 색인 경로 규칙을 따르므로, **첫 ingest 스모크는 이 레포를 대상으로 돌린다.**

### 키가 있던 상태

2026-09-04 부터 키가 막힌 2026-09-26 까지 `OPENAI_API_KEY` 를 넣은 설치에서 두 팔이 다 찬 RRF 를 쟀다 (D31 · D33).
**그 길은 D86 이 걷어냈다** — 아래 판정 명령도, 위 여덟 항목도 키 없이 도는 지금의 상태를 잰다.
그때의 측정치는 이 문서가 아니라 이벤트 원장에 있다 — `search_events` 의 `project=sillok` · `module=ingest`(D31 백필) ·
`module=search`(D33 검색 거동). 어느 이벤트인지는 D31 · D33 이 적는다. 임베딩을 다시 들이는 일은 새 결정이다 (D86).

**v1이 끝났을 때** 판정에 쓰는 명령 (D18):

```bash
node scripts/check-layout.mjs
docker compose up -d --wait
docker compose exec api sillok ingest --project sillok
curl -sf "http://127.0.0.1:8080/v1/status?project=sillok"
node scripts/smoke.mjs
uv run pytest -q
```

> **이 블록은 목표가 아니라 도는 명령이다.** 이 순서로 돌리면 1번째가 `배치 검증 통과`,
> 2번째가 `db`·`api` 둘 다 `Healthy`, 3번째가 `ok` 로 끝난 run 하나, 4번째가 `{"ok":true,…}` 봉투,
> 5번째가 스모크 전부 `PASS`, 6번째가 호스트에서 DB 검사를 skip 한 채 통과다.
> 수치는 여기 적지 않는다 — 위 체크박스가 같은 이유로 파일 수를 적지 않는다.
> 5번째 줄이 10단계 스모크다 (D53). 6번째 줄을 전부 돌리려면 D22의 `--profile test`다.
> `exec api` 가 `sillok` 을 찾는 것은 `Dockerfile` 의 runtime 스테이지가 `/app/.venv/bin` 을
> PATH 에 넣기 때문이다. 마이그레이션을 더한 뒤에는 `api` 이미지를 다시 굽는다 —
> `migrations/` 는 `test` 서비스에만 마운트돼 있고 `api` 에는 구워져 있다 (D28 이 예고한 자리).

`sillok ingest`는 `serve`가 떠 있지 않아도 도는 것이 D19의 요점이다.
위 명령이 `exec api`를 쓰는 것은 Compose 안에서 워크스페이스와 DSN이 이미 맞춰져 있기 때문이지, HTTP를 타서가 아니다.

## 10. 하지 말 것 (반복)

- 이벤트 본문을 `docs/`에 append
- Collections/외부 RAG로 DB를 대체
- 채팅 모델에게 임베딩을 숫자로 적어 달라고 하기
- 임베딩 모델 변경을 스키마 변경 없이 하기
- "관련 문서 전부" 반환
