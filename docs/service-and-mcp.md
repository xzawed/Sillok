---
title: Sillok Service와 MCP 계약
doc_type: api
status: current
module: null
---

# Sillok Service와 MCP 계약

상위: [plan.md](plan.md) · [README](../README.md)

> 이 파일은 엔드포인트·도구·요청/응답 JSON의 정본이다.
> 주소·인증·`top_k`·색인 경로의 정본은 [adr/0001-v1-stack-decisions.md](../adr/0001-v1-stack-decisions.md)다.
> 계약 구멍은 [open-questions.md](open-questions.md) C절에 있었고 전부 닫혔다 (D58–D64).

Knowledge Service가 DB의 유일한 문이다.  
사람용 UI는 이 HTTP API만 호출하고, MCP 도구는 같은 Service 함수를 인프로세스로 부른다 (D45·D46).

> **불변식의 단위는 Service 함수이지 HTTP가 아니다 (D19).**
> MCP 도구가 HTTP 를 거치지 않는 것은 그 때문이다 — 루프백을 넣으면 인자가 두 번 직렬화되고
> `같은 함수를 탄다`가 거짓이 된다 (D46). CLI도 같다. `sillok ingest`는 같은 앱에서 Service 함수를 인프로세스로 호출한다.
> **금지되는 것은 CLI가 자기 SQL 계층을 갖는 것이다.**
>
> **D6과 혼동하지 않는다.** D6은 앱 동일성이다 — HTTP 전송(`POST /mcp`)은 `serve`와 같은 프로세스의 다른 앞면이고,
> stdio 는 같은 앱의 **별도 프로세스** `sillok mcp` 다 (D45). `ingest`도 **별도 프로세스이고 같은 코드의 함수를 쓴다.**
> 공유되는 것은 데이터 접근 계층 하나뿐이지 프로세스가 아니다.
> 별도 프로세스가 각자 DB 세션을 여는 문제는 **D32가 세션 advisory 락으로 닫았다** — 같은 project 의 ingest 는 직렬화된다.

로컬 Compose 기본: Service `http://127.0.0.1:8080`.  
인증: 로컬 무인증. HTTP를 외부에 열 때만 `Authorization: Bearer <token>`.  
그때 `Authorization` 헤더는 **정확히 하나**다 — 둘 이상이면 하나가 맞아도 `UNAUTHORIZED` `bearer required` 다 (D16).  
토큰이 없으면 모든 경로가 루프백 `Host`(헤더 하나, `localhost`·`127.0.0.1`·`[::1]`, 포트 무관)만 받고,
`Origin` 이 있으면 같은 세 이름의 `http`·`https` 만 받는다 — 브라우저의 DNS 리바인딩을 막는 경계다 (D67).
`Origin` 이 없으면 `Sec-Fetch-Site` 를 본다 — `cross-site` 면 거절한다(최상위 이동은 받는다). 브라우저의 단순 GET 은 `Origin` 을 싣지 않는다 (D77).
앱이 내는 모든 응답(두 모드)에 `X-Content-Type-Options: nosniff`·`Cross-Origin-Resource-Policy: same-origin` 이 붙는다 (D77).

`get_file`은 그 행의 커밋에서 blob 을 읽는다 — 작업 트리의 파일을 열지 않는다 (D88).  
행이 있어도 ingest 가 실을 수 없는 경로이거나 커밋이 SHA 전체가 아니면 `NOT_FOUND` 다 (D103).  
`save_doc`은 Git에 쓰지 않고 제안 본문/diff만 반환한다.  
색인 CLI: `sillok ingest`. 대상은 `docs/**`, 루트 `README*`, `adr/**`.  
MCP는 stdio와 Streamable HTTP를 같은 앱에서 제공한다.

## HTTP API

공통 응답:

```json
{ "ok": true, "data": {} }
{ "ok": false, "error": { "code": "VALIDATION", "message": "query required" } }
```

에러 코드: `VALIDATION` | `UNAUTHORIZED` | `NOT_FOUND` | `CONFLICT` | `INTERNAL` | `BUSY` | `UNAVAILABLE`

**성공이든 실패든 본문은 언제나 위 봉투다.** 상태 매핑의 정본은 [adr/0001](../adr/0001-v1-stack-decisions.md) §D21.

| 코드 | HTTP | v1에서 언제 |
|---|---|---|
| `VALIDATION` | 422 | 요청 모델 실패, `save_event` 필수 필드 누락. 토큰 없는 로컬 모드에서 루프백이 아닌 `Host`·`Origin` — 문구는 고정 `host not allowed` · `origin not allowed` (D67). 같은 모드에서 `Origin` 없는 교차 사이트 요청 — 고정 `cross-site request not allowed` (D77). ingest 의 UNC·장치 `workspace` — 고정 `workspace must not be a UNC or device path (D78)`. ingest 의 `project` 가 이 인스턴스의 라벨이 아닐 때 — 고정 `project is not this instance's label (D89)`, 라벨이 없는 인스턴스 — 고정 `this instance has no valid label (D90): set a valid SILLOK_PROJECT`. `force` 가 불리언도 `null` 도 아닐 때 — 고정 `force must be a boolean (D89)`. ingest 의 거절 순서는 D89 ④ 다. `/v1` POST 의 본문이 JSON 으로 선언되지 않을 때 — 고정 `content type must be application/json` (D67) |
| `UNAUTHORIZED` | 401 | D7 게이트 — `SILLOK_BEARER_TOKEN`이 설정됐는데 헤더가 없거나 다르거나 둘 이상일 때 (D16) |
| `NOT_FOUND` | 404 | **하나를 지목한 조회**에 답이 없을 때. 집합 질의는 404가 아니라 빈 결과다 (D35) |
| `CONFLICT` | 409 | 발신자가 **둘**이다. ① 같은 project 의 ingest 가 이미 돌고 있다 (D32) — `message`는 고정 문구 `ingest already running for this project`. ② `save_doc` 의 `base_hash` 가 현재 내용과 다르다 (D38). **①의 고정 문구를 ②에 쓰지 않는다** |
| `INTERNAL` | 500 | 서버 결함. `message`는 고정 문자열 `internal error` |
| `BUSY` | 503 | 요청의 DB 연결 자리가 다 찼다 — 기다리지 않고 바로 거절한다. `message`는 고정 문자열 `server busy`. 자리 수의 정본은 `src/sillok/service.py` 의 `DB_SLOTS` (D82) |
| `UNAVAILABLE` | 503 | DB 에 닿지 못했다 (D100). `message`는 고정된 둘이다. `database unreachable; nothing was written` — 붙지 못했다, 다시 보내도 된다. `database connection lost; a write may or may not have been saved` — 붙은 연결이 끊겼거나 왕복 하나가 시한을 넘겼다. 쓰기였으면 `search_events` 로 확인한 뒤에 다시 보낸다 — `save_event` 는 멱등이 아니다 (D24) |

`INTERNAL`에 예외 문구·트레이스백·경로를 싣지 않는다. DSN·`SILLOK_BEARER_TOKEN`이 새는 길이다.
`에러 메시지를 그대로 돌려준다`는 규칙은 `VALIDATION`에만 해당한다.

**`INTERNAL`은 서버 결함 전용이다.** 클라이언트가 보낸 값 때문에 나는 실패는 `VALIDATION`이다 —
D25가 `resolved_at`에서 이미 이름 붙인 부류이고(`클라이언트 입력 문제인데 서버 결함으로 보고된다`),
자리마다가 아니라 **부류로** 막는다. 규칙의 정본은 [adr/0001](../adr/0001-v1-stack-decisions.md) §D21·§D25:

