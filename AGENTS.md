# Sillok — Agent 협업 규칙

Claude와 Grok이 같은 저장소를 만질 때 따른다.
세션 시작 시 **[docs/plan.md](docs/plan.md)** 를 먼저 읽는다. 저장소 지도는 [docs/conventions.md](docs/conventions.md).

이 파일은 에이전트 운영 규약이지 프로젝트 지식이 아니다. 그래서 Sillok 색인 대상이 아니다.

## 역할 나누기 (권장)

- **Grok**: 명세 해석, 스키마, API 계약, 분류 규칙, 리뷰, 경계 확인
- **Claude**: 서비스/MCP 구현, 테스트, 리팩터
- 어느 쪽이든 문서를 바꾸면 다른 쪽에 변경 요약을 남긴다.

역할은 권장이다. 도구가 바뀌어도 이 파일의 규칙은 유지한다.

## 명세를 고치는 순서

우선순위는 하나뿐이다:

```text
docs/plan.md = adr/0001-v1-stack-decisions.md   >   docs/ 나머지
```

계약을 바꾸려면 **[docs/plan.md](docs/plan.md)와 [adr/0001-v1-stack-decisions.md](adr/0001-v1-stack-decisions.md)를 먼저** 고치고,
그 다음 하위 문서([conventions](docs/conventions.md), [spec](docs/spec.md), [data-model](docs/data-model.md), [service-and-mcp](docs/service-and-mcp.md), [SKILL](docs/skills/sillok-storage/SKILL.md))와 구현을 맞춘다.

같은 값이 여러 문서에 있으면 사본에 정본 위치를 적는다. 어긋나면 정본이 이긴다.
**충돌 판정은 파일 서열보다 사실 소유권이 먼저다** — [docs/conventions.md](docs/conventions.md)의 문서 지도에서 그 사실을 소유한 파일이 이긴다.
소유자가 지도에 없으면 위 서열로 판정하고, 판정 후 그 사실의 소유자를 지도에 추가한다.

문서를 옮기거나 링크를 고쳤으면 `node scripts/check-layout.mjs` 를 돌린다. 실패하면 머지하지 않는다.

## 변경 하나가 나가는 순서

무엇을 어떤 순서로 만드는지는 [docs/plan.md](docs/plan.md) §7이 소유한다. 여기는 **한 변경이 나가는 절차**다.

1. 그 단계를 막는 Q를 **먼저** 답하고 ADR에 `Dnn`으로 적는다. 어느 Q가 어느 단계를 막는지는 `plan.md` §7이 소유한다.
   `scripts/check-layout.mjs`가 이것을 강제한다 — 열린 Q가 막는 단계의 표면이 `src/`에 있으면 실패한다.
2. 위 `명세를 고치는 순서`대로 문서를 맞춘 뒤 구현한다.
3. **살아 있는 것을 때린다.** 새로 생긴 표면을 실제로 호출한 출력이 증거다.
4. 적대적 리뷰를 받는다. 리뷰는 diff만 읽지 않고 라이브를 때린다.
   **BLOCKER**는 계약 위반(공통 봉투, 불변식, 비밀 유출). 나머지는 닛이다.
   **리뷰 요지는 `gh pr comment`로 그 PR에 붙인다** — 무엇을 지적했는지, BLOCKER였는지,
   무엇으로 잠갔는지. 커밋 메시지에만 남기면 **나중에 PR만 읽는 감사에게는 리뷰가 없어 보인다** —
   `PR #1`–`#13`과 `PR #39`–`#45`의 GitHub `reviews`가 전부 비어 있고, 같은 지적이 두 번 났다.
5. 지적은 **고장을 재현하는 테스트로 잠근다.** 고치고 끝내지 않는다.
6. BLOCKER를 고쳤으면 **재검토를 받고** 머지한다. 무시하고 머지하지 않는다.
7. 머지까지가 끝이다. PR을 열어 둔 상태는 종료가 아니다.

## PR 하나의 증거

주장이 아니라 **출력**이 남아야 한다.

```bash
node scripts/evidence.mjs
```

