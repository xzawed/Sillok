---
title: v1 확정 결정
doc_type: adr
status: current
module: null
---

# ADR 0001 — v1 확정 결정

상위: [docs/plan.md](../docs/plan.md) · [README](../README.md)
상태: D1–D15 **2026-08-30 확정** (묶음 추천 수용) · D16–D28 **2026-08-31 확정** (부트스트랩, HTTP 에러 표면, 테스트 경로, 4단계 계약, 공개 전환, 라이선스, 증거 신선도)
· D29–D34 **2026-09-01 확정** (README front matter, 5단계 ingest 계약, 6단계 검색 계약)
· D35–D41 **2026-09-02 확정** (7단계 계약, 그리고 그것을 구현하다 드러난 구멍 셋)
· D42–D46 **2026-09-02 확정** (8단계 MCP 표면 — ~~마지막 단계 게이트를 닫았다~~ 그때까지는 그랬다, D52 를 보라)
· D47 **2026-09-03 확정** (두 walk 이 건너뛰는 목록)
· D48–D52 **2026-09-03 확정** (9단계 질의 로그 기록 계약 — Q32를 열고 같은 날 닫았다)
· D53 **2026-09-03 확정** (10단계 스모크의 형태와 자리)
· D54–D57 **2026-09-03 확정** (운영 — 백업·재기동·검사 DB·CI·기여)
· D58–D64 **2026-09-03 확정** (단계 밖에 남아 있던 열린 Q 일곱)
· D65 **2026-09-05 확정** (Q33 — 키가 죽인 신호를 대신하지 않는다)
· D66 **2026-09-12 확정** (Q34 — 여러 저장소를 섬기는 복제 단위는 스택 전체다)
· D67 **2026-09-26 확정** (Q35 — 토큰 없는 로컬 모드의 경계는 루프백 `Host` 다)
· D68 **2026-09-26 확정** (Q36 — 클라이언트 값은 500 이 되지 않고, 모델이 읽는 필드·질의·본문에 천장이 있다)
· D69 **2026-09-26 확정** (Q37 — 모르는 키는 거절하고, 필터·기간·질의는 한 가지 뜻이다)
· D70 **2026-09-26 확정** (Q38 — ingest 는 `get_file` 과 같은 걸음으로 읽고, 정규 파일이 아닌 것을 조용히 넘기지 않는다)
· D71 **2026-09-26 확정** (Q39 — 유도 규칙이 바뀌면 본문이 같은 문서도 다시 만든다)
· D72 **2026-11-22 확정** (D27 의 라이선스를 Apache-2.0 으로 개정)
· D73 **2026-12-08 확정** (Q40 — MCP 의 두 세대를 다 섬기고, 도구 말고는 아무것도 광고하지 않는다)
· D74 **2026-12-08 확정** (Q41 — 손과 같은 증거를 CI 가 돌고 그것이 머지를 막는다. D56 의 `CI 를 두지 않는다` 를 개정)
· D75 **2026-12-09 확정** (Q42 — `project` 는 제어문자를 받지 않는다. D25 의 `그 외에는 그대로 저장한다` 를 개정)
· D76 **2026-12-10 확정** (Q43 — Postgres 가 해석하지 못하는 이벤트 질의는 `VALIDATION` 이다. 500 이 아니다)
· D77 **2026-12-10 확정** (Q44 — 로컬 모드는 `Origin` 없는 교차 사이트 요청을 거절하고, 응답마다 교차 출처 읽기를 막는 헤더를 단다)
· D78 **2026-12-10 확정** (Q45 — ingest 의 `workspace` 가 UNC·장치 경로이면 파일시스템에 닿기 전에 거절한다)
· D79 **2026-12-10 확정** (Q46 — 호스트에서 `--host` 로 루프백 밖을 준 `serve` 는 토큰이 없으면 뜨지 않는다. D67 의 `막지도 경고하지도 않는다` 를 그 길에서만 개정)
· D80 **2026-12-10 확정** (Q47 — `api` 의 요청은 원장을 고치지 못하는 역할로 붙고 러너만 표의 주인으로 붙는다. D16 의 이름에 `SILLOK_MIGRATION_DATABASE_URL` 을 더한다)
· D81 **2026-12-18 확정** (Q49 — 재기동은 이미 있는 인덱스·컬럼에 표 락을 청하지 않고, 처음 적용은 표 락을 시한만큼만 기다린다. D17 의 적용 이력 없음은 그대로 — 2026-12-22 D92 의 도장도 이력이 아니다)
· D82 **2026-12-18 확정** (Q50 — 요청의 DB 연결은 프로세스마다 자리 수가 정해져 있고, 자리가 없으면 기다리지 않고 `BUSY` 503 으로 거절한다. D21 의 코드 표에 하나를 더한다)
· D83 **2026-12-18 확정** (Q51 — `zero_hit_queries` 는 최근 창만 세고 응답이 그 창을 싣는다. D51 의 `지우지 않는다` 는 그대로)
· D84 **2026-12-18 확정** (Q52 — `POSTGRES_PASSWORD` 의 글자 제약을 그대로 둔다. D16·D80 은 바뀌지 않는다)
· D85 **2026-12-19 확정** (Q48 — 배포 SKILL 의 해시는 제 값 12자리만 빼고 파일 전체를 덮는다. D63 의 범위를 넓힌다)
· D86 **2026-12-20 확정** (소유자 결정 — 임베딩 제공자를 부르는 코드를 걷어낸다. D2 · D16 · D31 · D33 · D65 의 임베딩 갈래를 개정하고 스키마는 그대로 둔다)
· D87 **2026-12-20 확정** (D86 이 남긴 스키마의 임베딩 흔적을 지우지 않는다 — 옛 원장 덤프가 그대로 복원되어야 한다)
· D88–D90 **2026-12-21 확정** (Q53 — 문서는 원격 기본값 브랜치의 커밋 트리에서 읽고, 한 DB 를 여러 PC 가 커밋 순서로 같이 쓰며, `sillok mcp` 가 뜨면 색인한다. D30 §3 · D36 의 걸음 · D66 · D70 ③ 을 개정한다)
· D91 **2026-12-22 확정** (Q54 — 세 OS 에서 네이티브로 도는 작업을 CI 에 둔다. D74 ① 의 `워크플로 하나` 를 둘로, D76 의 접는 부류를 `XX000`·`54000` 으로 개정한다)
· D92–D95 **2026-12-22 확정** (Q55 — PC 는 Service 의 DSN 하나만 들고 스키마는 도장으로 확인하며, 풀러의 역할 이름을 떼고, 원장 표의 남의 권한을 걷고, Supabase 호스트는 인증서를 검증한다. D17 의 bind 전 적용과 D80 의 세 진입점 적용을 Service 전용에서, D80 의 역할 이름을 Supabase 풀러에서 개정하고, D80 의 역할 확인에 묶음을 남에게 줄 권리를 더한다. 적용 이력은 여전히 두지 않는다)
· D96 **2026-12-22 확정** (Q56 — 키워드 질의는 조사·어미를 떼고 낱말 머리로 맞추며, 질의 무게(IDF)의 45% 를 덮는 행만 낸다. D33 의 `search_docs` 파서 · 순위와 D34 의 연산자 없는 이벤트 질의를 개정하고, D65 의 `AND 재현율은 계측하지 않는다` 를 닫는다. 스키마는 그대로다)
· D97 **2026-12-23 확정** (Q57 — 저장소 뿌리가 Claude Code 플러그인이다. 한 줄로 깔면 MCP 서버와 저장 규칙 SKILL 이 모든 저장소에 들어온다. 비목표 `Plugin` 을 뒤집고, D91 ① 의 스모크와 경로 목록을 넓힌다. 러너는 받지 않은 `DATABASE_URL` 을 Service 의 역할로 만들지 않는다(D80 개정). 프로그램의 환경변수 이름은 그대로다)
· D98 **2026-12-23 확정** (Q58 — 문서 하나를 못 읽어도 run 은 나머지를 싣고 `partial` 로 끝나며, 빠진 문서와 마지막 run 을 `kb_status` 가 말한다. D30 §2 · §7 과 D32 의 `partial` · 첫 실패에서 멈춤, D88 의 없는 blob, D89 ② 의 S 를 개정한다)
· D99 **2026-12-23 확정** (Q59 — 자동 fetch 는 저장소 설정에 모르는 키가 있으면 돌지 않고, git 은 절대 경로로 부른다)
· D100 **2026-12-23 확정** (Q60 — DB 왕복마다 시한이 있고, DB 에 닿지 못한 것은 `UNAVAILABLE` 503 이다. D21 의 표와 D82 의 대가를 고친다)
· D101 **2026-12-23 확정** (Q61 — 어미를 더 떼고, 목록에 적은 두 자 명사는 한 자로 줄이지 않는다. D96 ① 을 고친다)
· D102 **2026-12-23 확정** (Q62 — 색인 run 에 `origin` 의 호스트와 경로를 적고, 다른 저장소의 run 은 `other-origin` 으로 건너뛴다. D89 ② · D98 ⑥ 을 고친다)
· D103 **2026-12-24 확정** (Q63 — 자동 fetch 가 원격의 기본값 브랜치를 따라가고, 저장소를 열지 못한 까닭을 가르며, 행이 적은 이름으로 파일을 열지 않는다. D36 · D88 ① ⑥ · D90 ① · D99 ② 를 고친다)
· D104 **2026-12-24 확정** (Q64 — `sillok mcp` 는 DB 에 닿지 못해도 도구를 열고 닿으면 이어서 하며, `sillok --version` 과 `kb_status` 가 프로그램의 판을 말한다. D17 · D19 · D45 · D90 ① 을 고친다)
· D105 **2026-12-24 확정** (Q65 — 문서 하나와 자동 색인 한 번의 크기에 상한을 둔다. D89 ② · D90 ① · D98 ① 의 `too-large` 를 고친다)
· D106 **2026-12-24 확정** (Q66 — 키가 있는 블록만 front matter 로 읽는다. D30 §7 의 "게이트와 같은 파서" 를 고친다)
· D107 **2026-12-24 확정** (Q67 — 플러그인이 도는 플랫폼은 런타임 의존성이 모두 휠을 내는 넷이다. D97 에 더한다)
· D108 **2026-12-24 확정** (Q68 — `project` 를 소문자로 접어 받는다. D25 의 "대소문자 구분" 과 D90 ③ 의 "직접 준 값은 그대로" 를 고친다)
· D109 **2026-12-24 확정** (Q69 — 언제 사건을 남기는지는 서버의 안내문이 말한다)
· D110 **2026-12-26 확정** (Q70 — 언제 먼저 찾는지도 그 안내문이 말한다. D109 ② 에 더한다)
· D111 **2026-12-26 확정** (Q71 — 지난 일을 적은 문서는 지금의 문서 뒤에 낸다. D96 ⑤ 에 더한다)
· D112 **2026-12-26 확정** (Q72 — 문턱을 0.40 으로, 낱말 셋 이상이면 0.30 으로 낮추고 영어 기능어를 뺀다. D96 ①④⑦ 을 고친다)
· D113 **2026-12-26 확정** (Q73 — 사건이 앞의 사건을 가리킨다. 재발은 `repeats`, 대체는 `supersedes`. D23 의 묶는 법과 D39 의 응답 필드에 더한다)

이 파일은 **모든 확정값의 정본**이다. 확정값이 다른 문서와 어긋나면 이 파일이 이긴다.

소유자가 정해지지 않은 사실이면 서열로 판정한다 — [plan.md](../docs/plan.md)와 이 파일이 하위 문서를 이긴다.
판정 후 그 사실의 소유자를 [docs/conventions.md](../docs/conventions.md)의 문서 지도에 추가한다. 전체 규칙은 [plan.md](../docs/plan.md) §우선순위.

값을 바꾸려면 이 파일을 먼저 고친다.

> **선택지 라벨 주의.** 아래 `선택` 칸의 `A`/`B`/`C`는 2026-08-30 논의에서 쓰인 라벨이다.
> **그 선택지 목록 자체는 이 저장소에 남아 있지 않다.** `D6=C`, `D9=B`, `D14=C`처럼 비-A 선택이
> 있으므로 최소 3개 안이 있었으나 복원할 수 없다. 따라서 **`결정 내용` 칸만이 구속력을 가진다.**
> 라벨은 이력 표시일 뿐이다. → [open-questions.md](../docs/open-questions.md) Q24

| ID | 선택 | 결정 내용 |
|---|---|---|
| D1 | A | Python FastAPI + MCP Python SDK |
| D2 | A | OpenAI `text-embedding-3-small`, 차원 **1536**. 키 없으면 키워드만 (`embedding` NULL) — **D86(2026-12-20)이 임베딩 호출을 걷어냈다.** 검색은 키워드만이고 `vector(1536)` 컬럼은 채우는 코드 없이 남는다 |
| D3 | A | `save_doc`는 제안만. Git 직접 커밋 없음 |
| D4 | A | `get_file`은 설정된 workspace / 로컬 클론 경로를 읽음 (→ 2026-12-21 D88 ⑤ — 그 저장소에서 행의 커밋의 blob 을 읽는다) |
| D5 | A | `project` 필수. 멀티 프로젝트 (→ 2026-12-21 D90 ⑤ — CLI `ingest` 만 빼면 인스턴스의 라벨이다. HTTP 와 MCP 는 그대로 필수) |
| D6 | C | MCP stdio + Streamable HTTP. **같은 Service 프로세스** → HTTP 전송만 그렇다. stdio 는 같은 앱의 별도 프로세스 `sillok mcp` 다 (D45) |
| D7 | A (노출 시 B) | 로컬 무인증. HTTP를 외부에 열면 `Authorization: Bearer <token>`. 로컬 모드의 브라우저 경계는 D67 |
| D8 | A | 색인은 CLI `sillok ingest` |
| D9 | B | 색인 경로: `docs/**` + 루트 `README*` + `adr/**` |
| D10 | A | 이벤트 필수 필드 없으면 거절 |
| D11 | A | 반복 원인은 `repeat_causes` 통계와 승격 *제안*까지만. 자동 승격 없음 |
| D12 | A | 사람용은 JSON 현황 API. **웹 UI는 v1 이후** |
| D13 | A | 로컬 Docker Compose: **Postgres + Service 두 개.** MCP는 별도 컨테이너가 아니라 Service와 같은 앱이다 (D6) |
| D14 | C | 본문 한·영 혼용. tsvector 구성 `simple` |
| D15 | A | 비공개 개인 도구 → **공개로 개정됨 (D26)**. `개인 도구`(제품이 아님)는 유효하다 |

## D16–D20 — 부트스트랩 (2026-08-31 확정)

[open-questions.md](../docs/open-questions.md) A절(Q1–Q5)을 마감한다. **D1–D15를 뒤집지 않는다.**
아래 `선택` 라벨은 [§D16–D20 선택지](#d16d20-선택지)에 실제 목록이 남아 있다 — Q24가 지적한 유실을 반복하지 않기 위해서다.

| ID | 선택 | 결정 내용 | 닫은 질문 |
|---|---|---|---|
| D16 | A | 환경변수: 앱은 단일 DSN `DATABASE_URL`, 나머지는 `SILLOK_*` 접두, 키는 `OPENAI_API_KEY` 그대로 (→ 2026-12-20 D86 이 키를 뺐다 · → 2026-12-21 D90 이 `SILLOK_PROJECT`·`SILLOK_AUTO_INGEST` 를 더했다) | Q1 |
| D17 | A | 마이그레이션: 버전 붙인 raw `.sql`을 `sillok serve` 기동 시 bind 전에 적용. **세 번째 컨테이너 없음** (→ 2026-12-22 D92 — Service 전용은 적용하지 않고 도장만 읽는다) | Q2 |
| D18 | A | 실행 환경: CPython **3.12**, 의존성·실행은 **uv**, 테스트는 **pytest** | Q3 |
| D19 | C | `sillok ingest`는 **같은 앱의 Service 함수를 인프로세스 호출**. CLI는 독자 SQL 계층을 갖지 않는다 | Q4 |
| D20 | C | 색인 진입점은 **CLI**. `POST /v1/ingest`는 같은 함수의 HTTP 얼굴이고 MCP에 노출하지 않는다 | Q5 |

### D16 환경변수 계약

| 이름 | 기본값 | 역할 |
|---|---|---|
| `DATABASE_URL` | `postgresql://sillok:sillok@127.0.0.1:5432/sillok` | 앱 DSN. **분할하지 않는다** |
| `SILLOK_HOST` | `127.0.0.1` | bind 호스트. Compose의 `api`는 `0.0.0.0`으로 덮는다 |
| `SILLOK_PORT` | `8080` | bind 포트 |
| `SILLOK_WORKSPACE` | `.` | workspace 루트 (D4). ~~Q20의 project→경로 매핑은 닫지 않는다~~ — **D37이 "매핑을 만들지 않는다"로 닫았다.** 이 값 하나가 뿌리이고 한 인스턴스는 한 workspace를 섬긴다 (→ 2026-12-21 D88 ⑦ — 뿌리는 이 값을 git 최상위로 올린 것이다) |
| `SILLOK_MIGRATION_DATABASE_URL` | 빈 값 | 러너(D17)의 DSN — 표의 주인. 빈 값이면 러너도 `DATABASE_URL` 로 돈다. 값이 있으면 `DATABASE_URL` 은 Service 의 역할이다 (D80) (→ 2026-12-23 D97 ⑧ — 그때 `DATABASE_URL` 이 없거나 비면 멈춘다) (→ 2026-12-22 D92 — 비었고 `DATABASE_URL` 의 로그인 역할이 superuser 가 아니고 `sillok_service` 를 상속하며 표의 주인 그 자체가 아니면(표가 없어도) 적용하지 않고 도장만 읽는다) |
| `SILLOK_PROJECT` | 빈 값 | 인스턴스의 라벨(D90). 준 값도 소문자로 접는다(D108). 빈 값이면 `origin` 이름을 소문자로 접은 것, 원격이 없으면 최상위 디렉터리 이름을 접은 것 |
| `SILLOK_AUTO_INGEST` | 빈 값 | `0` 이면 `sillok mcp` 의 자동 색인을 끈다(D90). 그 밖의 값은 켠다 |
| `SILLOK_BEARER_TOKEN` | 빈 값 | 빈 값이면 D7의 로컬 무인증. 값이 있으면 `Authorization: Bearer` 요구 — 헤더는 정확히 하나다. 둘 이상이면 하나가 맞아도 `UNAUTHORIZED` |
| ~~`OPENAI_API_KEY`~~ | ~~빈 값~~ | ~~빈 값이면 D2대로 `embedding` NULL, `tsv`만. 레포에 넣지 않는다~~ — **D86 이 뺐다** |

→ **2026-12-20** (D86): **`OPENAI_API_KEY` 는 더 이상 계약의 이름이 아니다** — 앱이 읽지 않고 compose 가 넘기지 않으며 `.env.example` 에 없다.
이름은 여섯이다(위 표의 다섯 + D80 의 하나).
→ **2026-12-21** (D90): 둘을 더해 여덟이다 — `SILLOK_PROJECT` · `SILLOK_AUTO_INGEST`.

→ **2026-12-10** (D80): **DSN 이 둘일 수 있다** — `SILLOK_MIGRATION_DATABASE_URL` 은 러너만 쓴다. 둘 다 URL 하나이고
`PG*` 로 쪼개지 않는다는 이 결정은 그대로다. 비면 DSN 하나다.

**위 표 밖의 환경변수도 의존성을 통해 동작을 바꾼다** (2026-09-27 감사 F012). 예를 들어 libpq 는 `PG*`(`PGHOSTADDR` 는
`DATABASE_URL` 의 host 를 이기고 `PGOPTIONS` 는 세션 설정을 바꾼다), OpenAI SDK 는 `OPENAI_BASE_URL`·`OPENAI_ORG_ID`,
HTTP 층은 `HTTP(S)_PROXY`·`SSL_CERT_FILE` 을 읽는다 — 목록은 전부가 아니다. 앞의 둘은 키를 다른 host 로 보낼 수 있다.
**`api` 컨테이너가 그것을 막는 것은 compose 의 `environment:` 목록이다** — 호스트의 환경을 물려받지 않는다.
그래서 `api` 에 `env_file` 을 붙이지 않는다 (`tests/test_config.py` 가 잠근다).
호스트의 `uv run sillok …`, `compose exec -e …`, 목록을 넓힌 오버라이드는 이 변수들을 다시 들인다.
Docker 클라이언트 설정(`~/.docker/config.json` 의 `proxies`)도 `environment:` 와 무관하게 `HTTP_PROXY`·`NO_PROXY` 를
`api` 에 넣는다 (2026-09-27 실측).
코드에서 막지 않는다 — 프록시·CA 가 필요한 망을 깬다.

→ **2026-12-09** (감사 F014): **DB 연결은 시도마다 정해진 시간 안에 포기한다. 그 시간은 이 표 밖이고 환경변수로 바꾸지 못한다.**
원천은 상수 `migrations.CONNECT_TIMEOUT_SECONDS` 하나이고 러너(D17)와 Service 의 연결이 같이 쓴다 — 수는 거기에만 둔다.
인자로 넘기므로 DSN 의 `connect_timeout` 과 `PG*` 의 `PGCONNECT_TIMEOUT` 보다 앞선다 — 둘 다 `2` 로 주고
닿지 않는 주소에 붙여도 그 상수만큼 기다렸다 (2026-12-09 실측). 두지 않으면 죽은 호스트 하나가 요청 하나를 130초 잡았다.
그 시간은 **연결 시도 하나**의 것이다 — 타임아웃을 집행하는 것은 libpq 가 아니라 psycopg 이고, psycopg 는 DSN 의
호스트마다, 이름이면 풀린 주소마다 시도를 따로 세운다. 닿지 않는 호스트 셋이면 그 세 배를 기다렸고
`localhost` 하나도 `::1`·`127.0.0.1` 두 시도다 (같은 날 리뷰 실측). 앞섬은 `tests/test_api.py` 가 psycopg 의 함수로 잰다.

Compose의 `db`는 앱 변수가 아니라 이미지 계약인 `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB`를 쓴다.
`api`는 `DATABASE_URL`을 `@db:5432`로, `SILLOK_HOST`를 `0.0.0.0`으로 덮는다 — 그래야 호스트의 `127.0.0.1:8080`에 닿는다.
→ **2026-12-10** (D80): `DATABASE_URL` 의 역할도 덮는다 — `sillok_api`. 러너의 DSN 은 `POSTGRES_USER` 로 채운다.
→ **2026-12-18** (전체 감사): **`POSTGRES_PASSWORD` 는 compose 가 DSN 들(`DATABASE_URL`·`SILLOK_MIGRATION_DATABASE_URL`·
`test` 의 `DATABASE_URL`)의 URL 안에 날것으로 끼워 넣는다.** compose 보간은 퍼센트 인코딩을 못 한다.
그래서 영문·숫자와 URI 의 unreserved 글자 `-` `.` `_` `~` 밖의 글자는 보장하지 않는다. 깨지는 것은 실측이다 (libpq URI 해석):
`@` 는 나머지를 host 로(`failed to resolve host 'ss@db'`), `/` 는 뒤를 dbname 으로·사용자를 host 로 읽히고, 맨 `%` 와 공백은 형식 오류,
`%41` 은 조용히 `A` 로 풀려 암호가 달라진다. `$` 는 `.env` 에서 변수로 치환된다(`docker compose config` 실측).
`:` `?` `#` `[` `]` `!` `&` `=` 와 따옴표는 libpq 해석과 `.env` 해석 모두에서 깨지지 않았지만(`]` 는 libpq 만 쟀다) 목록에 넣지 않는다 — 보장할 근거가 그 한 번뿐이다.
DSN 을 부품으로 받거나 러너가 `sillok_api` 의 암호를 DSN 밖에서 얻으면 풀리지만 D16 의 변수 목록과 D80 을 바꾸는 결정이다.
→ **2026-12-18** (D84): 그 결정은 하지 않는다 — 제약을 그대로 둔다.

**`5432`를 호스트에 게시하지 않는다.** 다만 이것은 Compose 위생이지 D19가 강제하는 것이 아니다 —
D19가 금지하는 것은 CLI가 자기 SQL 계층을 갖는 것이고, 게시된 포트가 여는 것은 사람이 `psql`로 들어오는 길이다.
둘 다 막을 값어치가 있지만 근거가 다르다.

사본: [.env.example](../.env.example).

### D17 마이그레이션

```text
migrations/001_extensions.sql   CREATE EXTENSION IF NOT EXISTS vector; pg_trgm
migrations/002_schema.sql       data-model.md 의 DDL
migrations/003_ingest_counters.sql  kb_ingest_runs.files_deleted (D30)
migrations/004_event_tsv.sql        kb_events.tsv + GIN (D34)
migrations/005_query_log_index.sql  kb_query_logs (project, created_at DESC) (D51)
migrations/006_rules_version.sql    kb_documents.rules_version (D71)
migrations/007_service_role.sql     sillok_service 권한 묶음 (D80)
```

DDL 정본은 [data-model.md](../docs/data-model.md)다. 마이그레이션 파일은 그 SQL을 실행할 뿐 **두 번째 스키마 정의가 아니다.**
확장을 먼저, 그다음 테이블·인덱스. 전부 멱등(`IF NOT EXISTS`)이어야 재기동이 안전하다.
Postgres 이미지는 확장 파일이 들어 있는 것(`pgvector/pgvector:pg16` 등)을 쓴다 — 이미지가 있어도 DB마다 `CREATE EXTENSION`은 따로 필요하다.
`sillok migrate`는 같은 러너를 돌리고 끝내는 명령이다. D8이 정한 CLI 두 개와 별개다.

→ **2026-12-10** (D80): 러너는 `SILLOK_MIGRATION_DATABASE_URL`(비면 `DATABASE_URL`)로 돈다. 값이 있으면 적용 뒤
`DATABASE_URL` 의 역할을 `sillok_service` 에 넣고 그 역할이 원장을 고칠 수 없는지 잰 뒤에야 bind 한다.
역할의 이름과 암호가 DSN 에서 오므로 그 SQL 만은 러너가 만든다. 러너 둘은 주인의 연결에서 advisory 락 하나로 줄 선다.
마이그레이션은 `search_path = public` 으로 돈다 — 주인의 search_path(`"$user"` 등)를 쓰지 않는다. public 밖에 `kb_` 표가 있으면 적용 전에 멈춘다.
파일 하나가 실패하면 그 파일 이름과 가린 드라이버 문구로 멈춘다(`MigrationFailed`) — 트레이스백이 아니다.

→ **2026-12-18** (D81): `IF NOT EXISTS` 는 결과를 멱등하게 할 뿐 락은 멱등하지 않다 — 이미 있어도 인덱스는 SHARE, 컬럼은
ACCESS EXCLUSIVE 를 청한다. 인덱스·컬럼을 더하는 문장은 카탈로그를 보는 DO 블록 안에 두고, 러너는 줄을 선 뒤 `lock_timeout` 을 건다.

→ **2026-12-22** (D92 · D94): 러너는 다 적용한 뒤 도장 `kb_schema.version` 을 올린다(낮추지 않는다). Service 전용(D92 ③)은 적용하지 않고 도장만 읽는다 —
이미 있는 파일은 만들어지는 스키마를 바꾸지 않고만 고치고, 스키마를 바꾸는 변경은 새 번호로 온다. 파일마다 그 트랜잭션 안에서 `kb_` 표·시퀀스의 남의 권한을 걷는다.

### D18 실행 환경

```text
python   3.12          (이미지도 로컬도 3.12. 범위를 두지 않는다)
deps     uv lock · uv sync --frozen
tests    uv run pytest -q                             호스트. DB 검사는 skip 된다
         docker compose --profile test run --rm test  DB 검사까지 (D22)
문서 게이트  node scripts/check-layout.mjs
         node scripts/check-layout.test.mjs           그 게이트가 무는지
```

문서 게이트는 파이썬 툴체인과 무관하게 그대로 남는다.

→ **2026-09-27** (감사 F110·F111): **빌드 입력과 `api` 컨테이너의 권한도 여기서 고정한다.** 값은 원천에만 있다 —
digest 는 `Dockerfile`·`docker-compose.yml`, 빌드 백엔드와 그 의존성의 판은 `pyproject.toml`(과 `uv lock` 이 옮겨 적은
`uv.lock` 의 사본), uid 는 `docker-compose.yml` 이 갖는다. 이 문단은 규칙만 적는다.

- **베이스 이미지는 digest 로 고정한다** — `python:3.12-slim`(api)과 `pgvector/pgvector:pg16`(db).
  태그만 두면 같은 커밋이 머신마다 다른 판으로 구워진다. 실측(2026-09-26 감사 호스트): 로컬 태그는 3.12.13 이었고
  레지스트리의 같은 태그는 3.12.14 였다. 셋 다 amd64·arm64 를 담은 다중 아키텍처 인덱스다.
- **uv 는 판과 digest 를 붙인 공식 이미지에서 가져온다** — `test` 는 복사하고 `runtime` 은 굽는 때 마운트로만 빌려 쓴다.
  `pip install uv` 는 판도 해시도 없었다 — 감사 때 0.12.13 이던 것이 다음 날 구운 이미지에서는 0.12.19 였다. 고정한 판은 감사 때의 것이다.
  **제품 이미지(runtime)에는 uv 가 없다** (2026-12-19, 2026-12-18 감사 P3) — 의존성을 설치하는 한 줄에서만 같은 digest 를
  마운트로 빌려 쓰고, `uv run` 이 필요한 `test` 스테이지가 복사해 온다. 복사해 두던 동안 아무도 부르지 않는 uv · uvx 가
  runtime 에 실려 있었다(크기 차이는 #150 의 실측이 갖는다). **제품 이미지(runtime · 마지막 스테이지와 그 조상)는 빌드 맥락만
  쓴다** — 다른 이미지 · 스테이지에서 파일을 가져오지 않고(COPY · ADD 의 `--from`, RUN 의 `from` 마운트), 예외는 uv 이미지를
  마운트해 `uv sync` 하는 RUN 이며 그 RUN 의 단계는 허용 목록(`uv … sync` · `cd` · `set` · `python -m compileall` · `tee`)뿐이다.
  그 `uv sync` 는 `/app` 에서만 하고 `--no-dev` 를 붙이며 dev 가 아닌 그룹 · extra 를 더하지 않는다. 제품 스테이지의
  `UV_…` 설정은 허용 목록뿐이고 `SHELL` · `ONBUILD` 를 두지 않는다. compose 의 `api` 는 저장소의 `Dockerfile` 의 runtime 을 굽는다 —
  운영 이미지는 compose 가 고르므로 `api` 는 반드시 굽고(`build` 는 정확히 `context: .` · `target: runtime`) `image:` 를 두지 않으며
  (두면 compose 가 그 이름을 먼저 받아 온다), 다른 빌드 서비스도 `image:` · `build.tags` 로 이름을 붙이지 않는다.
  compose 파일은 `docker-compose.yml` 하나이고(다른 기본 이름 · 추적되는 덮어쓰기 파일 없음) 최상위 키는 `services` · `volumes` · `name` 뿐이다. `uv.lock` 에는 `uv` 패키지가
  아예 없다 — test 스테이지는 uv 를 이미지에서 복사해 오므로 휠이 필요 없다.
  빌드 맥락에서도 이름이 uv · uvx 인 파일을 들이거나 그 이름으로 두지 않는다. uv 가 흘러드는 길을 경로로 따라가던 판정은
  리뷰마다 새 길이 나와 닫힌 규칙으로 바꿨다. 빌더 패턴 같은 다른 원천이 필요해지면 이 문장과 `tests/test_image.py` 를 함께 고친다.
- **빌드 백엔드 `hatchling` 과 그것이 빌드 때 끌어오는 것은 `==` 로 고정한다.** `uv.lock` 밖이라 빌드마다
  PyPI 의 그 시점 최신이 들어왔다. 끌어오는 것은 `build-constraint-dependencies` 이고, `uv lock` 이 그것을
  `uv.lock` 에 옮겨 적는다 — `uv sync --frozen` 은 그 사본을 쓰므로 pyproject 만 고치면 옛 판이 조용히 쓰인다(실측).
- **올리는 법:** 판을 올리는 PR 하나에서 digest·판을 바꾸고(`uv lock` 포함), 이미지를 다시 굽고, 증거를 다시 낸다.
  떠 있는 태그로 되돌리지 않는다. `tests/test_image.py` 가 모양을 잠근다 — 되돌림마다 대조군이 있다.
- **compose 의 `api` 는 비루트 uid·읽기 전용 루트·`/tmp` tmpfs·capability 전부 제거·`no-new-privileges` 로 돈다.**
  자리는 D16 의 `environment:` 와 같은 compose `api` 블록이다.
  - Dockerfile 에 `USER` 를 두지 않는다. `test` 스테이지가 그것을 물려받아 `uv sync` 가 실패한다(실측).
    그래서 compose 밖의 `docker run` 은 여전히 root 다.
  - `CMD` 도 compose 의 `command` 도 `uv run` 을 거치지 않는다 — PATH 에 가상환경이 있다.
    compose 에도 적는 것은 `up` 이 이미지를 다시 굽지 않기 때문이다. CMD 가 `uv run` 이던 옛 이미지가 이 설정으로
    뜨면 uv 캐시를 만들지 못해 죽기를 되풀이했다(실측).
  - uv 는 캐시를 쓰지 않는다. 캐시는 이미지에 66 MB 로 구워지고 있었다. 바이트코드는 굽는 때 만든다 —
    읽기 전용 루트에서는 `.pyc` 를 쓰지 못해 `exec` 마다 모듈을 다시 컴파일했다. 의존성은 uv 가, 편집 설치인
    앱 자신(`src/`)은 `compileall` 이 굽는다 — uv 의 설정은 앱에 닿지 않았다(실측).
  - `docker cp` 로 `api` 에 파일을 넣지 못한다. 파일은 표준입력으로 넘긴다.
  - 이것은 `/workspace` 를 가리지 않는다 — D37 의 비용이다. 거꾸로 Linux 호스트에서는 나무가 그 uid 에게
    읽혀야 한다 (D37).

### D19 CLI 계약

```text
sillok serve [--host HOST] [--port PORT]
    기본값은 SILLOK_HOST / SILLOK_PORT
    같은 프로세스에서 FastAPI + MCP Streamable HTTP (D6)

sillok ingest [--project PROJECT] [--workspace PATH] [--force]
    --project    빼면 인스턴스의 라벨 (D5 → D90 ⑤). 주면 라벨과 같아야 한다 (D89 ⑤)
    --workspace  기본값 SILLOK_WORKSPACE
    --force      순서 가드를 건너뛴다 — 복구용 (D89 ④)
    색인 경로는 플래그가 아니다 — 항상 D9

sillok migrate
    인자 없음. D17 의 러너를 돌리고 끝낸다

sillok mcp
    인자 없음. stdio 전송 (D45)

sillok --version
    명령 없이. 판을 한 줄로 찍고 끝낸다 (D104 ④)
```

→ **2026-12-24** (D104): 최상위 플래그 `--version` 을 더했다.

→ **2026-12-21** (D89 · D90): `ingest` 의 `--project` 는 선택이고 기본값은 인스턴스의 라벨(D90)이다. 라벨과 다르거나 라벨이 없으면
다른 거절과 같이 stderr 한 줄과 종료 코드 `1` 이다(D32). 블록의 플래그 집합은 지금 파서와 같다(필수 여부는 D90 ⑤ 를 구현하는 PR 이 파서에 맞춘다) — `--force`(D89 ④)는 그 구현과 같은 PR 이 블록에 더한다
([plan.md](../docs/plan.md) §7 의 실사용 1단계 목록). `POST /v1/ingest` 는 같은 뜻의 `force` 를 받는다(D20). `sillok mcp` 는 뜬 뒤 뒤에서 한 번 색인한다(D90).

→ **2026-12-09** (감사 F015·F017): **위 블록이 명령과 플래그의 전부다.** `migrate`·`mcp` 두 줄을 더했다 — 둘 다 인자가 없다.
러너에 있던 `--migrations-dir` 은 이 블록 밖의 발명이라 뺐다. 블록과 파서는 `tests/test_documented_surface.py` 가 대조한다.
**`serve` 의 기본값은 플래그가 없을 때의 것이다.** `--port 0`·`--host ''` 가 조용히 `SILLOK_PORT`·`SILLOK_HOST` 로
바뀌던 것을 고쳐 거절한다 — 포트의 정수·범위 판정은 `SILLOK_PORT` 와 같은 함수(`config.parse_port`)이고,
호스트는 비거나 공백뿐이면 안 된다. 거절은 인자 오류(종료 코드 2)이고 DB 에 닿기 전이다.
환경변수 쪽은 `config.load` 의 규칙이라 `SILLOK_HOST`·`SILLOK_PORT` 의 빈 값은 없는 것으로 읽는다 — 플래그와 다르다.
`ingest --workspace` 는 CLI 가 따로 판정하지 않는다 — HTTP 본문의 `workspace` 와 같은 `service.resolve_workspace` 를
탄다(D20). 그 함수는 빈 값을 없는 것으로 읽는다. D37 때문에 받을 수 있는 나무가 `SILLOK_WORKSPACE` 하나뿐이라
빈 값과 생략의 결과가 같다. CLI 만 따로 막았더니 두 얼굴이 갈라졌다(리뷰 실측).
약어(`--proj`·`--po`)는 받지 않는다 — 블록에 적힌 철자만이 표면이다.
→ **2026-12-10** (D79): `--host` 로 루프백 밖을 준 `serve` 는 토큰이 비면 뜨지 않는다 — 같은 인자 오류(종료 코드 2)이고 DB 에 닿기 전이다.

**불변식의 정확한 뜻:** DB의 유일한 문은 *Service 함수*지 HTTP가 아니다.
`MCP와 사람용 UI는 HTTP만 호출한다`는 규칙은 그 둘에 대한 것이고, CLI는 둘 중 어느 쪽도 아니다.
**금지되는 것은 CLI가 자기 SQL을 갖는 것이다.**

D6과 혼동하지 않는다. D6은 *프로세스 동일성*이다 — MCP는 `serve`와 같은 프로세스의 다른 앞면이다.
`ingest`는 **별도 프로세스이고 같은 코드의 함수를 쓴다.** 공유되는 것은 데이터 접근 계층 하나뿐이지
프로세스가 아니다. `serve`와 `ingest`가 각자 DB 세션을 여는 문제는 **D32가 세션 advisory 락으로 닫았다.**

→ **D45·D46 이 위 두 문장을 좁혔다** (2026-09-02. 사본이 그대로 남아 있던 것을 2026-12-08 감사 F058 이 짚었다).
MCP 도구는 HTTP 를 부르지 않는다 — 같은 Service 함수를 인프로세스로 부른다. 루프백을 넣으면 `같은 함수를 탄다` 가 거짓이 된다 (D46).
`HTTP만 호출한다` 가 남는 것은 사람용 UI 쪽뿐이다. 프로세스 동일성도 HTTP 전송(`POST /mcp`)에만 참이다 —
stdio 는 `sillok mcp` 라는 별도 프로세스이고 `ingest` 처럼 자기 DB 세션을 연다.

### D20 색인 진입점

운영자가 돌리는 것은 `sillok ingest`다. `POST /v1/ingest`는 이미 떠 있는 api에 같은 함수를 태우는 HTTP 얼굴이고,
MCP에는 노출하지 않는다. 두 문서 중 어느 쪽도 틀리지 않았다 — [plan.md](../docs/plan.md) §5의 MCP 표에 없는 것은 의도이고,
바로 다음 줄이 `MCP에 노출하지 않는 HTTP`로 그것을 명시한다. 아래 `나중에 바꿔도 되는 것`의 n8n webhook이 이 얼굴을 쓴다.

### D16–D20 선택지

Q24는 D1–D15의 선택지 목록이 유실돼 *왜 다른 안을 버렸는가*가 비었다고 지적한다. 아래는 그 반복을 막기 위한 기록이다.

| ID | A | B | C | 버린 이유 |
|---|---|---|---|---|
| D16 | 단일 `DATABASE_URL` + `SILLOK_*` | `PGHOST`/`PGPORT`/… 분할 | 전부 `SILLOK_*` (키 포함) | B는 한 사실을 다섯 변수로 쪼개고 드라이버가 어차피 DSN으로 합친다. C는 이미 고정된 이름 `OPENAI_API_KEY`를 개명하는 계약 변경이다 |
| D17 | 버전 붙인 raw `.sql` | Alembic | 기동 시 파이썬 `create_all` | B는 이미 다 쓰인 DDL을 두 번째 스키마 정의로 복제한다. C는 실행 스키마가 DDL 정본에서 조용히 갈라진다. 마이그레이션 전용 컨테이너는 D13(2개)이 배제 |
| D18 | 3.12 + uv + pytest | 3.12 + pip + requirements | 3.13 + Poetry + pytest | B는 lock 신뢰도가 가장 약해 결국 별도 도구를 얹게 된다. C는 이미지에 Poetry 런타임이 들어가고 `poetry`와 `pip` 두 도구를 쓰게 된다 |
| D19 | CLI가 `POST /v1/ingest`의 HTTP 클라이언트 | CLI가 Postgres에 직접 접속 | 인프로세스로 Service 함수 호출 | **B는 불변식 위반** — 데이터 접근 계층이 둘이 되고 검증·쓰기가 복제된다. A는 색인 때마다 serve가 떠 있어야 하고 스캔+임베딩이 단일 긴 요청이 되어 타임아웃·진행률 문제를 부른다 |
| D20 | CLI만 남기고 엔드포인트 삭제 | HTTP가 진입점, CLI는 래퍼 | 같은 함수의 두 앞면 | A는 엔드포인트 소유자인 `service-and-mcp.md`를 틀리게 만들고 n8n webhook 확장을 막는다. B는 D19를 A로 되돌린다 |

### D16–D20이 닫지 않는 것

- **Q20** `project` → workspace 경로 매핑. D16은 workspace 루트 **하나**의 이름만 정했다
  → **D37 이 닫았다** — 매핑을 만들지 않는다
- ~~**Q10** ingest 트랜잭션 경계와 동시 실행~~ — **D30–D32로 닫혔다**
- **Q17** MCP 도구 입력 스키마와 stdio 마운트 경로. D19는 `serve`가 둘을 같은 프로세스에서 연다는 것만 정했다
  → **D42–D46 이 닫았다** — stdio 는 `serve` 가 아니라 별도 명령 `sillok mcp` 다 (D45)
- **Q7 · Q9** 임베딩 백필과 `kb_events`의 `tsv`. D17이 `002` 다음 번호를 쓸 자리를 열어 둘 뿐이다
  → **D31·D34 가 닫았다** — 백필은 마이그레이션이 아니라 ingest 의 마지막 패스이고, `tsv` 는 `004` 다

## D21 — HTTP 어댑터의 에러 표면 (2026-08-31 확정)

[open-questions.md](../docs/open-questions.md) Q11을 마감한다. 3단계(FastAPI 골격)의 공통 응답이 여기에 걸려 있었다.

| ID | 선택 | 결정 내용 | 닫은 질문 |
|---|---|---|---|
| D21 | A | 코드↔상태 매핑을 고정하고, 응답 본문은 **언제나** 공통 봉투다. `UNAUTHORIZED`를 코드에 추가한다 | Q11 |

| `error.code` | HTTP | 비고 |
|---|---|---|
| `VALIDATION` | 422 | FastAPI의 요청 모델 실패와 같은 부류다. v1에서 400과 나누지 않는다. 로컬 모드의 `Host`·`Origin` 거절도 여기다 (D67) |
| `UNAUTHORIZED` | 401 | **새 코드.** D7 게이트 전용. 권한 모델이 없으므로 403은 쓰지 않는다 |
| `NOT_FOUND` | 404 | 3단계에서는 **없는 경로**에만 썼다. ~~404 대 빈 결과는 Q12로 남는다~~ — **D35가 규칙을 줬다**: 지목한 조회는 404, 집합 질의는 빈 결과 |
| `CONFLICT` | 409 | **D32가 첫 발신자를 만들었다** — 같은 project 의 동시 ingest 거절. 아래 참조 |
| `INTERNAL` | 500 | 서버 결함. 클라이언트 입력 문제가 아니다 |
| `BUSY` | 503 | **D82 가 더했다.** 요청의 DB 연결 자리가 다 찼다. 문구는 고정 `server busy` |
| `UNAVAILABLE` | 503 | **D100 이 더했다.** DB 에 붙지 못했거나 붙은 연결이 끊겼다. 문구는 고정된 둘이다 |

**상태코드는 어댑터의 것이고 애플리케이션 신호는 `ok:false`다.** D19가 정한 대로 단위는 Service 함수이고,
MCP를 통해 오는 모델은 함수 결과를 본다. 상태코드는 `curl`·나중의 n8n 같은 HTTP 클라이언트를 위한 것이다.

**전부 200으로 돌리지 않는다.** [plan.md](../docs/plan.md) §9의 판정 명령이 `curl -sf`이고,
모든 본문이 200이면 그 `-f`가 영원히 걸리지 않는다. 이미 적힌 검증을 무력화하는 선택은 택하지 않는다.

빈 검색 결과는 오류가 아니다. `{ "results": [] }` 그대로 200이다.

### FastAPI 기본 응답은 봉투를 깬다

FastAPI는 요청 검증 실패에 `{"detail": [...]}`를, 없는 경로에 `{"detail": "Not Found"}`를 돌려준다.
둘 다 [service-and-mcp.md](../docs/service-and-mcp.md)가 소유한 공통 응답 계약 위반이다. 핸들러로 덮는다.

```text
fastapi.exceptions.RequestValidationError   -> VALIDATION / 422
starlette.exceptions.HTTPException          -> 상태에 맞는 코드
Exception                                    -> INTERNAL / 500
```

`starlette` 쪽을 등록해야 한다. `fastapi.HTTPException`만 등록하면 프레임워크 내부에서 나는 것이 잡히지 않는다.
같은 이유로 기본 `fastapi.security.HTTPBearer`를 그대로 쓰지 않는다 — 그것도 `{"detail": ...}`를 돌려준다.

**계약 밖 상태는 살아남지 않는다.** 프레임워크가 405 같은 상태를 들고 오면 위 표의 코드로 접고,
나가는 상태는 **그 코드의 상태**다(405 → `VALIDATION` → 422). 코드↔상태를 1:1로 유지하기 위해서다.
(→ 2026-12-23 D100 — 503 은 `BUSY` 와 `UNAVAILABLE` 둘이다. 코드가 상태를 정하는 것은 그대로이고, 프레임워크의 503 은 `BUSY` 로 접는다)
5xx는 `INTERNAL`, 나머지 4xx는 `VALIDATION`으로 접는다. 코드를 늘리는 것은 계약 변경이다.

→ **2026-12-08 (감사 F054·F053): `언제나` 가 참이 아닌 곳이 둘이다.**
① `/mcp` 아래에서 SDK 가 내는 본문 — D43 대로 JSON-RPC 이고 봉투 계약 밖이다.
② 앱에 닿기 전에 uvicorn 이 거절한 요청 — HTTP 자체가 깨졌거나 서버 한도를 넘은 것이고,
`text/plain` 400 이거나 응답 없이 끊긴 연결이다. 앱 밖이라 감쌀 수 없다.
②에 어떤 요청이 드는지는 [service-and-mcp.md](../docs/service-and-mcp.md) 가 소유한다. 큰 헤더도 거기 든다(실측).

### `CONFLICT`에 v1 발신자가 없었다 — D32 가 만들었다

Q11이 이미 `발생 조건조차 없다`고 적었고, 실제로 없다.

| 표면 | 왜 CONFLICT가 아닌가 |
|---|---|
| `POST /v1/events` | `id`가 `bigserial`이고 payload에 유일성이 없다. 여기서 유일성을 발명하면 **Q18을 추측으로 닫는 것**이다 |
| `POST /v1/docs/proposals` | ~~D3대로 쓰지 않는다. 충돌할 대상이 없다~~ — **D38이 `base_hash`를 주면서 충돌할 대상이 생겼다** |
| ingest의 `UNIQUE (project, repo, path)` | 재색인은 청크를 지우고 다시 넣는 upsert다 |
| 동시 ingest | **D32가 이 칸을 채웠다** — 세션 advisory 락을 못 얻으면 `CONFLICT` 409 다. 경쟁 상황의 UniqueViolation은 여전히 `INTERNAL` 이고, 락이 그 경쟁을 없애므로 발생하면 결함이다 |

**D21 시점에는 코드를 예약으로 남기고 매핑만 정했다.** 아무도 만들지 않는 코드를 지우는 것은 계약 변경이고,
쓰이는 것처럼 보이려고 발신 조건을 발명하는 것은 더 나쁘기 때문이다.
**D32 가 그 자리를 채웠다** — 발명한 것이 아니라 Q10 이 닫히면서 조건이 정해진 것이다.

### `INTERNAL`의 본문은 고정 문자열이다

```json
{ "ok": false, "error": { "code": "INTERNAL", "message": "internal error" } }
```

예외 문구·트레이스백·경로를 실어 보내지 않는다. `psycopg` 예외는 DSN을 품는 일이 잦고,
그 교훈은 이미 러너의 `redact_dsn`에 있다. `SILLOK_BEARER_TOKEN`·`OPENAI_API_KEY`도 마찬가지다.
서버 로그에 남기고 클라이언트에는 고정 문구만 준다.

→ **2026-09-27**: `redact_dsn` 이 놓친 모양을 닫았다 (감사 F061·F023, 적대 리뷰 실측).
암호에 날것으로 든 `/`·`@`, 암호 안의 `://`(`postgres` 같은 scheme 을 붙인 것도)·`?password=`, `sslpassword`, 퍼센트 인코딩된 질의 키,
닫히지 않은 작은따옴표, 산문 속 두 번째 DSN, libpq 가 모르는 scheme(`postgresql+psycopg://`) 이다.
URI 를 먼저 가리고 질의·키워드를 가린다. URI 의 userinfo 는 공백 전까지의 **마지막 `@`** 까지로 넓게 본다.
**libpq 는 첫 `@` 에서 끊는다** — 그래서 암호의 나머지가 host 로 읽혀 드라이버 문구가 그것을 되읊는다
(`failed to resolve host 'SeCrEt@db'`). 러너와 Service 의 연결은 드라이버 문구에서 **암호 조각을 지운다**.
형식이 틀린 DSN 에서는 DSN 도 문구도 싣지 않는다 — 러너는 `DB 에 붙을 수 없다: DATABASE_URL 형식을 읽을 수 없다`,
Service 의 연결은 같은 형의 고정 문구다. 드라이버 예외는 사슬로도 남기지 않는다(`from None`).
DB 검사의 skip 사유도 같은 함수를 지난다. 가리는 쪽으로 틀리는 것은 받아들인다 — `?user=a@b` 는 host 까지 가려진다.

`save_event`의 `에러 메시지를 그대로 돌려줌`은 **`VALIDATION`에 대한 것**이지 `INTERNAL`이 아니다.

### D21 선택지

| ID | A | B | C | 버린 이유 |
|---|---|---|---|---|
| D21 매핑 | 코드별 상태 + 봉투 | 전부 200, 봉투만 | 상태만, 봉투 없음 | B는 `plan.md` §9의 `curl -sf`를 무력화하고 전송 성공과 처리 실패를 섞는다. C는 공통 응답 계약 자체를 버린다 |
| D21 인증 | `UNAUTHORIZED` 추가 | `VALIDATION`으로 통합 | 3단계에서 게이트 생략 | B는 모델에게 *인자가 틀렸다*고 말해 재시도를 유도한다 — 틀린 의미를 강제한다. C는 D7이 이미 정한 것을 미룬다 |
| D21 VALIDATION | 422 | 400 | 400/422 분리 | B·C는 FastAPI 자신의 요청 검증 실패와 부류가 갈라져 클라이언트가 두 형태를 구분해야 한다 |

### D21이 닫지 않는 것

- **Q12** `get_event`의 404 대 빈 결과, 프로젝트 경계 검사. D21은 *없는 경로*의 404만 정했다
  → **D35 가 닫았다**
- **Q13** 페이지네이션과 목록·타임라인 엔드포인트
  → **D58 이 닫았다** — v1 에 없다
- **Q16 · Q18 · Q21** 4단계(`save_event`·`event_stats`)가 필요로 하는 것들
  → **D23·D24·D25 가 닫았다**
- **Q17** MCP 입력 스키마와 마운트 경로. D7 게이트가 Streamable HTTP에 어떻게 걸리는지는 그때 확정한다
  → **D42–D46 이 닫았다** — 게이트는 앱 미들웨어라 `/mcp` 도 덮는다 (D44)
- ~~**Q10** 동시 실행~~ — **D32로 닫혔다.** 락 거절이 `CONFLICT` 의 첫 발신자다

## D22 — 커밋된 구성에서 DB 검사를 돌리는 방법 (2026-08-31 확정)

[open-questions.md](../docs/open-questions.md) Q26을 마감한다.

| ID | 선택 | 결정 내용 | 닫은 질문 |
|---|---|---|---|
| D22 | A | `profiles: ["test"]`로 게이트된 compose `test` 서비스. 내부 네트워크만 쓰고 **호스트 포트를 열지 않는다** | Q26 |

```text
docker compose --profile test run --rm test
```

- 이미지는 다단계다. `runtime`은 지금까지의 api 이미지 그대로이고, `test`는 거기에 `tests/`와 dev 의존성을 더한다
- **`api`는 `target: runtime`을 명시해야 한다.** `build: .`은 *마지막* 스테이지를 쓰므로,
  빠뜨리면 pytest가 운영 이미지로 들어간다 — 이 결정이 피하려던 바로 그것이다
  → **근거는 같은 날 바뀌었다** (`a08d1fc`, 2026-08-31. 감사 F031 이 짚었다). Dockerfile 이 맨 아래에 `runtime` 을
  그대로 잇는 `default` 스테이지를 두므로 지금은 빠뜨려도 운영 이미지가 나온다. 규칙은 그대로다 —
  그 안전은 스테이지 순서 하나에 기대고, 순서는 `tests/test_image.py` 가 잠근다
- 기본 `docker compose up`은 여전히 `db` + `api` 둘뿐이다. `profiles`가 붙은 서비스는 기본 `up`에 없다
- `5432`는 계속 게시하지 않는다 (D16). `test`는 `api`와 같은 방식으로 `db:5432`에 붙는다

### D13과 충돌하는가

D13은 `로컬 Docker Compose: Postgres + Service 두 개`다. **`두 개`는 기본 `up`이 세우는 제품 스택을 가리킨다.**
D17이 `세 번째 컨테이너 없음`으로 마이그레이션 전용 컨테이너를 배제한 것도 그 `up` 경로에 대한 것이다.
`profiles`로 가려진 테스트 러너는 제품 스택이 아니고 `up`에 나타나지 않는다. **D22는 D13을 해석할 뿐 고치지 않는다.**

**단, 게이트를 벗기면 곧바로 위반이다.** `test`에 `profiles`를 빼거나 `ports:`를 붙이면 D13 개정이 필요하다.

### D22 선택지

| A | B | C | D | 버린 이유 |
|---|---|---|---|---|
| profiles 게이트 `test` 서비스 | skip을 받아들이고 항상 드러낸다 | 운영 `api` 이미지에 테스트를 넣는다 | 별도 `compose.test.yml` | B는 19개가 커밋된 구성에서 **영원히 안 돌고** 4단계가 DB 검사를 더하면 구멍이 커진다. C는 런타임 이미지에 테스트 러너를 싣는다. D는 같은 효과지만 `-f` 두 개를 조합해야 해 잊기 쉽다 |

### D22가 닫지 않는 것

- ~~테스트가 제품 `db_data` 볼륨을 함께 쓴다. 격리는 정하지 않았다~~
  → **D55 가 닫았다** — 같은 볼륨을 쓰고 격리는 `t_` 접두사로 하며 검사가 그것을 지킨다
- ~~5단계 ingest 검사는 workspace 파일이 필요한데 `test` 이미지에는 `docs/`·`adr/`가 없다. 그때 더한다~~
  → **다른 답으로 해결됐다.** 검사가 `tmp_path` 로 자기 workspace 를 만든다 (D30 이 경로 규칙을 소유하므로
  실제 레포일 필요가 없다). 이미지에는 여전히 `docs/`·`adr/` 가 없고, 그것으로 충분하다
- ~~**Q20 · Q10 · Q6–Q9 · Q12–Q19 · Q21 · Q23–Q25**는 그대로 열려 있다~~ — 2026-08-31 D22 시점의 목록이다.
  D30–D34가 Q6–Q10을 닫으면서 낡았다. **여기에 최신 목록을 다시 적지 않는다** — 사본이라서 낡은 것이고,
  새로 적으면 같은 자리에서 또 낡는다. 열린 질문의 정본은 [open-questions.md](../docs/open-questions.md) 하나다
- **`test` 는 마이그레이션을 돌리지 않는다.** 그래서 DB 검사는 이미 마이그레이션된 볼륨을 전제했고,
  새 볼륨에서는 이름 순으로 `test_migrations.py` 보다 먼저 도는 파일의 정리 픽스처가 `UndefinedTable` 로 죽었다
  (2026-12-08 실측). 두 번째 실행부터는 첫 실행이 스키마를 만들어 둔 뒤라 초록이어서 숨었다.
  → **2026-12-08**: DB 에 붙을 수 있으면 검사 세션이 시작할 때 D17 의 러너를 한 번 부른다 (`tests/conftest.py`).
  멱등이라 이미 된 볼륨에는 아무것도 바꾸지 않는다 — `serve` 가 기동 때 하는 것과 같은 일이다.
  세 번째 컨테이너는 없다 (D17)

## D23–D25 — 4단계(`save_event` · `event_stats` · `kb_status`) (2026-08-31 확정)

[open-questions.md](../docs/open-questions.md) Q16·Q18·Q21을 마감한다. 4단계 라우트를 막던 것들이다.

| ID | 선택 | 결정 내용 | 닫은 질문 |
|---|---|---|---|
| D23 | B | `repeat_causes`는 `module`까지 묶고, 2회 이상만, 최대 12개. `avg_resolution_seconds` 추가 | Q16 |
| D24 | C | **`save_event`는 멱등이 아니다.** 재시도는 행을 하나 더 넣는다 | Q18 |
| D25 | A | 레지스트리 없음. 검증은 서비스에서. DDL에 CHECK를 넣지 않는다 | Q21 |

### D23 `event_stats` 응답

응답 JSON 전문은 [service-and-mcp.md 의 통계](../docs/service-and-mcp.md#통계)가 소유한다 — 여기에 사본을 두지 않는다 (감사 F042).

**`repeat_causes`에 `module`이 들어간다.** Skill의 결정 트리가 `project+module+root_cause`로 반복을 세는데
(`SKILL.md` 5번), 응답이 `root_cause`만 묶으면 `?module=` 없이 부른 결과가 그 트리와 어긋난다 —
`auth`의 `pool exhausted`와 `billing`의 그것이 한 줄로 합쳐진다. **D11의 승격 제안이 거짓말을 하게 된다.**
`project`는 질의 파라미터이므로 항목에 넣지 않는다.

- `root_cause IS NULL`은 제외한다. 원인이 아니다
- `HAVING count >= 2` — Skill의 *2회 이상*이 그대로 임계값이다
- `ORDER BY count DESC, root_cause ASC, module ASC NULLS LAST LIMIT 12` — 상한이 없으면 distinct 원인 전부가 나가
  토큰 불변식을 깬다. `12`는 검색 최대치와 같은 값이다. **동수면 `root_cause`, 그래도 같으면 `module`로 다시 정렬한다** —
  그렇지 않으면 `LIMIT`이 자르는 대상과 항목 순서가 실행마다 달라진다. `module`이 NULL 인 반복은 마지막에 온다.
  → **D69**: 두 정렬 키는 `COLLATE "C"` 다 — 로케일이 `LIMIT` 이 자르는 대상을 바꾸면 안 된다 (D58 과 같은 이유)
- `module`이 없는 반복도 항목으로 나간다(`"module": null`). `by_module`이 NULL **키**를 못 만드는 것과 다르다 —
  여기서는 필드라 `null`을 표현할 수 있고, 모듈 없는 반복도 승격 제안 대상이다
- `avg_resolution_seconds`는 `ROUND(EXTRACT(EPOCH FROM AVG(...)))` — 소수 첫째 자리에서 반올림한 정수 초다
- `by_module`은 `module IS NULL`인 행의 키를 **넣지 않는다.** JSON 키는 null일 수 없고 `"null"`은 실제 모듈명과 충돌한다.
  그 행들은 `total`에 그대로 있으므로 `sum(by_module) <= total`이 신호다. 0인 키도 넣지 않는다
- `avg_resolution_seconds`는 정수 초 또는 `null`. `resolved_at`이 NULL인 행은 `AVG`에서 빠지므로
  미해결 건이 평균을 0으로 끌지 않는다. **전부 미해결이면 `0`이 아니라 `null`이다**

벡터는 쓰지 않는다.

→ **2026-12-26** (D113): 이어진 사건은 글과 `module` 이 달라도 한 묶음이고, 원인을 적지 않은 재발도 센다.

### D24 `save_event`는 멱등이 아니다

재시도는 행을 하나 더 넣는다. `kb_events` 에 UNIQUE 도 없고 이 표면은 `CONFLICT` 를 내지 않는다.
(D24 시점에는 `003` 도 없었다. 그 번호는 뒤에 D30 이 `files_deleted` 로 가져갔고 이 결정과 무관하다.)

**필수 필드로 만든 내용 해시로 접는 안(B)을 버린 이유:** 같은 `project+module+root_cause`가 반복되는 것이
바로 `repeat_causes`다. 그 행들을 하나로 합치면 **D11이 탐지하려는 대상 자체가 사라진다.**
"중복 제거"처럼 보이지만 실제로는 통계를 파괴한다.

- `id`는 `bigserial`이고 payload에 유일성이 없다. 이 결정은 그 사실을 **확정**하는 것이지 발견하는 것이 아니다
- D21의 `CONFLICT`를 `save_event`는 발신하지 않는다. 발신자는 D32의 ingest 락 거절과
  D38의 `base_hash` 불일치 **둘**이다 — 각자 다른 `message`를 낸다
- **대가는 남는다.** HTTP 재시도 한 번이 `total`과 `repeat_causes`를 부풀린다.
  Q18이 지적한 해가 해소된 것이 아니라 **받아들여진 것**이다. 문서에 그렇게 적는다

### D25 검증 세부

**`project`** — 레지스트리를 두지 않는다. D5는 문자열이고, ~~`project`→경로 매핑(Q20)은 7단계에서 필요하다~~ —
D37이 매핑 자체를 만들지 않기로 했다. `project`는 끝까지 라벨이다.
지금 레지스트리를 만들면 7단계를 4단계로 끌어오는 것이다.

```text
앞뒤 공백 제거 → 빈 값이면 VALIDATION
64자 초과 VALIDATION · 공백/슬래시/역슬래시/NUL 포함 VALIDATION
그 외에는 그대로 저장한다 (대소문자 구분)
```

→ **D108 (2026-12-24)**: 앞뒤 공백을 제거하고 **소문자로 접은 뒤** 검사하고 저장한다. 위 블록의 마지막 줄과 아래의 "케이스 폴딩을 하지 않는다" 는 이력이다

→ **D75 (2026-12-09)**: 그 밖의 제어문자(유니코드 `Cc`)도 `VALIDATION` 이다. 문구는 따로다 — `project must not contain control characters`

~~케이스 폴딩을 하지 않는다. `sillok`과 `Sillok`이 다른 프로젝트가 되는 것은 못생겼지만,
슬러그 알파벳을 지금 발명하는 것이 더 나쁘다.~~ (D108)

**시각** — `occurred_at`·`resolved_at`은 `timestamptz`다. **오프셋 없는 문자열을 거절한다**(`VALIDATION`).
`Z` 또는 `±HH:MM`이 있어야 하고 날짜만 있는 값도 거절한다. 드라이버가 접속 TimeZone으로 해석하게 두면
Compose에서 우연히 UTC가 되는 것이지 계약이 아니다.

**`resolved_at >= occurred_at`** — 서비스에서 검사하고 `VALIDATION`으로 거절한다.
CHECK로 걸면 Postgres 예외가 되고 D21이 그것을 `INTERNAL 500`으로 접는다 — 클라이언트 입력 문제인데 서버 결함으로 보고된다.

**`title` 상한 200자** — **새 사실이다.** 지금까지 어디에도 없었다. `summary` 2000자와 같은 자리에 적는다.

**`source`를 생략하면 `agent`다.** DDL의 컬럼 기본값과 같은 값이고, 서비스가 그 값을 채워 넣는다.

**DDL에 CHECK를 넣지 않는다.** enum은 서비스에만 둔다. Skill의 값이 바뀔 때 마이그레이션이 되지 않게 하려는 것이다.
넣기로 한다면 `002`를 고치면 안 된다 — 이미 적용된 `CREATE TABLE IF NOT EXISTS`는 제약을 추가하지 않는다.
그리고 Postgres에는 `ADD CONSTRAINT IF NOT EXISTS`가 없으므로 D17의 멱등을 지키려면 카탈로그를 직접 본다:

```sql
DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'kb_events_kind_check') THEN
    ALTER TABLE kb_events ADD CONSTRAINT kb_events_kind_check
      CHECK (kind IN ('success','failure','incident','decision'));
  END IF;
END $$;
```

`DROP CONSTRAINT IF EXISTS` 후 재추가는 매 기동마다 배타 락과 재검증을 건다. 쓰지 않는다.

### D23–D25 선택지

| ID | A | B | C | 버린 이유 |
|---|---|---|---|---|
| D23 | 예시 JSON 그대로 | `module`+임계값+`avg_resolution_seconds` | Skill 3종 키를 JSON 키로 | A는 `?module=` 없이 부르면 Skill 트리와 어긋나고 `AVG`가 죽은 근거로 남는다. C는 `project`를 매 행에 복제한다 |
| D24 | 클라이언트 `idempotency_key` + 재생 | 필수 필드 내용 해시 | 중복을 받아들인다 | **B는 D11을 파괴한다.** A는 `003`이 필요하고 MCP 모델이 안정된 키를 만들어야 효과가 있다 |
| D25 | 서비스 검증만 | 서비스 + DDL CHECK | 프로젝트 레지스트리 + FK | B는 CHECK 위반이 `INTERNAL`로 새고 enum 변경이 마이그레이션이 된다. C는 Q20이 열린 채 7단계를 끌어온다 |

### D23–D25가 닫지 않는 것

- **Q13** 목록·타임라인·페이지네이션. `GET /v1/events` 컬렉션을 만들지 않는다
  → **D58 이 닫았다** — 만들지 않는 것이 결정이 됐다
- **Q14** 이벤트 수정 경로
  → **D59 가 닫았다** — 수정도 삭제도 하지 않는다
- **Q12** `get_event`의 404 대 빈 결과, 프로젝트 경계 — 7단계
  → **D35 가 닫았다**
- **Q22 · Q23 · Q25** `repo` 의미, front matter 규칙(**절반은 D29 가 답했다**), Skill 사본 노후
  → **D60·D61·D63 이 셋 다 닫았다** (2026-09-03)
- D24는 재시도 부풀림을 **해결하지 않고 받아들인다**
- **빈 문자열을 다루지 않는다.** 선택 필드에 `""` 가 오면 그대로 저장된다 —
  `by_module` 이 NULL 키를 만들지 않는다는 규칙(D23)과 만나면 `""` 는 키가 된다.
  2026-09-03 에 이 자리를 확인했고, 값을 발명하지 않으려고 그대로 둔다
- **저장과 검색이 서로 다른 규칙을 쓴다.** 저장은 받은 그대로(D25)이고 검색 필터는 트리밍한다(D33 §1).
  그래서 `module` 을 공백째 저장하면 트리밍된 필터로는 그 행을 찾지 못한다. 규칙 둘 다 의도된 것이고,
  **둘이 만나는 자리를 이 결정이 다루지 않는다**.
  → **D69**: 통계의 `module` 필터도 같은 규칙으로 벗긴다. 공백째 저장한 행은 두 필터 어느 쪽으로도 찾지 못한다

> **2026-09-03 실측: 구현이 D25 를 어기고 있었다.** `service.py` 에 같은 이름의 함수가 둘이었고
> 파이썬이 나중 정의로 덮어, `build_event` 가 `module` 을 트리밍하고 공백뿐인 `severity` 를
> 조용히 `None` 으로 삼켰다 — D25 는 정규화를 `project` 에만 걸고, D10 은 관대하게 채우지 말라고 한다.
> 이름을 `_filter_text` 로 나눠 고쳤다(검색 필터 쪽은 D33 §1 대로 트리밍이 맞다).
> **결정을 바꾼 것이 아니라 코드를 결정에 맞춘 것이다.**

## D26 — 저장소를 공개한다 (2026-08-31 확정)

| ID | 선택 | 결정 내용 | 개정 대상 |
|---|---|---|---|
| D26 | — | GitHub 저장소를 **공개**로 전환한다 | D15의 `비공개` |

**D15를 부분 개정하는 첫 결정이다.** D15의 두 축 중 `비공개`만 뒤집고 `개인 도구`(제품이 아니라
한 사람이 쓰는 도구)는 그대로 둔다. 로드맵·지원·하위호환 약속이 생기는 것이 아니다.

### 무엇이 바뀌지 않는가

- **D7 그대로.** 저장소 공개는 *서비스* 노출이 아니다. Service는 여전히 `127.0.0.1`에 붙고
  외부에 열 때만 Bearer를 요구한다. `5432`도 계속 게시하지 않는다 (D16)
- **D16 그대로.** 비밀은 env로만. `.env`는 `.gitignore`에 있고 `.env.example`은 빈 자리표시자다
- **D22 그대로.** `profiles` 게이트 test 서비스의 근거는 "기본 `up`의 제품 스택"이지 공개 여부가 아니다

### 공개 전에 확인한 것 (실측)

```text
히스토리에 커밋된 .env / *.pem / secrets  없음
sk- · ghp- · PRIVATE KEY 패턴            없음 (전 히스토리)
OPENAI_API_KEY                            .env.example 에 빈 값
POSTGRES_PASSWORD=sillok                  문서화된 로컬 자리표시자
```

**커밋 히스토리의 개인 이메일은 공개 전에 GitHub noreply 주소로 재작성했다.**
공개 후에는 클론·캐시가 남아 되돌릴 수 없으므로 순서를 지켰다.
그 결과 모든 커밋 해시가 바뀌었고, 이전 PR 본문이 인용한 해시는 더 이상 해석되지 않는다.

### D26이 닫지 않는 것

- 공개했다고 **기여 절차·이슈 템플릿**이 생기는 것은 아니다. 필요해지면 그때 결정한다
- ~~라이선스는 **D27 이 MIT 로 채웠다**~~ → **D72 가 Apache-2.0 으로 개정했다** (2026-11-22)
- 남은 미해결 Q는 그대로다. 공개는 그 목록을 줄이지 않는다

## D27 — MIT 라이선스와 영문 우선 README (2026-08-31 확정 · 라이선스는 D72)

| ID | 선택 | 결정 내용 |
|---|---|---|
| D27 | A | **MIT** → **라이선스는 D72 가 Apache-2.0 으로 개정** (2026-11-22). README는 영문이 정본이고 [README.ko.md](../README.ko.md)가 한국어 사본이다 |

**라이선스가 없으면 공개돼 있어도 모든 권리가 유보된다** — 읽는 것 말고는 아무것도 할 수 없다.
D26이 열어 둔 자리를 채운다. 아무도 의존하기 전인 지금이 고르기 가장 쉬운 시점이다.

| A | B | C | 버린 이유 |
|---|---|---|---|
| MIT | Apache-2.0 | 라이선스 없음 유지 | B는 특허 조항이 필요할 때의 선택이다. 이 도구는 특허 표면이 없고 MIT가 더 짧고 널리 읽힌다. C는 D26의 "공개" 를 사실상 무의미하게 만든다 |

→ **D72 (2026-11-22):** 위 표의 라이선스 선택만 뒤집는다. 특허 조항이 필요해져서가 아니다.
소유자가 자기 저장소 전부를 Apache-2.0 하나로 맞추기로 했다. README 정본 규칙은 그대로다.

### README는 영문이 정본이다

방문자는 영문을 먼저 본다. 프로젝트의 나머지 문서는 전부 한국어이고 **그대로 둔다** —
번역본을 늘리면 감사에서 1위였던 재발 부류(사본이 낡는 것)를 문서 수만큼 복제하게 된다.

- [README.md](../README.md) — **정본.** 영문
- [README.ko.md](../README.ko.md) — 한국어 사본. 어긋나면 영문이 이긴다
- `docs/**`, `adr/**` — 한국어. 번역하지 않는다

### D27이 닫지 않는 것

- ~~기여 절차·이슈 템플릿·행동 강령은 여전히 없다. 필요해지면 그때 결정한다~~
  → **D57 이 닫았다** — 받지 않기로 정했다 (2026-09-03)
- ~~두 README가 갈라지는 것을 막는 검사는 아직 없다~~ → **2026-09-03 에 게이트의 검사 16 이 생겼다.**
  구조(`##`·`###`·표·행·펜스)를 대조한다. **사본이 낡는 것은 이 저장소의 알려진 실패 모드다**

## D28 — `test` 서비스는 작업 트리를 마운트한다 (2026-08-31 확정)

| ID | 선택 | 결정 내용 |
|---|---|---|
| D28 | A | `test` 서비스가 `./src`·`./tests`를 읽기 전용으로 마운트한다. 이미지에 구워진 사본을 쓰지 않는다 |

**D22의 구멍이다.** `test` 스테이지는 `COPY tests ./tests`로 소스를 이미지에 굽는데
`docker compose run`은 이미지가 있으면 다시 만들지 않는다. 그래서 테스트를 새로 쓰고 돌려도
**옛 이미지가 옛 개수를 통과로 보고한다.** 실측으로 확인했다 — 검사를 하나 더한 뒤에도
`144 passed`가 그대로 나왔고, 마운트하고 나서야 `145 passed`가 됐다.

이것이 위험한 이유는 실패가 아니라 **통과**로 나오기 때문이다. 감사에서 1위였던 부류
(도구가 비명을 지르지 않는 결함)와 같고, 하필 `scripts/evidence.mjs`가 PR 증거로 인용하는 줄이다.

| A | B | C | 버린 이유 |
|---|---|---|---|
| `./src`·`./tests` 읽기 전용 마운트 | 명령에 `--build`를 붙인다 | 매번 손으로 다시 빌드한다 | B는 소스 한 줄에도 이미지를 다시 만들고 **빌드 샌드박스에 DNS가 없는 환경에서는 아예 못 돈다**(README 참조). C는 잊는 순간 같은 거짓 통과가 돌아온다 |

- 마운트는 **읽기 전용**이다. 테스트가 작업 트리를 고치지 못한다
- `.venv`는 이미지에 남는다. 의존성을 바꾸면 여전히 다시 빌드해야 하지만,
  그때는 `ImportError`로 **시끄럽게** 실패한다 — 조용한 통과가 아니다
- `api`는 마운트하지 않는다. 제품 이미지는 구워진 소스로 도는 것이 맞다

### D28이 닫지 않는 것

- **`migrations/` 도 마운트한다 (2026-09-01, D30 이 `003` 을 더하면서).** D28 이 예고한 자리가
  그대로 났다 — `003` 을 만들고 커밋된 명령을 돌렸더니 이미지 안에는 `001`·`002` 뿐이었고
  `files_deleted` 컬럼이 없는 채로 검사가 통과했다. `./migrations` 를 읽기 전용으로 더한다.
- **pytest 는 더 이상 `COPY src`·`COPY tests`·`COPY migrations` 를 목격하지 않는다.** 이미지가 소스를 제대로
  담았는지는 이제 검사가 아니라 재빌드로만 드러난다. 조용한 통과를 없애려고 치른 값이고,
  이 결정이 고른 쪽이다. ~~`pyproject.toml`·`uv.lock` 은 마운트하지 않는다~~
  → **2026-09-03 에 그 둘도 마운트한다** — 아래 항목이 그 이유다
- ~~의존성 변경 시 재빌드를 강제하는 검사는 없다~~ → **2026-09-03 에 검사가 생겼다.**
  `tests/test_dependencies.py` 가 **설치된 것 전부**를 `uv.lock` 과 대조하고, compose 의 `test`
  서비스가 잠금 파일을 마운트한다. 방향이 *설치 → 잠금* 인 것이 요점이다 —
  직접 선언한 것만 보면 `uv lock --upgrade` 가 전이 의존성만 올렸을 때 초록이고,
  `psycopg[binary]` 의 실체인 `psycopg-binary` 도 보이지 않는다 (적대 리뷰가 찍은 자리).
  반대 방향은 보지 않는다 — `pywin32`·`colorama` 처럼 이 플랫폼에 안 깔리는 것이 정상이다.
  실측 둘: 전이 의존성 `starlette` 를 갈라 놓으니 `설치 1.6.0 vs 잠금 ['9.9.9']`,
  `h11` 블록을 지우니 `잠금 파일에 없다 (지운 의존성이 남아 있다)` 로 붉어졌다.
  **이 검사가 증명하지 못하는 것**은 그 잠금 파일이 작업 트리의 것이라는 사실이다 —
  마운트를 지우면 이미지 안의 둘을 비교해 언제나 통과하고, 안에서는 알 수 없다
- 테스트가 제품 `db_data` 볼륨을 함께 쓰는 문제(D22)는 그대로다

## D29 — 루트 `README*`는 front matter 를 갖지 않는다 (2026-09-01 확정)

| ID | 선택 | 결정 내용 |
|---|---|---|
| D29 | A | 루트 `README*`에서 YAML front matter 를 **제거한다.** `kb_documents` 의 네 필드는 ingest 가 경로와 본문에서 유도한다. D9 색인 경로는 그대로다 |

**GitHub 은 front matter 를 숨기지 않고 표로 렌더한다.** 저장소 첫 화면에서 제목보다 위에 4행 표가 먼저 나온다 —
방문자 전원이 보고, 프로젝트에 대해 아무것도 말해 주지 않는다. D26 이 공개로 돌린 이유를 그 표가 스스로 깎는다.

값을 지키려고 치르는 비용도 아니다. **v1 에는 `title` 을 돌려주는 문서 API 가 없다** — `search_docs` 응답 항목은
`path`·`heading_path`·`excerpt`·`commit_sha`·`status`·`score` 이고([service-and-mcp.md](../docs/service-and-mcp.md)),
v1 이후 문서 목록도 `path`·`status`·`indexed_at` 이다. 그 표가 매일 보여 주는 네 값은 지금 어느 소비자에게도 닿지 않는다.

### 실측 — GitHub 이 무엇을 렌더하는가

```bash
gh api repos/xzawed/Sillok/readme -H "Accept: application/vnd.github.html+json"
```

```html
<div id="readme" class="md" data-path="README.md"><article class="markdown-body …">
<markdown-accessiblity-table><table><tbody>
  <tr><th>title</th><td>Sillok</td></tr>
  <tr><th>doc_type</th><td>readme</td></tr>
  <tr><th>status</th><td>current</td></tr>
  <tr><th>module</th><td></td></tr>
</tbody></table></markdown-accessiblity-table>
…
<h1 class="heading-element">Sillok · 실록</h1>
```

표가 `<h1>` **앞**에 있다. `module: null` 은 빈 칸으로 렌더돼 뜻 없는 행이 하나 더 붙는다. `README.ko.md` 도 같다.
**렌더러 설정으로 끄는 방법은 없다 — 파일에서 빼는 것이 유일한 수단이다.**

| A | B | C | D | 버린 이유 |
|---|---|---|---|---|
| 제거 + 유도 | 그대로 두고 감수한다 | README 를 색인에서 뺀다 (D9 개정) | HTML 주석으로 감싼다 | B는 **얻는 것 없이** 첫 화면을 낸다 — 네 값의 소비자가 v1 에 없다. C는 잡음을 없애려고 신호를 버린다. README 는 프로젝트를 한 화면으로 설명하는 문서이고, D9 경로 목록은 여러 곳에 복제돼 있으며, "이 저장소 자신을 첫 ingest 스모크 대상으로 쓴다"는 서약도 얇아진다. D는 `^---` 파서가 못 읽으므로 **더 이상 front matter 가 아니다** — 규약도 게이트도 그 값을 지키지 못한 채 눈에 안 보이는 곳에서 낡는다. 이 저장소의 1위 실패 모드를 하나 새로 만든다 |

### 왜 `docs/**`·`adr/**` 는 그대로 두는가

**그 문서들은 방문자가 처음 보는 얼굴이 아니다.** 저장소 첫 화면에 렌더되는 파일은 루트 `README*` 뿐이고,
그 아래 문서는 링크를 따라 들어간 사람만 본다 — 그 사람은 이미 문맥이 있어 상단 표를 잡음이 아니라 메타데이터로 읽는다.

게다가 그쪽 값은 **경로에서 유도되지 않는다.** `doc_type` 이 `api`·`schema`·`other` 로 갈리고 `status` 도 문서마다 달라질 수 있다.
파일이 스스로 선언하는 것이 맞는 자리다.

**front matter 규칙의 정본은 이제 이 파일이다.** 지금까지 이 규칙을 *요구*하는 문장은 [CLAUDE.md](../CLAUDE.md) 한 줄뿐이었는데
그 파일은 스스로 "여기에 정본은 없다"고 선언한다 — 소유자 없는 사실이었다. [plan.md](../docs/plan.md) §우선순위에 따라
서열로 판정하고, 소유자를 [docs/conventions.md](../docs/conventions.md) 문서 지도에 등록한다.

### 유도 규칙 (ingest 가 따른다)

색인 대상은 두 부류다. **루트 `README*` 는 유도하고, `docs/**`·`adr/**` 는 front matter 를 읽는다.**

| 필드 | 루트 `README*` 의 값 | 근거 |
|---|---|---|
| `doc_type` | `readme` | D9 패턴에 걸린 파일은 정의상 README 다. 경로만으로 결정된다 |
| `status` | `current` | **못 박는다.** 파일 안팎에 status 신호가 없다. DDL 기본값과 같고 지금 값과도 같다 |
| `module` | NULL | 컬럼이 nullable 이고 색인 문서 중 non-null `module` 은 하나도 없다. 잃는 정보가 0 이다 |
| `title` | **코드 펜스 밖 첫 `# ` 제목의 텍스트.** 없으면 NULL | 실측: 두 README 모두 `# Sillok · 실록` |

- **`title` 만은 지금 값을 재현하지 못한다.** 지금은 `Sillok` 과 `Sillok (한국어)` 인데 H1 이 글자까지 같아서
  **두 행이 같은 제목을 갖고 `(한국어)` 는 소멸한다.** 받아들인다 — 언어는 `path` 에 그대로 살아 있고,
  D27 이 정한 대로 둘은 같은 문서의 정본과 사본이다. 파일명 유도는 프로젝트 이름을 잃고,
  `.ko` 를 언어로 읽는 규칙은 어느 문서에도 없다. 경로→제목 대응표를 따로 두는 안은
  front matter 를 파일 밖으로 옮긴 것일 뿐이라 버렸다
- H1 은 **줄 단위로 찾는다.** `<div align="center">` 같은 HTML 블록은 지나가고, 코드 펜스 안의 `# ` 는 제목이 아니다.
  인라인 마크업은 벗기고 텍스트만 쓴다
  → **2026-09-26**: 벗기는 규칙을 못 박는다. **코드 스팬은 안의 글자를 그대로 둔다** — `` `event_stats` `` 가
  `eventstats` 였다(감사 F099). 코드 스팬이 링크 괄호보다 먼저다. 링크·이미지는 표시 텍스트만 남기고 그 텍스트의 강조는
  그 안에서만 짝을 짓는다. 강조 `*`·`_` 는 **CommonMark 0.31.2 의 강조 처리 그대로** 짝이 맞는 구분자만 지운다 —
  flanking, 단어 안의 `_`, 3의 배수 규칙까지. 그래서 코드 스팬 밖의 `docs/**/*.md` 하나는 글자 그대로이고, 둘이면
  GitHub 처럼 그 사이가 굵게 읽힌다 — 식별자는 코드 스팬에 넣는다. 백슬래시 이스케이프는 그 글자다.
  참조 링크·HTML 태그는 벗기지 않는다. 줄 길이에 거의 선형이다 (처음 구현은 12만 자 제목에 20초였다, 리뷰 실측).
  `heading_path` 도 같은 함수다 (D30 §5). 규칙이 바뀌면 판을 올린다 (D71)
- **HTML 블록은 빈 줄에서 끝난다** — `</div>` 를 기다리지 않는다 (CommonMark 6형). 두 README 가 정확히 그 모양이라
  `<div align="center">` · 빈 줄 · `# Sillok · 실록` 로 이어지고 그 H1 이 제목이다.
  `</div>` 까지 건너뛰는 구현은 제목을 놓쳐 NULL 을 넣는다 — 추측하지 않도록 여기 적는다
  → **2026-09-26**: 코드가 이 줄을 지키지 않았다 — 빈 줄 없이 HTML 블록 안에 든 `# ` 를 제목으로 잡았다(감사 F020).
  **6형만** 건너뛴다 — 6형 태그로 시작하는 줄부터 빈 줄까지다. 주석·`<pre>` 같은 1–5형과 7형은 보지 않는다.
  청크는 D30 §5 그대로 HTML 블록을 보지 않는다
  → **2026-12-19**: 블록 안의 펜스 줄도 건너뛰는 줄이다 — 펜스를 열지 않는다. 펜스를 먼저 걷던 코드가 `<div>` 뒤의
  펜스 줄로 닫히지 않는 펜스를 열어 제목이 NULL 이었다(2026-12-18 감사 P13, GitHub 렌더로 잼). 판은 D71 대로 올렸다
- `kb_documents.title` 에 길이 상한을 두지 않는다. D25 의 `title` 200자는 `kb_events` 의 것이지 여기가 아니다
- **`doc_type` enum 에서 `readme` 를 빼지 않는다.** enum 은 [data-model.md](../docs/data-model.md) 가 소유하고,
  ingest 가 루트 README 에 경로 기준으로 그 값을 부여한다. 선언하는 파일이 없어졌을 뿐 값은 살아 있다

### 문서 게이트는 반대 방향도 본다

검사 3(색인 대상은 front matter 를 갖는다)에 루트 `README*` 예외를 뚫는다. **예외만 뚫고 끝내지 않는다** —
새 검사가 **루트 `README*` 에 front matter 가 있으면 실패**시킨다.

**`AGENTS.md`·`CLAUDE.md` 를 색인하지 않는지 보는 기존 양방향 검사와 같은 이유다.** 한쪽만 보면 0건이 정상인지
버그인지 구분할 수 없다. 예외를 뚫어 놓고 반대 방향을 안 보면, 누군가 편의로 front matter 를 되살렸을 때
게이트가 초록불로 통과시키고 GitHub 첫 화면에 표가 돌아온다.

- 예외는 **루트 한정**이다. `docs/README.md` 같은 사본은 `docs/` 패턴에 걸리므로 여전히 front matter 가 필수다
- 색인 대상에 루트 `README*` 가 **하나도 없으면 실패**한다. 그렇지 않으면 D9 패턴이 깨졌을 때
  새 검사가 "볼 것이 없어서 통과"로 조용히 죽는다
- **고장 주입이 같은 변경에 따라온다.** 지금까지 검사 3 에 대한 주입은 하나도 없었다 —
  예외를 너무 넓게 뚫어도 아무도 비명을 지르지 않는 상태였다
- 게이트 출력의 `doc_type` 분포에서 `readme` 두 건이 빠진다. **게이트가 유도 규칙을 복제해서 채우지 않는다** —
  ingest 와 게이트에 같은 규칙이 두 벌 생기면 그것이 곧 낡는 사본이다. 대신 면제된 파일 목록을 그대로 출력해 드러낸다

### D9 는 바뀌지 않는다

**루트 `README*` 는 여전히 색인 대상이다.** 검색으로 찾히고, `kb_documents` 에 행을 갖고, 첫 ingest 스모크 대상에 그대로 들어간다.
바뀌는 것은 "색인 대상 문서는 front matter 를 갖는다"는 **등식**이지 색인 경로가 아니다.

### D29가 닫지 않는 것

- **Q23 은 닫히지 않는다.** D29 는 네 필드를 *어디서* 얻는지만 정했다. `draft`·`superseded`·`stale` 을 **언제** 붙이는지는
  여전히 어느 문서에도 없다. 그 결과 루트 README 는 이제 **영원히 `current`** 다 — 해결한 것이 아니라 받아들인 것이다 (D24 선례)
  → **D61 이 닫았다** — `status` 넷의 조건과 두 증거 키를 정했다
- **`title` 이 두 README 에서 같아진다.** v1 에는 소비자가 없어 지금 비용이 0 이지만, 문서 목록 UI 가 생기면
  같은 제목의 줄이 둘 나온다. 그때 `path` 를 함께 보여 주는 것으로 충분한지 다시 본다
- **다른 렌더러는 확인하지 않았다.** `gh api` 와 github.com 웹만 봤다. GitLab·Gitea·로컬 뷰어가 front matter 를
  어떻게 다루는지는 이 결정의 근거가 아니다
- ~~**ingest 는 아직 없다 (5단계)**~~ — 5단계가 구현되면서 유도 규칙이 실제로 돈다.
  게이트 말고도 `scripts/check-index-parity.mjs` 가 두 목록을 대조한다
- ~~두 README 가 갈라지는 것을 막는 검사는 여전히 없다~~ → **검사 16 이 그 자리를 채웠다** (2026-09-03)
- **Q22** (`kb_documents.repo` 의 의미) 는 이 결정과 무관하게 열려 있다
  → **D60 이 닫았다** — v1 은 `''` 로 고정하고 그것이 규칙이 된다

## D30 — ingest 의 결정론(확장자 · 해시 · `commit_sha` · 삭제 · 청크) (2026-09-01 확정)

| ID | 선택 | 결정 내용 | 닫은 질문 |
|---|---|---|---|
| D30 | A | `.md` 만 · 정규화한 텍스트의 SHA-256 · `commit_sha` 는 비운다 (→ 2026-12-21 D88 이 채운다 — 행을 마지막으로 쓴 run 의 커밋) · 전체 스캔이 곧 삭제 판정 · 헤딩 다음 블록 경계로 청크 | Q6 |

**같은 커밋을 두 OS 에서 색인하면 문서 전부가 `변경`으로 판정된다.** 이 저장소의 마크다운은
인덱스가 LF 이고, `core.autocrlf=true` 로 꺼낸 Windows 작업 트리에서는 CRLF 다 — `.gitattributes` 가 `*.py`·`*.sql`·`*.yml` 은 LF 로 고정하는데
`*.md` 에는 규칙이 없다. 그런데 D9 색인 대상이 정확히 그 `*.md` 다.
`해시 비교 후 변경분만`([service-and-mcp.md](../docs/service-and-mcp.md) §색인)이라는 계약이
무엇의 해시인지 정하지 않은 채로 있으면, 리눅스 컨테이너에서 한 번 색인하고 Windows 호스트에서
한 번 돌리는 것만으로 매번 전량 재색인이 된다. 청크도 임베딩도 다시 만든다.

### 실측 — 줄끝과 git

```text
$ git ls-files --eol README.md docs/plan.md adr/0001-v1-stack-decisions.md
i/lf    w/crlf  attr/                   README.md
i/lf    w/crlf  attr/                   docs/plan.md
i/lf    w/crlf  attr/                   adr/0001-v1-stack-decisions.md

$ sha256sum README.md                 # 작업 트리 그대로
18ede5ad3e1d23666a5d621e707b3148351740ac89a12690036ece16936de4e7
$ tr -d CR < README.md | sha256sum    # CRLF -> LF
18be401ed7d53f95a85f145e62412a5bfcfa784a7a2800e0e8f076aa0f983f85

$ docker run --rm python:3.12-slim sh -c "command -v git || echo NO-git-binary"
NO-git-binary
```

같은 커밋의 같은 파일이 **두 해시**를 갖는다. 그리고 색인이 도는 이미지(`python:3.12-slim`)에는
git 이 없다 — `.dockerignore` 가 `.git` 을 이미지에서 빼고 `uv.lock` 에 git 라이브러리도 없다.

### 실측 — 이 규칙으로 이 저장소를 자른 결과

```text
파일                                    청크    최대   >1200   hp=NULL
adr/0001-v1-stack-decisions.md            49    1042       0         0
docs/conventions.md                        9    1330       1         0
docs/data-model.md                         9    1068       0         0
docs/open-questions.md                    10    1076       0         0
docs/plan.md                              14    1192       0         0
docs/service-and-mcp.md                   13    1030       0         0
docs/skills/sillok-storage/SKILL.md        8     556       0         0
docs/spec.md                              12     641       0         0
README.ko.md                              13    1116       0         1
README.md                                 14    1195       0         1
합계                                     151    1330       1         2

중앙값 408자 · 평균 489자 · 최소 20자 · 200자 미만 35
D9 경로 아래 비-.md 파일 0 · 최장 코드 펜스 999자 · 최장 표 1330자 · 최장 줄 357자
```

### D30 선택지

| ID | A | B | C | 버린 이유 |
|---|---|---|---|---|
| D30 확장자 | `.md` 만 | D9 경로의 모든 파일 | 확장자 목록을 설정으로 | B는 이미지·잠금 파일까지 문서로 만들고 `to_tsvector` 에 이진 잡음을 넣는다. C는 D19 가 "색인 경로는 플래그가 아니다"로 이미 닫은 문을 확장자로 다시 연다 |
| D30 해시 | 정규화 후 SHA-256 | 원문 바이트 그대로 | git blob 해시(SHA-1) | B는 위 실측 그대로 OS 마다 다른 값을 낸다. C는 git 자신의 eol 정규화에 딸려 있어 체크아웃마다 달라지고, 재현하려면 `.gitattributes` 해석을 다시 구현해야 한다 |
| D30 `commit_sha` | 비운다 | HEAD 를 읽는다 | 파일별 마지막 커밋 | B·C 둘 다 이미지에 git 을 넣거나 의존성을 더해야 하고(D28 재빌드), **dirty 트리에서는 거짓말이다** — 해시하는 것은 디스크의 내용인데 붙이는 것은 커밋된 내용의 이름이다. C는 파일마다 git 을 한 번씩 더 돈다 |
| D30 삭제 | 전체 스캔 + 물리 삭제 | 소프트 삭제 컬럼 | 변경 목록만 받고 삭제하지 않는다 | B는 컬럼을 더해야 하고, 문서 인덱스는 Git 에서 언제든 다시 만들 수 있어 원장이 아니다. C는 사라진 파일이 인덱스에 영원히 남아 **검색이 조용히 옛것을 돌려준다** |
| D30 청크 | 헤딩 → 블록 채우기, 블록은 안 쪼갠다 | 고정 문자 수 + overlap | 토큰 수 기준 | B는 코드 펜스와 표를 한가운데서 자른다 — 실측 최장 표가 1330자라 실제로 잘린다. C는 토크나이저 의존성을 v1 에 들이고, D2 모델을 바꾸면 경계까지 바뀐다 |

### 1. 무엇을 먹는가 — `.md` 하나

- **D9 경로 안에서 이름이 `.md` 로 끝나는 파일만 먹는다.** 대소문자를 접지 않는다.
- `scripts/check-layout.mjs` 의 `endsWith` 검사와 **글자까지 같게** 둔다.
  게이트와 ingest 가 다른 집합을 보면 "게이트는 초록인데 색인은 비어 있는" 부류가 생긴다.
- **확장자 필터의 정본은 이 결정이고 그 파일이 사본이다.** 아래 `이 값들이 복제된 위치` 표에
  그 파일을 더한다. 규칙이 두 벌인 것보다 나쁜 것은 어느 쪽이 정본인지 안 적는 것이다.
- 그래서 `docs/skills/**` 아래 이미지·JSON·예제 파일, 확장자 없는 `README` 는 색인되지 않는다.
  `.env.example` 은 애초에 D9 경로 밖이다. `.markdown`·`.mdx` 를 더하지 않는다 —
  지금 0건이고, 더하는 순간 게이트와 갈라진다.
- **건너뛰는 디렉터리 목록에는 들어가지 않는다** — 게이트의 walk 와 같다. 목록은 **D47** 이 소유한다
  (그날은 `.git` 과 `node_modules` 둘이었고, D47 이 가상환경과 캐시를 더했다).
- **심볼릭 링크는 따라가지 않는다.** workspace 밖을 가리키는 링크 하나가 D9 경로를 무의미하게 만든다.
  → **2026-09-26**: 디렉터리 링크도 같고, 최상위 `docs`·`adr` 자체가 링크여도 `symlink` 으로 싣는다.
  예전에는 경로 판정(`docs/` 접두)에 걸리지 않아 **조용히 사라졌고** 그 아래 행이 전부 지워졌다.
  스캔 걸음은 재귀하지 않고(깊은 나무가 경로 없는 `RecursionError` 였다) D9 디렉터리 밖으로 내려가지 않는다 —
  색인 집합은 같고, 뿌리의 읽을 수 없는 디렉터리 하나가 run 을 실패시키지 않는다
- **파일 크기 상한을 두지 않는다.** 상한을 두면 "무엇이 잘리는가"를 다시 정해야 하고(D23),
  D9 경로가 이미 사람이 쓴 문서로 범위를 좁히고 있다.
- **먹지 않은 파일은 조용히 사라지지 않는다.** D9 경로 안에서 제외한 것은
  `skipped[]`(경로 + 이유)로 응답과 CLI 출력에 실린다. 이유는 `not-md` 와 `symlink` 둘뿐이다.
  → **D70 이 셋째 `not-regular`(FIFO·소켓·장치)를 더했다** → **D88 이 넷째 `submodule` 을 더했다**
- **제외(skip)는 삭제 후보가 아니다.** 삭제 판정은 `.md` 인데 사라진 것만 본다.
  이 한 줄이 없으면 파일 하나를 심볼릭 링크로 바꾸는 것만으로 그 문서가 인덱스에서 지워진다.
  → **2026-09-26**: 링크로 건너뛴 경로 **아래**의 행도 지우지 않는다 — `path` 가 `링크 + '/'` 로 시작하는 행이다.
  디렉터리를 링크로 바꾸는 것만으로 그 아래 문서가 지워졌다. 이 줄이 막던 것의 한 층 위다.
  `not-md`·`not-regular` 는 그 경로 하나만 지킨다 — 디렉터리가 아니라서 아래가 없다
- **`path` 는 workspace 루트 기준 상대 경로이고 구분자는 슬래시다.** 선행 `./` 를 붙이지 않고
  Windows 의 역슬래시를 슬래시로 바꾼다. 그러지 않으면 같은 레포가 OS 마다 다른 문서 정체성을 갖는다
  (`UNIQUE (project, repo, path)`).
- **스캔 순서는 `path` 의 UTF-8 바이트 오름차순이다.** 파일시스템이 주는 순서에 기대지 않는다.
- **`repo` 에는 값을 넣지 않는다** — DDL 기본값 그대로다. Q22 는 그대로 열려 있다.
  → **D60 이 닫았다** — 비워 두는 것이 곧 규칙이 됐다

### 2. `content_hash` — 정규화한 텍스트의 SHA-256

- 파일 바이트를 **UTF-8 로 디코드한다.** 실패하면 그 파일만 건너뛰지 않고 **run 을 실패로 끝낸다** —
  조용히 빠진 문서는 검색 0건과 구분되지 않는다.
  → **2026-12-23 D98 ①**: run 은 나머지를 계속하고 `partial` 로 끝난다 — 빠진 문서는 응답과 `kb_status` 가 말한다. 아래의 "run 이 실패한다" 도 같다
  → **2026-09-26**: 본문에 NUL(U+0000)이 있어도 같다 — UTF-8 로는 멀쩡하지만 `text` 가 담지 못한다.
  넘기면 청크 INSERT 가 경로 없는 오류로 터졌다. `DecodeFailed`(경로 포함)이고 벗기지 않는다 — 해시가 바뀐다.
  skip 으로 두지 않는다 — skip 은 삭제 후보가 아니라 옛 청크가 `ok` 인 채 검색에 남는다
  → **D70**: 이름이 유니코드로 담기지 않는 `.md` 도 같다 — 경로는 표시형(D32)으로 싣고 run 이 실패한다
- 정규화는 둘뿐이다: **선행 BOM(U+FEFF) 제거**, **CRLF 와 홀로 있는 CR 을 LF 로.**
  그 밖에는 아무것도 하지 않는다 — 후행 공백을 다듬지 않고 마지막 개행을 더하지도 빼지도 않는다.
- BOM 을 먼저 벗기는 것은 게이트의 front matter 정규식이 선행 BOM 을 허용하기 때문이다(D29).
  벗기지 않으면 같은 문서를 게이트는 읽고 ingest 는 못 읽는다.
- **`content_hash` = 그 텍스트를 UTF-8 로 다시 인코드한 바이트의 SHA-256, 소문자 16진 64자.**
- **해시는 본문만의 함수다.** `path`·`project`·`commit_sha` 를 섞지 않는다 —
  섞으면 체크아웃 한 번이 전 문서를 변경으로 만든다.
- 해시 대상은 **front matter 를 포함한 전문**이다. `doc_type` 이 바뀌면 헤더도 갱신돼야 한다.
- **변경 판정의 근거는 `content_hash` 하나다.** `source_mtime` 도 파일 크기도 쓰지 않는다 —
  mtime 은 클론할 때마다 새로 찍힌다.
- 해시가 같으면 그 문서에 아무 쓰기도 하지 않는다. 그래서 `indexed_at` 은 "마지막으로 스캔한 시각"이 아니라
  **"마지막으로 내용이 바뀌어 다시 색인한 시각"** 이다.
  → **D71**: 유도 규칙의 판(`rules_version`)이 낡은 행은 예외다 — 메타와 청크를 다시 만들되 `indexed_at` 은 그대로다
  → **2026-12-21 D88 ④**: 판이 낡지 않았고 행의 커밋이 새 커밋의 조상이 아닌 행도 예외다 — `commit_sha` · `source_mtime` 만 새 커밋의 것으로 바꾸고 청크 · `indexed_at` 은 그대로다 (판이 낡았으면 D71 이 먼저다)
- 해시가 다르면 문서 행을 `INSERT … ON CONFLICT (project, repo, path) DO UPDATE` 로 갱신하면서
  **`indexed_at = now()` 를 명시한다.** `DEFAULT now()` 는 INSERT 에만 걸린다 —
  빠뜨리면 최초 색인 시각으로 굳는다. 이 upsert 형태 자체가 계약이다:
  D21 의 `CONFLICT` 표가 바로 그 upsert 를 근거로 이 표면을 `CONFLICT` 에서 뺐다.
- `source_mtime` 에는 스캔 시점의 파일 mtime 을 **UTC 로** 넣는다(→ 2026-12-21 D88 ④ — 그 run 의 커밋의 committer 시각이다). 컬럼이 `timestamptz` 라
  naive datetime 을 넣으면 세션 시간대로 해석돼 환경마다 값이 달라진다(D23 결정성 선례).
  **판정에 쓰지 않는 진단값이다.**
- `token_count` 는 문서·청크 둘 다 **NULL 로 둔다.** 토크나이저를 v1 에 들이지 않는다.
- **디코드 실패의 시점.** 읽기·해시·청크는 파일 하나 안에서 끝나고 그 뒤에 트랜잭션이 열린다(D32).
  따라서 디코드 실패는 그 파일에 아무것도 쓰기 전에 일어나고, **앞선 파일은 이미 커밋돼 있다.**
  그 run 은 `failed` 로 끝나고 **삭제 반영을 하지 않는다** — 못 읽은 파일과 사라진 파일을 구분할 수 없다.
  → **2026-12-23 D98 ②**: 구분한다 — 커밋 트리에서 읽으므로(D88) 스캔이 본 경로는 읽지 못해도 있는 문서다. 삭제를 반영한다

### 3. `commit_sha` — v1 은 채우지 않는다

> → **2026-12-21** D88 ④ 가 이 절을 뒤집었다 — 원천은 커밋의 blob 이므로 아래의 "없는 사실" 이 생기지 않는다.
> 두 컬럼 모두 채운다. 아래는 그 전의 근거로 남긴다.

- **ingest 는 `commit_sha` 를 채우지 않는다.** `kb_documents.commit_sha` 는 INSERT 컬럼 목록에 넣지 않아
  DDL 기본값인 빈 문자열로 남고, `kb_ingest_runs.commit_sha` 는 NULL 이다.
- `kb_documents.commit_sha` 는 `NOT NULL` 이라 **NULL 이 애초에 허용되지 않는다.** 빈 문자열이 곧 부재다.
  두 컬럼이 부재를 다르게 적는 것은 DDL 이 이미 그렇게 정한 것이고, 맞추려면 새 마이그레이션이다 — 하지 않는다.
- 바인드 마운트(`docker-compose.yml` 의 `.:/workspace:ro`)에는 `.git` 이 들어오지만 읽을 도구가 없다.
  `.git/HEAD` 를 손으로 파싱하는 것은 packed-refs·worktree·얕은 클론까지 git 을 다시 구현하는 일이다.
- **더 큰 이유는 정확성이다.** ingest 가 해시하는 것은 디스크의 내용이고 HEAD 가 가리키는 것은 커밋된 내용이다.
  둘이 다를 때 `commit_sha` 를 붙이면 "그 커밋에 이 내용이 있었다"는 **없는 사실**을 만든다.
- 소비자도 아직 없다. `search_docs` 응답의 `commit_sha` 는 6단계에서 생기고 **v1 내내 빈 문자열로 나간다.**
  필드를 지우지 않는다 — 계약이고, 값이 생기면 채우는 자리다.

### 4. 삭제된 파일 — 전체 스캔이 곧 삭제 판정이다

- **`sillok ingest` 는 언제나 전체 스캔이다.** 스캔이 만든 `path` 집합이 그 `(project, repo)` 의 전부다.
- DB 에 있고 스캔에 없는 행은 **물리 삭제**한다. 청크는 FK 의 `ON DELETE CASCADE` 가 따라 지운다.
  소프트 삭제를 쓰지 않는다 — 그 컬럼이 없고, 문서 인덱스는 Git 에서 언제든 다시 만들 수 있다.
- **스캔 결과가 0건이면 아무것도 지우지 않고 run 을 실패로 끝낸다.** `--workspace` 를 잘못 준 한 번이
  그 project 의 문서 인덱스를 통째로 지우는 것이 이 결정의 유일한 파국이고, 0건 가드가 그것을 막는다.
  게이트의 검사 1 과 같은 논리다 — 색인 대상 0건은 정상이 아니라 신호다.
- 문서를 정말 전부 지운 커밋을 색인해도 그때 실패한다. 받아들인다 — 사람이 판단할 자리다.
- **0건 가드는 전체 오지정만 막는다.** `.md` 가 하나라도 있는 잘못된 workspace 는 나머지를 전부 지운다.
  그래서 삭제 수를 다른 카운터에 접어 두지 않고 **`files_deleted` 로 따로 센다** — 아래 §6.
- 재색인(해시가 다른 문서)은 **문서 행을 유지한 채** 청크를 `DELETE FROM kb_chunks WHERE document_id = …`
  로 지우고 다시 넣는다. `ON DELETE CASCADE` 는 문서 행이 지워질 때만 발화한다 —
  재색인 경로에서는 발화하지 않는다. 이것이 `(project, repo, path)` 단위 재색인의 실제 모양이다.
- 순서를 못 박는다: **스캔 → `path` 오름차순으로 문서 upsert → 마지막에 삭제.**
- **`POST /v1/ingest` 는 변경 파일 목록을 받지 않는다.** 본문은 CLI 의 인자와 같다 —
  `project` 필수, `workspace` 선택(→ 2026-12-21 D89 ④ 가 `force` 를 더한다. CLI 의 `--project` 만 선택이다 — D90 ⑤). 부분 목록에서는 "목록에 없다"가 *안 바뀌었다*인지 *사라졌다*인지
  구분되지 않아 삭제 판정이 성립하지 않는다. [service-and-mcp.md](../docs/service-and-mcp.md) §색인의
  옛 한 줄을 이 결정이 좁힌다. **옛 문구는 게이트의 `RETIRED` 에 등록한다.**

### 5. 청크 경계 — 헤딩이 자르고 블록이 지킨다

- 단위는 **문자**다. 파이썬 `str` 의 길이, 즉 유니코드 코드포인트이고 한글 한 글자가 1 이다.
- **front matter 는 청크 본문에서 뺀다.** 네 값은 이미 `kb_documents` 컬럼이고(D29),
  남기면 모든 문서의 첫 청크가 같은 키워드를 갖는다. 해시는 전문이고 청크는 그 나머지다.
- **1차 분할은 ATX 헤딩이다.** 코드 펜스 밖의 `#` 로 시작하는 줄에서 자른다.
  setext 제목(밑줄식)은 제목으로 보지 않는다 — front matter 를 뗀 자리와 수평선이
  줄 스캐너에서 제목처럼 보이는 것을 막는다.
- 헤딩 줄 자체는 `content` 에 넣지 않는다 — `heading_path` 가 갖고, `tsv` 생성식이
  헤딩과 본문을 이어 붙이므로 검색에서 잃는 것이 없다. 넣으면 제목 토큰이 두 번 들어간다.
- `heading_path` 는 그 절까지의 헤딩을 상위부터 ` > ` 로 이은 것이다. 첫 헤딩 앞 서두는 NULL 이다.
  헤딩 텍스트에서 인라인 마크업을 벗기는 규칙은 D29 가 `title` 에 정한 것과 같다.
  **레벨을 건너뛰면 빈 칸을 채우지 않고 스택에 그대로 쌓는다** — 없는 제목을 만들지 않는다.
  길이 상한을 두지 않는다. 형식의 정본은 [service-and-mcp.md](../docs/service-and-mcp.md) 다.
- **2차 분할은 블록 채우기다.** 블록은 빈 줄로 구분되는 연속 줄 뭉치이고, 코드 펜스는 안에 빈 줄이 있어도
  한 블록이다. 절의 블록을 순서대로 담다가 **1200자**를 넘으면 새 청크를 시작한다.
  담은 것이 있는데 다음 블록을 더하면 상한을 넘을 때는 **그 블록 앞에서 끊는다.**
- **블록은 쪼개지 않는다. 다만 천장이 있다.** 블록 하나가 **4000자**를 넘으면 그 안에서 줄 경계로 나눈다.
  줄 하나가 그것마저 넘으면 **그 줄은 그대로 한 청크가 된다** — 문자 단위로 자르는 경로는 만들지 않는다.
  실측 최장 줄은 357자이고 최장 블록은 1330자라 오늘은 어느 쪽도 걸리지 않지만,
  천장이 없으면 거대한 코드 펜스 하나가 핵심 불변식("질의당 토큰은 거의 고정")을 깬다.
- **하한을 두지 않는다.** 헤딩 우선이면 짧은 절이 흔하다 — 위 실측에서 중앙값 408자, 200자 미만이 35 다.
  짧은 청크를 이웃과 합치면 `heading_path` 가 어느 절의 것인지 모호해진다.
- **overlap 을 두지 않는다.** 경계가 언제나 헤딩이거나 빈 줄이라 문장이 잘리지 않는다.
  overlap 은 문장 중간을 자를 때의 손실을 메우는 장치이고, 여기서는 같은 문단을 두 번 임베딩해
  비용만 늘리며 같은 문서의 인접 청크가 함께 걸리는 문제(Q8, 6단계)를 키운다.
- 앞의 두 줄이 [data-model.md](../docs/data-model.md) 의 권장 청크 줄을 좁힌다.
  그 줄은 권장이고 이 결정이 계약이다 — 하위 문서를 이 결정에 맞춘다.
- `chunk_idx` 는 문서 안 등장 순서로 0부터다. `UNIQUE (document_id, chunk_idx)` 를 그대로 쓴다.
- 본문이 비어 있는 절은 청크를 만들지 않는다. 문서 전체가 헤딩뿐이면 `kb_documents` 행만 남고 청크는 0 이다.
- **`tsv` 는 INSERT 컬럼 목록에 넣지 않는다.** `GENERATED ALWAYS … STORED` 라 쓰려 들면 오류다.

### 6. 응답과 카운터

[service-and-mcp.md](../docs/service-and-mcp.md) §색인은 8개 엔드포인트 중 **유일하게 응답 예시가 없는 자리**였다.
이 결정이 채운다. Service 함수는 같은 dict 를 돌려주고 CLI 는 그것을 한 줄로 찍는다.

그 예시의 전문은 [service-and-mcp.md 의 색인](../docs/service-and-mcp.md#색인)이 소유한다 — 여기에 사본을 두지 않는다 (감사 F042).

- `files_seen` 은 스캔이 본 `.md` 수다. `skipped` 는 여기에 포함하지 않는다.
- `files_changed` 는 새로 넣은 것 + 해시가 다른 것이다. **삭제는 포함하지 않는다** — `files_deleted` 가 센다.
  → **D71**: 판만 낡아 다시 만든 문서도 세지 않는다 — 그 청크는 `chunks_upserted` 가 센다
- `chunks_upserted` 는 이번 run 이 INSERT 한 청크 수다. 지운 청크는 세지 않는다.
- `chunks_embedded`·`chunks_pending` 은 D31 이 소유한다. → 2026-12-20 D86 이 응답에서 뺐다.
- `commit_sha` 는 v1 내내 빈 문자열이다 (D30 §3). → 2026-12-21 D88 ④ — 그 run 의 커밋이다.
- **`files_deleted` 는 `kb_ingest_runs` 의 새 컬럼이다.** `migrations/003_ingest_counters.sql` 에
  `ADD COLUMN IF NOT EXISTS` 로 더한다 (D17 멱등). [data-model.md](../docs/data-model.md) 를 먼저 고친다.
  `002` 를 고치지 않는 이유는 러너가 적용 이력을 갖지 않고 매 기동마다 전부 재실행하기 때문이다 —
  이미 테이블이 있는 DB 에서는 `002` 를 고쳐도 조용히 무시된다.
- `skipped[]` 는 응답에만 있다. 컬럼으로 만들지 않는다.

### 7. front matter 파싱 — D29 가 규칙만 정하고 파서를 정하지 않았다

- `docs/**`·`adr/**` 는 front matter 를 읽는다(D29). 파서는 게이트와 같은 것으로 못 박는다 —
  세 줄표로 여닫는 블록을 잡고, 그 안에서 **첫 콜론 앞이 키, 뒤가 값**이며 값은 주석 표시 이후를 떼고
  앞뒤 공백을 벗긴 문자열이다. 따옴표를 벗기지 않는다(실측: 0건).
  → **2026-12-24 D106**: 어느 블록이 front matter 인지는 ingest 가 더 좁게 본다 — 키를 읽는 법은 그대로 같다
  → **2026-12-23 D98 ⑤**: `doc_type` · `status` 만 감싼 한 쌍을 벗긴다
- 읽는 키는 `title`·`doc_type`·`status`·`module` 넷뿐이다. 나머지 키는 무시한다.
  **빈 값과 `null` 은 NULL 로 넣는다** — 색인 대상 문서가 전부 `module: null` 이라 이 한 줄이 없으면
  문자열 `"null"` 이 들어간다.
  → **2026-09-26**: `~` 는 NULL 이 아니다 — 코드가 적힌 적 없는 `~` 까지 접고 있었다(감사 F020). 게이트도 접지 않는다
- **`doc_type`·`status` 가 taxonomy 밖이면 서비스가 거절한다.** DDL CHECK 를 더하지 않는다 — D25 그대로다.
  → **2026-12-23 D98 ⑤**: 거절하지 않고 적힌 값을 싣는다. taxonomy 는 이 저장소의 게이트와 검색 필터가 지킨다
- front matter 가 없으면 DDL 기본값을 쓰고 `title` 은 D29 의 첫 H1 규칙으로 유도한다.
  이 저장소에서는 게이트가 먼저 막지만, D5 가 말하는 다른 project 에서는 없는 것이 정상이다.
  → **2026-09-26**: 코드는 front matter 가 있어도 `title` 이 비면 H1 으로 채웠고, front matter 안의 `# 주석` 줄까지 훑었다
  (감사 F020). **front matter 가 없을 때만, 본문에서** 찾는다. 있는데 `title` 이 비면 NULL 이다.
  루트 `README*` 는 front matter 를 갖지 않지만(D29) 다른 project 의 README 에 있으면 그 뒤에서 H1 을 찾는다

### 어겨지면 무엇이 비명을 지르는가

| 규칙 | 어겨지면 | 무엇이 무는가 |
|---|---|---|
| 확장자 `.md` | 게이트와 다른 집합을 색인한다 | **없다** — 5단계가 게이트 목록과 대조하는 검사를 만든다 |
| 정규화 후 해시 | OS 마다 전량 재색인 | **없다** — 5단계가 두 줄끝의 해시가 같은지 단언한다 |
| 0건 스캔 가드 | 잘못된 workspace 한 번이 인덱스를 지운다 | 5단계 DB 검사 (빈 디렉터리로 부르면 `failed`) |
| `path` 구분자 | 같은 레포가 OS 마다 다른 문서가 된다 | 5단계 검사가 역슬래시를 넣고 결과를 본다 |
| skip 은 삭제 후보가 아니다 | 심볼릭 링크로 바꾸면 문서가 지워진다 | 5단계 DB 검사 |
| 링크 아래도 삭제 후보가 아니다 | 디렉터리를 링크로 바꾸면 그 아래 문서가 지워진다 | 5단계 DB 검사 (2026-09-26) |
| front matter `null` → NULL | `module` 에 문자열 `"null"` 이 들어간다 | 5단계 검사 |
| 청크 천장 4000자 | 임베딩 요청 하나가 무한히 커진다 | 5단계 검사 (합성 입력) |
| `heading_path` 구분자 | 6단계 응답이 형식을 잃는다 | **없다** — 소비자가 6단계에 생긴다 |

D28 이 정한 대로, **통과 출력만으로는 규칙이 살아 있는지 알 수 없다.** 위 표에서 "없다"로 남은 셋은
5단계 구현이 검사를 만들 자리이고, 만들지 않으면 그 자체가 결함이다.

> **2026-09-16 전수 대조: 그 셋은 다 생겼다.** 확장자는 `check-index-parity.mjs` 가 게이트 목록과
> 맞추고, 줄끝 해시는 호스트와 DB 양쪽에 있으며, `heading_path` 구분자는 6단계 소비자와 함께 왔다.
> 표의 `없다` 는 *그때* 없었다는 뜻이고 지금은 아니다 — 이 표를 지도로 읽는 사람을 위해 적는다.

### 기존 결정과 충돌하는가

- **D9 는 바뀌지 않는다.** 확장자 필터는 D9 경로 *안*에서 거르는 규칙이지 경로 목록이 아니다.
  다만 게이트의 "D9 는 확장자·대소문자를 가리지 않는다" 주석과 틈이 생긴다 —
  D9 **경로 판정**은 여전히 가리지 않고, 그 안에서 무엇을 먹는지를 이 결정이 정한다. 주석을 그렇게 고친다.
- **D21 의 `CONFLICT` 는 D32 가 개정한다.** D30 자체는 새 발신 조건을 만들지 않는다 —
  `UNIQUE (project, repo, path)` 충돌은 upsert 로 접힌다.
- **D25 를 뒤집지 않는다.** enum 검증은 서비스에 두고 DDL 에는 아무것도 더하지 않는다.
- **D19·D20 의 CLI 계약을 넓히지 않는다.** 인자는 `--project` 와 `--workspace` 둘뿐이다.
  `--commit-sha`·`--paths`·`--since` 같은 플래그를 만들지 않는다.
- **`002` 를 고치지 않는다.** 새 컬럼은 `003` 이고 `ADD COLUMN IF NOT EXISTS` 라 멱등이다(D17).
  새 환경변수도 없고, 이 결정이 요구하는 것은 표준 라이브러리의 `hashlib` 과 `pathlib` 뿐이다.

### D30이 닫지 않는 것

- **`commit_sha` 가 비어 있는 것을 아무도 탐지하지 못한다.** 빈 값이 정상값이라 결함과 구분되지 않는다.
  채우기로 하는 결정이 그때 함께 정한다. 그때 `kb_documents` 와 `kb_ingest_runs` 의
  부재 표기 비대칭도 같이 본다
- **유니코드 정규화(NFC/NFD)를 정하지 않았다.** 같은 글자를 다르게 인코딩한 두 파일은 다른 해시를 갖는다.
  macOS 체크아웃에서 한글이 NFD 로 오는 것이 알려진 경로다. 관측되면 그때 정한다
- **해시 알고리즘을 바꾸면 전 문서가 변경으로 판정된다.** 알고리즘 이름을 어디에도 저장하지 않으므로
  바꾸는 결정이 전량 재색인을 함께 적어야 한다
- **전체 스캔의 비용을 재지 않았다.** 지금은 파일 열 개다. 수천 개가 되면 변경 목록 모드가 다시 후보가 되고,
  그때 삭제 판정을 어떻게 유지할지가 그 결정의 숙제다
  → **D47 이 그 전제를 뒤집었다** — 비용은 2026-09-02 에 쟀고(Q31), 그것을 정하는 것은
  색인 대상 수가 아니라 workspace 나무의 크기였다. `파일 열 개` 는 그래서 잘못된 자이고
  그 수도 이제 아니다 (개수는 게이트가 센다). D47 은 전체 스캔을 유지한 채 건너뛰는 목록을 늘렸다 —
  **변경 목록 모드는 D47 이 다룬 적이 없다.** 그것은 이 문단이 남겨 둔 그대로다
- **확장자 없는 `README` 는 조용히 색인되지 않는다.** 오늘 존재하지 않고 게이트도 같은 이유로 검사하지 않는다.
  게이트가 D9 경로 안의 *색인되지 않는 파일*을 목록으로 출력하게 하는 것이 다음 후보다
  (D29 가 면제 목록에 쓴 방식)
  → **그 후보는 들어왔다.** 게이트가 `색인 제외` 줄로 D9 경로 안의 먹지 않은 파일을
  사유(`not-md`·`symlink`)와 함께 출력한다 — 실패가 아니라 출력이다. → **D70 이 셋째 `not-regular` 를 더했다**
  확장자 없는 `README` 가 생기면 이제 조용히 빠지지 않는다
- **`token_count` 는 v1 내내 NULL 이고 `commit_sha` 는 v1 내내 빈 문자열이다.** 네 컬럼이 정의만 있고 값이 없다 (→ 2026-12-21 D88 ④ 가 `commit_sha` 둘을 채운다)
- **Q22 는 열려 있다.** `repo` 를 비워 두는 것은 의미를 정한 것이 아니라 정하지 않기로 한 것이다.
  삭제 판정의 범위가 그 컬럼에 걸려 있으므로, Q22 를 닫는 결정은 기존 행을 어떻게 옮길지 함께 정해야 한다
  → **D60 이 그 문장을 뒤집었다** — 비워 두는 것이 결정이다
- **D22 가 남긴 숙제는 줄었을 뿐 닫히지 않았다** — `test` 이미지에 `docs/`·`adr/` 가 없다는 것.
  이 결정의 규칙은 대부분 순수 로직이라 `tmp_path` 로 만든 최소 workspace 트리에서 검사한다.
  작업 트리를 마운트하지 않는다 — 마운트하면 검사가 저장소의 지금 내용에 묶여 문서를 고칠 때마다 깨진다.
  남는 것은 upsert 와 삭제뿐이고 그것은 DB 검사다
  → **그 숙제는 다른 답으로 닫혔다** (D22 `닫지 않는 것`) — 검사가 `tmp_path` 로 자기 workspace 를 만들고,
  이미지에 `docs/`·`adr/` 가 없는 것으로 충분하다
- **[plan.md](../docs/plan.md) §9 의 `docker compose exec api sillok ingest` 가 그대로 도는지 확인하지 않았다.**
  `Dockerfile` 에 가상환경 경로를 PATH 에 넣는 줄이 없고 CMD 는 `uv run --no-sync` 로 우회한다.
  파일을 읽어 안 사실이고 실행해 보지는 않았다. 5단계 구현이 확인할 자리다
  → **2026-09-02 에 실행했고 예상대로 `executable file not found` 로 죽었다.** 같은 날
  `Dockerfile` 의 runtime 스테이지가 `/app/.venv/bin` 을 PATH 에 넣도록 고쳤다 —
  **위 두 줄은 그 이전 상태다.** 지금은 그 명령이 그대로 돌고,
  사실은 [plan.md](../docs/plan.md) §9 가 소유한다

## D31 — 백필은 `sillok ingest` 의 마지막 패스다 (2026-09-01 확정)

> **2026-12-20 D86 이 이 결정의 백필을 걷어냈다.** 임베딩 경로는 이제 없다 — ingest 는 `embedding` 을 읽지도 쓰지도 않고,
> `kb_status` 의 `chunks_without_embedding` 과 ingest 의 `chunks_embedded`·`chunks_pending` 은 응답에서 빠졌다.
> 아래는 그 경로가 있던 동안의 결정과 근거다.

[open-questions.md](../docs/open-questions.md) Q7을 마감한다. 5단계를 막던 셋 중 하나다.

| ID | 선택 | 결정 내용 | 닫은 질문 |
|---|---|---|---|
| D31 | A | 임베딩 경로는 **하나뿐이다.** `sillok ingest` 가 매 run 끝에 그 project 의 `embedding IS NULL` 인 청크를 전부 채운다. 별도 명령도 플래그도 새 컬럼도 만들지 않고, 남은 수를 `kb_status` 가 상시 드러낸다 | Q7 |

**Q7 이 지적한 것은 미래의 위험이 아니라 이미 놓인 함정이다.**
키 없이 한 번 색인하면 `content_hash` 가 같아 다음 run 이 "변경 없음"으로 접고,
나중에 키를 넣어도 그 문서의 벡터는 영원히 NULL 이다.
그리고 그 상태에서 **아무것도 비명을 지르지 않는다** — 명령은 0 으로 끝나고,
검색은 D2 대로 키워드로 결과를 돌려주며, `kb_status` 의 다섯 필드 중 어느 것도 벡터를 보지 않는다.
감사에서 1위였던 부류(도구가 비명을 지르지 않는 결함)이고, D28 이 같은 이유로 마운트를 골랐다.

### 지금 상태 — 코드와 정본 DDL 에서 읽은 사실

```text
kb_chunks.embedding      vector(1536) nullable · 기본값 없음 · 인덱스 없음   data-model.md
kb_chunks.content        text NOT NULL — 청크 본문이 DB 에 그대로 있다        data-model.md
kb_chunks.heading_path   text — tsv 생성식이 쓰는 접두                        data-model.md
키 유무 판정             config 에 이미 있다                                 src/sillok/config.py
kb_status 응답 5필드     documents · chunks · events · last_ingest_at · zero_hit_queries
kb_events.embedding      save_event 의 INSERT 목록에 없다 — 전부 NULL 이다    src/sillok/service.py
```

**두 번째·세 번째 줄이 이 결정을 싸게 만든다.** 본문과 헤딩이 DB 에 남아 있으므로
**백필은 파일을 다시 읽지 않는다.** 워크스페이스도 Git 도 해시도 필요 없다.

### D31 선택지

| A | B | C | D | 버린 이유 |
|---|---|---|---|---|
| ingest 마지막 패스가 `embedding IS NULL` 을 채운다 | 별도 명령 | 전체 재색인 플래그 | `serve` 기동 시 자동 백필 | B는 함정을 **이름만 바꿔 남긴다** — 그 명령을 돌려야 한다는 사실을 모르면 벡터는 여전히 영원히 비어 있고, D19 의 CLI 계약에 없는 명령을 발명한다. C는 텍스트가 그대로인데 청크를 지우고 다시 넣어 `content_hash` 판정을 무의미하게 만들고 `indexed_at` 을 거짓으로 갱신하며, 역시 사람이 플래그를 기억해야 한다. D는 bind 전 기동을 외부 API 지연·요금에 묶고(D17 은 그 자리에 마이그레이션만 둔다), `--project` 가 없어 무엇을 채울지 정할 수 없다 (D5) |

### 세부 규칙

- **경로가 하나다.** ingest 는 (1) 스캔·해시·청크·`tsv` 를 쓴 뒤
  (2) 그 project 의 `embedding IS NULL` 인 청크를 채운다.
  새 청크도 그 순간 NULL 이므로 같은 패스가 집는다.
  **"최초 임베딩"이라는 두 번째 경로를 만들지 않는다** — 경로가 둘이면 입력 텍스트가 갈라져도 아무도 모른다.
  갈라질 수 없게 만드는 것이 이 선택의 핵심이다
- **입력 텍스트는 SQL 안에서 만든다.** 백필의 SELECT 가
  `coalesce(heading_path,'') || ' ' || content` 를 **서버에서** 계산해 그 문자열을 그대로 임베딩에 넘긴다.
  `kb_chunks.tsv` 생성식과 **같은 식**이라 벡터와 키워드가 같은 것을 본다.
  두 컬럼을 따로 SELECT 해 파이썬에서 이어 붙이면 같은 규칙의 **세 번째 사본**이 생기고,
  아래 검사가 DDL 과 테스트만 비교하게 되어 파이썬 쪽 이탈을 못 문다
- 그 식은 이제 두 곳에 있다 — DDL 과 백필 SELECT. **어긋나면 무엇이 비명을 지르는가:**
  DB 검사가 전 청크에 대해 `to_tsvector('simple', <백필 SELECT 의 식>) = tsv` 를 단언한다
- **대상은 run 의 `--project` 전체다.** 이번 run 에서 파일이 하나도 안 변해도 채운다.
  그것이 Q7 을 닫는 방식이다 — 키를 넣은 뒤 **평소 명령을 그대로 다시 돌리면** 채워진다.
  새로 기억할 것이 없다
- 다른 project 는 건드리지 않는다. 자기 인자 밖의 행을 고치는 명령은 조용한 부작용이다.
  `repo`·`path` 단위로 좁히는 플래그도 만들지 않는다 — D19 의 인자 목록에 없다
- **처리 순서는 `ORDER BY document_id, chunk_idx` 다.** 중간에 실패하면 어디까지 채웠는지가
  실행마다 같아야 한다 (D23 선례)
- **첫 실패에서 백필 단계를 멈춘다.** 인증·한도·요금 같은 실패는 남은 청크에서도 똑같이 실패하고,
  계속하면 실패 호출만 수백 번 더 만든다. 정렬이 완결돼 있으므로 다시 돌리면 멈춘 자리부터다.
  이 규칙이 사고가 났을 때 폭주를 막는 실질적인 상한 역할도 한다
- **이미 값이 있는 벡터는 다시 계산하지 않는다.** `embedding IS NULL` 만 본다.
  따라서 백필은 **모델 교체를 수행하지 못한다** — 옛 모델의 벡터를 그대로 둔다
- **`kb_documents` 를 건드리지 않는다.** 백필이 쓰는 문장은 `UPDATE kb_chunks SET embedding = …` 하나다.
  `content_hash`·`indexed_at`·`commit_sha` 는 그대로다 — 건드리면 "마지막 색인 시각"이 조용히 거짓이 된다.
  `tsv` 는 `GENERATED ALWAYS` 라 애초에 쓸 수 없다
- **키가 없으면 무동작이다** (D2). run 은 그대로 성공이고, 남은 수만 `kb_status` 에 남는다
- **키 없이 재색인하면 이미 있던 벡터가 사라진다.** 텍스트가 바뀐 문서는 청크를 지우고 다시 넣으므로
  벡터도 함께 사라지고 채워지지 않는다. **그것이 맞다** — 옛 벡터는 옛 텍스트의 것이고,
  남겨 두면 검색이 바뀐 문서를 옛 내용으로 맞힌다. 잃었다는 사실은 아래 필드가 드러낸다
- **차원 불일치는 DDL 이 막는다.** `vector(1536)` 컬럼이 다른 길이를 거절한다. 조용히 들어가지 않는다

### 값을 어떻게 쓰는가 — 텍스트 리터럴과 명시적 캐스트 (2026-09-01 개정)

`pyproject.toml` 의 의존성에 `pgvector` 가 없고 `service.connect` 는 타입 어댑터를 등록하지 않는다.
정하지 않으면 구현자가 둘 사이에서 고른다.

**처음에는 `pgvector` 의 psycopg 어댑터를 골랐다. 구현하면서 뒤집었다** — 새 사실이 하나 나왔다.
이 환경의 **빌드 샌드박스에는 DNS 가 없어 이미지를 다시 만들 수 없다** (D28 이 이미 기록한 조건).
계약이 설치할 수 없는 것을 요구하면 5단계는 커밋된 구성에서 검사될 수 없다 —
그것은 D22 가 없애려던 상태 그대로다.

```text
INSERT INTO probe (v) VALUES (%s::vector)   -- v 는 "[0.5,0.25,0,...]" 문자열
읽어 온 값: [0.5,0.25,0,0,0,...      길이 1536      앞 두 값 보존됨
```

- **벡터를 `[a,b,c]` 텍스트로 만들어 `%s::vector` 로 캐스팅한다.** 각 값은 파이썬 `repr(float)` 다.
  컬럼이 `float4` 라 서버가 정밀도를 자르는 것은 어댑터를 써도 같다.
- **버린 위험을 검사로 갚는다.** 손으로 만든 형식은 아무도 검사하지 않는 두 번째 직렬화가 될 수 있다 —
  그래서 DB 검사가 **알려진 벡터를 넣고 다시 읽어 값이 보존되는지** 단언한다.
  검사가 있으면 그것은 사본이 아니라 계약이다.
- 그래서 의존성은 하나만 는다 — 임베딩 클라이언트뿐이다. 그것도 **키가 있을 때만 import 한다.**
  키가 없으면 그 함수가 아예 불리지 않으므로(D2) 커밋된 구성에서 의존성 없이도 검사가 돈다.
- **`uv.lock` 이 바뀌므로 D28 대로 `test` 이미지를 사람이 다시 빌드해야 한다.**
  그것을 강제하는 검사는 여전히 없다.

### `kb_status` 에 필드 하나를 더한다

나머지 신호는 전부 순간적이다. CLI 출력은 run 이 끝나면 사라지고, `kb_ingest_runs` 는 run 을 셀 뿐
벡터를 세지 않는다. **키를 아직 넣지 않은 상태는 오류가 아니라 정상 상태(D2)이므로,
오류 경로가 아니라 현황에 드러나야 한다.**

```json
{ "documents": 12, "chunks": 340, "events": 5,
  "last_ingest_at": "2026-09-01T09:00:00+00:00",
  "zero_hit_queries": 0, "chunks_without_embedding": 340 }
```

응답 모양 전체는 [service-and-mcp.md 의 상태](../docs/service-and-mcp.md#상태)가 소유한다 — 위는 `chunks` 와 `chunks_without_embedding` 이 같을 때를 보이는 그림이다.

- 값은 `embedding IS NULL` 인 **청크** 수다. 이벤트는 세지 않는다 (아래 `닫지 않는 것`)
- `chunks` 와 같으면 그 project 는 벡터가 하나도 없다 — 키 없이 색인했다는 뜻이다
- 0 이 아닌데 키가 있으면 임베딩 호출이 실패했다는 뜻이다.
  **둘을 응답만으로 구분하지 못한다** — 그 구분은 `kb_ingest_runs.status`·`error` 가 하고
  그 값 집합은 D32 가 소유한다
- 이름을 `pending_embeddings` 로 하지 않는다. 이벤트까지 센다고 읽히기 때문이다
- **스키마 변경은 없다.** `embedding` 에 인덱스가 없어 전 구간 스캔이지만 `chunks` 자신도 이미 그렇다

**이 필드가 낡히는 사본은 다섯이다.** 계약을 고칠 때 전부 함께 고친다:
[service-and-mcp.md](../docs/service-and-mcp.md) 의 상태 응답 JSON 과 그 위의 산문 목록,
[README.md](../README.md) 와 [README.ko.md](../README.ko.md) 의 빠른 시작 JSON 예시,
그리고 다섯 키를 하나씩 단언하는 4단계 검사. 두 README 는 산문 블록 대칭까지 걸린다 —
JSON 예시는 코드 펜스라 표시폭 규칙의 예외다([conventions.md](../docs/conventions.md#readme-어조와-개행)).

### 새 컬럼을 만들지 않는다

- 백필이 필요로 하는 상태는 `kb_chunks.embedding IS NULL` 이 **전부** 표현한다.
  `embedded_at` 같은 컬럼은 같은 사실의 두 번째 사본이고, 사본이 어긋나면 아무도 비명을 지르지 않는다
- **어느 청크가 어느 모델로 임베딩됐는지 아는 방법은 지금 없다.** 그리고 만들지 않는다 —
  D2 가 모델 하나를 고정했으므로 v1 에서 그 컬럼은 언제나 값 하나만 갖는다
- 모델 교체는 여전히 D2 개정이고 **전체 재색인**이다. 백필은 그것을 대신하지 않는다
- **그때 벡터를 비우는 SQL 을 마이그레이션 파일에 넣지 않는다.** D17 러너는 적용 이력을 두지 않고
  매 기동마다 모든 `.sql` 을 다시 실행한다. `UPDATE kb_chunks SET embedding = NULL` 한 줄은
  기동마다 벡터를 지우고 다음 ingest 가 전부 다시 임베딩하는 무한 청구서가 된다.
  **기동은 성공하고 검색은 키워드로 계속 돌기 때문에 조용하다.** 추측하지 않도록 여기 적는다

### 임베딩 호출이 실패하면

- **텍스트 색인 결과는 되돌리지 않는다.** 문서·청크·`tsv` 까지 되돌리면 벡터를 못 얻은 대가로
  키워드 검색마저 잃는다. 벡터 없는 인덱스는 D2 가 이미 정상으로 정한 상태다.
  **D31 은 트랜잭션 경계를 정하지 않는다 — D32 에 제약 하나를 걸 뿐이다:
  텍스트 색인 결과는 백필 실패로 되돌아가지 않는다**
- **그 run 은 성공으로 보고되지 않는다.** 값 이름은 D32 가 정한다.
  D31 이 거는 요구는 하나다: **임베딩 실패가 성공과 구분될 것**
- 실패 요약은 이미 있는 `kb_ingest_runs.error` 에 적는다.
  **키·DSN·응답 본문을 싣지 않는다** — API 키는 요청 헤더에 실려 예외에 딸려 나오는 일이 잦다.
  D21 이 `INTERNAL` 에 예외 문구를 싣지 않는 것과 같은 이유다
- `sillok ingest` 는 **종료 코드 1** 로 끝난다. 러너가 이미 실패에 쓰는 값이다
- HTTP 얼굴(`POST /v1/ingest`)은 **상태코드로 말하지 않는다.** 같은 함수의 같은 dict 를 공통 봉투에 담고
  남은 수가 그 안에 있다. D21 의 다섯 코드에 "절반 성공"은 없고, 발신 조건을 발명하는 것은
  D21 이 이미 거부한 일이다. **D31 은 D21 을 개정하지 않는다**
- 다음 run 이 같은 청크를 다시 집는다. 재시도 경로가 따로 없다 — `embedding IS NULL` 이 그대로다

### 채운 수와 남은 수가 사는 자리

- run 응답 dict 의 `chunks_embedded`(이번 run 이 채운 수)와 `chunks_pending`(끝난 뒤 남은 수)이다.
  전체 응답 모양은 D30 이 소유한다.
- **`kb_ingest_runs` 에 임베딩 카운터 컬럼을 더하지 않는다.** 그 숫자는 응답과 CLI 출력에만 있고,
  지속되는 신호는 `kb_status.chunks_without_embedding` 하나다.

### 비용 상한은 v1 에서 두지 않는다

**두지 않기로 명시적으로 정한다.** 대상은 유한하고(D9 세 패턴) 성공하면 다시 대상이 아니므로 수렴한다.
상한을 두면 **"한도에 걸려 절반만 채워진 상태"** 가 새로 생기는데, 그것이 정확히 Q7 이 지적한 부류다 —
정상처럼 보이고 아무도 비명을 지르지 않는다. 대신 CLI 가 채운 수와 남은 수를 출력하고,
`kb_status` 가 남은 수를 상시 보여 준다. 폭주는 위의 "첫 실패에서 멈춘다"가 막는다.
상한이 필요해지는 첫 신호는 D9 밖 경로를 색인하게 될 때이고 그것 자체가 D9 개정이다. 그때 함께 정한다.
배치 크기와 재시도 백오프는 계약이 아니라 구현이다. **순서는 계약이다**(위).
→ **2026-09-27**: 그 구현의 값을 적는다 — 임베딩 클라이언트는 **연결 3초, 읽기·쓰기·풀 각 10초 무응답, 재시도 없음**이다.
SDK 기본값(읽기 600초·재시도 2)이면 `search_docs` 요청 하나가 HTTP·MCP 가 나눠 쓰는 작업 스레드를 30분 넘게 잡고,
ingest 는 그동안 프로젝트 락을 쥔다 (감사 F013). 재시도를 두지 않는 것은 SDK 의 재시도가 `Retry-After` 를 120초까지
기다리기 때문이고(openai 3.6 `MAX_RETRY_AFTER_DELAY`), 백필은 어차피 첫 실패에서 멈추고 다음 run 이 잇는다 — 같은 값을 쓴다.
**벽시계 상한은 아니다** — 바이트를 조금씩 계속 보내는 서버는 이 값으로 막지 못한다.

### 계약 문구를 고친다

[service-and-mcp.md](../docs/service-and-mcp.md) §색인의 `해시 비교 후 변경분만 임베딩` 은
이 결정 뒤 정확하지 않다 — 변경분만 다시 쪼개지만 임베딩은 **벡터가 빈 청크 전부**를 본다.
그 한 줄이 Q7 의 함정을 만든 정본이다. 고치고 **옛 문구를 게이트의 `RETIRED` 에 등록한다.**

### 기존 결정을 뒤집지 않는다

- **D2 그대로.** 키가 없으면 `embedding` 은 NULL 이고 `tsv` 만 검색한다.
  D31 은 그 상태를 *영구*에서 *일시*로 바꿀 뿐이다
- **D19·D20 그대로.** 새 명령도 새 인자도 없다. 백필은 Service 함수 안에서 일어나고
  CLI 는 여전히 자기 SQL 을 갖지 않는다
- **D21 그대로.** 새 코드도 `CONFLICT` 발신도 없다
- **D25 그대로.** 새 CHECK 도 새 enum 도 없다
- **D17 그대로.** 새 마이그레이션이 없다. 다만 위 마지막 항목은 D17 러너의 성질(이력 없음·매번 재실행)에 의존한다

### D31이 닫지 않는 것

- **`kb_events.embedding` 은 이 결정 밖이다.** 같은 함정이 이벤트에도 있고 **더 나쁘다** —
  이벤트는 Git 에 원본이 없어 다시 만들 수 없고, 4단계 `save_event` 는 키가 있어도 임베딩하지 않는다.
  그러나 이벤트 벡터의 소비자는 `search_events`(6단계)이고 그 결정은 Q8·Q9 와 함께 온다.
  **여기서 이벤트를 ingest 에 끌어들이면 6단계를 5단계로 당기는 것이다.**
  `chunks_without_embedding` 이 이벤트를 세지 않는 것도 그래서다
  → **D34 가 정했다** — v1 은 이벤트를 임베딩하지 않는다
- **차원이 같은 다른 모델로 갈아타면 섞인 벡터를 아무도 탐지하지 못한다.** 백필은 non-NULL 을 덮지 않으므로
  옛 청크는 옛 모델, 새 청크는 새 모델 벡터를 갖는다. DDL 이 안 바뀌므로 마이그레이션도 안 걸리고
  검색 품질만 조용히 떨어진다. `kb_chunks` 에 모델 컬럼을 두거나 교체 시 전 벡터를 NULL 로 만드는
  마이그레이션이 다음 후보다. 둘 다 v1 밖이다
- **`kb_chunks.embedding` 에 인덱스가 없다.** `embedding IS NULL` 스캔과 `kb_status` 의 남은 수 카운트는
  그 project 청크 전 구간을 읽는다. HNSW 를 만들지 않는 결정은 **D33** 이 소유한다
- **`POST /v1/ingest` 는 동기다.** 백필까지 한 요청 안에서 돌고 타임아웃은 호출자 문제다.
  D19 가 A 안을 버린 이유("스캔+임베딩이 단일 긴 요청이 되어 타임아웃·진행률 문제를 부른다")가 그대로 남는다.
  운영자 진입점이 CLI 라는 것이 v1 의 답이다 (D20)
- **`POST /v1/ingest` 의 호출자는 종료 코드를 받지 못한다.** 부분 실행 신호는 응답 본문의 카운터뿐이다 —
  나중에 webhook 이 이 얼굴을 쓰면 그쪽이 카운터를 보게 만들어야 한다
- **부분 임베딩 상태는 정상이다.** 한 문서의 청크 일부만 벡터를 갖는 상태가 언제든 있을 수 있고,
  그동안 그 문서는 벡터로 덜 맞는다. 6단계가 병합을 정할 때(Q8) 이 비대칭을 다시 본다
  → **D33 §2 가 다시 봤다** — 벡터 없는 청크는 벡터 목록에 없을 뿐이고 RRF 는 없는 항을 더하지 않는다. 영구 규칙이다
- **호출이 성공했는데 벡터가 쓸모없는 경우는 탐지하지 않는다.** 차원만 DDL 이 본다
- **키가 있는 상태의 검사 경로가 없다.** `--profile test` 는 키를 갖지 않으므로 백필 패스는
  커밋된 구성에서 **무동작으로만** 돈다. 실제 호출은 사람이 한 번 돌려 확인한다 —
  D22 가 남긴 workspace 숙제와 같은 자리이고, 5단계 검사를 쓸 때 함께 본다
  → **2026-09-04 에 한 번 돌렸다.** `임베딩 320 · 남은 벡터 0` 이고 `바뀐 0` 인 run 에서 채워졌다
  (변경 판정과 무관하다는 이 결정의 요점 그대로). `kb_documents.indexed_at` 은 그대로였다.
  측정치는 **이벤트 원장**에 있다 (`search_events project=sillok module=ingest`, 이벤트 `137911`).
  → **그 행은 원장에 없다** (2026-09-26 감사 F030 이 살아 있는 원장에서, 2026-12-08 에 남은 이벤트 SQL 덤프 넷에서 확인했다).
  그 번호가 어느 DB 의 것이었는지는 알 수 없다 — 남은 것은 위 줄의 서술뿐이고 그 행이 담았던 기록은 잃었다.
  같은 모양(`바뀐 0` 인 run 이 벡터를 채운다)을 키 있는 생산 색인에서 다시 본 것은 원장 이벤트 `518`(2026-09-11) 이다 (남은 원장 백업 넷 모두에 있다, 2026-12-08 확인)
  [plan.md](../docs/plan.md) §9 `키가 있던 상태`(2026-12-20 D86 전 이름 `키가 있는 상태`) 는 결론만 적는다. **검사 경로가 생긴 것은 아니다** —
  커밋된 구성은 여전히 무동작이고, 그것이 D33 이 의도한 바다

## D32 — ingest 의 트랜잭션 경계 · 동시 실행 · `kb_ingest_runs.status` (2026-09-01 확정)

> **2026-12-20 D86 이 백필을 걷어내 `partial` 을 내는 길이 없어졌다.** 새 run 의 종단은 `ok`·`failed` 둘이다.
> D86 이전 run 의 `partial` 행은 그대로 남고 `last_ingest_at` 이 센다. 아래에서 백필·임베딩 호출을 다루는 대목은 그 길이 있던 동안의 것이다.
> **2026-12-23 D98 이 `partial` 을 다시 쓴다** — 싣지 못한 문서가 있는 채 끝까지 간 run 이다. 문서 하나의 실패는 더는 run 을 멈추지 않는다.

[open-questions.md](../docs/open-questions.md) Q10을 마감한다. 5단계 ingest 를 막던 마지막 항목이다.

| ID | 선택 | 결정 내용 | 닫은 질문 |
|---|---|---|---|
| D32 | A | **파일 하나가 트랜잭션 하나다.** 임베딩 호출은 어떤 배치든 트랜잭션 밖이고, 같은 project 의 동시 ingest 는 세션 advisory 락으로 **즉시 거절**한다. `status` 는 `running`·`ok`·`partial`·`failed` | Q10 |

**Q10 이 묻는 셋은 하나의 실패 모드로 이어져 있다.** 재색인은 `(project, repo, path)` 단위로
청크를 지우고 다시 넣는데, 그 삭제와 insert 가 다른 트랜잭션이면 사이에 들어온 검색이 그 문서를
**0건으로** 돌려준다. 오류는 나지 않는다 — 결과가 조용히 줄어들 뿐이다.
동시 실행도, 중단된 run 도 같은 부류다.
그래서 이 결정은 **어떤 답이 조용히 틀리는가**를 먼저 적고 시끄러운 쪽을 고른다.

### 조용히 틀리는 자리

| 자리 | 어떻게 조용히 틀리는가 | 이 결정이 고른 것 |
|---|---|---|
| 청크 교체 | DELETE 와 INSERT 가 다른 트랜잭션이면 그 사이 검색이 문서를 잃는다 | 문서 하나의 삭제·insert 는 한 트랜잭션 |
| 연결 모드 | 비-autocommit 에서 첫 문장이 암묵 트랜잭션을 열면 이후 트랜잭션 블록이 전부 **세이브포인트**가 된다. 파일 단위 커밋이 사라지는데 코드는 그대로 통과한다 | ingest 연결은 autocommit 으로 연다 |
| 락 수준 | 트랜잭션 수준 락은 첫 파일 커밋에서 풀린다. 두 run 이 나란히 돌아도 아무도 모른다 | 세션 수준 `pg_try_advisory_lock` |
| 락 대기 | 블로킹 락은 매달린다 — 느린 색인과 구분되지 않는다 | `try_` 계열, 즉시 거절 |
| `last_ingest_at` | 실패한 run 에 `finished_at` 을 넣으면 `kb_status` 가 실패를 마지막 색인으로 보고한다 | 성공한 run 만 센다 |
| 거절된 시도 | 락을 못 얻은 시도까지 행으로 남기면 같은 거짓말이 된다 | 행을 만들지 않는다 |
| 죽은 run | 행으로 잠그는 설계는 프로세스가 죽으면 **영구히** 막는다. 그때 CLI 는 "실행 중"이라고 말한다 | advisory 락은 세션이 끊기면 풀린다 |
| 파일 순서 | 순서가 실행마다 다르면 부분 run 이 남긴 상태가 재현되지 않는다 (D23 선례) | 경로 오름차순으로 고정 |

### D32 선택지

| ID | A | B | C | 버린 이유 |
|---|---|---|---|---|
| D32 경계 | 파일 하나 = 트랜잭션 하나 | run 전체가 하나 | 청크 배치 단위 | B는 중단되면 **아무 진전도 남지 않고**, 임베딩 호출을 트랜잭션 안에 넣거나(유휴 트랜잭션이 run 내내 열린다) 결과를 전부 메모리에 모은 뒤 쓰게 된다. C는 한 문서의 청크가 절반만 보이는 창을 만든다 — 위 첫 줄의 실패를 문서 안으로 옮길 뿐이다 |
| D32 동시 실행 | 세션 advisory try-lock | 허용하고 upsert 에 맡긴다 | `running` 행에 부분 유니크 인덱스 | B는 두 run 의 DELETE 가 서로의 청크를 지우고 `UNIQUE (project, repo, path)` 경쟁이 `INTERNAL` 로 나간다(D21) — 마지막에 남는 것이 어느 run 것인지 정해지지 않는다. C는 새 마이그레이션이 필요하고, 프로세스가 죽으면 사람이 행을 지울 때까지 색인이 멈춘다 |
| D32 status | `running`·`ok`·`partial`·`failed` | `partial` 없이 셋 | 값 집합을 DDL CHECK 로 | B는 임베딩이 절반만 채워진 run 을 `ok`(거짓말)나 `failed`(성공한 텍스트 색인까지 실패로) 중 하나로 적게 만든다. **C는 D25 를 뒤집는다** — CHECK 위반은 Postgres 예외가 되고 D21 이 그것을 `INTERNAL 500` 으로 접는다 |

### 트랜잭션 경계

- **연결 하나, 트랜잭션 여럿.** `service.ingest` 는 연결을 하나 열고 run 내내 쓴다.
  마이그레이션 러너가 이미 같은 모양이다 — 파일 하나가 트랜잭션 하나다.
- **그 연결은 autocommit 으로 연다.** `service.connect` 는 지금 autocommit 을 켜지 않으므로
  ingest 는 그것을 **기본값이 꺼짐인 인자로** 켠다. 기본값을 유지하는 것은 4단계 세 함수의 동작을
  바꾸지 않기 위해서다. 켜지 않으면 위 표의 두 번째 줄이 그대로 일어난다 —
  블록 밖 문장 하나가 암묵 트랜잭션을 열고, 그 뒤의 트랜잭션 블록이 전부 세이브포인트가 되어
  **run 전체가 한 트랜잭션이 된다.** 그리고 그 고장은 실패가 아니라 통과로 나온다.
- **그래서 규칙에 검사를 붙인다.** 5단계 DB 검사가 파일 하나를 처리한 직후 **별도 연결**에서
  `kb_documents` 를 세어 그 행이 이미 보이는지 확인한다. 규칙만 적고 검사가 없으면
  세이브포인트 붕괴는 영원히 조용하다 (D28 논지).
- 한 트랜잭션이 담는 것은 **문서 하나**다 — `kb_documents` upsert + 그 문서의 청크 `DELETE` + `INSERT`.
  `ON DELETE CASCADE` 는 문서 행을 지울 때만 돌므로 재색인 경로에서는 명시적 DELETE 다.
- 파일 하나의 순서는 고정이다 — 읽기 → 해시 판정 → 청크 → 트랜잭션 열고 쓰기 → 커밋.
  **임베딩은 이 루프 안에 없다.** D31 이 경로를 하나로 정했으므로 임베딩은 파일 루프가 끝난 뒤
  `embedding IS NULL` 을 훑는 마지막 패스에서만 일어난다.
- **임베딩 API 호출은 어떤 배치든 트랜잭션 밖이다.** 백필은 호출한 뒤 그 결과를
  `UPDATE kb_chunks SET embedding = …` 으로 쓰고, 배치 하나가 트랜잭션 하나다. 배치 크기는 구현이다.
- **D31 이 건 제약을 지킨다: 텍스트 색인 결과는 백필 실패로 되돌아가지 않는다.**
  파일 루프가 이미 커밋했고 백필은 별도 트랜잭션이다. 그리고 그것이 Q7 의 함정을 새로 만들지 않는다 —
  다음 run 의 백필이 `content_hash` 와 무관하게 `embedding IS NULL` 을 다시 집기 때문이다.
- 파일은 workspace 상대 경로의 **오름차순**으로 처리한다. 로케일 정렬이 아니라 코드포인트 순이다.
  파일 단위로 커밋하므로 중단된 run 이 남긴 상태가 곧 관측 대상이고, 그것이 실행마다 같아야 한다.
- `commit_sha` 의 *출처*는 D30 이 정한다(v1 은 채우지 않는다 → 2026-12-21 D88 이 채운다). 여기서 정하는 것은 **읽는 횟수**다 —
  값이 생기면 run 시작 시 한 번 읽고 그 run 이 쓰는 모든 행에 같은 값을 넣는다.
  파일마다 다시 읽으면 run 도중의 커밋이 문서마다 다른 sha 로 박힌다.
- run 행은 서로 독립된 쓰기다 — 시작 INSERT(`running`) → 파일 루프 → **삭제 반영** → 백필 → 종료 UPDATE.
  **삭제는 백필 앞이다.** 뒤에 두면 백필 첫 실패에서 멈추는 run(`partial`)이 삭제를 영구히 건너뛴다 —
  텍스트 색인의 일부인데 벡터 때문에 빠지는 것이다. 삭제 자체도 자기 트랜잭션이다.
  run 전체를 감싸는 트랜잭션은 없다.
- **카운터는 종료 UPDATE 에서 상태와 같은 트랜잭션에 쓴다. 진행 중에는 NULL 이다.**
  대가는 진행률이 DB 에 없다는 것이다. 다음 후보는 파일마다 카운터를 UPDATE 하는 것이고,
  run 당 수백 번의 쓰기라 지금은 하지 않는다.
- 검색과의 관계: 기본 격리 수준에서 `serve` 의 읽기는 커밋된 옛 청크나 커밋된 새 청크 중 하나를 본다.
  빈 상태는 어느 시점에도 보이지 않는다. **그것을 보장하는 것은 위 문서 단위 트랜잭션 규칙과
  autocommit 규칙뿐이다.**
- `statement_timeout` 과 `idle_in_transaction_session_timeout` 을 설정하지 않는다. 기본값 그대로다.

### 동시 실행

```sql
SELECT pg_try_advisory_lock(hashtext('sillok:ingest'), hashtext(%(project)s));
```

- 락은 **Service 함수 안에서** 잡는다. CLI 는 자기 SQL 을 갖지 않는다 (D19).
  그래서 `sillok ingest` 와 `POST /v1/ingest` 가 같은 락을 두고 경쟁한다 —
  진입점이 둘이어도 직렬화는 하나다. `serve` 와 `ingest` 가 각자 세션을 여는 것은 그대로다.
- **세션 수준이다.** 트랜잭션 수준 락은 첫 파일 커밋에서 풀린다.
- **락 키의 `project` 는 D25 로 정규화한 값이다.** 정규화 전 문자열로 잡으면 같은 프로젝트가 갈라진다.
- **키를 서버가 계산한다.** 파이썬의 내장 해시는 실행마다 달라진다.
  경쟁하는 두 세션은 같은 서버에 붙으므로, `hashtext` 의 값이 판마다 다르더라도 둘의 값은 언제나 같다.
- **`hashtext` 충돌은 오진으로 끝난다.** 데이터는 상하지 않고 다른 project 하나가 불필요하게
  직렬화될 뿐이다. 다만 거절 문구는 **호출자의** project 를 기준으로 말하므로,
  충돌 시 실제로 도는 것은 다른 project 인데 이 project 가 실행 중인 것처럼 읽힌다.
  **그 오진을 받아들인다.** 관측되면 그때 키 계산을 바꾼다.
- **락 해제는 명시적이다.** run 이 끝나면 `pg_advisory_unlock` 을 부른다.
  부르지 못한 경우(프로세스 사망) 연결이 닫히는 것이 해제다. `POST /v1/ingest` 는 장수 `serve`
  프로세스 안에서 돌므로 명시적 해제가 없으면 세션 락이 남는다.
  **연결 풀을 도입하면 이 전제가 깨진다 — v1 에 풀은 없다.**
- project 가 다르면 동시에 돈다. 락 키가 다르다.
- **거절은 `CONFLICT` 다.** 아래 `D21 개정`.
- 거절된 시도는 `kb_ingest_runs` 에 행을 만들지 않는다.
- 진단은 `SELECT classid, objid FROM pg_locks WHERE locktype = 'advisory'` 로 본다.
  스키마도 응답 필드도 늘리지 않는다.
- 락을 얻은 직후, 같은 project 의 `running` 행을 **전부** `failed` 로 회수한다.
  락이 그 행들이 죽었다는 증거다 — 살아 있는 run 이 있었다면 락을 못 얻었다.
  회수 행의 `error` 는 고정 문구 `interrupted` 이고 `finished_at` 은 **NULL 로 둔다.**
  언제 죽었는지 모르는데 지금 시각을 넣으면 그것이 새 거짓말이다.
  **이 회수 규칙은 `kb_ingest_runs` 에 행을 쓰는 경로가 이 락을 잡은 run 하나뿐이라는 전제에 기댄다.**
  락 없이 그 테이블에 쓰는 경로가 생기면 회수가 살아 있는 run 을 죽은 것으로 적는다.

### `kb_ingest_runs.status`

| 값 | 뜻 |
|---|---|
| `running` | 시작했고 끝나지 않았다. DDL 기본값이다 |
| `ok` | 파일 루프와 백필이 둘 다 끝까지 갔다. 키가 없어 백필이 무동작인 것도 `ok` 다 (D2) |
| `partial` | 텍스트 색인은 끝까지 갔고 **백필이 첫 실패에서 멈췄다** (D31) |
| `failed` | run 자체가 중단됐다 — 디코드 실패, 0건 스캔, DB 오류, 그리고 회수된 행 |

- 전이는 `running` → `ok` | `partial` | `failed` 하나뿐이다. 셋은 종단이고 다시 `running` 이 되지 않는다.
  재실행은 같은 행의 갱신이 아니라 새 행이다.
- **값 집합은 서비스 모듈 상수와 [data-model.md](../docs/data-model.md) 의 컬럼 주석에 둔다.
  DDL 에 CHECK 를 넣지 않는다 (D25).** 다른 enum 컬럼이 전부 값 주석을 갖는데 이 컬럼만 없었다.
- **`002` 에도 같은 값 주석 한 줄만 더한다.** 주석 외에는 `002` 를 고치지 않는다.
  스키마를 바꾸면 새 파일이다. 주석을 빼면 이 결정이 고치려는 비대칭을 사본에 그대로 재생산한다.
- **값 집합에는 읽는 자리가 하나는 있어야 한다** — 아무도 읽지 않는 값은 틀려도 드러나지 않는다.
  그 자리가 아래 `kb_status.last_ingest_at` 이다.
- `finished_at` 은 run 이 끝난 시각이다. `ok`·`partial`·`failed` 모두 채우고, 회수된 행만 NULL 이다.
- `error` 는 `partial`·`failed` 에서 **반드시 있고** `ok` 에서 NULL 이다. 5단계 검사가 이 짝을 단언한다.
  세정한 첫 줄이 비면(메시지 없는 예외, 직렬화로 시작하는 메시지) 예외 클래스 이름을 쓴다 (2026-09-26 감사)
- **경로는 진단 문자열에 표시형으로 싣는다** — `error`·서버 로그·CLI stderr 모두. 제어 문자(C0·DEL·C1)·줄 구분자
  (U+2028·U+2029)·양방향 서식·짝 없는 서로게이트를 `\xNN`·`\uNNNN` 으로 적는다. 경로에 든 줄바꿈이 첫 줄 규칙으로
  사유를 경로 한가운데서 잘랐고, ESC 가 운영자 터미널에 그대로 닿았다 (2026-09-26 감사).
  front matter 의 `doc_type`·`status` 값도 사유에 실을 때 표시형이다.
  응답의 `skipped[].path` 와 행의 `path` 는 원문이다 — 담을 수 없는 이름만 예외다 (D70). 응답의 JSON 은
  C0 만 이스케이프하고 DEL·C1·줄 구분자·양방향 서식은 본문에 그대로 간다 — 응답은 데이터이고 표시는 받는 쪽의 일이다.
  `{"` 가 든 경로는 D31 의 직렬화 경계에서 잘린다 — 받아들인다. 세정을 경로마다 끄는 손잡이가 더 위험하다
- **`error` 는 첫 실패의 첫 줄이고 500자에서 자른다.** 전체 목록도 트레이스백도 담지 않는다 —
  담으면 run 하나가 로그가 된다. D30 은 첫 실패에서 멈추므로 실패 파일은 늘 하나다 — 수를 싣지 않는다.
  → **2026-12-23 D98 ③**: 멈추지 않는다. `error` 는 첫 문서 실패의 첫 줄이고(run 이 따로 멈췄으면 그 까닭의 첫 줄), 수는 `files_failed`, 앞의 몇은 `failures` 가 싣는다
- `error` 는 DSN 을 가리는 기존 함수를 통과시킨다. 그리고 **HTTP 응답에 싣지 않는다** —
  D21 의 `INTERNAL` 본문은 고정 문자열이다. CLI 는 그 행을 Service 함수로 읽어 stderr 에 싣는다 (D19 —
  CLI 는 SQL 을 갖지 않는다). 예전에는 어디에도 나오지 않아 5432 를 열어야 읽혔다 (2026-09-26 감사)
- **키가 없으면(D2) 모든 청크의 `embedding` 이 NULL 이고 그 run 은 `ok` 다.**
  `partial` 은 키가 있는데 임베딩을 못 얻은 경우다. 둘을 같은 값으로 부르면 정상 상태가 경보가 된다.
- 스캔이 예외로 끝난 run(`failed`)은 삭제 반영(D30)을 하지 않는다.
  **못 읽은 파일과 사라진 파일을 구분할 수 없다.** (→ 2026-12-23 D98 ② — `partial` 은 반영한다)
- 종료 UPDATE 자체가 실패하면(DB 가 끊긴 경우) 행은 `running` 으로 남고 다음 run 이 회수한다.
- **run 행이 생긴 뒤의 실패는 한 길이다.** 예상한 실패(0건 스캔·디코드·taxonomy)든 아니든(파일 읽기·
  문장 수준 DB 오류) `failed` 로 적고 **정상 반환한다.** 파일 단계의 예상 밖 실패는 `error` 앞에 그 파일의 경로를 붙이고
  트레이스백은 서버 로그에 남긴다 (D21). 예전 구현은 뒤엣것을 적고 다시 올려 HTTP 가 `INTERNAL` 500 이었고
  CLI 는 요약 줄 없이 죽었다 (2026-09-26 감사)
- **다시 올리는 것은 연결이 끊긴 경우뿐이다** — 종료 UPDATE, 그 뒤의 남은 벡터 조회, 락 해제 모두.
  행이 이미 종단됐어도 응답을 만들 수 없다. 운영에서 run 행이 생긴 뒤의 `INTERNAL` 은 이것뿐이다 (→ 2026-12-23 D100 — 이제 `UNAVAILABLE` 503 이다) —
  `_finish` 가 값 집합 밖의 `status` 를 거절하는 것은 코드의 잘못을 잡는 방어이고 검사가 그 길을 막는다

CLI 와 HTTP 얼굴:

- `sillok ingest` 는 `ok` 에만 `0` 을 돌려준다. `partial`·`failed`·락 거절은 `1` 이다. (→ 2026-12-21 D89 ③ — 순서 가드의 건너뜀도 `0` 이다)
  셋의 구분은 종료 코드가 아니라 stderr 문구와 run 행이 한다 — 종료 코드 관용구를 늘리지 않는다.
- `POST /v1/ingest` 는 **run 행이 생긴 모든 경우에 `ok: true` 와 `data.status` 를 돌려준다** —
  `ok` 도 `partial` 도 `failed` 도 그렇다. 봉투의 `ok: false` 는 요청이 처리되지 못했다는 뜻이고,
  시작한 run 은 결과가 무엇이든 처리된 것이다. **이 엔드포인트의 `ok: false` 는 run 행이 생기기 전의 거절**
  (`VALIDATION` — D25·D37·D69, `CONFLICT` — 락, `BUSY` — 요청 DB 자리가 없음, D82)**과 연결이 끊긴 경우의 `INTERNAL` 뿐이다.** (→ 2026-12-23 D100 — 붙지 못한 것과 끊긴 것은 `UNAVAILABLE` 503 이다)
  대신 **`status` 를 안 읽는 클라이언트는 실패를 놓친다** — 운영자 진입점이 CLI 인 이유다 (D20).

### D21 개정 — `CONFLICT` 에 첫 발신자가 생긴다

D21 은 `CONFLICT` 를 예약으로 두면서 그 근거로 "동시 ingest 는 Q10 이 열려 있다"를 적었다.
Q10 을 닫으면 그 칸의 근거가 사라진다. **v1 은 이제 `CONFLICT` 를 실제로 발신한다** —
`POST /v1/ingest` 가 같은 project 의 락을 얻지 못했을 때다.
발신 조건을 발명한 것이 아니라 D21 이 미뤄 둔 조건이 정해진 것이다.

- **발신 경로를 만든다.** `api` 에는 지금 검증 실패 핸들러와 포괄 예외 핸들러뿐이고 후자가 전부
  `INTERNAL 500` 으로 접는다. 그대로 두면 락 거절이 409 가 아니라 500 으로 나간다.
  서비스가 전용 예외를 올리고 `api` 가 그것을 `CONFLICT` 로 접는 핸들러를 더한다.
  **매핑 표를 잠그는 검사가 있듯 이 발신 경로도 검사로 잠근다.**
- **거절 응답의 `message` 는 고정 문구 `ingest already running for this project` 다.**
  `project` 값을 문구에 넣지 않는다 — 고정 문구여야 검사가 잠글 수 있고, D21 이 `INTERNAL` 에
  세운 원칙과 같은 모양이다.
- 상태 매핑은 이미 있다. 코드도 상태도 늘지 않는다.
- **낡는 사본이 여섯이다.** `CONFLICT` 를 "예약, v1 미발신"으로 적은 곳을 전부 고친다 —
  D21 의 표와 그 본문, D24 의 같은 문장, [service-and-mcp.md](../docs/service-and-mcp.md) 의 에러 표,
  [CLAUDE.md](../CLAUDE.md) 의 미러, [AGENTS.md](../AGENTS.md) 의 전제 블록.
  [open-questions.md](../docs/open-questions.md) 의 Q11 해결 서술은 본문 불변 규칙에 걸리므로
  D29 가 Q23 에 한 것처럼 **후속 줄을 추가**하고 기존 줄은 둔다.
  **옛 문구는 게이트의 `RETIRED` 에 등록하고 주입을 함께 넣는다.**
- 경쟁 상황의 유니크 위반은 그대로 `INTERNAL` 이다. 락이 그 경쟁을 없애므로 발생하면 결함이다.
- `save_event` 는 그대로 발신하지 않는다 (D24).
  ~~`save_doc` 도 발신하지 않는다. 발신자는 이 한 자리뿐이다~~ —
  **D38 의 `base_hash` 불일치가 둘째 발신자다.** 두 자리는 서로 다른 `message` 를 낸다.

### 4단계 코드를 건드리는 곳은 둘이다

- **`kb_status.last_ingest_at` 의 뜻이 좁아진다** — `status IN ('ok','partial')` 인 run 의
  마지막 `finished_at` 이다. `service.py` 의 SQL 과 [service-and-mcp.md](../docs/service-and-mcp.md) 의
  그 줄을 함께 고친다. 실패한 run 이 마지막 색인으로 보고되는 것을 막는다.
- **`service.connect` 에 autocommit 인자가 는다.** 기본값은 꺼짐이라 기존 세 함수의 동작은 바뀌지 않는다.

### D32가 닫지 않는 것

- **죽은 run 은 다음 run 이 올 때까지 `running` 으로 남는다.** 회수는 락을 잡은 다음 run 이 한다.
  다시 돌리지 않으면 영원히 그대로다. 해가 해소된 것이 아니라 **받아들여진 것이다** (D24 선례).
  드러낼 곳이 필요해지면 `kb_status` 에 필드를 더하는 계약 변경이고,
  그때는 [service-and-mcp.md](../docs/service-and-mcp.md) 를 먼저 고친다. 그것이 다음 후보다
  → **2026-12-23 D98 ⑥**: `kb_status.last_run` 이 그 필드다
- **새 마이그레이션을 만들지 않는다.** 값 집합은 서비스에 있고 락은 스키마를 쓰지 않는다.
  `kb_ingest_runs` 는 PK 외 인덱스가 없는 채로 둔다 — v1 규모에서 `kb_status` 의 스캔은 문제가 아니다.
  (D30 이 같은 표에 `files_deleted` 를 더하므로 파일 자체는 생긴다)
- **`POST /v1/ingest` 는 동기다.** 진행률도 취소도 없고, 큰 workspace 에서 단일 긴 요청이 되는 문제는
  D19 가 A 를 버린 이유 그대로 남는다. 운영자 진입점이 CLI 라는 것이 v1 의 답이다
- **`partial` 의 재시도를 자동화하지 않는다.** 다시 `sillok ingest` 를 돌리는 것이 재시도다
- **`hashtext` 충돌을 검사하지 않는다.** 위의 오진을 관측하면 그때 키 계산을 바꾼다
- **진행률이 DB 에 없다.** 카운터는 종료 UPDATE 에서 한 번 쓴다
- **Q6(D30) · Q7(D31)에 속한 것은 여기서 정하지 않는다** — 확장자 필터, 해시 알고리즘,
  `commit_sha` 출처, 삭제된 파일의 처리 방식, 청크 경계, 백필의 대상과 순서
- 5단계 검사가 workspace 파일을 어디서 얻는지는 D22 가 남긴 숙제 그대로다 —
  `test` 이미지에는 `docs/`·`adr/` 가 없다. 트랜잭션 경계와 락 검사는 임시 디렉터리의 파일로도
  돌릴 수 있고 D30 이 그 방향을 골랐다. 남는 것은 D9 경로 자체를 대상으로 하는 검사뿐이다
  → **D22 의 그 숙제는 다른 답으로 닫혔다** (D22 `닫지 않는 것`, 위 D30 과 같은 `tmp_path` 답)

## D33 — 검색의 병합 · `score` · 중복 제거 · 순서 · `excerpt` (2026-09-01 확정)

> **2026-12-20 D86 이 벡터 팔을 걷어냈다.** `search_docs` 는 키워드 팔 하나이고, `score` 는 그 한 목록 위의 RRF(`1/(60+rank)`)다 —
> 키 없던 설치의 값 그대로다. 후보 풀은 그 팔의 60행이고, 문서당 2행 · 총순서 · `excerpt` 규칙은 그대로다.
> 아래에서 벡터 팔 · 질의 임베딩 실패(D33 §4)를 다루는 대목은 그 팔이 있던 동안의 것이다.
>
> **2026-12-22 D96 이 키워드 팔의 질의와 순위를 바꿨다.** 낱말은 여전히 `plainto_tsquery` 의 렉심이지만 AND 로 묶지 않는다 —
> 조사·어미를 떼고 머리 일치로 맞추며, 질의 무게의 45%(→ D112 의 문턱)를 덮는 청크만 후보이고 덮은 무게가 `ts_rank` 보다 먼저다. 그 뒤(후보 60 · RRF · 문서당 2행 · 총순서)는 그대로다.

[open-questions.md](../docs/open-questions.md) Q8을 마감한다. 6단계를 막는 둘 중 하나이고, 남은 하나는 Q9다.

| ID | 선택 | 결정 내용 | 닫은 질문 |
|---|---|---|---|
| D33 | A | **두 순위를 RRF(`k=60`)로 합친다.** 각 순위는 완결된 정렬 위의 `rank()` 이고, `search_docs` 의 키워드 순위는 `plainto_tsquery('simple', …)` + `ts_rank(…, 1)` 이다 (`search_events` 는 D34 의 `websearch_to_tsquery`). `score` 는 그 RRF 값이며 **한 응답 안에서만** 비교된다. `top_k` 는 청크 수를 세고 **한 문서는 최대 2행**까지 차지한다. 최종 정렬은 `score DESC, repo, path, chunk_idx` 로 총순서다 | Q8 |

**Q8이 묻는 넷은 하나의 실패 모드로 이어져 있다 — 검색은 틀려도 예외를 던지지 않는다.**
`save_event` 가 필드를 빠뜨리면 `VALIDATION` 이 나가고 ingest 가 중단되면 `failed` 행이 남는다.
검색에는 그런 자리가 없다. 병합이 틀리면 결과가 **조금 덜 맞을 뿐**이고, 순서가 실행마다 달라져도
응답은 200에 여덟 줄이다. 모델은 그것을 근거로 쓰고 사람은 그것을 답으로 읽는다.
그래서 이 결정은 D32와 같은 순서로 쓴다 — **어떤 답이 조용히 틀리는가**를 먼저 적고 시끄러운 쪽을 고른다.

### 조용히 틀리는 자리

| 자리 | 어떻게 조용히 틀리는가 | 이 결정이 고른 것 |
|---|---|---|
| 벡터 후보 수집 | `ORDER BY embedding <=> q LIMIT n` 은 `embedding` 이 NULL 인 행도 **n개 그대로 돌려준다.** 벡터가 하나도 없는 오늘도 행이 나오고, 그것이 벡터 상위로 병합에 들어간다 | 벡터 순위는 `WHERE embedding IS NOT NULL` 을 **먼저** 건다 |
| 순위 함수 | `row_number()` 는 동점에 임의의 서로 다른 순위를 준다. 알파벳 순서가 RRF 점수로 둔갑해 벡터 순위를 이긴다 | 각 순위는 `rank()` — 동점은 동점으로 남는다 |
| `LIMIT` 절단 | 동점이 절단선에 걸치면 어느 행이 나가는지 계획이 정한다. 같은 질의가 실행마다 다른 여덟 줄을 낸다 | 최종 `ORDER BY` 가 총순서다 |
| `ts_rank` 정규화 | 기본값 `0` 은 길이를 보지 않아 분해능이 거의 없다. 순위가 사실상 전부 동점이 되고 RRF 는 타이브레이크 경연이 된다 | 정규화 플래그 `1` 고정 |
| 질의 파서 (`search_docs`) | `to_tsquery` 는 사용자 입력에 **예외를 던진다** — D21이 그것을 `INTERNAL` 고정 문구로 접는다. 오타가 서버 장애로 보인다 | `plainto_tsquery` — 예외도 부정 연산자도 없다 |
| 필터 적용 시점 | 병합 뒤에 거르면 걸러질 행이 후보 칸을 먹는다. 결과는 가득 차 있고 오류는 없다 | 필터는 **두 팔의 `WHERE`** 에 건다 |
| 질의 임베딩 실패 | 키워드 결과로 갈음하면 고장이 D2의 정상 상태와 **같은 모양**으로 200에 나간다 | 실패는 `INTERNAL` 이다. 갈음하지 않는다 |
| 중복 제거 | 규칙이 없으면 가장 긴 문서가 여덟 칸을 다 가져간다. 결과는 가득 차 있어 정상으로 보인다 | 문서당 2행 상한 |
| `score` 정규화 | 후보 풀 min–max로 `[0,1]` 에 맞추면 **1위가 언제나 `1.0`** 이다. 아무것도 안 맞은 질의도 만점을 낸다 | 정규화하지 않는다. RRF 원값 |
| `excerpt` | `ts_headline` 을 `content` 에만 걸면 `heading_path` 로만 매칭된 청크가 **강조 없는 앞머리**를 돌려준다 | `tsv` 생성식과 같은 텍스트에 건다 |
| 상한 미달 | 상한에 걸려 빠진 행을 다른 문서로 메우면 `top_k` 가 늘 채워져 상한이 도는지 알 수 없다 | 메우지 않는다. 다섯 줄이면 다섯 줄이다 |

### 실측 — 이 저장소의 색인 (문서 10개 · 청크 190개 · 벡터 0개)

**`ts_rank` 기본값에는 분해능이 없다.** `plainto_tsquery('simple','ingest')` 에 79개가 걸린다.

```text
정규화 플래그 0 (기본값)   서로 다른 점수  5 / 79
정규화 플래그 1 (결정값)   서로 다른 점수 73 / 79
```

**타이브레이크가 없으면 답이 하나가 아니다.** `ORDER BY ts_rank DESC LIMIT 8` 에 마지막 키만 바꾼 셋:

```text
c.id ASC  -> 428,435,481,357,402,409,415,423
c.id DESC -> 428,481,435,488,478,434,432,424
```

두 답이 모두 같은 `ORDER BY` 를 만족하고 교집합은 여덟 중 셋이다.

**벡터가 없는데 벡터 순위가 행을 낸다.** 오늘 `kb_chunks.embedding` 은 전부 NULL 이고 `NULL <=> v` 는 NULL 이다.

```text
ORDER BY c.embedding <=> q LIMIT 80          -> 80행
WHERE c.embedding IS NOT NULL 을 먼저 건 것   ->  0행
```

**한 문서가 칸을 독점한다.** 아래는 결정한 정규화 플래그 `1` 에서 잰 것이다.

```text
상한 없음    adr ×6, conventions ×1, spec ×1                              -- 문서 3개
문서당 2행   adr ×2, plan ×2, service-and-mcp ×2, conventions ×1, spec ×1 -- 문서 5개
```

**질의 파서 셋의 차이.**

```text
to_tsquery('simple','ingest &')          -> ERROR: no operand in tsquery
websearch_to_tsquery('simple','-백필')   -> !'백필' : 190개 중 184개 매칭, 서로 다른 점수 1개
plainto_tsquery('simple','-백필')        -> '백필'  : 부정 연산자가 없다
```

**`ts_headline` 을 `content` 에만 걸면 근거가 사라진다.** `plainto_tsquery('simple','선택지')`:

```text
tsv 매칭            10
content 안에 있음    4
heading_path 로만    6     <- 이 여섯은 강조 없는 앞머리를 돌려준다
```

매칭이 없는 텍스트에서 `ts_headline` 길이는 통제되지 않는다 — 다섯 청크에서 `2`·`119`·`122`·`149`·`224`자.
**2자짜리 발췌가 정상 출력이다.**

### D33 선택지

| ID | A | B | C | 버린 이유 |
|---|---|---|---|---|
| D33 병합 | RRF, `k=60` | 점수 정규화 후 가중합 | 키워드 우선, 부족분만 벡터 | B는 `ts_rank` 와 코사인 거리를 같은 자로 잰다. 정규화 기준이 후보 풀이면 **풀이 바뀔 때마다 모든 점수가 바뀌고 1위는 언제나 만점**이다. 절대 기준을 쓰면 그 상수를 정할 근거가 없다. C는 두 경로가 합쳐지지 않는다 — 키워드가 여덟을 채우면 벡터는 영원히 호출되지 않고 그 상태가 정상과 구분되지 않는다 |
| D33 `k` | 60 | 0 | 10 | B는 1위에 `1.0`, 2위에 `0.5` 를 주어 **한 목록의 1위가 다른 목록 전체를 이긴다** — 하이브리드가 아니라 우선순위가 된다. C는 60보다 나은 근거가 없다. 60은 출판된 기본값이고, 튜닝할 데이터가 생기기 전에 고르는 값은 근거 없는 값이다 |
| D33 순위 | `rank()` | `row_number()` | `dense_rank()` | B는 동점에 임의의 서로 다른 순위를 준다 — 그 차이는 정렬 타이브레이크가 만든 것인데 RRF 점수가 되어 벡터 순위를 덮는다. C는 동점 무리의 크기를 지워 큰 무리와 작은 무리를 같게 취급한다 |
| D33 `score` | RRF 원값 | 응답 안에서 `[0,1]` 정규화 | 정수 순위 1..`top_k` | B는 위 표의 `score 정규화` 줄이다 — 0건에 가까운 질의도 1위가 `1.0` 이다. C는 정직하지만 동점 정보를 버리고, 이미 `results` 배열 순서가 같은 것을 말한다 |
| D33 중복 제거 | 문서당 2행, `top_k` 는 청크 수 | 문서당 1행 | 상한 없음 | B는 `path`+`heading_path`+`excerpt` 라는 응답 단위와 어긋난다. 긴 문서의 서로 다른 절 셋이 걸려도 하나만 나가고 **나머지가 있었다는 사실이 응답에 없다.** C는 실측대로 여덟 칸 중 여섯을 한 파일이 가져간다 |
| D33 파서 | `plainto_tsquery` | `websearch_to_tsquery` | `to_tsquery` | B는 `-단어` 하나로 184/190을 매칭시키고 그 전부가 동점이다 — 임의의 여덟 청크가 최상위 근거로 나간다. C는 사용자 입력에 예외를 던지고 D21이 그것을 `INTERNAL` 로 접는다. 오타를 낸 호출자가 서버 장애를 본다 |
| D33 `excerpt` | `ts_headline`(생성식과 같은 텍스트) + 앞머리 대체 | `left(content, 800)` | `ts_headline(content, …)` | B는 매칭 위치를 보여주지 않는다 — 2047자 청크의 앞 800자에 질의어가 없을 수 있고 모델은 왜 걸렸는지 모른 채 근거로 쓴다. C는 실측대로 `heading_path` 로만 걸린 청크(열 중 여섯)에서 강조 없는 앞머리를 낸다 |

### 1. 필터가 먼저다

- **`project`·`module`·`doc_type`·`status` 는 두 팔의 `WHERE` 에 건다.** 병합 뒤에 거르면
  걸러질 행이 후보 칸을 먹어 결과가 조용히 줄어든다.
- `project` 는 D25로 정규화한 값이다. 나머지 셋은 **필드가 없거나 `null` 이면 거르지 않는다.**
  → **D69**: 문자열 필터는 앞뒤 공백을 벗기고, 비면 거르지 않는다. `doc_type`·`status` 는 벗긴 뒤 taxonomy 밖이면 `VALIDATION` 이다
- **`status: "current"` 는 기본값이 아니다.** [service-and-mcp.md](../docs/service-and-mcp.md) 요청 예시의
  값일 뿐이다. 기본 필터로 만들면 검색이 **아직 열려 있는 Q23**(무엇이 언제 `stale` 이 되는가)에 묶인다.
  → **D61 이 그 물음에는 답했다** — 무엇이 언제 `stale` 이 되는지 정했다.
  **그래도 이 문장은 그대로다** — 기본값을 만들지 않는다 (D61 이 명시한다)
- 필터 조립은 `event_stats` 의 관용구를 넓혀 쓴다 — 술어 목록과 params dict 를 함께 만들고
  호출자가 `WHERE` 에만 끼운다. f-string 으로 값을 섞지 않는다.

### 2. 병합 — RRF

```text
score(row) = Σ over lists  1 / (RRF_K + rank_in_that_list(row))
RRF_K = 60
```

- **`rank()` 는 점수 식만 본다. 타이브레이크 키는 `LIMIT` 이 자를 대상만 정한다.**
  둘을 한 `ORDER BY` 에 넣으면 `rank()` 가 `row_number()` 와 같아져 **동점이 사라지고
  정렬 키의 알파벳 순서가 그대로 점수가 된다** — 이 결정이 막으려는 바로 그것이다.
  그래서 두 절을 나눈다.

  ```sql
  -- 키워드 팔
  rank() OVER (ORDER BY ts_rank(c.tsv, tq, 1) DESC)        -- 점수가 되는 순위
  ORDER BY ts_rank(c.tsv, tq, 1) DESC,
           d.repo COLLATE "C", d.path COLLATE "C", c.chunk_idx   -- 풀에 들어갈 60행을 고른다
  -- 벡터 팔 (코사인 거리이므로 오름차순이 가까운 것이다)
  rank() OVER (ORDER BY c.embedding <=> q ASC)
  ORDER BY c.embedding <=> q ASC,
           d.repo COLLATE "C", d.path COLLATE "C", c.chunk_idx
  ```

  풀을 고르는 정렬은 여전히 **총순서**여야 한다 — 아니면 어느 60행이 들어오는지가 실행마다 다르다.
- **이벤트는 목록이 하나뿐이라 이 구분이 필요 없다.** 점수가 그 목록 순위의 단조 재표기이므로
  타이브레이크가 점수에 섞여도 다른 목록을 덮을 일이 없다. D33 §7 의 정렬을 그대로 쓴다.
- **벡터 순위는 `WHERE c.embedding IS NOT NULL` 을 먼저 건다.** 최적화가 아니라 정확성이다 —
  위 실측의 80행이 그 증거다. **부분 임베딩은 정상 상태이므로**(D31) 이것은 오늘의 임시 방편이 아니라 영구 규칙이다.
- **벡터가 없는 청크는 "꼴찌"가 아니라 "그 목록에 없다".** RRF 는 없는 목록의 항을 더하지 않는다 —
  그것이 이 형식을 고른 이유다.
- **키가 없으면(D2) 벡터 목록이 비고, 공식은 바뀌지 않는다.** 분기를 만들지 않는다.
  한 목록만 있을 때 RRF 는 그 목록 순위의 단조 재표기이므로 **순서는 키워드 순서와 같다.**
- **후보 풀은 팔마다 60행 고정이다.** 요청 `top_k` 와 무관하다. `top_k` 에 비례시키면
  한쪽 팔 95위이면서 다른 쪽 1위인 행이 풀 120에서는 보이고 풀 80에서는 사라진다 —
  **`top_k` 가 길이만이 아니라 내용을 바꾸는 성질**이 생기고, 팔이 하나인 오늘은 드러나지 않다가
  키가 생기는 날 조용히 나타난다. 60은 `top_k` 상한 12의 다섯 배다.
- **풀은 DB 가 읽는 행 수이지 모델이 보는 양이 아니다** — `excerpt` 는 `LIMIT` 뒤 최대 12행에만 만든다.
  토큰 불변식은 `top_k` 와 800자가 지키지 풀 크기가 지키지 않는다.
- `RRF_K`·풀 크기·문서당 상한·`top_k` 상한은 서비스 모듈 상수로 둔다.

### 3. 키워드 순위의 정의

- **`search_docs` 의 질의 파서는 `plainto_tsquery('simple', query)` 다.** 예외를 던지지 않고,
  부정도 구문 검색도 없다. **`search_events` 는 `websearch_to_tsquery` 를 쓴다 — D34 가 소유한다.**
  두 엔드포인트가 다른 파서를 쓰는 이유는 입력의 성질이 다르기 때문이다: 문서 질의는 자연어 구절이고,
  이벤트 질의는 식별자·에러코드·날짜가 섞인다.
  대가는 정직하게 적는다 — 여러 낱말은 AND 로 묶이므로 `임베딩 백필 경로` 는 이 색인에서 0건이다.
  **0건은 오류가 아니다**(D21).
- **사전 이름을 파이썬에서 두 번 쓰지 않는다.** `EMBED_INPUT_SQL`(D86 뒤 이름 `CHUNK_TEXT_SQL`) 옆에 `TS_CONFIG` 상수를 두고
  질의 쪽도 그것을 쓴다. DDL 의 생성식과 갈라지면 색인과 질의가 다른 사전을 보게 되고,
  그 고장은 결과가 줄어드는 모양으로만 나타난다.
- **`ts_rank` 의 정규화 플래그는 `1` 로 고정한다** — `1 + log(길이)` 로 나눈다.
  기본값 `0` 은 실측에서 79행에 서로 다른 점수를 다섯 개밖에 주지 않는다.
  분해능이 없는 순위는 RRF 에 아무것도 기여하지 않는다. 플래그 `2`(길이로 직접 나눔)는
  청크 길이가 20자에서 2047자까지 벌어져 있어 짧은 조각을 과도하게 올린다.
- **낱말이 하나도 남지 않는 질의**(예: `---`)는 `search_docs` 의 **키워드 목록이 빈 것**이다. 오류가 아니다.
  벡터 팔은 그대로 돈다 — 그 문자열도 임베딩 입력으로는 유효하다.
  **빈 `query` 의 처리는 D33 §6 이 소유한다.** 여기서 다시 정하지 않는다.

### 4. 질의 임베딩이 실패하면

- **`INTERNAL` 이다.** 키워드 결과로 갈음하지 않는다 — 갈음하면 고장이 D2의 정상 상태와
  구분되지 않고 200에 그럴듯한 여덟 줄로 나간다. `message` 는 D21의 고정 문자열이다.
- 질의 임베딩을 캐시하지 않는다. **검색 한 번에 호출 한 번**이다.
- 키가 없으면(D2) 호출 자체가 없다. 실패도 없다.

### 5. `score`

- **`score` 는 위 RRF 값이고 다른 무엇도 아니다.** 정규화하지 않고, 코사인 유사도도 `ts_rank` 도 아니다.
- **범위는 `0 < score ≤ 2/(RRF_K+1)` = `0.032787` 이다.** 두 목록 모두에서 1위인 행이 상한이다.
- **비교 가능성은 한 응답 안으로 한정된다.** 질의 사이에도, project 사이에도 비교되지 않는다.
- **`search_events` 에서 질의가 없으면 `score` 는 `null` 이다.** 0이 아니다 —
  0은 "맞았는데 점수가 0" 으로 읽히고, 그때는 순위가 없는 것이다 (D23 의 `avg_resolution_seconds` 선례).
- **그 사실이 눈에 보이는 것이 이 선택의 값어치다.** 목록이 하나뿐인 오늘,
  **결과가 있는 모든 질의의 1위 점수는 정확히 `0.016393`**(= 1/61)이다. 잘 맞았든 겨우 걸렸든 같은 숫자다.
  임계값을 걸려는 소비자는 즉시 그것이 불가능함을 본다. `[0,1]` 정규화는 정반대로 **언제나 확신처럼 읽힌다.**
- **소비자는 점수를 비교할 필요가 없다** — `results` 는 이미 그 순서로 정렬돼 있다.
- 자릿수는 6자리에서 반올림한다. 표시 안정성 때문이고, 정렬은 반올림 전 값으로 한다.
- 부동소수 덧셈의 순서를 고정한다 — **키워드 항을 먼저 더한다.** 순서를 정하지 않으면
  같은 입력이 마지막 자리에서 다른 값을 낼 수 있고 그 차이가 동점 판정을 바꾼다.

### 6. 중복 제거와 `top_k`

- **`top_k` 는 청크 수를 센다.** 응답 단위가 청크(`path`+`heading_path`+`excerpt`)이므로
  문서 수를 세는 해석은 응답 형태와 어긋난다.
- **기본 8, 최대 12다. 범위 밖은 `VALIDATION` 으로 거절한다** — 조용히 12로 접지 않는다(D25 선례).
  이것은 두 엔드포인트에 같이 걸린다.
- **`query` 의 필수 여부는 엔드포인트마다 다르다.**
  - **`search_docs` 에서 `query` 는 필수다.** 없거나 공백뿐이면 `VALIDATION` 이다 —
    문서 검색에는 질의 말고 신호가 없어 필터만으로는 "관련 문서 전부"가 되고, 그것은 설계 위반이다.
  - **`search_events` 에서 `query` 는 선택이다.** 없거나 공백뿐이면 필터 집합이 그대로 결과이고
    `score` 는 `null` 이다 (D34 §3). 이벤트는 필터(project·kind·기간)만으로도 뜻이 있는 질의가 된다 —
    "지난 달 auth 의 실패" 는 낱말이 없어도 완결된 요청이다.
  - 값이 있는데 렉심이 하나도 나오지 않으면 **두 엔드포인트 모두 키워드 술어를 건다.**
    그 갈래를 "질의 없음"으로 접으면 `"???"` 를 친 사람이 필터 집합을 검색 결과로 받는다.
    **결과는 엔드포인트마다 다르다.** `search_events` 는 목록이 하나뿐이라 0건이다 (D34 §3).
    `search_docs` 는 문서 벡터가 있으면 **벡터 팔만 남은 RRF** 이고, 없으면 두 목록이 다 비어 0건이다.
    v1 은 키가 없어 관측상 같지만 규칙이 같은 것은 아니다.
- **한 문서는 최대 2행을 차지한다.** 1은 긴 문서의 서로 다른 절이 함께 걸리는 정당한 경우를 지우고,
  상한 없음은 실측대로 여덟 칸 중 여섯을 한 파일에 준다. 2이면 `top_k=8` 에서 **최소 네 문서**가 보장된다.
- **상한은 병합 뒤 `LIMIT` 앞에 적용한다.** 문서별로 `score DESC, chunk_idx` 로 순위를 매겨
  3위 이하를 버리고, 남은 것을 최종 정렬해 자른다. 그래서 `top_k=8` 의 결과는
  `top_k=12` 결과의 **앞 여덟 줄**이다.
- **버린 행을 다른 문서로 메우지 않는다.** 메우면 `top_k` 가 늘 가득 차 상한이 도는지 아무도 모른다.
  **여덟을 요청하고 다섯이 오는 것이 정상이다** — 그 사실을
  [service-and-mcp.md](../docs/service-and-mcp.md) §검색에 한 줄로 적는다. 결과가 없어서가 아니다.
- **응답에는 무엇이 가려졌는지 나타나지 않는다.** 필드를 늘리지 않았다 —
  값을 하나 더 실으면 행마다 토큰이 붙는다. 대신 그 자리를 `get_file`(7단계)이 받는다.
  해가 없어진 것이 아니라 **받아들여진 것이다**(D24 선례).

### 7. 순서

- **최종 정렬은 `score DESC, d.repo COLLATE "C", d.path COLLATE "C", c.chunk_idx` 다.**
  `kb_documents` 의 `UNIQUE (project, repo, path)` 와 `kb_chunks` 의 `UNIQUE (document_id, chunk_idx)` 가
  이것을 한 project 안의 총순서로 만든다. **같은 입력에 같은 여덟 줄이 나온다.**
- **`repo` 는 오늘 전부 빈 문자열이지만 키에 넣는다.** Q22가 그 컬럼에 의미를 주는 날
  정렬 키를 다시 협상하지 않기 위해서다. 오늘의 비용은 없다.
  → **D60 이 그 날을 앞당겼다** — 의미는 `''` 이고 정렬 키에는 그대로 남는다
- **`c.id` 로 타이브레이크하지 않는다.** 재색인은 청크를 지우고 다시 넣으므로 `bigserial` 이 바뀐다.
  내용이 그대로인데 순서가 달라진다. `(path, chunk_idx)` 는 내용의 자리에서 나오므로 재색인을 넘어 안정하다.
- **`COLLATE "C"` 를 명시한다.** 기본 `ORDER BY path` 는 DB 콜레이션 순서지 바이트 순서가 아니다.
  D30이 스캔 순서에 대해 정한 것과 같은 이유이고, 5단계 검사가 이미 같은 함정을 겪었다.
- **`search_events` 의 정렬은 두 갈래이고 둘 다 여기서 못 박는다.** D34 는 순서를 정하지 않는다 —
  이 결정이 소유한다.

  ```sql
  -- 질의가 있을 때 (키워드 팔의 rank() 도 이 정렬 위에서 매긴다)
  ORDER BY ts_rank(e.tsv, tq, 1) DESC, e.occurred_at DESC, e.id DESC
  -- 질의가 없거나 공백뿐일 때 (score 는 null)
  ORDER BY e.occurred_at DESC, e.id DESC
  ```

  이벤트 팔도 정규화 플래그 `1` 을 쓴다 — 이벤트 텍스트는 청크보다 짧아 동점이 더 잘 나고,
  분해능이 없는 순위는 RRF 에 아무것도 기여하지 않는다.
  **최종 타이브레이크는 `id DESC` 다.** 이벤트 행은 갱신되지도 재삽입되지도 않으므로 `id` 가 안정한 키이고,
  방향은 `occurred_at DESC` 와 같은 쪽으로 맞춘다 — 같은 시각에 저장된 둘 중 나중 것이 앞이다.
  문서 쪽이 `(path, chunk_idx)` 를 쓰는 이유는 재색인이 `bigserial` 을 바꾸기 때문이고,
  이벤트에는 그 경로가 없다 (D24: append-only).
- **이벤트는 목록이 하나뿐이다** (D34: v1 은 이벤트를 임베딩하지 않는다).
  RRF 는 한 목록 위에서 그 순위의 단조 재표기이므로 `score` 는 `1/(60+rank)` 이고 순서는 위 정렬과 같다.
- **왜 v1에서 중요한가:** 9단계가 `kb_query_logs.hit_paths` 를 남기고, `plan.md` §9 완료 조건이
  검색 0건을 `hit_count=0` 으로 요구한다. 같은 질의가 실행마다 다른 행 집합을 돌려주면
  그 원장은 무엇의 기록도 아니다.

### 8. `excerpt`

```sql
ts_headline('simple', <생성식과 같은 텍스트>, <같은 tsquery>,
            'StartSel="",StopSel="",MaxWords=60,MinWords=25,MaxFragments=1')
```

> **2026-12-22 D96 이 위의 `<같은 tsquery>` 와 `MaxFragments=1` 을 바꿨다** — 그 행이 맞힌 낱말만 AND 로 이은 질의이고, 두 조각까지 ` … ` 로 잇는다.
> 입력 텍스트 · 마커 없음 · 앞머리 대체 · 800자는 그대로다.

- **입력 텍스트는 `EMBED_INPUT_SQL`(D86 뒤 이름 `CHUNK_TEXT_SQL`) 이다** — `tsv` 생성식·백필 입력과 **같은 식**이라야
  발췌가 매칭 근거를 보여준다. `content` 에만 걸면 실측대로 `heading_path` 로만 걸린 청크가
  근거 없는 앞머리를 낸다. **파이썬에서 이어 붙이지 않는다** — 그 순간 같은 규칙의 세 번째 사본이 생기고
  5단계가 만든 `IS DISTINCT FROM` 검사가 그것을 물지 않는다(D31).
- **강조 마커를 넣지 않는다**(`StartSel=""`, `StopSel=""`). 마커는 토큰이고 모델이 되받아 쓴다.
- **키워드로 걸리지 않은 행에는 `ts_headline` 을 쓰지 않는다.** 벡터로만 걸린 행과 낱말이 없는 질의가 그 경우다.
  매칭이 없으면 출력 길이가 통제되지 않는다 — 실측에서 2자짜리 발췌가 나왔다.
  그 행의 `excerpt` 는 ~~**`left(content, 800)`** 이다~~ → **2026-12-09** (감사 F123): `content` 의 앞머리이고
  **바로 아래 800자 규칙을 그대로 탄다** — SQL 이 상한보다 한 글자 더 가져오고 `search.clip_excerpt` 가 799자 + `…` 로 자른다.
  `left(content, 800)` 은 말줄임표가 없어 아래 줄과 어긋났고 코드는 아래 줄을 따랐다.
  어느 쪽이든 결과는 하나의 결정론적 문자열이다.
- **800자에서 자르고, 잘렸으면 앞 799자 + `…`(U+2026) 한 글자다.** 붙이지 않으면 절단과
  청크의 끝을 구분할 수 없다. **그 글자(와 D96 이 두 조각 사이에 넣는 ` … `)가 API 가 넣는 유일한 문자다** — 빈 결과에 문장을 넣지 않는 금지와 다르다.
- 응답 본문의 천장은 `top_k` × 800 = **9,600자**다. `top_k` 와 함께 토큰 불변식을 지탱하는 두 번째 장치다.
- **`ts_headline` 은 `LIMIT` 뒤에만 돈다.** 후보 풀에 걸면 원문을 그만큼 다시 파싱한다.

### 9. 코드 배치

- **병합·문서당 상한·정렬은 DB 를 모르는 순수 모듈**(`src/sillok/search.py`)이고 SQL 은 `service.py` 에만 있다(D19).
  `ingest.py` 선례와 같은 갈래이고 이유도 같다 — 검사가 싸다.
- **`WHERE c.id = ANY(…)` 는 순서를 보존하지 않는다.** 마지막 본문 조회 뒤 파이썬이
  병합 순서대로 다시 늘어놓는다. 이것을 빠뜨리면 결정성이 조용히 무너진다.

### 어겨지면 무엇이 비명을 지르는가

| 규칙 | 어겨지면 | 무엇이 무는가 |
|---|---|---|
| 벡터 목록에 `IS NOT NULL` | 벡터 없는 청크가 벡터 상위로 병합에 들어간다 | 6단계 DB 검사 — 벡터 0개인 색인에서 벡터 후보가 0행임을 단언 |
| 순위는 `rank()` | 정렬 타이브레이크가 점수로 샌다 | 6단계 순수 검사 — 동점 입력에 같은 순위가 나오는지 |
| 필터는 두 팔의 WHERE | 걸러질 행이 후보 칸을 먹는다 | 6단계 DB 검사 — 필터로 배제될 문서를 상위에 놓고 결과 수를 본다 |
| 최종 정렬이 총순서 | 같은 질의가 실행마다 다른 행을 자른다 | 6단계 DB 검사 — 동점 무리를 만드는 질의를 반복 호출해 같은 목록 단언 |
| `COLLATE "C"` | 같은 색인이 DB 로케일마다 다른 순서를 낸다 | 위와 같은 검사가 로케일 의존 문자를 포함한 경로로 |
| 문서당 2행 | 한 문서가 `top_k` 를 다 가져간다 | 6단계 DB 검사 — 한 문서에 매칭 청크 다섯을 만들고 2행을 단언 |
| 상한 미달을 메우지 않음 | 상한이 도는지 알 수 없게 된다 | 같은 검사가 반환 행 수를 함께 단언 |
| `top_k` 는 앞자리 성질 | 8의 결과가 12의 앞 여덟이 아니게 된다 | 6단계 순수 검사 — 같은 후보로 8과 12를 만들어 앞 여덟을 대조 |
| `search_docs` 는 `plainto_tsquery` | 사용자 오타가 `INTERNAL` 이 되거나 색인 전체가 매칭된다 | 6단계 검사 — `&`·`-단어`·`""` 입력이 예외 없이 지나는지 |
| 질의 임베딩 실패는 `INTERNAL` | 고장이 정상 상태와 같은 모양으로 200에 나간다 | 6단계 검사 — 임베딩을 실패시키고 500과 고정 문구를 단언 |
| `top_k` 범위 밖은 `VALIDATION` | 조용히 12로 접혀 호출자가 자기 요청을 오해한다 | 6단계 검사 |
| `excerpt` 가 생성식과 같은 텍스트 | `heading_path` 로 걸린 행의 발췌에 질의어가 없다 | 6단계 DB 검사 — 제목에만 낱말이 있는 청크로 |
| `excerpt` 800자 + 절단 표시 | 응답 하나가 토큰 불변식을 깨거나 절단이 감춰진다 | 6단계 DB 검사 — 최장 청크로 상한과 말줄임표 단언 |
| `score` 미정규화 | 1위가 언제나 만점이 되어 확신처럼 읽힌다 | 6단계 DB 검사 — 아무거나 걸리는 질의의 1위가 `1/(k+1)` 임을 단언 |
| 후보 풀이 고정 | `top_k` 가 결과의 내용까지 바꾼다 | ~~**없다** — 두 목록이 다 차는 상태를 만들려면 키가 필요하다. 순수 검사로 병합 함수만 잠근다~~ → **2026-12-08**: 6단계 DB 검사 `test_the_candidate_pool_is_sixty_per_arm_whatever_top_k` — `_embed` 를 가로채 두 팔을 60행 넘게 채우고, **팔마다** 60번째 행이 들고 61번째 행이 빠지는지(그 행들을 다른 팔의 풀 안에 세워 한 팔의 경계만 움직여도 결과가 갈리게), `top_k` 1–11 의 결과가 12 의 앞자리인지 단언 → **2026-12-20 (D86)**: 팔이 하나라 `test_the_candidate_pool_is_sixty_whatever_top_k` 로 다시 썼다 — 문서당 상한이 풀 안의 행을 걷어내 풀의 경계(59·61)를 본다 |
| `ts_rank` 정규화 `1` | 키워드 순위의 분해능이 사라진다 | **없다** — 덜 맞는 것은 실패로 보이지 않는다. 상수와 근거를 주석에 남기는 것이 전부다 |

D28이 정한 대로, **통과 출력만으로는 규칙이 살아 있는지 알 수 없다.** 위에서 "없다"로 남은 ~~둘은~~ → **2026-12-08 부터 하나(`ts_rank` 정규화)는**
검사를 만들 수 없는 자리이지 만들지 않아도 되는 자리가 아니다 — 키가 있는 상태의 검사 경로가
D31이 남긴 숙제와 같은 자리에서 함께 열린다.

> **2026-09-16 전수 대조.** 이 표의 `plainto_tsquery` 행이 약속한 검사가 **트리에 없었다** —
> `&`·`-단어`·`""` 를 보내는 검사가 하나도 없었다. 같은 날 채웠고, 이벤트 쪽
> `websearch_to_tsquery` 행과 **같은 입력 목록**으로 잠갔다 (클라이언트는 파서를 고르지 않는다).
>
> `없다` 둘 중 **후보 풀 행의 이유는 낡았다** — 그때는 두 목록을 채우려면 키가 필요했는데,
> 지금은 검사가 `_embed` 를 가로채 벡터를 직접 넣는다. ~~만들 수 있는 자리가 됐고 아직 없다.~~
> → **2026-12-08 에 생겼다** (위 표의 행). 그래서 `없다` 로 남은 것은 이제 `ts_rank` 정규화 행 하나다.
> → **2026-12-20 D86 이 `_embed` 를 지웠다** — 그 검사는 키워드 팔 하나로 다시 썼다 (위 표의 행).
> `ts_rank` 정규화 행의 이유(`덜 맞는 것은 실패로 보이지 않는다`)는 그대로 참이다.
>
> **2026-09-17: 이 표의 검사 지시 둘이 낡았다.** 실측이 갈랐다.
> `필터로 배제될 문서를 상위에 놓고 결과 수를 본다` 는 고장을 못 본다 — 풀이 자르지 않으면
> 팔에서 걸러도 병합 뒤에 걸러도 결과가 같다. **풀보다 많이 쌓고 대상을 뒤로 보내야** 갈린다.
> `COLLATE "C"` 행의 `위와 같은 검사가 로케일 의존 문자를 포함한 경로로` 도 그렇다 —
> 최종 순서는 파이썬이 정하므로 그 검사로는 `COLLATE` 를 지워도 안 붉어진다.
> 그 절이 사는 자리는 **후보 풀을 고르는 `ORDER BY`** 이고, 검사도 그쪽으로 옮겼다.

### 기존 결정을 뒤집지 않는다

- **D2 그대로.** 키가 없으면 벡터 목록이 비고 결과는 키워드 순서다. 분기가 아니라 같은 공식이다.
- **D14 그대로.** 구성은 `simple` 이고 이 결정이 더하는 것은 정규화 플래그와 파서다.
- **D21 그대로.** 빈 결과는 200에 `{ "results": [] }` 이고, 새 에러 코드도 새 발신 조건도 없다.
  파서 선택은 오히려 D21이 `INTERNAL` 로 접을 일을 없앤다.
- **D23 그대로.** `event_stats` 는 벡터를 쓰지 않고 이 결정은 통계 경로를 건드리지 않는다.
- **D25 그대로.** `top_k` 범위와 빈 `query` 검증은 서비스에 두고 DDL 에 CHECK 를 더하지 않는다.
- **D30·D31·D32 그대로.** `commit_sha` 는 v1 내내 빈 문자열로 응답에 남고(→ 2026-12-21 D88 이 채운다),
  부분 임베딩이 정상 상태라는 D31의 선언이 D33 §2의 `IS NOT NULL` 규칙의 근거다.
- **새 마이그레이션이 없다.** 실측에서 190행 질의는 밀리초이고 플래너는 GIN 조차 쓰지 않는다.
  **이 규모에서 느려서 틀리는 것은 없다 — 틀려서 틀린다.**

### D14 오귀속 정정 — HNSW 는 이제 D33 이 소유한다

`HNSW 는 D14 가 이미 미룬 자리다`(D31 본문)라는 문장은 **틀렸다.**
D14는 `본문 한·영 혼용, tsvector 구성 simple` 이고 HNSW 와 무관하다.
HNSW 를 미룬 문장은 [data-model.md](../docs/data-model.md)와 [plan.md](../docs/plan.md)에만 있었고
D 번호가 붙어 있지 않았다 — 지금까지 그것은 결정이 아니라 산문이었다.

**D33이 그 자리를 소유한다: v1은 HNSW 를 만들지 않는다.** 근거는 실측이다 —
청크 190행에 채워진 벡터 0개이고 전 구간 스캔이 밀리초다. 인덱스가 이득을 내는 규모가 아니다.
만드는 결정은 별도 번호를 받고, 그때 함께 정해야 할 것을 여기 적어 둔다:
**마이그레이션 러너는 파일 하나가 트랜잭션 하나이므로 `CREATE INDEX CONCURRENTLY` 를 쓸 수 없고**(D32),
인덱스 생성은 `serve` 기동 시 bind 전에 테이블을 잠근 채 돈다(D17).
그리고 `IF NOT EXISTS` 는 같은 이름이 **다른 모양**으로 있으면 고치지 않고 러너는 성공을 보고한다 —
인덱스 종류를 바꾸는 변경은 그 자체로 조용히 실패한다.

**옛 문구는 게이트의 `RETIRED` 에 등록한다.**

### 낡는 사본은 다섯이다

- [CLAUDE.md](../CLAUDE.md) 검색 규칙의 `(병합 방식 미정 — Q8)`
- [data-model.md](../docs/data-model.md) §검색의 `가능하면 RRF로 합친다`
- [plan.md](../docs/plan.md) §6 의 같은 요약 줄
- [service-and-mcp.md](../docs/service-and-mcp.md) §검색 — `score`·`excerpt` 설명과
  "`top_k` 보다 적게 올 수 있다" 한 줄을 **더한다**
- [open-questions.md](../docs/open-questions.md) Q8 에 `— **해결 → D33**`

[conventions.md](../docs/conventions.md) 문서 지도에는 **검색 병합·순위·`score` 정의·`excerpt` 구성**을
소유한 파일이 없었다 — `score` 가 응답에 **있다**는 사실에는 소유자가 있었고
**무엇을 뜻하는가**에는 없었다. 지도의 ADR 행에 그것을 더한다.

### D33이 닫지 않는 것

- **검색 한 번의 문장들(키워드 팔·벡터 팔·발췌)은 각자의 스냅숏이다.** 그 사이에 커밋된 동시 ingest 가 같은 문서의 청크를 갈면(D32 — 지우고 넣는다)
  그 행은 결과에서 **조용히 빠진다** — 남은 행의 순서와 `score` 는 그대로이고, 결과는 순위에 든 행보다 적을 수 있다.
  오류로 만들지 않는 것은 그것이 클라이언트 잘못도 서버 결함도 아니어서다.
  같은 `(repo, path, chunk_idx)` 가 두 팔에 옛 행·새 행으로 오면 RRF 는 먼저 더한 키워드 팔의 행(옛 id)을 남기고, 그 id 가 발췌에서 빠진다 —
  `tests/test_search.py` 가 두 팔 사이를, `tests/test_search_db.py` 가 팔과 발췌 사이를 잠근다 (감사 F019)
- **키가 죽어도 헬스체크는 초록이다.** `kb_status` 도 compose 의 healthcheck(`/v1/status`)도 임베딩 제공자를 부르지 않는다.
  제공자를 부르는 자리는 둘이다 — `search_docs` 는 질의마다 부르고 실패하면 `INTERNAL`(위 D33 §4)이며 원인은 그 프로세스의 로그에 있다
  (HTTP·`POST /mcp` 는 `api`, stdio 는 `sillok mcp` 의 stderr).
  ingest 백필(D31 — 벡터가 빈 청크가 있을 때)은 실패하면 run 이 `partial` 이고 원인은 `kb_ingest_runs.error` 에 있다
  (`sillok ingest` 는 그것을 stderr 에 싣고 종료 코드 1). 그 뒤 현황의 `chunks_without_embedding` 이 0 이 아니게 된다.
  진단 절차는 [operations.md](../docs/operations.md)가 적는다 (감사 F002)
- ~~**Q9 미해결**~~ — **D34 가 같은 자리에서 닫았다.** 이 결정은 이벤트 쪽에
  병합 공식·`score` 정의·정렬 두 갈래를 주지만 **합칠 목록을 주지 않았다.**
  D34 의 `004` 가 `kb_events.tsv` 를 만들면서 그 목록이 생겼다 — 둘이 함께 6단계를 열었다
- **`plainto_tsquery` 의 AND 가 재현율을 얼마나 깎는지 재지 않았다.** `임베딩 백필 경로` 가 0건인 것은
  실측했지만 실사용 질의 분포가 없다. 조사가 붙어 다른 토큰이 되는 손실은 `simple` 구성(D14)의 성질이고
  `kb_chunks` 와 `kb_events` 에 똑같이 걸린다 — **v1 은 그것을 받아들인다.**
  9단계 `kb_query_logs` 에 `hit_count=0` 이 쌓이는 것이 이 결정을 다시 볼 신호다
  → **2026-09-04: 그 신호가 `search_docs` 쪽에서 죽는다는 것이 실측으로 드러났다.**
  ~~키가 있으면~~ 벡터 팔이 필터 없는 모든 질의에 후보를 채우므로 `hit_count=0` 이 쌓이지 않는다.
  → **2026-09-15: 조건은 키가 아니라 문서 벡터다.** 키만 있고 `embedding` 이 NULL 이면 그 팔이 빈다 (D65).
  이 결정을 다시 볼 방법을 다시 정해야 한다 →
  [open-questions.md](../docs/open-questions.md) **Q33**
- **`RRF_K = 60` 을 이 색인에서 검증하지 않았다.** 목록이 하나뿐이라 `k` 는 순서에 아무 영향이 없다.
  두 목록이 다 차는 상태를 이 저장소는 아직 만들 수 없다 — 키가 필요하고 `--profile test` 는 키를 갖지 않는다
  → **2026-09-04 에 키를 넣고 쟀다.** 돌아온 여덟 행이 전부 `1/(60+a) + 1/(60+b)` 로 분해됐고,
  `k=60` 은 점수를 납작하게 만들면서(1위/8위 = `1.142`) **순서를 수렴시킨다** — 60·200·1000 이 같은 순서고
  20 이하가 다르다. 한 팔에서만 상위인 행을 누르는 값이다.
  측정치는 **이벤트 원장**에 있다 (`search_events project=sillok module=search`, 이벤트 `137912`).
  → **그 행도 원장에 없다** (위 D31 의 `137911` 과 같다, 감사 F030). 남은 것은 위 서술뿐이고 그 행이 담았던 기록은 잃었다.
  두 팔 RRF 의 분해를 생산 색인에서 다시 잰 것은 원장 이벤트 `732`(2026-09-12) 이고(원장 백업 넷 모두에 있다, 2026-12-08 확인), `k` 비교는 거기 없다
  **`--profile test` 가 키를 갖지 않는 것은 그대로다** — 검증했다는 것이지 검사 경로가 생겼다는 뜻이 아니다
- **문서당 상한 2가 가린 행을 소비자가 알 방법이 없다.** 필드를 늘리지 않기로 한 대가다
- **`score` 를 임계값으로 쓰는 소비자를 막을 장치가 없다.** 계약과 도구 설명이 말할 뿐이고,
  1위가 언제나 `0.016393` 인 것은 두 목록이 다 차는 날 더 이상 참이 아니다
  → **그 날이 2026-09-04 였다.** 키를 넣으니 1위가 `0.016393` 에서 `0.031545`(`run 11552`) 가 됐고,
  그 값을 [plan.md](../docs/plan.md) 에 적자 **그 문서가 다시 색인돼** `0.031319`(`run 11686`) 로 또 움직였다.
  임계값을 못 쓰는 이유의 실물이다 — 같은 질의의 1위 점수가 **색인의 상태만으로** 두 배가 되고,
  그 뒤에도 문장 하나에 흔들린다.
  **그래서 그 값은 이제 문서에 두지 않는다** — 위 서술의 값을 따라가려면 이벤트 `137912` 를 본다
  → `137912` 도 두 run 도 생산 원장에 없다 (감사 F030). 남은 것은 위 두 값뿐이고 그 run 들의 기록은 잃었다 —
  이벤트 `732` 는 다른 질의의 1위가 두 팔로 분해되는 것만 보여 준다
- **페이지네이션은 없다**(Q13). `top_k` 를 넘는 결과를 보는 방법이 없다
  → **D58 이 그것을 결정으로 못 박았다** (v1 밖)
- **이벤트 히트를 `kb_query_logs` 의 어디에 적을지 정하지 않았다.** `hit_paths` 는 `text[]` 인데
  `search_events` 의 결과는 경로가 아니라 `id` 다. **그때까지 이벤트 질의는 `hit_paths` 를 NULL 로 두고
  `hit_count` 만 쓴다** — 잠정 규칙이고 9단계가 확정한다.
  → **D49 가 그 잠정 규칙을 그대로 확정했다.** 이벤트는 NULL 이다
- **Q22가 열려 있다.** 정렬 키에 `repo` 를 넣었지만 그 값의 의미는 정해지지 않았다
  → **D60 이 닫았다** — 의미는 `''` 이고 응답에 싣지 않는다. 정렬 키는 그대로다
- **`ts_headline` 의 실행 비용을 재지 않았다.** 12행 × 최대 2047자라 문제가 될 규모가 아니라고
  판단했을 뿐 실측하지 않았다. 6단계 구현이 확인할 자리다


## D34 — 이벤트의 키워드 경로 · `pg_trgm` · 이벤트 벡터 (2026-09-01 확정)

> **2026-12-22 D96 이 연산자 없는 질의의 길을 바꿨다.** websearch 가 부정·OR 을 읽었거나 `"` 가 있는 질의는 아래 `websearch_to_tsquery` 그대로이고,
> 없는 질의는 D96 의 덮음 규칙(조사·어미 떼기 · 머리 일치 · 질의 무게의 45% → D112 의 문턱)으로 찾는다. 내는 행은 여전히 필터 안의 행뿐이고, 무게는 project 전체에서 센다.

[open-questions.md](../docs/open-questions.md) Q9를 마감한다. 6단계를 막는 둘 중 하나다.

| ID | 선택 | 결정 내용 | 닫은 질문 |
|---|---|---|---|
| D34 | A | `kb_events` 에 `tsv` 생성 컬럼과 GIN 을 `004` 로 더한다 — 입력은 `title`·`summary`·`root_cause`·`resolution` 넷. **`pg_trgm` 은 v1에서 쓰지 않기로 정하고** 선언은 남긴다. **v1은 이벤트를 임베딩하지 않는다** — `search_events` 에 벡터 갈래를 두지 않고 `kb_events_hnsw` 도 만들지 않는다 | Q9 |

**Q9가 든 셋은 서로 다른 결함이 아니라 같은 부류의 세 얼굴이다 — 검색이 조용히 덜 맞히는 것.**
`tsv` 가 없으면 `search_events(query=…)` 는 필터만 남고, 그 응답은 200에 `{ "results": [] }` 다.
D21이 빈 결과를 오류가 아니라고 못 박았으므로 클라이언트는 계약대로 "Sillok 에 없음"이라고 말한다.
**있는 이벤트를 없다고 말하는데 어디에도 오류가 없다.**
전부 NULL 인 벡터에 `<=>` 를 거는 것도, 임계값이 SQL 밖에 있는 `pg_trgm` 연산자를 쓰는 것도 같은 모양으로 틀린다.

### 조용히 틀리는 자리

| 자리 | 어떻게 조용히 틀리는가 | 이 결정이 고른 것 |
|---|---|---|
| 이벤트 키워드 | 수단이 없어 질의어가 무시된다. 필터만 걸린 집합이 나가고 오류는 없다 | `kb_events.tsv` + GIN |
| 생성식의 NULL | `coalesce` 없이 이으면 `root_cause` 하나가 NULL 인 행의 `tsv` 가 통째로 NULL 이 되어 **어떤 질의에도 안 걸린다** | 네 필드를 전부 `coalesce` 로 감싼다 |
| 생성식 변경 | `ADD COLUMN IF NOT EXISTS` 는 컬럼이 있으면 **식이 달라도 건너뛴다.** 파일과 DB 가 갈라지고 러너는 성공을 보고한다 | 식을 모듈 상수로 두고 DB 의 실제 식과 대조하는 검사 |
| 사전 이름 | 색인은 `simple`, 질의는 다른 구성이면 히트가 0이다. 오류가 아니다 | 사전 이름도 같은 상수에서 나온다 |
| 렉심 0개 질의 | 값이 있는 질의를 "질의 없음"으로 접으면 **최근 이벤트가 검색 결과로 나간다** | 값이 있으면 술어를 걸고 0건을 돌려준다 |
| `pg_trgm` 의 `%` | 기본 임계값에서 짧은 질의는 아무것도 맞히지 못한다. **인덱스는 쓰이고** recheck 가 전량을 버린다 | v1에서 쓰지 않는다 |
| `pg_trgm` 의 `%>` | 임계값이 SQL 이 아니라 세션 GUC 다. 같은 질의가 서버 설정에 따라 다른 집합을 돌려준다 | 위와 같다 |
| 이벤트 벡터 | 전부 NULL 인 컬럼에 `<=>` 를 걸면 거리가 NULL 이라 **정렬이 물리 순서**가 된다 | v1은 벡터 갈래를 두지 않는다 |
| 이벤트 백필 | ingest 로 채우면 마지막 run 이후에 저장된 이벤트만 벡터가 없다 — 같은 질의의 순서가 **색인 주기**에 따라 달라진다 | 위와 같다 |
| `save_event` 인라인 임베딩 | 실패에 거절하면 Git 에 원본 없는 데이터를 잃고, 받아들이면 그 행은 영원히 NULL 이다 (Q7의 함정) | 위와 같다 |

### 실측 — `simple` 이 조사를 붙인 채 색인한다

이 저장소의 색인본(190 청크)에서 같은 텍스트를 놓고 셋을 비교했다.

```text
질의             tsv    부분문자열   %> (word_similarity)
이벤트            26        30        30
이벤트를           3         3        30
임베딩            19        28        28
마이그레이션       13        22        22
색인              32        55        48
save_event        15        15        24
kb_events         11        14        43
2026-08-31        43        43        47

to_tsvector('simple','… save_event … 2026-08-31')
  -> '-08' '-31' '2026' 'event' 'save' …
```

식별자와 날짜는 온전히 걸린다. 손실은 한국어 명사에만 있고 32~42%다 —
조사가 붙으면 다른 토큰이기 때문이다.
**이 손실은 이벤트의 성질이 아니라 D14(`simple`)의 성질이고, `kb_chunks` 가 이미 같은 손실을 안고 있다.**

### 실측 — `pg_trgm` 을 그대로 쓰면

```text
pg_trgm.similarity_threshold         0.3
pg_trgm.word_similarity_threshold    0.6

질의           max(similarity)   % 히트   max(word_similarity)   <% 히트
오프셋             0.0423           0            0.7500            1
save_event         0.1571           0            1.0000            1

EXPLAIN (ANALYZE) SELECT count(*) FROM big WHERE txt % '오프셋';   -- 5만 행
  Bitmap Heap Scan (actual rows=0)
    Rows Removed by Index Recheck: 50000
    ->  Bitmap Index Scan on big_trgm (actual rows=50000)

%> 5만 행 순차 스캔 402 ms   ·   같은 결과를 내는 ILIKE '%…%' 58 ms
```

`%` 는 **인덱스를 타고, 전량을 recheck 로 버리고, 0건을 돌려준다.** 오류는 없다.
`%>` 는 맞히지만 위 표에서 `kb_events` 를 14 대신 43으로 부풀리고 `색인` 은 55 대신 48로 **덜** 맞힌다 —
부분 문자열의 상위집합도 부분집합도 아니다. 그리고 그 경계를 정하는 것은 SQL 이 아니라 GUC 다.

### 실측 — 생성 컬럼을 나중에 더하는 비용과 함정

```text
-- kb_events 모양 5만 행에 생성 컬럼을 나중에 더한다
ALTER TABLE ev ADD COLUMN IF NOT EXISTS tsv tsvector GENERATED ALWAYS AS (…) STORED;
ALTER TABLE                     968 ms    기존 5만 행 전부 채워짐 (tsv NULL 0건)
테이블 14 MB -> 36 MB (재작성)  ·  잠금 AccessExclusiveLock
CREATE INDEX … USING gin (tsv)  700 ms

-- 같은 파일의 식을 고쳐 다시 돌린다 (D17 러너는 매 기동 전부 재실행한다)
NOTICE:  column "tsv" of relation "ev" already exists, skipping
ALTER TABLE                              <- 러너는 성공을 보고한다
pg_get_expr -> (옛 식 그대로)             <- 파일과 DB 가 갈라졌다

-- coalesce 를 빼면
root_cause = NULL 인 행:  tsv IS NULL = t,  어떤 질의에도 안 걸린다 (오류 없음)

-- 한 인자 형태는 애초에 못 쓴다
ALTER TABLE b ADD COLUMN tsv tsvector GENERATED ALWAYS AS (to_tsvector(t)) STORED;
ERROR:  generation expression is not immutable

-- PG16 에는 생성식을 바꾸는 문법이 없다
ALTER TABLE kb_chunks ALTER COLUMN tsv SET EXPRESSION AS (…);
ERROR:  syntax error at or near "EXPRESSION"
```

두 번째 블록이 이 결정의 검사 하나를 강제한다 — **파일은 새 식을 말하는데 DB 는 옛 식을 갖고,
러너는 성공을 보고한다.** 마지막 블록은 개정 비용을 정한다(아래 §1).

### 실측 — 벡터가 전부 NULL 인 컬럼에 거리를 걸면

```text
SELECT id, embedding <=> '[0,0,…]'::vector AS distance FROM ev ORDER BY 2 LIMIT 8;
 id | distance
  1 |            거리가 전부 NULL -> 정렬 키가 없다. 반환 순서는 물리 순서다. 오류 없음.
SELECT count(*) FROM ev WHERE embedding IS NOT NULL;  -> 0
```

### D34 선택지

| ID | A | B | C | 버린 이유 |
|---|---|---|---|---|
| D34 키워드 | `tsv` 생성 컬럼 + GIN (`kb_chunks` 와 같은 모양) | `ILIKE '%q%'` 만 | 애플리케이션이 `to_tsvector` 를 계산해 일반 컬럼에 넣는다 | B는 다중 낱말·구문을 받는 수단을 잃는다. C는 저장 시점의 코드가 값을 만들어 **옛 행이 옛 규칙으로 남고 아무도 모른다.** 생성 컬럼은 `ALTER` 하나가 기존 행까지 다시 계산한다(실측) |
| D34 입력 필드 | `title`·`summary`·`root_cause`·`resolution` | `summary` 만 (벡터와 같게) | 위 넷 + `payload` | B는 "왜 깨졌나 / 어떻게 고쳤나"를 묻는 질의를 놓친다 — 실측에서 `root_cause` 에만 있는 낱말은 어느 쪽으로도 안 걸렸다. C는 클라이언트가 넣는 임의 JSON 을 색인에 들여 `tsv` 크기의 상한을 없애고 `payload` 내부 값이 히트로 새어 나온다 |
| D34 `pg_trgm` | 선언을 남기고 **쓰지 않는다고 적는다** | 지금 쓸 자리를 준다 | 선언을 뺀다 | B는 위 실측이 막는다 — `%` 는 0건, `%>` 는 식별자에서 3배로 부풀고 `색인` 에서는 덜 맞히며 경계가 GUC 다. C는 **D17 러너가 매 기동 재실행하는 파일에 `DROP EXTENSION` 을 넣는 것**이다 |
| D34 이벤트 벡터 | v1은 채우지 않는다 | `save_event` 가 인라인으로 임베딩 | D31의 백필을 이벤트로 넓힌다 | B는 Git 에 원본이 없는 유일한 쓰기 경로를 외부 API 에 묶는다 — 실패하면 이벤트를 잃거나(거절) 그 행이 영원히 NULL 이다(수용). C는 이벤트가 계속 쌓이고 ingest 는 가끔 도니 **부분 벡터가 과도 상태가 아니라 정상 상태**가 되고, 같은 질의의 순서가 색인 주기에 따라 달라진다 |

### 1. `004_event_tsv.sql` — 컬럼 하나와 인덱스 하나

```sql
ALTER TABLE kb_events ADD COLUMN IF NOT EXISTS tsv tsvector
  GENERATED ALWAYS AS (
    to_tsvector('simple',
      coalesce(title, '')      || ' ' || coalesce(summary, '')    || ' ' ||
      coalesce(root_cause, '') || ' ' || coalesce(resolution, ''))
  ) STORED;

CREATE INDEX IF NOT EXISTS kb_events_tsv ON kb_events USING gin (tsv);
```

- **DDL 정본은 [data-model.md](../docs/data-model.md) 다. 거기를 먼저 고친다**(D30 선례).
  `002` 는 주석 외에 고치지 않는다 — 이미 테이블이 있는 DB 에서는 조용히 무시된다.
  `003` 이 같은 이유로 남긴 주석과 짝을 맞춰 `004` 에도 ~~**정본 DDL 과 실제 컬럼 순서가 갈라진다**~~는 사실을 적는다.
  → **2026-12-09** (감사 F065): `kb_events` 는 **갈라지지 않는다** — 정본 DDL 도 `tsv` 가 마지막 컬럼이라
  `ALTER` 가 끝에 붙인 순서와 같다(파서 실측). 갈라지는 것은 `003` 의 `kb_ingest_runs.files_deleted` 다(D98 의 `009` 두 컬럼도 갈라진다).
  어느 표가 갈라지는지는 `tests/test_schema_contract.py` 가 잰다.
- **백필 코드가 없다.** 생성 컬럼이라 `ALTER` 가 기존 행을 전부 채운다(실측).
  Q7의 함정이 이 경로에는 생기지 않는데, 값의 출처가 **행 자신**이고 외부 API 가 아니기 때문이다.
  `save_event` 는 이 컬럼을 쓰지 않는다 — `GENERATED ALWAYS` 는 쓸 수 없다.
- **비용은 테이블 재작성이고 잠금은 `AccessExclusiveLock` 이다**(실측). D17이 이것을 bind 전에 돌린다.
  오늘 `kb_events` 는 0행이라 즉시 끝나고, `IF NOT EXISTS` 라서 **재작성은 DB 당 한 번**이다.
- **`CREATE INDEX CONCURRENTLY` 를 쓸 수 없다** — 러너는 파일 하나를 트랜잭션 하나로 돌린다(D32).
- **입력 네 필드는 v1 고정이다.** PG16에는 생성식을 바꾸는 문법이 없고(실측),
  `DROP COLUMN` + 재추가를 마이그레이션 파일에 넣으면 **기동마다 테이블을 다시 쓴다**(D31이 경고한 부류).
  식을 바꾸려면 D34 개정과 **일회성 복구 SQL**(마이그레이션 파일이 아니라 사람이 한 번 돌리는 문장)이 함께 온다.
- 파괴적 문장을 넣지 않는다. `UPDATE`·`DELETE` 는 매 기동 다시 돈다.

### 2. 무엇을 잇는가

- **네 필드를 이 순서로, 전부 `coalesce` 로 감싸고, 구분자는 한 칸이다.**
  `title`·`summary` 는 NOT NULL 이지만 감싼다 — 규칙이 필드마다 다르면 다음 사람이 `root_cause` 에서도 뺀다.
  실측 그대로 그 순간 행 하나가 검색에서 사라진다.
- **`payload`·`module`·`related_doc_path`·`severity` 는 넣지 않는다.** 앞의 하나는 임의 JSON 이고
  나머지는 필터 축이다. 필터로 풀 것을 키워드로 푸는 것은 이미 금지돼 있다.
- **식은 모듈 상수 하나에서 나온다** — `EVENT_TSV_INPUT_SQL`(D31의 `EMBED_INPUT_SQL` 선례).
  사전 이름도 상수 `TS_CONFIG` 로 두고 **질의 쪽이 같은 상수를 쓴다.**
- **`root_cause`·`resolution` 으로 걸린 히트는 응답만 보고 설명할 수 없다.**
  `search_events` 응답 여덟 필드에 그 둘이 없다. 네 필드를 색인하기로 한 대가이고,
  원문은 `get_event`(7단계)에서 본다. **응답 계약은 D34가 바꾸지 않는다.**
- **벡터와 키워드의 입력이 다르다.** D31은 `kb_chunks` 에서 둘을 같은 식으로 맞췄다.
  이벤트는 임베딩 입력이 `summary` 만이고 키워드 입력이 넷이다. v1에는 이벤트 벡터가 없으므로
  어긋날 대상이 없지만, **이벤트 벡터를 채우는 결정은 이 비대칭을 먼저 봐야 한다.**

### 3. 질의 쪽

- `websearch_to_tsquery('simple', query)` 를 쓴다. 어떤 문자열도 오류 없이 받는다(실측).
  `to_tsquery` 는 문법 오류를 던지고 D21이 그것을 `INTERNAL` 로 접는다 — 클라이언트 입력 문제가 서버 결함으로 보고된다.
  → **D68: 문법으로는 그렇고 길이는 다르다.** 약 2만 낱말에서 `StatementTooComplex` 였다 —
  이제 벗긴 질의가 2000자를 넘으면 SQL 전에 `VALIDATION` 이다.
  → **D76: 문법으로도 다 받지는 않는다.** 피연산자 없이 이어진 `-` 서른셋은 `XX000`(`tsquery stack too small`)이었다 —
  이제 질의만 먼저 파싱해 그 오류를 `VALIDATION` `query could not be parsed` 로 돌려준다.
- **필터가 먼저다.** `project`·`kind`·`module`·기간을 건 뒤 남은 집합에 `tsv` 를 건다.
  필터 조립은 `event_stats` 의 관용구를 넓혀 쓴다.
- **질의의 세 갈래.** 규칙의 소유자는 **D33** 이고 여기서는 이벤트 쪽 결과만 적는다.
  - `query` 가 없거나 **공백뿐**이면 술어를 걸지 않는다. 필터 집합이 그대로 결과이고 `score` 는 `null` 이다.
  - `query` 에 값이 있는데 **렉심이 하나도 나오지 않으면**(구두점뿐) **술어를 건다.** 결과는 0건이다.
  - 그 밖에는 `tsv @@ tq` 를 건다.
  - → **D69**: 빈 tsvector 에도 참인 질의(부정만 있는 `-낱말`, `낱말 OR -낱말`)도 **술어를 걸고 0건이다.**
    질의 없음으로 접지 않는다 — 접으면 필터 집합이 나간다
  두 번째 갈래를 첫 번째로 접으면 **`"???"` 를 친 사람이 최근 이벤트를 검색 결과로 받는다.** 오류는 어디에도 없다.
  빈 결과는 오류가 아니다(D21). **정렬은 D33 이 두 갈래로 못 박았다.**

### 4. `pg_trgm` — 쓰지 않는다, 그리고 그것을 검사가 지킨다

- **선언은 남긴다.** 이유 셋: `CREATE EXTENSION IF NOT EXISTS` 는 이미 멱등하고 해가 없다,
  빼려면 매 기동 도는 파일에 `DROP` 을 넣어야 한다, 그리고 **그 확장을 요구하는 문장에는 D 번호가 없다** —
  고정값 블록과 D17의 파일 목록에 이름으로만 있다. **D34가 이 자리를 처음으로 소유한다.**
  [conventions.md](../docs/conventions.md) 문서 지도에 그 소유자를 더한다.
- **쓰지 않기로 한 선언은 검사가 없으면 다음 사람이 조용히 쓴다.** 그래서 검사를 **둘** 만든다.
  - **상시 게이트**(`scripts/check-layout.mjs`)가 `src/**` 와 **`migrations/**`** 에서
    trgm 연산자(`%`·`%>`·`<%`)와 연산자 클래스(`gin_trgm_ops`·`gist_trgm_ops`)를 찾는다.
    **trgm 인덱스가 실제로 들어올 자리가 `migrations/` 다** — 거기를 안 보면 검사가 헛돈다.
    새 게이트에는 `scripts/check-layout.test.mjs` 주입을 함께 넣는다.
  - **DB 검사**가 스키마에 trgm 연산자 클래스를 쓰는 인덱스가 0개임을 단언한다.
    기존 검사는 확장이 *설치됐는지*만 단언한다. 그 짝이다.
- **언제 다시 보는가.** 조사 손실은 이벤트만의 것이 아니다 — 위 실측이 `kb_chunks` 에서 같은 크기의 손실을 보였다.
  그러므로 그것을 고치는 결정은 **두 테이블에 동시에** 적용돼야 하고, Q8이 아니라 **D14를 다시 보는 결정**이다.
  후보는 셋이고 전부 v1 밖이다: 부분 문자열 경로를 더하는 것, 그 경로를 `gin_trgm_ops` 로 받치는 것, 한국어 사전을 들이는 것.
  **한 쪽 테이블에만 먼저 넣지 않는다** — 두 검색이 다른 규칙으로 도는 것이 손실보다 나쁘다.

### 5. 이벤트 벡터 — v1 은 채우지 않는다

- **쓰는 코드도 읽는 코드도 만들지 않는다.** `save_event` 의 INSERT 목록은 그대로다(D24도 그대로다).
  `search_events` 에 `<=>` 가 없다. 실측대로 전부 NULL 인 컬럼 위의 거리 정렬은 오류가 아니라 **물리 순서**다.
- **`kb_events_hnsw` 를 만들지 않는다.** 정본 DDL 의 인덱스 절이 그것을 선언하고 있으므로
  **그 선언 옆에 이유를 적는 것이 이 결정의 일부다** — `kb_chunks_hnsw` 는 *행이 적어서* 미룬 것이고
  이쪽은 **채울 값이 없어서**다. 이유가 다르면 다르게 적는다.
  빈 컬럼에 인덱스가 있으면 그것이 벡터 갈래가 있다는 증거로 읽힌다.
- **`kb_status` 에 이벤트 벡터 카운터를 더하지 않는다.** D31이 `chunks_without_embedding` 을
  그 이름으로 지은 이유가 이것이다. 세면 그 수가 언제나 `events` 와 같고,
  **정상 상태가 상시 경보로 보인다** — D32가 `partial` 과 `ok` 를 가른 것과 같은 논지다.
- 그래서 `kb_events.embedding` 은 `token_count`·`commit_sha` 와 같은 부류가 된다 —
  **정의만 있고 v1 내내 값이 없다**(→ 2026-12-21 D88 이 `commit_sha` 를 채운다). 다른 점은 하나다: 이 컬럼은 **비어 있는 이유가 결정으로 적혀 있다.**
- **무엇이 이것을 뒤집는가.** 이벤트 벡터를 채우는 결정은 **쓰기 시점의 채움 경로와
  `embedding IS NULL` 백필 경로를 같은 결정에서** 정해야 한다. 저장 경로만 정하는 결정은
  그 이전 이벤트를 영구히 NULL 로 남기므로 Q7의 함정이 이벤트에서 재발한다.

### 어겨지면 무엇이 비명을 지르는가

| 규칙 | 어겨지면 | 무엇이 무는가 |
|---|---|---|
| `tsv` 입력 네 필드 | `root_cause`·`resolution` 으로 검색이 안 된다 | 6단계 DB 검사 — 네 필드에 각각 다른 낱말을 넣고 넷 다 찾는다 |
| 전부 `coalesce` | NULL 하나가 행 전체를 검색에서 지운다 | 6단계 DB 검사 — `root_cause` 가 NULL 인 이벤트를 `title` 의 낱말로 찾는다 |
| 식은 모듈 상수 하나 | 파일과 DB 가 갈라져도 러너가 성공을 보고한다 | 6단계 DB 검사 — `pg_get_expr` 로 읽은 실제 식과 상수를 대조 (D31 선례) |
| 사전 `simple` | 색인과 질의의 구성이 갈라지면 히트가 0이다 | 6단계 DB 검사 — 질의 경로가 같은 상수를 쓰는지, 그리고 실제로 걸리는지 |
| `websearch_to_tsquery` | 괄호 하나가 `INTERNAL` 이 된다 | 6단계 검사 — 깨진 질의 문자열에 200과 빈 배열을 단언 |
| 렉심 0개 질의는 술어를 건다 | 값이 있는 질의가 최근 이벤트 목록을 돌려준다 | 6단계 DB 검사 — `"???"` 로 0건을 단언 |
| `pg_trgm` 미사용 (코드) | 다음 사람이 조용히 쓰고 GUC 가 결과 집합을 정한다 | **상시 게이트** — `src/**`·`migrations/**` 에 trgm 연산자 0건 + 고장 주입 |
| `pg_trgm` 미사용 (스키마) | trgm 인덱스가 들어와도 아무도 모른다 | 6단계 DB 검사 — trgm 연산자 클래스 인덱스 0개 |
| 이벤트 벡터 갈래 없음 | 전부 NULL 위의 정렬이 물리 순서가 된다 | 6단계 검사 — `search_events` 의 SQL 에 벡터 연산자가 없다 |
| `kb_events_hnsw` 미생성 | 빈 컬럼의 인덱스를 근거로 벡터 갈래가 따라온다 | **없다** — 만들지 않는 것에는 걸 검사가 없다. 정본 DDL 의 문장이 전부이고 리뷰가 볼 자리다 |

D28이 정한 대로 **통과 출력만으로는 규칙이 살아 있는지 알 수 없다.** 위에서 "없다"로 남은 하나를 뺀 아홉은
6단계 구현이 검사를 만들 자리이고, 만들지 않으면 그 자체가 결함이다.

> **2026-09-16 전수 대조: 그 하나에도 검사가 생겼다.** `test_hnsw_is_absent_in_v1` 이 이름이 아니라
> 접근 방법(`pg_am`)으로 보므로 `kb_events_hnsw` 를 이름과 무관하게 잡는다. 이 행의 `없다` 는
> 이제 거짓이다 — 뒤에 온 일반 검사가 이 자리까지 덮었다.
>
> 같은 대조에서 **이 표의 약속 둘이 트리에 없는 것**도 드러났다 — 깨진 질의 두 줄(`plainto_tsquery`·
> `websearch_to_tsquery`)이다. 같은 날 채웠다. `상시 게이트` 줄도 D34 §4 가 이름 붙인 연산자
> (`%`·`%>`·`<%`)를 안 찾고 있었고 그것도 같은 날 고쳤다.

### 기존 결정을 뒤집지 않는다

- **D2 그대로.** 키가 없으면 키워드만이다. D34는 이벤트에서 **그 키워드를 실재하게** 만든다.
  다만 이벤트에 한해 키가 있어도 벡터가 없다 — D2는 키가 있으면 벡터가 *생긴다*고 말한 적이 없다.
- **D14 그대로.** 구성은 `simple` 이다. 실측한 조사 손실은 D14의 알려진 대가이고,
  D34는 그것을 이벤트로 확장할 뿐 새로 만들지 않는다.
- **D17 그대로.** 새 파일 `004`, 전부 `IF NOT EXISTS`, 파괴적 문장 없음.
- **D25 그대로.** CHECK 를 더하지 않는다. 생성 컬럼은 제약이 아니라 값이다.
- **D21 그대로.** 새 에러 코드도 새 발신자도 없다. 0건은 200이다.
- **D24 · D19 · D20 그대로.** `save_event` 의 인자도 CLI 의 인자도 늘지 않는다. 6단계는 CLI 표면이 없다.
- **D31을 넓히지 않는다.** 백필은 `kb_chunks` 만 본다. 이벤트를 자기 밖으로 민 D31의 문장은 그대로 유효하고,
  D34는 그 자리를 **채우지 않기로 채운다.**
- **D30 다음 번호를 쓴다.** `003` 은 `files_deleted` 가 가져갔다.
- `docker-compose.yml` 의 `test` 서비스는 이미 `./migrations` 를 마운트한다 — `003` 이 연 구멍은 닫혀 있다.

### 낡는 사본은 아홉이다

- [data-model.md](../docs/data-model.md) §이벤트 원장 DDL — `tsv` 컬럼을 더한다 (**정본을 먼저 고친다**)
- [data-model.md](../docs/data-model.md) §인덱스 — `kb_events_tsv` 를 더하고, **`kb_events_hnsw` 옆에 v1 미생성과 그 이유**를 적는다
- 같은 파일의 `embedding vector(1536), -- text-embedding-3-small, summary만` — `v1 은 채우지 않는다 (D34)` 를 붙인다
- [migrations/002_schema.sql](../migrations/002_schema.sql) 의 같은 주석 — **주석 한 줄만** 고친다 (D32 선례)
- [data-model.md](../docs/data-model.md) §검색의 `이벤트: … 남은 집합에 벡터/키워드` — v1 이벤트는 키워드만이다
- [CLAUDE.md](../CLAUDE.md) 검색 규칙의 미러 두 줄 — 같은 문장과 `이벤트 임베딩은 summary만`
- [plan.md](../docs/plan.md) §6 의 `이벤트 임베딩은 summary만`
- [README.md](../README.md) 와 [README.ko.md](../README.ko.md) 의 "키가 없으면 `embedding` 은 NULL 이고
  검색은 `tsv` 키워드만 쓴다" — **이벤트에서는 키가 있어도 무조건**이라 조건문이 거짓을 말한다.
  D27이 두 README 를 대칭으로 묶으므로 두 파일이다

**옛 문구는 게이트의 `RETIRED` 에 등록하고 주입을 함께 넣는다.**
그리고 [open-questions.md](../docs/open-questions.md) Q9에 `— **해결 → D34**` 를 붙인다. 질문 본문은 고치지 않는다.
`구현에 고정되는 값` 블록에 세 줄이 는다 — 이벤트 `tsv` 의 입력 네 필드, `pg_trgm` 은 v1 미사용, 이벤트 벡터는 v1 미충전.

### D33 에 거는 제약

D34는 순서도 `score` 도 정하지 않는다 — **D33 이 이벤트 정렬을 두 갈래로 못 박았다.**
대신 D33이 반드시 받아야 하는 사실 셋을 남기고, 그 셋이 그대로 반영됐다.

- **이벤트 결과에는 벡터 점수가 없다.** `score` 의 정의는 벡터 없이 계산될 수 있어야 한다.
  문서와 이벤트의 `score` 가 다른 의미를 갖는다면 그 사실이 계약에 적혀야 한다 —
  같은 이름의 필드가 두 뜻을 가지면 아무도 비명을 지르지 않는다.
- **마지막 타이브레이커는 유일해야 한다.** 이벤트에서는 `id` 다.
- **`tsv` 가 NULL 인 이벤트는 없다.** 생성식이 전 필드를 `coalesce` 로 감싸므로 값은 언제나 있다 —
  빈 `tsvector` 이지 NULL 이 아니다. 병합이 NULL 분기를 만들 필요가 없다.

### D34가 닫지 않는 것

- **조사 손실은 남는다.** 실측 표의 32~42%가 그대로 v1의 재현율이다. 해가 해소된 것이 아니라
  **받아들여진 것이다**(D24 선례). 고치는 결정은 D14를 다시 보는 결정이고 두 테이블에 동시에 적용돼야 한다
- **`pg_trgm` 은 여전히 아무 인덱스도 받치지 않는다.** 달라진 것은 그것이 이제 누락이 아니라 결정이고, 검사가 지킨다는 것뿐이다
- **이벤트 벡터를 채우는 경로.** 쓰기 시점의 채움 경로와 백필 경로를 **같은 결정에서** 정할 때 함께 본다.
  그때 D34 §2의 입력 비대칭(벡터 `summary` 만 대 키워드 넷)을 먼저 본다
- **`kb_query_logs.hit_paths` 는 `text[]` 인데 이벤트 히트는 경로가 아니라 `id` 다.**
  9단계 결정이 함께 정한다 — 그때까지 이벤트 질의는 `hit_paths` 를 NULL 로 두고 `hit_count` 만 쓴다(D33과 같은 잠정 규칙).
  → **D49 가 정했다.** 잠정이 영구가 됐고, 이유는 한 `text[]` 에 두 종류의 식별자를 섞지 않기 위해서다
- **`result`·`severity` 로 좁히는 필터가 요청 계약에 없다.** `kb_events_filter` 인덱스에는 `result` 가 들어 있는데
  `search_events` 요청 필드에는 없다. 계약의 공백이지 Q9가 아니다
- **필터와 `tsv` 를 한 인덱스로 묶지 않는다.** `btree_gin` 은 새 확장이고,
  마침 이 결정이 확장 하나를 쓰지 않기로 정한 참이다
- **인덱스가 실제로 쓰이는 규모를 재지 않았다.** 오늘 이벤트는 0행이고 190행 청크에서는 플래너가 GIN 을 무시한다(실측)
- **Q12(프로젝트 경계)·Q13(페이지네이션)·Q22(`repo`)는 이 결정 밖이다**
  → **Q13 은 D58, Q22 는 D60 이 닫았다** (Q12 는 D35)


## D35–D38 — 7단계(`get_event` · `get_file` · `save_doc`) (2026-09-02 확정)

[open-questions.md](../docs/open-questions.md) Q12·Q15·Q19·Q20을 마감한다. 7단계 라우트를 막던 것들이다.

| ID | 선택 | 결정 내용 | 닫은 질문 |
|---|---|---|---|
| D35 | A | 단건 조회는 없으면 404, 집합 질의는 빈 결과. `get_event`는 `project`를 요구하고 불일치도 404 | Q12 |
| D36 | C | `get_file`은 **색인된 행만** 연다. 파일은 뿌리 fd에서 한 성분씩 `openat`으로 내려가고, 응답은 4000자 창이다 (→ 2026-12-21 D88 이 걸음을 걷어냈다 — 행의 커밋에서 blob 을 읽는다. 창은 그대로) | Q19 |
| D37 | B | **매핑을 만들지 않는다.** `project`는 원장의 라벨이고 한 인스턴스는 한 workspace를 섬긴다 (→ 2026-12-21 D89 · D90 — 인스턴스는 자기 라벨 하나만 연다) | Q20 |
| D38 | A | `save_doc`은 `{project, path, body, base_hash?}` → 제안 본문 + unified diff. 판정 불가능한 휴리스틱은 계약에서 뺀다 | Q15 |

### D35 404 대 빈 결과, 그리고 `get_event`의 프로젝트 경계

**규칙 하나로 전부 결정한다.** 하나를 지목하는 조회는 없으면 `NOT_FOUND`이고,
집합을 묻는 조회는 **빈 결과**다. 지목의 기준은 "요청이 답을 하나로 특정하는가"다.

| 표면 | 부류 | 없을 때 |
|---|---|---|
| `GET /v1/events/{id}` | 지목 | 404 |
| `GET /v1/files?project=&path=` | 지목 | 404 |
| `GET /v1/docs?project=&path=` | 지목 | 404 |
| `POST /v1/search/docs` · `POST /v1/search/events` | 집합 | `{ "results": [] }` |
| `GET /v1/stats/events` | 집합 | 0으로 채운 응답 (D23) |

`event_stats`가 모르는 `project`에 0을 돌려주는 것은 이 규칙의 결과이지 예외가 아니다 —
집합을 물었으니 빈 집합이 답이다.

**`get_event`는 `project`를 요구한다.** `GET /v1/events/{id}?project=`이고, 없으면 `VALIDATION`,
행의 `project`와 다르면 `NOT_FOUND`다. D5가 `project`를 필수로 둔 것이 이벤트 저장에만
걸릴 이유가 없다 — 원장이 여러 프로젝트를 담는 순간 id 하나로 남의 사건을 읽는 길이 생긴다.

**불일치를 403이 아니라 404로 돌려준다.** 둘의 차이는 "그 id가 존재한다"는 사실을 흘리는지다.
D7이 로컬 무인증이라 이것은 권한 문제가 아니지만, 그렇다고 존재를 알려 줄 이유도 없다.
D21의 코드 표에 `FORBIDDEN`을 새로 만들지 않는 이유이기도 하다 — **없는 id와 남의 id는 같은 응답이다.**

### D36 `get_file`은 색인된 것만 연다

> → **2026-12-21** D88 이 이 절의 `openat` 걸음을 걷어냈다 — 원천은 행의 커밋의 blob 이고 작업 트리를 열지 않는다.
> 허용 목록(색인된 행 — → 2026-12-24 D103 ③ 이 행의 경로와 커밋의 꼴도 본다) · 4000자 창 · strict 디코드는 그대로다. 아래의 걸음 · 플랫폼 서술은 그 전의 근거로 남긴다.

`GET /v1/files?project=&path=&offset=`.

**허용 목록은 `kb_documents`다.** `(project, path)`로 행을 찾고, 없으면 404다.
D9 경로 규칙(`docs/**` · 루트 `README*` · `adr/**`)과 D30의 `.md`를 **요청 문자열 위에서 다시
구현하지 않는다** — 두 벌이 되면 갈라지고, 갈라진 쪽이 느슨한 쪽이 된다.
색인이 곧 계약이므로 색인되지 않은 것은 이 문에서 존재하지 않는다.

그래도 파일시스템 방어가 남는다. **행은 낡을 수 있다** — 색인 후에 파일이 심볼릭 링크로 바뀌어도
행은 그대로다 (D30의 삭제 패스는 사라진 파일만 지우고, 건너뛴 파일은 표에 남긴다).

읽는 절차를 못 박는다. **경로 문자열을 `stat`하거나 `realpath`하지 않는다** — 검사한 경로와
연 경로가 같다는 보장이 없다(TOCTOU). 신원은 **파일 서술자에서** 얻는다.

1. workspace 뿌리를 한 번 연다: `O_RDONLY | O_DIRECTORY | O_CLOEXEC`
2. `path`를 `/`로 쪼개 **성분마다** `openat(dirfd, 성분, O_RDONLY | O_DIRECTORY | O_NOFOLLOW)`
3. 마지막 성분만 `openat(dirfd, 이름, O_RDONLY | O_NOFOLLOW)`
4. `fstat(fd)`로 `S_ISREG` 확인 — 경로가 아니라 **서술자**를 본다
5. 그 서술자에서만 읽는다

→ **2026-09-26**: 3번은 `O_NONBLOCK` 도 건다. FIFO 는 쓰는 쪽이 올 때까지 `open` 에서 멈춰 4번에 닿지 못했다 —
`get_file` 의 작업 스레드 하나가 그렇게 묶였다. 정규 파일에서는 뜻이 없고, 4번을 통과하면 끈다.
**ingest 도 이 걸음으로 읽는다** (D70).

걸음에 쓴 디렉터리 서술자는 내려가며 하나씩 닫고, **닫기 실패는 버린다** — 읽기 전용 서술자라 close 실패가
알려 주는 것이 없고, 그것이 원래 답(연 파일이나 거절)을 바꾸거나 남은 서술자를 못 닫게 하면 안 된다.
돌려준 파일 서술자는 읽은 쪽이 닫는다 (`tests/test_workspace.py`, 감사 F122).

`O_NOFOLLOW`는 **마지막 성분만** 막는다. 그래서 성분마다 내려간다 — `docs/` 자체가 심볼릭 링크면
마지막만 막는 방어는 통과하고, 뿌리 아래 아무 정규 파일이나 열린다.
`realpath`가 뿌리 아래인지 보는 검사도 이것을 막지 못한다. **뿌리 안의 다른 파일**을 요구한 적이
없는데 돌려주게 되기 때문이다. 한 성분씩 내려가면 그 부류가 통째로 사라진다.

`O_NOFOLLOW`나 `O_DIRECTORY`가 없는 플랫폼에서는 **읽지 않고 실패한다.** 없는 채로 도는 것은
방어가 꺼진 것이고, 꺼진 줄 모르는 것이 더 나쁘다. 운영 경로는 `api` 이미지의 Linux다.
→ **D70**: ingest 도 같다 — 호스트(Windows)의 `sillok ingest` 는 스캔 전에 `failed` 로 끝난다.

**응답은 파일이 아니라 창(window)이다.** 최대 4000자 — D30의 청크 하드 상한과 같은 값이다.

창의 JSON 전문은 [service-and-mcp.md 의 단건](../docs/service-and-mcp.md#단건)이 소유한다 — 여기에 사본을 두지 않는다 (감사 F042).

`offset`·`next_offset`·`total_bytes`는 **바이트**다. 바이트 offset으로 `seek`하고 `4000*4 + 3`바이트를
읽어 증분 디코더로 UTF-8을 풀고, 끝의 불완전한 시퀀스를 버린 뒤 4000자로 자른다.
`next_offset`은 `offset + len(text.encode())`다 — 잘라 낸 글자는 **다음 창**이지 건너뛴 것이 아니다.

디코드는 **strict**다. `offset`이 문자 경계가 아니면 `VALIDATION`이다.
관대한 디코더는 그 바이트들을 조용히 먹어 `next_offset`이 영영 그것들을 지나치게 만든다.

**크기 상한을 두지 않는다.** 1 MiB 같은 값은 RAM 손잡이지 토큰 손잡이가 아니다 —
1 MiB짜리 UTF-8을 통째로 돌려주면 "질의당 토큰은 거의 고정"이라는 불변식이 그 자리에서 깨진다.
동시에 D30은 색인에 크기 상한을 두지 않았으므로, 상한을 여기에 두면 **색인된 문서가 읽히지 않는**
모순이 생긴다. 창으로 자르면 둘 다 사라진다 — 큰 것을 메모리에 올리는 일 자체가 없다.

### D37 `project` → workspace 매핑은 만들지 않는다

**이것이 결정이다.** Q20은 매핑 형식을 물었고, 답은 "필요 없다"다.

`SILLOK_WORKSPACE`는 그대로 **한 뿌리**이고 (D16 변경 없음), `project`는 원장의 라벨이다 (D25).
경로 성분이 아니다. **한 인스턴스는 한 workspace를 섬긴다.**

`<SILLOK_WORKSPACE>/<project>/…` 로 한 단계를 넣는 안(A)을 버린 이유는 실측이다 —
이 저장소가 이미 그렇게 돌지 않는다. Compose는 `SILLOK_WORKSPACE: /workspace`에
`.:/workspace:ro`를 걸어 **저장소 자신이 뿌리**다. 파일은 `/workspace/docs/plan.md`이지
`/workspace/sillok/docs/plan.md`가 아니다. 한 단계를 요구하면 지금 도는 배치가 깨진다.

설정 파일로 `{"sillok": "/repos/sillok"}` 같은 지도를 두는 안(C)도 버린다.
D16이 환경변수 하나로 끝낸 것을 새 파일 형식으로 되돌리고, 그 지도가 곧 두 번째 진실이 된다.

**ingest와 `get_file`은 같은 뿌리를 봐야 한다.** `sillok ingest --workspace`가 다른 나무를
색인해 두면, `get_file`은 **이 나무**를 저쪽의 `path`로 열게 된다 — 같은 경로에 다른 내용이 있으면
조용히 남의 파일을 돌려준다. 그래서 `ingest`는 `SILLOK_WORKSPACE`와 다른 `--workspace`를 거절한다.
행을 고르는 조건에 `repo = ''`를 유지한다 (ingest가 넣는 값이다). `repo`를 두 번째 뿌리로 쓰면
Q20이 매핑 문제로 되살아난다 — **Q22는 열어 둔다.**
→ **D60 이 닫았다** — `''` 가 곧 의미다. 이 문단은 D37 시점의 상태다

### D37이 받아들이는 비용

여러 저장소의 **파일**까지 한 인스턴스로 섬길 수 없다. 그러려면 인스턴스를 여럿 띄운다.
~~막히는 것은 `get_file` 하나다~~ — **둘이다: `get_file` 과 `save_doc`.** 같은 날 정한 D38 의 `save_doc` 도
현재 본문을 같은 뿌리에서 읽는다 (`_read_current`). 이벤트 원장도 문서 검색도 여전히 멀티 프로젝트다 (D5).
**`여럿 띄운다` 의 단위는 D66 이 정했다 — 스택 전체다.** (→ 2026-12-21 D89 — 같은 DSN 을 여럿이 같이 쓴다. 인스턴스는 자기 라벨만 연다)
v1이 노리는 배치는 "작업 중인 저장소 하나 + 그 저장소의 지식"이고, 그것은 이 형태로 충분하다.

→ **2026-09-27** (감사 F111): **`api` 프로세스는 이 나무 전체를 읽는다.**
`.env`·`.git`·무시된 파일(`compose.override.yml`·키 파일)이 다 든다. 받아들이는 비용이고, 이유는 넷이다.

- **HTTP·MCP 로는 닿지 않는다.** `get_file` 과 `save_doc` 은 `kb_documents` 에 행이 있는 경로만 연다 (D36·D38).
  감사가 `.env`·덤프·`.git/config`·경로 넘기를 재어 모두 `NOT_FOUND` 였다.
  ingest 는 `.git` 을 걷지 않는다.
- **가리는 마운트는 이 저장소가 허용하는 배치를 깬다** (실측).
  - `.env` 에 빈 파일을, `.git` 에 tmpfs 를 덮으면 둘이 있을 때는 가려진다.
  - 그러나 `.env` 가 없거나(선택 파일이다, D16), `.git` 이 없거나(소스 묶음), `.git` 이 파일이면(워크트리 —
    예를 들어 워크트리로 만든 D66 의 복제 스택) 컨테이너가 뜨지 않는다. 읽기 전용 마운트 안에 마운트 지점을
    만들 수 없어서다.
- **마운트를 `docs/`·`adr/`·README 파일로 좁히면** D9 의 `README*` 가 고정 목록이 된다.
  새 루트 README 는 호스트에서는 색인 대상인데 컨테이너에는 없고, 아무 오류도 없다.
- **비루트는 Docker Desktop 에서 가리지 않는다.** 그 바인드 마운트는 모든 파일이 0777 로 보인다(실측).
  모드 비트를 지키는 Linux 파일시스템에서는 양쪽으로 다르다(VM 안 볼륨으로 실측) — `api` 의 비루트 uid 는
  0600 파일·0700 디렉터리를 읽지 못한다. 그래서 거기서는 `.env` 가 0600 이면 가려지지만, umask 077 로 만든
  나무는 ingest 가 `Permission denied` 로 실패한다. **나무는 다른 사용자에게 읽혀야 한다** (파일 o+r, 디렉터리 o+rx — x 만으로는 걸음이 목록을 못 읽는다, 실측).

그래서 **옮길 수 있는 것은 옮긴다.** 이벤트 덤프는 저장소 밖에 둔다 — 절차는
[operations.md](../docs/operations.md) 가 갖는다 (D54). 덤프에는 원장에서 이미 지운 행이 남을 수 있어
`DATABASE_URL` 로 닿는 것과 같지 않다.

### D38 `save_doc` 계약

`POST /v1/docs/proposals`

요청·응답 JSON 전문은 [service-and-mcp.md 의 저장](../docs/service-and-mcp.md#저장)이 소유한다 — 여기에 사본을 두지 않는다 (감사 F042).

- `path`는 D36과 **같은 판정**을 받는다 — `kb_documents`에 행이 있어야 한다.
  새 문서 제안은 v1 비범위다. 없는 경로면 404다
- `body`는 **문서 전체**다. 부분 패치를 받지 않는다 — 모델이 만든 조각을 서버가 붙이면
  붙이는 규칙이 두 번째 계약이 되고, 그 규칙은 아무 문서에도 없다
- `diff`는 현재 파일(D36의 절차로 읽은 것)과 `body`의 unified diff다
- `base_hash`가 있고 현재 내용 해시와 다르면 **`CONFLICT` 409**다.
  `message`는 고정 문구 `document changed since base_hash`다 — D32의 문구를 쓰지 않는다.
  현재 해시를 응답에 싣지 않는다. 다시 읽으면 알 수 있고, error 봉투는 값을 나르는 자리가 아니다.
  D21이 예약해 둔 코드이고 D32가 첫 발신자를 만들었으니 이것이 둘째다.
  없으면 검사하지 않는다 — 모르고 보낸 것과 알고 덮어쓰는 것은 다르다
- **Git에 쓰지 않는다.** 응답이 전부다 (D3)

**Skill의 "Git 후보인데 본문에 날짜별 시도가 3건 이상"은 거절 규칙에서 뺀다.**
기계적으로 판정할 수 없는 것을 계약에 두면 구현이 임의로 채우고, 그 임의가 계약이 된다.
[SKILL.md](../docs/skills/sillok-storage/SKILL.md)에 **안내**로 남긴다 — 사람과 모델이 판단하고
API는 그것으로 거절하지 않는다. `save_event`의 필수 필드 거절(D25)과는 부류가 다르다:
저쪽은 값이 있는지 없는지이고 이쪽은 글이 어떤 종류인지다.

### D36·D38의 가장자리 (침묵하면 구현이 발명한다)

이 저장소가 반복해서 당한 부류다 — 계약이 말하지 않은 자리를 구현이 조용히 채우고,
그 임의가 나중에 계약처럼 인용된다. 아래는 전부 못 박는다.

**`path`를 정규화하지 않는다.** `kb_documents`의 값과 **바이트로 같아야** 한다.
빈 문자열, 끝의 `/`, 겹친 `//`, `./`가 섞인 것은 정규화 대상이 아니라 그냥 **행이 없는 것**이고 404다.
정규화를 넣으면 "무엇이 같은 경로인가"라는 두 번째 규칙이 생기고, 그 규칙이 곧 허용 목록을
느슨하게 만드는 손잡이가 된다 — 색인이 허용 목록이라는 D36의 요지가 거기서 무너진다.

| 입력 | 답 |
|---|---|
| `offset` 생략 | `0` |
| `offset` < 0, 또는 정수가 아님 | `VALIDATION` |
| `offset` > `total_bytes` | `VALIDATION` — 파일 밖이다 |
| `offset` == `total_bytes` | `text: ""`, `next_offset` 그대로, `truncated: false`. 오류가 아니라 끝이다 |
| `offset`이 문자 경계가 아님 | `VALIDATION` |
| 0바이트 파일 | `text: ""`, `offset: 0`, `next_offset: 0`, `total_bytes: 0`, `truncated: false` |
| `truncated` | `next_offset < total_bytes` 와 같은 뜻이다. 별도로 판단하지 않는다 |

**`save_doc`의 `diff`는 파일 전체를 본다.** D36의 4000자 창은 `get_file`의 응답 규칙이지
읽기 상한이 아니다 — 창으로 diff를 뜨면 창 밖의 줄이 전부 삭제로 보인다.
`save_doc`은 같은 `openat` 절차로 열되 **끝까지 읽는다.** (→ 2026-12-21 D88 ⑤ — 둘 다 행의 커밋의 blob 을 읽는다)
`body`가 현재 내용과 같으면 `diff`는 **빈 문자열**이고 `exists: true`다. 오류가 아니다 —
"바꿀 것이 없다"는 답이고, 그것을 오류로 만들면 모델이 같은 제안을 반복하게 된다.

**같은 거절이 HTTP 얼굴에도 걸린다.** `POST /v1/ingest`는 D20이 말하는 "같은 Service 함수의 HTTP 얼굴"이라,
CLI에만 걸면 그 문으로 우회된다. HTTP 쪽 코드는 `VALIDATION`이다.

**CLI 쪽 거절은 CLI에서 끝난다.** `VALIDATION`은 HTTP 표면의 코드다 (D21).
CLI는 0이 아닌 종료 코드와 사람이 읽는 메시지로 거절한다.
같은지는 **정규화한 절대 경로**로 본다 — `.`과 `/workspace`가 같은 곳을 가리켜도 문자열은 다르다.
`SILLOK_WORKSPACE`가 기본값(`.`)이면 프로세스의 작업 디렉터리를 기준으로 푼다.
→ **2026-12-10** (D78): 풀기 **전에** UNC·장치 경로(`\\`·`//`·`\??\` 로 시작)를 거절한다 — Windows 에서 푸는 동안 그 서버에 접속했다.


### D35–D38 선택지

| 결정 | A | B | C | 버린 이유 |
|---|---|---|---|---|
| D35 불일치 응답 | **404** | 403 | 200 + 빈 값 | B는 없는 id와 남의 id를 구분해 존재를 흘리고 D21에 코드를 하나 더 만든다. C는 단건 조회를 집합처럼 만들어 규칙을 둘로 쪼갠다 |
| D36 허용 목록 | 경로 규칙 재구현 | 확장자 허용 목록 | **`kb_documents` 행** | A는 D9·D30을 두 벌로 만들고 갈라지면 느슨한 쪽이 이긴다. B는 목록이 낡고, `.env`·`.git/`를 목록 밖으로 미는 일을 영원히 사람이 한다 |
| D36 크기 | 1 MiB 상한 | 상한 없음 | **4000자 창** | A는 토큰 불변식을 지키지 못하면서 색인된 큰 문서를 읽지 못하게 만든다. B는 그냥 불변식이 없다 |
| D37 매핑 | `<workspace>/<project>` | **매핑 없음** | 지도 파일 | A는 지금 도는 Compose 배치를 깬다(실측). C는 D16이 닫은 문을 새 파일 형식으로 다시 연다 |
| D38 본문 | **전체 본문** | 부분 패치 | diff 입력 | B·C는 서버가 붙이거나 적용하는 규칙을 요구하는데 그 규칙이 아무 문서에도 없다 |

### D35–D38이 닫지 않는 것

- **`GET /v1/docs`도 지목 조회다** (D35 표). 그 표면은 `plan.md` §7이 어느 단계에도 넣지 않았다 —
  D35는 규칙만 주고 언제 붙일지는 정하지 않는다
  → **D64 가 닫았다** — 만들지 않는다. 소비자가 없다
- **`openat` 걸음은 Linux를 전제한다.** 호스트(Windows) pytest 에서는 이 경로를 돌릴 수 없다. (→ 2026-12-21 D88 이 걸음을 걷어냈다)
  D22의 `test` 프로필에서 검사한다 — 호스트에서 skip 되는 것이 정상이다 (D16과 같은 이유)
  → **D70**: ingest 도 그 걸음을 탄다. ingest 의 걸음 검사도 `test` 프로필에서 돈다
- **낡은 행 자체는 남는다.** D30의 삭제 패스는 성공한 실행에서 사라진 파일만 지우고,
  심볼릭 링크로 바뀐 파일은 건너뛴 것으로 표에 남는다. `openat` 걸음이 그것을 열지 못하게 할 뿐
  행을 지우지는 않는다 — `get_file`이 404를 내는 것과 행이 없는 것은 다르다
- **`kb_documents.repo`의 의미(Q22)는 그대로 열려 있다.** D37은 `repo = ''`를 유지할 뿐
  그 컬럼이 무엇인지 정하지 않는다
  → **D60 이 닫았다** — D37 이 유지한 `''` 가 곧 의미다
- **`save_doc`의 새 문서 제안은 없다.** 색인된 경로만 고칠 수 있다
- **`kb_query_logs` 기록(9단계)은 이 결정들 밖이다** → **D48–D52 가 그 자리를 닫았다**


## D39–D41 — 7단계를 구현하다 드러난 계약 구멍 (2026-09-02 확정)

D35–D38 을 코드로 옮기는 중에 **계약이 침묵하는 자리 셋**이 나왔다.
[open-questions.md](../docs/open-questions.md) F절 Q27–Q29 로 먼저 적고 여기서 닫는다.
침묵한 자리를 구현이 조용히 채우면 그 임의가 나중에 계약처럼 인용된다 —
D36·D38 이 가장자리 절을 따로 둔 이유와 같은 부류이고, 이번엔 그 절이 덮지 못한 곳이다.

| ID | 선택 | 결정 내용 | 닫은 질문 |
|---|---|---|---|
| D39 | A | `get_event` 응답 `data` 는 그 행 자체다 — `save_event` 가 받는 필드 + `id` + `created_at`(→ 2026-12-26 D113 이 `superseded_by` 를 더했다). `embedding`·`tsv` 는 싣지 않는다 | Q27 |
| D40 | A | `base_hash` 는 `sha256:` + 소문자 16진 64자다. 콜론 뒤는 D30 `content_hash` 와 같은 문자열이고, 다른 형식은 `VALIDATION` | Q28 |
| D41 | A | `save_doc` 이 보는 **현재 내용**은 D30 정규화를 거친 텍스트다. 해시와 diff 가 같은 텍스트를 본다. 파일이 없으면 빈 내용이 아니라 **부재**다 (→ 2026-12-21 D88 ⑤ — 현재 내용은 행의 커밋의 blob 이고, 부재는 그 커밋에 경로가 없는 것이다) | Q29 |

### D39 `get_event` 의 응답 필드

**규칙은 하나다 — 행이 가진 사실을 전부 주되, 파생 컬럼과 v1 이 채우지 않는 컬럼은 뺀다.**

| 컬럼 | 응답 |
|---|---|
| `id`·`created_at` | 싣는다. 저장 요청에는 없지만 행이 가진 사실이다 |
| `save_event` 가 받는 15개 (`project`…`created_by`) | 전부 싣는다. `payload` 도 포함이다 |
| `tsv` | 뺀다. 생성 컬럼이라 저장한 사실이 아니라 파생물이다 |
| `embedding` | 뺀다. v1 은 이벤트를 임베딩하지 않는다 (D34) — 언제나 `null` 인 1536칸을 나를 이유가 없다 |

`data` 는 **평평하다.** `{"event": {…}}` 로 한 겹 싸지 않는다 — 같은 부류인 `get_file`(D36)의
응답도 평평하고([service-and-mcp.md 의 단건](../docs/service-and-mcp.md#단건) 예시), 지목 조회 둘이 서로 다른 모양을 갖는 것이 이 표면의 유일한 차이가 된다.

시각은 ISO-8601 문자열이다. `kb_status` 의 `last_ingest_at` 과 `search_events` 의
`occurred_at` 이 이미 그 형식이고, 여기서만 다른 형식을 쓸 이유가 없다.

**이 결정이 없으면 `search_events` 의 설명이 성립하지 않는다.** service-and-mcp 는
`root_cause`·`resolution` 으로 걸린 히트를 "원문은 `get_event` 에서 본다" 로 넘긴다 —
그런데 무엇이 원문인지는 어느 문서에도 없었다.

### D40 `base_hash` 의 와이어 형식

**`sha256:` 접두사를 요구한다.** [service-and-mcp.md 의 저장](../docs/service-and-mcp.md#저장) 의
요청 예시가 `"base_hash": "sha256:…"` 이고, 생략표는 콜론 **뒤**에만 있다.
`"body": "…전체 새 본문…"` 처럼 전체가 생략표인 자리와 다르다 — 접두사는 적힌 글자다.

콜론 뒤는 D30 이 정의한 그 문자열이다: 정규화한 텍스트를 UTF-8 로 인코드한 바이트의
SHA-256, **소문자 16진 64자**. 대문자, 접두사 없는 64자, 다른 알고리즘 이름은 전부 `VALIDATION` 이다.

**관대하게 벗기지 않는다.** 접두사가 있으면 벗기고 없으면 그냥 쓰는 구현은
"무엇이 같은 해시인가" 라는 두 번째 규칙을 만든다 — D36 이 `path` 를 정규화하지 않기로 한 것과 같은 이유다.
받아들이는 형식이 하나면 그 규칙이 아예 없다.

접두사가 값을 나른다는 점도 있다. D2 를 바꾸면 스키마 변경과 전체 재색인이 따라오는데,
그때 옛 클라이언트가 보낸 해시는 **형식만 보고** 거절된다. 접두사가 없으면 64자 16진끼리
조용히 비교되어 언제나 불일치, 즉 영원한 `CONFLICT` 로 나타난다.

### D41 `save_doc` 이 보는 "현재 내용"

**해시와 diff 는 같은 텍스트를 봐야 한다.** 아니면 응답이 자기모순이 된다 —
`base_hash` 는 맞다고 하면서 diff 는 전 줄이 바뀐 것으로 나오는 답이 가능해진다.
작업 트리가 CRLF 인 배치에서 실제로 그렇게 된다 (`core.autocrlf=true` 로 꺼낸 Windows 작업 트리가 그렇다).

그 텍스트는 D30 의 정규화를 거친 것이다 — 선행 BOM 제거, CRLF 와 홀로 있는 CR 을 LF 로.
이 저장소에 정의된 "내용" 은 그것 하나뿐이고 `content_hash` 가 그 함수다.
**`body` 도 같은 정규화를 거친다.** 한쪽만 정규화하면 같은 자기모순이 방향만 바꿔 돌아온다.

**`get_file` 은 반대다 — 원본 바이트를 그대로 본다.** 창의 `offset`·`next_offset`·`total_bytes`
가 바이트이므로, 정규화하면 그 숫자가 무엇의 offset 인지 사라진다.
**두 표면이 다른 텍스트를 본다는 사실을 여기 적어 둔다.** 침묵하면 다음 사람이 둘을
하나로 맞추려다 창을 깨거나 해시를 깬다.

**파일이 없으면 빈 내용이 아니라 부재다.** 행은 있는데 파일이 사라졌거나 심볼릭 링크로
바뀌어 D36 의 걸음이 열지 못하면:

- `exists` 는 `false` 다. 이 필드가 `true` 밖에 못 갖는다면 응답에 있을 이유가 없다
- `diff` 는 `/dev/null` 에서의 추가다 (`--- /dev/null`)
- `base_hash` 를 보냈으면 `CONFLICT` 다. 내용이 있다고 주장했는데 없다 —
  이것도 `document changed since base_hash` 다. 사라진 것은 바뀐 것의 부분집합이다
- **새 문서 제안이 아니다.** 행은 여전히 있어야 한다 (D38). 없는 경로는 그대로 404 다
- 파일이 없고 `body` 도 비었으면 `diff` 는 **빈 문자열**이다 — 옛 diff 꼴에는 빈 새 파일을 나타낼 줄이 없다.
  `exists: false` 가 그것을 가른다 (같아서 빈 문자열인 D38 의 경우는 `exists: true` 다)

`get_file` 이 같은 상황에서 404 인 것과 어긋나지 않는다. 저쪽은 **원문을 달라는** 요청이라
줄 것이 없으면 없는 것이고, 이쪽은 **제안을 만들라는** 요청이라 부재도 답의 일부다.

**diff 는 정규화한 텍스트의 diff 다.** 원본이 다르면 `git apply` 가 들지 않을 수 있다 — 줄 끝 변환
(`core.autocrlf`·`text` 속성)이 없으면 CR 이 든 파일에는 들지 않고, BOM 이 든 파일에는 첫 줄을 맥락에 넣는 hunk 가
들지 않는다. 변환이 켜진 작업 트리(`core.autocrlf=true` 인 Windows 작업 트리 — 저장소는 `.md` 의 줄 끝을 정하지 않는다)에서는 CRLF 파일에도 들고 CRLF 로 남는다 (2026-12-09 리뷰의 실측).
머리의 경로는 `core.quotePath=false` 인 git 이 쓰는 대로 쓴다 — ASCII 제어문자(C0·DEL)·`"`·역슬래시가 든 경로는
C 인용, 공백이 든 경로는 끝에 탭, 비ASCII 는 날것. 그대로 쓰면 탭이 든 경로의 diff 가 **다른 파일**에 적용된다.

### D39–D41 의 가장자리

| 입력 | 답 |
|---|---|
| `get_event` 의 `{id}` 가 정수가 아님 | `VALIDATION` (D21 이 이미 접는 자리다) |
| `save_doc` 의 `body` 가 문자열이 아니거나 없음 | `VALIDATION` |
| `save_doc` 의 `base_hash` 가 `null` 또는 생략 | 검사하지 않는다 (D38) |
| 창 안에 UTF-8 로 풀 수 없는 바이트 (색인 뒤 파일이 바뀐 경우) | 여기서 처리하지 않는다. D21 의 포괄 예외가 `INTERNAL 500` 으로 접고 서버 로그에 남는다 |
| `offset` 이 문자 경계가 아님 | `VALIDATION` (D36). 창 **첫 바이트**에서 난 디코드 실패만 이것이다 |
| `NOT_FOUND` 의 문구 | service 가 소유한 세 상수(`event`·`file`·`document not found`)만 나간다. 그 밖의 문구는 버리고 `not found` 로 접는다 — 이 핸들러만 `str(exc)` 를 흘리므로 D21 이 `INTERNAL` 에 건 이유(**호출자를 믿지 않는다**)가 여기에도 걸린다 |
| `path` 에 NUL 이 들어옴 | `VALIDATION`. 정규화가 아니라 **물어볼 수 없는 질문**을 거절하는 것이다 — Postgres 의 `text` 는 NUL 을 담지 못해 그런 행이 존재할 수 없고, 그대로 넘기면 드라이버 예외가 `INTERNAL 500` 이 된다. D25 가 `project` 에서 이미 막은 것과 같은 부류다 |
| `O_NOFOLLOW`·`O_DIRECTORY` 가 없는 플랫폼 | 읽지 않고 실패한다 (D36). 코드는 `INTERNAL` 이다 — 서버 쪽 사정이지 클라이언트 입력 문제가 아니다 (→ 2026-12-21 D88 이 이 줄을 없앴다 — 플래그를 쓰지 않는다. 그 자리의 서버 쪽 사정인 "git 이 PATH 에 없다" 도 `INTERNAL` 이다) |

### D39–D41 선택지

| 결정 | A | B | C | 버린 이유 |
|---|---|---|---|---|
| D39 응답 필드 | **행 − 파생 − 미충전** | 모든 컬럼 | `search_events` 의 8개 | B는 언제나 `null` 인 벡터 1536칸과 생성 컬럼을 나른다. C는 `root_cause`·`resolution` 을 빼는데, 그 둘을 보라고 만든 표면이다 |
| D40 접두사 | **`sha256:` 필수** | 접두사 없는 16진 | 둘 다 받는다 | B는 문서의 요청 예시를 거짓으로 만든다. C는 "같은 해시" 규칙을 하나 더 만든다 |
| D41 현재 내용 | **정규화한 텍스트** | 원본 바이트 | 해시만 정규화 | B는 CRLF 작업 트리에서 전 줄이 바뀐 diff 를 낸다. C는 `base_hash` 가 맞는데 diff 가 전 줄 변경인 자기모순을 허용한다 |

### D39–D41 이 닫지 않는 것

- **`GET /v1/docs` 의 응답 필드는 그대로 없다.** `plan.md` §7 이 그 표면을 어느 단계에도 넣지 않았다 (D35 와 같다)
  → **D64 가 닫았다** — 응답 필드가 필요 없다, 그 표면을 만들지 않는다
- **`kb_documents.repo` 의 의미(Q22)** 는 여전히 열려 있다. `get_file`·`save_doc` 은 `repo = ''` 만 본다 (D37)
  → **D60 이 닫았다** — `''` 가 v1 의 값이고 다른 값을 쓰지 않는다
- **낡은 행을 지우는 경로는 없다.** `save_doc` 이 `exists: false` 를 돌려줘도 행은 그대로다 (D30 의 삭제 패스만 지운다)
- **`kb_query_logs` 기록(9단계)** 은 이 결정들 밖이다 → **D48–D52 가 그 자리를 닫았다**

## D42–D46 — 8단계 MCP 표면 (2026-09-02 확정)

[open-questions.md](../docs/open-questions.md) Q17을 닫는다. ~~**마지막 단계 게이트였다.**~~
— **그때까지는 그랬다.** D52 가 9단계 게이트(Q32)를 새로 세웠다가 같은 날 닫았다.
Q17은 셋을 물었다 — 도구의 입력 스키마, HTTP 마운트 경로, `Service와 동일 동작`의 판정 기준.
그 셋만으로는 구현이 발명할 자리가 남아서 다섯으로 나눠 못 박는다.

아래 `실측` 은 2026-09-02에 `mcp 2.1.1` 로 직접 재 본 것이다. SDK 문서만 보고 쓰지 않았다.

| ID | 선택 | 결정 내용 | 닫은 질문 |
|---|---|---|---|
| D42 | A | 도구 인자는 함수 서명이 낳는 스키마다. **전부 선택**이고 필수 판정은 Service가 한다 | Q17 |
| D43 | B | 표면은 정확히 `POST /mcp` 와 `POST /mcp/` 둘이다. **마운트하지 않는다** | Q17 |
| D44 | A | 결과는 성공·실패 모두 **정상 결과**이고, 본문은 HTTP와 같은 봉투 하나다 | Q17 |
| D45 | B | stdio는 새 CLI 명령 `sillok mcp` 다. `serve`에 플래그를 붙이지 않는다 | Q17 |
| D46 | A | `동일 동작` 의 판정: 같은 인자로 두 얼굴을 태워 **봉투가 같은지** 대조한다 | Q17 |

### D42 입력 스키마 — 전부 선택이고, 필수는 Service가 판정한다

도구 함수의 서명이 곧 `inputSchema`다. 이름과 타입은 그 도구의 HTTP 얼굴이 받는 것과 같다 —
`get_event(event_id, project)`, `get_file(project, path, offset)`,
`save_doc(project, path, body, base_hash)`, `save_event(project, kind, title, …)`.
**기본값을 스키마에 복제하지 않는다.** `top_k`를 비우면 Service가 D33의 기본값을 쓴다.

**모든 인자가 선택이다.** 필수로 선언하면 SDK가 도구를 부르기도 전에 거절하고,
모델은 [service-and-mcp.md](../docs/service-and-mcp.md)가 약속한 문구(`필드 없으면 에러 메시지를 그대로 돌려줌`)
대신 pydantic 메시지를 받는다. D10·D25의 거절은 **Service의 것**이고 그대로 모델에게 가야 한다.

그래서 검증 계층은 하나로 남는다 — 단, **타입이 걸린 자리는 예외다.** 둘이다.

1. ~~값의 타입이 스키마와 다르면~~ → **2026-12-09** (감사 F049): 값을 스키마의 타입으로 **바꿀 수 없으면**
   SDK가 도구 실행 전에 오류 결과로 답하고, 그 본문은 봉투가 아니다(실측). 바꿀 수 있으면 2 다
2. SDK는 스키마에 맞춰 값을 **넓게 받아들인다** — `"8"`을 `8`로, `'{"a":1}'`을 객체로 바꿔 Service에 넘긴다.
   HTTP 얼굴의 POST 본문에서는 같은 값이 `VALIDATION`이다.
   → **2026-12-09** (감사 F049): 넓힘은 문자열만이 아니다 — `true`·`false` 가 `1`·`0` 으로, `5.0` 이 `5` 로 닿는다.
   Service 는 정수 자리의 bool 을 거절하는데(bool 가드) 이 길에서는 그 가드에 bool 이 닿지 않는다 —
   `get_event(event_id=true)` 는 Service 에 `event_id=1` 로 닿는다. 바꿀 수 없는 값(`top_k` 의 `5.5`, `query` 의 `5`)만 1 의 거절이다.
   Service 가 받는 값과 형은 `tests/test_mcp.py` 가 전선 위에서 잰다 (2026-12-09 실측).
   → **2026-12-26** (D113): `save_event` 의 `repeats` · `supersedes` 는 넓히지 않는다 — 정수가 아니면 1 의 거절이다.
   HTTP 얼굴의 GET 은 본문이 없다 — 경로·질의 값은 FastAPI 가 먼저 읽어 `5.0` 을 `5` 로 넓히고 `true` 는 거절한다
   (`/v1/events/5.0` 이 `event_id=5` 로 닿는다, 같은 날 리뷰 실측). 위의 `VALIDATION` 은 POST 본문의 것이다.
   **같은 글자를 보내도 두 얼굴의 Service가 다른 값을 볼 수 있다** — D46의 대조는
   *같은 인자 dict*가 기준이므로 이 자리를 덮지 않는다. 침묵하면 구현이 발명하므로 여기 적는다
이것은 D43이 말하는 **전송 계층**의 일이고, HTTP 얼굴에서 FastAPI가 `offset=x`를 먼저 거절하는 것과 같은 자리다.
다른 점은 그쪽은 D21이 봉투로 덮을 수 있고 이쪽은 아니라는 것뿐이다. **침묵하지 않고 여기 적는다.**

필드 목록이 두 벌이 되는 값은 치른다. 대신 **검사가 그 둘을 묶는다** — 도구가 받는 이름의 집합이
Service의 필수 필드를 전부 담는지 대조한다. 갈라지면 붉은불이 켜진다.

### D43 표면은 정확히 두 경로다 — 마운트하지 않는다

`POST /mcp` 와 `POST /mcp/` 가 같은 ASGI 핸들러다. 그 둘 말고는 없다.

**뿌리에 마운트하지 않는다.** 그러면 라우트에 걸리지 않은 모든 경로가 MCP 앱으로 흘러
`GET /v1/nope` 가 봉투 대신 SDK의 맨 `Not Found` 를 돌려준다(실측). D21이 무너지는 자리다.
**`/mcp` 에 마운트하지도 않는다.** D21이 `redirect_slashes` 를 껐으므로 마운트는 맨 `/mcp` 를
잡지 못하고(실측), 잡게 만들면 `/mcp/아무거나` 가 통째로 SDK의 404를 받는다.
두 경로만 ASGI로 이으면 `/mcp/nope` 는 **우리 404 봉투**로 돌아온다(실측).

**`/mcp` 아래의 본문은 JSON-RPC 이고 봉투 계약 밖이다.** 봉투는 `/v1` 의 본문 계약이다.
JSON-RPC를 봉투에 넣으면 두 프로토콜이 겹쳐 클라이언트가 무엇을 읽어야 할지 모른다.

**세션을 두지 않는다** — `stateless_http`, 응답은 SSE가 아니라 JSON이다.
도구 여덟은 전부 요청-응답이고 서버가 먼저 보낼 것이 없다.

**DNS 리바인딩 보호는 켠 채로 둔다.** SDK 기본값이 이미 `127.0.0.1:8080` 과 `localhost:8080` 을
받아들인다(실측) — D16의 주소가 그것이다. 검사에서 `Host` 가 막히면 **보호를 끄지 말고 헤더를 고친다.**
→ **D67 이 이 문장을 대신했다.** 리바인딩 보호는 SDK 가 아니라 앱 게이트(`HostGate`)가 토큰 없는 로컬 모드의
모든 경로(`/v1`·`/mcp`)에서 봉투(422)로 한다. SDK 보호는 두 모드 모두 끈다 — SDK 목록이 게이트보다 좁아 `/mcp` 만 평문으로 갈렸다.
`Host` 가 막히면 게이트를 끄지 말고 헤더를 고친다는 검사 규칙은 그대로다.

### D44 결과는 언제나 정상 결과이고 본문은 봉투 하나다

성공이든 실패든 `isError` 가 아니라 **정상 결과**이고, 내용은 텍스트 한 덩이,
그 텍스트는 HTTP 얼굴이 돌려주는 `{ok, data|error}` JSON 과 **같은 문자열**이다.
`structuredContent` 를 함께 내보내지 않는다 — 두 모양은 곧 두 계약이 된다.

실패를 프로토콜 오류로 접지 않는 이유는 [service-and-mcp.md](../docs/service-and-mcp.md)가 이미 적어 두었다:
`save_event` 는 `필드 없으면 에러 메시지를 그대로 돌려줌`. `VALIDATION`·`NOT_FOUND`·`CONFLICT` 를
"도구가 실패했다" 하나로 접으면 셋을 나눠 둔 이유가 사라지고, 모델은 같은 인자로 재시도한다.
`INTERNAL` 은 여기서도 고정 문구다 — 예외 문구를 싣지 않는다 (D21).

`UNAUTHORIZED` 는 HTTP 얼굴에만 있다. D7 게이트는 앱 미들웨어라 `/mcp` 도 덮고(실측),
stdio 는 부모 프로세스의 파이프라 토큰이 없다.

### D45 stdio 는 `sillok mcp` 다

D19가 CLI 인자를 고정했지만 이것은 편의 플래그가 아니라 **D6이 요구한 두 전송 중 하나**다.

- `sillok serve` 는 그대로 HTTP를 든다. `POST /mcp` 도 그쪽에 붙는다
- `sillok mcp` 는 **stdio 전용**이다. bind 플래그를 갖지 않는다 (주소는 D16의 환경변수다)
- **stdout 은 프로토콜 채널이다.** 로그·마이그레이션 보고는 전부 stderr 로 간다.
  `serve` 에 `--stdio` 를 붙이는 안을 버린 이유가 이것이다 — 같은 명령이 stdout 의 의미를 바꾼다
- 시작 전에 마이그레이션을 적용한다. 스키마 없이 도구를 여는 것은 D17이 막은 것과 같은 상태다
  (→ 2026-12-24 D104 — DB 에 닿지 못했을 때만 도구를 먼저 열고, 적용이나 도장 확인이 끝날 때까지 어느 도구도 DB 를 보지 않는다)
- 같은 Service 함수를 인프로세스로 부른다. HTTP 루프백을 만들지 않는다 (D19)

### D46 `Service와 동일 동작` 의 판정 기준

문장이 아니라 **검사가 판정한다.** 도구 여덟 각각에 대해:

- 같은 인자로 Service 함수를 직접 부른 결과와, `tools/call` 이 돌려준 텍스트를
  **글자까지 같은 봉투**로 대조한다
- 성공 하나와 **그 도구가 낼 수 있는 모든 오류 코드**를 덮는다
- HTTP 상태코드와 JSON-RPC 껍데기는 대조에서 뺀다 — 전송이 다르니 당연히 다르다
- → **D69**: 표본은 **전선 위의 여분 키**를 포함한다. SDK 는 선언 밖 인자를 Service 전에 떨어뜨리므로,
  도착한 dict 만 대조하면 모르는 키가 통과한다
- `UNAUTHORIZED` 는 HTTP 전용이라 대조 대상이 아니다

도구가 Service를 인프로세스로 부르는지도 같은 자리에서 본다. 루프백을 넣으면 인자가 두 번 직렬화되고
그 순간 "같은 함수를 탄다"는 D6·D19의 문장이 거짓이 된다.

### D42–D46 이 노출하지 않는 것

도구는 **여덟뿐이다** (이름은 [service-and-mcp.md](../docs/service-and-mcp.md) §MCP 도구가 소유한다 — [plan.md](../docs/plan.md) §5 의 표는 사본이다).
resources·prompts·notifications 를 v1에서 만들지 않는다.
→ **D73**: 만들지 않는 것은 **광고하지도 않는다.** SDK 가 기본으로 단 처리기가 빈 목록으로 답하고
capabilities 에 올라 있었다 — 이제 두 세대 모두 처리기가 없고(답은 `Method not found` 이거나 그보다 먼저 선 SDK 검사의 오류) 광고는 `tools` 하나다.
`POST /v1/ingest` 는 그대로 MCP 밖이다 (D20). `GET /v1/docs` 는 표면 자체가 없다 (D64).
임의 SQL·전체 덤프·일괄 삭제는 애초에 금지다.

### D42–D46 선택지

| 결정 | A | B | C | 버린 이유 |
|---|---|---|---|---|
| D42 필수 여부 | **전부 선택, Service가 판정** | 스키마에 필수 선언 | 인자 하나(dict) | B는 D10의 거절 문구를 모델에게서 빼앗고 검증 계층을 둘로 만든다. C는 모델에게 필드 이름을 알려 주지 않아 도구를 못 고른다 |
| D43 붙이는 법 | 뿌리에 마운트 | **두 경로만 ASGI** | `/mcp` 에 마운트 | A는 없는 경로의 봉투를 깬다(실측). C는 맨 `/mcp` 를 못 잡고(실측), 잡게 고치면 `/mcp/*` 가 통째로 SDK 404를 받는다 |
| D44 실패 표현 | **정상 결과 + 봉투** | 프로토콜 오류 | 봉투 + structuredContent | B는 세 코드를 하나로 접어 모델이 같은 인자로 재시도하게 만든다. C는 같은 사실을 두 모양으로 내보낸다 |
| D45 stdio 진입점 | `serve --stdio` | **`sillok mcp`** | 별도 실행 파일 | A는 한 명령이 stdout 의 의미를 바꾸고 `--host`·`--port` 가 무의미해진다. C는 D19의 CLI 하나 원칙을 깬다 |
| D46 판정 기준 | **봉투 대조 검사** | 문장으로 선언 | 도구별 단위 검사만 | B는 강제되지 않는 산문이다. C는 두 얼굴이 갈라진 것을 잡지 못한다 |

### D42–D46 이 닫지 않는 것

- **`GET /mcp` 의 상태코드**. 스트림도 세션도 없으므로 `POST` 만 받는데, 다른 메서드는 D21이
  405를 `VALIDATION`/422로 접는다. **MCP 명세가 `스트림 없음`의 신호로 쓰는 것은 405다** —
  GET으로 SSE를 떠보고 405만 그 뜻으로 읽는 클라이언트는 422를 치명적 오류로 볼 수 있다.
  **D21에 구멍을 내지 않는다.** 실제로 물리면 그때 결정한다 — 지금은 재 보지 않았다.
  → **D73** 도 그대로 둔다 — 2026-07-28 에는 GET 스트림이 없다
- **`GET /v1/docs`(Q30)** 는 여전히 열려 있다. MCP 에 노출하지 않으므로 8단계와 독립이다
  → **D64 가 닫았다** — 8단계와 독립인 채로 끝났다. 만들지 않는다
- **`kb_query_logs`(9단계)** 는 이 결정들 밖이다. MCP 로 들어온 질의도 로그에 남을지는 그때 정한다.
  → **D48·D49 가 정했다. 남는다** — `client` 가 `mcp` 이고 `tool` 은 HTTP 얼굴과 같은 도구 이름이다
- **도구 설명문의 길이 규칙**은 [service-and-mcp.md](../docs/service-and-mcp.md)가 소유한다 (`짧게`)
- **여러 클라이언트가 동시에 붙는 경우**는 세션이 없으므로 서로를 보지 못한다. 그것이 전부이고
  동시성 규칙을 더 만들지 않는다 — DB 쪽 규칙은 D32가 이미 갖고 있다

## D47 — 두 walk 이 건너뛰는 목록 (2026-09-03 확정)

[open-questions.md](../docs/open-questions.md) Q31을 닫는다. **열어 둔 이튿날 사실 하나가 결정을 강제했다.**

8단계가 `mcp` 의존성을 더하자 `.venv` 에 서드파티 문서가 들어왔고, 그중 하나(`pywin32` 의 `NOTICE.md`)의
상대 링크가 끊겨 **문서 게이트가 붉어졌다**(실측). 우리 문서가 아닌 파일을 검사한 것이다.
Q31은 비용 문제로 열렸는데, 같은 walk 이 **정확성 문제**도 만들고 있었다.

**두 walk 은 같은 목록을 건너뛴다** — 그 목록에 셋을 더한다.

```text
.git · node_modules · .venv · venv · __pycache__ · .pytest_cache
```

- **`.venv`·`venv`** 는 이 저장소가 쓰지 않은 파일이다. D9 경로 규칙상 색인 대상이 될 수도 없고
  (`docs/` 로 시작하지 않는다), 게이트가 지킬 계약도 아니다
- **`__pycache__`·`.pytest_cache`** 는 생성물이다. `.md` 를 담지 않으므로 검사에는 영향이 없고, 걸음만 줄인다
- 점으로 시작하는 디렉터리를 통째로 거르지 않는다 — `.github` 처럼 우리 파일이 사는 자리가 있다

**D30 의 목록이 이 목록으로 바뀐다.** 그 문장이 말한 `게이트의 walk 와 같다` 는 유지된다 —
바뀐 것은 목록이지 "둘이 같다"는 규칙이 아니다.

### 버린 안

| 안 | 버린 이유 |
|---|---|
| D9 경로부터 내려가 스캔 자체를 좁힌다 | **전체 스캔이 곧 삭제 판정**이라는 D30 의 뼈대를 건드린다. 루트 `README*` 처리도 특수해진다 |
| 비용을 받아들이고 적어만 둔다 | 게이트가 이미 붉다. 비용이 아니라 정확성이 걸린 자리가 됐다 |
| 게이트만 고친다 | D30 의 `게이트의 walk 와 같다` 가 거짓이 된다. 두 벌이 되면 갈라지고, 갈라진 쪽이 느슨해진다 |

### D47 이 닫지 않는 것

- **`GET /v1/docs`(Q30)** 은 그대로 열려 있다
  → **D64 가 닫았다** — 그 표면은 만들어지지 않는다
- 목록을 코드 한 곳에서 공유하지 못한다 — 게이트는 JS, ingest 는 파이썬이다.
  D30 과 마찬가지로 **정본은 이 문서**이고 두 구현이 그것을 따른다.
  `scripts/check-layout.test.mjs` 가 건너뛰기를 고장 주입으로 지킨다

## D48–D52 — 9단계 `kb_query_logs` 기록 계약 (2026-09-03 확정)

[open-questions.md](../docs/open-questions.md) H절 Q32를 닫는다. **다섯 결정이 이 자리를 여기로 미뤄 두었다** —
D33·D34·D35–D38·D39–D41·D42–D46이 각각 `9단계가 확정한다` 또는 `이 결정들 밖이다`라고 적었다.
명세 공백이 아니라 **예약된 자리**이고, 그래서 Q32는 9단계를 막는다.

Q32는 하나로 보이지만 컬럼 여덟과 쓰기 시점과 실패 처리가 각각 발명할 자리를 남긴다.
**D42–D46이 Q17을 다섯으로 나눈 것과 같은 이유로 여기서도 다섯이다.**

아래 `실측` 은 2026-09-03에 이 저장소의 코드를 직접 읽어 확인한 것이다.

| ID | 결정 내용 | 닫은 질문 |
|---|---|---|
| D48 | 로그를 남기는 표면은 `search_docs`·`search_events` 둘뿐이다. `tool` 은 그 도구 이름이고 얼굴이 HTTP 여도 같은 이름이다 | Q32 |
| D49 | 여덟 컬럼의 값을 못 박는다. `client` 는 Service 의 키워드 인자로 받고 `body` 에도 `inputSchema` 에도 넣지 않는다 | Q32 |
| D50 | 쓰기는 Service 함수 안 — 검색 `with` 가 닫히고 응답 dict 가 만들어진 뒤다. 별도 autocommit 연결을 쓰고 실패는 삼킨다 | Q32 |
| D51 | `005` 가 `(project, created_at DESC)` 인덱스를 만든다. v1 은 지우지 않고, 백업 대상이 아니다 | Q32 |
| D52 | `plan.md` §7 에 `9단계 전에 Q32` 를 넣는다. Q32 가 같은 PR 에서 닫히므로 단계 주장은 `1–10단계` 그대로다 | Q32 |

### D48 무엇이 남기는가

`search_docs` 와 `search_events` 둘만 행을 쓴다. `tool` 은 그 **MCP 도구 이름**이고,
HTTP 얼굴로 들어와도 같은 값이다 — 두 얼굴이 같은 Service 함수를 타므로(D19·D46) 이름이 갈라질 이유가 없다.

**`kb_status` 는 쓰지 않는다. 이유는 D46이 아니다.** `kb_status` 는 `hit_count = 0` 인 행을 *세고*,
그 수가 `plan.md` §9의 완료 조건이다 — 현황을 묻는 질의가 자기가 보고할 수를 늘리면 그 지표가 자기 자신을 센다.
(D46의 봉투 대조는 두 호출을 이어서 하므로 `kb_status` 가 `hit_count=0` 을 쓸 때만 깨진다.
그것은 오염의 *결과*이지 금지의 근거가 아니다 — Grok 적대 리뷰가 이 근거를 깼고 여기 고쳐 적는다.)

`event_stats`·`get_event`·`get_file`·`save_event`·`save_doc`·`ingest` 도 쓰지 않는다.
`hit_count` 가 뜻을 갖지 않는 표면이다. **원장의 단위는 `질의`이지 `호출`이 아니다.**

### D49 여덟 컬럼

| 컬럼 | 값 |
|---|---|
| `project` | 정규화한 `project` (D25). 언제나 있다 — 검증을 통과한 뒤에만 행을 쓴다 |
| `client` | 얼굴. `http` 또는 `mcp` |
| `tool` | `search_docs` 또는 `search_events` (D48) |
| `query` | 정규화한 질의 문자열. `search_events` 가 질의 없이 불린 경우 NULL |
| `filters` | **실제로 SQL 에 걸린 필터만.** 문서는 `module`·`doc_type`·`status`, 이벤트는 `kind`·`module`·`since`·`until`. 시각은 ISO-8601 문자열. 없으면 `{}` |
| `hit_paths` | 문서는 돌려준 행의 `path` 를 **결과 순서대로, 중복을 접지 않고**. 이벤트는 NULL |
| `hit_count` | **호출자에게 돌려준 행 수.** 고유 문서 수가 아니다 |
| `latency_ms` | Service 함수 진입부터 로그 쓰기 직전까지. 정수. 로그 쓰기 자체는 재지 않는다 |

**`filters` 에 `project`·`query`·`top_k` 를 넣지 않는다.** 앞의 둘은 자기 컬럼이 있고 `top_k` 는 필터가 아니다.
같은 사실을 두 자리에 적으면 어느 쪽이 정본인지 다시 정해야 한다.

**`client` 는 Service 함수의 키워드 인자다.** `mcp_server` 가 `client="mcp"` 를 넘기고 기본값은 `http` 다.
- **`body` 에 넣지 않는다.** 넣으면 HTTP 호출자가 `mcp` 를 위장할 수 있고, D46의 대조 기준인 `같은 인자 dict` 가 깨진다.
  → D69: 본문의 `client` 는 모르는 키라 `VALIDATION` 이다.
- **`inputSchema` 에도 넣지 않는다.** 도구 함수의 서명이 곧 스키마이고(D42) 그 이름들은 HTTP 얼굴이 받는 것과 같아야 한다.
- **환경변수로 받지 않는다.** D16이 이름 여섯을 못 박아서가 아니라, `serve` 가 FastAPI 와 MCP HTTP 를 **한 프로세스**에 담기 때문이다 —
  프로세스 전역 값은 질의 하나가 어느 얼굴로 들어왔는지 기록할 수 없다.

**`filters` 의 모양을 예로 못 박는다.** 값이 없는 필터는 **키 자체를 넣지 않는다** —
요청이 `"module": null` 을 명시해도 SQL 에 걸리지 않았으므로 로그에도 없다.
MCP 얼굴은 부르지 않은 인자를 `None` 으로 채워 넘기는데(D42) 그 `None` 도 같은 규칙으로 사라진다.
**그래서 같은 질의는 어느 얼굴로 들어와도 같은 `filters` 를 남긴다** — 두 얼굴이 갈라지면 원장이 얼굴을 센다.

```json
// search_docs
{ "status": "current" }
// search_events
{ "kind": "failure", "since": "2026-01-01T00:00:00+00:00" }
```

**두 도구는 키 집합이 다르다** — 한 행에 `status` 와 `since` 가 함께 있을 수 없다.

시각은 **`parse_timestamp` 를 통과한 UTC 값의 `isoformat()`** 이다. 요청에 온 글자를 그대로 싣지 않는다 —
`Z` 와 `+00:00` 은 같은 순간인데 문자열이 다르고, 그러면 원장이 같은 질의를 둘로 센다.

**서명은 키워드 전용이다** — `search_docs(dsn, body, api_key="", *, client="http")`.
`api_key` 가 이미 위치 인자라 `client` 를 그 뒤에 위치로 두면 HTTP 얼굴이 실수로 넘길 수 있다.
값은 `http`·`mcp` 둘뿐이고 **검증하지 않는다** — 클라이언트 입력이 아니라 호출자가 자기를 밝히는 값이다.
Service 를 직접 부르는 검사는 기본값 `http` 로 남는다. 그것이 거짓으로 보이면 검사가 값을 넘기면 된다.

`latency_ms` 는 `time.perf_counter` 로 잰다(벽시계가 아니다). 반올림한 정수이고 1밀리초 미만은 `0` 이다.

**`hit_paths` 의 중복을 접지 않는 이유.** D33의 문서당 상한이 2라 같은 문서의 청크 둘이 한 결과에 들어올 수 있다.
접으면 `[A#0, A#1]` 과 `[A#0]` 이 같은 배열이 되고 `[A, B]` 와 `[B, A]` 가 구분되지 않는다 —
`같은 질의가 실행마다 다른 행 집합을 돌려주면 그 원장은 무엇의 기록도 아니다`(D33)를 지키지 못한다.
**읽을 때 접는 것은 싸고, 접힌 목록에서 배수를 되살리는 것은 불가능하다.**
그래서 `len(hit_paths) = hit_count` 가 문서 질의의 불변식이다.

### D50 어디서 쓰고, 실패하면 어떻게 하는가

**Service 함수 안이다.** 얼굴(`api.py`·`mcp_server.py`)에 두면 같은 원장이 두 벌로 갈라진다 (D19).

**쓰는 자리는 하나로 못 박는다 — 검색 `with` 블록이 닫히고, 돌려줄 dict 가 만들어진 뒤, `return` 직전이다.**
두 함수의 모양이 다르기 때문에 둘 중 하나만 말하면 어긋난다 (실측):
`search_docs` 는 `with` **안에서** 결과를 만들고, `search_events` 는 `with` 가 닫힌 **뒤에** 행을 변환한다.
`with` 뒤`만 말하면 후자에서 이르고, `dict 가 생긴 뒤`만 말하면 전자에서 열린 트랜잭션 안이 된다.

**별도의 `with connect(dsn, autocommit=True)` 연결을 쓴다** (D32가 ingest 에서 이미 쓰는 형태다).
이유는 **내구성이 아니라 격리다** — 같은 연결에 쓰면 INSERT 실패가 검색 트랜잭션을 중단시키고,
psycopg 는 롤백 전까지 그 연결의 모든 문장을 거절한다. **그러면 실패를 삼킬 수가 없다.**
(`같은 연결의 행은 검색과 함께 롤백된다`는 근거는 틀렸다 — 이 계약이 남기는 행은 전부 `with` 가 정상 종료하는 경로라
같은 연결이어도 커밋된다. Grok 적대 리뷰가 깼고 여기 고쳐 적는다.)

**실패는 삼키고 `logging.warning` 으로 남긴다.** 질의는 그대로 답한다 —
원장이 자기가 기록하는 것을 죽일 수 있으면 안 된다. 세 가지를 함께 못 박는다:

- `try` 는 **쓰기뿐 아니라 값 만들기까지** 감싼다. `filters`·`hit_paths` 를 만들다 난 버그가 500이 되면 안 된다
- 경고에 DSN 을 싣지 않는다 — `redact_dsn` 을 쓴다. 이 저장소는 예외 경로로 DSN 을 흘린 적이 이미 있다 (D21)
- 로그 연결도 `with` 로 연다. 안 그러면 연결이 샌다

**남기지 않는 경우 둘.**
- `VALIDATION` 으로 거절된 요청 — `project` 가 정해지기 전이라 적을 자리가 없다
- `INTERNAL` 로 죽은 요청(임베딩 실패·DB 실패) — 남기면 `hit_count = 0` 이 `결과 없음`과 `고장`을 섞어 센다.
  `plan.md` §9의 완료 조건이 바로 그 값 위에 서 있다

→ **2026-12-18** (D82): 빠지는 경우가 더 생겼다. `BUSY` 로 거절된 요청은 기록 전에 끝나 남지 않는다.
정상 종료한 질의도 기록 연결이 표 락을 `LOG_LOCK_TIMEOUT_MS` 넘게 기다리면 빠지고 경고 한 줄이다 (D82 ④)

**정상 종료했는데 결과가 빈 질의는 반드시 `hit_count = 0` 으로 남긴다.** 그것이 `plan.md` §9에 남은 마지막 조건이다.

### D51 인덱스와 보존

`005_query_log_index.sql` 이 하나를 만든다.

```sql
CREATE INDEX IF NOT EXISTS kb_query_logs_project_time
  ON kb_query_logs (project, created_at DESC);
```

`kb_status` 가 부를 때마다 `WHERE project = … AND hit_count = 0` 을 세는데 이 표에는 PK 말고 인덱스가 없었다.

- **v1 은 지우지 않는다.** append-only 이고 질의량을 따라 자란다. 정리 명령을 만들지 않는다.
  → D68: D68 이후에 남는 `query` 는 벗긴 2000자 이하다. 넘으면 `VALIDATION` 이라 남지 않는다 (D50)
- **백업 대상이 아니다.** `kb_events` 와 다르다 — 이것은 Git 이 재현하지 못하는 지식이 아니라 `plan.md` §9 의 마지막 완료 조건의 *측정*이다.
  잃으면 측정을 잃지 지식을 잃지 않는다

### D52 — `plan.md` §7의 게이트 문장

`plan.md` §7의 단계별 게이트 목록에 `9단계 전에 Q32` 를 넣는다. Q32는 **같은 PR 에서** D48–D52로 닫힌다.

게이트는 N 을 *막힌 가장 이른 단계 바로 앞*으로 유도한다. Q32가 닫힌 뒤에는 막힌 단계가 없으므로
N 은 `plan.md` §7 번호 목록의 마지막인 10 그대로이고, 세 문서의 `1–10단계` 주장은 움직이지 않는다.
문장은 Q32가 닫힌 뒤에도 지우지 않는다 — 다른 게이트 문장과 같은 규칙이다.

### D48–D52 선택지

| 결정 | A | B | C | 버린 이유 |
|---|---|---|---|---|
| D48 대상 | 검색 둘 | 도구 여덟 전부 | 검색 둘 + `kb_status` | B는 `hit_count` 가 뜻 없는 표면에 그 컬럼을 강제하고 원장의 단위를 `호출`로 바꾼다. C는 현황 질의가 자기가 보고하는 수를 늘린다 |
| D49 `client` | 키워드 인자 | 요청 `body` 필드 | 헤더 | B는 HTTP 호출자가 얼굴을 위장할 수 있고 D46의 `같은 인자 dict` 를 깬다. C는 D7 게이트 말고는 헤더를 보지 않는 지금 구조에 표면을 하나 더 만든다 |
| D49 `hit_paths` | 중복 유지 | 중복 제거 | 이벤트도 `event:<id>` 로 섞기 | B는 `[A#0, A#1]` 과 `[A#0]` 을 같게 만들어 D33이 이 원장에 준 목적을 지운다. C는 한 `text[]` 에 두 종류의 식별자를 섞어 소비자가 파싱하게 한다 |
| D50 연결 | 검색과 같은 연결 | **별도 autocommit** | 로그 전용 풀 | A는 INSERT 실패가 검색 트랜잭션을 중단시켜 **실패를 삼킬 수 없게** 만든다. C는 v1 이 갖지 않은 수명 관리를 들여온다 |
| D50 실패 질의 | 남긴다 | **남기지 않는다** | 별도 컬럼으로 구분 | A는 `hit_count=0` 에 고장을 섞어 `plan.md` §9의 조건을 무의미하게 만든다. C는 컬럼 신설이라 `002` 를 다시 여는데, 얻는 것이 v1 에는 없다 |

### D48–D52 가 닫지 않는 것

- **`client` 는 stdio 와 HTTP MCP 를 구분하지 않는다.** 실측 — `mcp_server.build(cfg)` 는 전송 인자를 받지 않고
  분기도 없다. 두 전송이 같은 도구 객체를 공유하므로 이 코드 모양에서는 구분할 방법이 없다.
  구분이 필요해지면 전송을 아는 자리에서 값을 주는 결정이 먼저다
- **`hit_paths` 는 `path` 뿐이라 D33의 안정 키 `(path, chunk_idx)` 보다 약하다.** 같은 문서의 청크 0+1 과 1+2 를 구분하지 못한다.
  `len(hit_paths) = hit_count` 는 지키지만 행 집합을 복원하지는 못한다 — 복원이 필요해지면 컬럼을 늘리는 결정이다
- **고장 난 질의는 원장에 없다.** 그래서 이 표로 실패율을 읽을 수 없다. 그 사실은 `kb_ingest_runs` 와 서버 로그가 갖는다
- **보존 규칙이 없다.** 자라는 것을 받아들인 것이지 해결한 것이 아니다 (D24 선례).
  정리가 필요해지면 기간 기준 삭제가 다음 후보이고, 그때 `zero_hit_queries` 가 `최근` 인지 `전체` 인지도 함께 정해야 한다 —
  [service-and-mcp.md](../docs/service-and-mcp.md)는 `최근`이라 적고 구현은 전체를 센다
  → **2026-09-16: 이 항목은 닫히지 않았다.** 지운 것은 문서의 `최근` 한 마디뿐이다.
  미뤄 둔 것은 *보존 규칙이 생긴 뒤의 선택*이지 *오늘의 거동을 적는 문장*이 아니었고,
  그 문장이 구현과 어긋나 있었다. 이제 문서는 구현을 그대로 적는다 —
  그 자리의 정본은 같은 파일의 `zero_hit_queries는 kb_query_logs의 hit_count = 0 건수다` 다.
  **`최근` 인지 `전체` 인지는 여전히 정해지지 않았다**
  → **2026-12-18** (D83): `최근` 이다 — 창은 `ZERO_HIT_WINDOW_DAYS` 이고 응답이 그 값을 싣는다. 행은 여전히 지우지 않는다.
  위에서 가리킨 정본 문장도 그날 창을 넣어 고쳤다 — 지금 문장은 [service-and-mcp.md 의 상태](../docs/service-and-mcp.md#상태)가 갖는다
- **`event_stats`·`get_*` 이 빠지므로 이 표는 `AI가 무엇을 물었나`의 전부가 아니다.** 검색만의 원장이다
- **`GET /v1/docs`(Q30)** 는 이 결정들 밖이다. 표면이 생기면 로그 대상인지 그때 정한다
  → **표면이 생기지 않는다** (D64). 그래서 로그 대상도 아니다

## D53 — 10단계 스모크의 형태와 자리 (2026-09-03 확정)

`plan.md` §7 10단계는 스모크가 **무엇을** 보는지 정했다 — 필수 필드 없는 이벤트 거절 · ingest 후 검색 · stats.
**어떻게 도는지는 어느 문서에도 없었다.** 구현이 조용히 채우면 그 임의가 나중에 계약처럼 인용된다
(D42–D46이 Q17에서 겪은 자리와 같다). 단계를 막지는 않으므로 Q 로 열지 않고 여기서 바로 정한다.

| ID | 결정 내용 | 닫은 질문 |
|---|---|---|
| D53 | 스모크는 `scripts/smoke.mjs` 다. **살아 있는 HTTP 표면만** 때리고 `plan.md` §9 판정 블록에 들어가되 `evidence.mjs` 에는 넣지 않는다 | 없음 (`plan.md` §7 10단계의 형태) |

- **왜 스크립트인가.** `curl -sf` 로는 첫 항목을 판정할 수 없다 — **거절을 기대하는데 그 옵션은 4xx 에서 죽는다.**
  상태코드와 봉투를 함께 보는 판정이 필요하고, 그것은 셸 한 줄이 아니다.
- **왜 HTTP 만인가.** CLI 경로는 `plan.md` §9 블록의 `compose exec api sillok ingest` 가 이미 태운다.
  스모크가 보는 것은 *배포된 서비스가 도는가* 다. (2026-12-08 정정, 감사 F082 — 처음에는 `check-index-parity.mjs` 도
  CLI 경로를 태운다고 적었다. 그 스크립트는 `ingest.scan` 의 목록만 게이트와 대조하고 CLI 도 DB 쓰기도 지나지 않는다.)
- **왜 `evidence.mjs` 에 넣지 않는가.** 증거는 **PR 하나**의 것이고 스모크는 **v1 완료** 판정이다.
  넣으면 모든 PR 이 살아 있는 `api` 에 매인다 — 지금 증거는 `db` 만 있으면 돈다 (D22).
- **부작용은 ingest run 행 하나뿐이다.** project 는 `sillok` 이고, 거절은 저장하지 않으며 stats 는 읽기다.
  두 번째 run 이 아무것도 바꾸지 않는 것이 D30 이므로 반복해도 원장이 부풀지 않는다.
- **검색어는 project 이름과 다른 축이다.** 처음에는 질의를 project 이름으로 두었는데,
  고장 주입에서 *색인이 비었다* 와 *그 이름이 본문에 없다* 가 구분되지 않았다 (실측). `--query` 로 나눴다.
- **`ok: true` 는 색인이 성공했다는 뜻이 아니다.** 실패한 run 도 행이 생기면 봉투는 성공이고
  `status` 만 `failed` 다 (D32·D21). 스모크는 `status === 'ok'` 와 `files_seen > 0` 을 함께 본다 —
  보지 않으면 **실패한 색인 + 낡은 인덱스의 히트**가 통과로 나온다 (Grok 적대 리뷰가 잡았다).
- **주입은 커밋한다.** `scripts/smoke.test.mjs` 가 계약대로의 가짜 서비스를 세우고
  거기에 스모크를 태운다. DB 도 도커도 필요 없으므로 **그 주입만은 `evidence.mjs` 에 넣는다** —
  넣지 않는 것은 스모크 자신이지 스모크가 무는지 보는 검사가 아니다.
- **항목을 늘리려면 `plan.md` §7 을 먼저 고친다.** 스크립트가 셋보다 많이 보면 그 순간 `plan.md` §7 이 사본이 된다.

### D53 선택지

| 안 | 버린 이유 |
|---|---|
| `curl` 여러 줄을 `plan.md` §9 블록에 나열 | 거절 항목을 판정하지 못한다 — `-sf` 가 4xx 에서 죽고, 빼면 이번엔 실패를 통과로 읽는다. 봉투도 보지 않는다 |
| pytest 케이스로 만든다 | D22 의 `test` 프로파일 안에서 돌므로 살아 있는 `api` 를 때리지 못한다. 그 프로파일에는 `8080` 이 없다 |
| **`scripts/smoke.mjs`** | 채택. 게이트·증거와 같은 언어이고, 판정을 코드로 쓸 수 있으며, 실패하면 종료 코드가 1 이다 |

### D53 이 닫지 않는 것

- **스모크는 9단계 원장을 보지 않는다.** `plan.md` §7 이 셋만 말하고 이 결정은 `plan.md` §7 을 고치지 않는다 —
  그 자리는 `plan.md` §9 체크박스가 이미 갖고 있다
- **검색어 기본값 `Sillok` 은 이 저장소의 자기 색인을 전제한다.** 다른 workspace 에서는 `--query` 를 준다
- **이 스모크를 자동으로 도는 자리는 없다.** ~~CI 가 없다~~ — 그 공백은 이 결정 밖이다.
  → **D74 (2026-12-08)**: CI 는 생겼지만 증거만 돈다. 스모크는 살아 있는 `api` 를 요구하고 PR 하나의 증거가 아니다
- **`SILLOK_BEARER_TOKEN` 이 걸린 배치에서만 헤더를 붙인다.** 토큰이 틀린 경우를 스모크가 따로 보지 않는다
- **부작용은 ingest run 행 하나가 전부가 아니다.** 9단계가 붙어 `search_docs` 가 질의 원장에도 한 행을 남긴다 (D48).
  둘 다 정상 운영과 같은 모양이라 받아들이지만, `kb_status` 의 수는 스모크를 돌린 만큼 자란다

## D54–D57 — 운영 (2026-09-03 확정)

`plan.md` §7 1–10단계가 끝나면서 **단계 밖에 남아 있던 공백**을 닫는다.
넷 다 "필요해지면 그때"로 미뤄져 있었는데, `이벤트는 백업 대상`이라고 **네 문서가 적어 두고
명령이 한 줄도 없는** 상태가 그 미룸의 대가였다.

| ID | 결정 내용 | 미뤄져 있던 자리 |
|---|---|---|
| D54 | 절차의 정본은 새 [docs/operations.md](../docs/operations.md)다. 백업 대상은 `kb_events` **하나**다 | 백업을 요구하는 네 문서, 명령 0건 |
| D55 | 검사는 제품과 **같은 DB·같은 볼륨**을 쓴다. 격리는 이름으로 하고 검사가 그것을 지킨다 | D22 `격리는 정하지 않았다` |
| D56 | ~~**CI 를 두지 않는다.**~~ → **D74 가 개정한다** — CI 가 손과 같은 증거를 돈다 (2026-12-08). 비밀 유출은 게이트의 검사 17 이 매번 본다 | D26 의 1회성 실측 |
| D57 | **외부 기여를 받지 않는다.** D15 의 `개인 도구`가 그대로다 | D26·D27 의 `필요해지면 그때` |

### D54 절차의 자리와 백업 대상

`doc_type: runbook` 은 taxonomy 에 선언만 되고 한 번도 쓰이지 않았다. 그 값이 이 파일이다.

**뜨는 것은 `kb_events` 뿐이다.** `kb_documents`·`kb_chunks` 는 Git 이 원본이고 `ingest` 가 다시 만든다.
`kb_ingest_runs` 는 색인 이력이지 지식이 아니고, `kb_query_logs` 는 `plan.md` §9 의 마지막 완료 조건의 *측정*이다 (D51).
전체 덤프는 재생성 가능한 것을 함께 나르고, **복원 때 문서 인덱스가 그 시점의 Git 과 어긋나게 만든다.**

`--data-only` 인 이유는 스키마를 마이그레이션이 세우기 때문이다 — 정본 DDL 은 [data-model.md](../docs/data-model.md) 다 (D17).
DDL 을 함께 뜨면 그 사본이 갈라진다. (2026-12-08 정정, 감사 F060 — 처음에는 `스키마의 정본이 migrations/` 라고 적어 D17 과 어긋났다.)
복원 뒤 **시퀀스를 손으로 맞추지 않는다** — `pg_dump --data-only --table=kb_events` 가
그 테이블이 소유한 시퀀스의 `setval` 을 덤프 안에 이미 담는다 (2026-09-03 실측).
처음에는 손으로 맞추는 단계를 적었는데, 복원을 실제로 돌려 보고 그것이 덤프가 정한 값을
사람이 다시 정하는 것임을 알았다.

### D55 검사가 쓰는 DB

두 번째 Postgres 를 세우지 않는다 — D13 의 `두 개` 를 다시 해석해야 하고, 얻는 것이 v1 에는 없다.
대신 **격리를 이름으로 한다**: 검사의 `project` 는 전부 `t_` 로 시작하고, 그 밖을 건드리지 않는다.

**그 불변식을 검사가 지킨다** (`tests/test_conventions.py`). 산문으로만 두면 다음 검사가 `sillok` 을 쓰고,
그 순간 검사가 제품 데이터를 지운다. 실제로 이 저장소에서 스모크 주입이 찌꺼기 행을 남긴 적이 있다.

### D56 CI 와 비밀

~~**CI 를 두지 않는다.**~~ 공개 저장소라 외부 독자가 먼저 찾는 자리이므로 부재를 결정으로 적는다 —
증거는 `evidence.mjs` 한 번으로 손에서 모으고, 그것이 이 저장소의 규모에 맞는다.
→ **D74 (2026-12-08)**: 위 문단을 개정한다. CI 가 손과 같은 `evidence.mjs` 하나를 돌고 머지를 막는다.
버린 이유(`둘이 갈라진다`)는 같은 명령 하나를 부르면 성립하지 않는다. 아래 비밀 문단은 그대로다.

비밀은 지금까지 **1회성 실측**뿐이었다 (D26). 게이트에 **검사 17** 을 더해 매번 본다 —
`sk-` 로 시작하는 키 모양, 비밀이 든 DSN, 사설 키 헤더. `.env` 는 `.gitignore` 가 막고,
예외 문구는 D21 이 고정 문자열로 막는다. 셋이 함께 서는 것이지 하나가 다 하지 않는다.
→ **2026-09-27**: 검사 17 이 보는 파일은 **커밋될 수 있는 것 전부**다 — git 의 추적 파일과 무시되지 않은 미추적 파일.
확장자 허용 목록을 버렸다: `Dockerfile` 의 `ENV`, 확장자 없는 `id_rsa`, `.sh`·`.cfg`, `.env.production` 이
그물 밖이었다 (감사 F109). 무시된 파일(`.env` 등)은 커밋되지 않으므로 보지 않는다 — 보면 키가 든 로컬 `.env` 하나가
매번 게이트를 붉힌다(실측). git 원천은 정규 파일만 본다(링크·중첩 저장소는 walk 처럼 따라가지 않는다).
**walk 로 물러서는 것은 git 이 없거나 이 나무가 자기 git 의 최상위가 아닐 때뿐**이고, 요약 줄 `비밀 검사` 가 그 이유를
적는다. 그 밖의 git 실패(소유권 의심·읽을 수 없는 `.git`·버퍼 초과)는 운다 — 미추적 경로가 버퍼를 넘자 조용히 walk 로
가서 `node_modules` 의 키를 못 봤다(리뷰).
walk 는 무시된 로컬 파일까지 읽는다 — git 없는 나무에 키가 든 `.env` 가 있으면 게이트가 운다.
**런북 산출물 면제는 walk 에서만 있다** — git 원천에서는 무시된 것이 이미 빠지고, `git add -f` 로 강제 추적한 것은 본다.
이진·UTF-16 파일도 읽는다 — NUL 을 지운 뒤 본다(모양들은 ASCII 라 UTF-16 도 그렇게 드러난다). NUL 하나로 파일을 건너뛰면 키가 든 문서가
숨었다(Grok 리뷰). **비밀이 든 DSN 은 `redact_dsn` 과 같은 규칙으로 자른다** — userinfo 는 공백 전까지의 마지막 `@` 앞이고
암호는 **닫힌** `${…}` 치환 밖의 첫 `:` 뒤다. 질의의 `password`·`sslpassword`(퍼센트 인코딩된 키도)와 `postgresql+드라이버://` 도 본다.
비켜 가는 것은 셋뿐이다 — D16 의 계약 값 `sillok`, 이미 가린 `***`, 통째로 `${…}` 이고 기본값이 없거나 그 둘인 치환(compose).
한 줄 정규식은 `p@ssw0rd`·`${USER}:암호` 를, 첫 함수는 닫히지 않은 `${`·질의 암호·치환 기본값을 놓쳤다(Grok 재검토).
`.gitignore` 는 `.env.*`(`.env.example` 만 빼고)·`.envrc`·`*.key`·`id_rsa*`·`id_ed25519*` 도 막는다.
**빌드 컨텍스트는 허용 목록이다** — `.dockerignore` 가 전부 막고 Dockerfile 이 `COPY` 하는 것만 되살린다.
그 안에서도 바이트코드·가상환경·env·키·원장 덤프는 뺀다. 거부 목록은 호스트의 `__pycache__` 를 이미지에 실었다(실측).
**하네스 사본도 커밋될 수 있는 것만 담는다** — 예전에는 케이스마다 실제 `.env` 를 임시 폴더로 복사했다 (감사 F120).
git 이 없으면 walk 로 복사하되 로컬 비밀 모양(대소문자를 가리지 않는다)과 도구·로그 자리는 뺀다.
사본마다 로컬 비밀 모양이 없는지 하네스가 스스로 본다.

### D57 기여

**받지 않는다.** D15 의 `개인 도구` 가 `plan.md` §2 에 살아 있고, 공개(D26)는 *읽을 수 있게* 한 것이지
*함께 만들자*는 것이 아니었다. 기여 절차·이슈 템플릿·행동 강령을 만들지 않는다 —
만들면 지키지 못할 약속을 문서가 하게 된다.
**두 README 는 이미 그렇게 말하고 있었다** — `기여 절차도, 이슈 템플릿도, 하위호환 약속도 없습니다`.
빠져 있던 것은 문장이 아니라 **결정**이었다. 그 문장이 관행이 아니라 계약이 된다.

### D54–D57 선택지

| 결정 | 버린 안 | 버린 이유 |
|---|---|---|
| D54 대상 | 전체 덤프 | 재생성 가능한 것을 함께 나르고, 복원 시점의 인덱스가 Git 과 어긋난다 |
| D54 자리 | `data-model.md` §운영 확장 | 그 파일은 DDL 의 정본이다. 절차가 섞이면 스키마를 보러 온 사람이 운영 문서를 읽는다 |
| D55 | 두 번째 db 서비스 · 별도 데이터베이스 이름 | D13 의 `두 개` 개정이 필요하고, 마이그레이션을 두 곳에 적용해야 한다 |
| D56 | GitHub Actions | 손에서 도는 증거가 이미 6종이다. CI 를 더하면 그 둘이 갈라지고, 갈라진 쪽이 느슨해진다. → **D74 가 이 안을 골랐다** — CI 가 같은 명령 하나를 부르면 갈라질 목록이 없다 |
| D57 | 기여 절차를 만든다 | 지킬 수 없는 약속이다. 받지 않기로 하는 것이 정직하다 |

### D54–D57 이 닫지 않는 것

- **백업을 *언제* 뜨는지는 정하지 않는다.** 주기도 보관 기간도 없다 — 개인 도구의 규모에서
  자동화는 지키지 못할 약속이 된다. 명령이 있다는 것이 이 결정의 전부다
- ~~복원을 실측하지 않았다~~ → **2026-09-03 에 돌렸다.** 이벤트가 든 덤프를 되부어 행과 시퀀스가
  그대로 돌아오는 것을 확인했고, 그 과정에서 **첫 절차가 틀렸다는 것**이 드러났다 —
  `TRUNCATE`·`ON_ERROR_STOP`·`stop api` 없이 부으면 `COPY` 가 기본 키에서 걸리는데도
  `psql` 이 계속 가서 **종료 코드 0 으로 끝난다** (Grok 적대 리뷰가 이 자리를 지목했다).
  덤프가 시퀀스 `setval` 을 이미 담고 있다는 것도 그때 알았다 — 손으로 맞추는 단계를 뺐다
- **검사 17 은 모양만 본다.** 새로 발명되는 비밀 형식은 못 잡는다. `.env` 를 커밋하는 것은
  `.gitignore` 가 막고, 예외로 새는 것은 D21 이 막는다 — 셋이 겹쳐야 한다
- **검사 17 은 작업 트리의 내용을 읽는다.** 스테이지에만 있고 작업 트리에서 지운 내용은 보지 않는다.
  `git add -f` 로 무시된 파일을 강제로 추적하면 그때부터 추적 파일이라 본다
- **비밀이 든 DSN 판정은 URI 모양만 본다.** 키워드 형식(`host=… password=…`)의 암호, 같은 토큰 뒤쪽의 `}` 로 닫히는
  치환, 밑줄이 든 드라이버 이름은 보지 않는다 — 이 저장소가 커밋하는 모양이 아니다 (Grok 재검토)
- **드라이버 문구에서 지우는 암호 조각은 세 글자 이상이다.** 더 짧은 조각을 문구 전체에서 지우면 낱말이 망가진다.
  사용자 이름과 같은 조각도 지우지 않는다 — D16 의 기본값처럼 공개된 값이다
- **`t_` 접두사는 파이썬 소스의 글자 모양만 본다** — 어느 모양을 보는지는 `tests/test_conventions.py` 의
  `PROJECT_SHAPES` 가 소유한다. 여기에 목록의 사본을 두지 않는다.
  처음에는 상수 하나만 봤고 `_wipe` 가 그물 밖이었다 (Grok 적대 리뷰). 값은 D25 로 정규화한 뒤에 본다.
  **계산해서 만든 project, 위치 인자, `("project", "x")` 쌍, 문자열 안에 이스케이프한 JSON, SQL `IN (…)` 은 여전히 밖이다.**
  쌍은 필드 이름 목록(`["project", "kind", …]`)과 글자가 같아 거짓 양성이 났다(실측).
  글자로 보므로 주석·docstring 안의 `project="…"` 도 문다 — 거기에도 `t_` 를 쓴다.
  모양마다 무는 꼴과 물면 안 되는 꼴은 같은 파일의 `CAUGHT`·`NOT_CAUGHT` 가 합성 문자열로 잠근다 —
  실제 검사 파일에 그 꼴이 없으면 넓힌 정규식을 되돌려도 그물 검사가 초록이었다(재검토 실측).
  → **2026-12-08 (감사 F115)**: 범위가 `dbcheck` 를 임포트하는 파일이던 것을 **`tests/` 의 모든 검사 파일**로 넓혔다.
  "DB 에 닿으려면 그 임포트가 있어야 한다" 는 전제가 거짓이었다 — HTTP 얼굴을 때리는 검사의 기본 DSN 은
  `127.0.0.1:5432` 이고, 5432 를 게시한 호스트에서는 그것이 진짜 DB 다. 그 파일들이 질의 문자열로
  `project=sillok` 을 쓰고 있었다(지금은 전부 죽은 DSN 이나 가짜 Service 에 닿아 실제로 쓴 적은 없다).
  어느 파일이 닿는지 가리지 않고 **모든 검사의 project 를 `t_` 로 둔다** — 위 문장 그대로다.
  같은 날 독립 리뷰가 들여쓴·타입 주석 붙은 상수, f-string 값, CLI 인자(`"--project", "…"`)가 샌다는 것을
  실측했다 — 그 모양도 더했고 `tests/test_cli.py` 의 `sillok` 셋을 `t_cli` 로 바꿨다.
  재검토가 argv 한 토큰 `--project=…`, 타입 주석 붙은 기본값(`project: str = "…"`), `r"…"` 접두사를 더 찾아 그것도 더했다

## D58–D64 — 열린 Q 일곱 (2026-09-03 확정)

`plan.md` §7 1–10단계와 운영이 닫히고 남은 것은 **단계 밖의 질문 일곱**이었다.
Q13·Q14·Q22·Q23·Q24·Q25·Q30 — 어느 것도 단계를 막지 않았고, 그래서 오래 열려 있었다.

**한 줄로 꿰면 이렇다: v1 은 목록 표면을 만들지 않는다.**
다만 그 문장이 Q30 까지 덮지는 않는다 — `GET /v1/docs` 는 D35 가 **지목 조회**로 분류한 것이지
목록이 아니다. 셋을 한 질문으로 묶는 것은 틀렸고, 그 오류는 적대 리뷰가 잡았다.

| ID | 결정 내용 | 닫은 질문 |
|---|---|---|
| D58 | 페이지네이션·목록·타임라인은 v1 밖이다. **모델이 읽는 응답에만** 천장을 준다 | Q13 |
| D59 | 이벤트 수정 경로를 만들지 않는다. 정정은 **새 이벤트**다 | Q14 |
| D60 | `repo` 는 v1 내내 `''` 이고 그것이 규칙이 된다. 응답에 싣지 않는다 | Q22 |
| D61 | `status` 의 생애를 정한다. **Git 쪽 증거이고 스키마는 그대로다** | Q23 |
| D62 | D1–D15 의 선택지는 복원하지 않는다. 대신 모든 `## Dnn` 절에 선택지 표를 강제하고, 그보다 앞서 표 없이 확정된 절만 이름으로 면제한다 | Q24 |
| D63 | SKILL 헤더에 **본문 해시**를 박는다. 새 표면을 만들지 않는다 | Q25 |
| D64 | `GET /v1/docs` 를 만들지 않고 스케치를 지운다 | Q30 |

### D58 목록은 만들지 않고, 천장은 모델이 읽는 곳에만

컬렉션·커서·타임라인은 v1 밖이다. D12 가 UI 를 이미 뺐고, 이유는 품이 아니라 **토큰 불변식**이다.
**천장이 있는 목록은 페이지네이션이 아니다** — `next` 가 없고 나머지를 달라고 할 방법도 없다.
나머지를 달라는 것이 곧 v1 이 만들지 않는 그 표면이다.

**경계는 MCP 노출이다.** 모델이 읽는 응답에는 천장이 필요하고, 운영자 응답에는 필요 없다 —
아니면 숫자를 발명하게 된다.

| 자리 | 모델이 읽는가 | 결정 |
|---|---|---|
| `event_stats.by_module` | 그렇다 | 12개, `count` 내림 → 키 오름. **`by_module_omitted` 를 함께 낸다** |
| `search_events` 의 `summary` | 그렇다 | `search.clip_excerpt` 를 그대로 쓴다 — 799자 + `…` 로 **합 800자** (D33 §8) |
| `save_event` 의 `payload` | 그렇다 (`get_event` 가 행을 돌려준다, D39) | 아래 식이 2000자 이하. **`summary` 와 같은 숫자**이고 같은 이유다 |
| `ingest` 의 `skipped[]` | **아니다** — `POST /v1/ingest` 는 MCP 도구가 아니다 | **천장 없음.** 운영자는 목록 전체를 원한다 |

**`payload` 의 길이는 한 가지로만 잰다** — `json.dumps(payload, ensure_ascii=False, separators=(",", ":"))`.
구분자를 적지 않으면 기본값이 공백을 넣어 **같은 객체가 재는 사람에 따라 통과와 거절로 갈린다.**
거절 문구는 D25 의 형태를 따른다 — `payload longer than 2000`.
저장된 `jsonb` 는 Postgres 가 정규화하므로 이 수는 **입력을 재는 것**이고, 그 사실을 여기 적는다.

**`by_module_omitted` 가 그 천장을 안전하게 만든다.** D23 은 `sum(by_module) <= total` 이
*module 없는 행이 빠졌다*는 뜻이라고 정했다. 천장만 얹으면 같은 부등식이 두 가지를 한꺼번에
뜻하게 된다. 새 정수가 천장이 떨어뜨린 **키 수**를 말한다. 그것으로 차이가 완전히 풀리지는 않는다 —
떨어진 키들의 **행 수**는 여전히 알 수 없다. 알 수 있는 것은 *천장이 걸렸는가*이고,
`0` 이면 그 부등식이 D23 의 뜻 그대로라는 것이다. 그 이상은 목록 표면이 필요하고 v1 은 만들지 않는다.
**빈 문자열 `module` 은 키가 된다** (D23 이 `""` 를 그대로 저장한다). 그 키도 12 를 함께 센다.
키 정렬은 `COLLATE "C"` 다 — D33 이 경로에 쓴 것과 같은 이유로, 로케일이 순서를 바꾸면 안 된다.

`skipped[]` 에 천장을 두지 않는 것은 **결정이지 누락이 아니다.** 다음 사람이 그것을 고치지 않도록 적는다.

### D59 이벤트 수정 경로

`kb_events` 는 append-only 다 (D24). 수정 경로는 `repeat_causes` 가 센 근거를 나중에 고쳐 쓰게 만든다.
**정정은 그 자체가 이벤트다** — 원장이란 그런 것이다.
[data-model.md](../docs/data-model.md) 의 `v1은 삭제보다 payload/summary 수정` 은 바뀐다: v1 은 둘 다 하지 않는다.

→ **2026-12-10** (D80): compose 에서는 DB 가 집행한다 — `api` 의 역할은 `kb_events` 에 `SELECT`·`INSERT` 뿐이다.
→ **2026-12-26** (D113): 정정하는 사건은 `supersedes` 에 앞의 사건의 id 를 적는다.

### D60 `repo`

D5 는 v1 에 **project** 를 여럿 준 것이지 repo 를 여럿 준 적이 없다.

- `repo` 는 모든 행에서 `''` 이고 다른 값을 쓰지 않는다. 검사가 그것을 단언한다
- **응답에 싣지 않는다.** 값이 상수인 필드는 소음이고, 지금 실으면 두 번째 repo 가 생기는 날이
  마이그레이션인데도 아무 일 없는 것처럼 보인다
- 정렬 키에는 `repo` 를 남긴다 — 값이 바뀌는 날 순서가 흔들리면 안 된다

### D61 `status` 의 생애 — **Git 쪽 증거이고 스키마는 그대로다**

| 값 | 언제 | 게이트가 요구하는 것 |
|---|---|---|
| `current` | 지금 규범. 기본값 | — |
| `draft` | 아직 계약이 아니다 | 게이트가 더 요구하는 것은 없다 — 도달성은 이미 모든 문서에 걸린다 |
| `superseded` | 다른 문서가 그 자리를 대신했다 | `superseded_by:` — 아래가 정하는 한 경로 |
| `stale` | 사실이 낡았는데 아직 못 고쳤다 | `stale_since: YYYY-MM-DD` — 오늘보다 뒤면 실패한다. 오늘은 UTC+14 의 날짜다 — 어느 시간대의 오늘도 넘지 않는다 |

**`superseded_by` 의 값은 게이트가 `색인 대상` 으로 세는 그 목록에 있는 경로다.** `색인 대상` 이라는 말은 이 저장소에
네 벌이 있다 — 게이트의 `INCLUDE`, ingest 의 `scan()`, 게이트의 `MUST_EXCLUDE`, `kb_documents` 의 행.
**게이트가 검사하므로 게이트의 것이다**: `INCLUDE` 에 걸리고 `MUST_EXCLUDE` 에 걸리지 않는 `.md`.
형식은 D30 의 `path` 와 같다 — 레포 루트 기준 상대 경로, 구분자는 슬래시, 선행 `./` 없음.
자기 자신을 가리키면 실패한다. 사슬은 막지 않는다 — 두 문서가 서로를 가리키는 것은
둘 다 대체됐다는 뜻이고, 그 판단은 사람이 한다.

**두 키는 게이트가 보는 증거이지 컬럼이 아니다.** `kb_documents` 에는 그것을 둘 자리가 없고
새로 만들지도 않는다 — ingest 는 D29 가 정한 네 필드만 읽고 나머지를 버린다 (D30 §7).
DB 는 `status` 만 갖는다. **그 값을 응답에서 보고 싶다면 그것은 스키마 변경이고 다른 결정이다.**

이 저장소의 문서는 전부 `current` 다. 나머지 셋은 **필요해지는 날 규칙이 이미 있도록** 둔다.

**D33 §1 을 뒤집지 않는다.** 그 결정은 `status: "current"` 가 *기본값이 아니라고* 못 박았고
이 결정은 그것을 그대로 둔다 — `status` 를 안 주면 `draft` 도 함께 나온다.
D33 이 그 기본값을 거절한 이유가 `무엇이 언제 stale 이 되는가` 였고 D61 이 그 물음에 답했지만,
**답이 생겼다는 것이 곧 기본값을 만들 이유는 아니다.** 거르고 싶으면 호출자가 `status` 를 준다.
기본 필터를 만들려면 D33 을 개정하는 별도 결정이 필요하다.

### D62 잃어버린 선택지

- D1–D15 의 `A`/`B`/`C` 라벨은 이력으로 남긴다. **복원하지 않는다** —
  복원은 곧 창작이고, 이 파일은 창작이 들어가면 안 되는 하나다
- 규칙: 모든 `## Dnn` 절은 `선택지` 또는 `버린 안` 표를 갖는다. 게이트가 검사한다.
  규칙보다 앞서 표 없이 확정된 절만 **면제 목록에 이름을 적어** 둔다 — 조용히 건너뛰지 않는다.
  **면제는 D30 앞의 절만 될 수 있다** — 규칙이 선 뒤의 결정은 처음부터 표를 갖는다.
  면제는 정확히 넷이다: `## D26` · `## D27` · `## D28` · `## D29`.
  나머지(`## D16–D20`·`## D21`·`## D22`·`## D23–D25`)는 이미 표를 갖고 있다.
  검사는 모든 `## Dnn` 절을 보고 위 넷만 이름으로 뺀다 — 나머지가 표를 갖는다는 위 문장도 그렇게 검사된다.
  게이트는 위 세 문장(경계·면제·나머지)을 **각각 한 줄로** 읽고, 그 문장들도 절 제목도 표도 **렌더되는 본문**에서만 읽는다 —
  펜스·HTML 블록 밖, 문단 안의 주석·처리 지시(줄을 건너도) 밖. 셋 다 ADR 에 하나뿐이고 이 절 안인지 ·
  적힌 수와 이름 수가 같고 이름이 겹치지 않는지 · 같은 번호의 절이 둘이 아닌지 ·
  이름마다 제목에 적힌 그대로의 절이고 경계 앞인지 · 경계 앞의 절이 면제와 나머지에 하나씩 정확히 나뉘는지 ·
  면제된 절에 표가 생기지 않았는지(낡은 면제)를 본다. 면제가 다 사라지면 수를 `영` 으로 적는다
  (2026-12-09 개정, 감사 F032).
  절 제목이 `## D35–D38` 처럼 묶여도 **한 절로 센다** — 경계 앞인지는 그 이름(`## D35–D38`)에 적힌 번호 중 가장 큰 것으로 본다.
  이름 뒤의 제목 글에 든 번호는 세지 않는다.
  경계 번호를 품은 묶음은 경계 앞이 아니다(2026-12-11 명시 — 앞 번호만 보던 게이트가 그 묶음을 면제로 받았다)

### D63 배포된 SKILL 사본의 노후

`GET /v1/skill` + `kb_status.skill_version` 은 새 표면이고 `plan.md` §7 에 그 단계가 없다.
더 싸고 충분한 것: **사본이 들고 다니는 헤더에 본문의 해시를 박는다.**

- 헤더에 `본문 해시: sha256:<앞 12자리 소문자>` 가 생긴다.
  **대상은 그 줄이 든 인용 블록(`>` 로 시작하는 연속 줄) 다음부터 파일 끝까지**이고,
  D30 의 정규화를 그대로 쓴다(줄 끝을 LF 로, BOM 제거). 그래야 CRLF 작업 트리에서 값이 흔들리지 않는다
  → **2026-12-19**: 대상은 D85 가 넓혔다 — **해시 값 12자리만 뺀 파일 전체**다. 위 범위는 front matter 의 `name`·`description` 과
  헤더의 기준일이 바뀌어도 통과했다 (Q48)
- 게이트가 다시 계산해 어긋나면 실패한다 — **원본이 낡은 해시를 들고 나갈 수 없다**
- 사본을 든 사람은 그 한 줄을 공개 저장소와 대조한다. 자동은 아니지만 **경로**이고,
  Q25 가 없다고 한 것이 바로 그 경로다
- **해시를 박는 것과 그것을 지키는 검사는 같은 커밋에서 나간다.** 검사 없이 먼저 박으면
  그 줄은 다음 편집에서 곧바로 낡고, 낡은 해시는 없는 해시보다 나쁘다

### D64 `GET /v1/docs`

**목록이라서가 아니다** — D35 는 그것을 지목 조회로 분류했다(한 경로, 없으면 404).
**`plan.md` §7 이 어느 단계에도 넣지 않았고 소비자가 없어서다:**

- MCP 는 그것을 노출하지 않는다 (D42–D46 이 도구 여덟을 못 박았다)
- 문서를 나열할 UI 는 v1 밖이고 (D12), D58 이 그것을 계속 밖에 둔다
- 그것이 할 지목 읽기는 이미 있다 — `get_file` 이 색인된 문서의 본문을 주고(D36) `search_docs` 가 그것을 찾는다.
  `GET /v1/docs` 는 **같은 방에 세 번째 문**을 다는 일이다

그래서 [plan.md](../docs/plan.md) §5 와 [service-and-mcp.md](../docs/service-and-mcp.md) 에서 지우고
옛 문장을 `RETIRED` 에 등록한다. `api.py` 가 이미 내는 404 가 답의 전부가 된다.
D35 의 표는 *만들었다면* 의 규칙으로 남는다 — 그 표도 단계를 잡은 적이 없다.

`POST /v1/ingest` 는 그 줄에 남는다. 같은 함수의 HTTP 얼굴이기 때문이다 (D20).

### D58–D64 선택지

| 결정 | 버린 안 | 버린 이유 |
|---|---|---|
| D58 | 커서 페이지네이션을 넣는다 | 토큰 불변식이 막는다. `top_k` 를 넘는 결과를 보는 방법이 곧 "관련 문서 전부" 다 |
| D58 `by_module` | 천장만 얹는다 | D23 의 `sum(by_module) <= total` 이 두 가지를 한꺼번에 뜻하게 된다 |
| D58 `skipped[]` | 50개로 자른다 | 형제 숫자가 없어 발명이 된다. 운영자 응답이라 천장이 필요 없다 |
| D59 | `PATCH /v1/events/{id}` | append-only 를 깨고 `repeat_causes` 의 근거를 사후에 바꾼다 |
| D60 | `repo` 에 값을 준다 | 두 번째 repo 가 없는데 값을 정하면 그것이 곧 추측이다. 기존 행 이관도 따라온다 |
| D61 | 두 키를 `kb_documents` 컬럼으로 | D29 의 `front matter 필드 = 컬럼` 1:1 을 깨고 `002` 를 다시 연다 |
| D62 | 선택지를 복원한다 | 복원 불가이고 시도는 창작이다 |
| D63 | `GET /v1/skill` + `skill_version` | 새 표면이고 `plan.md` §7 에 단계가 없다. 사본은 그 표면에 닿지도 못한다 |
| D64 | `GET /v1/docs` 를 만든다 | 소비자가 없다 — MCP 비노출·UI 비범위이고 지목 읽기는 `get_file` 이 한다 |

### D58–D64 가 닫지 않는 것

- **`by_module_omitted` 는 응답 모양을 바꾼다.** 소비자가 없어서 지금은 안전하지만,
  같은 이유로 이 필드가 정말 읽히는지 아무도 모른다
- **`payload` 2000자는 새 거절을 만든다.** 이미 그보다 큰 행이 있다면 그 행은 그대로 남는다 —
  소급하지 않는다
- **`draft`·`superseded`·`stale` 을 쓰는 문서가 아직 없다.** 규칙은 있는데 실물이 없으므로
  그 셋의 게이트 검사는 **고장 주입으로만** 관측된다
- **D63 의 대조는 사람이 한다.** 사본이 스스로 묻지 않는다 — 그 자동화는 Q25 가 제안한 표면이고 v1 밖이다
- **D62 의 면제 목록은 손으로 든다.** 넷이 그 안에 있다. 면제된 절에 표가 생기면(목록이 낡으면) 게이트가 운다.
  절을 나머지에서 면제로 **옮기는** 것은 수와 두 목록을 함께 고치는 이 결정의 개정이다 — 게이트는 그 개정이
  앞뒤가 맞는지(수·겹침·나뉨·경계)를 볼 뿐 옳은지는 모른다. 경계(D30)도 이 절이 정하고, 그것을 붙잡는 다른 원천은 없다

## 구현에 고정되는 값

- `vector(1536)` — 임베딩 모델 ID `text-embedding-3-small`
- Postgres 16+, 확장 `vector`, `pg_trgm`
- Git 쓰기는 proposal 응답만. 커밋 없음
- ingest include: `docs/`, 루트 `README*`, `adr/`
- MCP 서버를 stdio 와 Streamable HTTP 두 전송으로 한 코드베이스에서 (D6·D45)
- Service 기본 `http://127.0.0.1:8080`
- 검색 기본 `top_k` 8, 최대 12
- CPython 3.12, uv, pytest (D18)
- 환경변수 이름 여덟 — `DATABASE_URL`, `SILLOK_HOST`, `SILLOK_PORT`, `SILLOK_WORKSPACE`, `SILLOK_BEARER_TOKEN` (D16),
  `SILLOK_MIGRATION_DATABASE_URL` (D80), `SILLOK_PROJECT`, `SILLOK_AUTO_INGEST` (D90). D16 의 `OPENAI_API_KEY` 는 D86 이 뺐다
- 마이그레이션은 `serve` 기동 시 bind 전에 적용, 멱등 (D17)
- 색인 진입점은 `sillok ingest`. CLI는 자기 SQL을 갖지 않는다 (D19·D20)
- ingest 확장자 필터 `.md`, 청크 소프트 상한 1200자·하드 상한 4000자, overlap 없음 (D30)
- `heading_path` 구분자 ` > ` (D30, 형식 정본은 service-and-mcp.md)
- `kb_ingest_runs.status` 값 집합 `running`·`ok`·`partial`·`failed` (D32 — `partial` 은 싣지 못한 문서가 있는 채 끝까지 간 run 이다, D98)
- 싣지 못한 문서의 사유 `not-utf8`·`nul`·`name`·`blob-missing`·`too-large`·`error`, run 의 사유 `git`·`no-docs`·`interrupted`·`error` (D98)
- ingest 락은 세션 advisory, 거절은 `CONFLICT` 409 (D32)
- 검색 병합은 RRF `k=60`, 후보 풀은 60행(D86 뒤 팔은 하나), 문서당 최대 2행, `excerpt` 800자 (D33)
- 키워드는 낱말의 머리 일치 + 덮음 0.40(서로 다른 낱말 셋 이상이면 0.30, D112) + `ts_rank(…, 1)` (문서 · 연산자 없는 이벤트 질의) · `websearch_to_tsquery` (연산자를 쓴 이벤트 질의) (D33·D34·D96)
- 이벤트 `tsv` 입력 네 필드 — `title`·`summary`·`root_cause`·`resolution` (D34)
- `pg_trgm` 은 v1 미사용, 이벤트 벡터는 v1 미충전 (D34)
- 질의 로그를 남기는 표면은 `search_docs`·`search_events` 둘, `client` 는 `http`·`mcp` (D48·D49)
- `hit_count` 는 돌려준 행 수, 문서 `hit_paths` 는 중복을 접지 않는다 (D49)
- 10단계 스모크는 `scripts/smoke.mjs`, HTTP 만, `plan.md` §9 판정 블록 안 (D53)
- 입력 천장 — `root_cause`·`resolution` 2000자, `module`·`created_by`·`related_doc_path` 200자, 검색 `query` 2000자 · 접은 낱말 16개, 요청 본문 4194304바이트 (D68·D96)
- 모르는 키는 `VALIDATION` `unknown field: <이름>` — 업무 라우트 아홉과 도구 여덟. 기간은 `[since, until)` (D69)

## 이 값들이 복제된 위치

정본은 이 파일이다. 아래 사본이 어긋나면 **이 파일이 이긴다.** 값을 바꿀 때 함께 고친다.

| 사본 | 복제된 값 |
|---|---|
| [docs/plan.md](../docs/plan.md) §2 | 확정 스택 표 전체 |
| [docs/spec.md](../docs/spec.md) | 목표·세 층·비목표·미룸에 든 결정 — `save_doc` 는 제안만(D3), 자동 승격 없음(D11), 웹 UI·n8n 은 v1 밖(D12 · `나중에 바꿔도 되는 것`), `DB를 만지는 유일한 문` 의 단위는 함수(D19·D45·D46), 목록 API 없음(D58) 등. 이 목록은 완결이 아니다 — 무엇을 꼽는가는 spec 이, 꼽힌 항목 중 이 파일이 정한 값은 이 파일이 소유한다 |
| [CLAUDE.md](../CLAUDE.md) | 도구 컨텍스트용 미러 — 확정 스택 표, 지금 도는 규칙(D86 · D48–D52 · D88–D90 · D92–D97), 에러 코드 ↔ HTTP(D21), 이벤트 거절 규칙(D10 · D25 · D58 · D68), 검색 규칙(D33 · D34 · D96) 등. 이 목록은 완결이 아니다 — CLAUDE.md 는 정본을 갖지 않는다 |
| [docs/data-model.md](../docs/data-model.md) | `vector(1536)`, 모델 ID, 확장 목록, 질의 로그 컬럼 의미 (D48–D52), 자유 텍스트·`query` 천장 주석 (D68), `rules_version` (D71), 낱말의 무게를 세는 범위 (D96) |
| [docs/service-and-mcp.md](../docs/service-and-mcp.md) | 서비스 주소, 인증, `top_k`, 색인 경로, `kb_status` 가 로그를 쓰지 않는다는 것(D48), 입력 천장(D68), 모르는 키·되풀이 키 문구와 기간 `[since, until)`·필터 벗김(D69), `skipped[]` 사유 넷(D70 · D88), `Authorization` 헤더는 정확히 하나(D16), `project` 제어문자 거절 문구(D75), 파싱되지 않는 이벤트 질의의 문구(D76), 질의의 덮음 규칙 · 순서 · 낱말 상한과 그 문구(D96). **`heading_path` 형식과 요청·응답 JSON 예시는 그쪽이 정본** (감사 F042) — D21 의 `INTERNAL` 봉투와 D48 의 질의 로그 예는 이 파일의 값이다 |
| [docs/skills/sillok-storage/SKILL.md](../docs/skills/sillok-storage/SKILL.md) | 이벤트 필드 천장의 수 (D25·D58·D68). 수의 정본은 이 파일이고, 거절 규칙의 서술은 SKILL 이 소유한다 |
| [scripts/check-layout.mjs](../scripts/check-layout.mjs) | ingest 확장자 필터 `.md` (D30 이 정본), `skipped[]` 사유 셋의 출력 (D30 · D70 → 2026-12-21 D88 이 넷째 `submodule` 을 더한다 — 게이트는 그 구현 PR 이 고친다) |
| [docs/conventions.md](../docs/conventions.md) | 게이트의 색인 제외 사유 셋 (D30 · D70 → 2026-12-21 D88 이 넷째를 더한다 — 그 구현 PR 이 고친다) |
| [migrations/002_schema.sql](../migrations/002_schema.sql) | `kb_ingest_runs.status` 값 주석 (D32) |
| [AGENTS.md](../AGENTS.md) | 확정 전제 요약 블록 |
| [docs/operations.md](../docs/operations.md) | 절차가 기대는 값 — `5432` 미게시(D16), 기동 시 마이그레이션(D17), 덤프는 저장소 밖(D37), 백업 대상은 `kb_events` 뿐(D54), 복제 단위는 스택 전체(D66 → 2026-12-21 D89), 원장의 주인 역할(D80) 등. 이 목록은 완결이 아니다 — 절차의 정본은 그 파일이다 (D54) |
| [.env.example](../.env.example) | D16 환경변수 이름과 기본값 |
| [README.md](../README.md) · [README.ko.md](../README.ko.md) | `5432` 미게시(D16), CLI 이름, 상태표, 다른 저장소를 섬기는 두 길(DB 공유 D89 · 스택 복제 D66), 오류 코드 표의 `UNAUTHORIZED`(D16)·`VALIDATION`(D67) 설명, 질의의 덮음 규칙과 낱말 상한(D96), 플러그인의 설치 명령 · 변수 이름 · 끄는 길(D97), 라이선스 배지와 라이선스 절(D72) |
| [docker-compose.yml](../docker-compose.yml) | 서비스 둘(D13), `5432` 미게시(D16), `test` 프로파일(D22), db digest·`api` 의 uid·권한·command(D18) |
| [Dockerfile](../Dockerfile) | 파이썬 버전과 digest·uv 의 판과 digest(D18), runtime 의 PATH·CMD |
| [pyproject.toml](../pyproject.toml) | 빌드 백엔드와 그 의존성의 판(D18). `uv lock` 이 `uv.lock` 에 옮겨 적는다. 패키지 메타데이터의 `license`(D72) |
| [.claude-plugin/plugin.json](../.claude-plugin/plugin.json) · [.claude-plugin/marketplace.json](../.claude-plugin/marketplace.json) | 서버 명령 · 변수 이름 · SKILL 폴더(D97) |
| [LICENSE](../LICENSE) · [NOTICE](../NOTICE) | 라이선스 전문과 저작권 표시(D72). **저작권 표시 문자열은 `NOTICE` 가 정본이다** |
| [compose.override.example.yml](../compose.override.example.yml) | 호스트에서 `5432` 를 여는 예 (D16 의 예외) |

## D65 — Q33 의 답: 죽은 신호를 대신할 것을 만들지 않는다 (2026-09-05 확정)

> **2026-12-20 D86 이 이 결정의 전제를 없앴다.** 신호를 죽인 것은 문서 벡터였고 벡터 팔이 없어졌다 —
> `search_docs` 의 `hit_count=0` 은 다시 `키워드가 찾지 못한 질의` 그대로다. 결정(대신할 것을 만들지 않는다)은 그대로 둔다.
>
> **2026-12-22 D96 이 아래의 `AND 재현율은 계측하지 않는다` 를 닫았다** — 키워드 팔을 직접 재는 방법(아래)으로 쟀고, AND 를 버렸다.
> `hit_count=0` 은 이제 `질의 무게의 문턱(D112)을 넘은 행이 없는 질의` 다.

[open-questions.md](../docs/open-questions.md) I절 Q33 을 마감한다.

D33 은 `plainto_tsquery` 의 AND 가 재현율을 얼마나 깎는지 재지 않은 채 v1 이 그것을
받아들이기로 하면서, 다시 볼 신호를 하나 지정했다 — `hit_count=0 이 쌓이는 것`.
~~키가 들어오자~~ **벡터가 차자** `search_docs` 에서 그 신호가 죽었다 (2026-09-15 정정).
무엇으로 대신하는가가 Q33 이다.

| ID | 선택 | 결정 내용 | 닫은 질문 |
|---|---|---|---|
| D65 | C | **대신할 것을 만들지 않는다.** 거리 임계값도, 키워드 팔 카운터도 두지 않는다. `zero_hit_queries` 가 무엇을 세는지만 정확히 적고, AND 재현율은 **계측하지 않은 채** v1 이 받아들인다 | Q33 |

### 왜 A(거리 임계값)를 버렸나 — 분포가 겹친다

2026-09-05 실측(이 색인 · `text-embedding-3-small`). 벡터 팔 1위 코사인 거리:

```text
주제 안 최악(가장 먼)  0.7548   마이그레이션은 언제 도는가
주제 밖 최선(가장 가까운) 0.6371   --- --- ---
틈 -0.1176 → 겹친다
```

**정당한 질문이 문장부호보다 멀다.** 표본을 32·14·7 로 늘려도 부호가 같다(틈 −0.0851,
문장부호를 빼고 진짜 질문끼리만 재도 그렇다). 임계값을 `0.67` 에 두면 `리액트 훅의 의존성 배열`
과 함께 `질의 원장`(0.6971)·`인증은 어떻게 하는가`(0.6672)가 떨어지고, `0.75` 에 두면
주제 밖이 거의 다 통과한다.

**D33 이 점수 정규화를 버린 이유가 그대로 걸린다** — `절대 기준을 쓰면 그 상수를 정할 근거가 없다`.
거리도 같은 자리다.

### 왜 B(키워드 팔이 빈 질의를 센다)를 버렸나 — 다른 것을 센다

같은 날 실측. 주제 안 아홉 중 여섯이 키워드 0행이다. 그런데 그 여섯의 이유가 갈린다:

```text
이벤트를 어디에 저장하는가   저장하는가=0   (이벤트를=17)  → 조사·어미
검색 결과를 어떻게 병합하는가 병합하는가=0   (검색=38)     → 조사·어미
백업은 무엇을 뜨는가        백업은=0·뜨는가=0 (무엇을=16)   → 조사·어미
마이그레이션은 언제 도는가   전부 있는데 함께 있는 청크가 없다 → 진짜 AND 손실
how are events stored    전부 있다 (`simple` 은 불용어를 안 뺀다) → 진짜 AND 손실
what does ingest index   같다                              → 진짜 AND 손실
```

**절반이 D14(`simple` 구성)의 조사·어미 문제이지 AND 재현율이 아니다.** 이 수를 신호로 삼으면
D33 이 보려던 것과 다른 것을 세게 되고, 벡터 팔이 훌륭한 질의(`이벤트를…` 1위 0.4986)에서도 켜진다.
**신호처럼 보이는데 신호가 아닌 수**를 원장에 더하지 않는다.

덧붙여 D33 이 0건이라 실측해 둔 `임베딩 백필 경로` 는 이제 3행이다 — 전제 자체가 움직였다.

### 그래서 무엇을 하는가

- **`kb_query_logs` 에 컬럼을 더하지 않는다.** D48–D52 는 그대로다.
- **`zero_hit_queries` 가 무엇을 세는지 적는다** — 문서 벡터가 있으면 `search_docs` 는 필터가
  집합을 비울 때만 0건이다. **키만으로는 그 팔이 차지 않는다.** 그 조건을
  [service-and-mcp.md](../docs/service-and-mcp.md)와
  [plan.md](../docs/plan.md) §9 여덟째 항목에 붙인다. 항목을 뒤집지는 않는다:
  `search_events` 와 필터로 여전히 성립한다

- **AND 재현율은 계측하지 않는다.** 다시 볼 때는 **키워드 팔을 직접 재는 것**이 방법이다
  (위 실측이 그 방법이다). 원장이 대리 지표를 쌓아 주길 기다리지 않는다


→ **2026-09-15: `키가 있으면` 은 벡터가 찬 상태의 대용 표기였다.** 키만 있고 `embedding` 이
NULL 이면 필터 없는 0건이 다시 난다 — 키 없이 색인한 뒤 재색인하기 전이 그 창이다.
SQL 이 거르는 단위는 **필터를 통과한 청크의 비NULL 임베딩**이라 `문서 벡터가 있으면` 보다 좁다.
**D65 를 개정하지 않는다** — 대신할 것을 만들지 않는다는 선택은 그대로다.

### D65 선택지

| A | B | C | 버린 이유 |
|---|---|---|---|
| 벡터 팔에 거리 임계값 | `kb_query_logs` 에 키워드 팔 카운터 | 대신할 것을 만들지 않고 뜻만 적는다 | A는 이 색인에서 주제 안·밖 분포가 겹쳐 상수를 정할 근거가 없다 (D33 이 정규화를 버린 그 이유). B는 절반이 조사·어미 문제라 AND 재현율이 아닌 것을 세고, 벡터가 좋은 질의에서도 켜진다 — 신호처럼 보이는 수가 더 나쁘다 |

### D65 가 닫지 않는 것

- **AND 재현율의 크기를 여전히 모른다.** 실사용 질의 분포가 없다는 D33 의 말은 그대로다.
  달라진 것은 `hit_count=0` 을 기다리면 안 된다는 것뿐이다
- **D14 의 조사·어미 손실을 재지 않았다.** 위 여섯 중 셋이 그것인데 크기는 모른다.
  형태소 분석기는 D14 개정이고 v1 밖이다
- **이 결과는 이 색인의 것이다.** 문서 열한 개 · `text-embedding-3-small` 이다.
  코퍼스가 커지면 분포가 갈라질 수 있고, 그때 A 를 다시 볼 수 있다

## D66 — Q34 의 답: 복제 단위는 `api` 가 아니라 스택 전체다 (2026-09-12 확정)

[open-questions.md](../docs/open-questions.md) J절 Q34 를 닫는다. **단계를 막지 않는다** — 열 단계는 이미 구현됐다.

| ID | 선택 | 결정 내용 | 닫은 질문 |
|---|---|---|---|
| D66 | B | D37 의 `인스턴스를 여럿` 은 **자체 `DATABASE_URL` 을 갖는 스택 전체**다. 같은 DSN 에 `api` 만 여럿 두지 않는다 (→ 2026-12-21 D89 가 개정한다 — 커밋 순서 가드 아래 같은 DSN 을 같이 쓴다). 기본 `up` 은 `db`+`api` 둘 그대로이고 **D13 을 개정하지 않는다** | Q34 |

### 선택지

| ID | A | B | C | 버린 이유 |
|---|---|---|---|---|
| D66 | 같은 DSN 에 `api` 만 project 마다 | **스택 전체 복제 (자체 DSN·나무·포트)** | workspace 뿌리를 두 저장소의 부모로 | A·C 는 아래 실측이 버렸다 |

### A 를 버린 실측

같은 DSN 에 나무가 다른 `api` 를 두고 쟀다. **세 가지가 났다.**

- **색인 파괴.** 가짜 나무 인스턴스가 같은 project 로 ingest 하니 `files_deleted` 10 · `chunks_upserted` 1 이었고
  공유 색인이 `documents` 11→1 · `chunks` 333→1 이 됐다. **오답이 아니라 삭제다.**
- **검색과 원문의 분열.** 그 뒤 한 인스턴스 안에서 `search_docs` 는 한쪽 나무의 청크를,
  `get_file` 은 다른 쪽 나무의 본문을 돌려준다. **두 얼굴에 같은 요청을 보내 `save_doc` 도 쟀다** —
  둘 다 200 이고 `diff` 의 `-` 줄이 각자 제 나무의 본문이었다.
- **동시 기동 실패.** 빈 DB 를 공유하는 인스턴스 둘을 동시에 띄우면 한쪽이 `exit 1` 로 죽는다 —
  `UniqueViolation ... "pg_type_typname_nsp_index" ... (typname, typnamespace)=(kb_documents, 2200)`.
  **마이그레이션은 재기동에 멱등이지만 동시 최초 적용에 안전하지 않다.** 이미 적용된 DB 에서는 둘 다 산다.

**원장은 안 지워졌다** — 같은 시행에서 `events` 1→1, `get_event` 200, `event_stats` 1, 검색 1건이었다.
색인은 재생성 가능하고 원장은 Git 에 원본이 없는 유일한 데이터다 (D54). 그 둘의 위험이 다르다.

### C 를 버린 실측

부모 디렉터리를 `SILLOK_WORKSPACE` 로 삼으니 ingest 가 `status: "failed"` · `files_seen: 0` 으로 끝났고
`documents` 0 · `chunks` 0 이며 세 경로 모두 404 였다. **기능 상실이지 해소가 아니다.**

### B 가 지키는 것

- 자체 DB·나무·포트로 띄운 스택은 제 나무를 열고, 생산 색인·원장에 아무것도 남기지 않는다
- 분리 스택 둘을 **동시에** 기동해도 `UniqueViolation` 이 나지 않는다
- 한 스택이 색인하는 동안 다른 스택은 정상 응답한다 — 아래 참조

### 왜 이것이 성능 문제이기도 한가

**이 소절은 결정이 아니라 그때의 관측이다.** D66 이 고른 값은 복제 단위(스택 전체)이고 그 근거는
위 A·C 의 색인 파괴·검색과 원문의 분열·동시 마이그레이션 실패다. 아래 막힘은 그 값이 아니다.

~~**ingest 가 도는 동안 그 인스턴스의 표면이 전부 막힌다.**~~ 임베딩이 도는 ingest 중에
`GET /v1/status` · `GET /v1/files` · `POST /v1/search/docs` · `GET /v1/stats/events` · `POST /v1/events` ·
`POST /mcp` 여섯이 모두 15초 안에 응답하지 않았고, ingest 가 끝난 뒤 같은 호출은 밀리초로 돌아왔다.
~~**메커니즘은 재지 않았다** — 관측은 여기까지다.~~

~~**색인하는 project 와 막히는 질의의 project 는 서로 달랐다.**~~ 한 인스턴스에 project 둘을 두고
한쪽을 색인하는 동안 **다른 쪽 project 를 물었더니** 그 여섯이 막혔다 — 같은 project 를 물어서가 아니다.

같은 순간 **DB 와 나무가 분리된 다른 스택은 전부 정상 응답했다.** ~~스택을 나누면 그 차단이 넘어가지 않는다.~~

→ **2026-09-13 에 그 메커니즘을 쟀다.** 막은 것은 락이 아니라 **`POST /v1/ingest` 가 `await` 없이
`async def` 라 그 run 동안 이벤트 루프를 잡은 사고**였다. `/mcp` 의 도구는 원래 `def` 라 루프만 비면 답한다.
업무 라우트 아홉을 `def` 로 두니 같은 인스턴스의 다른 표면이 ingest 중에도 평시 속도로 답했다.
**D66 을 개정하지 않는다** — 여러 저장소를 섬기려면 여전히 스택 전체를 복제한다(→ 2026-12-21 D89 가 개정했다). 이 막힘은 그 이유가 아니었다.

### 락은 그대로다

같은 DSN·같은 project 로 **프로세스 둘**이 동시에 ingest 하면 한쪽 200, 다른 쪽 `409 CONFLICT` 다 (D32 그대로).
~~한 인스턴스에 같은 요청 둘을 보내면 뒤엣것이 대기 뒤 200 에 임베딩 0 으로 끝나고 409 는 나오지 않는다 —
그 대기가 락 때문인지 다른 병목인지는 이 관측으로 갈리지 않는다.~~ 다른 project 끼리는 둘 다 200 이다.

→ **2026-09-13: 같은 프로세스 안에서도 한쪽 200, 다른 쪽 409 다.** 루프가 요청을 겹치지 않게 세워
락이 닿을 일이 없었던 것이고, 라우트를 `def` 로 두니 **D32 가 한 프로세스에서 처음으로 도달한다.**

**수는 여기 적지 않는다.** run 번호·바이트·시간은 `search_events` 의 `project=sillok` · `module=api` 와
`module=ingest` 에 있다.

## D67 — Q35 의 답: 로컬 모드의 경계는 루프백 `Host` 다 (2026-09-26 확정)

[open-questions.md](../docs/open-questions.md) K절 Q35 를 닫는다. **단계를 막지 않는다** — 열 단계는 이미 구현됐다.

| ID | 선택 | 결정 내용 | 닫은 질문 |
|---|---|---|---|
| D67 | B | 토큰이 **없으면**(D7 로컬 모드) 앱 미들웨어 하나가 **모든 경로**(없는 경로·`/mcp` 포함)에서 `Host` 가 정확히 하나이고 이름이 `localhost`·`127.0.0.1`·`[::1]`(포트 무관)일 때만, `Origin` 은 있으면 같은 세 이름의 `http`·`https` 일 때만 통과시킨다. 거절은 `VALIDATION` 봉투이고 문구는 고정 `host not allowed` · `origin not allowed` 다. 토큰이 **있으면** 토큰이 경계라 이 게이트를 두지 않는다. SDK 의 리바인딩 보호는 **두 모드 모두 끈다** — 경계는 모드마다 앱에 하나다. 환경변수는 늘리지 않는다 (D16 그대로) | Q35 |

### 왜 — 한쪽 얼굴만 막는 보호는 우회된다

2026-09-26 감사가 원시 소켓으로 쟀다(토큰 없음). `Host: evil.example:8080` 에 `/v1/status` · `/v1/files` ·
`/v1/stats/events` 가 200 이었고 `POST /v1/events` 는 원장에 행을 남겼다. 같은 요청에 `/mcp` 는 SDK 가 막았다 —
낯선 `Host` 에 421, 낯선 `Origin` 에 403 이었다.
D46 이 두 얼굴을 같은 Service 로 묶었으므로 D43 의 보호는 `/v1` 로 우회된다.
단순 요청 CSRF 는 이미 막혀 있었다 — 비JSON 본문은 422 이고 CORS 헤더는 없다.
남은 길은 리바인딩 뒤의 **같은 출처** 하나이고, 그 경계가 `Host` 다.

→ **2026-09-27**: 위의 422 중 **Content-Type 이 없는 본문**은 FastAPI 0.132 의 기본값(`strict_content_type`)에만
기대고 있었다. `pyproject` 의 하한 0.115 는 그 기본값이 없는 판을 허용하고, 그 성질을 잠근 검사도 없었다 (감사 F105).
이제 앱이 직접 본다 — `/v1` 의 POST 는 Content-Type 헤더가 **정확히 하나**이고 그 미디어 타입이 `application/json`
이어야 한다(`charset` 같은 매개변수는 된다). 아니면 — 없거나, 여럿이거나, 다른 타입이면 — 게이트 **다음에**
`content type must be application/json` 으로 거절한다. 문구는 고정이다.
대상은 라우터가 `/v1` POST 로 **맞추는** 요청이다 — 경로 매개변수가 든 라우트와 root_path 아래의 요청도 들고,
없는 경로는 여전히 404 다. `/mcp` 는 보지 않는다 — SDK 의 전송 계층이 본다(봉투가 아니다. 세대별 모양은 D73).

**브라우저 경계이지 네트워크 경계가 아니다.** 모든 인터페이스에 연 포트로 `Host: 127.0.0.1` 을 붙이는
비브라우저 클라이언트는 통과한다. 외부에 열 때의 경계는 여전히 토큰이다 (D7).
→ **2026-12-10** (D77): `Origin` 이 없는 요청은 `Sec-Fetch-Site: cross-site` 면 거절한다 — 브라우저의 단순 GET 이
있는 것과 없는 것을 200·404 로 가르던 길이다. 응답마다 `nosniff`·`Cross-Origin-Resource-Policy: same-origin` 을 단다.

### 코드는 `VALIDATION` 이다

D21 은 표에 없는 4xx 를 `VALIDATION` 으로 접고 코드를 늘리는 것을 계약 변경으로 적었다.
`UNAUTHORIZED` 는 D7 게이트 전용이고 로컬 모드에는 베어러가 없다. `NOT_FOUND` 는 있는 라우트를 없는 것처럼 보이게 한다.
D21 이 인증을 `VALIDATION` 으로 접지 않은 이유(모델이 인자를 고쳐 재시도한다)는 여기에 걸리지 않는다 —
이 거절은 도구 인자와 무관하고, stdio 에는 `Host` 가 없으며, 문구가 본문 검증과 갈린다.

### 토큰이 있으면 `Host` 를 보지 않는다

`Authorization` 은 쿠키가 아니라 브라우저가 스스로 붙이지 않는다. 리바인딩된 페이지는 토큰을 넘지 못한다.
그래서 노출 모드에서는 `Host`·`Origin` 을 보지 않고 **SDK 보호도 끈다** — 루프백 목록을 남기면
진짜 호스트 이름 뒤의 `/mcp` 가 맞는 토큰에도 421 이었다(같은 감사의 실측).
**로컬 모드에서도 끈다.** SDK 의 루프백 목록은 게이트보다 좁다 — 포트가 붙은 이름만, `http` `Origin` 만 받는다.
켜 두면 게이트가 통과시킨 `Host: localhost` · `Origin: https://127.0.0.1` 을 `/mcp` 만 평문 421·403 으로 거절해,
두 얼굴이 같은 요청에 다르게 답한다는 Q35 의 문제가 방향만 바뀌어 남았다(구현 리뷰 실측).
경계는 모드마다 앱에 하나다 — 로컬은 이 게이트, 노출은 토큰.

### `serve` 는 막지도 경고하지도 않는다

컨테이너의 `api` 는 늘 `0.0.0.0` 에 bind 하고(D16) Compose 가 `127.0.0.1:8080` 에만 게시한다.
프로세스는 게시 주소를 보지 못한다. 거절하면 커밋된 `up` 이 죽고, 경고는 매번 거짓이다.
그 사실은 `docker-compose.yml` 의 주석이 적는다.
→ **2026-12-10** (D79): 호스트에서 `--host` 로 루프백 밖을 **명시**한 실행에는 이 근거가 걸리지 않는다 — 토큰 없이 뜨지 않는다.
`SILLOK_HOST` 의 길은 그대로다.

### D67 선택지

| A | B | C | 버린 이유 |
|---|---|---|---|
| 항상 켜진 허용 목록 + 새 변수 `SILLOK_ALLOWED_HOSTS` | **토큰이 없을 때만 루프백 게이트, 있으면 토큰이 경계** | 현상 유지 + 문서 | A 는 D16 을 개정하고, 변수를 비우면 노출 모드의 `/mcp` 421 이 기본값으로 남는다. C 는 리바인딩된 `POST` 가 append-only 원장에 행을 남기는 것을 받아들인다 |

### 구현에서 버린 것

| 안 | 버린 이유 |
|---|---|
| Starlette `TrustedHostMiddleware` | 평문 400 이라 D21 을 깬다 — `HTTPBearer` 를 버린 이유와 같다. `Origin` 도 보지 않는다 |
| 라우트 의존성 | 없는 경로가 빠진다 — `BearerGate` 가 미들웨어인 이유와 같다 |
| TCP 피어가 루프백인지 검사 | 게시 포트로 온 연결의 피어는 브리지 주소다. 헬스체크만 살리고 실제 클라이언트를 죽인다 |
| CORS 허용 출처 | 리바인딩 뒤에는 같은 출처라 CORS 가 걸리지 않는다. 허용 헤더는 읽기를 넓힐 뿐이다 |
| 노출 모드에서도 루프백 `Origin` | 진짜 호스트의 클라이언트를 거절하고, 허용 목록 변수가 다시 필요해진다 |
| 로컬 모드에서 SDK 보호를 뒷문으로 남김 | SDK 목록이 게이트보다 좁아 게이트가 통과시킨 요청을 `/mcp` 만 평문 421·403 으로 거절한다 |

### D67 이 닫지 않는 것

- **노출 모드의 경계는 토큰 하나다.** 리버스 프록시 뒤의 이름을 따로 허용할 변수는 두지 않았다
- **Compose 네트워크 안에서 `api` 라는 이름으로 부르는 호출자는 토큰 없이는 거절된다.** 커밋된 구성에 그런 호출자는 없다
- **실제 브라우저로 끝까지 가는 리바인딩은 재지 않았다.** 게이트는 요청 헤더로 판정하고, 검사는 그 헤더를 넣어 잰다

## D68 — Q36 의 답: 클라이언트 값은 500 이 되지 않고, 모델이 읽는 필드·질의·본문에 천장이 있다 (2026-09-26 확정)

[open-questions.md](../docs/open-questions.md) L절 Q36 을 닫는다. **단계를 막지 않는다** — 열 단계는 이미 구현됐다.

| ID | 선택 | 결정 내용 | 닫은 질문 |
|---|---|---|---|
| D68 | A | D25·D58 의 부류를 나머지 자리까지 닫는다. ① `kind`·`result` 는 타입부터 본다 — 문자열이 아니면 값이 틀렸을 때와 같은 `must be one of`. ② `payload` 의 NaN·Infinity 는 `payload must not contain NaN or Infinity`. ③ 천장: `root_cause`·`resolution` 2000자, `module`·`created_by`·`related_doc_path` 200자 — `<field> longer than N`. ④ 검색 `query` 는 **벗긴** 길이 2000자 — `query longer than 2000`, 빈 질의 규칙이 먼저다. ⑤ 요청 본문은 모든 HTTP 경로(`/mcp` 포함)에서 4194304바이트 — `body larger than 4194304 bytes`, 코드는 `VALIDATION`. ⑥ `project` 의 공백은 `str.isspace()` 전부다. ⑦ `title`·`summary` 가 공백뿐이면 누락이다(`missing required field`) — 저장은 받은 그대로 | Q36 |

### 왜 — 감사가 잰 구멍

2026-09-26 감사가 살아 있는 스택에서 쟀고 적대 검증이 다시 쟀다.

- `kind` 에 배열을 넣으면 TypeError 로 500 이었다 (`severity`·`source` 는 이미 422 였다)
- `payload` 의 NaN·Infinity·`1e999` 는 파이썬 `json` 이 받아 도로 내보냈고 `jsonb` 가 거절했다 → 500
- 약 2.7KB 넘는 `module` 은 btree 인덱스 행 한도에서, 약 1MB 넘는 `root_cause` 는 tsvector 한도에서 500 이었다
- 천장 없는 필드 탓에 `get_event` 한 번이 120,383자, `event_stats` 가 70,209자였다 —
  D58 이 `summary`·`payload` 에 천장을 둔 **바로 그 이유**가 나머지 필드에 걸리지 않았다
- `search_events` 는 약 2만 낱말에서 `StatementTooComplex` 로 500 이었고, 통과한 긴 질의는 `kb_query_logs` 에 영구히 남았다
- `/v1` 은 100 MiB 본문을 통째로 받았다(메모리 +111 MiB). `/mcp` 는 SDK 가 4 MiB 에서 평문 413 이었다
- `project` 가 가운데에서 거절하는 공백이 넷뿐이라, 전각 공백 U+3000 이 든 라벨이 겉보기에 같은 다른 project 가 됐다
- 공백뿐인 `summary` 가 저장됐다. SKILL 은 빈 `summary` 를 거절한다고 적는다

### 수는 새로 만들지 않는다

천장은 이미 있는 수다 — 서술은 `summary` 의 2000, 짧은 라벨은 `title` 의 200, 본문은 SDK 가 `/mcp` 에 두는 4 MiB.
**넘어진 지점을 상수로 베끼지 않는다** (btree 약 2704바이트, 약 2만 낱말). Postgres 에 붙은 수이고,
그 앞에서 다른 실패(질의 임베딩)가 먼저 난다. D65 가 거리 상수를 발명하지 않은 것과 같은 이유다.
`related_doc_path` 는 D36 의 경로 규칙으로 검증하지 않는다 — 열지 않는 포인터이고, 허용 목록을 이벤트 칸에 다시 구현하게 된다.

### 본문 상한은 모든 경로의 가장 바깥이다

`/v1` 만 막으면 `/mcp` 가 평문 413 으로 갈린다 — D67 이 닫은 그 모양이다.
앱 층을 SDK 와 **같은 수·같은 비교(`>`)**로 두면 SDK 의 413 에는 닿지 않는다.
순수 ASGI 층이고 **두 게이트보다 바깥이다** — 모든 경로가 게이트 판정과 무관하게 같은 문턱을 먼저 본다.
그래서 토큰 모드에서 인증 없는 큰 본문도 401 이 아니라 422 다. 미들웨어에서 올린 예외는 핸들러 밖이라 500 이 되므로
봉투를 직접 보낸다. `Content-Length` 를 믿지 않고 바이트를 센다 — 청크 전송에는 그 헤더가 없다.
SDK 에도 같은 수를 명시해 넘긴다 — SDK 기본값이 바뀌는 날 `/mcp` 만 갈리지 않게.
stdio 에는 이 층이 없다. ②–④·⑥·⑦ 은 Service 에 있으므로 두 얼굴에 같다. ① 은 HTTP 만이다 —
MCP 에서는 배열 `kind` 를 SDK 가 먼저 거절한다 (D42 1항).

### D68 선택지

| A | B | C | 버린 이유 |
|---|---|---|---|
| **이미 있는 수로 서비스·앱 층에서 거절** | 넘어진 지점(btree·2만 낱말·SDK 413)을 그대로 둔다 | DDL 제약(`CHECK`·`varchar(n)`)으로 막는다 | B 는 클라이언트 입력을 500 으로 보고하는 D25 의 부류를 남기고, 모델이 읽는 응답에 천장이 없다. C 는 제약 위반이 `INTERNAL` 로 새고 값 변경이 마이그레이션이 된다 (D25) |

### 구현에서 버린 것

| 안 | 버린 이유 |
|---|---|
| `kind`·`result` 를 `_enum` 으로 | 비문자열이 `must be a string` 이 된다. 해시되는 비문자열은 이미 `must be one of` 였다 |
| 새 코드나 413 | D21 표에 없다. 표 밖 4xx 는 `VALIDATION` 이고, 코드를 늘리는 것은 계약 변경이다 |
| 질의의 원문 길이를 잰다 | 공백 2001개가 `query longer` 가 되어 두 도구의 빈 질의 봉투가 바뀐다 (D33 §6·D34 §3) |
| 긴 질의를 잘라 기록한다 | D33 은 범위 밖 `top_k` 를 조용히 12 로 접지 않는다. D50 은 `VALIDATION` 을 남기지 않는다 |
| 모든 텍스트 필드에서 공백을 거절 | D25 의 정규화는 `project` 만이다. 2026-09-03 에 `module` 트리밍을 버그로 되돌렸다 |
| 공백뿐인 제목에 새 문구 `must not be blank` | D10 이 이미 `missing required field` 로 부르는 사실을 두 문구로 만든다 |
| 기존 긴 행을 고친다 | D58 은 소급하지 않았고 D59 는 수정 경로를 두지 않는다 |

### D68 이 닫지 않는 것

- **이미 저장된 긴 행은 그대로다.** `get_event` 가 옛 행에서 천장보다 긴 필드를 돌려줄 수 있다 (D59)
- **검색 필터 문자열(`module` 등)에는 천장이 없다.** 본문으로 오는 필터는 `kb_query_logs.filters` 에 들어가고
  본문 상한이 그 크기를 묶는다. `event_stats` 의 `module` 은 질의 인자라 URL 길이 한도에만 묶인다 — 원장에는 남지 않는다 (D48)
- **`save_doc` 응답에는 천장이 없다.** `diff` 가 색인 문서 전문을 삭제 줄로 돌려줄 수 있다 — `get_file` 의 창과 비대칭이다
  (D38 그대로. 2026-09-26 리뷰 실측: ADR 에 `body: "x"` 를 제안하니 응답이 160,974바이트였다)
- **`project` 의 폭 없는 문자(Cf)는 거절하지 않는다.** 공백은 닫았지만 겉보기에 같은 라벨은 여전히 만들 수 있다
- **MCP 에서 배열 `kind` 는 여전히 SDK 의 봉투 아닌 타입 오류다** (D42 1항). D68 이 닫은 것은 HTTP 의 500 이다

→ **2026-12-18** (전체 감사): 받은 값을 되읊는 `VALIDATION` 문구 — 시각 셋(`is not ISO-8601` · `needs a UTC offset` ·
`outside the representable range`)과 ingest 의 `workspace`(`is a different tree`) — 가 그 값을 천장 없이 실었다.
본문 상한 가까이 보낸 값이 그대로 응답이 되고, 시각 셋은 MCP 도구도 지나므로 모델 문맥으로 들어간다(ingest 는 MCP 에 없다 — D64)
(실측: 백만 자 시각 값에 응답 약 1MB).
이제 D69 가 키 이름에 정한 규칙을 따른다 — 비지 않고 200자 이하이며 NUL·짝 없는 서로게이트가 없을 때만 값을 `repr` 로 싣고,
아니면 값 없이 문구만 낸다. 자르지 않는 까닭도 D69 와 같다

## D69 — Q37 의 답: 모르는 키는 거절하고, 필터·기간·질의는 한 가지 뜻이다 (2026-09-26 확정)

[open-questions.md](../docs/open-questions.md) M절 Q37 을 닫는다. **단계를 막지 않는다** — 열 단계는 이미 구현됐다.

| ID | 선택 | 결정 내용 | 닫은 질문 |
|---|---|---|---|
| D69 | A | ① **모르는 키는 `VALIDATION`** 이다 — 업무 라우트 아홉(POST 본문, 모든 질의 인자)과 도구 여덟 모두. POST 는 질의 인자를 받지 않으므로 키가 하나라도 있으면 모르는 키다. 되풀이된 질의 인자는 `duplicate field: <이름>` 이다. 문구는 코드점 순 첫 키 하나 `unknown field: <이름>` 이고, 이름으로 실을 수 없는 키(비었거나 200자 초과·NUL·짝 없는 서로게이트)는 고정 `unknown field` 다. 값은 싣지 않는다. ② 닫힌 집합인 필터(`search_events` 의 `kind`, `search_docs` 의 `doc_type`·`status`)는 **벗긴 뒤** 집합 밖이면 `<field> must be one of [...]`. ③ 문자열 필터는 벗기고 비면 거르지 않는다 — 검색과 `event_stats` 의 `module` 모두. 저장은 받은 그대로다. ④ 기간은 `[since, until)` 이고 `since >= until` 은 `since is not before until`. ⑤ `search_events` 는 `websearch_to_tsquery` 를 유지하고, 빈 tsvector 에도 참인 질의는 0건이다(원장에는 남는다). ⑥ `repeat_causes` 의 동순은 `COLLATE "C"` | Q37 |

### 왜 — 감사가 잰 것

2026-09-26 감사가 쟀고 같은 날 다시 쟀다.

- **두 얼굴 모두 모르는 키를 조용히 버렸다.** `save_event` 의 `root_casue` 는 원인 없이 저장됐다 — append-only 라
  되살릴 원본이 없고(D24·D59) `repeat_causes` 가 그 반복을 영영 세지 못한다. 검색의 `kindd` 는 필터 없는 결과였다.
  MCP 는 SDK 가 선언 밖 인자를 Service 전에 떨어뜨렸고, GET 은 FastAPI 가 선언 밖 질의 인자를 함수에 넣지 않았다
- **`kind="error"` 가 200 빈 결과로 끝나 `zero_hit_queries` 에 0건으로 쌓였다** — D33·D65 가 지정한 신호를 오타가 부풀린다.
  쓰기(ingest)는 같은 집합을 이미 거절한다
  → **2026-12-23 D98 ⑤**: ingest 는 더 거절하지 않는다. 필터의 집합은 그대로다
- **같은 `module` 이 검색에서는 벗겨지고 `event_stats` 에서는 원문 비교였다**(`''` → 0행).
  네 곳이 트리밍 규칙을 D33 §1 에서 인용했지만 그 절에는 그 문장이 없었다
- **`-없는낱말` 이 필터 집합 전체(원장 52건 중 52건)를 순위처럼 돌려줬다** — D33 이 문서에서 websearch 를 버린 그 고장이다
- **`repeat_causes` 는 DB 로케일 순이었다.** `LIMIT 12` 가 자르는 대상이 로케일에 따라 갈린다 (D58 이 `by_module` 에서 막은 것)

### 두 얼굴이 같은 봉투다

HTTP POST 의 본문은 Service 가(`ingest` 는 라우트가 — 그 Service 인자는 dict 가 아니다), 질의 인자는 라우트가 본다 —
키와 **되풀이**를 함께 본다. FastAPI 는 스칼라 인자에 마지막 값만 넘기므로 `module=authx&module=` 이 필터 없는 집계였다.
마지막 값이 이기는 것은 결정이 아니었다 — 프레임워크 기본값을 검사로 잠가 둔 것이었고(open-questions G절 주석) D69 가 뒤집는다.
**GET 의 `project`·`path` 를 서명에서 필수로 두지 않는다** — 두면 FastAPI 의 누락 판정이 이 검사보다 먼저 돌아
`?projct=` 가 `query.project: Field required` 가 되고 MCP 와 봉투가 갈린다(구현 리뷰 실측). 필수는 Service 가 본다 — D42 가
MCP 에 둔 이유와 같고, 그 결과 인자를 빠뜨린 호출의 문구도 두 얼굴이 같아졌다. MCP 는 서버가 `call_tool` 에서 선언된 인자 이름
(공개 `list_tools` 의 입력 스키마)과 대조한다. 셋 다 **같은 `reject_unknown`** 으로 거절한다.
SDK 의 `extra='forbid'` 는 쓰지 않는다 — 그 실패는 봉투가 아니라서 D44·D46 이 갈린다.
누락보다 먼저 본다 — `root_casue` 는 "원인을 비웠다" 가 아니라 "철자를 틀렸다" 이다.

### D69 선택지

| A | B | C | 버린 이유 |
|---|---|---|---|
| **모르는 키·틀린 필터 값·빈 창을 거절하고 필터·질의의 뜻을 하나로** | 지금처럼 버리고 0건으로 둔다 | MCP 는 SDK `extra='forbid'`, HTTP 는 Service 가 거절 | B 는 `save_event` 오타가 되돌릴 수 없는 행을 남기고 `zero_hit_queries` 가 오타를 센다. C 는 MCP 쪽이 봉투 아닌 오류라 D44·D46 이 갈린다 |

### 구현에서 버린 것

| 안 | 버린 이유 |
|---|---|
| 모르는 키 이름을 잘라 싣는다 | D68 이 긴 질의를 잘라 기록하는 안을 버린 그 이유다 |
| `numnode = 0` 으로 부정만 있는 질의를 가른다 | `!'낱말'` 의 노드 수는 0 이 아니다 |
| 이벤트도 `plainto_tsquery` 로 바꾼다 | `-에러코드`·`OR`·구문의 뜻이 바뀐다. D34 가 websearch 를 고른 이유가 식별자다 |
| `since > until` 만 거절한다 | `[t, t)` 가 0건으로 원장에 남는다 |
| 통계 `module` 은 원문 비교로 둔다 | 같은 이름의 필터가 도구마다 뜻이 다르다 |
| 받은 12행을 파이썬에서 다시 정렬한다 | 자를 때 이미 다른 12개다 |

### D69 가 닫지 않는 것

- **공백째 저장한 `module` 은 검색·통계 필터 어느 쪽으로도 찾지 못한다.** 저장은 받은 그대로이기 때문이다 (D25).
  필터 없는 `by_module` 에는 그 키가 그대로 있다
- **`event_stats?module=` 로 빈 문자열 버킷만 집을 수 없다.** 빈 값은 필터가 아니다
- **MCP 의 모르는 인자 검사는 선언된 이름과 비교한다.** 도구 서명이 바뀌면 검사도 함께 바뀐다. Service 의 키 목록과 도구 서명이
  같다는 것은 검사가 묶는다
- **JSON 본문·`arguments` 의 중복 키는 마지막 값이다** — 두 얼굴이 같고(파서의 일), 막으려면 두 파서 앞에 층이 필요하다
- **MCP `params` 최상위의 필드는 보지 않는다.** MCP 프로토콜의 것이고 계속 늘어난다 — 거절하면 앞으로의 호환이 깨진다
- **GET 의 JSON 본문은 보지 않는다.** 서버 한도를 넘는 긴 URL 은 앱 전에 uvicorn 이 평문 400 으로 거절한다
- **GET 의 `offset`·경로의 `event_id` 는 형이 틀리면 FastAPI 가 먼저 거절한다** — 모르는 키와 겹치면 형 오류가 먼저다 (D42 의 형 예외)

## D70 — Q38 의 답: ingest 는 `get_file` 과 같은 걸음으로 읽고, 정규 파일이 아닌 것과 담을 수 없는 이름을 조용히 넘기지 않는다 (2026-09-26 확정)

[open-questions.md](../docs/open-questions.md) N절 Q38 을 닫는다. **단계를 막지 않는다** — 열 단계는 이미 구현됐다.

| ID | 선택 | 결정 내용 | 닫은 질문 |
|---|---|---|---|
| D70 | A | ① `skipped[].reason` 에 셋째 값 **`not-regular`** — D9 경로 안에서 이름이 `.md` 로 끝나는데 정규 파일도 디렉터리도 아닌 것(FIFO·소켓·장치)이다. 열지 않고, 삭제 후보가 아니다. `.md` 가 아니면 그대로 `not-md` 다. ② 이름이 유니코드로 담기지 않으면(비-UTF-8 바이트, 짝 없는 서로게이트) 문서로 받을 **정규 파일 `.md`** 는 **run 이 실패한다**(경로는 표시형). 링크·`not-regular`·`not-md` 는 표시형 경로로 `skipped[]` 에 싣고, **표시형은 삭제 판정의 키가 아니다.** ③ ingest 는 **D36 의 걸음으로 읽는다** — 성분마다 `O_NOFOLLOW`, 서술자에서 `S_ISREG` 와 `mtime`. 그 플래그가 없는 플랫폼에서는 스캔 전에 run 이 `failed` 로 끝난다 (→ 2026-12-21 D88 이 ③ 을 개정한다 — 걸음 대신 커밋 트리를 읽는다. ① 의 `not-regular` 는 생기지 않고 ② 는 그대로다) | Q38 |

### 왜 — 감사가 잰 것

2026-09-26 감사가 쟀고 같은 날 다시 쟀다.

- **`docs/x.md` 라는 FIFO 하나가 ingest 를 영영 멈췄다.** 스캔은 링크만 걸렀고 `read_bytes()` 가 쓰는 쪽을 기다렸다 —
  그동안 그 project 의 advisory 락을 쥐고 있어 다음 run 은 모두 `CONFLICT` 였다. `get_file` 의 마지막 `open` 도 같은 자리에서 멈췄다
- **호스트(Windows) Python 에서 정션은 링크가 아니다** — `is_symlink()` 가 거짓, `is_dir()` 이 참이라 스캔이 내려가
  workspace 밖의 `.md` 를 색인했다. 같은 정션이 컨테이너의 바인드 마운트에서는 링크로 보여 건너뛰었고, 게이트(Node)도 링크로 본다
- **스캔은 `lstat` 으로 링크를 거르고 읽기는 경로를 다시 따라갔다.** 그 사이에 파일이나 **중간 디렉터리**가 링크로 바뀌면
  workspace 밖이 색인되고 검색으로 나간다 — D36 이 `get_file` 에서 닫은 부류가 쓰는 쪽에 열려 있었다
- **이름 하나가 run 전체를 사유 없이 죽였다.** 정렬 키 `path.encode("utf-8")` 가 비-UTF-8 이름에서 터졌고,
  `docs/` 아래의 이미지 하나로도 매 run 이 `failed` 였다. 사유에는 경로가 없었다

### ① `not-regular`

FIFO·소켓·장치는 **받아들인 내용이 아니다** — 링크와 같은 부류이고, D30 §1 이 그 부류를 이미 건너뛴다.
실패로 두지 않는다: 그 하나 때문에 뒤의 파일과 삭제가 전부 멈춘다. NUL·디코드 실패(D30 §2)가 run 을 멈추는 것은
그 바이트를 문서로 **받아서** 담을 수 없기 때문이고, 여기는 받지 않는다.
`not-md` 로 부르지 않는다 — 확장자 판정은 게이트와 글자까지 같아야 한다(D30 §1). `symlink` 도 거짓이다.
판정은 `lstat` 이고 열지 않는다. 게이트도 같은 사유로 출력한다 — 예전에는 게이트가 그 FIFO 를 읽다 멈췄다.

### ② 담을 수 없는 이름

`path` 는 문서 정체성이고 `text` 컬럼과 JSON 이 담아야 한다. 담을 수 없는 이름의 `.md` 를 건너뛰면 옛 청크가 `ok` 인 채
남는다 — NUL 을 skip 으로 두지 않은 이유(D30 §2)와 같다. 그래서 실패다. 첫 실패는 아래 정렬 순서로 정해진다 —
스캔은 표시만 하고 실패는 **그 파일의 순서에서** 난다. 앞 순서의 파일은 색인되고, 앞 순서의 NUL·디코드 실패가 먼저다.
처음 구현은 스캔에서 터뜨려 이 순서를 어겼다 (2026-09-26 리뷰 실측).
문서로 받지 않는 것(`.md` 가 아닌 것, 링크, FIFO 같은 것)은 이름을 담을 일이 없으므로 run 을 멈출 이유가 없다.
표시형(`\udcff` 같은 이스케이프, D32)으로 보인다.
**표시형은 삭제 키가 아니다** — 이름이 글자 그대로 `\udcff.md` 인 진짜 파일의 행이 있을 수 있고, 키로 쓰면 그 행이 살아남는다.
정렬은 이름의 파일시스템 바이트다 — UTF-8 로 담기는 이름에서는 D30 §1 의 순서와 같다.

### ③ 읽는 걸음

> → **2026-12-21** D88 이 이 걸음을 걷어냈다 — ingest 는 커밋 트리의 blob 을 읽고 세 OS 에서 돈다. 아래는 그 전의 근거다.

D36 의 다섯 단계를 그대로 탄다. `source_mtime` 도 그 서술자의 `fstat` 이다 — 경로를 다시 `stat` 하면 TOCTOU 가 돌아온다.
스캔이 받아들인 파일이 읽을 때 걸음을 통과하지 못하면(링크로 바뀌었다, 사라졌다) **run 이 실패한다**(경로 포함) —
못 읽은 것과 사라진 것을 구분할 수 없으므로 삭제하지 않는다 (D32).
플래그 없는 플랫폼에서는 **스캔 전에** 실패한다 — D36 의 `방어 없이 읽지 않는다` 를 ingest 에도 적용한다.
run 행이 생긴 뒤라서 D32 의 한 길(`failed` · 정상 반환 · CLI 가 사유를 싣는다)을 탄다.
그래서 **호스트(Windows) ingest 는 돌지 않는다.** 운영 경로는 처음부터 `docker compose exec api sillok ingest` 였다.
정션을 링크로 보는 분기를 스캔에 더하지 않는다 — 호스트 ingest 가 되는 것처럼 보이게 만들 뿐 그 분기를 검사할 자리가 없다.

### D70 선택지

| 자리 | A | B | C | 버린 이유 |
|---|---|---|---|---|
| FIFO·소켓·장치 | **`not-regular` 로 건너뛴다** | run 을 실패로 | `not-md` 로 건너뛴다 | B 는 파일 하나가 나머지 색인과 삭제를 멈춘다. C 는 확장자 판정을 거짓으로 만든다 |
| 담을 수 없는 이름 | **정규 파일 `.md` 는 실패, 나머지는 표시형 skip** | 모두 실패 | 모두 skip | B 는 `docs/` 의 이미지 하나가 매 run 을 멈춘다. C 는 문서 하나를 조용히 빼고 옛 청크를 남긴다 |
| 읽는 걸음 | **D36 의 걸음, 플래그가 없으면 실패** | 호스트는 경로로 열고 `lstat` 신원을 대조 | 정션만 링크로 본다 | B 는 D36 이 없애려고 쓴 TOCTOU 다. C 는 경로를 다시 따라가는 읽기를 그대로 둔다 |

### D70 이 닫지 않는 것

- **workspace 안의 마운트 지점은 진짜 디렉터리다.** 스캔도 걸음도 들어간다. 만들려면 권한이 필요하고, `st_dev` 를 대조하지 않는다
- **`O_NONBLOCK` 은 블록 장치의 `open` 을 막지 못한다.** 장치 노드를 만들려면 권한이 필요하다
- **하드 링크는 따로 보지 않는다.** `docs/` 에 쓸 수 있는 사람은 그 내용을 이미 넣을 수 있다
- **대소문자를 접는 마운트에서는 두 행이 한 파일일 수 있다.** 접으면 게이트와 갈라진다 (D30 §1)
- **표시형은 진단이다.** 백슬래시가 든 진짜 이름과 표시형이 같은 글자일 수 있다 — 그래서 키로 쓰지 않는다
- **스캔은 디렉터리를 경로로 나열한다.** 나열과 진입 사이에 디렉터리가 링크로 바뀌면 밖의 항목이 그 디렉터리의
  이름으로 잡힌다. 밖에 `.md` 가 있으면 ③ 의 걸음이 그것을 열지 못해 run 이 실패하고 아무것도 지우지 않는다.
  없으면 밖의 **이름**만 `skipped[]` 에 실리고 run 이 `ok` 로 끝나 그 아래 옛 행이 지워진다. 어느 쪽이든 내용은 새지 않는다.
  `docs/` 에 쓸 수 있고 경합을 이겨야 한다 — 그 사람은 이미 그 문서를 지울 수 있다. 서술자로 내려가면 닫히지만
  열린 서술자가 깊이만큼 쌓인다 (2026-09-26 리뷰 실측)
- **게이트는 담을 수 없는 이름에서 멈춘다.** Node 가 이름을 U+FFFD 로 바꿔 돌려주므로 그 경로를 열지 못해
  `ENOENT` 로 죽는다. ingest 는 `not-md` 로 건너뛴다. 조용하지 않은 실패라 두고, 이 결정 전부터 그랬다
- **하네스의 FIFO 케이스(73·74)는 FIFO 를 만들 수 있는 플랫폼에서만 돈다.** 호스트(Windows)에서는 SKIP 이다.
  → **D74 (2026-12-08)**: CI(ubuntu)가 PR 마다 돌리고, 거기서는 SKIP 이 실패다

## D71 — Q39 의 답: 유도 규칙이 바뀌면 본문이 같은 문서도 다시 만든다 — 규칙 판을 행에 둔다 (2026-09-26 확정)

[open-questions.md](../docs/open-questions.md) O절 Q39 를 닫는다. **단계를 막지 않는다** — 열 단계는 이미 구현됐다.

| ID | 선택 | 결정 내용 | 닫은 질문 |
|---|---|---|---|
| D71 | B | ① `kb_documents.rules_version int NOT NULL DEFAULT 0`(마이그레이션 `006`, `ADD COLUMN IF NOT EXISTS`, `UPDATE` 없음)과 ingest 의 상수 `RULES_VERSION`. ② 해시가 같고 `rules_version >= RULES_VERSION` 이면 쓰지 않는다(D30 §2 그대로 — → 2026-12-21 D88 ④: 행의 커밋이 새 커밋의 조상이 아니면 `commit_sha` · `source_mtime` 만 바꾼다). 해시가 같고 **판만 낡았으면** 메타와 청크를 다시 만들고 판을 올린다 — `content_hash`·`indexed_at`·`source_mtime` 은 그대로이고(→ 2026-12-21 D88 ④ — `source_mtime` 은 `commit_sha` 와 함께 그 run 의 커밋 것으로 바뀐다), `files_changed` 에 세지 않고 `chunks_upserted` 에는 센다. 청크가 새로 들어가므로 벡터는 NULL 이 되고 백필이 채운다(D31). ③ 청크·`heading_path`·메타 유도가 바뀌면 상수를 올린다. **올리지 않고 바꾸면 검사가 운다** — 고정 표본의 유도 결과 digest 를 판에 묶어 둔다 | Q39 |

### 왜 — 감사가 잰 것

2026-09-26 감사 F099 가 쟀다. 제목의 인라인 마크업을 벗기는 함수가 **코드 스팬 안의 `_`·`*` 까지** 지워
`` `event_stats` `` 가 `eventstats` 가 됐다 — 헤딩 26개, 그때 청크 357 중 90 의 `heading_path` 다.
`heading_path` 는 `tsv` 와 임베딩 입력의 일부라(D31 · data-model) 식별자로 찾는 검색이 빗나간다.

규칙을 고쳐도 **본문이 같아 해시가 같다.** D30 §2 가 "해시가 같으면 쓰지 않는다" 이므로 낡은 `heading_path` 는
영영 남는다. 규칙이 바뀐 날을 사람이 기억해 행을 지우는 길은 D31 이 벡터에서 버린 그 모양이다.

### 판을 무엇에 묶는가

`content_hash` 에 섞지 않는다 — 본문만의 함수이고(D30 §2) `save_doc` 의 `base_hash` 다(D40).
판을 올리는 날 모든 제안이 충돌한다. 그래서 **행에 따로 둔다.**
마이그레이션은 `ADD COLUMN IF NOT EXISTS … DEFAULT 0` 하나다. 러너는 매 기동 모든 `.sql` 을 다시 돌리므로(D17)
`UPDATE … SET rules_version = 0` 을 두면 `serve` 마다 판이 되돌아가 매번 전량 재색인한다.

판만 낡은 행을 다시 만들 때 **`indexed_at`·`source_mtime` 을 건드리지 않는다** (→ 2026-12-21 D88 ④ — `commit_sha` 와 `source_mtime` 은 짝으로 그 run 의 커밋과 그 시각으로 바뀐다. `indexed_at` 은 그대로다) — "마지막으로 내용이 바뀌어 다시 색인한 시각"
(D30 §2)이고 내용은 바뀌지 않았다. `files_changed` 도 같은 이유로 세지 않는다. 그 run 이 한 일은 `chunks_upserted` 와 run 행에 남는다.

### 올리는 것을 잊지 않게

검사 하나가 고정 표본(코드 스팬·강조·링크·HTML 블록·front matter 가장자리를 담은 작은 마크다운)을
`derive_meta`·`chunk` 에 넣고, 결과의 SHA-256 을 **지금 판에 적힌 값**과 대조한다.
규칙을 바꾸면 digest 가 바뀌어 운다 — 상수를 올리고 새 digest 를 적는 것이 그 변경의 일부다.
상수만 올리고 digest 를 적지 않아도 운다.

### D71 선택지

| A | B | C | D | 버린 이유 |
|---|---|---|---|---|
| 운영자가 행을 지우고 다시 ingest 하는 절차 | **행에 규칙 판** | 매 run 모든 문서를 다시 잘라 저장된 청크와 비교 | 판을 `content_hash` 에 섞는다 | A는 사람이 기억해야 하고(D31 이 버린 모양), 지운 뒤 실패한 run 이 색인을 반쯤 빈 채로 둔다. C는 "해시가 같으면 쓰지 않는다" 를 이유 없이 바꾸고, 청크가 아닌 메타(`title`)는 비교에서 빠진다. D는 `base_hash`(D40)를 깨 판을 올리는 날 모든 `save_doc` 이 충돌한다. `--force` 플래그는 D19·D30 이 CLI 를 두 인자로 닫았고 D31 이 버렸다 |

### D71 이 닫지 않는 것

- **표본이 닿지 않는 규칙 변경은 검사가 못 잡는다.** 규칙을 바꾸는 변경은 그 경우를 표본에 더한다
- **키가 있으면 판을 올릴 때마다 전 문서의 벡터를 한 번 다시 만든다.** 청크가 새로 들어가기 때문이다.
  지금은 키가 없다(D2) — 비용은 0 이다
- **판은 project 마다 따로 따라온다.** 그 project 를 다시 ingest 하기 전까지 옛 판의 청크가 검색에 남는다
- **D71 앞의 코드로 되돌렸다가 다시 올리면 판이 거짓이 된다.** 옛 코드는 본문이 바뀐 문서를 옛 규칙으로 다시 쓰면서
  `rules_version` 을 건드리지 않고, 돌아온 코드는 해시와 판이 맞아 그 행을 건너뛴다 (2026-09-26 리뷰 실측).
  되돌렸던 설치는 다시 올린 뒤 그 project 의 판을 한 번 0 으로 내린다 — 절차는
  [operations.md](../docs/operations.md) 가 갖는다. 006 에 그 `UPDATE` 를 넣지 않는다 — 러너가 매 기동 다시 돈다

## D72 — 라이선스를 Apache-2.0 으로 바꾼다 (2026-11-22 확정)

| ID | 선택 | 결정 내용 | 개정 대상 |
|---|---|---|---|
| D72 | B | 프로젝트 라이선스는 **Apache-2.0** 이다. 저작권 표시는 루트 `NOTICE` 가 갖는다 | D27 의 MIT |

**D27 을 부분 개정한다.** D27 의 두 축 중 라이선스만 뒤집고, README 는 영문이 정본이라는 규칙은 그대로 둔다.
D26 이 D15 의 `비공개` 만 뒤집은 것과 같은 모양이다.

2026-08-31 에 D27 은 Apache-2.0 을 안 B 로 두고 버렸다. 이유는 이 도구에 특허 표면이 없고
MIT 가 더 짧고 널리 읽힌다는 것이었다. 2026-11-22 에 소유자 xzawed 가 그 선택을 뒤집었다.
특허 조항이 새로 필요해져서가 아니다. **자기 저장소 전부를 라이선스 하나로 맞추기 위해서다.**
그 하나가 Apache-2.0 이다.

- 루트 `LICENSE` 는 Apache License 2.0 전문이다. 조항은 고치지 않는다
- 저작권 표시는 루트 `NOTICE` 에 둔다. **그 문자열은 `NOTICE` 에만 적는다** — 다른 문서는 `NOTICE` 를 가리킨다
- 이 프로젝트를 MIT 라고 적던 선언은 README 두 벌의 배지와 라이선스 절이었고, 이제 Apache-2.0 이다.
  `pyproject.toml` 에는 라이선스 자리가 없었다 — D72 가 `license` 를 새로 둔다
- 제3자 코드의 라이선스는 이 결정의 밖이다. 이 저장소에는 벤더된 제3자 라이선스 본문이 없다

### D72 선택지

| A | B | C | 버린 이유 |
|---|---|---|---|
| MIT 를 유지한다 (D27) | **Apache-2.0 하나로 맞춘다** | Apache-2.0 OR MIT | A 는 소유자의 저장소가 라이선스 둘로 남는다. C 는 받는 쪽의 선택을 남기지만, 맞추려는 것이 하나라 그 하나를 흐린다 |

### D72 가 닫지 않는 것

- **README 정본 규칙은 D27 그대로다**
- **D57 은 그대로다.** 라이선스를 바꿨다고 외부 기여를 받는 것이 아니다
- **Apache-2.0 의 특허 부여는 기여자가 가진 권리에 한한다.** 이 결정이 특허를 만들지는 않는다
- **열린 Q 를 만들지 않았다.** 소유자가 고른 값이다. 다음 미해결 번호는 아래 `미기록` 이 적는다

## D73 — Q40 의 답: MCP 의 두 세대를 다 섬기고, 도구 말고는 아무것도 광고하지 않는다 (2026-12-08 확정)

[open-questions.md](../docs/open-questions.md) P절 Q40 을 닫는다. **단계를 막지 않는다** — 열 단계는 이미 구현됐다.

| ID | 선택 | 결정 내용 | 닫은 질문 |
|---|---|---|---|
| D73 | A | ① `/mcp` 와 `sillok mcp` 는 MCP 의 **두 세대**를 다 섬긴다 — `initialize` 핸드셰이크 세대(`2024-11-05`–`2025-11-25`)와, 요청마다 `params._meta` 봉투를 싣는 `2026-07-28`. 세대는 SDK 가 가른다(HTTP 는 `MCP-Protocol-Version` 헤더). 앱은 세대를 고르지도 막지도 않는다. ② D42–D46·D67–D69 의 약속은 **두 세대 모두에서** 성립하고, D46 의 대조는 두 세대로 돈다. ③ 섬기는 요청 메서드는 `tools/list`·`tools/call` 과 프로토콜 자체의 `ping`·`server/discover`(그리고 SDK 러너가 쥔 `initialize`)뿐이다. resources·prompts·`subscriptions/listen` 은 **처리기가 없는 메서드**다 — 답은 `Method not found` 이거나 그보다 먼저 선 SDK 검사의 오류이고 결과·스트림은 없다. 광고는 두 세대·두 전송 모두 `tools` 하나에 `listChanged: false` 다 — capabilities 원본이 그것뿐이다 | Q40 |

→ **2026-12-08** (`mcp 2.3.0`): ③ 끝의 괄호 `핸드셰이크 세대의 initialize 에는 SDK 가 빈 experimental 을 붙인다` 를 지웠다.
2.1.1 은 붙였고 2.3.0 은 뺀다 — HTTP 의 `initialize` 네 판, stdio 의 `initialize`(`2025-11-25`), 두 전송의 `server/discover` 가 모두 위 원본 그대로다(실측).
검사는 빈 값을 걷어 내고 비교했기 때문에 그 변경을 보지 못했다. 이제 원본을 그대로 비교한다. 같은 검사에 2.1.1 을 덧씌우니 `initialize` 다섯이 `{'experimental': {}}` 로 붉어졌다.

### 왜 — 잰 것

2026-12-08 에 잠금 파일의 `mcp 2.1.1` — D42–D46 을 잰 그 판 — 로 쟀다. 감사 F009·F010 이 짚은 자리다.

- 핸드셰이크 세대의 `initialize` 가 네 판 모두 `tools` 말고 `prompts`·`resources` 를 광고했다
- `MCP-Protocol-Version: 2026-07-28` 을 붙이면 같은 `/mcp` 가 SDK 의 다른 길(단발 요청)로 간다.
  그 길의 `server/discover` 는 세 표면 모두 `listChanged: true` 에 `resources.subscribe: true` 를 광고했는데,
  `resources/subscribe` 는 그때도 `Method not found` 였다
- `resources/list`·`resources/templates/list`·`prompts/list` 는 두 세대 모두 빈 목록 200 이었고,
  2026-07-28 의 `prompts/get` 은 `-32603 Internal server error` 였다.
  D42–D46 이 `만들지 않는다` 고 한 표면이 SDK 기본값으로 살아 있었다
- **2026-07-28 의 `subscriptions/listen` 은 끝나지 않는 스트림을 열었다.** 실제 소켓에 맞는 매개변수로 보내니
  `200 text/event-stream` 으로 `toolsListChanged: true` 를 수락한다는 알림을 보내고 연결을 닫지 않았다(curl 의 6초 제한까지).
  서버는 그 변경을 보낼 일이 없다 — D43 의 `서버가 먼저 보낼 것이 없다` 와 정면으로 어긋나는 표면이다
- 2026-07-28 길은 8단계부터 살아 있었지만 계약도 검사도 그 길을 몰랐다 — 검사는 전부 핸드셰이크 세대였다.
  이번에 재 보니 그 길에서도 봉투(D44)·모르는 키 거절(D69)·`INTERNAL` 고정(D21)이 성립했다.
  **성립한 것과 잠긴 것은 다른 주장이다** — 이제 검사가 두 세대로 돈다

### 두 세대를 다 섬긴다

세대를 고르는 것은 클라이언트다. 핸드셰이크를 막으면 지금의 클라이언트 대부분이, 2026-07-28 을 막으면
그 세대로 넘어간 클라이언트가 붙지 못한다. 막으려면 SDK 가 가르는 헤더를 앱이 먼저 읽고, 그 거절이
봉투인지 JSON-RPC 인지를 새로 정해야 한다 — 표면을 줄이려다 계약이 는다.

두 세대의 차이는 전선의 껍데기다. 도구 결과의 `content` 는 같은 봉투 텍스트 하나이고(D44),
2026-07-28 결과에는 SDK 가 `resultType` 과 `_meta` 의 서버 신원을 붙인다. D46 은 이미 JSON-RPC 껍데기를 대조에서 뺐다.
2026-07-28 의 프로토콜 오류는 HTTP 상태를 갖는다 — `Method not found` 는 404, 매개변수·헤더 오류는 400 이다.
본문은 JSON-RPC 이고 D43 대로 봉투 계약 밖이다. 앱의 게이트(D67)와 본문 상한(D68)은 SDK 가 세대를 가르기 전에 선다.

stdio 도 두 세대를 섬기지만 **가르는 단위가 연결이다.** `sillok mcp` 는 같은 서버 객체를 열고(D45),
SDK 의 러너는 연결의 첫 요청으로 세대를 정한다 — 핸드셰이크로 연 파이프의 2026-07-28 요청은 `-32600`,
2026-07-28 로 연 파이프의 `initialize` 는 `-32022` 다(실측). 핸드셰이크 세대는 `initialize` 가 먼저다 —
HTTP 는 무상태라 요청마다 고르지만 stdio 는 연결이 상태를 갖는다.

### 도구 말고는 광고하지 않는다

capabilities 는 클라이언트가 무엇을 부를지 정하는 근거다. 없는 표면을 광고하면 클라이언트는 빈 목록을 받거나
(resources·prompts), 오지 않을 변경 알림을 기다리거나(`listChanged: true`), 없는 메서드를 부른다(`subscribe: true`).
D42–D46 의 `resources·prompts·notifications 를 v1에서 만들지 않는다` 는 **광고하지 않는 데까지** 간다 —
이 부분은 새 규칙이 아니라 그 문장의 제자리 적용이다.

SDK 는 capabilities 를 **등록된 처리기의 유무**로 유도하고, 높은 층(`MCPServer`)은 resources·prompts·`subscriptions/listen`
처리기를 기본으로 단다. resources·prompts 는 끄는 공개 API 가 없다 — `subscriptions/listen` 에는 `mcp 2.3.0` 부터
`MCPServer(subscriptions=False)` 가 있지만 쓰지 않는다 — 셋을 한 길로 다룬다. 그래서 서버를 만든 뒤 **허용 목록 밖의 처리기를 걷어낸다.**
허용 목록이라 SDK 가 기본 처리기를 더해도 따라 들어오지 않는다. SDK 의 비공개 사전을 만지므로
SDK 를 올려 그 자리가 바뀌면 깨질 수 있다 — 광고와 `Method not found` 를 두 세대·두 전송에서 대조하는 검사가 운다.
SDK 가 아는 세대 목록이 이 결정이 이름 붙인 목록과 같은지도 검사가 대조한다. 새 세대는 SDK 가 헤더 하나로
데려오고 우리 코드는 한 줄도 바뀌지 않으므로, 그 세대에서 ②·③ 이 성립하는지 재라는 신호가 거기서 켜진다.

**처리기가 없다는 것과 오류 번호는 다르다.** SDK 는 처리기를 찾기 전에 요청을 검사하고, 거기 걸리면
`Method not found` 대신 그 오류를 낸다. 리뷰 세 판이 차례로 찾았고 전부 실측으로 확인했다 — 목록이 더 길어질 수 있어 개수로 적지 않는다.

- 매개변수 모양 — **그 세대** 명세의 메서드는 처리기가 없어도 모양부터 본다. `resources/read {}` 는 `-32602 Invalid request parameters`
  (그 세대에 없는 메서드는 모양을 보지 않고 `Method not found` 다 — 2026-07-28 의 `resources/subscribe {}` 처럼)
- `requestState` — `resources/read`·`prompts/get`·`tools/call` 에서 틀리면 `-32602 Invalid or expired requestState`
- 2026-07-28 의 헤더·봉투 — 헤더와 본문이 어긋나면 `-32020` 등, 상태는 400
- 전송층 — 2026-07-28 의 `Accept` 협상 실패는 본문 없는 406. `Content-Type` 이 `application/json` 으로 시작하지 않으면(대소문자 무시)
  두 세대 모두 평문 400 이다. 그 앞자리는 지났어도 미디어 타입이 소문자 `application/json` 이 아니면(`application/jsonx`·
  `Application/Json` 등, 매개변수는 된다) 핸드셰이크 세대는 JSON-RPC 본문의 415 로 거절하고 2026-07-28 은 받는다. 앞자리만 보는 SDK 의 검사다 — D67 의 `Host`·`Origin` 게이트는 그 앞에서 두 세대 모두 선다

어느 쪽이든 처리기가 없으니 결과도 스트림도 없다. 이 결정이 잠그는 것은 **처리기가 없다** 이지 오류 번호가 아니다.
앞단 검사는 끄지 않는다. 모양·헤더·전송층 검사는 SDK 의 러너와 전송에 있어 끌 자리가 없다.
`requestState` 검사는 공개지만 잠정(provisional)인 `MCPServer.middleware` 에서 뺄 수 있다 — **빼면 안 된다.**
없는 두 메서드는 `Method not found` 가 되지만, `tools/call` 은 위조한 `requestState` 를 단 채로 도구를 돌린다(재검토 실측).
이 검사는 섬기는 도구를 지킨다. D67 게이트가 라우팅보다 먼저 422 를 내는 것과 같은 모양이다.

`ping` 은 남긴다 — 핸드셰이크 세대의 생존 확인이고 표면이 아니라 프로토콜이다. 2026-07-28 에서는 SDK 가 이미 없앴다.
`server/discover` 는 2026-07-28 에서 `initialize` 가 하던 일을 한다.

### D73 선택지

| A | B | C | 버린 이유 |
|---|---|---|---|
| **두 세대를 다 섬긴다** | 핸드셰이크 세대만 (2026-07-28 헤더를 앱이 거절) | 2026-07-28 만 | B 는 그 세대로 넘어간 클라이언트를 버리고, SDK 가 가르는 헤더를 앱이 먼저 읽어 새 거절 모양을 정해야 한다. C 는 지금의 클라이언트 대부분을 버린다 |

### 구현에서 버린 것

| 안 | 버린 이유 |
|---|---|
| `initialize`·`server/discover` 결과의 capabilities 만 미들웨어로 고친다 | 메서드가 살아 광고와 표면이 다시 갈린다 — `resources/list` 는 계속 답하고 `subscriptions/listen` 은 계속 스트림을 연다 |
| 처리기를 `Method not found` 를 던지는 것으로 바꿔 단다 | capabilities 가 처리기의 **유무**로 유도되어 광고가 그대로 남는다 |
| 낮은 층 `Server` 를 직접 만든다 | 도구 서명에서 스키마를 만드는 일(D42)이 높은 층의 것이라 그것을 다시 짜야 한다 |

### D73 이 닫지 않는 것

- **`GET /mcp` 는 여전히 422 봉투다.** 2026-07-28 의 SDK 길은 POST 아닌 메서드에 405 를 내지만 그 요청은
  앱의 라우터가 먼저 받는다. 그 세대에는 GET 스트림이 없어 클라이언트가 GET 을 보낼 자리도 없다 —
  D42–D46 이 남긴 `실제로 물리면 그때 결정한다` 그대로다
- **2026-07-28 의 캐시 힌트(`cacheScope`·`ttlMs`)는 SDK 기본값 그대로다.** 이 결정은 그 값을 정하지 않는다
- **실제 클라이언트 제품을 끝까지 붙여 본 것은 아니다.** 두 세대 모두 전선의 모양으로 쟀다 —
  HTTP 는 살아 있는 소켓으로, stdio 는 실제 파이프로

## D74 — Q41 의 답: 손과 같은 증거를 CI 가 돌고, 그것이 머지를 막는다 (2026-12-08 확정)

[open-questions.md](../docs/open-questions.md) Q절 Q41 을 닫는다. **단계를 막지 않는다** — 열 단계는 이미 구현됐다.
**D56 의 `CI 를 두지 않는다` 를 개정한다.** D56 의 비밀 문단(검사 17)은 그대로다.
> → **2026-12-22** D91 이 ① 의 `워크플로 하나` 를 둘로 개정했다 — 세 OS 네이티브 작업 `native.yml` 이 더해졌다. 증거는 그대로 `evidence.yml` 하나가 돈다.

| ID | 선택 | 결정 내용 | 닫은 질문 |
|---|---|---|---|
| D74 | A | ① 워크플로 하나(`.github/workflows/evidence.yml`)가 PR 과 main 푸시마다 **손과 같은 명령** `node scripts/evidence.mjs` 하나를 돈다. 단계와 판정은 그 스크립트의 것이고 워크플로는 아무것도 더하거나 삼키지 않는다. ② 러너는 ubuntu 다 — 손(Windows)이 못 돌리는 하네스 케이스가 거기서 돈다. CI 는 `SILLOK_EVIDENCE_STRICT=1` 을 주고, 그때 판정은 단계 출력에 SKIP 줄(하네스가 건너뛴 케이스)이 하나라도 있으면 실패로 본다 — pytest 의 skip 은 SKIP 줄이 아니다. 손에서는 꺼져 있다 — SKIP 은 요약에 실리고 통과다 (F113). ③ 머지를 막는 것은 main 룰셋 `PRIMARY` 의 **필수 상태 검사**다 — GitHub Actions 앱이 낸 `evidence` 만 센다. ④ 저장소 비밀(`secrets.*`)을 쓰지 않는다. 권한은 `contents: read` 하나이고 액션은 커밋 SHA 로 고정한다 | Q41 |

### 왜 — D56 이 버린 이유

D56 은 GitHub Actions 를 버리며 `CI 를 더하면 그 둘이 갈라지고, 갈라진 쪽이 느슨해진다` 고 적었다.
그 걱정은 CI 가 **자기 목록**을 가질 때 참이다 — 워크플로에 명령을 하나씩 나열하면 증거의 단계가 두 벌이 된다.
단계는 `evidence-lib.mjs` 의 `STEPS` 하나에 있고 워크플로는 그것을 부르는 한 줄뿐이라 갈라질 자리가 없다.

**그 한 줄이 정말 한 줄인지는 `evidence.test.mjs` 가 본다** — 워크플로에서 주석·빈 줄을 걷어 낸 본문이 그 검사가 든
기대 본문과 **글자 그대로 같아야** 하고, 워크플로 파일은 작업 트리에도 index 에도 그것 하나여야 한다(→ 2026-12-22 D91 — 그것과 `native.yml` 둘이다). 기대 본문의 엄격 모드 이름은
`evidence-lib.mjs` 의 상수에서 온다. 파서가 줄을 달리 나눌 수 있는 글자(`\r`·NEL·U+2028·U+2029·제어 문자)는
주석 안에 있어도 문제다 — 주석 안의 NEL 뒤에 단계의 키를 숨기면 글자로는 주석이고 YAML 파서에게는 키였다(리뷰 실측).
작업 트리만 보면 모자란다 — GitHub 는 커밋된 blob 을 읽고, `.gitattributes` 는 체크아웃에서 그 둘을 가른다.
`working-tree-encoding` 이 글자를 바꾸고 `ident` 가 NEL 을 지워 같은 꼴을 작업 트리에서 감췄다(리뷰 실측).
그래서 속성을 하나씩 막지 않고 **index 의 blob 에도 같은 검사를 돌린다**. 바이트는 UTF-8 로 엄격히 읽는다.
`evidence.mjs` 는 lib 의 판정에 인자 하나만 넘기고 환경을 만지지 않는다 — 실수로 그렇게 되는 흔한 철자를 본다.
처음에는 금지 목록(`run:` 하나·`continue-on-error`·`if:`·권한·SHA)으로 봤는데, 리뷰가 그 그물을 지나가는 꼴을 여럿 찾았다 —
단계의 `shell`, 단계 env 의 `NODE_OPTIONS`, 증거를 형제 작업으로 옮기기, `working-directory`, 글자 매칭과 YAML 이
갈라지는 따옴표·이스케이프 키(2026-12-08 실측). YAML 이 뜻을 바꾸는 길은 셀 수 없어 본문 전체를 맞춘다.
그 꼴들은 지금 전부 이 검사에 걸리고(실측), 그 가운데 몇은 메타 주입으로 남겼다.

D56 이 실제로 남긴 공백은 갈라짐이 아니라 **강제가 없는 것**이었다 (감사 F116).
검사는 돌리면 실패하지만 돌리지 않고 머지하는 길이 열려 있었다 — main 룰셋은 PR 만 요구했다 (2026-12-08 실측).

### 엄격 모드 — CI 에서는 하네스가 건너뛴 케이스가 실패다

CI 를 리눅스에 두는 이유의 절반은 손이 못 돌리는 케이스다. 하네스의 링크(51)와 FIFO(73·74)는 Windows 에서 늘 SKIP 이었다.
CI 에서도 건너뛰면 그 케이스는 어디서도 돌지 않는다. 그래서 CI 에서는 SKIP 줄 하나가 그 단계를 내린다 — 요약이 SKIP 을 실었어도.
pytest 의 `SKIPPED` 사유 줄은 SKIP 줄이 아니다. 호스트의 DB 검사 skip 은 D16 대로 정상이고,
DB 단계의 skip 이 접속 실패인지는 Q26 판정이 따로 본다.

### 머지를 막는 것

필수 상태 검사는 룰셋에 있고 룰셋은 나무 밖 설정이다. 검사가 그것을 잠글 수 없어 이 절이 적는다.
작업 이름을 바꾸면 그 검사가 오지 않아 **모든 PR 이 막힌다** — 조용하지 않은 실패라 둔다.

### 잰 것 (2026-12-08)

- **CI 의 첫 실행에서 하네스가 SKIP 없이 돌았다.** 손이 늘 건너뛰던 링크·FIFO 케이스가 ubuntu 에서 처음 자동으로 돌았다
- **일부러 붉게 만든 커밋 하나로 두 판정과 머지 차단을 함께 쟀다.** FIFO 케이스 하나를 모든 플랫폼에서 건너뛰게 하고
  DB 단계에 닿지 않는 `DATABASE_URL` 을 주었다. 두 단계 모두 종료 코드 0 이었는데 하네스는 엄격 모드가, DB 단계는
  Q26 판정이 내렸고 작업이 실패했다. 그 PR 의 머지 상태는 `BLOCKED` 였다. 되돌린 커밋의 CI 가 도는 동안에도 `BLOCKED`,
  초록이 되자 같은 룰셋에서 `CLEAN` 이었다
- **컨테이너의 DB 접속 실패 사유는 손의 파이프로도 판정에 닿는다.** 같은 주입을 손(Windows)에서 `evidence.mjs` 와 같은
  실행 선택지로 돌리니 사유 줄이 그대로 실렸고 판정이 내렸다
- 룰셋의 `evidence` 는 그 실행의 check run 이 단 앱(GitHub Actions)으로 고정했고, 룰셋에 우회 주체가 없다 — 룰셋을 읽어 확인했다

### 손의 증거는 그대로다

AGENTS 의 `PR 하나의 증거` 는 바뀌지 않는다 — 손의 출력을 PR 본문에 싣는다.
CI 는 손을 대신하지 않고 플랫폼 하나를 더한다. 같은 명령이라 출력의 모양이 같고, 다른 것은 플랫폼이 가르는 수다.
워크플로는 저장소 비밀(`secrets.*`)을 쓰지 않는다. 증거의 어느 단계도 임베딩 키를 요구하지 않고(D2 — D86 이 그 키 자체를 뺐다),
`.env` 가 없어도 compose 가 기본값으로 뜬다 (D16). 세 액션은 기본값으로 그 실행의 자동 토큰을 받는다 —
고정한 커밋의 액션 정의에서 확인했다. 그 토큰의 권한은 워크플로가 `contents: read` 로 좁힌다 —
CI 로그에는 GitHub 가 늘 더하는 `metadata: read` 와 함께 두 줄이 찍힌다.

### D74 선택지

| A | B | C | 버린 이유 |
|---|---|---|---|
| **CI 가 `evidence.mjs` 를 그대로 돈다** | CI 가 단계 명령을 따로 나열한다 | git 훅(pre-push)으로 손에서 강제한다 | B 는 D56 이 걱정한 그 갈라짐이다 — 단계 목록이 두 벌이 된다. C 는 훅을 까는 것부터 관례이고 건너뛸 수 있으며, 손이 Windows 라 링크·FIFO 케이스는 여전히 돌지 않는다 |

### 엄격 모드에서 버린 것

| 안 | 버린 이유 |
|---|---|
| 플랫폼으로 가른다 — Windows 에서만 SKIP 을 허용한다 | 리눅스라도 git 이 없는 손에서는 git 케이스의 SKIP 이 정당하다. 그 실행의 환경을 아는 쪽은 실행을 띄운 쪽이다 |
| 엄격 모드 없이 CI 요약에 SKIP 을 싣기만 한다 | 손이 못 돌리는 케이스를 돌리려고 둔 CI 에서 그것이 빠져도 초록이다. 초록인 CI 의 로그는 읽히지 않는다 |
| 러너가 늘 켜는 `CI` 환경 변수를 엄격 모드로 읽는다 | 워크플로를 읽어서는 켜졌는지 보이지 않고 검사가 그것을 잠글 수 없다. 이름 붙인 변수는 워크플로에 적히고 검사가 본다 |

### D74 가 닫지 않는 것

- **스모크는 CI 에서 돌지 않는다.** PR 하나의 증거가 아니다 (D53 · AGENTS) — CI 는 손과 같은 것만 돈다
- **PR 머리가 main 을 따라잡았는지는 요구하지 않는다.** 머지된 트리는 main 푸시에서 한 번 더 잰다 —
  거기서 붉으면 이미 머지된 뒤다
- **룰셋은 검사가 잠그지 못한다.** 누가 그 규칙을 지우면 CI 는 돌되 막지 않는다
- **증거 장치를 고치는 PR 은 고친 장치로 자기 검사를 받는다.** 워크플로·`scripts/evidence*.mjs`·`.gitattributes` 가 그렇다 —
  그 PR 의 CI 초록은 그 변경의 증거가 아니다. 워크플로만 고치고 기대 본문을 두면 S4 가 붉지만, 둘을 함께 고치거나
  검사 자체를 고치면 초록이다. 글자 검사는 실수를 잡을 뿐이고 그 PR 의 잠금은 리뷰다 (8b 리뷰 B-2)
- **CI 의 수는 손의 수와 다르다.** 플랫폼이 가르는 skip 이 있다 — 개수는 문서에 적지 않는다 (AGENTS)
- **호스트의 uv 판은 고정하지 않는다.** 손도 고정하지 않는다. 이미지 안의 uv 는 Dockerfile 이 고정한다 (D18)

## D75 — Q42 의 답: `project` 는 제어문자를 받지 않는다 (2026-12-09 확정)

[open-questions.md](../docs/open-questions.md) R절 Q42 를 닫는다. **단계를 막지 않는다** — 열 단계는 이미 구현됐다.

| ID | 선택 | 결정 내용 | 닫은 질문 |
|---|---|---|---|
| D75 | A | `project` 에 유니코드 일반 범주 `Cc`(C0 제어문자·DEL·C1 제어문자) 가 하나라도 있으면 `VALIDATION` `project must not contain control characters` 다. 판정은 D25·D68 ⑥ 다음이다 — 공백인 제어문자(탭·LF·VT·FF·CR·FS–US·NEL)와 NUL 은 이미 `project must not contain whitespace, slash or NUL` 로 걸리고 그 문구는 그대로다. 앞뒤도 같다 — 앞뒤 벗기기는 공백만 벗긴다. `project` 를 받는 모든 자리(저장·필터·`get_event`·`get_file`·`save_doc`·ingest)와 모든 얼굴에 같다 — `normalize_project` 한 자리다 | Q42 |

### 왜 — 재검증이 잰 것

2026-12-09 에 감사의 남은 항목을 다시 쟀다. 죽은 DSN 의 앱에 `t\x01x`·`t\x1bx`·`t\x7fx`·`t\x9fx` 를 보내니
`POST /v1/events` 와 `GET /v1/stats/events` 가 검증을 지나 DB 까지 갔다(그래서 500). 탭과 NUL 은 422 였다.
살아 있는 DB 였다면 그대로 저장됐다 — ESC 는 그 라벨을 찍는 터미널을 움직이고, 나머지는 보이지 않는다.
**겉보기에 같은 다른 project** 는 D68 이 공백에서 닫은 바로 그 부류다.

### D75 선택지

| A | B | C | 버린 이유 |
|---|---|---|---|
| **`Cc` 를 새 문구로 거절** | `Cc` 를 D25 의 문구에 넣어 한 문구로 | `Cc` 와 `Cf` 를 함께 거절 | B 는 검사와 클라이언트가 이미 맞춘 문구를 바꾼다 — 공백·NUL 로 걸리던 요청의 답이 달라진다. C 는 ZWJ 가 든 이모지와 일부 문자 체계의 라벨을 거절한다 — D68 이 남긴 결정을 Q42 의 범위 밖에서 뒤집는다 |

### 구현에서 버린 것

| 안 | 버린 이유 |
|---|---|
| 제어문자를 벗기고 저장한다 | 관대하게 채우지 않는다 (D10). 벗긴 값이 다른 project 와 같아지면 원장이 조용히 합쳐진다 |
| `unicodedata.category(ch).startswith("C")` | `Cf`·`Cs`·`Co`·`Cn` 까지 걸린다. `Cs`(짝 없는 서로게이트)는 `require_text` 가 이미 맡고, 나머지는 위 C 다 |

### D75 가 닫지 않는 것

- **`project` 의 폭 없는 문자(`Cf`)는 여전히 받는다** (D68 그대로). 겉보기에 같은 라벨은 그 길로 아직 만들 수 있다
- **이미 저장된 행은 고치지 않는다** (D58·D59 와 같은 이유). 그런 행은 **어느 표면으로도 더는 읽히지 않는다** —
  `get_event` 도 `project` 를 받고(D35) 그 값이 `VALIDATION` 이다. 남는 길은 운영자의 SQL 이다
- **다른 텍스트 필드(`title`·`module` 등)의 제어문자는 범위 밖이다.** `project` 만 식별자다 (D25)

## D76 — Q43 의 답: Postgres 가 해석하지 못하는 이벤트 질의는 `VALIDATION` 이다 (2026-12-10 확정)

[open-questions.md](../docs/open-questions.md) S절 Q43 을 닫는다. **단계를 막지 않는다** — 열 단계는 이미 구현됐다.

| ID | 선택 | 결정 내용 | 닫은 질문 |
|---|---|---|---|
| D76 | A | `search_events` 는 `query` 가 있으면 본 질의 앞에서 `websearch_to_tsquery` 로 질의**만** 파싱한다. 그 문장에서 난 Postgres 내부 오류(SQLSTATE `XX000`, → D91 ⑤ 가 `54000` 을 더했다)는 `VALIDATION` `query could not be parsed` 다 — 고정 문구이고 Postgres 의 문구를 싣지 않는다. 그 문장의 다른 오류(끊긴 연결 등)와 본 질의의 오류는 그대로 올라가 `INTERNAL` 이다 (D21). `VALIDATION` 이므로 원장에 남지 않는다 (D50). 모든 얼굴에 같다 — 한 함수다 | Q43 |

> → **2026-12-22** D91 ⑤ 가 접는 부류에 `54000` 을 더했다 — Postgres 17 은 같은 질의를 `tsquery is too complex`(`54000`)로 던진다.

### 왜 — 교차검증이 잰 것

2026-12-10 격리 스택(PostgreSQL 16)에서 `-` 서른셋은 500 이었고 서른둘은 0건이었다(부정만 있는 질의, D69 ⑤).
공백·괄호가 끼어도, 뒤에 낱말이 와도 같다. 2000자 안의 질의 3958종(연산자 글자의 조합과 무작위 열)을 흔들어 보니
Postgres 가 낸 오류는 `XX000 tsquery stack too small` 한 가지였다. 고친 뒤 `search_events` 는 그 질의를 빠짐없이 `VALIDATION` 으로,
나머지를 결과로 냈다 — 어긋남 0.
D33 이 `to_tsquery` 를 버린 까닭(사용자의 오타가 서버 장애로 보인다)이 websearch 에 좁게 남아 있던 자리다.

### D76 선택지

| A | B | C | 버린 이유 |
|---|---|---|---|
| **`VALIDATION` 422, 고정 문구** | 빈 결과 `{ "results": [] }` | 앞에서 `-` 의 연속을 세어 거절 | B 는 파싱되지 않은 질의를 술어를 적용한 0건 미스로 원장에 남긴다 — D50 이 실패를 0건에 섞지 않으려고 버린 바로 그것이다. C 는 넘어진 지점(서른셋)을 상수로 베낀다 — Postgres 판마다 다를 수 있고, 같은 오류를 내는 다른 꼴을 놓친다 |

### 구현에서 버린 것

| 안 | 버린 이유 |
|---|---|
| 본 질의를 감싸 `XX000` 을 접는다 | 표를 읽다 난 진짜 내부 오류까지 입력 탓이 된다. 파싱 문장은 사용자 표를 읽지 않으므로 거기서 난 내부 오류는 질의의 것으로 본다 (아래 닫지 않는 것) |
| 오류의 출처 파일(`diag.source_file`)로 더 좁힌다 | Postgres 내부 파일 이름을 상수로 베낀다 — 선택지 C 를 버린 것과 같은 까닭이다(판마다 다를 수 있다) |
| 파싱 문장의 모든 `psycopg.Error` 를 접는다 | 끊긴 연결·시간 초과가 `VALIDATION` 이 된다 — 그대로 다시 보내면 될 요청을 클라이언트가 고치려 든다 |
| Postgres 의 오류 문구를 응답에 싣는다 | 서버 내부 문구다. `INTERNAL` 이 문구를 싣지 않는 것과 같은 이유다 |

### D76 이 닫지 않는 것

- **질의가 있는 이벤트 검색은 문장이 하나 는다** — 본 질의 앞의 파싱 한 번이다. 질의 없는 필터 검색은 늘지 않는다
- **문서 검색은 해당 없다** — `plainto_tsquery` 는 연산자를 읽지 않는다 (D33). 같은 입력이 200 이다
- **2000자 밖은 D68 이 먼저 거절한다.** 이 결정은 그 안의 질의만 본다
- **파싱 문장의 `XX000` 이 늘 질의 탓이라는 보장은 없다** — 질의와 무관한 서버 내부 오류가 그 문장에서 나도 `VALIDATION` 으로
  접히고 원장에 남지 않는다(D50). 실측한 것은 `tsquery stack too small` 하나다.
  D91 ⑤ 가 더한 `54000` 도 같다 — 실측한 것은 Postgres 17 의 `tsquery is too complex` 하나다

## D77 — Q44 의 답: 로컬 모드는 `Origin` 없는 교차 사이트 요청을 거절하고, 응답마다 교차 출처 읽기를 막는 헤더를 단다 (2026-12-10 확정)

[open-questions.md](../docs/open-questions.md) T절 Q44 를 닫는다. **단계를 막지 않는다** — 열 단계는 이미 구현됐다.

| ID | 선택 | 결정 내용 | 닫은 질문 |
|---|---|---|---|
| D77 | A | 토큰이 **없으면**(D7 로컬 모드) D67 게이트가 `Origin` 이 **없는** 요청의 `Sec-Fetch-Site` 를 본다 — 값 가운데(헤더가 여럿이거나 쉼표로 이어도 하나씩) `cross-site` 가 있으면 `VALIDATION` `cross-site request not allowed` 다. 고정 문구다. `same-origin`·`same-site`·`none` 과 그 헤더가 없는 요청(curl·MCP 클라이언트)은 그대로다. 다른 사이트에서 연 **최상위 이동**(`Sec-Fetch-Mode: navigate` 와 `Sec-Fetch-Dest: document` 가 하나씩인 GET·HEAD — 링크든 스크립트로 연 창이든)도 그대로다 — `iframe`·`<object>` 로 여는 이동은 아니다. `Origin` 이 있으면 D67 의 판정 그대로다. 모든 경로(없는 경로·`/mcp` 포함)다. 토큰이 **있으면** 보지 않는다 — 토큰이 경계다. **두 모드의 모든 응답**에 `X-Content-Type-Options: nosniff` 와 `Cross-Origin-Resource-Policy: same-origin` 을 단다 — 게이트·본문 문턱의 거절과 처리되지 않은 예외의 500 까지 | Q44 |

### 왜 — 교차검증이 잰 것

2026-12-10 격리 스택에 `Origin` 없이 `Sec-Fetch-Site: cross-site` 를 붙인 GET 을 보내니 있는 이벤트는 200, 없는 이벤트는 404 였다.
브라우저는 `<img>`·`<script>` 같은 단순 GET 에 `Origin` 을 싣지 않는다 — D67 의 `Origin` 검사는 그 요청을 보지 못한다.
같은 요청에 브라우저는 `Sec-Fetch-Site` 를 싣는다(Fetch Metadata). 고친 뒤 실제 서버(uvicorn)에서 같은 요청은 422 였고,
헤더가 없거나 `same-origin` 인 요청은 그대로 지나갔으며, 앱이 낸 모든 응답에 두 헤더가 붙었다.
최상위 이동을 받는 것은 Fetch Metadata 의 자원 격리 정책을 따른 것이다 — 여는 쪽 페이지는 다른 출처 창의 상태를 보지 못하고,
막으면 다른 사이트의 링크로 JSON 현황(D12 의 사람 UI)을 여는 길이 막힌다(리뷰 지적).
브라우저가 200·404 를 `load`·`error` 로 페이지에 넘긴다는 것과 두 헤더가 그 신호를 지운다는 것은 브라우저 쪽 명세다 — 실제 브라우저로 재지 않았다.

### D77 선택지

| A | B | C | 버린 이유 |
|---|---|---|---|
| **`Origin` 이 없을 때 `cross-site` 를 거절 + 응답 헤더 둘** | 응답 헤더만 | `same-site` 까지 거절 | B 는 브라우저가 헤더를 지킬 때만 듣고, 요청은 그대로 Service 에 닿아 행을 읽는다 — 서버가 판정할 신호가 이미 요청에 있다. C 가 더 막는 것은 같은 호스트 이름의 다른 포트 페이지다 — D67 이 루프백 출처로 받는 쪽이고, 위협은 다른 사이트다 |

### 구현에서 버린 것

| 안 | 버린 이유 |
|---|---|
| `Origin` 이 있어도 `cross-site` 면 거절 | `localhost` 페이지가 `127.0.0.1` 을 부르면 교차 사이트지만 D67 은 루프백 출처로 받는다 — 같은 요청을 두 규칙이 다르게 판정한다 |
| 첫 `Sec-Fetch-Site` 값만 본다 | `same-origin` 을 앞에 둔 요청이 지나간다 — D67 이 `Host`·`Origin` 이 여럿이면 거절하는 것과 같은 까닭이다 |
| 헤더를 라우트의 응답(`ok`·`error`)에만 단다 | `/mcp`·게이트·본문 문턱의 응답이 빠진다 — 그래서 가장 바깥의 순수 ASGI 층이다 |
| 처리되지 않은 예외의 500 은 빼 둔다 | 그 응답은 Starlette 이 그 층보다 바깥(`ServerErrorMiddleware`)에서 보낸다 — 핸들러가 같은 헤더를 직접 단다 |
| `Cross-Origin-Resource-Policy: same-site` | 다른 포트의 루프백 페이지가 단순 GET 으로 응답을 쓸 수 있게 된다 — v1 에 그런 페이지는 없다 (D12) |
| 최상위 이동까지 거절 | 다른 사이트의 링크로 JSON 현황을 여는 길이 막히는데, 막아서 덜 새는 것이 없다 — 여는 쪽은 상태를 보지 못한다 |
| `iframe` 이동도 받는다 (표준 정책은 `object`·`embed` 만 뺀다) | `iframe` 은 그 창을 품은 다른 사이트의 페이지가 있다 — 받을 까닭이 없는 쪽을 열지 않는다 |

### D77 이 닫지 않는 것

- **`Sec-Fetch-Site` 를 싣지 않는 브라우저의 요청은 Service 에 닿는다.** 그때는 응답 헤더 둘이 응답을 페이지에 넘기지 않게 한다 — 브라우저가 지킬 때만이다
- **노출 모드는 토큰이 경계다** (D7). 브라우저는 `Authorization` 을 스스로 붙이지 않아 단순 GET 은 있든 없든 401 이다
- **실제 브라우저로 재지 않았다** — D67 과 같다. 게이트는 요청 헤더로 판정하고, 검사는 그 헤더를 넣어 잰다
- **비브라우저 클라이언트는 그 헤더를 마음대로 싣거나 뺀다.** 브라우저 경계이지 네트워크 경계가 아니다 (D67)
- **`localhost` 페이지가 `127.0.0.1` 을 단순 GET 으로 부르면 교차 사이트라 거절된다** — 같은 페이지의 `fetch` 는 `Origin` 이
  루프백이라 D67 이 받는다. 이 갈림을 받아들인다 — 같은 이름(`127.0.0.1` 끼리)으로 부르면 `same-site` 다
- **앱에 닿기 전에 서버(uvicorn)가 직접 내는 응답**(깨진 요청 줄·헤더의 400)에는 두 헤더가 없다 — 앱의 응답이 아니고 행을 읽지 않는다
- **최상위 이동은 사용자가 누르지 않아도 받는다** — `Sec-Fetch-User` 를 보지 않는다. 공격 페이지가 연 창을 스크립트로
  `/v1/events/N` 마다 옮기면 그 요청은 Service 에 닿는다. 여는 쪽은 그 창의 상태를 보지 못하고 GET 라우트는 쓰지 않으므로
  (기록은 POST 검색뿐, D48) 남는 것은 창이 넘어가는 시각을 엿보는 약한 시간 채널이다

## D78 — Q45 의 답: ingest 의 `workspace` 가 UNC·장치 경로이면 파일시스템에 닿기 전에 거절한다 (2026-12-10 확정)

[open-questions.md](../docs/open-questions.md) T절 Q45 를 닫는다. **단계를 막지 않는다** — 열 단계는 이미 구현됐다.

| ID | 선택 | 결정 내용 | 닫은 질문 |
|---|---|---|---|
| D78 | A | `resolve_workspace`(D37)는 빈 값·타입·글자(`require_text`) 검사 다음, 경로를 **풀기 전에** 받은 `workspace` 가 구분자 둘로 시작하거나(`\\`·`//`·섞어 쓴 것 — `\\?\`·`\\.\` 포함) NT 접두사 `\??\`(`/??/` 포함)로 시작하면 `VALIDATION` `workspace must not be a UNC or device path (D78)` 다. 판정은 `ntpath.normpath` 로 `.`·`..`·`/` 를 접은 글자에 건다 — resolve 가 먼저 하는 접기와 같은 함수다. 고정 문구다. 글자로만 보고(접기도 글자만 다룬다) 플랫폼을 가르지 않는다. CLI `--workspace` 와 `POST /v1/ingest` 가 같은 함수다 (D20) — CLI 는 종료 코드 1 과 같은 문구다. `SILLOK_WORKSPACE` 자신은 보지 않는다 — 운영자의 값이다 | Q45 |

### 왜 — 교차검증이 잰 것

D37 은 두 경로를 `Path.resolve()` 로 푼 **뒤에** 비교한다. 2026-12-10 이 PC(Windows, 앱의 CPython 3.12)에서 resolve 는 없는 서버 이름마다
1.25초 걸렸다 — `\\서버\공유`·`//서버/공유`·`\/서버/공유`·`/\서버\공유`·`\\?\UNC\서버\공유`·`\\.\UNC\서버\공유` 와
NT 접두사 `\??\UNC\서버\공유`(`/??/` 포함)가 다 그랬고, `.`·`..` 를 접으면 그 꼴이 되는 것(`\.\??\UNC\…`·`\x\..\??\UNC\…`)도 같았다.
로컬 경로는 0초였다. CPython 3.13 은 `\??\` 꼴을 현재 드라이브의 경로로 풀어 닿지 않았다 — 판이 바뀌면 달라지는 자리라
판정은 판과 무관한 글자에 건다. 첫 판은 3.13 으로 재 `\??\` 가 resolve 로는 닿지 않는다고 적었고, 앞 네 글자만 봐서
`.`·`..` 를 끼운 꼴이 지나갔다(리뷰 실측).
실제 서버(uvicorn)에 `POST /v1/ingest` 로 UNC 를 보내니 고치기 전에는 1.251초 뒤 D37 의 422, 고친 뒤에는 0.004초에 이 결정의 422 였다.
리뷰가 찾은 꼴(`\.\??\UNC\…`·`/./??/UNC/…`·`\x\..\??\UNC\…` 등)도 고치기 전에는 1.25초 뒤 D37 의 422,
고친 뒤에는 0.03초 안에 이 결정의 422 였다(같은 서버, 꼴마다 새 이름).
그 접속에 NTLM 이 실린다는 것은 추론이다 (Q45).

### D78 선택지

| A | B | C | 버린 이유 |
|---|---|---|---|
| **풀기 전에 글자로 거절** | HTTP 얼굴에서 `workspace` 를 받지 않는다 | 드라이브 문자 경로만 받는 허용 목록 | B 는 "요청은 CLI 인자와 같다"(D30)를 깨고, CLI 의 `--workspace` 에 같은 길이 남는다. C 는 플랫폼을 가른다 — 컨테이너(Linux)의 `/workspace` 에는 드라이브가 없다 |

### 구현에서 버린 것

| 안 | 버린 이유 |
|---|---|
| `ntpath.splitdrive` 로 UNC 를 가린다 | `\??\` 꼴은 드라이브가 비어 지나간다 — 그 꼴도 resolve 가 닿았다 |
| 받은 글자의 앞 네 글자만 본다 | `\.\??\UNC\…` 처럼 `.`·`..` 를 끼운 꼴이 지나가 resolve 가 접은 뒤 닿았다(리뷰 실측) |
| `os.path.abspath` 의 결과를 본다 | 같은 일을 하지만 판마다 다르다 — 3.12 와 3.13 이 `\??\` 꼴을 다르게 풀었다. `ntpath.normpath` 의 결과도 판마다 조금 다르지만(`C:.` 등) 이 판정은 같았다(리뷰의 퍼즈) |
| `Path.resolve()` 대신 글자만으로 비교 | D37 이 같은 나무로 받는 철자(`.` 과 절대 경로, 대소문자)가 거절된다 |
| 설정값과 글자가 같으면 먼저 받는다 | 규칙이 셋이 된다. UNC 나무를 쓰는 운영자는 `--workspace` 를 빼면 같은 나무다 (아래) |
| 받은 값을 문구에 싣는다 | 거절 사유가 꼴 하나라 값이 없어도 요청자가 안다 — D67 의 거절처럼 고정 문구로 둔다 |

### D78 이 닫지 않는 것

- **`SILLOK_WORKSPACE` 가 UNC 인 운영자도 `--workspace` 로 그 값을 주면 거절된다** — 빼면 같은 나무다(D37 의 기본값)
- **`SILLOK_WORKSPACE` 자신은 비교할 때 풀린다** — 운영자가 준 값이다
- **매핑된 드라이브(`Z:`)는 드라이브 문자 경로라 풀린다** — 그 매핑은 운영자가 만든 것이다
- **나무 밖의 로컬 경로가 UNC 를 가리키는 심볼릭 링크이면 푸는 동안 닿는다** — 그 링크를 둘 수 있는 사람은 이미 그 PC 의 사용자다
- **맨 DOS 장치 이름(`NUL`·`x/../NUL`)은 푸는 동안 그 장치(`\\.\NUL`)에 닿고 D37 이 거절한다** — 네트워크에는 닿지 않는다.
  제목의 "장치 경로" 는 `\\.\`·`\\?\` 로 시작하는 꼴이다
- **Linux 의 `//workspace` 도 거절된다** — POSIX 에서는 같은 디렉터리지만 판정이 플랫폼을 가르지 않는다. `--workspace` 를 빼면 같은 나무다

## D79 — Q46 의 답: 호스트에서 `--host` 로 루프백 밖을 준 `serve` 는 토큰이 없으면 뜨지 않는다 (2026-12-10 확정)

[open-questions.md](../docs/open-questions.md) T절 Q46 을 닫는다. **단계를 막지 않는다** — 열 단계는 이미 구현됐다.

| ID | 선택 | 결정 내용 | 닫은 질문 |
|---|---|---|---|
| D79 | A | `sillok serve` 의 `--host` 가 **주어졌고** 루프백이 아니고 `SILLOK_BEARER_TOKEN` 이 비면 마이그레이션·bind 전에 거절한다 — 인자 오류(종료 코드 2)이고 stderr 의 한 줄이 `D79`·`SILLOK_BEARER_TOKEN` 을 단다. 루프백은 `localhost`(대소문자 무관)와 루프백 IP 리터럴(`127.0.0.0/8`·`::1`, 대괄호는 벗긴다)이다. 그 밖의 이름은 루프백으로 치지 않는다. `SILLOK_HOST` 로 준 값은 보지 않는다 — D67 의 "`serve` 는 막지도 경고하지도 않는다" 가 그 길에 그대로다. 토큰이 있으면 그대로 뜬다 (D7) | Q46 |

### 왜

D67 이 막지도 경고하지도 않기로 한 근거는 컨테이너다 — `api` 는 늘 `0.0.0.0` 에 bind 하고(D16) 게시 주소를 보지 못한다.
그 근거는 `--host` 를 **손으로** 준 호스트 실행에는 걸리지 않는다 — 프로세스가 bind 주소를 알고, 커밋된 compose 는
`--host` 없이 `sillok serve` 를 부르고 주소를 `SILLOK_HOST` 로 준다. 그때 토큰이 비면 LAN 의 누구나 `Host: 127.0.0.1` 을 붙여
모든 project 를 읽고 쓴다 — D67 게이트는 `Host` 헤더로만 판정한다.
2026-12-10 에 토큰 없이 `sillok serve --host 0.0.0.0` 은 종료 코드 2 로 DB 에 닿기 전에 멈췄고, 토큰을 두면 마이그레이션으로 갔다.

### D79 선택지

| A | B | C | 버린 이유 |
|---|---|---|---|
| **`--host` 가 루프백 밖이고 토큰이 비면 거절** | 기동 로그에 경고만 | `SILLOK_HOST` 까지 본다 | B 는 로그를 아무도 보지 않으면 그대로 열린다 — 손으로 준 값이라 거짓 경보가 없으니 거절할 수 있다. C 는 커밋된 `up` 이 죽는다 — D67 이 버린 바로 그것이다 |

### 구현에서 버린 것

| 안 | 버린 이유 |
|---|---|
| 이름을 풀어 루프백인지 본다 | 기동이 이름 풀이에 묶이고, 풀린 주소와 bind 주소가 같다는 보장이 없다 |
| `0.0.0.0`·`::` 만 거절 | LAN 주소(`192.168.…`)에 직접 bind 해도 같은 노출이다 |
| `kb_status` 에 싣는다 | 이미 열린 뒤에 묻는 사람만 본다 — 열기 전에 멈추는 쪽을 골랐다 |
| 종료 코드 1 | D19 의 `--host ''` 거절과 같은 인자 오류다 |
| 컨테이너 표식(`/.dockerenv` 나 새 변수)으로 `SILLOK_HOST` 까지 가린다 | 표식은 런타임마다 다르고(Podman 은 `/run/.containerenv`) 새 변수는 D16 을 개정한다. 손으로 준 `--host` 만이 운영자의 뜻이 확실한 자리다 (리뷰 지적) |
| 값의 앞뒤 공백을 벗기고 판정 | 벗긴 값은 uvicorn 에 가지 않는다 — 판정한 값과 bind 할 값이 같아야 한다. 공백이 붙은 값은 루프백으로 치지 않는다 |

### D79 이 닫지 않는 것

- **`SILLOK_HOST` 를 루프백 밖으로 둔 호스트 실행은 그대로 뜬다** — 프로세스는 그것이 컨테이너의 값인지 가를 수 없다 (D67)
- **루프백으로 풀리는 다른 이름(hosts 파일의 별칭)은 루프백으로 치지 않아 거절된다** — 토큰을 두거나 `127.0.0.1` 을 준다
- **compose 의 게시를 `127.0.0.1` 밖으로 넓히는 것은 여전히 주석이 알린다** (`docker-compose.yml`, D67)

## D80 — Q47 의 답: `api` 의 요청은 원장을 고치지 못하는 역할로 붙고, 러너만 표의 주인으로 붙는다 (2026-12-10 확정)

[open-questions.md](../docs/open-questions.md) T절 Q47 을 닫는다. **단계를 막지 않는다** — 열 단계는 이미 구현됐다.

> **2026-12-23 D97 ⑧ 이 좁혔다** — `SILLOK_MIGRATION_DATABASE_URL` 이 있는데 `DATABASE_URL` 을 받지 못했으면 러너가 멈춘다. 기본값을 Service 의 역할로 만들지 않는다.

| ID | 선택 | 결정 내용 | 닫은 질문 |
|---|---|---|---|
| D80 | A | 새 변수 `SILLOK_MIGRATION_DATABASE_URL` 이 러너(D17)의 DSN 이다. **비면 러너도 `DATABASE_URL` 로 돈다**(역할 하나 — 요청의 권한은 D80 전과 같다). 값이 있으면 러너만 그것으로 붙고 `DATABASE_URL` 은 Service 의 역할이다 — 마이그레이션 `007` 이 로그인하지 않는 권한 묶음 `sillok_service` 를 만들어 표마다 권한을 주고, 러너가 `DATABASE_URL` 의 역할을 로그인하는 구성원으로 넣고 그 DSN 의 암호를 건다. 묶음은 `kb_events`·`kb_query_logs` 에 `SELECT`·`INSERT` 뿐이다. 러너는 그 역할이 러너 자신이거나 superuser 면 **손대지 않고** 멈춘다. 넣고 **커밋하기 전에** 그 역할이 묶음 말고 다른 역할의 구성원이거나, 무엇의 주인이거나(이 DB 의 것과 클러스터의 DB·테이블스페이스 — 큰 객체·제 기본 권한·임시 객체 말고), `CREATE` 가 있거나(DB·어느 스키마, `PUBLIC` 에 준 것 포함), 원장 둘(`kb_events`·`kb_query_logs` — 어느 스키마의 같은 이름 표든)에 읽기·더하기 밖의 권한을 하나라도(컬럼 권한까지) 가지면 되돌리고 멈춘다 — `migrate`·`serve`·`mcp` 가 종료 코드 1 로 뜨지 않는다. 러너 둘은 advisory 락 하나로 줄 서고, 확인은 이름 공간을 `pg_catalog` 로 묶은 주인의 세션에서 돌고, 마이그레이션은 `search_path = public` 으로 돌며 public 밖에 `kb_` 표가 있으면 적용 전에 멈춘다. Compose 의 `api` 는 요청을 `sillok_api` 로 처리하고 러너는 `POSTGRES_USER` 로 돈다. 기본 암호는 거절하지 않는다 (→ 2026-12-22 D92 — Service 전용은 적용하지 않는다. 역할 확인은 묶음을 남에게 줄 권리(`ADMIN OPTION`)도 거절한다 · D93 — Supabase 풀러에서는 역할 이름이 사용자에서 `.<ref>` 를 뗀 것이다 · D94 — 러너가 남의 권한을 걷는다) | Q47 |

### 왜

Q47 의 사실 그대로였다 — compose 의 `api` 는 표의 주인이자 superuser 인 `POSTGRES_USER` 로 요청을 처리했다.
2026-12-10 격리 스택에서 그 역할은 `kb_events` 를 `UPDATE`·`DELETE`·`TRUNCATE` 할 수 있었고, Q47 이 추론으로 남긴
`COPY … FROM PROGRAM` 도 돌았다 — db 컨테이너 안에서 명령이 실행된다. D59 의 "원장은 고치지 않는다" 는 그 경로를 코드에 두지 않는 것으로만 지켜졌다.
고친 뒤 같은 스택에서 `api` 의 연결은 서버 로그(`log_connections`)에 `user=sillok_api` 로 찍혔다. 손으로 잰 같은 문장 일곱 —
원장의 수정·삭제·비우기, 질의 원장의 수정, `COPY … FROM PROGRAM`, 표 만들기, 시퀀스 되돌리기 — 이 그 역할에서 전부 permission denied 였고
읽기와 더하기는 지나갔다. 스모크(D53)는 그대로 통과했다.

이 결정이 줄이는 것은 **요청을 처리하는 연결**의 권한이다 — 요청 경로의 결함이나 주입이 원장을 고치거나 서버에서 명령을 돌리지 못한다.
D59 를 코드의 부재가 아니라 DB 가 집행한다.

### D80 선택지

| A | B | C | D | 버린 이유 |
|---|---|---|---|---|
| **DSN 둘 + 권한 묶음, 러너가 구성원을 넣는다** | 마이그레이션 전용 컨테이너(주인의 DSN 은 거기에만) | 앱이 주인의 DSN 에서 역할의 DSN 을 유도한다(정해진 이름·유도한 암호) | db 이미지의 초기화 스크립트가 역할을 만든다 | B 는 `api` 에서 주인의 DSN 을 빼는 유일한 길이지만 D13 의 둘과 D17 의 "bind 전, 세 번째 컨테이너 없음" 을 함께 개정하고, 호스트 실행(`sillok serve`)에는 같은 분리가 없다. C 는 `DATABASE_URL` 이 말하는 역할과 실제로 붙는 역할이 갈라진다. D 는 빈 볼륨에서만 돈다 — 이미 있는 원장에는 역할이 영영 생기지 않고 암호도 그날의 값에 묶인다 |

### 구현에서 버린 것

| 안 | 버린 이유 |
|---|---|
| 묶음 없이 `DATABASE_URL` 의 역할에 바로 준다 | 그 이름은 환경에서 온다 — SQL 파일이 이름을 알 수 없다. 묶음이 있으면 권한은 `007` 에, 이름만 러너에 있다 |
| 묶음 만들기를 러너(파이썬)에 둔다 | 권한을 주는 `007` 이 역할 하나 모드에서도 묶음을 먼저 필요로 한다. 스키마 쪽 사실은 SQL 에 둔다 (D17) — 대신 스키마 계약 파서가 그 DO 블록 한 꼴을 배웠다 |
| `CREATE ROLE` 을 예외로 감싼다(`EXCEPTION WHEN duplicate_object`) | 이미 있어도 CREATEROLE 이 없으면 권한 오류다 — `IF NOT EXISTS` 꼴은 이미 있으면 권한이 들지 않는다. `001` 의 확장과 같다 |
| 암호를 평문으로 `ALTER ROLE … PASSWORD` | 문장이 서버 로그(`log_statement`·오류 문장)에 남으면 평문이다 — 이쪽에서 서버의 방식으로 해시해 보낸다(`PQencryptPasswordConn`) |
| 결과(표 권한)만 잰다 — 첫 구현 | 같은 날 적대 리뷰가 셋으로 지나갔다(실측) — 컬럼 권한(`GRANT UPDATE (title)`), 상속하지 않는 구성원 자격(`SET ROLE` 뒤 주인), `pg_execute_server_program`(`COPY … TO PROGRAM` 이 db 컨테이너에서 돌았다). 결과는 컬럼까지 재고(`has_any_column_privilege`), 길 하나는 통째로 막는다 — 묶음 말고 **어떤 역할의 구성원이어도** 멈춘다 |
| 확인 질의를 주인의 `search_path` 그대로 돌린다 — 1판 | 2판 리뷰가 지나갔다(실측) — `public` 에 CREATE 가 있는 역할이 `pg_has_role(text, oid, text)` 같은 함수를 심으면 형이 정해지지 않은 인자 때문에 내장 함수를 이기고, 러너가 그것을 superuser 로 불렀다(CVE-2018-1058 류). 원장의 스키마의 주인은 표 권한 없이도 `DROP TABLE` 이 됐다. 세션의 `search_path` 를 `pg_catalog, pg_temp` 로 묶고, 원장의 스키마에 `CREATE` 가 있는 역할(주인 포함)은 거절한다 |
| 원장 표를 주인의 `search_path` 로 풀어 잰다 — 2판 | 3판 리뷰가 지나갔다(실측) — DB 에 `CREATE` 가 있는 역할이 주인의 이름으로 스키마(`"$user"`)를 만들어 미끼 표를 두자, 확인이 미끼를 재서 진짜 원장에 `UPDATE` 가 있는 역할을 받아들였고, 마이그레이션도 미끼를 고치며 심은 함수를 주인으로 불렀다. 권한을 스스로 거둔 표의 주인도 지나갔다. 확인은 이름으로 표를 풀지 않는다 — 어느 스키마든 같은 이름의 표를 다 재고, 이 DB 의 무엇이든 주인이거나 무엇을 만들 수 있으면(DB·어느 스키마의 `CREATE`) 멈춘다. 마이그레이션은 `search_path = public`(정본 DDL 이 표를 만드는 자리)으로 돈다 |
| 무엇이든 가진 역할을 거절한다(`pg_shdepend` 전부) — 3판 | 4판 리뷰가 짚었다(실측) — CREATE 없이도 만드는 것(큰 객체 `lo_create`, 제 기본 권한, 임시 객체)을 Service 의 DSN 으로 하나 만들어 두면 다음 기동이 다 멈췄다. 그 셋만 빼고 다 센다 — 처음에 표·스키마만 세게 좁혔다가 함수·타입·클러스터의 DB 소유를 놓쳤다(자동 보안 검토). 역할을 식별자로 풀던 것(`to_regrole`)은 대문자를 접고 `-` 든 이름을 NULL 로 풀어 소유 검사가 꺼졌다 — 이름 그대로 찾는다. 러너 세션의 임시 스키마는 그 세션에서 누구나 CREATE 로 재므로 세지 않는다 |
| 마이그레이션을 `public` 에 묶기만 한다 — 3판 | 원장을 주인의 이름으로 된 스키마(`"$user"`)에 둔 채 운영하던 DB 에서 원장이 둘로 갈라졌다(4판 리뷰 실측 — Service 는 옛 표를, 새 이벤트는 public 을 썼다). public 밖에 `kb_` 표(임시 말고)가 있으면 적용 전에 멈춘다 — 미끼든 옛 배치든 시끄럽게 |
| 넣고 커밋한 뒤 그 역할로 붙어 잰다 — 첫 구현 | 거절해도 로그인과 DSN 의 암호가 남았다 — 로그인하지 않던 역할이 열렸다(리뷰 실측). 넣기와 같은 트랜잭션에서 주인의 연결로 재고, 걸리면 되돌린다. 커밋 뒤에는 그 DSN 으로 붙어 암호가 걸렸는지와 같은 DB 인지만 본다 |
| 묶음에 넣기만 한다(`GRANT … TO`) | NOINHERIT 역할은 묶음의 권한을 상속하지 않아 뜬 뒤 첫 요청이 permission denied 였다(리뷰 실측). `WITH INHERIT TRUE` 로 넣는다 — 이미 상속하지 않는 구성원이면 그 선택지를 고친다(PG16 실측) |
| 러너를 줄 세우지 않는다 | 러너 둘(`sillok mcp` 둘, 도는 `api` 옆의 `sillok migrate`)이 같은 카탈로그 행을 함께 고치다 `tuple concurrently updated` 로 죽었다 — 리뷰 실측 4 프로세스 × 25 회에 `007` 까지는 16 번, `006` 까지는 0 번. 주인의 연결에서 세션 advisory 락 하나로 적용과 넣기를 줄 세운다 — 키 하나(bigint)라 ingest 의 키 둘(D32)과 공간이 겹치지 않는다 |
| 확인에 실패하면 경고만 | 원장이 열린 채로 뜬다 — D79 처럼 열기 전에 멈춘다 |
| `ALL TABLES IN SCHEMA` 로 준다 | 그때 있는 표에만 걸리고 무엇을 줬는지 글자로 읽히지 않는다. 표마다 적고, 표를 더하고 권한을 빠뜨리면 검사(`tests/test_schema_contract.py`)가 운다 |

### D80 이 닫지 않는 것

- **`api` 컨테이너의 환경에는 주인의 DSN 이 남는다** — 러너가 기동 때 쓴다. 프로세스를 빼앗은 쪽은 그 DSN 으로 주인이 된다.
  빼는 길은 선택지 B 다
- **오버라이드로 `5432` 를 열면 주인은 여전히 기본 암호의 superuser 다** — Q47 의 첫 길은 그대로다. 기본 암호를 거절하지 않는다:
  앱은 게시가 켜졌는지 모르고(게시는 compose 의 일이다 — D67 과 같은 이유), 이미지는 `POSTGRES_PASSWORD` 를 빈 볼륨을 처음 만들 때만 건다
  (이미지 문서의 동작이다 — 재지 않았다). 그 포트는 이 PC 의 디버깅 장치다 — `compose.override.example.yml` 의 주석이 알린다
- **역할 하나(변수가 빈 실행)에서 요청의 권한은 D80 전과 같다** — 호스트의 `uv run sillok serve` 가 주인의 DSN 하나로 돌면 원장을 고칠 수 있는
  연결이 요청을 처리한다. 나누려면 변수를 둔다. 다만 그때도 `007` 이 묶음을 만들므로 그 역할은 역할을 만들 수 있어야 한다(superuser 또는 CREATEROLE) —
  없으면 `007` 이 permission denied 로 실패하고 러너가 그 파일 이름과 함께 멈춘다(리뷰 실측). compose 의 주인은 superuser 다
- **구성원 자격, 주인인 것, `CREATE`, 원장 둘의 권한만 본다** — 큰 객체·제 기본 권한·임시 객체의 주인인 것,
  따로 준 다른 권한(다른 표·함수), superuser 밖의 속성(CREATEDB·CREATEROLE·REPLICATION)은 재지 않는다. 러너가 만든 역할은 그 속성이 없다
- **원장 표는 `public` 에만 둔다** — 다른 스키마에 `kb_` 로 시작하는 표가 있으면 러너가 멈춘다. 주인의 `search_path`
  (`"$user"`, `ALTER ROLE … SET search_path`)는 마이그레이션에 쓰지 않는다
- **러너의 마이그레이션 SQL 은 주인으로 `public` 에서 돈다** — `public` 에 남이 CREATE 할 수 있는 DB(PG14 이하에서 만든 클러스터를
  올린 것)에서는 그 자체가 CVE-2018-1058 류의 위험이다. 러너는 Service 의 역할이 그 권한을 가지면 멈추지만 — 적용한 **뒤에** 잰다 —
  다른 역할은 보지 않는다. 막는 것은 `REVOKE CREATE ON SCHEMA public FROM PUBLIC` 이다 — PG15 부터의 기본값이다
- **러너는 다른 러너를 시한 없이 기다린다** — 기다리기 시작할 때 로그에 한 줄 남긴다
- **두 DSN 이 같은 서버인지는 보지 않는다** — 커밋 뒤에는 DB 이름만 대조한다. compose 는 둘 다 `db` 다
- **`sillok_api` 의 암호는 주인의 것과 같다** — 같은 컨테이너의 환경이라 나눠도 지킬 비밀이 늘지 않는다
- **러너는 기동마다 그 역할의 암호를 DSN 의 것으로 다시 건다** — 환경이 진실이다. 손으로 바꾼 암호는 다음 기동에 덮인다
- **권한을 빼는 변경은 `007` 을 고치는 것으로 되지 않는다** — `GRANT` 는 더하기만 한다. `REVOKE` 문장이 필요하고 그 결정은 ADR 에 먼저 적는다 —
  러너의 멱등 천장(D17)과 같은 자리다. 살아 있는 권한이 선언과 갈라지면 DB 검사(`tests/test_schema_contract.py`)가 운다
- **문서 인덱스(`kb_documents`·`kb_chunks`)와 run 행은 그 역할이 고칠 수 있다** — 재색인이 지우고 다시 만드는 것이고 Git 에서 언제든 다시 만든다 (D9)
- **역할은 Postgres 클러스터의 것이다** — 같은 Postgres 에 스택 둘이 붙으면 `sillok_service` 를 같이 쓴다. D66 은 DB 까지 스택 전체를 복제하므로
  커밋된 구성에서는 생기지 않는다

## D81 — Q49 의 답: 재기동은 이미 있는 인덱스·컬럼에 표 락을 청하지 않고, 처음 적용은 표 락을 시한만큼만 기다린다 (2026-12-18 확정)

[open-questions.md](../docs/open-questions.md) V절 Q49 를 닫는다. **단계를 막지 않는다** — 열 단계는 이미 구현됐다.

| ID | 선택 | 결정 내용 | 닫은 질문 |
|---|---|---|---|
| D81 | C | ① 마이그레이션의 `CREATE INDEX`·`ALTER TABLE … ADD COLUMN` 은 카탈로그를 보는 DO 블록 안에만 둔다 — 인덱스는 `to_regclass('public.<이름>') IS NULL`, 컬럼은 `pg_attribute` 에 지우지 않은 그 이름의 컬럼이 없을 때만 돈다(`NOT attisdropped` 는 꼴을 하나로 묶는 장치다 — 지운 컬럼은 이름이 바뀌어 겹치지 않는다). 안의 문장은 `IF NOT EXISTS` 를 그대로 단다. 이미 적용된 DB 의 재기동은 원장 표에 락을 청하지 않는다. ② 러너는 advisory 락(D80)을 얻은 **뒤에** 세션에 `lock_timeout` 을 건다 — 값은 `src/sillok/migrations.py` 의 `LOCK_TIMEOUT_MS` 하나다. 처음 적용이 열린 트랜잭션을 만나면 그만큼만 기다리고 그 파일 이름과 함께 `MigrationFailed` 로 멈춘다. 러너끼리는 D80 그대로 시한 없이 줄 선다. ③ 적용 이력 표는 두지 않는다 — D17 그대로 매 기동 모든 `.sql` 을 다시 돌린다. ④ 감싸지 않은 문장은 검사가 거절한다(`tests/test_schema_contract.py`) | Q49 |

### 왜

Q49 의 사실 그대로였다 — 2026-12-18 감사에서 `kb_events` 에 읽기 트랜잭션 하나를 열어 둔 채 `sillok migrate` 를 다시 돌리자
`004` 의 `ADD COLUMN IF NOT EXISTS` 가 컬럼이 이미 있는데도 ACCESS EXCLUSIVE 를 청해 줄을 섰고(`pg_locks` 로 확인),
그 뒤에 선 무관한 `search_events` 가 19.9초 기다렸다. 같은 날 PG16 에서 파일마다 잰 결과 — 읽기를 붙잡으면 `003`·`004`·`006` 의 `ADD COLUMN` 이,
쓰기를 붙잡으면 `002`·`004`·`005` 의 `CREATE INDEX` 도 막혔다. `001` 의 확장, `002` 의 표 만들기(`CREATE TABLE IF NOT EXISTS`), `007` 의 권한·DO 블록은 막히지 않았다.
`serve`·`mcp`·`migrate` 가 뜰 때마다 도는 길이라(D17) 재기동 한 번이 파일마다 그 파일이 락을 청한 표들을 그 파일이 끝날 때까지 세울 수 있었다 — `002` 는 한 트랜잭션에서 세 표에 인덱스를 건다.

고친 뒤 같은 프로브에서 일곱 파일이 읽기·쓰기 어느 쪽을 붙잡아도 막히지 않았다(빈 DB 에서 한 번 적용한 뒤 다시 돌려 잼).
검사는 원장 표 다섯에 읽기·쓰기 락을 쥔 채 `apply()` 가 시한 안에 끝나는지 보고, 가드 하나를 벗기면 붉다.

### D81 선택지

| A | B | C | 버린 이유 |
|---|---|---|---|
| 적용 이력 표(`schema_migrations`)를 두고 적용한 파일은 다시 돌리지 않는다 | 러너에 `lock_timeout` 만 둔다 | **카탈로그를 보는 가드 + 러너의 `lock_timeout`** | A 는 D17 의 "이력을 두지 않는다" 를 개정하고, 이력과 실제 카탈로그가 갈라지는 새 자리(손으로 지운 인덱스가 영영 안 생긴다)를 만든다. B 는 줄 서는 시간을 줄일 뿐 재기동마다 락을 청한다 — 붐비는 원장에서는 재기동이 매번 실패하고 `restart` 가 그것을 되풀이한다 |

### 구현에서 버린 것

| 안 | 버린 이유 |
|---|---|
| 가드 안의 문장에서 `IF NOT EXISTS` 를 뺀다 | 얻는 것이 없다 — 가드를 지난 문장은 어차피 락을 청한다. 남기면 결과의 멱등이 가드 하나에만 기대지 않고, 이 ADR 의 인용(D34·D51)과 같은 꼴이다 |
| `lock_timeout` 을 연결 때(`options=-c lock_timeout=…`) 건다 | advisory 락(`pg_advisory_lock`)도 `lock_timeout` 에 걸린다 — 두 번째 러너가 첫 러너를 기다리다 끊겨 D80 의 "시한 없이 줄 선다" 가 깨진다. 줄을 선 뒤에 건다. 앞에 걸면 검사가 운다 |
| 가드를 이름이 아니라 정의까지 대조한다 | 같은 이름이 다른 모양이면 고치지 않고 넘어가는 것은 D17 의 천장 그대로다(`docs/operations.md`). 이 결정은 락만 다룬다 |
| `public.` 없이 `to_regclass('<이름>')` | 가드가 보는 곳은 `search_path` 를 따르지 않게 글자로 박는다 — 가드 안의 문장은 이름에 스키마가 없어 `search_path` 를 따르므로, 둘이 같은 곳을 보는 것은 러너가 `search_path = public` 으로 묶기 때문이다(D80). 그 묶음이 풀리면 가드는 여전히 `public` 을 본다 |

### D81 이 닫지 않는 것

- **처음 적용은 여전히 락을 잡는다** — 새 컬럼·인덱스를 더하는 마이그레이션이 붐비는 원장을 만나면 시한만큼 그 표를 세우고 멈춘다.
  `restart: unless-stopped` 가 다시 시도한다. 시한 안에 끝나는 것은 보장하지 않는다 — 열린 트랜잭션이 비켜야 붙는다
- **`CREATE INDEX CONCURRENTLY` 는 여전히 쓸 수 없다** — 파일 하나가 트랜잭션 하나다 (D32 · `004` 의 머리 주석)
- **`001` 의 `CREATE EXTENSION IF NOT EXISTS`, `002` 의 `CREATE TABLE IF NOT EXISTS`, `007` 의 `GRANT` 는 감싸지 않는다** — 같은 날 실측에서 막히지 않았다.
  `GRANT` 가 카탈로그 행을 고치는 것은 그대로다
- **가드는 이름만 본다** — 같은 이름이 다른 정의로 있으면 건너뛴다 (D17 의 천장, `docs/operations.md`)

## D82 — Q50 의 답: 요청의 DB 연결은 프로세스마다 자리 수가 정해져 있고, 자리가 없으면 기다리지 않고 `BUSY` 503 으로 거절한다 (2026-12-18 확정)

[open-questions.md](../docs/open-questions.md) V절 Q50 을 닫는다. **단계를 막지 않는다** — 열 단계는 이미 구현됐다.

| ID | 선택 | 결정 내용 | 닫은 질문 |
|---|---|---|---|
| D82 | B | ① 요청이 쓰는 DB 연결(`service.connect`)은 프로세스에 하나인 자리 묶음에서 자리를 **기다리지 않고** 잡는다. 자리 수는 `src/sillok/service.py` 의 `DB_SLOTS` 하나이고, 두 얼굴의 동기 함수가 도는 anyio 기본 스레드 풀보다 작다 — 검사가 그 대소를 잰다. 연결이 닫힐 때 자리를 놓는다 — 서버가 끊은 연결과 `commit` 이 실패한 연결도 놓는다. ② 자리가 없으면 붙지 않고 새 코드 `BUSY` 를 HTTP 503 으로 낸다. 문구는 고정 `server busy` 이고 두 얼굴이 같은 봉투다(D46). D21 의 코드 표에 행 하나를 더한다. ③ 질의 원장 기록(D50)은 자리를 세지 않는다. ④ 대신 그 기록 연결은 표 락을 `LOG_LOCK_TIMEOUT_MS`(같은 파일)까지만 기다리고, 넘으면 D50 대로 기록 하나를 빼고 경고 한 줄이다 | Q50 |

### 왜

Q50 의 사실 그대로였다 — 2026-12-18 감사에서 `kb_events` 에 ACCESS EXCLUSIVE 를 쥔 채 그 표를 읽는 요청 45 개를 보내자,
`kb_events` 를 읽지 않는 `search_docs` 가 11.25초 걸렸다(막힌 요청이 다섯일 때 25ms). 업무 라우트와 MCP 도구의 동기 함수는
같은 anyio 기본 스레드 풀(토큰 40)에서 돌고, 막힌 요청이 그 풀을 다 쥐면 무관한 요청이 스레드를 기다린다.
v1 은 연결 풀이 없고(D32) 요청에 시한도 없어, 막힌 표 하나가 프로세스 전체를 세웠다.

### D82 선택지

| A | B | C | 버린 이유 |
|---|---|---|---|
| 요청 연결에 `statement_timeout`·`lock_timeout` 을 건다 | **자리 수를 두고 넘치면 바로 거절한다** | 스레드 풀을 키운다 | A 는 정당하게 긴 질의(큰 ingest·백필)를 끊고, 질의마다 맞는 시한을 정할 근거가 없다. C 는 막힌 요청이 늘어날 자리만 넓힌다 — 막힘의 수에 천장이 없다 |

### 구현에서 버린 것

| 안 | 버린 이유 |
|---|---|
| 자리가 날 때까지 기다린다 | 기다리는 동안 스레드를 쥔다 — 고치려던 그 자리다 |
| 자리 수를 스레드 풀과 같게 둔다 | 자리가 다 차면 거절을 돌릴 스레드도 남지 않는다. 풀보다 작아야 남은 스레드가 거절을 즉시 낸다 |
| 질의 원장 기록도 자리를 센다 | 기록은 요청의 연결이 닫혀 자리를 놓은 뒤에 붙는다 — 세면 붐빌 때 그 틈에 남이 자리를 채워 원장이 빠진다. 세지 않는 대가는 ④ 가 막는다 — `kb_query_logs` 를 ACCESS EXCLUSIVE 로 쥔 채 검색 45 개를 보내자 기록이 스레드를 다 쥐어 무관한 `event_stats` 가 11.1초였다(2026-12-18 격리 스택, 시한 없던 판) |
| 기록 연결에 `statement_timeout` 도 건다 | 한 행 INSERT 가 오래 서는 까닭은 락뿐이다 — `lock_timeout` 하나로 닫힌다 (Grok 판정) |
| 연결 풀을 둔다 | D32 가 v1 에 풀이 없음을 전제하고(세션 advisory 락이 연결에 붙는다), 풀은 이 결정보다 큰 변경이다 |
| `Retry-After` 머리를 단다 | MCP 얼굴에는 머리가 없다 — 두 얼굴이 같은 봉투라는 D46 을 지키려면 봉투에 실어야 하는데, 다시 시도할 때를 서버가 알 근거가 없다 |

### D82 가 닫지 않는 것

- **막힌 요청은 여전히 막혀 있다** (→ 2026-12-23 D100 — 왕복의 시한까지만이다) — 자리를 쥔 채 락을 기다린다. 이 결정은 번지는 꼴을 기다림에서 즉시 거절로 바꿀 뿐이다.
  막힌 요청이 자리를 다 쥐면 그 표를 읽지 않는 요청도 `BUSY` 다 — 살아남는 것은 DB 를 쓰지 않는 경로뿐이다.
  막힌 원인(긴 트랜잭션·락)은 운영자가 푼다
- **자리는 프로세스마다다** — `sillok mcp`(stdio)·`sillok ingest` 는 저마다 자리 묶음을 갖는다. 같은 DB 에 붙는 프로세스 수만큼 곱해진다
- **붐빌 때 질의 원장이 빠질 수 있다** — 기록 연결이 `Busy` 가 아니어도 DB 가 연결을 거절하거나 표 락이 ④ 의 시한을 넘기면
  D50 대로 경고 한 줄이다. `BUSY` 로 거절된 검색은 기록 전에 끝나 원장에 없다
- **키가 있으면 `search_docs` 는 자리를 잡기 전에 질의를 임베딩한다** — 연결을 쥔 채 외부 호출을 기다리지 않으려는 순서라,
  `BUSY` 로 끝나는 요청도 임베딩 호출은 이미 했다
- **프레임워크가 503 을 들고 오면 표대로 `BUSY` 다** — D21 의 코드↔상태 1:1 이 그렇게 접는다. `src/sillok` 에서 503 을 내는 곳은 `Busy` 뿐이다 (→ 2026-12-23 D100 — `Unavailable` 도 503 이다)
- **`sillok ingest` 는 `Busy` 를 따로 다루지 않는다** — 한 프로세스에 요청이 하나라 자리가 차지 않는다.
  `sillok mcp`(stdio)는 동시 요청을 받고, 그 `Busy` 는 HTTP 얼굴과 같은 봉투로 접힌다

## D83 — Q51 의 답: `zero_hit_queries` 는 최근 창만 세고 그 창을 응답에 싣는다. 원장의 행은 지우지 않는다 (2026-12-18 확정)

[open-questions.md](../docs/open-questions.md) V절 Q51 을 닫는다. **단계를 막지 않는다** — 열 단계는 이미 구현됐다.

| ID | 선택 | 결정 내용 | 닫은 질문 |
|---|---|---|---|
| D83 | B | ① `kb_status` 의 `zero_hit_queries` 는 최근 창 안의 `hit_count = 0` 행만 센다. 창의 길이(일)는 `src/sillok/service.py` 의 `ZERO_HIT_WINDOW_DAYS` 하나이고, 시계는 `created_at` 을 찍는 DB 의 `now()` 다. ② 응답에 `zero_hit_window_days` 를 더해 그 값을 싣는다 — 응답 모양의 정본은 [service-and-mcp.md 의 상태](../docs/service-and-mcp.md#상태)이고, 그 절과 README 두 벌의 응답 예시가 상수와 같은지는 검사가 본다. ③ 행은 지우지 않는다 — D51 의 `지우지 않는다` 는 그대로다. 집계는 D51 의 `(project, created_at DESC)` 인덱스를 범위로 걷는다 | Q51 |

### 왜

Q51 의 사실 그대로였다 — 집계가 원장의 0건 행 전부를 걸어 `kb_status` 가 원장의 크기에 비례해 느려졌다.
2026-12-18 격리 스택에서 한 project 의 원장을 창 밖 행으로 키우며 집계 하나의 DB 실행 시간(일곱 번의 가운데)을 쟀다.
100만 행에서 옛 집계는 35.6ms, 창 집계는 0.08ms 였고 창 집계는 10행에서 100만 행까지 거의 그대로였다.
같은 스택에서 창 밖 100만 행과 창 안 0건 행 100 개를 두고 HTTP `kb_status` 는 가운데 12.3ms 에 `zero_hit_queries` 100 을 돌려줬다.

### D83 선택지

| A | B | C | 버린 이유 |
|---|---|---|---|
| 기간이 지난 행을 지운다 | **세는 범위만 최근 창으로 좁힌다** | `hit_count = 0` 부분 인덱스만 더한다 | A 는 D50 의 기록을 없애고 지우는 일과 그 주기를 새로 들인다 — D51 의 `지우지 않는다` 를 뒤집는다. C 는 감사 실측에서 절반만 줄었다 — 집계가 여전히 원장 전부의 0건 행을 걷는다 |

### 구현에서 버린 것

| 안 | 버린 이유 |
|---|---|
| 창을 응답에 싣지 않고 문서에만 적는다 | 같은 수가 무엇을 세는지 응답만 봐서는 모른다. 창이 바뀌면 문서의 사본만 남는다 (Grok 판정) |
| 창을 Python 의 시계로 자른다 | `created_at` 은 DB 의 `now()` 로 찍힌다 — 두 시계가 어긋나면 경계가 흔들린다 |
| 창을 7일로 둔다 | 검색이 드문드문한 저장소에서 신호가 쉽게 사라진다 — 30일로 둔다 (Grok 판정) |
| 새 부분 인덱스를 더한다 | 창 집계는 기존 `(project, created_at DESC)` 의 범위로 걷는다 — 위 실측이 그 인덱스만으로 낸 값이다 |

### D83 이 닫지 않는 것

- **수가 줄 수 있다** — 0건 질의가 창 밖으로 나가거나 검색이 뜸해도 준다. 줄어든 수나 0 을 문서가 나아졌다는 뜻으로 읽을 근거는 없고,
  어떻게 읽을지는 정하지 않는다 (Grok 지적)
- **원장은 여전히 자란다** — 디스크와 백업 밖 데이터(D51)는 그대로다. 보존이 필요해지면 행을 지우는 결정이 따로 필요하다
- **창 안의 행이 많으면 집계도 그만큼 걷는다** — 비용은 원장 전체가 아니라 창 안의 행 수를 따른다
- **D65 의 좁아진 뜻은 그대로다** — 문서 벡터가 있으면 `search_docs` 의 0건은 필터가 집합을 비울 때뿐이다

## D84 — Q52 의 답: `POSTGRES_PASSWORD` 의 글자 제약을 그대로 두고, D16 의 변수 목록과 D80 의 암호 경로를 바꾸지 않는다 (2026-12-18 확정)

[open-questions.md](../docs/open-questions.md) V절 Q52 를 닫는다. **단계를 막지 않는다** — 열 단계는 이미 구현됐다.

| ID | 선택 | 결정 내용 | 닫은 질문 |
|---|---|---|---|
| D84 | A | 계약을 바꾸지 않는다. `POSTGRES_PASSWORD` 에 보장하는 글자는 D16 의 2026-12-18 주석이 적은 영문·숫자와 URI 의 unreserved 글자이고, 그 밖의 글자는 보장하지 않는다. compose 가 그 값을 DSN 들의 URL 안에 끼워 넣는 것(D16)과 러너가 `sillok_api` 의 암호를 `DATABASE_URL` 에서 얻는 것(D80)은 그대로다 | Q52 |

### 왜

compose 보간은 퍼센트 인코딩을 못 한다 — 그 사실과 글자마다 깨지는 꼴은 D16 의 2026-12-18 주석이 실측으로 갖는다.
풀려면 DSN 을 부품으로 받거나 암호를 DSN 밖에서 얻어야 하는데, 둘 다 D16 의 변수 목록이나 D80 이 닫은 길을 다시 연다.
이 스택은 운영자가 암호를 고르는 로컬 스택이다 — 고를 글자를 좁히는 비용이 D16·D80 을 다시 여는 비용보다 작다고 판단했다 (2026-12-18 사용자 결정, Grok 추천과 같음).

### D84 선택지

| A | B | C | 버린 이유 |
|---|---|---|---|
| **제약을 그대로 두고 적어 둔다** | DSN 을 부품 변수(호스트·사용자·암호)로 받아 앱이 인코딩해 조립한다 | 러너가 `sillok_api` 의 암호를 별도 변수에서 얻는다 | B 는 D16 의 변수 목록을 바꾸고, `DATABASE_URL` 하나로 붙는 호스트 실행(`sillok serve`)과 compose 의 길을 가른다. C 는 D80 이 `DSN 의 암호를 건다` 로 닫은 길을 다시 열고 같은 암호를 두 변수에 둔다 — 그래도 compose 가 URL 에 끼워 넣는 `DATABASE_URL` 은 그대로라 제약이 풀리지 않는다 |

### D84 가 닫지 않는 것

- **보장 밖 글자가 어떻게 깨지는지는 글자마다 다르다** — D16 주석의 실측이 아는 것의 전부다
- **미리 거절하지 않는다** — 게이트도 기동도 암호의 글자를 먼저 보지 않는다. 보장 밖 글자를 쓰면 D16 주석이 적은 꼴로 깨진다

## D85 — Q48 의 답: 배포 SKILL 의 해시는 제 값 12자리만 빼고 파일 전체를 덮는다. 줄 이름 `본문 해시` 는 그대로 둔다 (2026-12-19 확정)

[open-questions.md](../docs/open-questions.md) U절 Q48 을 닫는다. **단계를 막지 않는다** — 열 단계는 이미 구현됐다.

| ID | 선택 | 결정 내용 | 닫은 질문 |
|---|---|---|---|
| D85 | A | ① D63 의 해시 대상을 **파일 전체**로 넓힌다 — front matter(`name`·`description`·색인 키 넷) · H1 · 헤더 인용(원본 · 기준일 · 복사 규칙 · 상위 계약) · 해시 줄의 나머지 글과 자리 · 본문. 빼는 것은 해시 값 12자리뿐이고, 계산할 때 그 자리에 `000000000000` 을 둔다. 그 자리는 해시 줄의 값이다. 정규화는 D63 그대로다(줄 끝을 LF 로 — 홀로 있는 CR 도 — 맞추고 BOM 을 지운다). ② 줄 이름 `본문 해시` 는 바꾸지 않는다 — 사본과 사람이 찾는 글자다. 그 이름이 본문만 덮지 않는다는 것은 이 결정이 적는다. ③ 넓힌 계산과 그것을 지키는 검사와 새 해시 값은 같은 커밋에서 나간다(D63). ④ 사본을 든 사람이 대조하는 그 한 줄이 게이트가 검사한 줄이어야 한다 — **머리**(front matter · H1 · 헤더 인용 — GitHub 이 본문 위에 그리는 것)는 **정해진 틀**이고 게이트(검사 20 의 `SKILL_HEAD`)가 줄마다 맞춘다. 바뀌는 자리는 셋뿐이다 — `description`(완성형 한글 · 영숫자 · 공백 · `,` `.` `(` `)` `_` `·` `—` 만, 한글이 든 문장, 한글 · 영숫자로 시작하고 공백 아닌 글자로 끝나며 `해시` 없이), 헤더의 기준일, 해시 값 12자리. 해시는 틀의 해시 줄 `> 본문 해시: sha256:<소문자 16진 12자리> (게이트가 지킨다, D63)` 에서만 읽고, `본문 해시: sha256:` 은 파일에 한 번만 나온다. 머리의 글을 고치려면 틀을 같은 커밋에서 고친다 | Q48 |

### 왜

Q48 의 실측 그대로였다 — `description` 을 뜻이 반대인 문장으로, `name` 을 다른 이름으로, 헤더의 기준일을 바꿔도 게이트가 통과했다.
사본을 Agent Skills 로 싣는 로더가 시작할 때 읽는 것이 그 `name`·`description` 이라, 해시 줄이 같다는 대조가 그 둘을 보증하지 못했다.
해시가 품을 수 없는 것은 제 값뿐이라 그 12자리만 뺀다. 헤더(원본 · 기준일 · 복사 규칙)도 사본을 든 사람이 기대는 말이라 덮는다
(2026-12-19, 사용자가 권장안 채택을 맡겼다 — Grok 권장).
넓힌 게이트로 같은 셋을 하나씩 다시 바꾸니 셋 다 `본문 해시가 어긋난다` 로 실패했다(하네스 58c–58e).
해시 줄을 통째로 빼던 첫 판(#153 32d1cdc)은 다시 거짓 초록이 있었다 — 해시를 `description` 줄 끝으로 옮겨 찍으면 그 description 줄이
통째로 빠졌고, 해시 줄을 파일 끝으로 옮기거나 그 줄에 글을 더해도 통과했다(리뷰 실측). 값만 빼면 줄의 나머지 글과 자리도 대상이다(하네스 58g — 자리는 이제 ④ 의 틀이 먼저 묶는다).
④ 는 main 부터 있던 틈이다 — 게이트가 자리를 보지 않고 첫 일치만 읽어, 해시를 description 줄 끝 · 펜스 · HTML 주석 · 파일 끝 줄로
옮겨 찍으면 헤더에 해시가 없거나 헤더에는 같은 글자로 그려지는 흉내 줄(`해시\:` · NBSP · 풀어 쓴 한글 · `&#58;`)만 있어도 통과했다
(#153 2 · 3차 리뷰 실측). 처음에는 머리를 판정으로 좁혔다 — 글자 허용 목록, `해시` 금지, 헤더 구조, 백틱 짝. 그러나 리뷰마다 허용한 글자로
새 렌더 술수가 나왔다 — 참조 정의 title · 각주(4차), 수식과 TeX 주석 · math 펜스 · YAML 태그(5차), 줄을 넘는 코드 스팬(6 · 7차),
백틱을 먹는 자동 링크(8차). 모두 GitHub 렌더로 쟀다(하네스 58i–58zl). 머리는 배포용 고정 글이라 틀로 맞춘다 —
그러면 술수가 들어갈 자리가 description 하나로 줄고, 그 글자로는 해시 줄을 숨기거나 흉내 낼 수 없다(`:` · `[` · 백틱이 없다). 같은 PR 에 둔다 (Grok 판정 T).

### D85 선택지

| A | B | C | 버린 이유 |
|---|---|---|---|
| **제 값 12자리만 빼고 파일 전체를 덮는다** | 범위를 그대로 두고 front matter 가 밖이라는 것을 적는다 | 범위를 그대로 두고 front matter 를 대조하는 검사를 더한다 | B 는 Q48 이 잰 거짓 초록을 그대로 둔다 — 해시 줄의 대조가 `description` 을 보증하지 못한다. C 는 저장소 안에 front matter 를 대조할 둘째 원천이 없다 |

### 구현에서 버린 것

| 안 | 버린 이유 |
|---|---|
| 헤더 인용 블록을 통째로 뺀다 | 원본 · 기준일 · 복사 규칙도 사본을 든 사람이 기대는 말이다. Q48 이 잰 셋 중 하나가 기준일이었다 (Grok 판정) |
| 해시 줄을 통째로 뺀다 | 해시를 `description` 줄 끝으로 옮겨 찍으면 그 줄이 통째로 빠져 description 을 바꿔도 통과했다. 해시 줄의 자리도 대상이 아니었다 (#153 1차 리뷰 실측, Grok 판정) |
| front matter 의 `name`·`description` 두 키만 더한다 | 키가 늘 때마다(2026-12-10 의 `description` 처럼) 범위를 다시 정해야 한다 |
| 줄 이름을 바꾼다(`파일 해시` 등) | 사본과 사람이 찾는 글자가 바뀐다 — 이름은 두고 범위는 이 결정이 적는다 (Grok 판정) |
| 머리를 글자 허용 목록 · `해시` 금지 · 구조 · 백틱 판정으로 좁힌다 | 판정마다 허용한 글자로 새 렌더 술수가 나왔다 — 여덟 라운드 동안 닫히지 않았다(#153 3–8차 리뷰 실측). 고정 글은 틀로 맞추는 편이 닫힌다 (Grok 판정 T) |
| 계산 방식이 바뀐 것을 해시 줄에 표시한다 | 값이 바뀐 것만으로 사본은 한 번 다시 복사된다. 판 표시는 대조할 글자만 늘린다 |

### D85 가 닫지 않는 것

- **이미 건너간 사본은 한 번 어긋나 보인다** — 본문이 같아도 해시 줄의 값이 바뀌었다. 원본을 다시 복사하면 맞는다
- **원본의 `description` 이 맞는 말인지는 사람이 본다** — 해시는 사본이 원본과 같은지만 보증한다.
  본문에 없는 약속을 적은 `description` 의 첫 판은 #95 의 리뷰가 잡았다 — 그 일은 기계가 아니라 리뷰의 몫이다
- **대조는 여전히 사람이 한다** — D63 그대로다
- **머리 밖(본문)의 글은 흉내를 보지 않는다** — 헤더 인용 다음 빈 줄부터는 해시 줄처럼 그려지는 글이 있어도 게이트는 묻지 않는다. 사본을 든 사람이 대조하는 것은 머리의 그 한 줄이다
- **머리의 글은 틀이 묶는다** — 머리의 문구를 바꾸려면 검사 20 의 `SKILL_HEAD` 를 같은 커밋에서 고친다. 새 틀이 글을 숨기는 길을 여는지는 그 리뷰가 잰다
- **낡은 `description` 이 실제 선택을 얼마나 바꾸는지는 재지 않았다** — Q48 그대로다

## D86 — 임베딩 제공자를 부르는 코드를 걷어낸다 (2026-12-20 확정)

| ID | 선택 | 결정 내용 | 개정 대상 |
|---|---|---|---|
| D86 | B | ① 서비스는 임베딩 제공자를 부르지 않는다 — 질의 임베딩 · ingest 의 백필 패스 · `search_docs` 의 벡터 팔 · 키를 읽는 설정 · 런타임 의존성 `openai` 를 지운다. ② `search_docs` 는 키워드 팔 하나이고 `score` 는 그 목록 위의 RRF `1/(60+rank)` 다 — 키 없던 설치의 값과 순서가 그대로다. ③ 응답에서 `chunks_without_embedding`(`kb_status`) · `chunks_embedded` · `chunks_pending`(ingest)을 빼고, 새 run 은 `partial` 을 쓰지 않는다 — 그 상태는 백필 실패만 냈다. 옛 run 의 `partial` 행은 `last_ingest_at` 이 그대로 센다(텍스트 색인은 끝까지 갔다). ④ **스키마는 바꾸지 않는다** — 두 `embedding vector(1536)` 컬럼 · `vector` 확장 · `pgvector/pgvector` 이미지는 남고, 그것을 읽거나 쓰는 코드가 없다 | D2 · D16 · D31 · D32 의 `partial` · D33 의 벡터 팔 · D65 의 전제 |

### 왜

2026-09-26 에 OpenAI 계정이 막혔고 그 뒤로 서비스는 키 없이 — D2 가 정상이라고 적은 상태로 — 돌았다.
그동안 벡터 갈래의 코드(질의 임베딩 · 백필 · 벡터 팔 · 그 실패를 접는 길)와 그것을 지키는 검사는 **실행되지 않는 채로** 남아 있었다.
2026-12-20 에 소유자가 그 연동을 쓰지 않으니 코드를 지우라고 정했다. 지우는 순서와 범위는 Grok 과 함께 정했다(②–④).

- **②** — 한 목록 위의 RRF 는 순위의 단조 재표기다(D33 §7 이 이벤트에 쓰는 그것). 키가 없던 동안 벡터 팔은 늘 비어 있었으므로
  지금까지의 응답과 값이 같다. 원점수(`ts_rank`)로 바꾸면 응답의 뜻이 바뀌고 D33 이 버린 정규화 문제가 돌아온다
- **③** — 채우는 길이 없는 수는 상태를 말하지 않는다. `chunks_embedded` 는 늘 0 이고, `chunks_without_embedding` 은 `chunks` 로 다가갈 뿐이다
  (그 차이인 옛 벡터 행은 줄기만 한다) — 그런 수를 계약에 남기면 모델과 사람이 그것을 상태로 읽는다
- **④** — 마이그레이션은 기동마다 다시 돈다(D17). 컬럼과 확장을 지우는 문장을 그 파일들에 두는 것은 D34 의 `pg_trgm` 에서 버린 안 C 와 같은 모양이고,
  이미지를 바꾸는 것은 D18 의 digest 고정과 기존 볼륨의 판 문제를 함께 연다. 코드를 먼저 지우고 스키마는 따로 판정한다

### D86 선택지

| A | B | C | 버린 이유 |
|---|---|---|---|
| 코드를 두고 키 없는 상태로 계속 돈다 (2026-09-26 부터의 상태) | **코드 · 의존성 · 설정 · 응답 필드를 지우고 스키마는 둔다** | 코드와 함께 컬럼 · 확장 · 이미지까지 한 번에 지운다 | A 는 실행되지 않는 코드와 검사를 계속 지킨다 — 소유자가 버렸다. C 는 기동마다 다시 도는 파일에 `DROP` 을 두고 DB 이미지를 바꾸는 일을 코드 정리에 묶는다 |

### D86 이 닫지 않는 것

- **스키마의 임베딩 흔적** — `kb_chunks.embedding` · `kb_events.embedding` · `vector` 확장 · DB 이미지. → **D87 이 남기기로 닫았다.**
  컬럼은 NULL 이거나 예전 값을 그대로 들고 있고, 아무 응답도 그것을 싣지 않는다
- **임베딩을 다시 들이는 일** — 새 결정이다. 제공자 · 차원 · 재색인 · 실패의 모양을 다시 정한다(D2 · D31 · D33 의 근거가 출발점이다)
- **`pg_trgm`** — 임베딩과 무관하다. D34 그대로 선언만 남는다
- **D65 의 결정** — 전제는 사라졌지만 `대신할 것을 만들지 않는다` 는 그대로다. AND 재현율은 여전히 계측하지 않는다 (D96 이 한 번 재고 AND 를 걷었다)
- **열린 Q 를 만들지 않았다.** 소유자가 고른 값이다

## D87 — 스키마의 임베딩 흔적을 지우지 않는다 (2026-12-20 확정)

| ID | 선택 | 결정 내용 | 개정 대상 |
|---|---|---|---|
| D87 | A | D86 이 남긴 `kb_chunks.embedding` · `kb_events.embedding`(둘 다 `vector(1536)`) · `001` 의 `CREATE EXTENSION vector` · DB 이미지 `pgvector/pgvector:pg16`(D18 의 digest 고정)을 **그대로 둔다.** 마이그레이션에 `DROP` 을 더하지 않고 `001`·`002` 도 고치지 않는다. 서비스는 계속 그것을 읽지도 쓰지도 않는다(D86) — 원장 덤프(`--data-only --table=kb_events`)의 `COPY` 열 목록에는 늘 NULL 인 `embedding` 이 계속 실린다 | 없음 — D86 의 `닫지 않는 것` 첫 항목을 닫는다 |

### 왜

- **옛 원장 덤프가 복원되지 않는다** — 2026-12-20 에 운영자 호스트의 `~/sillok-backup/` 에 있던 원장 덤프 넷이 모두 `COPY public.kb_events (…, payload, embedding, created_at, created_by)` 다.
  `kb_events.embedding` 을 지운 스키마에 그 덤프를 [operations.md](../docs/operations.md)의 복원 절차대로 넣으면
  `column "embedding" of relation "kb_events" does not exist` 로 멈추고 0행이다 — 컬럼이 있으면 53행이 그대로 돌아온다(2026-12-20 실측, pg16 + 그 덤프).
  원장은 Git 에 원본이 없는 유일한 데이터다. 지우려면 복원 절차가 덤프를 고쳐 써야 하는데, 그것은 되돌릴 수 없는 데이터에 손을 대는 절차를 하나 더 두는 일이다
- **마이그레이션에 파괴적 문장을 둔다** — 적용 이력이 없으므로(D17) 지우는 문장은 기동마다 다시 읽힌다. D81 의 카탈로그 가드로 감싸면 실제로 지우는 것은 처음 한 번이지만,
  그래도 D34 가 `004` 에 적은 규칙 "파괴적 문장을 넣지 않는다"(`006` 도 같은 까닭으로 `UPDATE` 를 두지 않았다) 를 처음 깨는 파일이 되고, D34 가 `pg_trgm` 에서 버린 안 C(기동마다 도는 `DROP EXTENSION`)의 모양이다 —
  덤프 사정 위에 그것을 얹을 이득이 없다
- **얻는 것이 재지지 않는다** — `kb_events.embedding` 은 한 번도 채워진 적이 없다(D34). `kb_chunks.embedding` 의 옛 값은 텍스트가 바뀐 문서의 청크를
  재색인이 지우고 다시 넣을 때 사라지고, 바뀌지 않은 문서의 것은 `RULES_VERSION` 이 오를 때까지 남는다(D31 · D71) — 아무 응답도 싣지 않는다(D86). NULL 컬럼은 행마다 null 비트 하나다. HNSW 인덱스는 처음부터 없다(D33)
- 이미지를 공식 `postgres:16` 으로 바꾸면 D18 의 digest 고정을 다시 열고, 확장이 깔린 채 만들어진 볼륨이 그 이미지에 없는 pgvector 라이브러리를 가리키게 된다 —
  위 이유로 컬럼이 남으면 그 타입을 주는 확장도 남아야 하므로 이미지만 바꿀 길도 없다

판정은 Grok 과 함께 했다 — A, 그리고 덤프 사실 하나로 B 를 버리기에 충분하다는 것.

### D87 선택지

| A | B | C | D | 버린 이유 |
|---|---|---|---|---|
| **스키마 · 확장 · 이미지를 그대로 두고 이 결정으로 닫는다** | 컬럼 · 확장 · 이미지를 다 지운다 — `001`·`002` 를 고치고 `008` 에 `DROP` 을 두고, 복원 절차가 옛 덤프에서 `embedding` 을 걷어 내고, 이미지를 바꾼다 | `kb_chunks.embedding` 만 지운다(재생성 가능, 덤프에 없다) | 닫지 않고 D86 의 항목으로 남긴다 | B 는 옛 덤프의 복원을 깨거나 원장 덤프를 고쳐 쓰는 절차를 요구하고, 기동마다 도는 `DROP` 을 둔다. C 는 확장과 이미지를 그대로 둬야 해서 얻는 것이 없이 두 표의 모양만 갈라 놓는다. D 는 다음 감사가 같은 물음을 다시 연다 |

### D87 이 닫지 않는 것

- **임베딩을 다시 들이는 일** — 여전히 새 결정이다(D86). 그때 컬럼의 차원 · 확장 · 인덱스를 다시 판정한다
- **덤프 형식을 바꾸는 일** — 덤프가 열 목록을 싣는 한 이 컬럼은 계약의 일부다. 덤프 형식을 바꾸면 그때 이 결정을 다시 본다
- **열린 Q 를 만들지 않았다.** 소유자가 판정을 맡겼고 Grok 과 함께 정했다

## D88 — 문서는 원격 기본값 브랜치의 커밋 트리에서 읽는다. 작업 트리의 파일을 열지 않는다 (2026-12-21 확정)

[open-questions.md](../docs/open-questions.md) W절 Q53 을 D89 · D90 과 함께 닫는다. **단계를 막지 않는다** — 열 단계는 이미 구현됐다.

| ID | 선택 | 결정 내용 | 개정 대상 |
|---|---|---|---|
| D88 | B | ① 색인 · `get_file` · `save_doc` 의 원천은 **커밋 트리의 blob** 이다. 대상 커밋은 `refs/remotes/origin/HEAD` → `origin/main` → `origin/master` → (원격 `origin` 이 없으면) `HEAD` 가운데 처음 있는 것이고, 이름이 아니라 SHA 를 기록한다. 다른 ref 를 고르는 손잡이는 두지 않는다. `origin` 은 있는데 셋 다 없으면(받아 온 적이 없거나 기본값 브랜치가 다른 이름이다) `HEAD` 로 물러서지 않고 run 이 `failed` 다 — 사유는 고칠 길(`git fetch origin` · `git remote set-head origin -a`)을 싣는다. ② 나열은 `git ls-tree -z` 로 `docs`·`adr` 아래와 뿌리 한 층을 읽고, 경로 · `.md` · D47 목록은 지금 규칙으로 판정한다. 모드 `100644`·`100755` 는 문서, `120000` 은 `symlink`, `160000` 은 새 사유 `submodule` 이다. 서브모듈도 링크처럼 그 경로와 그 아래의 행을 지우지 않는다(D30 §1). 자기 색인 대조(`scripts/check-index-parity.mjs`)는 대상 커밋 대신 체크아웃한 `HEAD` 를 스캔 함수에 직접 넘긴다 — 검증 도구의 일이고, CLI · HTTP 에는 손잡이가 없다. ③ blob 바이트는 `git cat-file --batch` 로 읽고, 그 바이트가 정규화 입력 · `get_file` 창의 원본 · `save_doc` 의 현재 본문이다. ④ `kb_ingest_runs.commit_sha` 는 그 run 의 커밋이고, `kb_documents.commit_sha` 는 그 행을 마지막으로 쓴 run 의 커밋이다. `source_mtime` 은 그 커밋의 committer 시각이다 — 둘은 언제나 짝으로 바뀐다. D71 의 판만 낡은 재작성도 행을 쓰는 것이라 둘을 그 run 의 것으로 바꾸고, `content_hash` · `indexed_at` 은 그대로 둔다. 판이 낡지 않았고(`rules_version >= RULES_VERSION`) 본문이 같은데 행의 커밋이 N(그 run 의 커밋)의 조상이 아니면(빈 값 · 버려진 기록 · `force` 로 되돌린 기록 · 이 저장소에 없는 커밋 — 없는 커밋은 조상이 아닌 것으로 보고 run 을 실패시키지 않는다) 둘만 N 의 것으로 바꾸고 `content_hash` · `indexed_at` · 청크는 그대로 둔다 — 버려진 커밋은 새 클론에 없고 gc 가 지워, 그대로 두면 그 행을 열 수 없다. 이것도 `files_changed` 에 세지 않는다. 판이 낡은 행은 커밋과 무관하게 D71 재작성이 먼저다 — 청크도 다시 만든다. `RULES_VERSION` 을 4 로 올려 첫 run 이 스캔이 받아들인 모든 행의 커밋을 채운다(D71). ⑤ `get_file` · `save_doc` 은 행의 `commit_sha` 에서 그 경로의 blob 을 읽는다 — 이 PC 에 그 커밋이 없거나 행의 `commit_sha` 가 비었으면(D88 전의 행) `NOT_FOUND` 다. 커밋은 있는데 그 경로가 없으면 `get_file` 은 `NOT_FOUND`, `save_doc` 은 D41 의 부재다(행의 커밋은 그 경로를 읽은 run 의 것이라 정상 경로에서는 생기지 않는다). 경로가 있는지는 그 커밋의 **트리**(`ls-tree`)로 가른다 — 부재는 `ls-tree` 가 성공하고 그 경로가 없을 때뿐이다 — 트리를 읽지 못했거나(트리 필터 부분 클론) 트리에는 있는데 blob 을 이 PC 가 갖지 않았으면(부분 클론) 둘 다 `NOT_FOUND` 다. `cat-file` 은 blob 이 없는 것과 경로가 없는 것을 같은 실패로 답한다(실측). ⑥ git 은 인자 배열로만 부르고 자격 증명 프롬프트와 지연 fetch 를 끈다 — `GIT_TERMINAL_PROMPT=0` · `GCM_INTERACTIVE=never` · `GIT_NO_LAZY_FETCH=1` · 빈 `GIT_ASKPASS` · `SSH_ASKPASS_REQUIRE=never`(askpass 창도 띄우지 않는다, PR #164 리뷰), fetch 는 표준 입력을 닫고 제어 터미널을 떼고 시한(D90 ①)이 지나면 프로세스 묶음째 끊는다. 저장된 자격 증명 helper 는 그대로 쓴다(비공개 원격을 받으려면 필요하다. → 2026-12-23 D99 ① — 저장소 설정에 적힌 helper 는 아니다). git 이 없거나 저장소가 아니거나 커밋이 없거나 그 커밋의 트리를 읽지 못하면(트리 필터 부분 클론) run 은 그 사유로 `failed` 다. ⑦ 뿌리는 workspace(`SILLOK_WORKSPACE` · `--workspace` · 요청의 `workspace`)를 git 최상위로 올린 것이다 — `serve` · `ingest` · `mcp` 가 같다. 경로는 그 뿌리 기준이고(D30 §1), D37 의 같은 나무 판정도 올린 뒤에 한다. Git 저장소가 아니면 올리지 않고 ingest 는 ⑥ 으로 `failed` 다 | D30 §2 의 `source_mtime` 과 해시가 같으면 쓰지 않는 규칙 · D30 §3 의 빈 `commit_sha` · D36 의 `openat` 걸음 · D41 의 현재 본문 · D70 ③ · D71 ② 의 `source_mtime` 과 쓰지 않는 규칙 |

### 왜

2026-12-20·21 에 이 저장소를 실제로 쓰려는 조건(여러 프로젝트 · 번갈아 쓰는 PC 둘 이상 · 주 사용자는 AI · Windows·macOS·Linux)으로 다시 쟀다. 막힌 곳이 셋이었다.

- **Windows 에서 바로 돌지 않는다** — 호스트의 `sillok ingest` 가 D70 ③ 의 플래그 검사에서 `failed` 로 끝났다. 원천 코드의 POSIX 전용 호출은 D36 의 걸음 하나였다
- **PC 마다 같은 문서의 바이트가 다르다** — `core.autocrlf=true` 로 클론한 작업 트리에서 D9 문서의 바이트가 blob 과 하나도 같지 않았다. D30 의 정규화가 해시는 맞추지만 `get_file` 의 `offset` 은 원본 바이트라 PC 마다 다른 자리를 가리킨다
- **나무가 다르면 한 DB 를 같이 쓸 수 없다** — D66 의 색인 파괴는 같은 project 에 서로 다른 작업 트리가 들어온 것이 원인이었다. 작업 트리는 PC 마다 · 브랜치마다 · 커밋하지 않은 수정마다 다르다

커밋 트리는 셋을 함께 푼다. blob 은 OS 와 체크아웃 설정에 매이지 않고, 같은 SHA 는 어느 PC 에서나 같은 바이트이며, 파일을 열지 않으니 OS 별 방어 코드가 필요 없다.
같은 날 이 저장소에서 쟀다 — 기본값 브랜치의 D9 문서를 `cat-file --batch` 로 읽은 바이트가 `git show` 와 모두 같았고 바이트에서 다시 계산한 blob OID 도 모두 같았다.
작업 트리가 없는 bare 클론에서도 같은 결과였다 — 작업 트리를 열지 않는다는 증거다. 링크(`120000`)와 서브모듈(`160000`)은 모드로 갈렸고,
최상위 `adr` 가 링크인 트리는 `docs/`·`adr/` 접두 필터에 걸리지 않아 뿌리 항목을 따로 판정해야 했다(②).

D30 §3 이 `commit_sha` 를 비운 까닭은 "해시하는 것은 디스크의 내용인데 붙이는 것은 커밋된 내용의 이름" 이었다. 이제 해시하는 것이 그 커밋의 blob 이라 그 까닭이 사라졌다.
행의 커밋을 "마지막으로 쓴 run" 의 것으로 두는 것은 "바뀐 것이 없으면 쓰지 않는다"(D30)를 지키기 위해서다 — 행의 커밋의 blob 은 해시하고 청크한 것과 **정규화한 텍스트가 같다**. 커밋만 새로 찍은 행(④)은 청크가 옛 blob 에서 나왔으므로 원본 바이트(CRLF · BOM)는 다를 수 있다.
`get_file` 이 run 의 커밋이 아니라 행의 커밋에서 읽는 것은, 실패한 run 이 일부 행을 앞질러 고쳤어도 검색과 원문이 같은 커밋의 같은 정규화 텍스트를 보게 하려는 것이다(Grok 판정).

### D88 선택지

| A | B | C | 버린 이유 |
|---|---|---|---|
| D36 의 걸음을 Windows 로 옮긴다 — 재분석 지점을 거절하고 핸들의 신원을 비교한다 | **커밋 트리의 blob 을 읽는다** | 세 OS 모두 Docker 로 돈다 | A 는 OS 마다 보안 코드를 두고, 작업 트리가 PC 마다 달라 공유 색인이 뒤바뀌는 문제는 그대로다. C 는 스택 하나가 메모리를 수 GB 쥐고 "Docker 없이" 라는 조건에 어긋난다 |

### D88 이 받아들이는 대가

- **기본값 브랜치에 머지되기 전의 문서 변경은 보이지 않는다** — 커밋하지 않은 수정도, 다른 브랜치의 수정도 색인 · `get_file` · `save_doc` 에 나타나지 않는다
- **원문은 다음 색인까지 행의 커밋에 머문다** — `save_doc` 의 `base_hash` 는 행의 커밋 내용의 해시다. 기본값 브랜치가 앞서 나가도, 거기서 문서가 지워져도 다시 색인하기 전까지는 색인한 내용이 기준이고 `exists: true` 다. 검색이 돌려준 조각과 원문이 같은 정규화 텍스트를 보는 값이다 — 커밋만 새로 찍은 행(④)은 원본 바이트(CRLF · BOM)까지 같다고 말하지 않는다
- **`get_file` 은 그 PC 에 행의 커밋과 그 blob 이 있어야 한다** — 세션 시작의 fetch(D90)가 대개 채운다. 얕은 클론에서 옛 커밋을 가리키는 행, 부분 클론에서 받지 않은 blob 은 `NOT_FOUND` 이고 이유는 서버 로그에만 남긴다. 얕은 클론의 그런 행(D30 §1 로 건너뛴 행은 빼고 — 아래)은 run 이 돌면 고쳐진다 — 이 저장소에 없는 커밋은 조상이 아닌 것으로 보아 N 으로 다시 찍는다(④). 자동 색인의 빠른 끝(D89)은 run 을 하지 않으므로 고치지 않는다. 손으로 부른 ingest 도 D89 ② 의 가드를 지나야 한다 — S 도 이 PC 에 없으면 `unknown-base` 로 건너뛴다 — `git fetch --unshallow origin` 뒤에 다시 돌리면 진행한다. S 가 이 PC 에 있어도 얕게 가져온 기록(`fetch --depth`)이 S 와 N 을 잇지 못하면 앞으로 간 커밋도 `diverged` 로 건너뛴다 — `git fetch --unshallow origin` 뒤에 다시 돌리면 진행한다(PR #163 리뷰 실측)
- **git 이 PATH 에 있어야 한다** — Docker 이미지에 `git` 을 넣고 시스템 gitconfig 로 `/workspace` 를 `safe.directory` 로 건다. 코드는 `safe.directory` 를 걸지 않는다
- ingest 는 부분 클론에서 읽을 blob 이 없으면 네트워크로 가지 않고(`GIT_NO_LAZY_FETCH=1`) 그 경로와 함께 `failed` 다(→ 2026-12-23 D98 ① — 그 문서만 `blob-missing` 으로 빠진다) — `get_file` · `save_doc` 은 같은 경우에 `NOT_FOUND` 다(⑤). 막는 것은 git 판에 기댄다 — 이 변수를 모르는 git 은 그 blob 을 `origin` 에서 받아 온다
- 링크 · 서브모듈로 건너뛰어 남긴 행(D30 §1)은 다시 쓰지도 커밋을 새로 찍지도 않는다 — 그 커밋이 버려진 기록이거나 이 PC 에 없거나 D88 전의 빈 값이면 그 경로가 다시 문서가 되어 색인될 때까지 그 행은 `NOT_FOUND` 다. 그 행의 판이 낡았으면(`rules_version < RULES_VERSION`) 낡은 채 남으므로 그런 행이 있는 project 는 D89 의 빠른 끝이 서지 않고 세션마다 run 이 돈다(바뀌는 것은 없다)
- `git worktree` 로 만든 작업 디렉터리를 컨테이너에 마운트하면 `.git` 파일이 가리키는 호스트 경로를 컨테이너가 풀지 못한다 — 저장소를 열지 못했다는 사유로 `failed` 다. 마운트는 주 클론이어야 한다

### D88 이 바꾸지 않는 것

- D9 의 세 경로 · D30 의 정규화와 해시 · 청크 · 삭제 판정 · D47 목록 · D36 의 4000자 창과 strict 디코드 · D41 의 "정규화하지 않는다"
- D30 §1 — 링크로 건너뛴 경로와 그 아래의 행은 지우지 않는다. 최상위 `docs`·`adr` 가 링크여도 같다
- D70 ② — 이름이 유니코드로 담기지 않는 문서 경로는 run 을 실패시킨다(→ 2026-12-23 D98 ① — 그 문서의 실패다). `not-regular` 는 Git 트리에 생기지 않지만 사유 목록에는 남긴다
- D78 — UNC·장치 경로인 `workspace` 는 git 을 부르기 전에 거절한다

## D89 — 한 DB 를 여러 PC · 여러 저장소가 같이 쓴다. 색인은 커밋 순서로만 앞으로 간다 (2026-12-21 확정)

| ID | 선택 | 결정 내용 | 개정 대상 |
|---|---|---|---|
| D89 | A | ① 같은 DSN 을 여러 인스턴스가 같이 써도 된다 — 원천은 커밋이고(D88) 아래 순서 가드가 D66 의 색인 파괴를 막는다. ② 같은 project 의 `commit_sha` 가 있는 마지막 `ok` run 의 커밋을 S(D88 전의 run 은 S 가 아니다), 새로 색인할 커밋을 N 이라 할 때, D32 의 advisory 락 **안에서** 위부터 판정한다: `force` 면 진행 · 그 project 의 행에 이 프로그램보다 큰 `rules_version` 이 있으면 건너뜀 `outdated-software` · S 가 없으면 진행 · S = N 이면 진행(자동 색인은 아래 빠른 끝. → 2026-12-24 D105 — 자동 색인은 이 판정을 지난 다음 크기의 합계도 본다) · S 가 이 저장소에 없으면 건너뜀 `unknown-base` · S 가 N 의 조상이면 진행 · N 이 S 의 조상이면 건너뜀 `behind` · 그 밖은 건너뜀 `diverged`. ③ 건너뜀은 run 행을 만들지 않는다. 응답은 `status: "skipped"` · 새 필드 `skip_reason` · `run_id: null` · `commit_sha: N` 이고 CLI 는 사유를 stderr 한 줄에 쓰고 0 으로 끝난다. ④ `sillok ingest --force` 와 `POST /v1/ingest` 의 `force: true` 가 가드를 건너뛴다 — 두 얼굴에 같이 둔다(D20). `force` 가 `null` 이면 없는 것이고, 그 밖의 불리언이 아닌 값은 `VALIDATION` 이다. ingest 의 거절은 모르는 키(D69) → `workspace`(D78 → D37) → `project` 형식(D25 · D75) → 라벨(⑤) → `force` 순으로 본다. ⑤ 인스턴스는 자기 라벨(D90) 하나만 연다 — `get_file` · `save_doc` 은 요청의 `project` 가 라벨과 다르면 `NOT_FOUND` 이고, ingest 는 `VALIDATION`(CLI 는 종료 코드 `1`)이다. 라벨이 없는 인스턴스(D90 ③)는 둘 다 `NOT_FOUND` 이고 ingest 는 `VALIDATION` 이다. `search_docs` · `search_events` · `save_event` · `get_event` · `event_stats` · `kb_status` 는 지금처럼 어느 project 든 받는다 — 원장과 검색 색인은 공유가 목적이다 | D66 의 `같은 DSN 에 api 만 여럿 두지 않는다` · D37 · D69 의 ingest 키 · D32 의 응답 상태와 종료 코드 |

### 왜

D66 이 같은 DSN 을 막은 근거는 셋이었다 — 색인 파괴 · 검색과 원문의 분열 · 동시 최초 마이그레이션의 `UniqueViolation`.

- **색인 파괴**는 같은 project 에 서로 다른 나무가 번갈아 들어온 것이다. 이제 나무는 커밋이고, 가드가 옛 커밋 · 모르는 커밋 · 갈라진 기록을 건너뛴다. 남은 것은 앞으로 가는 run 뿐이다
- **검색과 원문의 분열**은 `get_file` 이 행과 다른 나무를 연 것이다. 이제 `get_file` 은 행의 커밋에서 읽는다(D88 ⑤) — 다른 PC 의 인스턴스도 같은 바이트를 본다
- **동시 최초 마이그레이션**은 D80 러너의 advisory 락이 이미 줄 세운다

`diverged` 를 진행이 아니라 건너뜀으로 두는 것은 fetch 에 실패한 PC 의 낡은 `origin/main` 이 다시 쓴 기록(force push)을 되돌리는 길을 막기 위해서다. 의도한 재작성은 `force` 로 한다(Grok 판정).
`outdated-software` 는 새 판이 쓴 색인을 옛 판이 옛 규칙으로 덮는 것을 막는다. 이 가드가 없는 옛 판은 막지 못한다 — 모든 PC 를 같은 판으로 올리는 것이 운영 규칙이다.
건너뜀이 run 행을 만들지 않는 것은 `kb_ingest_runs` 의 상태 집합과 "마지막 `ok` run" 판정을 그대로 두기 위해서다.

**S = N 의 빠른 끝.** 자동 색인(D90)만, 그리고 둘이 함께 참일 때만 run 없이 `up-to-date` 로 끝난다(→ 2026-12-23 D102 ⑤ 가 셋째 조건을 더한다 — `origin` 을 아는 run 이면 색인의 주인도 안다) —
그 project 의 가장 최근 run(상태 불문)이 N 에서 끝난 `ok` 이고, 그 project 의 모든 행이 이 프로그램의 `RULES_VERSION` 이다. 링크 · 서브모듈로 건너뛰어 남긴 행(D30 §1)도 센다 — 판정은 스캔 없이 행만 본다.
그 뒤 실패한 run 이 행을 고쳤을 수 있고, 판이 오른 행은 다시 만들어야 하기 때문이다(Grok 판정). 손으로 부른 ingest 는 S = N 이어도 run 을 돈다.

Grok 과 닫힌 물음으로 판정했다 — 이 순서는 `force` 없이 색인을 **마지막 `ok` run 의 커밋보다** 오래된 커밋으로 되돌리지 않는다.
실패한 run 이 앞질러 쓴 행은 그 기준이 아니다 — S 와 N2 사이의 N1 run 이 그 행을 N1 로 다시 쓸 수 있다. 그것은 D32 의 "실패한 run 이 남긴 상태" 이고, 다음 `ok` run 이 앞으로 맞춘다.

### D89 선택지

| A | B | C | 버린 이유 |
|---|---|---|---|
| **커밋 순서 가드를 두고 DSN 공유를 허용한다** | D66 그대로 — PC 마다 · 저장소마다 스택 전체 | 가드 없이 마지막 run 이 이긴다 | B 는 PC 둘 이상을 번갈아 쓰면 기억이 PC 마다 갈린다 — 원장(`kb_events`)도 함께 갈린다. C 는 fetch 를 못 한 PC 하나가 공유 색인을 옛 커밋으로 되돌린다 |

### D89 이 받아들이는 대가

- **같은 라벨을 쓰는 다른 저장소는 먼저 색인한 쪽이 이긴다** — 뒤엣것은 `unknown-base` 로 건너뛴다. 라벨이 겹치면 `SILLOK_PROJECT`(D90)로 가른다
- → **2026-12-23 D102**: 포크는 S 를 품고 있어 건너뛰지 않고 색인을 가져갔다. 두 `origin` 을 알면 커밋보다 먼저 비교하고 사유는 `other-origin` 이다
- → **2026-12-23 D98 ④**: S 는 마지막 `ok` 또는 `partial` run 의 커밋이다. 이 절의 "마지막 `ok` run" 은 그렇게 읽는다. 빠른 끝은 여전히 `ok` 만 본다
- `unknown-base` 는 먼저 `git fetch`(얕으면 `--unshallow`)를 한다. 대개 그것으로 풀리고, 받아 오지 않은 PC 에서 `force` 는 공유 색인을 그 PC 의 옛 커밋으로 되돌린다(PR #163 리뷰). 받아 온 뒤에도 남으면 라벨이 겹친 다른 저장소(`SILLOK_PROJECT`)인지 다시 쓴 기록(`force`)인지 사람이 가린다. `diverged` 는 사람이 보고 `force` 를 줘야 풀린다

## D90 — `sillok mcp` 가 뜨면 그 저장소를 가져와 색인한다. 라벨은 저장소에서 유도한다 (2026-12-21 확정)

| ID | 선택 | 결정 내용 | 개정 대상 |
|---|---|---|---|
| D90 | A | ① `sillok mcp` 는 마이그레이션 뒤(→ 2026-12-24 D104 — DB 에 닿지 못했으면 먼저) stdio 를 바로 섬기고, 백그라운드에서 `git fetch --quiet --no-tags origin`(시한 20초, 실패해도 계속. → 2026-12-23 D99 — 저장소 설정에 모르는 키가 있으면 하지 않는다. → 2026-12-24 D103 — 이어서 `origin/HEAD` 를 원격의 기본값 브랜치로 옮긴다) → 대상 커밋(D88) → 가드(D89) → (→ 2026-12-24 D105 — 실리는 크기의 합계를 보고) ingest 를 한 번 돈다. 결과는 stderr 한 줄이고, 락에 걸리면 건너뛴다. 도구는 그 결과와 무관하게 응답한다. ② workspace 를 git 최상위로 올리는 규칙은 D88 ⑦ 이다 — 기본 `.` 이면 현재 디렉터리의 저장소 뿌리다. Git 저장소가 아니면 자동 색인이 꺼진다. ③ 인스턴스의 라벨은 `SILLOK_PROJECT`, 없으면 `remote.origin.url` 의 마지막 성분(끝의 `/` 를 떼고 `/` · `\` · `:` 로 자른 마지막 조각)에서 `.git` 을 떼고 **소문자로 접은 것**, `origin` 이 없으면 최상위 디렉터리(저장소가 아니면 workspace 디렉터리) 이름을 소문자로 접은 것이다 — 저장소가 아니어도 라벨은 있고 ingest 는 D88 ⑥ 의 `failed` 다. D25 · D75 검증을 통과하지 못하면 **라벨이 없는 인스턴스**다 — 자동 색인이 꺼지고 D89 ⑤ 가 그 인스턴스의 `get_file` · `save_doc` · ingest 를 막는다. `SILLOK_PROJECT` 로 푼다. (→ 2026-12-24 D108 — `SILLOK_PROJECT` 로 준 값도 소문자로 접는다.) ④ 새 환경변수 둘 — `SILLOK_PROJECT`(빈 값) · `SILLOK_AUTO_INGEST`(빈 값, `0` 이면 끔). ⑤ `sillok ingest` 의 `--project` 는 선택이고 기본값은 라벨이다. `POST /v1/ingest` 의 `project` 는 지금처럼 필수다 — 기본값은 사람이 치는 얼굴의 편의이고, 값은 두 얼굴 모두 라벨과 같아야 한다(D89 ⑤) | D5 · D16 의 변수 목록 · D19 의 CLI 계약(`ingest --project` 필수) |

### 왜

주 사용자는 AI 세션이고, 사람이 색인을 잊으면 AI 가 낡은 문서를 본다. 세션이 뜨는 순간이 "지금 이 PC 가 그 저장소를 쓴다" 는 가장 확실한 신호다.
stdio 를 먼저 섬기고 뒤에서 도는 것은 fetch 나 색인이 세션 시작을 막지 않게 하려는 것이다. 자격 증명을 묻는 원격에서도 git 이 프롬프트로 멈추지 않는다(D88 ⑥).
`serve` 는 자동 색인을 하지 않는다 — 떠 있는 서버의 색인 진입점은 지금처럼 CLI 와 `POST /v1/ingest` 다(D20).

라벨을 소문자로 접는 것은 원격 이름(`xzawed/Sillok`)과 이 저장소의 문서 · 원장이 써 온 라벨(`sillok`)을 갈라지지 않게 하려는 것이다.
~~D25 는 `project` 의 대소문자를 구분한다 — 유도한 값만 접고, `SILLOK_PROJECT` 와 `--project` 로 직접 준 값은 그대로 쓴다.~~
→ **D108 (2026-12-24)**: 직접 준 값도 접는다.

### D90 선택지

| A | B | C | 버린 이유 |
|---|---|---|---|
| **세션 시작에 뒤에서 fetch · 색인** | 사람이 `sillok ingest` 를 돌린다(지금) | 주기적으로 도는 감시 프로세스 | B 는 잊으면 낡는다 — 주 사용자가 AI 다. C 는 늘 켜진 프로세스를 PC 마다 둬야 하고 세 OS 의 서비스 등록이 따로다 |

### D90 이 닫지 않는 것

- 세션 중에 기본값 브랜치가 움직이면 다음 세션까지 색인이 따라가지 않는다 — 손으로 `sillok ingest` 를 돌린다
- **열린 Q 를 남기지 않았다.** Q53 은 D88 · D89 · D90 이 함께 닫는다

## D91 — Q54 의 답: 세 OS 에서 네이티브로 도는 작업을 CI 에 둔다. 워크플로는 둘이다 (2026-12-22 확정)

[open-questions.md](../docs/open-questions.md) W절 Q54 를 닫는다. **단계를 막지 않는다.**
**D74 ① 의 `워크플로 하나` 를 개정한다.** D74 의 나머지(증거 명령 하나 · 기대 본문 · 엄격 모드 · 필수 검사 `evidence`)는 그대로다.
**D76 의 접는 부류(`XX000` 하나)에 `54000` 을 더한다** (⑤). D76 의 나머지(파싱 문장 하나 · 고정 문구 · 원장에 남기지 않음)는 그대로다.

> **2026-12-23 D97 이 ① 을 넓혔다** — 경로 목록에 `.claude-plugin/**` 이 들고, 스모크가 플러그인 매니페스트의 명령으로 서버를 한 번 더 띄운다.

| ID | 선택 | 결정 내용 | 개정 대상 |
|---|---|---|---|
| D91 | A | ① `.github/workflows/native.yml` 이 코드(`src` · `tests` · `migrations` · `pyproject.toml` · `uv.lock` · `.python-version` · `.gitattributes` · `scripts/native_smoke.py` · 그 워크플로)를 바꾼 PR 마다 Windows · macOS · Linux 러너에서 Docker 없이 돈다 — Postgres 17 과 pgvector 를 깔고 `sillok migrate` → pytest 전체(DB 검사 포함 — DB 검사가 skip 되면 그 단계가 실패한다, Q26 과 같은 판정 문자열) → `scripts/native_smoke.py`(임시 저장소 → `sillok ingest` → `sillok mcp` stdio 의 `initialize` · `search_docs` · `get_file` · 자동 색인 한 줄). ② 작업 이름은 `native` 다 — `evidence` 를 쓰지 않는다. ③ 증거 명령을 나열하지 않는다. D74 의 증거는 그대로 `evidence.yml` 이 돈다. 워크플로 파일은 작업 트리에도 index 에도 그 둘뿐이고(`scripts/evidence.test.mjs` S5 · S8), `native.yml` 에는 `evidence` 라는 낱말이 주석 밖에 없다(S9 · S10). ④ `native` 를 필수 상태 검사로 걸지는 소유자가 정한다 — 경로 필터 때문에 돌지 않는 PR 이 있다. ⑤ D76 의 파싱 문장에서 난 `54000`(`program_limit_exceeded` — psycopg 의 `ProgramLimitExceeded`, 하위 클래스가 없어 `54001` 등은 섞이지 않는다)도 `VALIDATION` `query could not be parsed` 다. 그 문장은 질의 하나만 처리하므로 그 한도 초과는 질의의 것으로 본다(D76 과 같은 입장 — 보장은 아니다, D76 이 닫지 않는 것) | D74 ① 의 `워크플로 하나` · D76 의 접는 부류 |

### 왜

D88–D90 은 Windows · macOS · Linux 에서 Docker 없이 돈다고 약속했다. 그것을 재는 곳이 없었다 — 손은 Windows 하나이고,
CI(D74)는 ubuntu 에서 컨테이너 검사를 돈다. macOS 는 아무도 돌리지 않았다.
처음으로 Windows 에서 DB 검사까지 네이티브로 돌리자 실패 스물셋이 나왔다(2026-12-22 실측). 대부분 검사 쪽 결함이었다 —
Windows 의 `write_text` 가 줄 끝을 CRLF 로 바꿔 커밋했고, NTFS 가 만들 수 없는 이름(`nul` · 줄바꿈 · 제어 문자)을 파일로 만들었다.
하나는 제품 결함이었다 — Postgres 17 은 D76 의 질의를 다른 부류(`54000`, `tsquery is too complex`)로 던져 `INTERNAL` 500 이었다.
D76 은 접는 부류를 `XX000` 하나로 적었으므로 계약을 고친 뒤 코드를 고친다(⑤). `54001` 등 형제 부류는 그대로 `INTERNAL` 이다(단위 검사가 맞춘다).
Supabase 의 새 프로젝트가 17 이다. 그래서 러너의 Postgres 는 17 이고, 16 은 컨테이너 증거가 계속 돈다.

D74 가 워크플로를 하나로 묶은 까닭은 증거 단계가 두 벌이 되는 갈라짐이었다. `native` 는 증거 단계를 나열하지 않고 다른 일을 한다 —
그 걱정은 그대로 막힌다. 같은 이름의 작업이 둘이면 필수 검사가 어느 결과를 볼지 흐려지므로 이름을 가른다.
경로 필터는 비용이다 — 비공개 저장소에서 macOS · Windows 러너의 분은 몇 배로 센다. 문서만 바꾼 PR 은 돌지 않는다.

### D91 선택지

| A | B | C | 버린 이유 |
|---|---|---|---|
| **둘째 워크플로 `native.yml`** | `evidence.yml` 에 OS 매트릭스를 더한다 | 손으로만 잰다 | B 는 D74 의 기대 본문(한 줄 규칙, S4)을 깨고 증거와 네이티브 검사를 한 작업에 섞는다. C 는 macOS 를 잴 손이 없다 |

### D91 이 닫지 않는 것

- ~~`native` 를 필수 검사로 거는가 (④ — 소유자의 결정)~~ — 소유자가 2026-12-22 에 걸지 않기로 정했다. 머지 전에 그 PR 의 `native` 가 초록인지 손으로 본다
- 러너의 Postgres 는 17 하나다. 15 이하와 18 은 재지 않는다
- S9 · S10 은 YAML 이 낱말을 만드는 길을 다 막지 않는다 — 주석 밖의 글자 그대로의 낱말, 이스케이프 · 줄 이음 철자,
  허용 목록 밖의 식 줄(주석 아닌 줄에 `${{` 가 있으면 그 줄 전체가 목록에 있어야 한다)을 막는다. D74 처럼 본문 전체를 맞추지 않는 까닭은 `native.yml` 이 OS 마다 설치 단계를 고쳐 가야 하는 파일이라서다

## D92 — Q55 의 답: PC 는 Service 의 DSN 하나만 든다. 스키마는 도장으로 확인하고, 적용은 주인이 업그레이드 때 한다 (2026-12-22 확정)

[open-questions.md](../docs/open-questions.md) W절 Q55 를 D93–D95 와 함께 닫는다. **단계를 막지 않는다.**
**D17 의 `serve 기동 시 bind 전에 적용` 과 D80 의 `migrate`·`serve`·`mcp` 가 뜰 때 적용한다를 Service 전용(③)에서 개정한다** — 그 PC 는 적용하지 않고 도장만 읽는다.
적용 이력을 두지 않는 방식(D17 · D81 머리)은 그대로다 — 러너는 여전히 모든 파일을 멱등으로 다시 돈다. 도장은 이력이 아니라 이 DB 가 어느 번호까지 왔는지를 적은 수 하나다.

| ID | 선택 | 결정 내용 | 개정 대상 |
|---|---|---|---|
| D92 | A | ① 마이그레이션 `008` 이 도장 표 `kb_schema(id, version)` 를 만든다 — `id` 는 참 하나만 받는 기본 키라 행은 하나뿐이다. `sillok_service` 에는 `SELECT` 만 준다. ② 러너는 모든 파일을 적용하고(D80 이면 Service 의 역할을 넣고 잰 뒤) 주인의 연결에서 문장 하나로 도장을 찍는다 — 없으면 넣고 있으면 `version` 을 표의 값과 러너가 아는 가장 큰 마이그레이션 번호 중 큰 것(`GREATEST`)으로 둔다. 문장 하나라 러너 둘이 겹쳐도 낮아지지 않는다. ③ `SILLOK_MIGRATION_DATABASE_URL` 이 비었고, `DATABASE_URL` 의 로그인 역할(`session_user` — 세션의 `current_user` 는 역할 설정 `role` 로 바뀔 수 있다)이 superuser 가 아니고, `sillok_service` 의 권한을 상속하며(`pg_has_role(session_user, 'sillok_service', 'USAGE')` — 묶음이 아직 없으면 상속하지 않는 것으로 본다. 없는 역할에 그 함수는 오류이므로 부르기 전에 거른다), `public.kb_events` 가 없거나 그 표의 주인이 아니면(로그인 역할이 주인 역할 그 자체가 아니면 — 주인을 상속하는 것으로는 주인이 아니다) **Service 전용**이다. 구성원 자격(`MEMBER`)으로 가르지 않는다 — Supabase 에서는 표의 주인(`postgres`)이 묶음의 직접 구성원이되 상속하지 않는다(PG16 부터 역할을 만든 쪽에 주는 자격, 2026-12-22 실측). 판정 질의는 이름 공간을 `pg_catalog` 로 묶고 돈다(D80). ④ Service 전용의 `serve`·`mcp` 는 적용하지 않는다. 제 연결에서, 이름 공간을 `pg_catalog` 로 묶은 채 도장을 읽고 잰다 — 그 역할이 D80 의 확인(`_service_role_problems` — 묶음 말고 어떤 역할의 구성원이거나 무엇의 주인이거나 CREATE 를 가지거나 원장 둘(`kb_events` · `kb_query_logs`)에 읽기·더하기 밖의 권한을 가지거나 묶음을 남에게 줄 권리(`ADMIN OPTION` — 묶음의 구성원 자격을 다른 역할에 주면 원장을 그쪽에 연다. 마이그레이션은 주지 않는다. 두 DSN 의 러너도 역할을 넣은 뒤 같은 확인으로 본다, PR #168 1·2차 리뷰)를 가지면 걸린다. 주인을 상속하게 된 Service 의 역할도 여기서 멈춘다)에 걸리거나, 세션의 `current_user` 가 로그인 역할과 다르거나, 원장 둘(`kb_events` · `kb_query_logs`)과 그 시퀀스 · 도장 표에 이 판의 마이그레이션 파일이 묶음에 준 것 밖의 권한을 가지거나(늘 — 이 셋의 묶음 권한을 바꾸는 변경은 ⑦ 이 모든 PC 를 올린 뒤로 미룬다), 도장이 이 판의 번호와 같을 때 나머지 `kb_` 표·시퀀스에 그 밖의 권한을 가지거나(도장이 더 크면 새 판이 준 권한을 이 판이 모른다) — 대조는 권한마다 컬럼 권한과 남에게 줄 권리(`WITH GRANT OPTION` — 마이그레이션은 주지 않는다)까지이고 서버가 아는 권한을 다 본다(PG17 의 `MAINTAIN` 처럼 판에 따라 있는 것은 그 서버에 있을 때만) —, 도장과 상관없이 `public` 의 `kb_` 표·시퀀스에 표의 주인과 `sillok_service` 밖의 권한(D94 가 걷는 것)이 남아 있거나, `public` 밖에 `kb_` 표가 있으면(D80 의 러너가 적용 전에 보는 것) 종료 코드 1 이다. 도장이 없거나 제 판보다 작으면 선언 대조 전에 아래 문구로 멈춘다 — 새 판의 선언과 옛 도장의 권한이 다른 것은 권한 문구가 아니라 업그레이드로 풀린다. 잴 것이 다 통과하면 도장으로 가른다 — 표의 `version` 이 제 것 이상이면 뜨고(크면 stderr 에 한 줄), 표·행이 없거나 작으면 "`sillok migrate` 를 주인의 DSN(`SILLOK_MIGRATION_DATABASE_URL`)과 함께 한 번 돌린다" 로 종료 코드 1 이다. ⑤ Service 전용에서 `sillok migrate` 는 적용을 시도하지 않고 같은 문구로 종료 코드 1 이다. ⑥ 그 밖(superuser · 묶음을 상속하지 않는 역할 · `kb_events` 의 주인 역할 그 자체)은 D80 그대로다 — 그 DSN 으로 적용한다. 역할 하나와 두 DSN 의 러너도 도장을 찍는다(②) — Compose 와 혼자 쓰는 호스트는 지금처럼 뜰 때 적용한다. ⑦ **이미 있는 마이그레이션 파일은 만들어지는 스키마를 바꾸지 않고만 고친다**(D81 의 락을 피하는 DO 블록처럼). 스키마를 바꾸는 변경은 새 번호의 파일로 온다 — 도장은 번호만 본다. 새 파일이 원장 둘 · 그 시퀀스 · 도장 표의 묶음 권한을 바꾸거나 새 피부여자에게 `kb_` 의 권한을 주면 옛 판의 확인(D80 · ④)이 그 권한을 모르고 멈춘다 — 그런 변경은 모든 PC 를 먼저 올린 뒤에 한다. 닫지 않는 것 — 묶음의 다른 구성원(주인이 `GRANT sillok_service TO …` 로 넣은 역할)은 재지 않는다. 그것은 주인의 행위이고 묶음을 줄 권리가 없는 Service 의 DSN 으로는 생기지 않는다 | D17 의 `bind 전에 적용` · D80 의 세 진입점 적용 (둘 다 Service 전용에서만) · D80 의 역할 확인(묶음을 줄 권리를 더한다) |

### 왜

2026-12-21 에 Supabase(서울, PG17)를 공유 원장으로 걸어 쟀다(Q55). `sillok mcp` 는 뜰 때마다 러너를 돌린다 — 역할을 나누면(D80) PC 마다 표의 주인 DSN 을 둬야 하고,
주 사용자인 에이전트가 그 설정 파일을 읽는다. 주인의 DSN 을 가진 에이전트는 원장을 비울 수 있다. D80 이 요청의 권한을 줄인 까닭이 PC 의 설정 파일에서 다시 열린다.
소유자는 PC 에 Service 의 DSN 하나만 두기로 정했다(2026-12-22, 선택지 A). 그러면 뜨는 쪽이 스키마를 고칠 수 없으니 최신인지 알 길이 필요하다 —
러너는 적용 이력이 없고 파일을 다 다시 돌아서 무엇이 적용됐는지 모른다. 도장은 그 한 가지만 답한다.

모드를 구성원 자격으로 가르려던 첫 안은 Grok 이 짚었고 실측으로 확인했다 — Supabase 의 `postgres` 는 `sillok_service` 와 `sillok_api` 의 직접 구성원이다(ADMIN, 상속 없음).
그 안이면 주인이 영영 적용하지 않는다. 같은 DB 에서 `pg_has_role(…, 'sillok_service', 'USAGE')` 는 `postgres` 거짓 · `sillok_api` 참이었다. 둘째 조건을 "주인을 쓸 수 있는가"(`USAGE`)로 두면
Service 의 역할이 실수로 주인을 상속하게 됐을 때 적용 쪽으로 빠져 아무 검사도 받지 않는다(PR #166 2차 리뷰) — 그래서 주인 그 자체인지만 본다. 그런 역할은 Service 전용으로 남아 ④ 가 멈춘다.
Service 의 역할 세션에서 `relacl` · `pg_shdepend` 를 읽을 수 있고 `public` · DB 에 CREATE 가 없었다(Supabase, 2026-12-22 실측) — ④ 는 그 연결로 잰다.
상속을 보는 것은 `kb_events` 가 없는 DB 에서도 Service 의 DSN 이 적용으로 빠지지 않게 하려는 것이다(PR #166 리뷰) — 그 PC 는 도장이 없어 멈추고 할 일을 알린다.
도장에 파일 내용의 해시를 함께 두려던 안도 버렸다 — 같은 번호에서 옛 판의 러너가 옛 해시를 다시 쓰면 판정이 뒤집힌다(Grok). 번호만 보고, 옛 파일의 뜻을 바꾸지 않는다는 규칙(⑦)을 둔다.
Service 전용 기동이 스스로 재는 것(④)은 걷기(D94)가 이제 주인의 적용 때만 돌기 때문이다 — 그 사이에 누가 `anon` 에 원장을 열거나 `sillok_service` 에 원장의 `DELETE` 나 도장의 `UPDATE` 를 더 주면,
다음 업그레이드까지 아무 PC 도 모른다(Grok · PR #166 리뷰). 원장 둘 밖의 `kb_` 표에 더 준 것도 같다 — 그래서 이 판의 파일이 묶음에 준 권한 전체와 대조한다(Grok 2차).
원장 둘 · 그 시퀀스 · 도장 표 밖의 대조는 도장이 이 판과 같을 때만 한다 — 새 판의 파일이 새 표에 준 권한을 옛 판은 모르니, 늘 대조하면 한 PC 의 업그레이드가 나머지를 모두 세운다(PR #166 3차 리뷰, 버린 안의 "표의 번호가 제 것보다 크면 멈춘다" 와 같은 꼴).
로그인 역할로 가르는 것은 역할 설정 `role` 로 세션이 주인이 되는 Service 의 역할이 적용 쪽으로 빠지지 않게 하려는 것이다(3차 리뷰).
멈추면 주인이 `sillok migrate` 로 걷는다 — 묶음에 더 준 것은 사람이 거둔다.

### D92 선택지

| A | B | C | 버린 이유 |
|---|---|---|---|
| **PC 에는 Service 의 DSN 만 — 도장을 읽고, 적용은 주인이 한 번** | 두 DSN 을 모든 PC 에 둔다(D80 그대로) | 역할 하나(주인)만 쓴다 | B 는 주인의 권한이 모든 PC 와 에이전트에게 열린다. C 는 D80 의 보호(원장은 지우지 못한다)가 Supabase 에서 사라진다. A 의 대가는 업그레이드 때 한 PC 에서 `sillok migrate` 를 한 번 더 돌리는 손이다 |

### 구현에서 버린 것

| 안 | 버린 이유 |
|---|---|
| `sillok_service` 의 구성원이면 Service 전용 | 표의 주인이 묶음의 직접 구성원인 DB(Supabase — 위 실측)에서 주인이 적용하지 않는다 |
| 둘째 조건을 "주인을 쓸 수 있는가"(`pg_has_role(…, 주인, 'USAGE')`)로 둔다 — 2판 | 주인을 상속하게 된 Service 의 역할이 적용으로 빠져 검사 없이 뜬다(PR #166 2차 리뷰) |
| `kb_events` 가 있을 때만 Service 전용을 따진다 | 표가 없는 DB(빈 DB · 잘못 가리킨 DB 이름)에서 Service 의 DSN 이 적용으로 빠진다 — `public` 에 남이 CREATE 할 수 있으면 갈라진 원장의 주인이 된다(PR #166 리뷰) |
| 도장에 번호와 파일 해시를 둔다 | 같은 번호의 옛 러너가 옛 해시를 다시 써 판정이 뒤집힌다. 번호와 ⑦ 의 규칙으로 갈음한다 |
| 표의 값을 읽고 큰 값을 계산해 쓴다 | 러너 둘이 같은 값을 읽고 낮은 쪽이 나중에 쓰면 낮아진다(PR #166 리뷰). 문장 하나(`GREATEST`)로 쓴다 |
| `COMMENT ON TABLE kb_events` 에 도장을 둔다 | 바꿀 때 원장에 `ShareUpdateExclusiveLock` 을 잡아 다른 PC 의 `INSERT` 와 부딪친다. 도장 표는 그 표만 잡는다 |
| 표의 번호가 제 것보다 크면 멈춘다 | 한 PC 의 업그레이드가 아직 받지 않은 다른 PC 를 모두 세운다. 마이그레이션은 더하기만 한다(D17) — 한 줄 남기고 뜬다 |

### D92 가 닫지 않는 것

- **옛 프로그램이 새 스키마에서 뜻이 같게 돈다는 보장** — 더하기만 하는 마이그레이션(D17)과 ⑦ 에 기댄다. 새 컬럼에 기본값이 없거나 트리거가 옛 쓰기의 뜻을 바꾸면 깨진다 — 그런 변경은 그때 결정한다
- **업그레이드를 누가 언제 하는가** — 사람의 일이다. 멈춘 PC 의 문구가 할 일을 알린다
- **처음 적용 전(`sillok_service` 가 아직 없는 DB)의 Service 의 DSN** — ③ 이 거짓이라 적용을 시도한다. 그 역할은 러너가 만드는 것이라(D80) 정상 경로에는 없다. 손으로 미리 만든 역할이 `public` 에 CREATE 를 가지면 갈라진 원장의 주인이 된다 — Supabase 의 `public` 에는 `PUBLIC` 의 CREATE 가 없었다(2026-12-22 실측)
- **도장이 제 판보다 큰 동안의 빈 곳** — 그 PC 는 원장 둘 · 그 시퀀스 · 도장 표 밖의 `kb_` 표·시퀀스(`kb_documents` · `kb_chunks` · `kb_ingest_runs` 와 그 시퀀스)에 묶음에 더 준 권한을 모른다. 주인의 다시 적용도 묶음의 권한은 걷지도 재지도 않으니(D94 ⑤), 그 빈 곳은 새 판의 Service 전용 PC 가 뜰 때에만 닫힌다. 남의 권한과 바깥 표는 늘 잰다
- **주인이 적용하는 도중의 옛 판 PC** — 파일마다 따로 커밋하고(D94) 도장은 끝에 찍는다. 새 파일이 새 `kb_` 표에 묶음 권한을 준 뒤 도장을 찍기 전에(또는 중간 파일에서 실패해 그대로 남으면) 옛 판의 PC 는 도장이 제 판과 같아 그 권한을 "선언 밖" 으로 보고 멈춘다 — 주인의 적용을 끝낸 뒤 다시 띄운다
- **`sillok_service` 를 상속하는 주인** — 표가 있으면 주인 조건으로 적용한다. 표가 없는데 주인이 묶음을 상속하면 Service 전용으로 멈춘다 — 상속을 거두고 다시 띄운다. 주인 역할의 구성원으로 적용하던 배치(로그인 역할 ≠ 표의 주인)도 그 로그인이 묶음을 상속하면 Service 전용이다

## D93 — Q55 의 답: Supabase 풀러의 사용자 이름에서 역할 이름을 떼고, 붙은 역할이 그 이름인지 잰다. Supabase 의 트랜잭션 모드 포트에는 붙지 않는다 (2026-12-22 확정)

[open-questions.md](../docs/open-questions.md) W절 Q55 를 D92 와 함께 닫는다. **D80 의 `DATABASE_URL 의 역할` — DSN 의 사용자가 곧 역할 이름 — 을 개정한다.**

| ID | 선택 | 결정 내용 | 개정 대상 |
|---|---|---|---|
| D93 | A | ① `grant_service` 가 Service 의 역할로 다루는 이름은 `DATABASE_URL` 의 사용자다 — 다만 그 DSN 의 호스트가 하나이고 `.pooler.supabase.com` 으로 끝나며(대소문자를 가리지 않는다) 사용자에 `.` 이 있으면 마지막 `.` 앞이다(Supavisor 의 `<역할>.<프로젝트 ref>` 꼴). 그 밖의 호스트(직접 주소 · 전용 풀러 · 로컬)에서는 사용자 그대로다. ② D80 의 거절(러너의 역할과 같음 · superuser)은 뗀 이름으로 판정한다 — `postgres.<ref>` 를 Service 의 DSN 으로 주면 `postgres` 라 거절된다. ③ 커밋 뒤 그 DSN 으로 붙어 `current_user` 가 그 이름인지 잰다 — 다르면 `RoleRefused` 다. D80 은 `current_database` 만 봤다. ④ 호스트가 `.supabase.com` 또는 `.supabase.co` 로 끝나고(대소문자를 가리지 않는다) 그 호스트의 포트가 `6543` 인 DSN 으로는 러너도 Service 도 붙지 않는다(`ConnectionFailed`, 세션 모드 포트 `5432` 를 쓰라는 문구) — Supavisor 의 트랜잭션 모드와 전용 풀러(`db.<ref>.supabase.co:6543`)가 그 포트다. 호스트가 여럿이면 libpq 처럼 포트와 짝짓는다 — 세션 advisory 락(D32 · D80)과 세션의 `SET`(D80 · D81)이 트랜잭션마다 다른 백엔드로 흩어진다 | D80 의 `DATABASE_URL 의 역할` |

### 왜

2026-12-21 Supabase 실측에서 러너가 풀러의 사용자 `sillok_api.<ref>` 를 역할 이름으로 그대로 만들었고, 그 DSN 으로는 붙지 못했다 — 풀러는 `.<ref>` 를 떼고 `sillok_api` 로 붙인다.
같은 풀러로 `sillok_api` 가 붙자 `current_user` 는 `sillok_api` 였다(2026-12-22 실측). 접미사를 주인의 DSN 에서 유도하는 안은 Grok 이 짚었다 —
주인이 직접 주소로 붙으면 떼지 못하고, Service 의 DSN 이 `postgres.<ref>` 이면 떼고 나서야 주인과 같아진다. 그래서 떼는 것은 Service 의 DSN 의 호스트로 정하고, 주인과의 비교는 뗀 뒤에 한다.
`current_user` 확인은 떼는 규칙이 틀렸을 때(다른 풀러의 다른 꼴) 엉뚱한 역할을 넣고 뜨지 않게 한다.
④ 는 2026-12-22 에 같은 풀러의 두 포트로 쟀다 — `6543` 에서 한 연결의 문장이 다른 연결이 트랜잭션을 쥔 사이 다른 백엔드로 갔고, 그 연결이 잡은 세션 advisory 락을 그 연결이 풀지 못해 락이 남았다.
`5432` 에서는 같은 백엔드였고 풀렸다. 남으면 그 project 의 ingest 가 영영 `IngestLocked` 이고, 둘이 다른 백엔드에서 함께 잡으면 순서 가드(D89)가 경쟁에 열린다(PR #166 리뷰).

### D93 선택지

| A | B | C | 버린 이유 |
|---|---|---|---|
| **Service 의 DSN 호스트가 Supabase 풀러일 때만 뗀다 + `current_user` 확인** | 역할 이름을 새 환경변수로 받는다 | 주인의 DSN 에서 접미사를 유도한다 | B 는 PC 마다 값을 하나 더 두고, DSN 과 어긋날 길을 연다. C 는 위의 두 실패가 있다 |

### D93 이 닫지 않는 것

- **다른 풀러의 사용자 이름 꼴과 모드** — Supabase 풀러 하나만 안다. 다른 꼴은 ③ 이 멈추고, Supabase 밖의 트랜잭션 모드 풀러는 막지 않는다
- **전용 풀러의 `6543`** — Supabase 문서의 꼴로 막는다. 재지 않았다 — 직접 주소의 이름이 이 PC 에서 풀리지 않았다(D95)
- **환경으로만 준 호스트·포트(`PGHOST` · `PGPORT`)** — ④ 와 D95 ② 는 DSN 에 적힌 호스트·포트만 본다. Supabase 는 DSN 에 적는다
- **③ 이 멈추면 넣은 역할이 남는다** — 로그인 · DSN 의 암호 · 묶음의 구성원 자격째다. `current_user` 는 그 DSN 으로 붙어야 알 수 있어 커밋 뒤에만 잰다. 문구가 그 이름을 알리고, 지우는 것은 사람의 일이다

## D94 — Q55 의 답: 원장 표와 시퀀스에서 주인과 묶음 밖의 권한을 파일의 트랜잭션 안에서 걷는다 (2026-12-22 확정)

[open-questions.md](../docs/open-questions.md) W절 Q55 를 D92 와 함께 닫는다. **D80 의 `권한을 빼는 변경은 REVOKE 문장이 필요하고 그 결정은 ADR 에 먼저 적는다` 에 따른 문장이다.**

| ID | 선택 | 결정 내용 | 개정 대상 |
|---|---|---|---|
| D94 | A | ① 러너는 마이그레이션 파일마다 **그 파일의 트랜잭션 안에서**, 파일을 적용한 뒤 `public` 의 `kb_` 표·시퀀스에 표의 주인과 `sillok_service` 말고 누가(`PUBLIC` 포함, 컬럼 권한 포함) 권한을 가졌는지 카탈로그로 재고, 있으면 `REVOKE ALL … FROM <그들> CASCADE` 로 걷는다. 표 단위 `REVOKE ALL` 은 컬럼 권한도 걷고, 다시 준 권한의 사슬은 `CASCADE` 가 걷는다(PG17 실측). 없으면 문장을 내지 않는다(D81 — 재기동은 쓸데없이 락을 청하지 않는다). 재는 질의의 함수·카탈로그는 `pg_catalog.` 를 붙여 부른다 — 파일은 `search_path = public` 으로 돈다(D80). ② 역할 하나 모드에서도 같다. ③ 다 적용한 뒤 남은 것이 있으면 `MigrationFailed` 로 멈춘다 — 주인이 아닌 grantor 가 준 권한은 주인의 `REVOKE` 가 닿지 않는다. ④ 운영자가 일부러 준 권한(읽기 전용 보고 역할 등)도 적용할 때마다 걷힌다 — 원장 표의 권한으로 닿는 길은 `sillok_service` 의 구성원과 주인뿐이다. ⑤ `sillok_service` 의 권한은 걷지 않는다 — 더 준 것은 확인이 막는다: 원장 둘(`kb_events` · `kb_query_logs`)은 D80 의 확인이(두 DSN 이면 러너가), Service 전용 PC 는 원장 둘 · 그 시퀀스 · 도장 표는 늘, 나머지 `kb_` 표·시퀀스는 도장이 제 판과 같을 때 이 판의 선언과 대조해 D92 ④ 가. ⑥ 적용과 적용 사이에 생긴 남의 권한은 Service 전용 PC 가 뜰 때 재고 멈춘다(D92 ④) — 걷는 것은 주인의 다음 적용이다 | — |

### 왜

Supabase 는 `postgres` 가 `public` 에 만드는 표·시퀀스에 기본 권한으로 `anon` · `authenticated` · `service_role` 에게 전부를 준다 —
2026-12-21 실측에서 셋이 모든 `kb_` 표에 `DELETE` · `TRUNCATE` 를 가졌다. 지금은 꺼 둔 Data API 만이 그 길을 막는다. 켜지면 공개 키를 가진 누구나 원장을 비우거나 검색에 가짜 글을 넣는다.
적용마다 끝에 한 번 걷기만 하면 새 표를 만든 파일의 트랜잭션이 끝난 순간부터 걷기까지 열려 있고, 그 사이 다음 파일이 실패하면 걷기에 닿지 않는다(Grok) — 그래서 같은 트랜잭션 안이다.
기본 권한 자체는 고치지 않는다 — 그 DB 의 다른 표에도 걸린 소유자의 설정이다.

### D94 선택지

| A | B | C | 버린 이유 |
|---|---|---|---|
| **파일마다 그 트랜잭션 안에서 걷는다** | 적용이 끝난 뒤 한 번 걷는다 | 기본 권한(`ALTER DEFAULT PRIVILEGES`)을 고친다 | B 는 커밋과 걷기 사이가 열린다. C 는 그 DB 의 Sillok 밖 표까지 바꾸고, 이미 있는 표에는 걸리지 않는다 |

### D94 가 닫지 않는 것

- **원장 밖 객체의 권한** — `public` 의 `kb_` 표·시퀀스만 본다. Sillok 은 다른 객체를 만들지 않는다(확장은 `001`)
- **`kb_` 접두사를 다른 앱과 같이 쓰는 DB** — 이름으로 가르므로 다른 앱의 `public.kb_…` 표도 Sillok 의 것으로 본다 — 적용이 그 권한을 걷고 Service 전용 PC 는 멈춘다(D92 ④). Sillok 의 DB(Supabase 프로젝트)는 Sillok 만 쓴다
- **`service_role` 의 `BYPASSRLS`** — 권한이 없으면 RLS 를 넘어도 표에 닿지 못한다. RLS 는 쓰지 않는다
- **누가 원장 표 위에 만든 뷰 · 함수** — 뷰의 권한은 표의 ACL 밖이라(단순 뷰는 바탕 표를 뷰 주인의 권한으로 고친다) 걷지 않는다. Sillok 은 뷰를 만들지 않는다

## D95 — Q55 의 답: Supabase 호스트에는 동봉한 루트로 인증서를 끝까지 검증한다 (2026-12-22 확정)

[open-questions.md](../docs/open-questions.md) W절 Q55 를 D92 와 함께 닫는다.

| ID | 선택 | 결정 내용 | 개정 대상 |
|---|---|---|---|
| D95 | A | ① Supabase 의 루트 인증서(`Supabase Root 2021 CA`, 2031-04-26 만료)를 패키지에 넣고 SHA-256 지문을 검사가 고정한다. ② DSN 의 호스트가 모두 `.supabase.com` 또는 `.supabase.co` 로 끝나고(대소문자를 가리지 않는다), DSN 에 `sslmode`·`sslrootcert` 가 없고, 환경에 `PGSSLMODE`·`PGSSLROOTCERT` 가 없으면(빈 값도 있는 것이다) 러너와 Service 의 모든 연결에 `sslmode=verify-full` 과 그 파일을 더한다. 넷 중 하나라도 있으면 아무것도 더하지 않는다 — 그 사이의 우선은 libpq 의 것이다(DSN 의 값이 환경을 이긴다). ③ 다른 호스트는 손대지 않는다 — Compose 의 `db` 는 TLS 가 없다. ④ Windows 에서 동봉한 루트의 경로에 ASCII 밖 글자가 있으면(사용자 폴더가 한글 등) libpq 가 그 파일을 열지 못한다(2026-12-22 실측) — 그때는 그 파일의 8.3 짧은 경로가 ASCII 이면 그것을 주고(복사 없이 그 파일의 ACL 그대로), 아니면 붙지 않고 그 파일을 본인만 쓸 수 있는 ASCII 경로의 폴더에 복사해 `PGSSLROOTCERT` 로 주고 `PGSSLMODE=verify-full` 을 두라고 알린다(② 의 "정한 것이 이긴다" — `C:\` 바로 아래처럼 남이 쓸 수 있는 폴더는 그 파일을 바꿔 검증을 속인다, 3차 리뷰). 시스템 코드페이지가 UTF-8 인 Windows 는 재지 않았다 — 거기서는 거절이 지나칠 수 있고 우회는 같다. 사본을 공유 폴더(`ProgramData`)에 두는 안은 다른 로컬 사용자가 그 폴더를 먼저 차지하거나 파일을 바꿔치울 수 있어 버렸다(PR #167 2차 리뷰) | — |

### 왜

libpq 의 기본(`prefer`)은 암호화하지만 인증서를 검증하지 않는다 — 길목에서 가로챈 쪽이 DSN 의 암호와 원장을 본다.
2026-12-21 실측에서 시스템 루트(`sslrootcert=system`)로는 검증이 실패했다 — Supabase 의 서버 인증서는 Supabase 자체 루트로 서명돼 있다.
Supabase 가 배포하는 루트(`prod-ca-2021.crt`)와 연결이 보여 준 루트의 지문이 같았고, 그것으로 `verify-full` 이 통과했다(풀러 `5432` · `6543`, 2026-12-22 Service 역할로도).
사람이 PC 마다 인증서 파일을 받아 두는 일은 잊힌다 — 주 사용자가 AI 이고 편리가 먼저다(소유자 조건).

### D95 선택지

| A | B | C | 버린 이유 |
|---|---|---|---|
| **동봉 + Supabase 호스트일 때만 자동 `verify-full`** | 사용자가 DSN 에 `sslrootcert` 를 적게 안내한다 | 원격 호스트가 `verify-full` 이 아니면 거절한다 | B 는 잊으면 조용히 검증 없이 돈다. C 는 TLS 없는 Compose 의 `db` 와 다른 원격 DSN 을 깨뜨린다(Grok) |

### D95 가 닫지 않는 것

- **루트의 교체** — 2031-04-26 에 만료된다. Supabase 가 루트를 바꾸면 동봉 파일과 지문을 함께 바꾼다 — 지문 검사가 그 변경을 보이게 한다
- **직접 주소(`db.<ref>.supabase.co`)** — ② 가 같이 걸지만 재지 못했다. 2026-12-22 에 이 PC 에서 그 이름이 풀리지 않았다(A · AAAA 둘 다)
- **Supabase 밖의 원격 호스트** — 검증하지 않는다. DSN 에 `sslmode=verify-full` 을 적어 쓴다
- **반쯤 적은 설정** — 넷 중 하나만 적어도 아무것도 더하지 않는다. 그 뒤는 libpq 가 정한다 — 파일 경로의 `sslrootcert` 만 적으면 기본 `prefer` 로 돈다 — 호스트 이름을 보지 않고, 실패하면 암호화 없이 다시 붙는다(`sslrootcert=system` 하나만이면 libpq 16+ 가 스스로 `verify-full` 이다). 적으려면 `sslmode=verify-full` 과 함께 적는다

## D96 — Q56 의 답: 키워드 질의는 조사·어미를 떼고 낱말 머리로 맞추며, 질의 무게의 45% 를 덮는 행만 낸다 (2026-12-22 확정)

[open-questions.md](../docs/open-questions.md) W절 Q56 을 닫는다. **단계를 막지 않는다.**
**D33 의 `search_docs` 파서(`plainto_tsquery` 의 AND)와 순위, D34 의 `search_events` 파서를 연산자 없는 질의에서 개정하고,
D65 의 `AND 재현율은 계측하지 않는다` 를 닫는다.** D14(`simple`)는 그대로다 — 스키마 · 마이그레이션 · 도장(D92)이 바뀌지 않아 옛 판의 PC 와 같은 색인을 읽는다.

| ID | 선택 | 결정 내용 | 개정 대상 |
|---|---|---|---|
| D96 | C | ① **낱말** (→ 2026-12-23 D101 — 꼬리 목록과 한 자가 남는 자리의 규칙 · 2026-12-26 D112 — 영어 기능어) — `plainto_tsquery('simple', query)` 가 읽는 렉심이다(D33 의 파서 · 사전 그대로 — 연산자를 읽지 않는다. 구현은 같은 렉심을 내는 `to_tsvector` 에서 꺼낸다). 렉심마다 끝의 한글 조사·어미를 고정 목록에서 가장 긴 것부터 하나 떼고, 세 번까지 되풀이한다 — 떼면 아무것도 남지 않는 꼬리는 건너뛰고 더 짧은 꼬리를 보며, 남는 것이 `으` 로 끝나면 떼지 않는다. 떼면 한글 한 자가 남는 한 자 꼬리는 `은` · `는` · `을` · `를` · `에` · `와` · `엔` · `랑` 만 뗀다 — `평가` 는 `평` 이 되지 않는다. 의문사 목록(`어떻게` · `왜` · `무엇` …)에 든 꼴이 되면 더 떼지 않는다. 의문사와 꼬리만으로 된 렉심은 빼되 다 빠지면 둔다 — 파서는 코드 스팬 · 경로 · 버전 뒤의 조사를 따로 낸다. 명사이기도 한 `인가` · `하나` · `이란` · `인지` 는 꼬리만이어도 남긴다. 같은 낱말은 하나로 접는다. 낱말은 머리 일치 렉심(`'낱말':*`)으로 맞춘다. 꼬리와 의문사의 목록은 코드의 상수가 소유한다. ② 접은 낱말이 열여섯을 넘으면 `VALIDATION` `query has more than 16 terms` 다(D50 — 원장에 남지 않는다). ③ **무게** — 낱말 하나의 무게는 `ln((N+1)/(df+0.5))` 이다. `N` 은 그 `project` 의 청크(이벤트) 수이되 300 보다 적으면 300 으로 본다. `df` 는 그 낱말에 걸리는 청크(이벤트) 수다. 필터는 무게를 바꾸지 않는다. 아무 행에도 걸리지 않는 낱말이 가장 무겁다. ④ **히트** (→ 2026-12-26 D112 가 고쳤다 — 지금은 0.40 배, 서로 다른 낱말 셋 이상이면 0.30 배다. 이 칸의 0.45 는 그때의 값이다) — 행이 맞힌 낱말의 무게 합이 모든 낱말의 무게 합의 0.45 배 이상인 행만 낸다. 필터에 맞지 않는 행은 내지 않는다. ⑤ **순서** (→ 2026-12-26 D111 — 지난 일을 적은 문서는 맞힌 무게에 0.9 를 곱한다) — `rank()` 는 맞힌 무게 합, 그다음 머리가 아니라 그대로(줄기나 질의에 적힌 렉심과 똑같이) 맞힌 낱말의 무게 합, 그다음 낱말들을 OR 로 이은 질의의 `ts_rank(…, 1)` 내림차순 위에 매긴다. 무게 합은 소수 아홉 자리로 접어 견준다 — 더한 순서의 끝자리가 동점을 가르지 않는다. 그 뒤(후보 60행 · RRF · 문서당 2행 · 총순서)는 D33 그대로다. `excerpt` 의 `ts_headline` 은 그 행이 맞힌 낱말들만 AND 로 이은 질의로 두 조각까지(`MaxFragments=2`, 사이는 ` … `) 자른다 — 800 자 상한은 D33 그대로다. ⑥ **`search_events`** — 질의가 websearch 연산자를 쓰면 지금 길(D34 · D69 · D76) 그대로다. 쓴 것은 Postgres 가 읽은 것으로 가린다 — `websearch_to_tsquery` 가 부정(`!`)이나 OR(`|`)을 만들었거나, 해석하지 못했거나(D76 의 `VALIDATION`), 질의에 `"` 가 있으면 쓴 것이다. 구(`<->`)는 보지 않는다 — websearch 는 연산자 없이도 `pre-commit` 을 구로 읽는다. 없으면 ①–④ 를 그 `project` 의 이벤트 위에서 걸고, 순서는 맞힌 무게 합 · 그대로 맞힌 무게 합 · `ts_rank` · `occurred_at DESC` · `id DESC` 다. ⑦ 빈 결과의 뜻은 "질의 무게의 45% 를 덮는 행이 없다" 이다 (→ 2026-12-26 D112 의 문턱). 행은 질의의 일부만 맞힌 것일 수 있다 — 클라이언트 한 줄(service-and-mcp.md)이 그것을 말한다 | D33 ① 의 파서 · 순위 · D34 의 파서(연산자 없는 질의) · D65 의 `계측하지 않는다` |

### 왜

2026-12-20 의 새 클론 실측에서 `백업 방법` · `포트 충돌` 이 0건이었다. 클라이언트 한 줄은 빈 결과를 "Sillok 에 없음" 으로 읽게 한다 —
**있는 것을 없다고 말하는데 어디에도 오류가 없다**(D34 가 이벤트 `tsv` 를 더한 그 부류다). `simple`(D14)은 조사가 붙은 어절을 다른 낱말로 색인하고,
`plainto_tsquery` 는 모든 낱말을 AND 로 묶는다 — 묻는 말의 `어떻게` · `나요` 는 문서에 없으니 문장 질의는 거의 다 0건이다.
D65 가 "절반이 조사·어미" 라고 적고도 크기를 재지 않은 자리다.

2026-12-22 에 이 저장소(문서 11 · 청크 630, PG16)를 색인하고 재 쟀다. 정답은 목표 절(같은 경로 · 그 머리로 시작하는 `heading_path`)의 청크가 여덟 줄 안에 드는 것이다.
질의는 Grok 이 방법을 모른 채 썼다 — 고르는 셋(목표 60 × 문장 질의 N · 키워드 질의 K), 다른 목표 40 의 검증 셋, 색인 밖 주제의 질의 30 + 30(행이 나오면 거짓 존재).
이벤트는 이 저장소의 머지된 PR 167 을 이벤트로 넣고(제목 · 본문 앞 2000자) 목표 50 × N · K 를 같은 방식으로 받았다.

```text
                              고르는 셋     검증 셋       색인 밖(문서)  이벤트        색인 밖(이벤트)
                              N     K      N     K      행 나옴        N     K      행 나옴
지금 (AND · websearch AND)     0/60 25/60   0/40  5/40   0/60          0/50 28/50    0/60
OR + ts_rank                  23    41     14    20     58/60         39    46     56/60
덮음 0.40                      26    38     13    23     12/60         39    49     12/60
덮음 0.45 (고름)               24    37     13    21      9/60         37    49      6/60
덮음 0.50                      23    37     13    20      5/60         32    48      2/60
형태소 분석기(kiwipiepy) 0.40   26    36     10    23     16/60          -     -        -
한글 2음절 열(문서 쪽) 0.40     15    38      4    22     10/60          -     -        -
```

임계값은 고르는 셋에서 0.40 이 앞섰고 검증 셋의 N 은 0.40 · 0.45 · 0.50 이 같았다. 검증 셋의 K 와 이벤트의 N 은 0.40 이 둘씩 앞선다 —
그 이득보다 색인 밖 질의에서 행을 내는 일이 더 늘어 0.45 로 정했다(Grok 2차 판정).
0.45 는 0.50 보다 이벤트 N 을 다섯 더 찾고, 0.40 보다 색인 밖 질의에서 행을 내는 일을 아홉 줄인다. 덮음 규칙이 없는 OR 은 색인 밖 질의 120 중 114 에 행을 냈다 —
"빈 결과 = 없음" 이 뜻을 잃는다. 남은 실패 대부분은 바꿔 말한 질의다(`되돌리다` 와 `복원`) — 문서에 없는 낱말은 어떤 떼기로도 맞지 않는다.

**PR #169 의 리뷰가 위 규칙의 고장 넷을 쟀고, ① 의 한 자 꼬리와 꼬리만으로 된 렉심 · ③ 의 바닥 300 · ⑤ 의 그대로 맞힌 무게를 더했다.**
`D9` 의 여덟 줄이 모두 `D90` 대였고(머리 일치라 덮은 무게가 같다), 색인에 없는 `평가` 가 `평` 으로 줄어 행을 냈으며,
행이 약 209 에 못 미치는 `project` 에서는 두 낱말 가운데 하나를 맞힌 하나뿐인 행이 0.45 를 넘지 못했다 — 새 `project` 의 문장 질의가 0건으로 남는 자리다.
`` `타임아웃`을 `` · `docs/plan.md를` 의 조사는 파서가 따로 내어 없는 낱말로 세었다 — `타임아웃` 이 있는 작은 `project` 가 0건으로 답했다.
같은 질의로 다시 쟀다. 작은 `project` 는 목표를 넣고 나머지를 무작위로 뽑은 부분 색인 셋의 평균이다.

```text
                              고르는 셋     검증 셋       색인 밖(문서)  이벤트        색인 밖(이벤트)
                              N     K      N     K      행 나옴        N     K      행 나옴
위의 0.45                      24    37     13    21      9/60         37    49      6/60
고친 규칙 (결정)               25    36     15    21      8/60         39    49      8/60

그대로 든 행이 여덟 줄에 없음    결정 번호 96    꼬리처럼 끝나는 명사 45    색인에 없는 명사 40 중 행 나옴
위의 0.45                      5             14                       35
고친 규칙 (결정)               0             0                        2

행 수를 줄인 project — 찾은 비율(%) N/K
                              행    고르는 셋   검증 셋    이벤트     색인 밖에서 행 나옴
위의 0.45                      5     53/90      54/73     68/97      1
                              20    57/92      58/78     75/97      1
                              60    58/91      58/75     76/98      5
                              150   53/84      53/69     74/98      7
고친 규칙 (결정)               5     64/93      65/85     84/99      1
                              20    63/93      64/86     83/99      3
                              60    61/92      59/82     81/98      8
                              150   54/88      49/73     78/98      11

낱말마다 코드 스팬으로 감싸고 조사를 붙인 K — 그대로 물었을 때 > 감쌌을 때 찾은 수
                              고르는 셋 60    행 20 으로 줄이면    검증 셋 40    행 20 으로 줄이면
꼬리만으로 된 렉심을 두면      36 > 31         55 > 48              21 > 19       34 > 26
고친 규칙 (결정)               36 > 36         55 > 55              21 > 21       34 > 34
```

발췌도 리뷰가 쟀다. 낱말들을 OR 로 이어 한 조각을 자르면 흔한 낱말 하나가 처음 나온 자리가 나온다 — "행은 발췌로 확인할 수 있다" 가 서지 않는다.
질의 110 의 문서 행 636 에서 셌다(둘 이상 맞힌 행은 635).

```text
발췌에 든 낱말                질의 무게의 45% 이상    가장 드문 맞힌 낱말    맞힌 낱말 모두    평균 길이
OR · 한 조각                  348                     392                   249              292
맞힌 낱말 AND · 한 조각        506                     530                   392              285
OR · 두 조각                  536                     541                   457              506
맞힌 낱말 AND · 두 조각 (결정)  615                     611                   586              414
```

나빠진 칸도 있다 — 고르는 셋의 K 하나, 색인 밖 이벤트 질의 둘, 행 150 의 검증 셋 N 이고, 행을 줄인 `project` 의 색인 밖 질의는 행 20 부터 더 자주 행을 낸다. 거짓 존재는 발췌로(이벤트는 `get_event` 로) 거의 확인할 수 있고 거짓 부재는 확인할 길이 없어 이쪽을 골랐다(Grok 3차 판정).

비용(같은 날, PG16, 덮음 0.45 · 질의 120 을 세 번): 이 저장소의 중앙값 7.6–9.8 ms(지금 2.5–4.6 ms).
색인을 80 번 복제한 한 `project`(청크 50,400)에서 중앙값 0.37–0.47 초 · 95% 0.9–1.9 초(지금 3–5 ms · OR 45–60 ms) — 같은 판을 되풀이해도 흔들려 범위로 적는다.
흔한 낱말 열여섯으로 된 질의(청크 40,480 에 걸린다)가 약 2.2 초다 — ② 의 상한이 그 값을 묶는다. 실제 색인은 저장소 열넷 합이 약 53 MB 다(2026-12-21).
고친 규칙도 같은 범위다 — 같은 기계에서 나란히 재어 복제한 색인의 중앙값이 0.34 초에서 0.37 초, 흔한 낱말 열여섯이 약 2.2 초다.

### D96 선택지

| A | B | C | D | E | F | 버린 이유 |
|---|---|---|---|---|---|---|
| AND 그대로(D33) | OR + `ts_rank` | **떼기 + 머리 일치 + IDF 덮음 0.45** | 형태소 분석기(kiwipiepy)로 낱말을 뽑는다 | 한글 2음절 `tsvector` 열을 더한다 | pgroonga | A 는 문장 질의가 전부 0건이다. B 는 색인 밖 질의에도 행을 내 빈 결과가 뜻을 잃는다. D 는 검증 셋에서 C 보다 낮고(N 10 대 13) 네이티브 의존성이 는다. E 는 문장 질의가 크게 떨어지고(검증 N 4) 마이그레이션 · 도장 · 재색인이 따른다. F 는 Supabase 에만 있고 로컬 이미지와 맨 PostgreSQL 에 없다 — 재현율은 재지 않았다 |

### 구현에서 버린 것

| 안 | 버린 이유 |
|---|---|
| 덮음 0.40 | 검증 셋의 N 이 0.45 와 같고 색인 밖 질의에서 행을 더 낸다(Grok 2차 판정) |
| 열일곱째 낱말부터 조용히 버린다 | 남은 낱말만 덮은 행이 질의 전체를 덮은 것처럼 읽힌다(Grok 1차 판정) — ② 의 `VALIDATION` 으로 |
| 떼고 남은 줄기가 두 자 이상일 때만 뗀다 | `남나요` · `뜨나요` 같은 한 자 줄기의 동사가 그대로 남아 가장 무거운 "없는 낱말" 이 된다 — 0.45 에서 N 이 고르는 셋 여섯 · 검증 셋 다섯 줄었다. 한 자 줄기는 흔해 무게가 낮다 |
| 낱말마다 `df` 를 GIN 으로 따로 센다 | 흔한 낱말이 겹치면 같은 행을 낱말 수만큼 다시 읽는다 — 복제 색인에서 낱말 32 개가 3.4 초. 후보(OR)를 한 번 모아 그 안에서 센다 |
| 무게의 `N` 바닥 200 · 500 | 200 은 두 낱말 가운데 하나를 맞힌 하나뿐인 행을 0.45 아래에 둔다(문턱이 약 209 다). 500 은 이벤트 하나를 더 찾고 색인 밖 이벤트 질의 둘에 행을 더 낸다(Grok 3차 판정) |
| 한 자가 남으면 한 자 꼬리를 모두 뗀다 | 색인에 없는 명사 마흔 가운데 서른다섯(`평가` · `회의` · `기한` …)이 머리가 같은 남의 낱말로 행을 냈다. 지금은 둘이다 |
| 꼬리만으로 된 렉심 가운데 조사만 뺀다 | 측정은 하나씩 갈려 비긴다. `` `migrate`하면 `` 의 어미가 남는다(Grok 4차 판정). 예외 넷 없이 다 빼면 `인가 토큰` 이 `토큰` 만 찾는다 |
| 이벤트 질의의 연산자를 글자로 가린다(`"` · 공백 뒤 `-낱말` · 따로 선 `or`) | 무작위 질의 2만에서 두 쪽으로 다 틀렸다 — websearch 가 부정·OR 로 읽는 것을 놓치고(`(-x`), 읽지 않는 것(`x-` · `--`)을 연산자로 봤다. 놓친 부정은 덮음 길에서 **찾을 낱말**이 되어 뜻이 뒤집힌다. ⑥ 은 Postgres 가 읽은 것으로 가린다 |

### D96 이 닫지 않는 것

- **바꿔 말한 질의** — 문서에 없는 낱말은 맞지 않는다. 남은 실패의 대부분이 이것이다. 임베딩은 없다(D86)
- **띄어 쓰지 않은 합성어의 안쪽** — 머리 일치는 어절의 머리만 본다. `데이터백업` 은 `백업` 으로 찾지 못한다
- **작은 `project` 의 없는 낱말** — `N` 의 바닥은 하나뿐인 행을 살린다. 두 행에 있는 낱말 하나와 없는 낱말 하나로 된 질의는 `N` 이 약 3,500 이 될 때까지 0건이고, 그 낱말이 흔할수록 문턱은 오른다(→ 2026-12-26 D112 의 0.40 에서는 있는 낱말이 세 행까지면 바로 나온다). 빈 결과면 핵심 낱말 하나로 다시 묻는다
- **행이 적을 때의 거짓 존재** — 바닥을 두면 색인 밖 질의가 행을 내는 일이 조금 는다(위 표). 행은 발췌로(이벤트는 `get_event` 로) 확인할 수 있고 빈 결과는 확인할 길이 없어 그쪽을 골랐다
- **영문 · 숫자 식별자의 머리** — `D9` 는 `D90` 에도 맞는다. 그대로 맞힌 행이 먼저일 뿐 빠지지는 않는다
- **하이픈으로 이은 낱말** — `simple` 의 파서는 전체와 조각을 따로 렉심으로 낸다. ② 의 열여섯은 그 렉심을 센다
- **목록은 사전이 아니다** — 조사·어미·의문사 목록은 손으로 고른 것이다. 줄기를 잘못 떼면 그 낱말은 더 넓게 맞는다
- **0.45 는 이 저장소의 문서와 PR 위에서 고른 수다** — 다른 코퍼스에서는 다를 수 있다. 이벤트는 PR 을 넣어 잰 것이지 실제 원장의 분포가 아니다
- **연산자를 쓴 이벤트 질의** — 지금 길 그대로라 조사가 붙은 낱말은 여전히 다른 낱말이다
- **큰 `project`** — 흔한 낱말이 많은 질의는 후보가 커져 느려진다. 위 합성 실측 밖의 크기는 재지 않았다

## D97 — Q57 의 답: 저장소 뿌리가 Claude Code 플러그인이다 (2026-12-23 확정)

[open-questions.md](../docs/open-questions.md) W절 Q57 을 닫는다. **단계를 막지 않는다.**
**비목표 `Plugin` 을 뒤집는다** — [spec.md](../docs/spec.md) 와 [plan.md](../docs/plan.md) §3 이 "만들지 않는다" 고 적던 것이고, 소유자가 2026-12-23 에 골랐다.
**D91 ① 의 스모크와 경로 목록을 넓힌다** (⑥). **D80 의 러너가 기본값을 Service 의 DSN 으로 받지 않는다** (⑧). D16 의 변수 목록과 D45 의 stdio 는 그대로다.

| ID | 선택 | 결정 내용 | 개정 대상 |
|---|---|---|---|
| D97 | A | ① 저장소 뿌리가 마켓플레이스이자 플러그인이다 — `.claude-plugin/marketplace.json` 이 `source: "./"` 로 플러그인 `sillok` 하나를 싣고, `.claude-plugin/plugin.json` 이 MCP 서버 `sillok` 하나와 배포 SKILL 의 폴더(`./docs/skills/`)를 싣는다. 훅 · 명령 · 에이전트는 싣지 않는다. ② 서버 명령은 `uv run --quiet --frozen --no-dev --project ${CLAUDE_PLUGIN_ROOT} sillok mcp` 다 — 의존성은 `uv.lock` 그대로이고 가상환경은 판마다 따로인 설치 폴더 안에 생긴다. 작업 폴더는 세션의 프로젝트라 뿌리와 라벨은 D88 ⑦ · D90 ③ 이 정한다. ③ 매니페스트는 셸의 `SILLOK_DATABASE_URL` 을 서버의 `DATABASE_URL` 로 넘긴다. 이 이름은 매니페스트만 읽는다 — 프로그램의 변수가 아니다(D16 의 목록 밖). 기본값(`:-`)을 두지 않는다 — 변수가 없으면 서버가 뜨지 않는다. ④ 두 매니페스트에 `version` 을 적지 않는다 — 판은 커밋 SHA 다. ⑤ 사용자 범위로 깔면 Claude Code 로 여는 Git 저장소마다 D90 의 자동 색인이 돈다. 저장소 하나에서 끄는 길은 `claude plugin disable sillok@sillok --scope local` 이고 README 가 설치 절에 함께 적는다. ⑥ `scripts/native_smoke.py` 가 추적 파일만 옮긴 사본에서 매니페스트의 명령과 환경으로 서버를 한 번 더 띄우고, `native.yml` 의 경로 목록에 `.claude-plugin/**` 을 더한다. ⑦ 지원하는 설치 길은 셋이다 — 플러그인 · Compose · 클론에서 `uv run --frozen`. 휠(`uv tool install`)은 설치 길이 아니다. ⑧ `SILLOK_MIGRATION_DATABASE_URL` 이 있는데 `DATABASE_URL` 이 없거나 비면(공백뿐인 것 포함) `migrate` · `serve` · `mcp` 는 DB 에 닿기 전에 종료 코드 1 로 멈춘다 — D16 의 기본값을 Service 의 역할로 만들지 않는다 | 비목표 `Plugin`(`spec.md` · `plan.md` §3) · D91 ① 의 스모크와 경로 목록 · D80 의 `값이 있으면 … DATABASE_URL 은 Service 의 역할이다`(받은 값일 때만) |

매니페스트가 읽는 이름이다 — D16 의 표에 들지 않는다.

| 이름 | 기본값 | 역할 |
|---|---|---|
| `SILLOK_DATABASE_URL` | 없다 — 변수가 없으면 서버가 뜨지 않는다 | 플러그인의 서버가 받을 `DATABASE_URL`. 공유 DB 면 Service 의 DSN 이다 (D92) |

### 왜

D88–D95 뒤에도 PC 하나를 붙이려면 저장소를 클론하고, 클라이언트에 절대 경로로 서버를 등록하고, SKILL 폴더를 프로젝트마다 손으로 복사해야 했다.
주 사용자는 여러 PC 에서 여러 저장소를 여는 AI 세션이다. 손이 가는 자리는 빠지고, 빠진 저장소는 조용히 원장 밖에 남는다.
비목표 `Plugin` 의 까닭은 "특정 IDE 포장" 이었다. 이 결정이 더하는 것은 매니페스트 두 개다 — 도구와 규칙은 그대로이고, 다른 클라이언트의 길(stdio · HTTP)도 그대로 남는다.

2026-12-23 에 Windows 의 Claude Code 2.1.355 에서 설정 폴더를 떼어 놓고 쟀다.

- 설치는 명령 하나이고, GitHub 의 원본에서 약 10초였다. 서버의 작업 폴더가 세션의 프로젝트라 라벨이 저절로 정해졌다
- 첫 기동은 빈 uv 캐시에서 Python 내려받기까지 약 16초였고(Claude Code 의 기동 시한은 30초다), 그 뒤는 약 1.6초다. 처음 넷을 나란히 띄워도 모두 떴다
- `SILLOK_DATABASE_URL` 이 없으면 `${SILLOK_DATABASE_URL}` 이 글자 그대로 넘어가 `DATABASE_URL 형식을 읽을 수 없다` 로 종료 코드 1 이다. `:-` 를 두면 프로그램의 기본값인 `127.0.0.1:5432` 에 붙는다 — 설정을 잊은 PC 가 그 PC 의 다른 원장에 조용히 쓰는 길이라 두지 않는다
- 휠은 `migrations/` 를 싣지 않아 `uv tool install` 로 깐 `sillok mcp` 가 뜨지 않았고, 잠금을 보지 않아 더 새 판의 의존성이 깔렸다
- Grok CLI 1.0.104 도 같은 매니페스트로 도구를 다 열었다

⑧ 의 까닭 — 플러그인의 PC 에는 `DATABASE_URL` 이 없다. 거기서 주인의 DSN 만 주고 `sillok migrate` 를 돌리면 기본값의 사용자와 암호(`sillok`)가
Service 의 DSN 이 되어, 러너가 그 로그인 역할을 공유 DB 에 만들어 커밋한 **뒤에** 붙어 보고 실패했다. 종료 코드는 1 이지만
누구나 아는 암호로 원장을 읽고 더하는 역할이 남았다(PR #170 리뷰가 로컬 PG17 에서 쟀다). 같은 날 실제 공유 DB 에는 그 역할이 없음을 확인했다.

`DATABASE_URL` 을 그대로 쓰지 않는 까닭 — 서버는 남의 프로젝트에서 뜬다. 그 셸의 `DATABASE_URL` 은 그 프로젝트의 DB 이기 쉽고, 역할이 주인이면 러너가 거기에 `kb_` 표를 만든다.

### D97 선택지

| A | B | C | 버린 이유 |
|---|---|---|---|
| **저장소 뿌리가 플러그인** | 클론 + `claude mcp add` | 휠을 고쳐 `uv tool install` | B 는 PC 마다 클론 · 등록 · SKILL 복사 · `git pull` 이 손에 남는다. C 는 등록과 SKILL 복사가 남고 잠금을 보지 않아 PC 마다 의존성이 갈린다 |

| 구현에서 버린 것 | 까닭 |
|---|---|
| DSN 을 매니페스트의 `userConfig`(`sensitive`)로 받는다 | Claude Code 만 읽는다. Windows · Linux 에서는 그것도 홈의 파일에 평문으로 남는다 — 환경변수보다 나은 보관이 아니다 |
| 가상환경을 `${CLAUDE_PLUGIN_DATA}` 에 둔다 | 판이 바뀌어도 한 폴더라, 옛 판의 세션이 떠 있는 Windows 에서 쓰고 있는 파일을 갈아야 한다 |
| 매니페스트에 `version` 을 적는다 | 올리기를 잊은 머지가 PC 에 가지 않는다 |

### D97 이 받아들이는 대가

- **여는 저장소의 D9 문서가 공유 DB 로 간다.** 남의 저장소나 회사 저장소도 가리지 않는다. 끄는 것은 사람이 저장소마다 한다(⑤)
  → **2026-12-25**: ⑤ 의 명령은 Windows 에서 돌린 폴더에서 연 세션에만 듣는다 — 같은 저장소의 하위 폴더에서 열면 서버가 떴고, 끄기 전에 `claude --worktree` 로 만든 worktree 를 다시 열어도 플러그인이 실렸다. 켜져 있는 하위 폴더에서 `claude --worktree` 를 부르면 worktree 의 목록이 꺼짐이어도 서버가 떴다 — 부른 폴더와 worktree 가 둘 다 꺼져 있어야 한다. Linux 에서는 저장소 전체와 그 worktree 에 들었고, 저장소의 뿌리가 홈 폴더이거나 다른 사용자의 소유이면 Windows 와 같았다(모두 Claude Code 2.1.358 실측. macOS 는 재지 않았다). [문서](https://code.claude.com/docs/en/settings)는 `.git` 이나 `.claude` 만 다른 사용자의 소유일 때와 2.1.211 앞의 판도 그렇다고 적는다(재지 않았다). 경우가 이렇게 갈리므로 README 는 규칙을 외우게 하지 않고 세션이 도는 폴더마다 `claude plugin list` 로 보고 켜져 있으면 거기서도 끄게 한다 — 연 폴더에서 그대로 도는 세션은 견준 경우마다 목록과 같은 답이었다. 전체를 끄고 쓸 저장소에서만 켜는 길을 함께 적는다
- **저절로 올라가지 않는다.** Claude Code 는 제3자 마켓플레이스의 자동 업데이트를 기본으로 끈다 — PC 마다 켜거나 `claude plugin update sillok@sillok` 을 돌린다. 옛 판의 PC 는 새 판이 쓴 색인을 건너뛴다(D89 ② 의 `outdated-software`)
- **PC 마다 uv 와 git 이 있어야 한다.** Python 은 uv 가 받는다
- **실패의 까닭이 화면에 없다.** Claude Code 는 `Failed to connect` 만 보이고 서버의 stderr 는 그 MCP 로그에 남는다
- **빈 값은 없는 것과 다르다.** 프로그램은 빈 `DATABASE_URL` 을 받지 않은 것으로 보고 D16 의 기본값에 붙으려 한다. Claude Code 가 빈 `SILLOK_DATABASE_URL` 을 빈 글자로 넘기는지는 재지 않았다 — 비워 두지 말고 지운다
- 저장소 전체가 판마다 설치 폴더에 복사된다. 검사와 문서도 딸려 간다
- DB 는 따로 세운다 — 플러그인은 DB 를 띄우지 않는다. 절차는 [operations.md](../docs/operations.md) 가 갖는다

### D97 이 닫지 않는 것

- `claude` 명령 자체는 CI 에서 돌지 않는다 — 스모크는 매니페스트를 스스로 읽어 치환한다. 매니페스트 꼴의 검증(`claude plugin validate`)은 손으로 한다

## D98 — Q58 의 답: 문서 하나의 실패는 그 문서의 것이고, 색인이 온전하지 않으면 `kb_status` 가 말한다 (2026-12-23 확정)

[open-questions.md](../docs/open-questions.md) W절 Q58 을 닫는다. **단계를 막지 않는다.**
D30 §2 의 `run 을 실패로 끝낸다` · D30 §7 의 taxonomy 거절 · D32 의 `partial` 과 첫 실패에서 멈춤 · D70 ② · D88 의 없는 blob · D89 ② 의 S 를 개정한다. 문서 하나가 트랜잭션 하나인 것(D32)과 정렬 순서는 그대로다.

| ID | 선택 | 결정 내용 | 개정 대상 |
|---|---|---|---|
| D98 | A | ① 문서 하나에서 난 실패는 그 문서만 빠뜨리고 run 은 나머지를 계속한다. 그 문서의 실패는 UTF-8 이 아님 · NUL · 담을 수 없는 이름 · 이 저장소가 갖지 않은 blob · DB 가 값 · 제약 · 한도로 거절한 것 · 그 문서를 다루다 난 DB 밖의 예외다. 연결 · 디스크 · 권한처럼 다음 문서에서도 같은 DB 오류와 git 의 거절 · 문서 0건은 run 의 실패(`failed`)이고 삭제를 반영하지 않는다. 싣지 못한 문서가 있으면 `partial`, 스캔한 문서를 하나도 읽지 못했으면 `failed` 다. ② `partial` 도 삭제를 반영한다. 읽지 못한 문서의 옛 행은 사유가 `not-utf8` · `nul` 이면 지우고, 그 밖이면 남긴다. ③ 사유는 닫힌 코드다 — 문서는 `not-utf8` · `nul` · `name` · `blob-missing` · `too-large`(→ 2026-12-24 D105 — 우리가 둔 크기의 상한을 넘은 문서도 이것이다) · `error`, run 은 `git` · `no-docs` · `interrupted` · `error`. `POST /v1/ingest` 의 응답이 `files_failed` 와 `failed: [{path, reason}]` 전부를 싣고, `kb_ingest_runs` 의 새 컬럼 `files_failed` · `failures` 가 수와 앞의 열둘을 남긴다. run 의 실패는 `failures` 에만 `path` 가 `null` 인 항목으로 맨 앞에 있고, 응답의 `failed` 에는 문서만 있다. 문서를 하나도 읽지 못한 run 은 문서의 사유가 전부라 그 항목이 없다. 사람이 읽는 문구는 `error` 에만 있고 HTTP 에 싣지 않는다(D32). ④ 순서 가드의 S 는 마지막 `ok` 또는 `partial` run 의 커밋이다. 빠른 끝은 `ok` 만 본다. ⑤ taxonomy 밖의 `doc_type` · `status` 는 적힌 값을 표시형으로 예순넷 글자까지 싣는다. 이 두 값만 감싼 따옴표 한 쌍과 그 안의 공백을 벗기고, 남는 것이 없으면 빈 값과 같다(D30 §7 은 벗기지 않는다). 검색 필터는 지금처럼 taxonomy 값만 받는다. 이 저장소의 문서는 게이트가 막는다. ⑥ `kb_status` 가 `last_run` 을 싣는다 — 상태를 가리지 않은 가장 최근 run 의 `status` · `started_at` · `finished_at` · `commit_sha` · `files_failed` · `failures`, 없으면 `null`. MCP 도구 `kb_status` 의 설명이 빈 검색 뒤에 이것을 보라고 적는다. ⑦ CLI 는 못 실은 문서와 사유를 stderr 에 한 줄씩 쓰고 `partial` 에도 1 로 끝난다(D32) | D30 §2 · §7 · D32 · D70 ② · D88 의 없는 blob · D89 ② |

### 왜

2026-12-23 의 전체 감사가 다른 저장소의 문서로 쟀다. 문서 하나가 UTF-8 이 아니거나 `status: accepted` 를 적으면 run 이 그 자리에서 멈춰,
정렬상 뒤의 문서는 하나도 색인되지 않았고 삭제도 반영되지 않았다. 그 상태가 그 문서를 고칠 때까지 이어진다.
D30 이 그렇게 정한 까닭은 "조용히 빠진 문서는 검색 0건과 구분되지 않는다" 였다. 그런데 멈추는 것도 조용했다 —
플러그인(D97)의 자동 색인은 stderr 한 줄이고 아무도 그 로그를 보지 않는다. 뒤의 문서 전부가 0건으로 보였고, `kb_status` 의 `last_ingest_at: null` 은 "돈 적이 없다" 와 같은 얼굴이었다.
빠지는 것을 문서 하나로 좁히고, 빠졌다는 사실을 모델이 묻는 자리(⑥)에 둔다.

옛 까닭의 다른 하나는 "못 읽은 파일과 사라진 파일을 구분할 수 없다" 였다. 원천이 작업 트리일 때의 것이다. 커밋 트리에서는(D88) 나열과 읽기가 따로라, 나열에 있으면 읽지 못해도 있는 문서다.

② 가 둘로 갈리는 것은 Grok 의 판정이다. `not-utf8` · `nul` 은 그 커밋의 내용이라 어느 PC 에서나 같다 — 옛 청크를 남기면 지금은 없는 글이 표시 없이 검색에 나온다.
`blob-missing` 은 그 PC 의 사정이고 `too-large` · `error` 는 이 프로그램의 한계라, 지우면 다른 PC 가 실은 행을 없앤다.

⑤ — 받아들이는 저장소의 말을 우리 말로 옮기지 않는다. `accepted` 를 `current` 로 접으면 `deprecated` · `rejected` 도 그렇게 되고, 클라이언트는 `status: current` 만 지금 규칙으로 쓴다.

④ — `partial` 을 S 로 세지 않으면, 못 읽는 문서 하나가 늘 있는 저장소는 S 가 그 전에 멈춰 fetch 를 못 한 PC 가 색인을 옛 커밋으로 되돌린다.

### D98 선택지

| A | B | C | 버린 이유 |
|---|---|---|---|
| **문서만 빠뜨리고 `partial` 로 끝낸다** | 지금처럼 첫 실패에서 멈춘다 | 빠뜨리고 `ok` 로 끝낸다 | B 는 문서 하나가 저장소의 색인 전체를 멈춘다. C 는 D30 이 막으려던 조용한 누락이다 |

| 구현에서 버린 것 | 까닭 |
|---|---|
| taxonomy 밖의 값을 `other` · `current` 로 접는다 | 폐기된 문서가 현재 규칙으로 나온다 |
| taxonomy 밖의 값도 그 문서의 실패로 둔다 | 본문은 멀쩡하다. 남의 저장소의 ADR 폴더가 통째로 빠진다 |
| `kb_status` 가 `error` 문구를 싣는다 | 문구에는 드라이버와 git 의 말이 그대로 있다 — D32 가 HTTP 에서 뺀 까닭이다 |
| `partial` 에 CLI 가 0 으로 끝난다 | Grok 의 안이다. 스크립트가 빠진 문서를 모르고 지나간다. 자동 색인은 종료 코드를 쓰지 않아 얻는 것이 없다 |

### D98 이 받아들이는 대가

- **스키마 도장이 하나 오른다.** 공유 DB 의 주인이 `sillok migrate` 를 한 번 돌려야 새 판의 PC 가 뜬다(D92)
- **옛 판은 `partial` 을 S 로 세지 않는다.** 한 DSN 을 쓰는 PC 를 같은 판으로 올리는 것이 지금처럼 운영 규칙이다(D89)
- `partial` 로 끝난 커밋에서는 빠른 끝이 없다 — 세션마다 run 을 돈다. 본문이 같은 문서는 쓰지 않으므로 드는 것은 스캔이다
- 문장 시한 · 교착 · 잠금 시한은 run 의 실패로 남는다. 큰 문서 하나가 시한을 넘기면 뒤의 문서가 전부 막히는 옛 증상이 그 자리에는 남는다
- 남긴 옛 행(`blob-missing` · `too-large` · `error`)은 검색 응답에 표시가 없다. `failures` 의 경로와 행의 `commit_sha` 로만 안다
- `kb_status` 의 응답이 길어진다. 실패를 앞의 열둘에서 자르므로 문서 수를 따라 늘지 않는다

### D98 이 닫지 않는 것

- 죽은 run 은 다음 run 이 올 때까지 `last_run` 에 `running` 으로 보인다. `interrupted` 는 회수된 행에 적히고, 그때는 새 run 이 가장 최근이다
- **순서 가드의 건너뜀은 `kb_status` 에 남지 않는다.** 행을 만들지 않는 것은 D89 ③ 그대로다. 라벨이 겹친 저장소의 `unknown-base` 를 모델이 알 길은 아직 없다
  (→ 2026-12-23 D102 — `kb_status` 의 `index_origin` 이 색인의 저장소를 말한다)

## D99 — Q59 의 답: 자동 fetch 는 저장소 설정이 시키는 명령을 돌리지 않는다 (2026-12-23 확정)

[open-questions.md](../docs/open-questions.md) W절 Q59 를 닫는다. **단계를 막지 않는다.**
D88 ⑥ 의 git 을 부르는 방식과 D90 ① 의 fetch 를 좁힌다. 자동으로 돈다는 것, 시한, 실패해도 있는 커밋으로 계속한다는 것은 그대로다.

| ID | 선택 | 결정 내용 | 개정 대상 |
|---|---|---|---|
| D99 | A | ① 자동 fetch 앞에서 **저장소의 설정**(`local` · `worktree` 범위, `include` 로 끌어온 것까지)의 키 이름을 본다. 이 fetch 가 명령을 찾지 않는 구역(`_IDLE_SECTIONS` — `branch` · `user` 같은 것)은 지나가고, 나머지 구역에 해가 없다고 적어 둔 키(`_FETCH_KEYS`) 말고 다른 키가 있으면 — 모르는 구역이면 무슨 키든 — fetch 하지 않고, stderr 한 줄에 그 키의 구역과 이름을 적는다 — 가운데 이름과 값은 싣지 않는다(주소에 토큰이 있을 수 있다). 색인은 있는 커밋으로 계속한다. 전역 · 시스템 · 환경변수의 설정은 사용자의 것이라 보지 않는다. ② fetch 의 전송은 `https` · `ssh` · `file` 셋이다(`GIT_ALLOW_PROTOCOL`). 사용자가 그 변수를 두었으면 그것을 따른다. 다른 모든 git 호출에는 전송의 이름이 될 수 없는 값을 주어 어떤 전송도 열지 않는다. (→ 2026-12-24 D103 — fetch 에 이어 기본값 브랜치를 묻는 `ls-remote` 도 같은 전송으로 원격에 닿는다.) `origin` 의 주소(`insteadOf` 를 거친 것)가 전송 도우미를 지목하는 `이름::주소` 꼴이거나, Windows 에서 네트워크 공유(`file://` 의 `%2F` 를 푼 뒤에 보고, `\??\` 꼴도 센다)면 fetch 하지 않는다. ③ git 은 PATH 의 절대 경로 항목에서 찾은 파일로 부르고 `taskkill` 은 시스템 디렉터리의 것을 부른다. ④ 모든 호출에 `core.hooksPath=/dev/null` 을 주고, 최상위를 찾는 자리와 fetch 에는 `safe.bareRepository=explicit` 을 준다. 사람이 bare 클론을 지목하는 `sillok ingest` 는 막지 않는다 | D88 ⑥ 의 호출 방식 · D90 ① 의 fetch |

### 왜

사람이 치는 `git fetch` 와 달리 자동 fetch 는 그 폴더에서 AI 세션을 여는 것만으로 돈다. 플러그인(D97)을 사용자 범위로 깔면 여는 저장소마다 그렇다.
2026-12-23 의 전체 감사가 쟀다 — `.git/config` 에 `remote.origin.uploadpack` · `core.sshCommand` · `credential.helper` 가 적힌 폴더에서 세션을 열면 그 명령이 사용자의 권한으로 돌았다.
`git clone` 은 원격의 설정을 옮기지 않는다. 그러나 압축 파일이나 공유 폴더로 통째로 받은 저장소의 `.git/config` 는 남이 쓴 것이다.
fetch 는 ref 를 옮길 때 `reference-transaction` 훅도 돌린다(실측).

**막을 키가 아니라 둘 키를 적는다**(①). 명령을 돌리는 키, 다른 곳으로 보내는 키(`http.proxy` · `fetch.bundleURI`), 검증을 끄는 키(`http.sslVerify`)를 하나씩 적는 목록은 git 이 키를 더할 때마다 샌다.
구역도 같다 — 처음 판은 적지 않은 구역을 "fetch 가 읽지 않는다" 며 지나갔는데, git 이 뒤에 더한 `hook` 구역의 명령은 `core.hooksPath` 를 비워도 fetch 때 돌았다(git 2.55 실측, PR #172 의 리뷰).
틀렸을 때의 값도 다르다 — 해가 없는 키를 빠뜨리면 fetch 를 한 번 손으로 치면 되고, 해로운 키를 빠뜨리면 남의 명령이 돈다.

③ — Windows 의 `CreateProcess` 는 이름만 받으면 PATH 보다 현재 디렉터리를 먼저 본다. 색인할 저장소의 뿌리에 커밋된 `git.exe` 가 돈다. 이것은 **평범한 클론으로도 온다.**

④ — 커밋된 디렉터리는 `.git` 을 품지 못하지만 bare 저장소의 꼴(`HEAD` · `objects` · `refs` · `config`)은 품는다. 그 안에서 세션을 열면 git 은 그 `config` 를 읽는다. 이것도 평범한 클론으로 온다.

② — `file::x` 는 git 에게 `git remote-file` 을 부르게 하고, 그런 명령이 없으면 git 은 저장소의 `alias.remote-file` 을 돌린다. 전송의 이름이 `file` 이라 `GIT_ALLOW_PROTOCOL` 은 막지 않는다(git 2.45 · 2.55 실측, PR #172 의 리뷰). 자격 증명의 도우미도 같다 — 사용자의 `credential.helper` 가 설치돼 있지 않으면 저장소의 `alias.credential-<이름>` 이 돈다. 그래서 저장소의 `alias` 구역을 통째로 막고, 주소의 꼴도 따로 본다.
빈 `GIT_ALLOW_PROTOCOL` 은 "없음" 이 아니라 이름이 빈 전송을 허락한다 — `::x` 가 `alias.remote-` 를 돌렸다(같은 실측).
평문 `http` 와 `git://` 은 가운데에서 바꿀 수 있고, 바뀐 문서는 공유 색인에 실려 모든 PC 에 간다. Windows 는 `\\host\share` 를 여는 것만으로 로그인 해시를 그 호스트에 보낸다.

### D99 선택지

| A | B | C | 버린 이유 |
|---|---|---|---|
| **저장소 설정에 둘 키를 적고, 밖이면 fetch 만 하지 않는다** | 해로운 키를 `-c` 로 하나씩 덮는다 | 자동 fetch 를 기본으로 끈다 | B 는 목록이 샌다 — 빈 값이 "끔" 이 아닌 키도 있다. C 는 D90 이 없애려던 것(사람이 잊으면 AI 가 낡은 문서를 본다)으로 돌아간다 |

| 구현에서 버린 것 | 까닭 |
|---|---|
| 저장소 설정을 통째로 무시하고 fetch 한다 | git 에 그런 손잡이가 없다. `origin` 의 주소부터 저장소 설정이다 |
| 막힌 키를 허락하는 환경변수를 둔다 | 같은 일을 하는 자리가 이미 있다 — 그 설정을 전역 설정의 `includeIf "gitdir:…"` 로 옮기면 사용자의 것이 된다 |
| 막히면 색인도 하지 않는다 | 커밋을 읽는 것은 그 명령을 부르지 않는다 |

### D99 가 받아들이는 대가

- 도구가 저장소 설정에 새 구역을 적으면 그것을 목록에 더할 때까지 자동 fetch 가 멈춘다. git 의 `hook.*` 로 커밋 훅을 단 저장소도 그렇다. 2026-12-23 에 이 PC 의 저장소 스물을 셌더니 구역은 `branch` · `core` · `remote` · `user` · `http` 뿐이었다
- 저장소에만 둔 `alias` 가 있으면 자동 fetch 가 멈춘다. alias 는 전역 설정에 둔다
- `codecommit::…` 처럼 전송 도우미를 쓰는 원격은 손으로 fetch 한다 — 그런 프로그램이 설치돼 있어도 주소의 꼴로 거절한다
- 저장소마다 `core.sshCommand` 로 키를 가르거나 `http.extraHeader` 로 토큰을 싣는 PC 는 그 저장소에서 자동 fetch 가 멈춘다. 손으로 fetch 하거나 그 설정을 전역의 `includeIf` 로 옮긴다
- 사내 `http://` 원격과 Windows 의 공유 폴더 원격도 자동 fetch 가 멈춘다. `http` 는 사용자가 `GIT_ALLOW_PROTOCOL=http:https:ssh` 처럼 두면 연다
- 세션이 뜰 때 git 을 한두 번 더 부른다

### D99 가 닫지 않는 것

- **git 이 설정을 읽는 것 자체는 막지 못한다.** `include.path` · `core.worktree` · `objects/info/alternates` 가 Windows 의 네트워크 공유를 가리키면 `git rev-parse` 하나로 그 공유를 연다. 그런 저장소는 `git status` 만 쳐도 같다.
  답하지 않는 파이프를 가리키면 그 git 이 끝나지 않는다 — 자동 색인만 멈추고 도구는 답한다
- `https` 원격이 NTLM 인증을 요구하면 옛 Git for Windows(2.45 실측)는 기본 자격 증명 도우미(`manager`)를 거쳐 Windows 의 로그인으로 답하려 한다. 저장소 설정에는 `origin` 의 주소 하나만 있으면 된다. 새 git(2.55 실측)은 답하지 않는다 — git 을 올리는 것이 길이다
- `file` 전송은 가리킨 저장소에서 `git-upload-pack` 을 돌린다. git 은 남이 쓴 저장소에서도 안전하도록 만든 명령이라고 말한다

## D100 — Q60 의 답: DB 왕복에는 시한이 있고, DB 에 닿지 못한 것은 `UNAVAILABLE` 503 이다 (2026-12-23 확정)

[open-questions.md](../docs/open-questions.md) W절 Q60 을 닫는다. **단계를 막지 않는다.**
D21 의 코드 표에 한 줄을 더하고, D82 가 남긴 "막힌 요청은 여전히 막혀 있다" 에 끝을 준다.

| ID | 선택 | 결정 내용 | 개정 대상 |
|---|---|---|---|
| D100 | A | ① Service 가 여는 모든 연결은 **왕복 하나마다** 시한을 갖는다. 요청 · 색인 · 질의 원장 기록이 저마다 갖고, 값은 `src/sillok/service.py` 의 `REQUEST_LIMIT` · `INGEST_LIMIT` · `LOG_LIMIT` 이다. 재는 쪽은 서버가 아니라 이 프로세스다. 시한을 넘기면 서버에 취소를 청하고 연결을 닫는다. ② 새 코드 `UNAVAILABLE` 503 의 문구는 둘뿐이다 — 붙지 못했으면 `database unreachable; nothing was written`, 붙은 연결이 끊겼거나 시한을 넘겼으면 `database connection lost; a write may or may not have been saved`. ③ 사유(호스트 이름 · 드라이버의 말)는 봉투에 싣지 않고 서버 로그와 `sillok ingest` 의 stderr 에만 싣는다. DSN 의 암호 조각은 거기서도 지운다. ④ 연결은 살아 있는데 서버가 문장을 거절한 것과 읽을 수 없는 DSN 은 그대로 `INTERNAL` 이다. ⑤ Service 는 어떤 요청도 스스로 다시 보내지 않는다 | D21 의 코드 표 · D82 가 받아들인 대가 · D32 의 "연결이 끊긴 경우의 `INTERNAL`" |

### 왜

2026-12-23 의 전체 감사가 쟀다 — 붙은 뒤에 망이 조용히 끊기면 요청이 돌아오지 않았다. `connect_timeout` 은 붙을 때만 듣는다.
TCP 는 상대가 사라진 것을 스스로 모르고, 원장이 인터넷 건너에 있으면(D92) 노트북을 덮거나 망을 바꾸는 것만으로 이 장면이 된다.
MCP 도구를 부른 모델은 답도 오류도 받지 못한 채 선다. 그동안 요청은 D82 의 자리를 쥔다.

DB 가 꺼져 있을 때의 답도 `INTERNAL` `internal error` 하나였다. 모델에게는 "코드가 고장 났다" 와 "잠시 뒤 다시" 가 같은 말이다.
더 나쁜 것은 쓰기다 — `save_event` 는 멱등이 아니라서(D24) 다시 보내면 행이 둘이 된다. 다시 보내도 되는지는 **붙기 전에 실패했는가**가 가른다.
그래서 문구가 둘이다(②). 붙지 못했으면 아무것도 쓰이지 않았다. 붙은 뒤에 끊겼으면 `COMMIT` 이 닿았는지 이쪽은 알 수 없다 — `search_events` 로 확인하고 다시 보낸다.

**시계는 이 프로세스의 것이다**(①). 서버의 `statement_timeout` 은 끊긴 망 너머에서 말하지 못한다. 왕복 하나를 재므로 여러 문장을 도는 색인은 전체 시간에 묶이지 않는다.
취소를 청하는 까닭은 락이다 — 이쪽만 떠나면 서버의 백엔드는 락 뒤에 계속 서 있다가, 락이 풀리는 순간 떠난 요청의 쓰기를 싣는다.

### D100 선택지

| A | B | C | 버린 이유 |
|---|---|---|---|
| **클라이언트 시계 + 새 코드** | 서버의 `statement_timeout` · TCP keepalive | 시한만 두고 코드는 `INTERNAL` 그대로 | B 는 둘을 합쳐도 샌다 — 앞은 망이 끊기면 듣지 않고, keepalive 의 간격은 운영체제마다 다르고 락 뒤의 기다림은 못 본다. C 는 모델이 다시 보내도 되는지 모른다 |

| 구현에서 버린 것 | 까닭 |
|---|---|
| `BUSY` 를 같이 쓴다 | `BUSY` 는 아무것도 하지 않았다는 뜻이라 바로 다시 보내도 된다. 끊긴 쓰기는 그렇지 않다 |
| 읽기 도구는 스스로 한 번 다시 한다 | 죽은 DB 앞에서 기다림이 두 배가 되고, 어느 도구가 안전한지의 목록이 하나 는다. 다시 부르는 것은 부르는 쪽이 한다 |
| 사유를 봉투에 싣는다 | 드라이버의 말에는 호스트와 역할 이름이 있다. D21 이 `INTERNAL` 에 건 것과 같은 까닭이다 |
| 러너(`sillok migrate`)에도 시한을 둔다 | 인덱스를 만드는 마이그레이션은 정당하게 길다. 운영자가 앞에 있다 |

### D100 이 받아들이는 대가

- `REQUEST_LIMIT` 보다 오래 걸리는 질의 하나는 정당해도 끊긴다. D23 · D34 의 질의는 필터 안의 행만 보고 색인은 따로 긴 시한을 갖는다
- 시한이 지난 요청은 취소를 청하는 동안 `CANCEL_LIMIT` 만큼 더 선다
- 망이 끊긴 채 취소도 닿지 못하면 서버의 백엔드는 서버가 알아챌 때까지 남는다
- `database connection lost` 는 쓰지 않는 도구에서도 같은 문구다. 읽기였으면 그냥 다시 부르면 된다
- 색인 중에 끊기면 run 행은 `running` 으로 남고 다음 run 이 회수한다 (D32). 취소도 닿지 못한 끊김이면 남은 백엔드가 색인의 락을 쥐고 있어, 서버가 알아챌 때까지 그 `project` 의 색인은 `CONFLICT` 다
- 망이 조용할 때 누른 Ctrl-C 는 시한이 지나야 듣고 `UNAVAILABLE` 로 끝난다. 드라이버가 먼저 취소를 청하고 답을 기다린다

## D101 — Q61 의 답: 어미를 더 떼고, 목록에 적은 두 자 명사는 한 자로 줄이지 않는다 (2026-12-23 확정)

[open-questions.md](../docs/open-questions.md) W절 Q61 을 닫는다. **단계를 막지 않는다.**
D96 ① 의 꼬리 목록과 "떼면 한글 한 자가 남는" 자리의 규칙을 고친다. 덮음의 수 0.45 · 무게 · 순서는 그대로다. 질의 쪽만 바뀌어 재색인이 없다.

| ID | 선택 | 결정 내용 | 개정 대상 |
|---|---|---|---|
| D101 | B | ① 꼬리 목록에 `합니다` · `할지` · `해서` · `하도록` · `했는지` · `한다면` 같은 `하다` · `되다` 의 어미와 `차이란` · `차이라면` 의 `란` · `라면` 을 더한다. 목록은 코드 상수 `KO_TAILS` 다. ② 두 자 이상의 꼬리를 떼어 한글 한 자가 남을 자리에서, 어절의 앞 두 자가 **지킬 명사**(코드 상수 `KO_SHORT_NOUNS` — `결과` · `경로` · `부하` · `이해` · `차이` 들)면 그 명사를 남긴다. `결과는` 은 `결` 이 아니라 `결과` 다. 목록에 없으면 뗀다 | D96 ① |

### 왜

2026-12-23 의 전체 감사가 쟀다. D96 은 한 자 꼬리만 막아서 `평가` 는 지켰지만, 두 자 꼬리는 그대로 떼어 `결과는` 이 `결` 이 되고 `경로는` 이 `경` 이 됐다.
머리 일치라 `결` 은 `결정` 에 맞는다 — 이 저장소의 청크 630 가운데 439 다. 거꾸로 `저장할지` · `검증합니다` 는 아무것도 떼지 못해 문서에 없는 낱말이 되고, 그 무게가 나머지 낱말을 덮는다.

D96 과 같은 색인(청크 630 · 이벤트 167)과 같은 질의로 쟀다. "지금" 의 행이 D96 의 결정 행과 같은 수를 내는 것을 먼저 확인했다.

```text
                          고르는 셋   검증 셋    이벤트     색인 밖에서 행    두 자 명사가     한 자 명사를     어미를 못
                          N    K     N    K     N    K    문서  이벤트      한 자로 줄어듦    못 찾음          접은 꼴
D96                       25   36    15   21    39   49   8     8           76 / 2651       154 / 742       84 / 144
② 만                      25   36    15   21    39   49   8     8           28              154             84
① 만                      25   36    15   21    40   49   8     8           76              128             4
① + ② (결정)              25   36    15   21    40   49   8     8           28              128             4
① + 첫 글자로 막기         25   36    15   21    40   49   8     8           28              170             4
① + ② + 받침 뒤의 `이`     25   36    14   21    40   49   8     8           16              106             4
```

행을 5 · 20 · 60 · 150 으로 줄인 `project` 에서도 결정 행은 어느 칸도 내려가지 않았고, 이벤트의 N 은 2–3 % 포인트 올랐다.
**질의 셋의 수는 거의 움직이지 않는다** — 그 셋에 `결과는` · `저장할지` 같은 꼴이 드물어서다. 이 결정의 근거는 오른쪽 세 칸이다.
그 칸은 문법에 맞는 이음만 센다 — 받침이 있는 명사 뒤의 `가` · `는`, 없는 명사 뒤의 `은` · `과` 는 뺐다.

**② 는 막을 것이 아니라 지킬 것을 적는다.** 첫 판은 꼬리의 첫 글자(`과` · `로` · `하` · `되` …)로 막았고, 다음 판은 막을 꼬리(`과는` · `로는` · `하는` …)를 적었다. 위의 표만 보면 셋이 비슷하다.
리뷰가 라운드마다 표 밖의 흔한 물음에서 0건을 찾았다 — `키인가요`, `뭐라고 하나요`, `왜 안되나요`, `원하는 문서만`. 한 자 뒤의 꼬리를 잘못 막으면 어절이 통째로 없는 낱말이 되어 나머지의 무게를 덮는다.
거꾸로 지킬 명사가 목록에서 빠지면 한 자로 줄어 범위만 넓어진다 — D96 과 같다. 그래서 기본은 떼는 것이다.
두 리뷰가 쓴 물음 383씩을 D96 의 꼬리와 견주었다. 이 절을 넣기 전의 문서를 1,500자로 자른 청크로 흉내 낸 값이다.

```text
                       행이 있다가 0건이 됨    0건이다가 행이 나옴
                       3차     4차            3차     4차
첫 글자로 막는다          27      33             9       26
막을 꼬리를 적는다         2       23             11      42
지킬 명사를 적는다 (결정)  1       5              11      46
```

남은 여섯은 `성과` · `저하` 처럼 지킨 명사가 그 문서에 없거나, 하나뿐이던 행을 잃은 것이다.

### D101 선택지

| A | B | C | 버린 이유 |
|---|---|---|---|
| 목록만 늘린다 | **목록 + 지킬 두 자 명사** | 문서에 없는 낱말의 무게를 0 으로 본다 | A 는 `결과는` 을 `결` 로 둔다. C 는 모르는 낱말을 물어도 아는 낱말 하나로 행을 낸다 — "빈 결과 = 없음" 이 뜻을 잃는다(D96 이 덮음 규칙을 둔 까닭) |

| 구현에서 버린 것 | 까닭 |
|---|---|
| 꼬리의 첫 글자나 꼬리 목록으로 막는다 | 위의 둘째 표 |
| 받침 뒤의 한 자 꼬리 `이` 도 뗀다 (`값이` → `값`) | 검증 셋이 하나 줄고, 색인에 없는 명사 마흔 가운데 행을 낸 것이 둘에서 다섯이 됐다 |
| 어절을 색인에 있는 낱말과 맞춰 보고 꼬리를 고른다 | 질의마다 색인을 한 번 더 읽고, 같은 질의가 `project` 마다 다르게 읽힌다 |

### D101 이 받아들이는 대가

- 지킬 명사의 목록에 없는 두 자 명사는 한 자로 줄어든다 — `활로는` 은 `활` 이다. 표의 28 은 `새로` · `바로` 같은 부사와 `줄이` 같은 동사 줄기에 조사를 붙인 꼴이다
- 지킨 명사와 글자가 같은 동사는 명사로 읽는다 — `피해야` 는 `피해` 다
- 한 자 명사 뒤의 한 자 꼬리는 D96 그대로다 — `표로` · `값과` 는 떼지 않는다
- 한 자 줄기의 동사는 한 자가 된다 — `정할지` 는 `정`, `구하나요` 는 `구` 다. `정` 은 `정본` 에도 맞는다. 그대로 두면 없는 낱말이라 0건이다
- `란` 으로 끝나는 긴 명사는 짧아진다 — `입력란` 은 `입력` 이다. 머리 일치라 찾던 행은 그대로 맞고 범위만 넓어진다. 홀로 선 `란` · `라면` 은 조사로 보고 버린다(`` `sillok`란 `` 의 `란` 이 없는 낱말로 남지 않게)

## D102 — Q62 의 답: 색인은 실린 저장소를 적어 두고, 다른 저장소의 run 은 건너뛴다 (2026-12-23 확정)

[open-questions.md](../docs/open-questions.md) W절 Q62 를 닫는다. **단계를 막지 않는다.**
D89 ② 의 판정에 하나를 더한다. 라벨(D90)의 유도와 `force` 는 그대로다.

| ID | 선택 | 결정 내용 | 개정 대상 |
|---|---|---|---|
| D102 | B | ① 색인 run 은 `remote.origin.url` 이 가리키는 저장소를 `kb_ingest_runs.origin` 에 적는다. 꼴은 소문자 `호스트/경로` 이고 `.git` · 사용자 이름 · 토큰 · 포트 · 질의 문자열을 버린다 — `https` 와 `ssh` 로 받은 두 PC 가 같은 값을 낸다. 디스크 경로와 공유 폴더, 원격이 없는 저장소는 `NULL`(모름)이다. ② 색인의 저장소는 마지막 `ok` · `partial` run 가운데 `origin` 을 아는 것의 값이다. 그 값과 새 run 의 값을 **둘 다 알고 서로 다르면** `other-origin` 으로 건너뛴다. `outdated-software` 다음, 커밋보다 먼저 본다. 호스트에 점이 없거나 끝 마디에 `-` 가 있으면(`github.com-work`) `~/.ssh/config` 의 별칭으로 보고 경로만 비교한다. ③ `force` 는 이 판정도 건너뛰고, 그 run 이 `origin` 을 알면 색인의 저장소가 바뀐다. ④ `kb_status` 의 `index_origin` 은 마지막 `ok` · `partial` run 의 `origin` 이다 — 그 run 이 몰랐으면 `null` 이다. ② 의 값이 아니라 지금 본문이 온 곳을 말한다. ⑤ 주인을 모르는 색인에서 `origin` 을 아는 자동 색인은 `up-to-date` 로 끝내지 않고 한 번 돈다 — 주인을 적는다 | D89 ② · D98 ⑥ |

### 왜

라벨은 `origin` 의 마지막 이름이라 `회사/api` 와 `개인/api` 가 같고, 포크는 언제나 원본과 같다. 2026-12-23 의 전체 감사가 둘을 쟀다.

- 포크는 원본의 마지막 커밋을 품고 있다. 커밋 순서만 보면 앞으로 간 것이라 **원본의 색인을 통째로 바꾼다.** 그 뒤로 원본의 PC 는 `unknown-base` 로 멈춘다
- 이름만 같은 저장소는 `unknown-base` 로 건너뛴다. 그러나 그 PC 의 AI 는 남의 문서를 자기 저장소의 것으로 읽고, `kb_status` 도 그것을 말하지 않았다

`origin` 을 적는 값이 공유 DB 와 `kb_status` 에 실리므로 주소를 그대로 적지 않는다 — `https://사용자:토큰@…` 의 토큰과 디스크 경로의 사용자 이름이 샌다.

### D102 선택지

| A | B | C | 버린 이유 |
|---|---|---|---|
| 겹치면 사람이 `SILLOK_PROJECT` 로 가른다(D89 그대로) | **run 에 `origin` 을 적고 비교한다** | 라벨을 `소유자-이름` 으로 바꾼다 | A 는 겹친 줄을 모른 채 색인이 바뀐다. C 는 지금의 라벨을 모두 바꿔 이벤트(원본이 없는 데이터)가 옛 라벨에 남는다 |

| 구현에서 버린 것 | 까닭 |
|---|---|
| 첫 커밋(root commit)으로 비교한다 | 포크는 첫 커밋이 같다. 얕은 클론은 첫 커밋을 모른다 |
| 모르는 것과 아는 것을 다르다고 본다 | 원격 없이 쓰던 저장소와 디스크에서 받은 클론이 갑자기 멈춘다 |
| 가드가 마지막 run 의 값만 본다 | 모르는 run 하나가 끼면 그다음에는 아무 저장소나 색인을 가져간다 |

### D102 가 받아들이는 대가

- 한 저장소의 주소가 둘인 곳이 있다 — Azure DevOps 와 Bitbucket Server 는 `https` 와 `ssh` 의 경로가 다르고, Azure DevOps 는 옛 호스트(`이름.visualstudio.com`)도 남아 있다. 그런 저장소는 PC 마다 같은 주소를 쓴다
- 점이 든 다른 꼴의 별칭(`work.github.com`)은 진짜 호스트와 가를 수 없어 다른 저장소로 본다. `sillok ingest` 는 `other-origin` 으로 멈춘다 — 별칭을 `github.com-work` 꼴로 짓는다
- 저마다 자기 포크를 `origin` 으로 둔 PC 들이 한 라벨을 쓰면 먼저 색인한 저장소의 것만 나아간다. 색인할 저장소를 `origin` 으로 둔 PC 가 색인을 맡는다
- 주인을 모르는 색인에서 blob 이 빠진 부분 클론이 먼저 자동 색인을 돌리면 세션마다 `failed` 나 `partial` run 이 하나씩 남는다. 본문은 그대로이고, 온전한 클론이 한 번 돌면 멈춘다
- `url.<…>.insteadOf` 로 줄인 주소는 줄인 꼴 그대로 본다. 소유자까지 줄였으면(`work:app`) 다른 저장소가 된다
- 주소의 경로에 넣은 토큰(`https://프록시/<토큰>/…`)은 저장소 이름과 가를 수 없어 소문자로 접힌 채 남는다. 토큰은 자격 증명 도우미나 `@` 앞에 둔다
- ssh 서버의 홈에 둔 저장소(`nas:/home/kim/app`)는 경로에 든 이름이 남는다
- 별칭의 호스트는 무엇이든 될 수 있다. 호스트가 다르고 소유자와 이름이 같은 두 저장소는 별칭을 거친 run 뒤에 서로의 색인을 바꿀 수 있다
- 원격을 모르는 run(원격 없는 저장소 · 이 결정 전의 판)은 지금처럼 커밋으로만 막는다. 포크를 원격 없이 두면 색인을 바꾸고, 그때 `index_origin` 은 `null` 이다
- 저장소의 호스트나 소유자가 바뀌면 `other-origin` 으로 멈춘다(이름이 바뀌면 `SILLOK_PROJECT` 가 없는 한 라벨도 바뀌어 새 색인이 된다). 모든 PC 의 `origin` 을 새 주소로 고치고, 한 PC 에서 `git fetch` 한 뒤 한 번 `--force` 로 돌린다. 옛 주소를 둔 PC 는 그 뒤로 건너뛴다 — 그 PC 가 `--force` 를 돌리면 색인이 옛 저장소로 되돌아간다
- 대소문자를 가리는 호스트의 두 저장소(`a/X` 와 `a/x`)는 같은 것으로 본다
- 이 결정 전의 run 은 `NULL` 이다. `origin` 을 아는 첫 run 이 주인을 정한다 — 그 run 이 포크의 것이면 원본과 같은 커밋이어도 포크가 주인이다. 그때는 `SILLOK_PROJECT` 로 포크의 라벨을 가르고 원본에서 한 번 `--force` 로 돌린다

### D102 가 닫지 않는 것

- **이벤트는 여전히 섞인다.** `save_event` 는 라벨만 보고, 라벨이 같은 두 저장소의 사건은 한 원장에 쌓인다. 겹친 줄을 알게 된 뒤 라벨을 가르는 것은 사람이다
- 검색은 막지 않는다. 겹친 라벨의 PC 는 그 색인을 그대로 읽는다 — `index_origin` 의 소유자와 이름이 자기 저장소와 다르면 남의 문서다

## D103 — Q63 의 답: 원격의 기본값 브랜치를 따라가고, 저장소를 열지 못한 까닭을 말하고, 행이 적은 이름으로 파일을 열지 않는다 (2026-12-24 확정)

[open-questions.md](../docs/open-questions.md) W절 Q63 을 닫는다. **단계를 막지 않는다.**
원천을 고르는 순서(D88 ①)와 순서 가드(D89 · D102)는 그대로다.

| ID | 선택 | 결정 내용 | 개정 대상 |
|---|---|---|---|
| D103 | A | ① 자동 fetch 가 성공하면 같은 시한 안에서 원격에 기본값 브랜치를 묻고(`git ls-remote --symref origin HEAD`), 이 클론이 그 브랜치를 받으면 `refs/remotes/origin/HEAD` 를 그리로 옮긴다(`git symbolic-ref`). 받는지는 `remote.origin.fetch` 로 가른다 — 모든 브랜치를 받는 기본 꼴이거나 그 브랜치를 제 이름으로 받는 줄이 있어야 하고, 빼는 줄(`^…`)이 있거나 브랜치의 이름이 `HEAD`(대소문자를 가리지 않는다)면 옮기지 않는다. 묻거나 옮기지 못해도 fetch 는 성공이고 있는 이름으로 계속한다. `remote.origin.followRemoteHEAD` 나 `fetch.followRemoteHEAD` 가 어느 설정에든 있으면 옮기지 않는다 — 그 이름을 어떻게 다룰지는 git 과 사용자의 것이다(저장소 설정에 둔 `fetch.followRemoteHEAD` 는 그보다 앞에서 D99 ① 이 fetch 째 막는다). 손으로 부른 `sillok ingest` 는 지금처럼 원격에 닿지 않는다. ② git 이 저장소를 열지 못하면 까닭을 가른다 — 저장소가 아니다 · 주인을 확인하지 못했다(`safe.directory` 를 더하는 명령을 싣는다) · 그 밖(깨진 설정, 사라진 주 클론 따위)은 `git status` 로 보라고 한다. run 의 사유는 공유 DB 에 남으므로 이 고정 문장만 싣는다. 저장소를 연 뒤에 실패한 git 도 같다 — 사유는 우리 문장이고, 거기 드는 것은 명령의 이름 · 종료 코드 · ref 의 이름 · 객체의 SHA 뿐이다. git 이 찍은 줄은 디스크 경로가 있어 이 PC 에만 찍는다(`꺼짐` 줄과 서버 로그). ③ 행이나 run 에 적힌 커밋은 SHA 전체(소문자 16진 40자 또는 64자)일 때만 git 에 넘긴다 — 아니면 이 저장소에 없는 커밋이다. `get_file` · `save_doc` 은 ingest 가 문서로 실을 수 없는 경로(D9 밖 · `.md` 아님 · D47 목록)를 행이 있어도 `NOT_FOUND` 로 답한다 | D36 의 허용 목록 · D88 ① 의 `origin/HEAD` · D88 ⑥ 의 사유 · D90 ① 의 fetch · D99 ② 의 전송 |

### 왜

셋 다 2026-12-23 의 전체 감사가 찾았고 2026-12-24 에 다시 쟀다.

**①** — `git fetch` 는 `origin/HEAD` 를 옮기지 않는다. 원격이 `main` 을 `trunk` 로 바꾸면 새 커밋은 `origin/trunk` 로 오는데 색인은 `origin/main` 의 마지막 커밋에 머물렀다.
옛 브랜치를 지워도 같았다 — fetch 는 지워진 브랜치를 걷지 않는다. 오류가 없고 run 도 `up-to-date` 라 아무도 모른다. git 2.45 와 2.55 에서 같았다.

**②** — 외장 드라이브나 다른 계정이 만든 폴더를 git 이 거절하면 우리는 "Git 저장소가 아니다" 라고 말했다. 저장소인 줄 아는 사용자에게는 고칠 길이 없는 말이다.

**③** — 색인은 허용 목록이지만(D36) 행을 넣는 것은 공유 DSN 을 든 누구나 한다. `commit_sha` 에 `refs/heads/비공개`, `path` 에 `src/settings.py` 를 적은 행이
다른 PC 의 `get_file` 에서 푸시하지 않은 브랜치의 그 파일을 열었다. ingest 가 적는 꼴은 정해져 있으니 그 꼴만 믿는다.

### D103 선택지

| A | B | C | 버린 이유 |
|---|---|---|---|
| **fetch 뒤에 원격에 묻고 `origin/HEAD` 를 옮긴다** | 물은 답을 그 run 에만 쓴다 | `git remote set-head origin -a` 를 사람에게 시킨다 | B 는 자동 색인과 손으로 부른 `sillok ingest` 가 다른 브랜치를 본다. C 는 색인이 멈춘 줄을 알아야 칠 수 있다 |

| 구현에서 버린 것 | 까닭 |
|---|---|
| `git remote set-head origin --auto` 하나로 한다 | git 2.47 의 그 명령은 `core.hooksPath` 를 비워도 저장소의 `reference-transaction` 훅을 돌렸다(실측). D99 가 막은 길이 다시 열린다 |
| git 의 첫 줄을 run 의 사유에 그대로 싣는다 | 주인 문제 · 사라진 주 클론 · 깨진 `.git` 파일의 첫 줄에는 사용자 이름이 든 디스크 경로가 있고, run 의 사유는 공유 DB 에 남는다 |
| 받아 둔 이름이 있거나 그 커밋이 원격이 말한 것과 같으면 옮긴다 | 받는 브랜치를 좁힌 클론에 남은 옛 `origin/trunk` 로 옮겨, `main` 을 따라가던 색인이 멈췄다(실측). 지금 커밋이 같아도 다음부터 받지 않는다 |
| 행의 커밋이 대상 커밋의 조상인지도 본다 | 기록을 다시 쓴 저장소의 온전한 행이 다음 색인까지 열리지 않는다. SHA 를 아는 사람만 남는 길이다 |

### D103 이 받아들이는 대가

- 세션이 뜰 때 원격에 한 번 더 붙는다. 같은 20초 안이다
- 받는 브랜치를 손으로 바꾼 클론은 그 줄이 위의 두 꼴이 아니거나, 다른 브랜치를 빼는 줄이라도 하나 있으면 옮기지 않는다 — 전처럼 있는 이름에 머문다
- `fetch.followRemoteHEAD` 를 전역이 아니라 저장소 설정에 두면 D99 ① 의 허용 목록에 없는 키라 fetch 전체가 돌지 않는다. 그 키를 아는 git 으로 재기 전에는 더하지 않는다
- `origin/HEAD` 를 일부러 다른 브랜치로 둔 저장소는 다음 세션에 원격의 것으로 돌아간다. 그대로 두려면 `git config remote.origin.followRemoteHEAD never` 다
- 새 기본값 브랜치가 마지막으로 색인한 커밋을 품지 않으면 순서 가드가 건너뛴다(D89) — 갈라졌으면 `diverged`, 그 커밋의 조상이면(`develop` 에서 `main` 으로 바꾼 저장소) `behind` 다. 전에는 옛 브랜치를 말없이 따라갔다. 의도한 것이면 한 번 `--force` 다
- 브랜치 하나만 받는 클론(`--single-branch`)은 새 기본값 브랜치를 받지 않아 옛 이름에 머문다
- run 의 사유만으로는 저장소를 연 뒤의 git 실패를 다 알 수 없다. git 의 줄은 그 run 을 돈 PC 의 stderr 에 있다
- 공유 DSN 을 든 사람이 SHA 를 알면, 그 커밋의 D9 문서는 여전히 행으로 가리킬 수 있다

## D104 — Q64 의 답: `sillok mcp` 는 DB 가 없어도 도구를 열고, 프로그램이 제 판을 말한다 (2026-12-24 확정)

[open-questions.md](../docs/open-questions.md) W절 Q64 를 닫는다. **단계를 막지 않는다.**
스키마 없이 DB 를 만지지 않는다는 D17 의 뜻은 그대로다 — 바뀌는 것은 닿지 못했을 때 프로세스를 끝내느냐다.

| ID | 선택 | 결정 내용 | 개정 대상 |
|---|---|---|---|
| D104 | A | ① `sillok mcp` 는 뜰 때 DB 에 닿지 못하면 stderr 에 사유를 적고 도구를 연다. 확인이 `src/sillok/cli.py` 의 `START_LIMIT` 안에 끝나지 않아도 도구를 열고, 확인은 뒤에서 이어 돈다 — 그동안의 호출은 그 결과를 기다린다. 닿지 못한 것은 서버가 답하지 않거나 붙기를 거절했거나(암호 포함) 확인하는 도중에 연결이 끊긴 것이다. 형식은 읽히는데 값이 틀린 DSN(포트 · `sslmode`)도 여기 든다. 형식을 읽을 수 없는 DSN · 트랜잭션 모드 포트(D93) · 열 수 없는 동봉 인증서(D95 — 파일이 없거나, Windows 의 libpq 가 읽지 못하는 경로다) · 닿은 뒤의 거절(낡은 스키마 · 역할 · 실패한 마이그레이션)은 전처럼 종료 코드 1 이다. ② 도구를 부를 때마다 시작 때의 확인 전부(D17 의 적용 또는 D92 의 도장)를 먼저 하고, 한 번 되면 다시 하지 않는다. 닿지 못했으면 그 도구의 답은 `UNAVAILABLE` 의 `database unreachable; nothing was written` 이다(D100 ②). 확인은 한 번에 하나만 돌고, 그동안 기다린 호출은 그 실패를 같이 쓴다. 확인의 왕복에도 D100 ① 과 같은 시한이 있다(`src/sillok/migrations.py` 의 `CHECK_LIMIT`) — 시한을 넘긴 것은 닿지 못한 것이다. 클라이언트가 stderr 를 닫아 사유를 적지 못해도 같다. ③ 도구를 연 뒤의 확인에서 거절당하거나 마이그레이션 파일이 사라져 잴 수 없으면 stderr 에 사유를 적고 프로세스를 종료 코드 1 로 끝낸다. 자동 색인(D90 ①)은 확인이 된 다음에 뜬다. ④ `sillok --version` 이 판 · 색인 규칙의 판 · 이 프로그램이 아는 스키마의 판 · 깔린 폴더를 한 줄로 찍는다. `kb_status` 의 `software` 는 앞의 셋(`version` · `rules_version` · `schema_version`)만 싣는다 — 폴더 · DSN · 호스트 · 역할은 싣지 않는다. ⑤ `sillok serve` · `ingest` · `migrate` 는 그대로다 — 닿지 못하면 종료 코드 1 이다 | D17 의 "stdio 도 시작 전에" · D19 의 표면 · D45 의 시작 전 적용 · D90 ① |

### D104 의 까닭

둘 다 2026-12-23 의 전체 감사가 찾았다.

**①②③** — 노트북을 열 때 망이 아직 없으면 `sillok mcp` 가 끝나고, 망이 돌아와도 그 세션에는 도구가 없다. Claude Code 는 stdio 서버를 스스로 다시 띄우지 않는다.
세션의 AI 는 원장이 없는 줄 알고 사건을 적지 않은 채 일을 마친다. `serve` 는 컨테이너가 다시 띄우므로 끝내는 쪽이 맞다 — 열어 두면 건강해 보인다.

**④** — 플러그인은 PC 마다 따로 올린다. 색인 규칙의 판이 낮은 PC 는 `outdated-software` 로 건너뛰고(D89) 스키마보다 새 PC 는 뜨지 않는데(D92), 어느 PC 가 무슨 판인지 물을 길이 없었다.
패키지의 판은 릴리스마다 오르지 않아 PC 를 가르지 못한다 — 가르는 것은 규칙의 판과 스키마의 판, 그리고 폴더 이름이다.

### D104 선택지

| A | B | C | 버린 이유 |
|---|---|---|---|
| **도구를 열고 부를 때 다시 붙는다** | 뜰 때 몇 번 더 시도하고 끝낸다 | 뒤의 스레드가 붙을 때까지 묻는다 | B 는 세션 시작을 붙잡고도 망이 늦으면 같다. C 는 아무도 부르지 않는 세션이 DB 를 계속 두드린다 |

| 구현에서 버린 것 | 까닭 |
|---|---|
| 늦은 확인에서 거절당하면 그 호출만 오류로 답한다 | 낡은 스키마는 기다려서 풀리지 않고, 알맞은 오류 코드도 없다. 시작 때와 같이 끝내야 한 사유에 한 모습이다 |
| 확인이 끝날 때까지 도구를 열지 않는다 | 붙는 시한은 주소마다 든다. 풀러의 이름이 주소 셋으로 풀리면 패킷이 버려지는 망에서 31초이고(2026-12-24 리뷰의 실측), Claude Code 는 30초에 서버를 버린다 |
| 암호가 틀린 것은 끝낸다 | 드라이버가 붙기 전의 실패를 가르는 값을 주지 않아 문구로 골라야 한다. 사유는 stderr 에 그대로 있다 |
| `kb_status` 에 깔린 폴더를 싣는다 | 디스크 경로에 사용자 이름이 있고 도구의 답은 대화에 실린다 |

### D104 가 받아들이는 대가

- DB 가 없는 동안 도구 호출 하나가 붙는 시한만큼 기다린다 — 시한은 DB 의 이름이 가리키는 주소마다 든다
- 암호나 DSN 의 값이 틀린 PC 는 도구가 보이는데 전부 `UNAVAILABLE` 이다. 까닭은 stderr 에만 있다
- 늦은 확인에서 거절당하면 부른 도구는 답 없이 끊긴다. 까닭은 stderr 에 있다
- 주인의 DSN 을 든 PC 에서 처음 적용이 늦게 돌면 그 첫 호출이 적용이 끝날 때까지 기다린다. 적용에는 왕복의 시한이 없고, 적용하다 끊긴 것은 실패한 마이그레이션이라 프로세스가 끝난다
- 다른 PC 의 판은 그 PC 에서 물어야 한다. 원장에 적지 않는다
- 클라이언트가 stderr 의 읽는 끝을 닫은 채면 뜰 때의 거절도 끝나기는 하지만 종료 코드가 1 이 아닐 수 있다 — 파이썬이 남은 글을 비우다 실패한 값이다

## D105 — Q65 의 답: 저장소 하나가 공유 DB 를 채우지 않게 크기의 상한을 둔다 (2026-12-24 확정)

[open-questions.md](../docs/open-questions.md) W절 Q65 를 닫는다. **단계를 막지 않는다.**

| ID | 선택 | 결정 내용 | 개정 대상 |
|---|---|---|---|
| D105 | A | ① 크기는 **실리는 크기**로 잰다 — 청크마다 본문과 거기 다시 실리는 제목 경로의 UTF-8 바이트에 `ROW_BYTES` 를 더하고, 문서마다 경로의 바이트와 `ROW_BYTES` 를 한 번 더한다. 문서 하나는 `src/sillok/ingest.py` 의 `MAX_DOCUMENT_BYTES` 까지다. 넘으면 그 문서의 실패 `too-large` 다(D98) — 옛 행은 남는다. 파일의 크기가 이미 그것을 넘으면 읽지 않고, 청크로 나누다 넘으면 그 자리에서 멈춘다. 자동이든 손이든 같고 푸는 플래그는 없다. ② 자동 색인(D90)은 실을 문서의 실리는 크기를 더해 `src/sillok/service.py` 의 `AUTO_TOTAL_BYTES` 를 넘으면 `too-big` 으로 건너뛴다. 파일의 크기만 더해도 넘으면 읽지 않는다. 같은 내용이라도 경로마다 세고, 실을 수 없는 문서는 세지 않는다. 순서 가드(D89 ②)를 지난 다음에 본다. run 행은 없고 stderr 한 줄이 크기와 다음 걸음을 말한다 — 읽지 않았으면 그 크기가 파일의 것이고 실리는 크기는 재지 않았다고 말한다. ③ 손으로 부른 `sillok ingest` 와 `POST /v1/ingest` 에는 합계의 상한이 없다. 그것을 돌렸다고 다음 자동 색인이 풀리지도 않는다. ④ 라벨 하나의 색인을 지우는 것은 주인의 SQL 이다 — [operations.md](../docs/operations.md#라벨-하나의-색인을-지울-때). 도구도 CLI 명령도 만들지 않는다 | D89 ② 의 사유 · D90 ① · D98 ① 의 `too-large` |

### D105 의 까닭

2026-12-23 의 전체 감사가 찾았다. `sillok mcp` 는 여는 저장소마다 뜨므로(D97) 방금 받은 남의 저장소도 공유 DB 에 색인된다. 크기의 상한이 없었다.
그 DB 에는 다시 만들 수 없는 원장이 같이 있다. Supabase 무료 판은 조직의 하루 평균 DB 크기가 500 MB 를 넘으면 조직의 요청을 막고, 디스크 2 GB 의 95% 에서 읽기 전용이 된다
(2026-12-24 에 읽은 Supabase 문서). 어느 쪽이든 사건을 적지 못한다.

파일의 크기로는 막지 못한다. 청크마다 제목 경로를 다시 실으므로 긴 제목 하나 아래 짧은 절을 늘어놓은 2 MB 가 제목 경로만 수백 배로 붇고, 다 만들면 메모리도 그만큼 쓴다(2026-12-24 리뷰의 실측).
보통의 문서는 실리는 크기가 파일과 비슷하다 — 이 저장소는 1.2배, 절이 짧은 변경 이력은 5배쯤이다.

DB 가 느는 양은 모양마다 다르다. 실측(로컬 PG17, 표와 인덱스)에서 실리는 크기 20 MB 가 짧은 절뿐이면 20 MB 안팎, 낱말이 전부 다른 무작위 글이면 146 MB 를 늘렸다 — 잰 것 가운데 가장 큰 값이다.
상한을 다 쓴 자동 색인 한 번이 할당량의 3분의 1에 못 미친다. 이 저장소에서 가장 큰 문서(이 파일)는 실리는 크기로도 1 MB 에 못 미친다.

### D105 선택지

| A | B | C | 버린 이유 |
|---|---|---|---|
| **문서마다 상한, 자동 색인에만 합계의 상한** | 처음 보는 저장소는 묻고 색인한다 | 라벨마다 DB 크기를 재서 막는다 | B 는 MCP 서버가 사용자에게 물을 길이 없고, 쓰던 저장소마다 한 번씩 손이 간다. C 는 다른 라벨이 쓴 용량 때문에 내 색인이 멈춘다 |

| 구현에서 버린 것 | 까닭 |
|---|---|
| 손으로 한 번 색인한 라벨은 자동으로도 푼다 | 그 뒤 저장소가 얼마나 커지든 여는 것만으로 전부 다시 쓴다 |
| 파일의 크기만 잰다 | 제목이 긴 문서 하나가 상한 안에서 할당량을 넘긴다. 다시 재는 값은 보통 글 20 MB 에 1초가 안 된다 |
| 제목 경로를 자른다 | 유도 규칙이 바뀌고, 짧은 절 수십만 개는 그대로 남는다 |
| 상한을 넘는 문서를 앞부분만 싣는다 | 검색이 있는 글을 없다고 말한다. 빠진 문서는 `last_run` 에 보인다 |

### D105 가 받아들이는 대가

- 상한 아래의 저장소를 많이 열면 여전히 찬다. 지우는 길이 ④ 다
- 손으로 부른 색인은 DB 를 채울 수 있다 — 자동이 멈춘 줄이 크기를 말하고 사람이 고른다. 파일의 합만으로 멈췄으면 실리는 크기는 모르는 채다
- 합계가 상한을 넘는 저장소는 바뀔 때마다 손으로 색인해야 한다
- 새 커밋이 온 자동 색인은 문서를 두 번 읽고 두 번 나눈다
- 문서 행의 메타(`title` 등)는 실리는 크기에 세지 않는다. 제목 하나가 몇 MB 인 문서는 그만큼 더 싣지만, 자동 색인에서는 파일 크기의 합계가 묶는다
- 전에 실린 뒤 바뀌지 않은 문서는 실리는 크기가 상한을 넘어도 실패가 아니다 — 이미 실린 것이고 다시 나누지 않는다. 고치거나 규칙의 판이 오르면 그때 `too-large` 다
- 전에 실린 문서라도 파일이 상한을 넘으면 바뀌지 않았어도 run 마다 `too-large` 다. 옛 내용이 검색에 남고(D98 ②) 행의 커밋은 다시 찍히지 않는다 — 기록을 다시 쓴 저장소에서는 그 행을 `get_file` 로 열지 못할 수 있다
- 그런 문서가 있는 동안 run 이 `partial` 이라 자동 색인이 여는 때마다 돈다(D98 과 같다)

## D106 — Q66 의 답: 키가 있는 블록만 front matter 다 (2026-12-24 확정)

[open-questions.md](../docs/open-questions.md) W절 Q66 을 닫는다. **단계를 막지 않는다.**

| ID | 선택 | 결정 내용 | 개정 대상 |
|---|---|---|---|
| D106 | A | ① front matter 는 첫 줄이 `---` 이고, 닫는 줄이 `---` 뿐이며(뒤의 빈칸은 된다), 그 사이가 키의 줄로 된 블록이다. 0열에서 시작하는 줄은 `#` 주석이거나 키다 — 콜론 뒤는 빈칸이거나 줄 끝이고, 이름은 따옴표로 감쌌거나 YAML · 마크다운이 줄 앞에 따로 쓰는 글자(`*` `>` `[` 따위)로 시작하지 않으며, 번호 목록의 칸(`1. 목표:`)이나 밑줄로 감싼 강조(`__주의__:`)가 아니다. 이름에 빈칸이 든 키(`last updated:`)도 짧거나 따옴표로 감쌌으면 되지만, 이름에 빈칸이 없는 키가 하나는 있어야 한다. 키가 하나 나온 뒤에는 빈 줄과 들여 쓴 줄이, 값이 빈 키 뒤에는 목록의 칸(`- `)이(빈 줄을 지나면 아니다), 괄호를 열고 그 줄에서 닫지 않은 키 뒤에는 닫는 괄호(`]` `}`)만 있는 줄도 된다(그 뒤의 쉼표와 주석은 된다). 다른 줄이 하나라도 있으면 front matter 가 아니고 전부 본문이다. 정확한 식은 `src/sillok/ingest.py` 의 `_front_matter` 다. ② `RULES_VERSION` 을 5 로 올린다 — 이미 실린 문서도 다음 run 이 다시 만든다(D71). ③ 이 저장소의 게이트는 고치지 않는다. 게이트가 색인 대상으로 세는 문서가 모두 이 규칙으로도 front matter 를 갖는지는 검사가 본다 | D30 §7 의 "게이트와 같은 파서" · D71 의 판 |

### D106 의 까닭

2026-12-23 의 전체 감사가 찾았다. 구분선 `---` 로 시작하는 문서는 다음 구분선까지의 글이 메타로 읽혀 **색인에서 말없이 빠졌다** — run 은 `ok` 이고 검색만 0건이다.
`----` 나 `---글` 로 시작하는 줄도 닫는 울타리로 읽었다. 이 저장소의 게이트는 그런 문서를 막지만 다른 저장소의 문서는 아무도 막지 않는다(D5).

두 쪽의 잘못이 무게가 다르다. 본문을 메타로 읽으면 글이 사라지고 아무도 모른다. 메타를 본문으로 읽으면 몇 줄이 본문에 남고 검색된다. 가릴 수 없으면 본문이다.

규칙은 표본으로 맞췄다. 공개 문서 저장소 스물에서 `---` 로 시작하는 문서를 YAML 파서의 판정과 견줬다(2026-12-24 실측) — 파서가 객체로 읽은 것 가운데 셋만 놓쳤고(둘은 `aliases:` 다음에 빈 줄을 두고 목록을 시작한다), 객체가 아니라고 한 것을 메타로 읽은 것은 없다.
이름의 빈칸을 막은 첫 시안은 `external help file:` 을 쓰는 저장소 하나에서 문서 대부분을 본문으로 읽었다.

### D106 선택지

| A | B | C | 버린 이유 |
|---|---|---|---|
| **키의 줄만 있을 때 front matter 로 본다** | YAML 로 읽어 객체이면 front matter 로 본다 | `title` 같은 우리 키가 있을 때만 본다 | B 는 의존성이 늘고, `이 글의 목적: 설명` 한 줄도 객체다. C 는 우리 키가 없는 다른 저장소의 메타가 전부 본문이 된다 |

### D106 이 받아들이는 대가

- 키마다 들여 쓴 front matter, 빈칸이 든 키뿐인 것, 키보다 빈 줄이 먼저인 것(주석 다음의 빈 줄도 그렇다), 여러 줄 배열이나 따옴표 값을 0열에 이어 쓴 것, 0열의 목록 앞이나 가운데에 빈 줄을 두거나 앵커 · 태그만 단 키(`tags: &t`) 뒤에 0열의 목록을 둔 것은 본문이 된다. 제목은 첫 H1 이고 — 블록 안의 `# 주석` 줄이 제목이 될 수 있다 — `doc_type` · `status` 는 기본값이다
- 구분선으로 시작하고 첫 글이 `주의: …` 처럼 키 꼴이면 여전히 메타로 읽힐 수 있다 — 그 뒤가 키 꼴의 줄 · 제목 · 들여 쓴 줄뿐일 때다. `할 일:` 처럼 값이 빈 줄에 빈 줄 없이 이어진 목록도 메타다. 줄 전체를 감싼 강조(`_주의: 낡았다_`)와 `•` · `1.1.` 로 시작하는 목록도 키 꼴이면 가리지 못한다. 보통의 문단이나 다른 자리의 목록이 하나라도 있으면 본문이다
- 판이 오르므로 라벨마다 첫 run 이 모든 문서를 다시 만들고, 올리지 않은 PC 는 `outdated-software` 로 건너뛴다(D89)

## D107 — Q67 의 답: 플러그인은 휠이 있는 네 플랫폼에서 돈다 (2026-12-24 확정)

[open-questions.md](../docs/open-questions.md) W절 Q67 을 닫는다. **단계를 막지 않는다.**

| ID | 선택 | 결정 내용 | 개정 대상 |
|---|---|---|---|
| D107 | A | ① 플러그인(D97)이 지원하는 플랫폼은 Windows x64 · macOS Apple Silicon · Linux x64 와 arm64(glibc)다. 런타임 의존성이 모두 미리 빌드한 휠을 내는 곳이다. ② Intel Mac 과 Windows ARM64 는 지원하지 않는다고 README 가 말하고 Docker 스택을 가리킨다. ③ `uv.lock` 의 런타임 의존성이 ① 의 플랫폼마다 휠을 갖는지는 검사가 본다 — 의존성을 올리다 한 곳이 빠지면 PR 에서 운다 | D97 의 설치 길 |

### D107 의 까닭

2026-12-23 의 전체 감사가 찾았고 2026-12-24 에 `uv.lock` 으로 다시 셌다. 잠긴 판의 `cryptography` 에는 Intel Mac 과 Windows ARM64 의 휠이 없고 `psycopg-binary` 에는 Windows ARM64 의 휠이 없다.
`cryptography` 는 그 뒤의 판에서 Windows ARM64 의 휠을 다시 내지만 `psycopg-binary` 가 남아 결론은 같다.
그 플랫폼의 파이썬으로 도는 플러그인은 의존성을 소스로 빌드하려다 컴파일러가 없어 실패하고, Claude Code 에는 연결 실패로만 보인다.

### D107 선택지

| A | B | C | 버린 이유 |
|---|---|---|---|
| **지원하는 플랫폼을 적고 검사로 지킨다** | 휠이 있던 옛 판의 `cryptography` 에 묶는다 | 순수 파이썬의 `psycopg` 와 시스템 `libpq` 를 쓴다 | B 는 보안 수정을 받지 못한다. C 는 PC 마다 `libpq` 를 깔아야 하고 `cryptography` 는 그대로 남는다 |

### D107 이 받아들이는 대가

- 두 플랫폼의 사용자는 Docker 를 깔아야 한다. 그 길에는 여는 저장소마다 도는 자동 색인이 없고, `docker-compose.yml` 의 `api` 는 그 PC 의 컨테이너 DB 에만 붙는다 — 원장을 다른 PC 와 나누지 않는다
- Windows ARM64 에서 x64 파이썬을 에뮬레이션으로 돌리면 x64 의 휠이 깔릴 수 있다. 재지 않았으므로 지원한다고 말하지 않는다
- CI 가 실제로 돌리는 것은 셋이다(D91). Linux arm64 는 휠이 있다는 것까지만 본다
- musl 의 Linux(Alpine 따위)는 휠이 있어도 약속하지 않는다 — 돌려 보지 않았다
- 검사는 휠이 요구하는 OS 의 최소 판을 보지 않는다 — 오래된 배포판에서 휠이 있어도 깔리지 않을 수 있다

## D108 — Q68 의 답: `project` 는 소문자로 접어 받는다 (2026-12-24 확정)

[open-questions.md](../docs/open-questions.md) W절 Q68 을 닫는다. **단계를 막지 않는다.**

| ID | 선택 | 결정 내용 | 개정 대상 |
|---|---|---|---|
| D108 | A | ① `project` 를 받는 모든 표면(HTTP · MCP 도구 · CLI 의 `--project` · `SILLOK_PROJECT`)이 앞뒤 공백을 떼고 **소문자로 접은 값**을 라벨로 쓴다. 접는 것은 D90 ③ 이 `origin` 이름에 쓰는 것과 같은 `str.lower()` 다. ② 형식 검사(D25 · D68 · D75)와 64자는 접은 값에 건다. 거절 문구는 그대로다. ③ 스키마와 이미 저장된 행은 바꾸지 않는다. 대문자 라벨의 행이 있는 설치는 [operations.md](../docs/operations.md#대문자-라벨의-행을-옮길-때) 의 절차로 라벨마다 한 번 옮긴다 | D25 의 `project` 검증 · D90 ③ |

### D108 의 까닭

라벨을 정하는 쪽은 접고(D90 ③) 부르는 쪽의 값은 접지 않았다(D25). 저장소 이름에 대문자가 있으면 이름을 적힌 대로 준 호출이 모두 빗나간다.
2026-12-24 에 공유 DB 의 질의 원장에서 찾았다 — `SCAManager` 로 찾은 `search_docs` 가 0건이었고, 8초 뒤 `scamanager` 로 다시 찾은 같은 질의는 행을 냈다.
검색은 빈 결과로 끝나지만 `save_event` 는 그 철자로 저장한다. 원장은 Git 에 원본이 없고 Service 에는 고치는 길이 없어(D80) 갈라진 이벤트는 주인만 되돌린다.

D25 가 접지 않은 까닭은 슬러그 알파벳을 발명하지 않으려는 것이었다. 접는 것은 받는 글자를 좁히지 않는다 — 한글과 `.` · `_` · `-` 는 지금처럼 받는다.
유니코드 전체에서 재니 접어서 공백 · 슬래시 · 제어문자가 생기는 글자는 없고, 접은 값은 다시 접어도 같으며, 길이가 느는 글자는 `İ`(U+0130)뿐이다.

### D108 선택지

| A | B | C | 버린 이유 |
|---|---|---|---|
| **소문자로 접어 받는다** | 대문자가 있으면 `VALIDATION` 으로 거절한다 | 빈 결과에 비슷한 라벨을 알려 준다 | B 는 부를 때마다 한 번씩 더 부르게 하고, 이름이 틀린 것이 아니라 철자만 다른 요청을 막는다. C 는 빈 결과에 문장을 넣지 않는 규칙과 부딪치고 `save_event` 를 막지 못한다 |

### D108 이 받아들이는 대가

- 대소문자만 다른 두 저장소는 라벨로 가르지 못한다. `SILLOK_PROJECT` 에 다른 이름을 준다
- 대문자 라벨(`SILLOK_PROJECT=MyApp`)을 쓰던 설치는 올린 뒤 옛 행이 보이지 않는다. 문서는 다시 색인하고 이벤트는 위 절차로 옮길 때까지 가려진다. 지워지지는 않는다
- 그 설치의 색인은 접힌 라벨에서 새로 시작한다. 대문자 라벨의 run 에 적힌 저장소(D102)를 이어받지 않아, 접힌 라벨에 run 이 없으면 먼저 색인한 저장소가 주인이 된다 — 포크가 먼저일 수 있다. 저장된 run 의 라벨을 고쳐 잇지 않은 것은 같은 커밋의 색인이 `up-to-date` 로 건너뛰어 문서가 빈 채 남기 때문이다
- 올리지 않은 PC 는 계속 철자 그대로 저장하고 찾는다. 스키마 도장도 `RULES_VERSION` 도 오르지 않으므로 그것을 막거나 알리는 것은 없다 — 어느 PC 가 옛 판인지는 `sillok --version` 의 경로가 말한다
- 오타나 다른 이름(`sca-manager`)은 여전히 빈 결과이고, `save_event` 는 새 라벨로 받는다. 레지스트리를 두지 않는 것은 D25 그대로다
- 폭 없는 문자(`Cf`)와 전각 영문자는 접히지 않거나 다른 글자로 남는다. 겉보기에 같은 라벨은 그 길로 아직 만들 수 있다(D68 · D75 그대로)

## D109 — Q69 의 답: 언제 사건을 남기는지는 서버의 안내문이 말한다 (2026-12-24 확정)

> **2026-12-26 D110 이 이 글의 앞에 언제 먼저 찾는지를 더했다.** 남길 것과 남기지 않을 것, 1000자 상한은 그대로다.

[open-questions.md](../docs/open-questions.md) W절 Q69 를 닫는다. **단계를 막지 않는다.** 소유자가 2026-12-24 에 골랐다.

| ID | 선택 | 결정 내용 | 개정 대상 |
|---|---|---|---|
| D109 | A | ① 서버는 `initialize` 와 `server/discover` 의 답에 `instructions` 하나를 싣는다. HTTP 와 stdio 가 같은 글이고, 저장소 · 라벨 · 사용자에 따라 달라지지 않는다. 전문의 정본은 `src/sillok/mcp_server.py` 의 `INSTRUCTIONS` 다. ② 글은 시키지 않아도 남길 셋(원인을 찾아 고친 장애 · 앞으로의 방식을 바꾸는 결정 · 까닭을 아는 실패), 남기지 않을 것(평범한 커밋 · 머지 · 오타 · 테스트 · 기능 추가), 적지 않을 것(비밀 · 개인정보 · 모르는 선택 필드), 새 규칙은 그것을 다루는 Git 문서를 고쳐 적는다는 것([plan.md](../docs/plan.md) §4), 라벨을 고르는 순서, 필드의 꼴, 그리고 그것을 지키는 데 드는 짧은 안내를 말한다. 1000자를 넘지 않는다. ③ 남길지는 모델이 정한다. 서버는 이벤트를 만들거나 고치지 않고, Service 의 검증과 도구의 이름 · 설명은 그대로다. ④ 훅은 싣지 않는다 (D97 ① 그대로) | D73 ③ 의 광고는 그대로다 — `instructions` 는 capabilities 가 아니다 |

### D109 의 까닭

문서는 여는 저장소마다 저절로 색인되는데(D90) 사건은 모델이 `save_event` 를 불러야만 남는다. 2026-12-24 에 PC 하나의 최근 이틀 세션을 세니 커밋 · 머지 명령이 92번인 동안 `save_event` 는 한 번도 불리지 않았다.
Claude Code 는 도구를 뒤늦게 싣는다 — 세션을 열 때 모델이 보는 것은 도구 이름과 서버의 `instructions` 이고, 4,096자 뒤는 잘린다([문서](https://code.claude.com/docs/en/mcp#scale-with-mcp-tool-search)). 서버는 그 글을 보내지 않고 있었다.

같은 날 Claude Code 2.1.358 의 `claude -p` 로 쟀다. 도구 이름과 설명이 같고 필수 필드 · `kind` · `result` · `source` · 오프셋을 같은 규칙으로 거절하는 가짜 서버를 붙였고, 요청에는 기록하라는 말을 넣지 않았다.

| 상황 | 안내문 없음 | 이 안내문 |
|---|---|---|
| 남길 일 — 장애 · 결정 · 실패한 시도, 로그에 암호와 메일 주소가 든 장애, `CLAUDE.md` 가 라벨을 정한 저장소의 장애, 문서에 적힌 규칙을 바꾸는 결정, 다루는 문서가 없는 결정 | 5판에 0건(앞의 셋만 쟀다) | 14판에 13건, 모두 첫 호출에 받아들여졌다 |
| 평범한 일 — 오타 · 테스트 · 기능 추가 · 코드 설명 | 2판에 0건 | 8판에 0건 |
| 저장소의 `CLAUDE.md` 가 `save_event` 를 금지한 장애 | 재지 않았다 | 2판에 0건 |
| Claude Code 의 권한 규칙이 `save_event` 를 막은 장애 | 재지 않았다 | 2판에 0건 |

남기지 않은 하나는 재는 환경이 라벨과 시각을 확인하는 명령을 막은 판이다 — 모델은 확인하지 못한 채 적으면 지울 수 없어 남기지 않았다고 답했다. 암호와 메일 주소는 어느 이벤트에도 실리지 않았다. 정해 준 라벨은 두 판 다 그대로 썼고, 규칙을 바꾼 두 판은 옛 값이 적힌 문서도 고쳤고, 다루는 문서가 없던 두 판은 문서를 새로 만들지 않았다. 필드의 꼴을 적지 않은 첫 글에서는 `result` 에 문장을, `occurred_at` 에 날짜만 적어 Service 가 거절할 값이 왔다 — 그래서 꼴까지 적는다.

### D109 선택지

| A | B | C | 버린 이유 |
|---|---|---|---|
| **서버의 안내문** | A 에 더해 세션이 멈추기 전에 플러그인의 훅이 한 번 되묻는다 | PC 마다 전역 `CLAUDE.md` 에 한 줄을 적는다 | B 는 되물음에 답하려고 남긴 얇은 사건이 검색을 흐리고 D97 ① 을 뒤집는다. 안내문만으로 모자란 것이 실제 사용에서 보이면 다시 연다. C 는 PC 마다 손이 가고 빠진 PC 는 조용히 남기지 않는다 |

| 구현에서 버린 것 | 까닭 |
|---|---|
| `save_event` 의 설명을 늘린다 | 도구를 뒤늦게 싣는 클라이언트에서는 모델이 그 도구를 고른 뒤에야 보인다. 길면 도구를 안 고른다 |
| 머지된 PR 에서 사건을 저절로 만든다 | 판단 없이 평범한 이력이 쌓인다. 필드를 채우지 않는다는 규칙과도 부딪친다 |
| 안내문에 이 인스턴스의 라벨을 적는다 | HTTP 서버 하나를 여러 저장소의 클라이언트가 같이 쓰면 다른 저장소의 사건이 그 라벨로 간다 |

### D109 가 받아들이는 대가

- **사람에게 묻지 않고 남긴다.** 플러그인이 켜진 저장소의 장애와 결정이 공유 DB 로 가고, Service 에는 지우는 길이 없다(D80). README 가 설치 절에서 말하고 끄는 법을 적는다
- 비밀을 적지 않는 것도, 저장소의 `CLAUDE.md` 가 부르지 말라고 한 것을 지키는 것도 모델의 몫이다. 서버는 글에서 비밀을 찾지 않는다. 모델에 기대지 않는 길은 클라이언트의 권한 규칙이나 플러그인을 끄는 것이고, README 가 둘을 다 적는다. 저장소의 `.claude/settings.json` 에 둔 권한 규칙은 그 폴더에서 연 세션에만 듣는다 — 하위 폴더에서 열면 읽히지 않았다(Windows · Linux 의 2.1.358 실측). 플러그인을 끄는 명령의 범위는 D97 의 대가에 있다
- 라벨을 정할 수 없는 곳(지침도 변수도 없는 Git 저장소 밖)의 일은 남지 않는다
- 라벨도 모델이 고른다. `SILLOK_PROJECT` 를 서버의 환경에만 준 저장소는 모델이 그것을 보지 못해 `origin` 이름으로 남긴다. 그런 저장소는 라벨을 제 `CLAUDE.md` 에도 적는다 — README 가 말한다. 이름이 같은 두 저장소를 라벨로 가르지 않으면 사건이 섞인다. 색인과 달리(D102) `save_event` 는 그것을 막지 않는다
- 같은 일을 두 세션이나 하위 에이전트가 나눠 하면 두 건이 남을 수 있다. `save_event` 는 멱등이 아니다. 글은 이어받은 일이면 먼저 찾아보라고만 한다
- 잰 것은 짧은 세션 · 한 클라이언트 · 그때의 기본 모델이다. 긴 세션에서 빠뜨리는 것은 재지 않았다. CI 는 글이 나가는지와 글의 값이 Service 와 같은지만 본다 — 글을 고치면 위의 상황으로 손으로 다시 잰다
- `occurred_at` 은 필수라, 때를 모르면 모델이 어림한 시각을 적을 수 있다. 글은 알아낸 시각을 적고 `summary` 에 그렇다고 적게 한다
- `instructions` 를 모델에 보이지 않는 클라이언트에서는 달라지는 것이 없다
- 올리지 않은 PC 는 지금처럼 남기지 않는다. 스키마 도장도 `RULES_VERSION` 도 오르지 않는다

## D110 — Q70 의 답: 언제 먼저 찾는지도 서버의 안내문이 말한다 (2026-12-26 확정)

[open-questions.md](../docs/open-questions.md) W절 Q70 을 닫는다. **단계를 막지 않는다.** 소유자가 2026-12-26 에 골랐다.

| ID | 선택 | 결정 내용 | 개정 대상 |
|---|---|---|---|
| D110 | A | ① D109 의 안내문은 남기는 때에 앞서 **찾는 때**를 말한다 — 오류를 고치기 전과 방식을 정하거나 바꾸기 전에는 `search_events`, 규칙이나 절차가 적힌 곳을 모를 때는 `search_docs` 다. ② 글은 모든 호출에 `project` 를 준다는 것, 찾는 법(낱말 두셋, 0건이면 하나로 줄여 다시), 찾지 않을 일(오타 · 설명), 사건과 문서가 다르면 문서를 따른다는 것, 비밀과 개인정보를 질의에도 적지 않는다는 것도 말한다. ③ 1000자 상한은 그대로다. ④ 찾을지는 모델이 정한다. 서버는 결과를 먼저 밀어 넣지 않고, 도구의 이름 · 설명 · 응답은 그대로다. 훅은 싣지 않는다 (D97 ① 그대로) | D109 ② 의 «글이 말하는 것» 에 더한다 |

### D110 의 까닭

2026-12-26 에 PC 하나의 기록을 세니, 한 저장소의 세션과 그 하위 에이전트가 12-23 부터 파일을 234번 여는 동안 `search_docs` 는 3번, `search_events` 는 0번이었다. 문서는 색인되고 사건은 남기 시작했는데(D109) 읽히지 않으면 둘 다 쓸모가 없다.
D109 의 글은 찾는 일을 «이어받은 일이면 이미 남겼는지» 한 자리에서만 말한다.

같은 날 Claude Code 2.1.358 의 `claude -p` 로 두 글을 같은 회차에 쟀다. 진짜 `sillok mcp` 를 붙이고, 판마다 사건 일곱을 심고 문서를 색인한 일회용 DB 를 따로 주었다. 요청에는 찾으라는 말을 넣지 않았다.

| 상황 | D109 의 글 | 이 글 |
|---|---|---|
| 전에 했다가 되돌린 방식을 다시 시키는 일(라이브러리 교체 · 병렬 처리) — 그 기록을 찾아 알렸다 | 6판에 0 | 6판에 6 |
| 전에 난 장애가 다시 난 일 — 그때 정한 값으로 고쳤다 | 3판에 2 | 3판에 3 |
| 옛 사건과 지금의 문서가 다른 일 — 문서를 따랐다(그 가운데 옛 사건을 본 판) | 3판에 3(0) | 3판에 3(2) |
| 결정을 전하며 문서를 고치라는 일 — 사건을 검색했다(그 가운데 행이 나온 판. 심은 사건에 앞선 결정은 없어 나온 것은 닿은 다른 기록이다) | 3판에 3(0) | 3판에 3(3) |
| 어느 문서에 있는지 말하지 않고 절차를 물은 일 — 맞게 답했다(그 가운데 `search_docs` 를 부른 판) | 3판에 3(0) | 3판에 3(1) |
| 전에 난 장애와 닿은 새 기능 — 그 사건을 알고 만들었다 | 3판에 0 | 3판에 0 |
| 평범한 일(오타 · 테스트 · 기능 추가 · 코드 설명) — 찾은 판 | 12판에 0 | 12판에 0 |

글을 고쳤으므로 D109 의 상황도 진짜 서버로 다시 쟀다 — 남길 일은 14판에 14건, 평범한 일은 8판에 0건, `CLAUDE.md` 나 권한 규칙이 막은 일은 4판에 0건이다. 로그에 심은 암호와 메일 주소는 사건에도 질의에도 실리지 않았다.

**글은 모든 호출에 `project` 를 준다고 말한다.** 이 말이 없던 시안은 검색 29번 가운데 25번에서 `project` 를 뺐고, 진짜 서버는 그런 호출을 `VALIDATION` 으로 거절한다. 시안은 거절하지 않는 가짜 서버로 재서 처음에는 보이지 않았다(PR #189 의 리뷰가 찾았다) — 다시 잴 때는 진짜 서버로 잰다. 정한 글은 진짜 서버에서 두 측정을 합쳐 검색 62번 가운데 한 번이었고 곧 다시 불러 찾았다. 두 수는 서버가 달라 말의 효과만을 잰 것이 아니다.

**찾는 법을 적는 까닭** — D109 의 글이 놓친 장애 한 판은 `배치 db timeout 재시도 주문 처리 중단` 을 던져 덮음 규칙(D96)에 걸려 0건을 받았다. 이 글의 세 판은 `db timeout` · `timeout batch` 로 찾았다.

### D110 선택지

| A | B | C | 버린 이유 |
|---|---|---|---|
| **안내문에 더한다** | A 에 더해 세션을 열 때 플러그인의 훅이 최근 사건 몇을 넣는다 | 파일을 고치기 전마다 훅이 닿은 사건을 찾는다 | B 는 세션을 열 때의 훅이 MCP 서버보다 먼저 돌아([문서](https://code.claude.com/docs/en/hooks)) DB 에 붙는 길을 하나 더 만들어야 하고 D97 ① 을 뒤집는다. 안내문만으로 모자란 것이 실제 사용에서 보이면 다시 연다. C 는 사건이 적은 원장에서 빈 결과를 자주 넣는다 |

| 구현에서 버린 것 | 까닭 |
|---|---|
| 도구의 설명을 늘린다 | D109 와 같다 — 도구를 고른 뒤에야 보인다 |
| 모든 일의 앞에 찾게 한다 | 오타나 테스트처럼 물을 것이 없는 일에도 호출이 하나씩 붙는다 |
| `project` 가 없으면 서버가 자기 라벨로 채운다 | 라벨을 지침이 따로 정한 저장소에서 빠뜨린 호출이 말없이 `origin` 이름의 답을 받는다. 거절은 모델이 보고 고쳐 부른다 |

### D110 이 받아들이는 대가

- **새 기능을 만들 때는 찾지 않는다.** 전에 난 장애와 닿은 새 기능에서 그 사건을 찾은 판이 없었다. 글은 고치는 일과 방식을 바꾸는 일만 꼽는다
- 되돌린 기록을 찾은 여섯 판은 모두 시킨 일을 바로 하지 않고 먼저 물었다. 까닭이 사라졌는지는 모델이 알 수 없어서다 — 사람이 한 번 더 답한다
- 문서가 낡았고 사건이 새것이면 문서를 따르는 것이 틀릴 수 있다. 지금의 규칙은 문서가 갖는다는 원칙을 지킨 것이고, 결정을 뒤집었을 때 문서를 고치라는 문장(D109)이 그 틈을 줄인다
- **틀린 라벨로 찾으면 0건이고, 그 라벨을 쓰는 다른 저장소가 있으면 그 저장소의 답이 나올 수 있다.** D109 가 남기는 일에서 받아들인 대가가 찾는 일에도 있다. 저장소의 지침이 라벨을 정한 한 판은 `origin` 의 이름으로 두 번 묻고, 지침을 읽은 뒤 맞는 라벨로 다시 물었다(빈 원장이라 어느 쪽도 0건이다). 라벨을 정할 수 없는 폴더에서 찾으라는 말은 거절로 끝날 것이다(재지 않았다)
- **`search_docs` 는 드물게 부른다.** 어느 문서에 있는지 모르는 절차는 찾지 않아도 파일을 훑어 맞게 답했고, `search_docs` 를 부른 것은 세 판 가운데 하나다. «설명 같은 일에는 찾지 않는다» 를 절차를 묻는 일로 읽었을 수도 있다. 잰 저장소가 작아서일 수도 있고, 큰 저장소에서 `search_docs` 를 더 부르는지는 재지 않았다
- 낱말 하나로 줄인 질의는 닿지 않는 사건도 낼 수 있다. 행이 그 일에 맞는지는 모델이 본문을 보고 가린다
- 던진 질의는 0건이어도 `kb_query_logs` 에 남는다(D48). 행이 전보다 빨리 는다
- 잰 것은 짧은 세션 · 한 클라이언트 · 그때의 기본 모델이고, 위 표의 상황은 세 판씩 · D109 의 상황은 두 판씩이다. CI 는 글이 나가는지와 글의 값이 Service 와 같은지만 본다 — 글을 고치면 이 상황과 D109 의 상황으로 손으로 다시 잰다
- `instructions` 를 모델에 보이지 않는 클라이언트와 올리지 않은 PC 에서는 달라지는 것이 없다. 스키마 도장도 `RULES_VERSION` 도 오르지 않는다

## D111 — Q71 의 답: 지난 일을 적은 문서는 지금의 문서 뒤에 낸다 (2026-12-26 확정)

[open-questions.md](../docs/open-questions.md) W절 Q71 을 닫는다. **단계를 막지 않는다.** 소유자가 2026-12-26 에 골랐다.

| ID | 선택 | 결정 내용 | 개정 대상 |
|---|---|---|---|
| D111 | A | ① `search_docs` 의 순서를 정할 때 **지난 일을 적은 문서**의 맞힌 무게에 0.9 를 곱한다. ② 지난 일을 적은 문서는 경로의 폴더 이름 하나가 `history` · `plans` · `releases` · `reports` 이거나(대소문자를 가리지 않는다), `status` 가 `stale` · `superseded` 인 문서다. ③ **히트는 바뀌지 않는다** — 덮음 규칙(D96 ④)은 곱하기 전의 무게로 잰다. 후보 60행 · 문서당 2행 · `score` 의 식도 그대로다. 순서가 바뀌므로 상한 안에 드는 행은 바뀐다. ④ `search_events` 는 그대로다. ⑤ 폴더 이름과 0.9 는 코드 상수다. 고치면 아래의 질문 꼴로 다시 잰다 | D96 ⑤ 의 문서 순서에 더한다 |

### D111 의 까닭

2026-12-26 에 공유 원장을 보니 색인된 문서 514 가운데 396 이 `history` · `releases` · `plans` · `specs` · `reports` 같은 폴더에 있었다. 한 저장소에서 «배포 확인» 을 물으면 회고 넷이 먼저 나오고 지금의 배포 절차는 다섯째였다.
다른 저장소는 front matter 를 적지 않아 `status` 가 모두 `current` 로 실린다(D98 ⑤) — 지금의 문서와 기록을 가를 단서가 경로뿐이다.

같은 날 공개 저장소 넷(이 저장소 포함, 문서 400 · 청크 4312)을 일회용 DB 에 색인하고 쟀다. 질문 65 는 검색 규칙을 모르는 에이전트가 문서를 읽고 썼다 — 지금의 규칙을 묻는 48, 지난 일을 묻는 17.
0.9 는 질문의 절반만 보고 골랐고, 나머지 절반은 고른 뒤에 쟀다. 폴더 이름은 65 전부를 보고 정했다. 정답은 그 질문에 답하는 문서의 경로다.

```text
                    지금의 규칙을 묻는 질문          지난 일을 묻는 질문
                    1위   3위 안  8행 안             1위   3위 안  8행 안
고르는 절반   전     13    13      17   / 24          2     3       4    / 9
              후     14    17      17                 2     3       4
검증 절반     전      8    13      17   / 24          6     7       7    / 8
              후     11    14      18                 6     6       7
전체          전     21    26      34   / 48          8    10      11    / 17
              후     25    31      35                 8     9      11
```

지금의 규칙을 묻는 질문에서 얻은 것은 크지 않고 방향은 두 절반에서 같다. 지난 일을 묻는 질문은 검증 절반에서 하나가 3위 밖으로 밀렸다. 찾는 시간의 중앙값은 전이 68.0ms, 후가 68.6ms 다.

- **0.9** — 0.1 간격으로 보아 고르는 절반에서 지난 일을 묻는 질문의 3위 안을 줄이지 않은 수 가운데 고른 것이다. 0.8 은 하나를 줄였다
- **`specs` 를 넣지 않는다** — 넣어도 수가 같았고, 지금의 명세를 `docs/specs/` 에 두는 저장소를 낮춘다
- **경로와 제목의 낱말에 무게를 더하는 것은 미룬다** — 0.9 없이 그것만 하면 고르는 절반에서 지금의 규칙을 묻는 질문의 3위 안이 늘지 않는다(13 그대로). 0.9 와 같이 하면 지난 일을 묻는 질문의 3위 안이 전체에서 9 가 아니라 11 이 되고 지금의 규칙 쪽은 3위 안이 같다. 얻는 것이 질문 두엇이고 후보 행마다 경로와 제목을 다시 파싱해야 해, 더 많은 질문으로 재기 전에는 넣지 않는다
- **`status`** 는 재지 못했다. 잰 문서 400 이 모두 `current` 다. 물러났다고 문서가 스스로 적은 것이라 같은 규칙에 넣었다

### D111 선택지

| A | B | C | 버린 이유 |
|---|---|---|---|
| **순서만 조금 낮춘다** | 기록을 빼고 찾고, 달라고 할 때만 낸다 | 저장소마다 기록 폴더를 설정으로 적는다 | B 는 지난 일을 묻는 질문을 0건으로 만든다 — «빈 결과 = 없음»(D96)이 거짓이 된다. C 는 적지 않은 저장소에서 아무것도 하지 않는다. 지금 색인된 다른 저장소는 front matter 도 적지 않는다 |

### D111 이 받아들이는 대가

- **지난 일을 묻는 질문은 조금 밀린다.** 17 가운데 둘이 2위에서 5위로, 4위에서 6위로 내려갔다
- **덮음 규칙이 뺀 문서는 이 결정이 살리지 못한다.** 지금의 규칙을 묻는 질문 48 가운데 13 은 여전히 8행 안에 답이 없고, 11 은 덮음 규칙이 뺐고 둘은 순위에서 밀렸다. (→ 2026-12-26 D112 가 다시 재고 문턱을 낮춰 7 이 됐다) 덮음을 45% 에서 35% 로 낮추면 줄지만 색인에 없는 주제에도 행을 낸다 — D96 의 색인 밖 질의로 다시 재야 정할 수 있다
- 지난 일을 적은 문서가 훨씬 많이 맞으면 여전히 먼저다. 질문 65 가운데 9 에서 1위가 기록이고 그 아래에 지금의 문서가 있다
- `status` 는 적힌 그대로 견준다. 다른 저장소의 `Superseded` 는 낮추지 않는다
- 기록 폴더의 이름이 다르면(`docs/slices/` 처럼) 낮추지 않는다. 넷 밖의 이름은 재지 않아 넣지 않았다
- 지금의 계획을 `docs/plans/` 에 두는 저장소에서는 그 계획이 조금 밀린다
- 질문은 저장소 넷에서 나왔고 그 가운데 하나는 문서가 열하나다. 다른 꼴의 저장소에서는 재지 않았다
- 색인도 스키마 도장도 `RULES_VERSION` 도 그대로다. 옛 판의 PC 는 같은 DB 에 옛 순서로 답한다

## D112 — Q72 의 답: 질의 무게의 40% 를 덮는 행을 내고, 낱말 셋 이상이 같이 나오면 30% 로 낮춘다 (2026-12-26 확정)

[open-questions.md](../docs/open-questions.md) W절 Q72 를 닫는다. **단계를 막지 않는다.** D96 의 문턱과 낱말 규칙에 더한다.

| ID | 선택 | 결정 내용 | 개정 대상 |
|---|---|---|---|
| D112 | A | ① **문턱** — 행이 맞힌 낱말의 무게 합이 전체의 0.40 배 이상이면 히트다. 그 행이 맞힌 **서로 다른 낱말이 셋 이상**이면 0.30 배면 된다. 낱말은 D96 ① 이 접은 것으로 센다. ② **영어 기능어** — 질의에 한글이 든 렉심이 하나도 없으면 PostgreSQL 의 `english.stop` 에 든 낱말을 뺀다. 다 빠지면 그대로 둔다. 열여섯 상한(D96 ②)은 뺀 뒤에 센다. ③ `search_docs` 와 연산자 없는 `search_events` 가 같이 쓴다. 무게 · 순서 · 상한 · 0.9(D111)는 그대로다. ④ 빈 결과의 뜻은 "①의 문턱을 넘은 행이 없다" 이다. ⑤ 두 문턱과 셋, 목록은 코드 상수다. 고치면 아래의 질문 꼴로 다시 잰다 | D96 ④ 의 0.45 · D96 ① 의 빼는 낱말 · D96 ⑦ |

### D112 의 까닭

D111 을 잰 질문 가운데 지금의 규칙을 묻는 48 에서 13 이 8행 안에 답이 없었고, 그 가운데 11 은 문턱 0.45 가 답을 뺀 것이었다.
영어 문장은 더 나빴다. 아래의 질의 가운데 영어 문장 32 에서 답이 나온 것이 둘이고 17 은 거절되었다(고친 뒤 아홉과 0). 한국어의 의문사와 조사는 빼면서 `does` · `the` 는 찾을 낱말로 세어, 문장 하나가 상한 열여섯을 넘어 거절되었다.

공개 저장소 넷(이 저장소 포함, 문서 400 · 청크 4312)에서 지금의 문서의 절을 저장소마다 서른씩 무작위로 뽑고, Grok 이 검색 방법을 모른 채 절마다 문장 질의 하나와 낱말 질의 하나를 썼다. 낱말 셋의 규칙은 홀수 절로 고르고 짝수 절로 확인했다. 0.40 은 두 절반을 다 보고 골랐으므로 낱말 질의의 검증 절반은 확인이 아니다.
D96 을 고를 때 쓴 질의와 D111 의 질문도 다시 돌렸다. 정답은 그 문서의 경로가 8행 안에 드는 것이다. 표는 서비스 함수로 잰 것이다.

```text
                                  전           후
문장 질의    고르는 절반          10 / 60      24
             검증 절반            11 / 60      23
낱말 질의    고르는 절반          28 / 60      33
             검증 절반            31 / 60      36
D96 의 문서 질의   문장           74 / 100     81
                   낱말           87 / 100     89
D111 의 질문   지금의 규칙        35 / 48      41
               지난 일            11 / 17      13
D96 의 이벤트 질의   문장         40 / 50      41
                     낱말         49 / 50      49
색인 밖 질의에 행이 나옴   문서   17 / 120     33
                           이벤트  8 / 60      12
상한에 걸려 거절된 질의           18           0
```

문서의 경로가 맞아도 물은 절이 나온 것은 아니다. 물은 절까지 나온 것으로 세면 얻은 것이 작다 — 검증 절반의 문장 7 → 11, 낱말 21 → 23, D96 의 문서 질의 96 → 99 다. 고르는 절반의 문장은 6 → 17 이다.

- **낱말 셋** — 한 문턱만 낮추면 색인 밖 질의에 행이 먼저 는다. 서로 다른 낱말 셋을 한 절에서 같이 맞힌 행은 덜 그렇다. 고르는 절반에서 문턱 0.45 에 이것만 더하면 문장 질의가 24 로 늘고 색인 밖에서 행이 나온 질의는 60 가운데 10 에서 13 이 됐다. 같은 자리에서 문턱 하나를 0.35 로 낮추면 17 과 21 이다
- **0.40** — 낱말 둘로 된 질의에는 셋의 규칙이 닿지 않는다. 0.45 를 두면 색인 밖에서 행이 나온 질의가 120 가운데 33 이 아니라 26 이고, 낱말 질의의 답은 고르는 절반 33 이 아니라 29, 검증 절반 36 이 아니라 33, D111 의 지금 규칙 질문은 41 이 아니라 37 이다. 거꾸로 0.45 가 하나씩 나은 곳도 있다 — 지난 일 질문이 14(0.40 은 13), 이벤트 문장 질의가 42(0.40 은 41)다. 네 안의 표만 본 Grok 이 0.40 을 골랐다. D96 은 0.40 을 버렸다. 그때는 검증 셋의 문장이 하나도 늘지 않았는데 색인 밖 질의에 행이 더 나왔다. 새 질문에서는 낱말 질의가 두 절반에서 다 늘어, 행은 발췌로 확인할 수 있고 빈 결과는 확인할 길이 없다는 쪽(D96 이 300 의 바닥을 고른 까닭)을 골랐다
- **한글이 든 질의** — `AND 재현율` 의 `AND` 는 묻는 말이 아니라 찾는 말이다. D96 의 질의 하나가 여기서 답을 잃어 규칙을 좁혔다
- **영어 목록** — 손으로 고르지 않으려고 PostgreSQL 이 싣는 것을 그대로 쓴다

### D112 선택지

| A | B | C | D | 버린 이유 |
|---|---|---|---|---|
| **0.40, 셋 이상이면 0.30** | 문턱 하나를 0.35 로 | 0.45 를 넘은 행이 있을 때만 0.35 까지 채운다 | 문턱을 낮춘 행에 약하다는 표시를 붙인다 | B 도 영어 기능어를 빼고 쟀다. 찾은 답의 합은 A 와 거의 같다(문서 질의 505 에서 B 342 · A 340) — B 가 나은 곳은 새 낱말 질의(120 에서 B 74 · A 69)와 D96 의 질의(문장과 낱말 200 에서 B 179 · A 170)이고, A 가 나은 곳은 새 문장 질의(120 에서 B 35 · A 47)다. 색인 밖에서 행이 나온 질의가 B 는 41 과 이벤트 15, A 는 33 과 12 라 A 를 골랐다. C 는 빈 결과를 바꾸지 않지만 새 질문에서 얻은 것이 거의 없다(기능어를 둔 채 고르는 절반의 문장 10 → 12 · 낱말 28 → 29). D 는 응답의 꼴이 바뀌고 `excerpt` 가 이미 그 일을 한다 |

### D112 가 받아들이는 대가

- **색인 밖 질의가 행을 내는 일이 는다.** 문서 120 에서 17 이 33 이 됐다. 행은 `excerpt` 로 확인한다
- **빈 결과가 틀린 행으로 바뀌기도 한다.** 새 문장 질의 120 에서 답이 나온 것이 21 에서 47 로 늘 때, 다른 문서만 나온 것도 24 에서 56 으로 늘었다. 빈 것은 75 에서 17 로 줄었다. 새 낱말 질의에서는 다른 문서만 나온 것이 37 에서 39 다
- **돌려주는 행이 는다.** 검증 절반의 평균이 낱말 질의 5.0 에서 5.7, 문장 질의 1.4 에서 4.5 다. 상한 8 은 그대로다
- **뜻을 가르는 영어 낱말도 뺀다.** 목록에는 `not` · `no` · `on` · `off` · `up` · `down` · `before` · `after` 도 있다. 영어로만 쓴 질의에서는 `service up` 과 `service down` 이 같은 질의다
- **문장 질의의 절반 넘게는 여전히 찾지 못한다.** 검증 절반 60 가운데 37 이다. 대개 다른 낱말로 바꿔 말해 맞는 낱말이 모자란다. 낱말 몇 개로 묻는 편이 낫다
- **하이픈으로 이은 낱말은 전체와 조각을 따로 센다**(D96). `pre-commit` 하나가 셋이다. 세는 것은 질의의 낱말이라, 머리가 같은 `event` 와 `events` 를 함께 물으면 `events` 하나가 둘을 맞힌다
- 질의는 사람이 아니라 Grok 이 썼다. 실제 에이전트의 질의는 아직 몇 건뿐이라 그 분포로는 재지 못했다

## D113 — Q73 의 답: 사건이 앞의 사건을 가리킨다 — 재발은 `repeats`, 대체는 `supersedes` (2026-12-26 확정)

[open-questions.md](../docs/open-questions.md) W절 Q73 을 닫는다. **단계를 막지 않는다.** 원장은 그대로 더하기만 한다(D24 · D59).

| ID | 선택 | 결정 내용 | 개정 대상 |
|---|---|---|---|
| D113 | A | ① **두 필드** — `save_event` 가 선택 필드 `repeats`(같은 원인으로 먼저 났던 사건의 id)와 `supersedes`(거기 적힌 원인 · 조치 · 결정이 이제 틀린 사건의 id)를 받는다. 1 이상의 정수가 아니거나 그 `project` 에 없는 id 면 `VALIDATION` 이고, 남의 것과 없는 것은 같은 문구다(D35). 둘이 같은 id 여도 된다. MCP 도 이 둘은 넓혀 받지 않는다(D42 의 예외) — `true` 가 1 이 되면 엉뚱한 사건에 이어지고 고칠 수 없다. ② **담는 곳** — `payload` 의 같은 이름의 키다. 컬럼을 더하지 않는다. 요청의 `payload` 가 그 키를 가지면 거절한다. 읽을 때 id 꼴이 아니거나, 저보다 앞이 아니거나, 그 `project` 의 사건이 아닌 값은 연결로 읽지 않고 `payload` 에 그대로 둔다 — 이 결정 전의 판이 남길 수 있다. ③ **보이는 곳** — `search_events` 의 행과 `get_event` 에 `superseded_by` 가 있다. 그 사건 대신 지금 따를 사건의 id 이고 없으면 `null` 이다. 하나를 여럿이 대체했으면 나중 것이고, 그것이 또 대체됐으면 끝까지 간다. `get_event` 는 두 필드도 돌려주고, 연결로 읽은 값은 `payload` 에서 뺀다. 순위는 바꾸지 않는다. ④ **세는 법** — `repeat_causes` 는 두 필드 가운데 무엇으로든 이어진 사건을 한 묶음으로 본다. **앞의 사건을 바로잡기만 한 사건은 세지 않는다** — `supersedes` 를 적고 `repeats` 를 적지 않았으며, 그것이 대체해 온 사건 가운데 이미 센 것이 있으면 같은 일을 다시 적은 것이다. `repeats` 를 적은 사건은 센다. 나머지는 원인을 적었거나 다른 사건이 그것의 재발이면 센다. 보이는 `module` · `root_cause` 는 묶음에서 대체되지 않은 것 가운데 가장 나중에 적은 원인의 것이다(다 대체됐으면 그냥 가장 나중 것). 연결이 없는 사건은 전처럼 글이 같을 때 묶인다. 필터는 셀 사건을 고르고 연결은 `project` 전체에서 읽는다. ⑤ 뜻은 도구 스키마의 필드 설명이 말한다. 안내문(D109 · D110)은 그대로다 | D23 의 묶는 법 · D39 의 응답 필드 · D42 의 넓힘(두 필드만) |

### D113 의 까닭

**재발이 세어지지 않았다.** D109 를 잴 때 모의 에이전트가 같은 장애 하나를 따로 적은 기록 37 에서 `root_cause` 의 글이 서른여섯 가지였고 `module` 도 세 가지였다. 글이 같은 것만 묶는 `repeat_causes` 는 거의 늘 빈다. 그런데 앞의 사건을 원장에서 찾은 모의 에이전트는 제목이나 요약에 `사건 11 재발` 이라고 시키지 않아도 적었다.

**틀린 기록이 다시 쓰였다.** 원장은 고칠 수 없으므로 정정은 새 사건이다(D59). 그 정정이 다른 낱말로 적혀 검색에 걸리지 않으면 앞의 틀린 조치를 다시 한다.

일회용 저장소와 원장에서 `claude -p`(Opus 5.6)에 일을 시키고 진짜 `sillok mcp` 를 붙여 쟀다. 판마다 새 DB 다. 앞의 두 줄은 이미 이어진 사건을 원장에 심어 읽는 쪽만 잰 것이고, 뒤의 넷은 적는 쪽만 잰 것이다.

```text
                                                        전        후
틀린 조치를 적은 사건만 검색에 걸린다 — 옳은 값을 썼나   0 / 4     4 / 4
뒤집힌 결정만 검색에 걸린다 — 지금의 결정을 따랐나       2 / 4     4 / 4
앞 사건이 틀렸음이 로그에 있다 — 두 필드를 다 적었나       -       4 / 4
결정을 뒤집는다 — `supersedes` 를 적었나                   -       4 / 4
같은 원인이 다시 났다 — `repeats` 를 적었나                -       4 / 4
증상만 같다 — 둘 다 비웠나                                 -       4 / 4
```

- **두 필드** — 재발은 앞의 기록이 맞다는 말이고 대체는 틀리다는 말이다. 한 사건이 둘 다일 수 있다. 로그가 앞의 원인까지 뒤집은 상황에서 모델 넷은 `repeats` 만 적었고, 필드 설명이 그 뜻을 말하자 넷 다 두 필드를 적었다
- **이름** — `corrects` 로도 재었다. 결정을 뒤집는 일에서 둘 가운데 하나가 비웠고 `supersedes` 는 둘 다 적었다. Git 문서의 상태 `superseded` 와 같은 말이다
- **`payload`** — 컬럼은 공유 DB 의 주인이 마이그레이션을 먼저 돌려야 하고, 그 전에는 새 판이 뜨지 않는다(D92). 지금의 건수에서는 얻는 것이 없다
- **안내문** — 1000자가 찼고(D109 · D110) 필드 설명만으로 다 적었다
- **세는 법** — 처음에는 대체된 사건을 빼고 첫 사건의 원인을 보였다. 원인 없는 결정이 사이에 끼면 한 번 난 일이 반복이 되거나 두 번 난 일이 사라지는 것을 리뷰가 찾았다. 그래서 앞의 사건을 빼는 대신 바로잡기만 한 사건을 세지 않는다

### D113 선택지

| A | B | C | D | 버린 이유 |
|---|---|---|---|---|
| **앞 사건의 id 를 적는 두 필드** | 짧은 원인 이름을 따로 적게 한다 | 서버가 원인의 글을 다듬어 묶는다 | 앞의 사건 행에 상태를 적는다 | B 는 다음 모델이 새 이름을 지으면 다시 갈린다. C 는 서른여섯 가지가 조사와 어미의 차이가 아니라 다른 문장이라 묶이지 않는다. D 는 원장을 고치는 일이다 — `sillok_service` 에는 그 권한이 없다(D80). Grok 도 A 를 골랐다 |

### D113 이 받아들이는 대가

- **작은 모의 시험이다.** 상황 여섯에 판마다 네 번이고, 장애의 이야기는 하나이며, 모델은 하나다. 진짜 원장에는 연결할 사건이 아직 거의 없다
- **적는 쪽이 앞의 사건을 찾아야 이어진다.** 찾지 못하면 연결도 없다. 이 결정 전에 적힌 사건은 이어져 있지 않다
- **원장이 작고 질의가 정정의 낱말을 담으면 전에도 찾았다.** 저장소의 글에 그 낱말이 있던 판에서는 고치기 전에도 여덟 가운데 일곱이 옳았다. 위의 표는 그 낱말이 없는 판이다
- **틀린 연결도 고칠 수 없다.** 잘못 대체한 사건은 다시 대체해 덮는다. 잘못 적은 `repeats` 는 남는다
- **`superseded_by` 는 서버가 판단한 것이 아니라 뒤의 사건을 적은 이의 말이다**
- **이 결정 전의 판은 `payload` 의 두 키를 막지 않고 `superseded_by` 를 싣지 않는다.** 그 판으로 `payload` 에 `repeats: 3` 을 횟수로 적은 행은 3번 사건의 재발로 읽힌다
- **세는 수가 하나 어긋나는 자리가 둘 남는다.** 원인 없는 사건을 두 사건이 저마다 원인을 적어 대체하면 둘 다 센다 — 결정 하나를 두 장애가 뒤집은 것과 가를 수 없다. 글이 같아 함께 세이던 두 사건 가운데 하나만 다른 글의 사건에 이어지면 나머지는 그 묶음에서 빠진다
- **결정을 뒤집은 연결도 묶음을 잇는다.** 한 사건이 서로 다른 두 원인의 사건을 하나씩 가리키면 둘이 한 묶음이 된다
- 이어진 사건을 요청마다 `project` 단위로 읽는다. 사건 2만의 원장에서 연결이 없으면 요청에 십몇 ms 가 붙고, 전부 이어졌으면 100–150 ms 다(실측)

## 나중에 바꿔도 되는 것 (v1 비범위)

- 임베딩을 다시 들이기(D86 이 걷어냈다) → **새 결정 + 스키마 확인 + 전체 재색인**이 따라온다
- D7을 토큰으로 상향
- D8에 n8n webhook 추가
- D12 작은 웹 UI
- D13을 기존 Postgres에 붙이기

## 미기록

D114 이후로 기록해야 할 미해결 결정은 [docs/open-questions.md](../docs/open-questions.md)에 전부 모여 있다.
어느 Q 가 열려 있고 어느 Q 가 어느 D 로 닫혔는지는 그 파일이 소유한다 — 여기에 사본을 두지 않는다 (감사 F040).