- **담을 수 없는 문자열**은 어느 필드에서든 `VALIDATION`이다 — NUL(Postgres `text`가 담지 못한다)과
  **짝 없는 서로게이트**(UTF-8로 인코딩되지 않는다). 문구는 `<field> must not contain NUL` ·
  `<field> must not contain unpaired surrogates`. 이모지처럼 **짝이 맞는** 값은 걸리지 않는다
- **UTC로 옮기면 표현 범위를 벗어나는 시각**도 `VALIDATION`이다 (`0001-01-01T00:00:00+23:59` 같은 값).
  ISO-8601로도 `datetime`으로도 멀쩡하고 옮기는 순간 깨지므로 오프셋 검사와는 다른 자리다
- **받은 값을 되읊는 문구(시각 셋 · ingest 의 `workspace`)는 모르는 키 이름과 같은 규칙으로만 값을 싣는다** —
  비지 않고 200자 이하이며 NUL·짝 없는 서로게이트가 없으면 값을 파이썬 `repr` 로 싣고(`<field> is not ISO-8601: '<값>'`),
  아니면 값 없이 문구만 낸다(`<field> is not ISO-8601` · `workspace must be the configured SILLOK_WORKSPACE (D37): a different tree`).
  자르지 않는다 (D68 의 2026-12-18 주석 · D69)
- **타입이 틀린 enum**(배열·객체인 `kind`·`result`)과 **`payload` 안의 NaN·Infinity**도 `VALIDATION`이다 (D68).
  문구는 `kind must be one of [...]` · `payload must not contain NaN or Infinity`