위 목록을 한 번에 돌리고 PR 본문에 붙일 블록을 낸다. **하나라도 못 돌리면 실패한다** —
손으로 따로 돌리면 빠뜨린 것을 아무도 알아채지 못한다(실제로 그렇게 여러 PR이 증거를 덜 싣고 머지됐다).
**CI(ubuntu)도 PR 마다 같은 명령을 돌고, 그것이 main 의 필수 상태 검사다** (D74). CI 는 엄격 모드라
하네스가 건너뛴 케이스(SKIP 줄)가 있으면 실패다 — pytest 의 skip 은 아니다.
손의 증거를 대신하지 않는다 — 손이 못 돌리는 플랫폼을 더할 뿐이다.
코드를 바꾼 PR 은 **`native`** 도 돈다 — Windows · macOS · Linux 에서 Docker 없이 DB 검사까지와 네이티브 스모크다 (D91).
**증거 장치(워크플로·`scripts/evidence*.mjs`·`.gitattributes`)를 고친 PR 의 CI 초록은 그 변경의 증거가 아니다** —
고친 장치가 낸 것이라, 그 변경은 리뷰가 본다.

- `check-layout.mjs` — 문서 게이트. 무는지까지 보려면 `check-layout.test.mjs`.
  하네스는 게이트를 나란히 돌린다 — 한 번에 몇 개인지는 `SILLOK_HARNESS_JOBS` 로 정하고, 기본은 코드가 정한다
- `pytest -q` — 통과 개수와 **skip 개수를 함께**. 호스트에서는 DB 검사가 skip된다.
  **`skip 0`은 `5432`를 게시했다는 신호이지 더 나은 결과가 아니다**
- `docker compose --profile test run --rm test` — DB 검사까지 (D22)
- `evidence.test.mjs` — 이 목록의 판정 자신이 무는지. DB 검사가 접속 실패로 skip 됐는데 PASS 로 적히는 것(Q26)과,
  단계가 `SKIP` 줄을 찍고도 요약이 그것을 지우는 것을 막는다. 고장 주입 하네스는 건너뛴 케이스를 요약 줄에 싣는다 (감사 F113).
  워크플로가 이 명령 하나를 그대로 부르는지 — 주석을 뺀 본문이 기대 본문과 글자 그대로 같은지도 본다 (D74).
  작업 트리와 index 의 blob 을 둘 다 보므로, 워크플로를 고쳤으면 스테이지한 뒤에 돌린다
- `smoke.test.mjs` — 10단계 스모크가 무는지 (D53). **스모크 자신은 증거가 아니다** —
  살아 있는 `api` 를 요구하고, 그것은 v1 완료 판정이지 PR 하나의 증거가 아니다
- `check-index-parity.mjs` — 게이트의 색인 목록과 ingest 의 스캔(`ingest.scan_tree`)이 같은지 (D30).
  스캔만 돈다 — DB 에도 CLI 에도 닿지 않는다. 체크아웃한 `HEAD` 커밋을 읽으므로 도커 없이 호스트에서 돈다 (D88)

여기에 더해 **새로 생긴 표면을 실제로 호출한 결과 하나**를 손으로 붙인다. 그건 자동화하지 않는다 —
무엇이 새 표면인지는 사람이 안다.

**숫자는 PR 본문에만 적고 문서에는 적지 않는다.** 문서에 박은 개수는 검사가 늘 때마다 낡는다.
`check-layout`의 검사 10이 흔한 형태(`N passed`·`N skipped`·`skip 0`·`N종 통과`)를 잡는다.
**부분 문자열 목록이지 "낡은 수치"의 증명이 아니다** — 목록 밖 표현은 통과하므로 규칙 자체를 지킨다.
단위를 뗀 `N 통과`나 전각 숫자 `５５１ passed` 가 그대로 지나가는 것을 고장 주입으로 확인했다.
목록을 늘려 잠글 자리가 아니다 — 같은 뜻의 표기는 얼마든지 만들 수 있다.

`plan.md` §9는 **v1의** 완료 조건이지 PR 하나의 완료 조건이 아니다.

### 정정과 세는 규칙