- **천장을 넘는 값**은 `VALIDATION`이다 — 필드 천장은 [저장](#저장), 질의는 [검색](#검색), 본문은 아래 (D68)
- **모르는 키**도 `VALIDATION`이다 — 업무 라우트 아홉의 본문·질의 인자와 도구 여덟의 인자 모두 (D69).
  POST 는 질의 인자를 받지 않는다(있으면 모르는 키다). 되풀이된 질의 인자는 `duplicate field: <이름>`이다.
  문구는 코드점 순 첫 키 하나 `unknown field: <이름>`, 이름으로 실을 수 없는 키(비었거나 200자 초과·NUL·짝 없는 서로게이트)는
  고정 `unknown field`. 값은 싣지 않는다. 필수 누락보다 먼저 본다 — 오타는 누락이 아니다

FastAPI 기본 응답(`{"detail": ...}`)은 이 계약 위반이다. 요청 검증 실패와 없는 경로 둘 다 핸들러로 덮는다.
표에 없는 상태(405 등)는 표 안의 코드로 접고 **그 코드의 상태**로 나간다 — 405는 `VALIDATION`/422가 된다.
`/openapi.json`과 슬래시 리다이렉트도 꺼야 한다 — 전자는 봉투 밖 200을, 후자는 핸들러보다 먼저 **빈 본문 307**을 낸다.

**요청 본문은 4194304바이트(4 MiB)까지다** (D68). 넘으면 모든 경로(`/mcp` 포함)가 `VALIDATION` 봉투로 답한다 —
문구는 `body larger than 4194304 bytes`. `Content-Length`를 믿지 않고 바이트를 센다(청크 전송도 걸린다).
**이 문턱이 D7·D67 게이트보다 먼저다** — 토큰 모드에서 인증 없는 큰 본문도 `UNAUTHORIZED`가 아니라 `VALIDATION`이다.

**`/v1` 의 POST 본문은 `Content-Type: application/json` 이어야 한다** (D67, 2026-09-27). 미디어 타입이 다르거나 없으면
게이트 다음에 `VALIDATION` `content type must be application/json` 이다. `charset` 같은 매개변수는 된다.
`/mcp` 는 SDK 가 따로 본다.

**봉투가 닿지 않는 앱 밖의 자리:** (`/mcp` 아래에서 SDK 가 내는 본문은 앱 안이지만 D43 대로 봉투 계약 밖이다.)
HTTP 자체가 깨져 ASGI 앱에 도달하지 못한 요청은
서버(uvicorn)가 `text/plain`의 400으로 거절하거나 응답 없이 연결을 끊는다 — 예: `Content-Length: abc`, 잘린 요청 라인,
서버 한도를 넘는 긴 URL, **큰 헤더**. 앱 밖이라 감쌀 수 없다. 클라이언트는 이것을 예외로 알고 있어야 한다.
큰 헤더의 문턱은 크기 하나로 정해지지 않는다 — 바이트가 어떤 조각으로 도착하는지에 달려 있다 (2026-12-08 실측, 감사 F053).
호스트에서 한 번에 보낸 32 KiB 헤더는 봉투였고, 같은 크기를 작은 조각으로 나눠 보내면 응답 없이 연결이 끊겼다.
Compose 의 `api` 에서는 한 번에 보낸 48 KiB 헤더가 한 시행에서는 평문 400, 다음 시행에서는 봉투였다.
17 KiB 이하는 두 자리 모두 봉투였다. 헤더를 작게 둔다.
빈 검색 결과는 오류가 아니다 — 200에 `{ "results": [] }`.

### 검색

`POST /v1/search/docs`

```json
{
  "project": "myproj",
  "query": "인증 만료 정책",
  "module": null,
  "doc_type": null,
  "status": "current",
  "top_k": 8
}
```

응답 `data.results[]`: `path`, `heading_path`, `excerpt`, `commit_sha`, `status`, `score`

**`query`는 벗긴 길이 2000자까지다** (D68) — 넘으면 SQL 전에 `VALIDATION` `query longer than 2000`이다.
빈 질의 판정이 먼저이고, 앞뒤 공백은 길이에 세지 않는다. `search_events`도 같다.

**`query`는 필수다.** 없거나 공백뿐이면 `VALIDATION`이다 (D33) — 문서 검색에는 질의 말고 신호가 없어
필터만으로는 "관련 문서 전부"가 되고 그것은 설계 위반이다. `search_events`는 반대다.

**질의는 낱말을 AND 로 묶지 않는다** (D96). 낱말은 `plainto_tsquery('simple', query)` 의 렉심이고 연산자를 읽지 않는다.
낱말마다 끝의 한글 조사·어미를 떼고(`백업을` → `백업`) 낱말 머리로 맞춘다. 한글이 없는 질의에서는 영어 기능어(`the` · `does` …)도 뺀다 (D112). 의문사(`어떻게` · `왜` …)와 홀로 선 조사·어미(명사이기도 한 `인가` · `하나` · `이란` · `인지` 말고)는 다른 낱말이 있으면 뺀다.
낱말마다 무게(그 project 에서 드문 낱말일수록 무겁다)가 있고, **맞힌 낱말의 무게가 질의 전체 무게의 40% 이상인 청크만** 나온다. 서로 다른 낱말을 셋 이상 맞힌 청크는 30% 이상이면 된다 (D112).
순서는 맞힌 무게, 그대로 맞힌 낱말의 무게(`D9` 를 물으면 `D9` 가 `D90` 보다 먼저), 그다음 `ts_rank` 다.
지난 일을 적은 문서(폴더 이름이 `history` · `plans` · `releases` · `reports` 이거나 `status` 가 `stale` · `superseded`)는 맞힌 무게에 0.9 를 곱해 견준다 (D111). 비슷하게 맞은 지금의 문서 뒤에 나오고, 훨씬 많이 맞으면 그대로 먼저다. 문턱은 곱하기 전의 무게로 잰다.
그래서 행은 질의의 일부만 맞힌 것일 수 있다 — `excerpt` 를 보고 판단한다.
빈 결과는 "그 문턱을 넘은 청크가 없다" 이다. 비면 핵심 낱말 하나로 다시 묻는다 — 없는 낱말 하나가 있는 낱말을 덮었을 수 있다.
문서에 없는 낱말로 바꿔 말한 질의는 그래도 찾지 못한다.
**겹치지 않는 낱말이 열여섯을 넘으면** `VALIDATION` `query has more than 16 terms` 이다 (D96) — 원장에 남지 않는다. 하이픈으로 이은 낱말은 전체와 조각을 따로 센다.

`heading_path`는 그 청크가 속한 절까지의 제목을 상위부터 ` > `로 이은 문자열이다 (D30).
첫 제목 앞 서두는 `null`이고, 레벨을 건너뛴 문서는 빈 칸을 채우지 않는다. 길이 상한은 없다.
`commit_sha`는 그 행을 마지막으로 쓴 run 의 커밋 SHA 다 (D88 ④). 본문도 유도 규칙의 판도 바뀌지 않고 커밋이 새 커밋의 조상인 행은 옛 커밋을 그대로 갖는다.
D88 이전에 쓴 행은 빈 문자열이고, 그 판의 첫 run 이 `RULES_VERSION` 을 따라 스캔이 받아들인 행을 모두 다시 쓰며 채운다 (D71). 링크 · 서브모듈로 건너뛰어 남긴 행은 빈 채로 남는다 (D88 대가).

`score`는 키워드 순위 위의 RRF(`k=60`) 값 `1/(60+rank)` 이고 **이 응답 안에서만** 비교된다 (D33 · D86 — 벡터 팔은 없다).
질의 사이에도 project 사이에도 비교되지 않는다 — `results`가 이미 그 순서로 정렬돼 있다.
`excerpt`는 `tsv` 생성식과 같은 텍스트에 `ts_headline`을 걸어 만든다 (D33). 질의는 그 행이 맞힌 낱말만 AND 로 이은 것이고, 두 조각까지 잘라 사이를 ` … ` 로 잇는다 (D96). 멀리 떨어진 낱말은 빠질 수 있다. 모든 행이 키워드로 걸린 행이다 (D86).
800자에서 자르고, 잘렸으면 끝에 `…` 한 글자가 붙는다.

**검색 한 번의 문장들(키워드 팔·발췌)은 각자의 스냅숏이다.** 그 사이에 동시 ingest 가 같은 문서의 청크를 갈아 커밋하면 그 행은 결과에서 조용히 빠진다 —
남은 행의 순서와 `score` 는 그대로이고, 결과가 순위에 든 행보다 적을 수 있다 (D33).

**한 문서는 최대 2행을 차지하므로 `top_k`보다 적게 올 수 있다** (D33).
여덟을 요청해 다섯이 오는 것은 정상이고, 결과가 없어서가 아니다.

`POST /v1/search/events`

```json
{
  "project": "myproj",
  "query": "배포 후 타임아웃",
  "kind": "failure",
  "module": null,
  "since": "2026-01-01T00:00:00Z",
  "until": null,
  "top_k": 8
}
```

응답 `data.results[]`: `id`, `title`, `summary`, `kind`, `result`, `module`, `occurred_at`, `superseded_by`, `score`

**`superseded_by`가 `null`이 아니면 그 행 대신 그 id 의 사건을 따른다** (D113) — 거기 적힌 원인·조치·결정이 틀렸다고 뒤의 사건이 적은 것이다.
대체한 사건이 또 대체됐으면 끝의 것이 실린다. 순위는 그대로라 대체된 행이 먼저 나올 수 있다.

**`summary`는 `excerpt`와 같은 방식으로 자른다** (D58) — 799자 + `…` 로 합 800자다 (D33 §8).
같은 함수를 쓴다. 두 벌로 만들면 한쪽이 801자가 된다 —
원문은 `get_event`에서 본다. 자르지 않으면 한 응답이 `top_k` × 2000자가 된다.

**이벤트 검색은 키워드만이다** — v1은 이벤트를 임베딩하지 않는다 (D34).
키워드는 `title`·`summary`·`root_cause`·`resolution` 네 필드를 이은 `tsv`에 건다.
**뒤의 둘로 걸린 히트는 응답만 보고 설명할 수 없다** — 그 두 필드가 응답에 없다.
원문은 `get_event`(7단계)에서 본다.
**`query`는 선택이다.** 없거나 공백뿐이면 필터 집합이 그대로 결과이고 `score`는 `null`이다 (D33).
순서는 `occurred_at DESC, id DESC`다. `query`가 있으면 아래 순위가 먼저이고 같은 두 키가 타이브레이크다.
**연산자(`"구문"` · `OR` · `-낱말`)가 없는 질의는 `search_docs` 와 같은 덮음 규칙이다** (D96 — `websearch_to_tsquery` 가 부정이나 OR 로 읽었거나 `"` 가 있으면 쓴 것이고, 해석하지 못하면 `VALIDATION` 이다(D76). `pre-commit` 은 아니다) — 조사·어미를 떼고, 이벤트의 무게로 같은 문턱(D112)을 넘은 행만,
순서도 같다(맞힌 무게 · 그대로 맞힌 무게 · `ts_rank` — D111 의 0.9 는 문서에만 있다). 낱말 열여섯 상한도 같다. 연산자가 하나라도 있으면 아래 websearch 규칙이고 `ts_rank` 순이다.
`query`에 값이 있는데 렉심이 하나도 나오지 않으면 결과는 0건이다 — 필터 집합을 돌려주지 않는다.
**부정만 있는 질의**(`-낱말`, `낱말 OR -낱말` 처럼 빈 문서에도 참인 질의)도 0건이다 (D69). 원장에는 0건으로 남는다.
**Postgres 가 해석하지 못하는 질의**(피연산자 없이 이어진 `-` 서른셋 등)는 `VALIDATION` `query could not be parsed` 다 (D76) —
500 이 아니고 원장에도 남지 않는다. 문서 검색은 연산자를 읽지 않으므로 같은 입력이 200 이다.
**기간은 `[since, until)`이다** — `since`는 포함, `until`은 배제. `since >= until`이면 `VALIDATION` `since is not before until` (D69).
**필터 값은 벗긴 뒤 본다** (D69) — 비면 거르지 않고, `kind`가 허용 값이 아니면 `kind must be one of [...]` 다.
`search_docs`의 `doc_type`·`status`도 같다(taxonomy 밖이면 거절, SQL 전 — 다른 저장소가 적은 taxonomy 밖의 값은 응답에는 실리지만 거를 수 없다, D98). `module`은 열린 값이라 벗기기만 한다.

### 단건

- `GET /v1/events/{id}?project=` — `project`는 **필수**다. 없으면 `VALIDATION`,
  행의 `project`와 다르면 `NOT_FOUND`다. 없는 id와 남의 id는 같은 응답이다 (D35)
- `GET /v1/files?project=&path=&offset=` — 원문 읽기 (D4 확정).
  **`kb_documents`에 행이 있는 경로만 연다** — 색인이 곧 허용 목록이다 (D36).
  원본은 **그 행의 `commit_sha` 에서 그 경로의 blob** 이다 — 작업 트리도 다른 커밋도 아니다 (D88).
  이 저장소에 그 커밋이 없거나, 행의 `commit_sha` 가 비었거나(D88 전의 행), 트리나 그 blob 을 받지 않았으면(부분 클론) `NOT_FOUND` 이고 이유는 서버 로그에만 남는다.
  응답은 파일이 아니라 **4000자 창**이고 `offset`·`next_offset`·`total_bytes`는 blob 의 바이트다.
  `project`는 경로 성분이 아니다. 한 인스턴스는 한 workspace를 섬기고 **자기 라벨(D90)만 연다** —
  요청의 `project` 가 라벨과 다르면 행이 있어도 `NOT_FOUND` 다 (D37 · D89)

`get_event`의 응답 `data`는 **그 행 자체다** (D39). 한 겹 싸지 않는다.

```json
{ "id": 1, "project": "sillok", "module": "auth", "kind": "failure",
  "title": "…", "summary": "…", "root_cause": "…", "resolution": "…",
  "result": "failure", "severity": "high",
  "occurred_at": "2026-08-31T09:00:00+00:00", "resolved_at": null,
  "source": "agent", "related_doc_path": null, "payload": {},
  "created_at": "2026-08-31T09:04:11+00:00", "created_by": "claude",
  "repeats": null, "supersedes": null, "superseded_by": null }
```

`save_event`가 받는 필드에 `id`와 `created_at`, 그리고 이 사건 대신 지금 따를 사건의 id 인 `superseded_by`(D113)를 더한 것이다.
`tsv`는 생성 컬럼이라, `embedding`은 채우는 코드가 없으므로(D34 · D86) 싣지 않는다.
시각은 ISO-8601 문자열이다.

`get_file`의 응답 `data`도 평평하다 (D39).

```json
{ "project": "sillok", "path": "docs/plan.md", "text": "…",
  "offset": 0, "next_offset": 3980, "total_bytes": 24117, "truncated": true }
```

`text`는 **원본 바이트를 그대로 푼 것이다** — 정규화하지 않는다 (D41).
창의 세 숫자가 바이트이므로 정규화하면 그 숫자가 무엇의 offset인지 사라진다.
`truncated`는 `next_offset < total_bytes`와 같은 뜻이고, `offset == total_bytes`는
오류가 아니라 끝이다(빈 `text`). 가장자리 표는 [adr/0001-v1-stack-decisions.md](../adr/0001-v1-stack-decisions.md) D36이 소유한다.

### 저장

`POST /v1/events`

[skills/sillok-storage/SKILL.md](skills/sillok-storage/SKILL.md)의 필수 6개 필드. 하나라도 없으면 `VALIDATION`.

```json
{
  "project": "sillok",
  "kind": "failure",
  "title": "배포 후 커넥션 풀 고갈",
  "summary": "…",
  "occurred_at": "2026-08-31T09:00:00Z",
  "result": "failure",
  "module": "auth",
  "root_cause": "pool exhausted",
  "resolution": "…",
  "severity": "high",
  "resolved_at": "2026-08-31T10:00:00Z",
  "related_doc_path": "docs/runbook.md",
  "source": "agent",
  "payload": {},
  "created_by": "claude",
  "repeats": null,
  "supersedes": null
}
```

응답 `data`: `{ "id": 1 }`.

검증 세부는 D25다:

- `occurred_at`·`resolved_at`은 **오프셋이 있어야 한다**(`Z` 또는 `±HH:MM`). 오프셋 없는 값과 날짜만 있는 값은 `VALIDATION`
- `resolved_at < occurred_at`이면 `VALIDATION`
- `title` 200자 초과, `summary` 2000자 초과는 `VALIDATION`. **둘은 공백뿐이어도 누락이다**
  (`missing required field: …`). 판정만 벗기고 저장은 받은 그대로다 (D68)
- `root_cause`·`resolution`은 2000자, `module`·`created_by`·`related_doc_path`는 200자까지다.
  넘으면 `VALIDATION` `<field> longer than N` (D68 — `get_event`가 행을 통째로 돌려주므로 D58과 같은 이유다)
- `project`는 앞뒤 공백을 제거한 뒤 비어 있거나 64자 초과이거나 공백·슬래시·**역슬래시**·NUL을
  포함하면 `VALIDATION`. 공백은 `str.isspace()` 전부다(전각 공백 포함, D68).
  대소문자는 가리지 않는다 — 소문자로 접은 값이 라벨이고, 검사와 저장과 응답이 다 그 값이다 (D108).
  그 밖의 제어문자(유니코드 `Cc`)도 `VALIDATION` `project must not contain control characters` 다 (D75)
- `source`를 생략하면 `agent`다
- `repeats`는 같은 원인으로 먼저 났던 사건의 id, `supersedes`는 거기 적힌 원인·조치·결정이 이제 틀린 사건의 id다 (D113). 둘이 같아도 된다.
  1 이상의 정수가 아니면 `VALIDATION` `<field> must be an event id`, 그 `project`에 없으면 `VALIDATION` `<field> is not an event of this project`다 — 남의 것과 없는 것이 같은 문구다.
  `payload`에 같은 이름의 키를 넣으면 거절한다
- **멱등이 아니다 (D24).** 같은 요청을 두 번 보내면 행이 둘 생긴다. 재시도는 통계를 부풀린다

`POST /v1/docs/proposals`

현재 진실 패치 제안. v1 기본 가정: Git에 직접 쓰지 않고 diff/본문을 반환한다 (D3·D38).

```json
{ "project": "sillok", "path": "docs/plan.md", "body": "…전체 새 본문…", "base_hash": "sha256:…" }
```

```json
{ "proposal": { "project": "sillok", "path": "docs/plan.md",
                "exists": true, "diff": "--- a/docs/plan.md\n+++ b/…", "body": "…" } }
```

- `path`는 `get_file`과 같은 판정을 받는다 — `kb_documents`에 행이 있어야 하고, `project` 가 이 인스턴스의 라벨이어야 하며,
  이 저장소에 그 행의 커밋이 있어야 한다. 아니면 404 (D89 · D88)
- 현재 내용은 **그 행의 커밋의 blob** 이다 — 커밋하지 않은 수정은 보지 않는다. `base_hash` 는 그 내용의 해시다 (D88)
  기본값 브랜치가 앞서 나가도 다시 색인하기 전까지는 행의 커밋이 기준이다 — 검색이 돌려준 조각과 정규화 텍스트가 같다 (커밋만 새로 찍은 행은 원본 바이트까지 같다고 보장하지 않는다, D88 ④)
- `body`는 **문서 전체**다. 부분 패치를 받지 않는다
- `base_hash`가 있고 현재 내용 해시와 다르면 `CONFLICT` 409. 없으면 검사하지 않는다
- `base_hash`의 형식은 `sha256:` + **소문자 16진 64자**다 (D40).
  콜론 뒤는 D30 `content_hash`와 같은 문자열이고, 다른 형식은 `VALIDATION`이다 —
  접두사를 관대하게 벗기지 않는다
- **`save_doc`이 보는 현재 내용은 정규화한 텍스트다** (D41) — 선행 BOM 제거, CRLF와 홀로 있는 CR을 LF로.
  해시와 diff가 같은 텍스트를 본다. `body`도 같은 정규화를 거친다.
  `get_file`의 창이 원본 바이트인 것과 **일부러 다르다**
- `body`가 현재 내용과 같으면 `diff`는 빈 문자열이고 `exists: true`다. 오류가 아니다 (D38)
- `diff` 는 `git apply` 가 받는 꼴이고 경로는 `core.quotePath=false` 인 git 이 쓰는 대로 인용한다. 대상은 정규화한 텍스트다 (D41)
- 이 저장소에 행의 커밋이 없거나 행의 `commit_sha` 가 비었으면(D88 전의 행) `NOT_FOUND` 다 (D88 ⑤).
- 행은 있는데 그 커밋의 트리에 그 경로가 없으면 `exists: false`, `diff`는 `/dev/null`에서의 추가다 (정상 경로에서는 생기지 않는다 — D88 ⑤).
  트리를 읽지 못했거나 트리에는 있는데 blob 을 받지 않았으면(부분 클론) 부재가 아니라 `NOT_FOUND` 다.
  단 `body` 도 비었으면 `diff` 는 빈 문자열이다 — 옛 diff 꼴에는 빈 새 파일을 나타낼 줄이 없다 (D41)
  그 상태에서 `base_hash`를 보냈으면 `CONFLICT`다 (D41)
- **새 문서 제안은 v1 비범위다** — 색인된 경로만 고칠 수 있다

### 통계

`GET /v1/stats/events?project=&module=&since=`

```json
{
  "total": 12,
  "by_kind": { "failure": 7, "success": 4, "incident": 1 },
  "by_result": { "failure": 6, "success": 5, "partial": 1 },
  "by_module": { "auth": 4, "billing": 2 },
  "by_module_omitted": 0,
  "repeat_causes": [{ "module": "auth", "root_cause": "pool exhausted", "count": 3 }],
  "avg_resolution_seconds": 3600
}
```

벡터를 쓰지 않는다. 규칙은 D23이다:

- `repeat_causes`는 `module`까지 묶는다 — Skill의 결정 트리가 `project+module+root_cause`로 세기 때문이다.
  `root_cause`만 묶으면 `?module=` 없이 부른 결과가 그 트리와 어긋난다. `project`는 질의 파라미터이므로 항목에 넣지 않는다
- **`repeats`·`supersedes`로 이어진 사건은 글과 `module`이 달라도 한 묶음이다** (D113). 보이는 `module`·`root_cause`는 묶음에서 대체되지 않은 것 가운데 가장 나중에 적은 원인의 것이다.
  앞의 사건을 바로잡기만 한 사건은 같은 일을 다시 적은 것이라 세지 않는다. 필터는 셀 사건을 고르고 연결은 project 전체에서 읽는다
- `root_cause`가 없는 행은 제외 — 원인을 적은 사건과 이어진 재발은 센다. **2회 이상만**, `count` 내림차순 → `root_cause` 오름차순 → `module` 오름차순(NULL 은 마지막), **최대 12개**.
  두 정렬 키는 `COLLATE "C"`다 — 로케일이 자르는 대상을 바꾸지 않게 (D69)
- `module` 필터는 검색과 같은 뜻이다 — 앞뒤 공백을 벗기고, 비면 거르지 않는다 (D69). `since`는 포함이다
- `module`이 없는 반복도 `"module": null`로 나간다. `by_module`이 NULL 키를 못 만드는 것과 다르다 — 여기는 필드다
- `by_module`은 `module`이 없는 행의 키를 넣지 않는다. 그 행들은 `total`에 남아 있으므로 `sum(by_module) <= total`이다. 0인 키도 넣지 않는다
- **`by_module`은 12개까지다** — `count` 내림 → 키 오름 (D58). 잘라 낸 키 수는 `by_module_omitted`로 나간다.
  그 숫자가 없으면 위 부등식이 *module 없는 행*과 *천장에 잘린 키* 두 가지를 한꺼번에 뜻하게 된다
- `avg_resolution_seconds`는 정수 초 또는 `null`. `resolved_at`이 없는 행은 평균에서 빠지고, 전부 미해결이면 `0`이 아니라 `null`이다
- **한 응답의 수는 모두 한 스냅숏에서 센다.** 동시 `save_event` 가 있어도 `sum(by_kind)`·`sum(by_result)` 는 `total` 과 같다 —
  문장마다 스냅숏이 다르면 그 틈에 커밋된 행이 일부 칸에만 들어간다

### 상태

`GET /v1/status?project=`

문서 수, 청크 수, 이벤트 수, 마지막 ingest, 가장 최근 run, 최근 창의 hit_count=0 질의 수와 그 창의 길이(일).

```json
{
  "documents": 0,
  "chunks": 0,
  "events": 0,
  "last_ingest_at": null,
  "last_run": null,
  "index_origin": null,
  "zero_hit_queries": 0,
  "zero_hit_window_days": 30,
  "software": { "version": "0.0.1", "rules_version": 5, "schema_version": 10 }
}
```

`last_ingest_at`은 `status`가 `ok`나 `partial`인 run 의 마지막 `finished_at`이다 (D32). `partial` 은 읽을 수 있는 문서를 다 실은 run 이다 (D98).
실패한 run 은 세지 않는다 — 세면 실패가 마지막 색인으로 보고된다.
성공한 run 이 한 번도 없는 project 는 `null`이다.
`last_run`은 **상태를 가리지 않은** 가장 최근 run 이다 (D98) — 색인이 비었거나 낡은 까닭이 여기 있다. run 이 없으면 `null` 이다.

```json
{ "status": "partial", "started_at": "2026-12-23T09:00:00+00:00", "finished_at": "2026-12-23T09:00:02+00:00",
  "commit_sha": "5bf43381f48aa908192708043b60579bdda0f969", "files_failed": 1,
  "failures": [{ "path": "docs/legacy.md", "reason": "not-utf8" }] }
```

`failures` 는 앞의 열둘까지이고 전체 수는 `files_failed` 다. 사유는 아래 [색인](#색인)의 코드다. run 자체의 실패는 `path` 가 `null` 이고 사유가
`git`(저장소가 아니거나 git 이 열지 못했거나 받아 온 적이 없다) · `no-docs`(색인할 `.md` 가 없다) · `error` ·
`interrupted`(끝나지 못해 다음 run 이 회수했다 — 원장의 행에만 있고 가장 최근 run 의 사유로는 보이지 않는다) 중 하나다.
`status` 가 `running` 이면 도는 중이거나 죽은 run 이다 — 다음 run 이 가른다 (D32). 문구는 싣지 않는다 — CLI 의 stderr 에 있다.
순서 가드가 건너뛴 것은 run 이 아니라 여기 보이지 않는다 (D89 ③).
`index_origin` 은 마지막 `ok` · `partial` run 의 저장소다 (D102 ④) — `호스트/경로` 꼴이고 예는 `github.com/xzawed/sillok` 이다. 소유자와 이름이 지금 저장소의
`origin` 과 다르면 문서 검색은 **남의 저장소의 것**을 돌려주고 있다. 호스트는 `~/.ssh/config` 의 별칭일 수 있다. 그 run 이 원격을 몰랐으면 `null` 이다.
`software` 는 답한 프로그램의 판이다 (D104) — 색인 규칙의 판(`rules_version`)과 아는 스키마의 판(`schema_version`)이 PC 마다 다르면 옛 판을 올린다. 깔린 폴더는 `sillok --version` 만 찍는다.
`zero_hit_queries`는 최근 `zero_hit_window_days` 일 안의 `kb_query_logs` `hit_count = 0` 건수다 (D83).
창의 정본은 `src/sillok/service.py` 의 `ZERO_HIT_WINDOW_DAYS` 이고 응답이 그 값을 싣는다. 창 밖의 행은 지우지 않고 세지만 않는다 (D51).
그래서 이 수는 줄 수 있다 — 0건 질의가 창 밖으로 나가거나 검색이 뜸해도 준다. 줄었다고 문서가 나아진 것은 아니다.
그 행을 쓰는 것은 검색 둘뿐이다 — **`kb_status` 자신은 쓰지 않는다** (D48).
두 검색 다 키워드 전용이라(D34 · D86) 이 수는 `키워드가 찾지 못한 질의`다 — 질의 무게의 문턱(D112)을 넘은 행이 없었다는 뜻이고, 연산자를 쓴 이벤트 질의는 그 연산자대로 맞는 행이 없었다는 뜻이다.
벡터 팔이 있던 동안 좁아졌던 뜻(D65)은 D86 이 되돌렸다.
현황을 묻는 질의가 자기가 보고할 수를 늘리면 그 지표가 자기 자신을 센다.
`chunks_without_embedding` 은 D86 이 뺐다 — 채우는 길이 없어 `chunks` 로 다가갈 뿐인 수였다(그 차이인 옛 벡터 행은 줄기만 한다).
**`last_ingest_at` 의 `null` 은 정상이지 스텁이 아니다.**

모르는 `project`도 같은 0을 돌려준다. `NOT_FOUND`가 아니다 — 통계는 집합을 묻는 질의이고,
집합을 물으면 빈 집합이 답이다 (D35). 지목한 조회만 404를 낸다.
목록·타임라인은 v1 에 없다 (D58).

### 색인

`POST /v1/ingest`

요청은 `project` 필수, `workspace` · `force` 선택이다. **변경 파일 목록을 받지 않는다** (D30).
`project` 는 두 얼굴 모두 이 인스턴스의 라벨이어야 한다 — 다르거나 라벨이 없는 인스턴스면 `VALIDATION` 이다 (D89 ⑤).
기본값은 사람이 치는 얼굴의 편의라 CLI 에만 있다 — `--project` 를 빼면 라벨이다. HTTP 의 `project` 는 지금처럼 필수다 (D90 ⑤).
`force` 는 불리언이고 `true` 면 아래 순서 가드를 건너뛴다(복구용, D89). `null` 은 없는 것이고, 불리언도 `null` 도 아니면 `VALIDATION` 이다.
`workspace` 는 git 최상위로 올린 뒤 쓴다 — 경로는 그 뿌리 기준이다 (D88 ⑦).
`workspace` 가 빈 문자열이면 없는 것으로 읽는다 — CLI 의 `--workspace ''` 도 같은 함수(`service.resolve_workspace`)를 탄다 (D19·D37).
UNC·장치 경로(`\\`·`//`·`\??\` 로 시작 — `.`·`..` 를 접은 글자로 본다)는 풀기 **전에** `VALIDATION` 이다 — Windows 에서 푸는 동안 그 서버에 접속했다 (D78).
부분 목록에서는 "목록에 없다"가 *안 바뀌었다*인지 *사라졌다*인지 구분되지 않아 삭제 판정이 성립하지 않는다.

```json
{ "project": "sillok", "workspace": "/workspace" }
```

원천은 원격 기본값 브랜치의 커밋 트리다 — `origin/HEAD` → `origin/main` → `origin/master` → (원격이 없으면) `HEAD` (D88).
`origin/HEAD` 는 `sillok mcp` 의 자동 fetch 가 원격의 지금 기본값 브랜치로 옮긴다 (D103) — 이 호출은 원격에 닿지 않는다.
해시 비교 후 변경분만 다시 쪼갠다. 임베딩 패스는 없다 (D86).

```json
{ "ok": true, "data": {
  "run_id": 7, "project": "sillok", "status": "ok", "commit_sha": "5bf43381f48aa908192708043b60579bdda0f969",
  "files_seen": 10, "files_changed": 3, "files_deleted": 0, "files_failed": 0, "chunks_upserted": 41,
  "skipped": [{ "path": "docs/skills/sillok-storage/example.json", "reason": "not-md" }],
  "failed": []
} }
```

`commit_sha` 는 이 run 이 읽은 커밋이다 (D88).
`status`는 `ok` | `partial` | `failed` | `skipped` 중 하나다 (D32 · D98 · D89). **`failed`도 봉투는 `ok: true`다** —
run 이 시작됐으면 결과가 무엇이든 처리된 것이다. `status`를 안 읽는 클라이언트는 그것을 놓친다.
run 이 시작된 뒤의 `ok: false`는 DB 연결이 끊긴 경우의 `UNAVAILABLE` 하나다 (D32 · D100).
실패 문구(`kb_ingest_runs.error`)는 이 응답에 싣지 않는다 — CLI 가 stderr 에 싣는다 (D32).

**문서 하나의 실패는 그 문서만 빠뜨린다 (D98).** run 은 나머지를 싣고 삭제도 반영한 뒤 `partial` 로 끝나고, 빠진 문서는 `failed[]` 에 있다. `failed[]` 에는 문서만 있다 — run 이 멈춘 까닭은 `kb_status.last_run.failures` 와 CLI 의 stderr 가 말한다.
스캔한 문서를 하나도 읽지 못했거나 run 자체가 멈췄으면(git · DB 의 연결·디스크·권한 · 문서 0건) `failed` 이고 삭제를 반영하지 않는다.

| `failed[].reason` | 뜻 | 그 문서의 옛 행 |
|---|---|---|
| `not-utf8` · `nul` | 그 커밋의 내용을 글로 읽을 수 없다 | 지운다 |
| `name` | 이름을 UTF-8 로 담을 수 없다. `path` 는 표시형이다 (D70) | 행이 없다 |
| `blob-missing` | 이 PC 의 저장소가 그 내용을 갖지 않았다(부분 클론) | 남긴다 |
| `too-large` | 파일이나 실리는 크기(청크마다 제목을 다시 싣는다)가 상한(`src/sillok/ingest.py` 의 `MAX_DOCUMENT_BYTES`, D105)을 넘었거나 청크가 DB 의 한도를 넘었다 | 남긴다 |
| `error` | 그 밖의 예외. 트레이스백은 서버 로그에 있다 | 남긴다 |

락을 얻지 못하면 본문 대신 `CONFLICT` 409다. 요청 DB 자리가 없으면 run 을 시작하기 전에 `BUSY` 503이고, DB 에 붙지 못하면 `UNAVAILABLE` 503이다 (D82 · D100).
`files_changed`는 새로 넣었거나 본문이 바뀐 문서다. 유도 규칙의 판만 낡아 다시 만든 문서는 세지 않고
그 청크는 `chunks_upserted`가 센다 (D71) — `files_changed: 0` 인데 `chunks_upserted` 가 크면 판이 오른 run 이다.
`skipped[]`의 `reason`은 `not-md`·`symlink`·`submodule`(D88)·`not-regular` 넷이고 **응답에만 있다** — 컬럼으로 만들지 않는다.
`not-regular` 는 커밋 트리에 생기지 않는다(D88) — 값 목록에만 남는다.
이름이 유니코드로 담기지 않으면 `path` 는 표시형이고 삭제 판정의 키가 아니다 (D70).
링크로 건너뛴 경로와 **그 아래**의 행은 지우지 않는다 (D30 §1).

**순서 가드 (D89).** 같은 project 의 `commit_sha` 가 있는 마지막 `ok`·`partial` run 의 커밋(S)에서 새 커밋(N)으로 가는 run 이 뒤로 가거나(`behind`),
S 를 모르거나(`unknown-base`), 기록이 갈라졌거나(`diverged`), 이 프로그램이 낡았거나(`outdated-software`), 색인이 다른 저장소의 것이면(`other-origin`) 시작하지 않는다.
S = N 이면 앞의 `outdated-software` · `other-origin` 이 아닌 한 run 을 돈다 — 그 밖에 건너뛰는 것은 `sillok mcp` 의 자동 색인이 이미 끝난 일을 되풀이하지 않을 때(`up-to-date`)와 문서의 합계가 상한을 넘을 때(`too-big`)뿐이다.
DB 를 여러 PC 가 같이 써도 색인이 뒤로 가지 않게 하려는 것이다. 판정 순서의 정본은 D89 ② 다. 건너뛸 때 응답은 run 없이 이렇다.

```json
{ "ok": true, "data": {
  "run_id": null, "project": "sillok", "status": "skipped", "skip_reason": "behind",
  "commit_sha": "…", "files_seen": 0, "files_changed": 0, "files_deleted": 0, "files_failed": 0, "chunks_upserted": 0,
  "skipped": [], "failed": []
} }
```

`skip_reason` 은 `behind`(그 커밋의 조상) · `unknown-base`(마지막 커밋이 이 저장소에 없다) · `diverged`(서로 조상이 아니다) ·
`outdated-software`(이 프로그램보다 새 `RULES_VERSION` 이 쓴 행이 있다) · `other-origin`(이 라벨의 색인은 다른 저장소의 것이다, D102) · `up-to-date`(`sillok mcp` 의 자동 색인만, D90) · `too-big`(자동 색인만 — 실리는 크기의 합계나 파일 크기의 합계가 상한을 넘었다, D105) 중 하나다.
`skipped` 가 아닌 응답에는 `skip_reason` 이 없다. 건너뜀은 `kb_ingest_runs` 에 행을 남기지 않는다. CLI 는 사유를 stderr 한 줄에 쓰고 0 으로 끝난다.

**운영자 진입점은 이 엔드포인트가 아니라 CLI `sillok ingest`다 (D8·D20).**
여기는 이미 떠 있는 api에 같은 Service 함수를 태우는 HTTP 얼굴이고, MCP에는 노출하지 않는다.
아래 [MCP 도구](#mcp-도구)의 표에 없는 것은 누락이 아니라 의도다.
나중에 n8n webhook을 붙인다면(ADR `나중에 바꿔도 되는 것`) 이 얼굴을 쓴다.

## MCP 도구

도구 이름을 바꾸지 않는다. 설명이 길면 모델이 도구를 안 고른다. 설명은 짧게.

| 도구 | 대응 API | 메모 |
|---|---|---|
| `search_docs` | `POST /v1/search/docs` | top_k 기본 8, 최대 12 |
| `search_events` | `POST /v1/search/events` | 필터 권장 |
| `get_event` | `GET /v1/events/{id}` | |
| `get_file` | `GET /v1/files` | 부족할 때만 |
| `save_event` | `POST /v1/events` | 필드 없으면 에러 메시지를 그대로 돌려줌 |
| `save_doc` | `POST /v1/docs/proposals` | v1은 제안 |
| `event_stats` | `GET /v1/stats/events` | |
| `kb_status` | `GET /v1/status` | |

노출하지 않음: 임의 SQL, 대량 export, 문서 전체 덤프, 이벤트 일괄 삭제.
**resources·prompts·notifications도 v1에 없다.** 도구 여덟뿐이다 (D42–D46). **광고하지도 않는다** (D73).

### 안내문 (D109 · D110)

서버는 `initialize` 와 `server/discover` 의 답에 `instructions` 하나를 싣는다. 언제 먼저 `search_events` · `search_docs` 로 찾고 어떻게 찾는지, 모든 호출에 `project` 를 준다는 것, 언제 `save_event` 를 부르고 언제 부르지 않는지, 무엇을 적지 않는지, 라벨을 고르는 순서와 필드의 꼴을 말한다.
도구를 뒤늦게 싣는 클라이언트는 세션을 열 때 도구 이름과 이 글만 모델에 보인다 — 위의 설명에 적으면 늦다.
HTTP 와 stdio 가 같은 글이고 저장소나 사용자에 따라 달라지지 않는다. 전문은 `src/sillok/mcp_server.py` 의 `INSTRUCTIONS` 가 갖는다.
찾을지도 남길지도 모델이 정한다. 서버는 찾은 것을 먼저 밀어 넣거나 이벤트를 대신 만들지 않고, 검증은 `POST /v1/events` 의 거절 규칙 그대로다.

### 표면과 전송 (D43 · D45)

| 전송 | 표면 |
|---|---|
| Streamable HTTP | `POST /mcp` 와 `POST /mcp/` — **같은 핸들러다.** 그 둘 말고는 없다 |
| stdio | CLI `sillok mcp`. bind 플래그를 갖지 않고 **stdout은 프로토콜 채널**이라 로그는 stderr로 간다 |

`/mcp` 아래의 본문은 JSON-RPC이고 **`{ok, data|error}` 봉투 계약 밖이다.** 봉투는 `/v1`의 본문 계약이다.
`/mcp/아무거나`는 MCP가 아니라 **이 앱의 404 봉투**로 돌아온다 — 마운트가 아니라 두 경로만 이었기 때문이다.
D7 게이트는 앱 미들웨어라 `/mcp`도 덮는다. stdio는 부모 프로세스의 파이프라 토큰이 없다.
stdio 는 DB 에 닿지 못했거나 확인이 오래 걸려도 도구를 연다 (D104) — 닿을 때까지 모든 도구가 `UNAVAILABLE`(`database unreachable; nothing was written`)이고, 닿으면 다음 호출부터 된다. 닿은 DB 가 스키마나 역할로 거절하면 프로세스가 끝난다.
토큰이 없으면 D67 의 `Host` 게이트가 같은 자리에서 `/mcp` 를 먼저 거절한다(봉투, 422).
SDK 의 리바인딩 보호는 두 모드 모두 끈다 — 경계는 로컬 모드의 이 게이트와 노출 모드의 토큰이다 (D67).
본문 상한도 앱이 먼저 본다 — SDK 에 같은 4 MiB 를 명시해 넘기고 비교도 같아 SDK 의 평문 413 에는 닿지 않는다 (D68).

### 세대와 광고 (D73)

두 입구 모두 MCP 의 **두 세대**를 섬긴다. 세대는 SDK 가 가르고 앱은 고르지도 막지도 않는다.

| 세대 | 요청 | 서버를 알아보는 메서드 |
|---|---|---|
| 핸드셰이크 (`2024-11-05`–`2025-11-25`) | JSON-RPC 그대로. HTTP 는 무상태라 `initialize` 없이 불러도 되고, stdio 는 `initialize` 가 먼저다(`ping` 만 그 전에 답한다) | `initialize` |
| `2026-07-28` | `params._meta` 에 세대·클라이언트 능력을 싣고, HTTP 는 `MCP-Protocol-Version`·`Mcp-Method`·`Mcp-Name` 헤더로 되비춘다 | `server/discover` |

위의 약속(인자·결과·봉투·게이트·본문 상한)은 **두 세대에서 같다.** 2026-07-28 결과에는 SDK 가
`resultType` 과 `_meta` 의 서버 신원을 더 붙인다 — 껍데기이고 도구 텍스트는 같은 봉투다.
2026-07-28 의 프로토콜 오류는 HTTP 상태를 갖는다(`Method not found` 404, 매개변수·헤더 오류 400). 본문은 JSON-RPC 다.
예외는 SDK 전송층이다 — 2026-07-28 의 `Accept` 협상 실패는 본문 없는 406 이고(`subscriptions/listen` 은 `application/json` 과
`text/event-stream` 을 둘 다, 나머지는 `application/json` 을 받아야 한다). `Content-Type` 이 `application/json` 으로 시작하지 않으면(대소문자 무시)
두 세대 모두 평문 400 이다. 그 앞자리는 지났어도 미디어 타입이 소문자 `application/json` 이 아니면(매개변수는 된다)
핸드셰이크 세대는 415(JSON-RPC 본문)로 거절하고 2026-07-28 은 받는다.

HTTP 는 요청마다 세대를 고르고, **stdio 는 연결의 첫 요청이 세대를 정한다** — 한 파이프에서 세대를 섞지 못한다.

**섬기는 요청 메서드는 `tools/list`·`tools/call` 과 `ping`·`server/discover` 뿐이다** (핸드셰이크의 `initialize` 는 SDK 가 쥔다).
resources·prompts·`subscriptions/listen` 은 처리기가 없다 — 답은 `Method not found` 이거나, 그보다 먼저 선 SDK 검사
(매개변수 모양·`requestState`·2026-07-28 헤더·전송층)의 오류다. 결과도 스트림도 없다. 광고는 두 세대 모두
`"tools": {"listChanged": false}` 하나다 — 도구 여덟은 바뀌지 않고 서버가 먼저 보낼 것이 없다 (D43).
capabilities 원본이 그것뿐이고 빈 값도 붙지 않는다 (`tests/test_mcp.py` 가 원본을 그대로 비교한다).
틀린 `requestState` 는 `resources/read`·`prompts/get`·`tools/call` 에서 처리기보다 먼저 `-32602` 로 거절된다(SDK 검사, D73).

### 인자 (D42)

**전부 선택이다.** 필수 판정은 Service가 하고, 그래야 `save_event`의 거절 문구가 모델에게 그대로 간다.
기본값을 여기 복제하지 않는다 — `top_k`를 비우면 Service가 D33의 기본값을 쓴다.

| 도구 | 인자 |
|---|---|
| `search_docs` | `project` · `query` · `top_k` · `doc_type` · `status` · `module` |
| `search_events` | `project` · `query` · `kind` · `module` · `since` · `until` · `top_k` |
| `get_event` | `event_id` · `project` |
| `get_file` | `project` · `path` · `offset` |
| `save_event` | 저장 계약의 필드 그대로 (`project`…`supersedes`). `repeats`·`supersedes`는 정수만 받는다 — SDK 가 넓혀 주지 않는다 (D113) |
| `save_doc` | `project` · `path` · `body` · `base_hash` |
| `event_stats` | `project` · `module` · `since` |
| `kb_status` | `project` |

**표에 없는 인자는 HTTP 와 같은 봉투로 거절한다** (D69) — `unknown field: <이름>`, 정상 결과다(D44).
SDK 는 선언 밖 인자를 조용히 버리므로 서버가 도구를 부르기 전에 선언된 이름과 대조한다.

**타입이 걸린 자리는 예외다 — 둘이다** (D42). 스키마로 바꿀 수 없는 값(`top_k` 의 `5.5`, `query` 의 `5`)은
SDK가 도구를 부르기 전에 거절하고, 결과는 `isError` 이며 본문은 봉투가 아니다.
바꿀 수 있는 값은 SDK가 **넓혀 받는다** — `"8"`·`5.0`·`true` 가 정수 `8`·`5`·`1` 로, `'{"a":1}'` 이 객체로 Service에 닿는다.
`save_event` 의 `repeats`·`supersedes` 만은 정수가 아니면 거절한다 (D113).
HTTP 얼굴의 POST 본문에서는 같은 글자가 `VALIDATION` 이다 — 정수 자리의 bool 도 Service가 거절한다.
GET 의 경로·질의 값은 FastAPI 가 먼저 읽어 `5.0` 을 `5` 로 넓히고 `true` 는 거절한다 (D42).
전송 계층의 일이며, HTTP 얼굴에서 FastAPI가 `offset=x`를 먼저 거절하는 것과
같은 자리다 — 그쪽은 D21이 봉투로 덮고 이쪽은 덮지 못한다.

### 결과 (D44)

성공이든 실패든 **정상 결과**이고, 내용은 텍스트 한 덩이이며, 그 텍스트는
HTTP 얼굴이 돌려주는 **같은 봉투 JSON**이다. `structuredContent`를 함께 내보내지 않는다.
`VALIDATION`·`NOT_FOUND`·`CONFLICT`를 프로토콜 오류로 접지 않는다 — 셋을 나눠 둔 이유가 사라지고
모델이 같은 인자로 재시도한다. `INTERNAL`은 여기서도 고정 문구다.
`UNAUTHORIZED`는 HTTP 얼굴에만 있다.

**같은 인자면 두 얼굴의 봉투가 같아야 한다** (D46). 그 대조는 검사가 한다.
GET 의 필수 인자(`project`·`path`)도 Service 가 판정하므로 빠뜨린 호출의 문구가 두 얼굴에서 같다 (D69).
예외는 형이 틀린 값이다 — 어느 값을 거절하고 어느 값을 넓혀 받는지가 두 얼굴에서 다르다 (D42, 위 인자 절).
JSON 으로 파싱되지 않는 본문(짝 없는 서로게이트가 든 키 등)은 MCP 에서 JSON-RPC 파싱 오류다.

## 반환 크기

- excerpt / summary: **799자 + `…` 로 합 800자**다 (D33 §8). 원문은 `get_file` / `get_event`.
- `payload`: `json.dumps(payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False)`가 2000자를 넘으면
  `VALIDATION` 이고 문구는 `payload longer than 2000` 이다 (D58).
  **구분자를 빼면 기본값이 공백을 넣어 같은 객체가 재는 사람에 따라 갈린다.**
  `summary`와 같은 숫자다 — `get_event`가 행을 통째로 돌려주므로 같은 이유가 걸린다.
  저장된 `jsonb`는 Postgres가 정규화하므로 이 수는 **입력을 재는 것**이다.
- `root_cause`·`resolution`(2000자), `module`·`created_by`·`related_doc_path`(200자)도 같은 이유로 천장이 있다 (D68).
  **저장할 때 거는 천장이라 그 전에 저장된 행에는 걸리지 않는다** (D59 — 수정 경로가 없다).
- `event_stats` 는 **원장이 커져도 고정 상한 안에 있다.** 문자열 값은 `by_module` 의 키(`module`, 200자) 12개와
  `repeat_causes` 의 `module`·`root_cause`(200·2000자) 12쌍이 전부이고, 나머지는 enum 키와 수다 (D23·D58·D68).
  글자로 재면 JSON 직렬화의 이스케이프만큼 길 수 있고, 천장 전에 저장된 행은 이 상한 밖이다.
  `tests/test_service.py` 가 그 상한에 닿는 원장을 만들어 잰다 (감사 F004)
- `ingest`의 `skipped[]`·`failed[]`에는 천장이 없다 (D58·D98). MCP 도구가 아니고 운영자는 목록 전체를 원한다.
- 목록은 8개가 기본.
- 빈 결과는 `{ "results": [] }`. 모델이 채울 문장을 넣지 않음.

## 프롬프트에 넣을 한 줄 (클라이언트)

근거가 빈 배열이면 “Sillok에 없음”이라고 하고 추측하지 말 것.  
다만 문서 검색이 비었으면 `kb_status` 의 `last_run` 을 먼저 본다 — `null` 이면 색인한 적이 없는 것이고, `running` 이면 잠시 뒤에 다시 찾고, `partial` · `failed` 이면 “없음” 대신 색인이 온전하지 않다고 말한다.  
행이 있으면 발췌가(이벤트는 get_event 로 본문이) 질의에 맞는지 본다 — 질의의 일부만 맞힌 행일 수 있다.  
`status: current` 문서만 현재 규칙으로 쓴다.  
통계 숫자는 `event_stats`만 믿는다.

## UI — v1 비범위

D12에 따라 v1에서 웹 페이지를 만들지 않는다. 아래는 v1 이후 UI가 생길 때의 최소 요건이며,
v1에서는 같은 데이터를 `GET /v1/status`와 검색 API가 JSON으로 돌려주는 것으로 갈음한다.

최소:

- 프로젝트 선택
- 문서 목록 (path, status, indexed_at)
- 이벤트 타임라인
- 건수 카드 (event_stats)
- 검색 시험창 (search_docs / search_events와 동일 API)

별도 위키 엔진을 만들지 않는다.