**커밋 메시지는 게이트 밖이고, 나간 것은 되쓸 수 없다.** 틀린 것을 찾으면 그 정정**만** [CHANGELOG.md](CHANGELOG.md) 에 남긴다 —
이력을 근거로 인용하는 다음 감사가 틀린 수를 그대로 물려받지 않게. PR 단위의 변경 이력은 `git log` 와 PR 이 원천이다.
지금까지의 정정에서 나온 규칙은 셋이다.

- **커밋 메시지에서 수치를 빼지는 않는다.** 실측한 수가 이 저장소에서 실제로 결함을 증명했다 —
  `f39017c` 의 `남은 이벤트: 0` 이 조용한 실패를 눈에 보이게 만든 것이 그 수다.
- **세기 전에 접을지 말지를 못 박는다.** 세는 도중에 접는 규칙을 바꾸다가 이미 센 주장의 사본을 새 항목으로 다시 센 적이 있다.
- **열거를 손대면 그 문장의 수를 다시 센다.** 쓴 수보다 열거가 하나 많은 꼴이 두 감사에서 거듭 나왔다 (경위는 CHANGELOG 가 적는다).

## 테스트를 쓰는 방식

- **명세에 답이 있으면 테스트를 먼저 쓴다. 여기에는 불변식도 포함된다.**
  - `error()`의 `INTERNAL` 고정 — D21에 문장으로 있었는데 구현이 어겼다
  - `/openapi.json`이 살아남은 것과 빈 본문 307 — D12(웹 페이지 없음)와 D21(본문은 언제나 봉투)에서 나온다.
    `test_openapi_docs_are_off`(`64d23f3` 부터 `test_no_human_facing_surface`)가 `/docs`만 때린 것은
    **불완전한 TDD**였지 도달 불가가 아니었다
  - 파서·새니타이저 같은 순수 로직 — `redact_dsn`의 libpq 대체 형식, Q 게이트 파서.
    게이트 파서는 **테스트 0개로 나갔고 결함이 3건 있었다**
- **테스트 먼저로 도달하지 못하는 것은 프레임워크·인프라의 우연한 기본값이다.**
  Starlette `Headers.get`이 첫 값만 보는 것, `compare_digest`의 latin-1/UTF-8 어긋남,
  healthcheck가 자기 D7 게이트에 막히는 것. 라이브 고장 주입으로 찾고 그 자리에서 잠근다.
- 검사를 만들면 통과만 보지 말고 **고장을 주입해 실제로 실패하는지** 확인하고, **그 주입을 커밋한다.**
  주입이 저장소에 없으면 검사가 살아 있는지 아무도 재현할 수 없다.
  `scripts/check-layout.test.mjs`가 그 자리다 — 저장소를 임시로 복사해 복사본에 주입하므로
  작업 트리를 더럽히지 않는다. 검사를 늘리면 여기에 케이스를 더한다.
  **메타 케이스도 함께 더한다** — 그 검사를 껐을 때 주입이 통과하는지 본다.
  그러지 않으면 케이스가 다른 검사에 걸려 "엉뚱한 이유로" 붉은불이 켜져도 모른다.
  하네스는 같은 주입이 **검사를 켠 채로는 실패하는지**도 먼저 본다 — 켜도 통과하면 그 메타는 공허하다.
  Q 가 다 닫힌 뒤 Q 게이트의 메타가 실제로 그랬다 (감사 F114)
- **문구를 바꿔 고쳤으면 옛 문구를 `check-layout.mjs`의 `RETIRED`에 등록한다.**
  정본만 고치고 사본에 옛 문장을 남기는 것이 재발 3위 부류였다.

> 위 분류는 2026-08-31 감사에서 한 번 틀렸다. `/openapi.json`과 307을 *명세에 문장이 없던 것*으로
> 적었는데 D12·D21이 그 문장이다. 측정하지 않은 추론을 규약에 적지 않는다.

## 하지 말 것

- [adr/0001-v1-stack-decisions.md](adr/0001-v1-stack-decisions.md)의 확정 값을 뒤집지 않는다. 바꾸려면 위 순서를 따른다.
- Git 문서 폴더에 이벤트 이력을 append하지 않는다.
- MCP에서 임의 SQL을 노출하지 않는다.
- 검색 결과 없이 모델이 DB 내용을 안다고 가정하는 기능을 만들지 않는다.
- SCAManager, 전사 검색, 공개 라이브러리 문서를 범위에 넣지 않는다. 비목표의 정본은 [docs/spec.md](docs/spec.md)다.
- [docs/open-questions.md](docs/open-questions.md)의 미해결 항목을 추측으로 채우고 구현하지 않는다. 먼저 결정하고 ADR에 기록한다.

## 할 것

- 식별자(테이블, 도구, 필드)는 영어. 설명 문장은 한국어 가능.
- 저장은 `save_doc` / `save_event`만.
- 검색 기본 `top_k`는 8, 최대 12.
- 통계는 SQL 집계. 통계 질문에 벡터 검색을 쓰지 않는다.
- API와 MCP는 같은 Service 함수를 탄다.

## 문서 우선

동작이 명세와 다르면 코드가 틀린 것으로 본다.

## 확정 전제

> 정본: [adr/0001-v1-stack-decisions.md](adr/0001-v1-stack-decisions.md) — 값이 다르면 정본이 이긴다.

```text
DECIDED: Python FastAPI
DECIDED: no embedding provider (D86); search is keyword only; vector(1536) columns stay unused
DECIDED: save_doc = proposal only
DECIDED: get_file / save_doc = blob at the row's commit in the workspace repo, own label only (D88, D89)
DECIDED: MCP = stdio + HTTP, same Service functions (HTTP in the serve process; stdio = `sillok mcp`, D45)
DECIDED: ingest CLI; docs/** + root README* + adr/**
DECIDED: no web UI in v1 (JSON status API only)
DECIDED: python 3.12 + uv + pytest
DECIDED: env = DATABASE_URL + SILLOK_{HOST,PORT,WORKSPACE,BEARER_TOKEN,MIGRATION_DATABASE_URL,PROJECT,AUTO_INGEST} (D16, D80, D86, D90)
DECIDED: api serves requests as a non-owner role that can only SELECT/INSERT kb_events; only the migration runner
         connects as the table owner, and it refuses to start if the service role belongs to any other role, owns
         anything (large objects, its default privileges and temp objects aside), has CREATE on the database or any
         schema, or holds any privilege beyond SELECT/INSERT (column privileges included) on kb_events or
         kb_query_logs (D80)
DECIDED: migrations = versioned raw .sql, idempotent, applied on serve startup before bind
DECIDED: sillok ingest calls Service functions in-process; the CLI owns no SQL
DECIDED: POST /v1/ingest = same function over HTTP; operator entry point is the CLI
DECIDED: error code -> HTTP: VALIDATION 422, UNAUTHORIZED 401, NOT_FOUND 404,
         CONFLICT 409 (D32: concurrent ingest on the same project; D38: save_doc base_hash mismatch), INTERNAL 500,
         BUSY 503 (D82: every request DB slot is taken; fixed message, no waiting),
         UNAVAILABLE 503 (D100: DB unreachable, or the connection was lost or timed out; two fixed messages)
DECIDED: every body the app sends outside /mcp is the {ok, data|error} envelope (D21, D43); INTERNAL message is a fixed string
DECIDED: no token -> loopback Host/Origin gate on every path, VALIDATION (D67); token -> bearer only
DECIDED: client values never become INTERNAL; ceilings on fields, search query, 4 MiB body (D68)
DECIDED: unknown keys -> VALIDATION on both faces; filters stripped, enums checked, [since, until) (D69)
DECIDED: ingest reads the default-branch commit tree, not the work tree (D88; was the D36 walk — implementation status: plan.md §7);
         symlink/submodule -> skipped; .md FIFO/socket/device -> skipped not-regular;
         unstorable .md name -> failed in sort order (D70)
DECIDED: kb_documents.rules_version + RULES_VERSION: same hash but older rules -> re-chunk, indexed_at kept (D71)
DECIDED: license = Apache-2.0; the copyright notice lives only in NOTICE (D72 amends D27)
DECIDED: MCP serves both eras (initialize handshake + 2026-07-28; stdio fixes the era per connection);
         only tools/list, tools/call, ping, server/discover (+ SDK-owned initialize) are served;
         capabilities = tools only, listChanged false (D73)
```
