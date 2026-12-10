<div align="center">

<img src=".github/assets/logo.svg" alt="Sillok 로고 — 원장 위의 인장" width="96" height="96">

# Sillok · 실록

**AI 에이전트를 위한 로컬 지식 원장입니다.**<br>
현재 진실은 Git에, 무슨 일이 있었는지는 Postgres에 둡니다.
에이전트에는 파일 더미가 아니라 행 몇 개만 갑니다.

[![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16%20%2B%20pgvector-4169E1?logo=postgresql&logoColor=white)](https://github.com/pgvector/pgvector)
[![Docker Compose](https://img.shields.io/badge/Docker%20Compose-2496ED?logo=docker&logoColor=white)](https://docs.docker.com/compose/)
[![uv](https://img.shields.io/badge/uv-managed-DE5FE9?logo=astral&logoColor=white)](https://docs.astral.sh/uv/)
[![MCP](https://img.shields.io/badge/MCP-stdio%20%2B%20HTTP-000000?logo=modelcontextprotocol&logoColor=white)](https://modelcontextprotocol.io/)
[![License: Apache-2.0](https://img.shields.io/badge/License-Apache--2.0-blue)](LICENSE)

[빠른 시작](#빠른-시작) ·
[에이전트 연결](#ai-에이전트-연결) ·
[사용법](#사용법) ·
[동작 방식](#동작-방식) ·
[API 레퍼런스](#api-레퍼런스) ·
[문서](#문서)

[English README](README.md) · 정본은 영문입니다. **어긋나면 영문이 이깁니다 (D27).**

</div>

<p align="center">
  <img src=".github/assets/hero.svg" width="100%"
    alt="Git과 PostgreSQL 앞에 DB의 유일한 문인 Knowledge Service가 있다.
    AI 에이전트는 행 몇 개를 돌려주는 MCP 도구 여덟으로 거기에 닿는다.">
</p>

> [!NOTE]
> 공개된 개인 도구입니다 — 지원도, 하위호환 약속도 없습니다.
> 이 페이지의 응답은 전부 돌고 있는 스택에서 받은 것입니다.

<details>
<summary><b>목차</b></summary>

- [개요](#개요) — Sillok이 무엇을 어디에 두는가
- [왜 Sillok인가](#왜-sillok인가) — 무엇을 막으려고 만들었는가
- [빠른 시작](#빠른-시작) — 설치, 확인, 색인, 정지
- [AI 에이전트 연결](#ai-에이전트-연결) — Claude Code, stdio 클라이언트, 저장 위치 스킬
- [사용법](#사용법) — 도구 전부를 실제 요청과 응답으로
- [동작 방식](#동작-방식) — 구조, 배포, 요청 경로, 색인, 검색, 데이터 모델
- [API 레퍼런스](#api-레퍼런스) — 라우트, 봉투, 에러 코드, 응답 한도
- [설정](#설정) — 환경변수, 벡터 검색
- [보안](#보안) — 무엇이 열려 있고, 무엇이 막히고, 무엇이 새지 않는가
- [운영](#운영) — 백업, 두 번째 저장소, 문제 해결
- [개발](#개발) — 증거 명령과 그 뒤의 검사
- [코드 배치](#코드-배치) · [문서](#문서) ·
  [진행 상태](#진행-상태) · [라이선스](#라이선스)

</details>

---

## 개요

Sillok은 작고 완고한 저장소입니다. Git 작업 나무 하나에 겨눠 씁니다.
프로젝트의 **규범**과 **이력**을 일부러 다른 곳에 둡니다 — 위키가 로그가 되지 않게 하려는 것입니다.
RAG 플랫폼이 **아닙니다.**

핵심은 **적재량이 늘어도 질의당 토큰 비용이 거의 고정**이라는 점입니다 —
에이전트가 받는 것은 맞는 파일이 아니라 행 몇 개입니다.
"관련 문서 전부" 반환은 기능이 아니라 설계 위반으로 봅니다.

### 한눈에 보기

| 저장소 | 담는 것 | 시제 | 쓰는 쪽 | 읽는 길 |
|---|---|---|---|---|
| **Git** — `docs/**`, `adr/**`, 루트 `README*` | 현재 규칙, 구조, 결정 | 현재형. 최신본 하나 | 사람이 리뷰를 거쳐 쓴다. `save_doc`은 제안만 한다 | `search_docs` · `get_file` |
| **Postgres** — `kb_events` | 일어난 일: 시도, 장애, 결과 | 과거형. 행이 쌓인다 | `save_event` | `search_events` · `get_event` · `event_stats` |
| **Postgres** — `kb_documents` · `kb_chunks` | Git 문서의 검색 인덱스 | 언제든 Git에서 다시 만든다 | `sillok ingest` | `search_docs` |

### 설계 원칙

| 원칙 | 실제로 뜻하는 것 |
|---|---|
| **파일이 아니라 행** | 도구는 순위 매긴 행을 돌려준다. `get_file`도 색인된 경로 하나의 4000자 창이지 덤프가 아니다 |
| **DB의 문은 하나** | 질의는 Service에서만 돈다. 마이그레이션 러너는 스키마만 만든다. HTTP·MCP·CLI가 같은 함수를 부른다 |
| **채우지 않고 거절** | 필수 필드가 빠진 요청은 거절하고 **저장하지 않는다** |
| **세는 것은 SQL** | 통계는 필터와 `COUNT` / `AVG` 다. 세는 데 벡터를 쓰지 않는다 |
| **키 없이도 돈다** | `OPENAI_API_KEY`가 없으면 키워드 검색만 한다. 그것이 설계상 정상 상태다 |
| **커밋이 아니라 제안** | `save_doc`은 diff를 돌려준다. Git에 쓰는 것은 없다 |
| **문서가 코드를 이긴다** | 동작이 계약과 어긋나면 코드가 틀린 것이다 |

## 왜 Sillok인가

| 증상 | 무엇이 잘못되는가 | Sillok의 답 |
|---|---|---|
| 위키가 로그가 된다 | 규칙과 날짜별 시도가 한 파일에 쌓인다 | 규범은 Git, "언제 무엇이 있었는지"는 이벤트 원장. 섞이는 경로 자체가 없다 |
| 모델이 큰 파일을 읽고 틀린다 | 토큰을 쓰고 중간을 놓친다 | 도구가 문서가 아니라 **행**을 돌려준다 |
| 건수·재발을 글에서 셀 수 없다 | 숫자를 글에서 짐작해야 한다 | 이벤트를 SQL로 집계한다. `repeat_causes`가 반복 원인을 모듈별로 센다 |

> [!IMPORTANT]
> **Sillok이 아닌 것.** 채팅·드라이브를 뒤지는 전사 검색도, 공개 라이브러리 문서 서비스도,
> 지식그래프도 아니고, v1에는 웹 UI가 없습니다.
> Git에 커밋하지 않고, 반복된 이벤트를 스스로 문서로 승격하지도 않습니다 —
> 세어 주기만 하고 제안은 사람에게 맡깁니다.

## 빠른 시작

### 준비물

| 필요한 것 | 이유 |
|---|---|
| **Docker**와 Compose v2 (`docker compose`) | `db` + `api`를 돌린다. api 이미지가 자기 파이썬을 들고 있어 따로 설치할 것이 없다 |
| **Git** | 저장소를 받는다 |
| 비어 있는 **`127.0.0.1:8080`** | 게시되는 유일한 포트다 |
| 첫 빌드 때의 네트워크 | 이미지 빌드가 PyPI·Docker Hub·`ghcr.io`에서 받는다 |
| 예제용 `curl`과 POSIX 셸 | Git Bash · WSL · macOS · Linux. 빠른 시작은 아래에 PowerShell 판도 있다 |

api는 비루트 사용자로 돕니다.
그래서 Linux에서는 api가 마운트하는 나무를 다른 사용자도 읽을 수 있어야 합니다.
파일은 `o+r`, 디렉터리는 `o+rx`입니다.

### 1. 설치와 기동

```bash
git clone https://github.com/xzawed/Sillok.git
cd Sillok
docker compose up -d --wait
```

첫 `up`은 api 이미지를 굽고 마이그레이션을 적용한 뒤 두 컨테이너가 healthy가 될 때까지 기다립니다.
그다음부터는 구운 이미지를 다시 씁니다.
기본 설정에서 api는 이 저장소를 `/workspace`에 읽기 전용으로 마운트합니다 —
그래서 Sillok은 받자마자 자기 문서를 색인할 수 있습니다.

### 2. 응답 확인

```bash
curl -s "http://127.0.0.1:8080/v1/status?project=demo"
```

```json
{"ok":true,"data":{"documents":0,"chunks":0,"events":0,"last_ingest_at":null,"zero_hit_queries":0,"chunks_without_embedding":0}}
```

게시되는 포트는 `8080` 하나입니다.
Postgres는 Compose 내부 네트워크에 남으므로 그 바깥에서는 DB에 닿지 않습니다.

### 3. 문서 색인

```bash
docker compose exec api sillok ingest --project sillok
```

요약 한 줄을 찍습니다 — run id, 상태(`ok`·`partial`·`failed`), 본·바뀐·지운 파일 수입니다.
run이 `ok`일 때만 종료 코드 `0`으로 끝납니다.
`--project`는 디렉터리가 아니라 **원장의 라벨**입니다.
색인하는 경로는 언제나 셋입니다: `docs/**`, 루트 `README*`, `adr/**`.

### 4. 정지와 제거

```bash
docker compose stop      # 컨테이너만 멈춘다. 전부 남는다
docker compose down      # 컨테이너를 지운다. DB 볼륨은 남는다
```

> [!WARNING]
> `docker compose down -v`는 볼륨까지 지우고 이벤트 원장도 함께 지웁니다.
> 이벤트는 Git이 다시 만들어 주지 못하는 유일한 데이터입니다. 먼저 백업하십시오:
> [docs/operations.md](docs/operations.md)를 보십시오.

<details>
<summary><b>Windows PowerShell</b></summary>

Windows PowerShell에서는 `curl`이 `Invoke-WebRequest`의 별칭이고,
`curl.exe`로 넘기는 JSON 본문의 인용이 깨집니다. `Invoke-RestMethod`는 JSON 응답을 Latin-1로 읽어
한글이 깨집니다. 아래 도우미는 UTF-8로 보내고 읽습니다 —
Windows PowerShell 5.1에서 돌려 확인했습니다.

```powershell
git clone https://github.com/xzawed/Sillok.git
cd Sillok
docker compose up -d --wait
docker compose exec api sillok ingest --project sillok

function Invoke-Sillok {
  param([string]$Path, [hashtable]$Body)
  $req = @{ Uri = "http://127.0.0.1:8080$Path"; UseBasicParsing = $true }
  if ($Body) {
    $req.Method = "Post"
    $req.ContentType = "application/json; charset=utf-8"
    $req.Body = [Text.Encoding]::UTF8.GetBytes(($Body | ConvertTo-Json -Compress -Depth 5))
  }
  try { [Text.Encoding]::UTF8.GetString((Invoke-WebRequest @req).RawContentStream.ToArray()) }
  catch { $_.ErrorDetails.Message }
}

Invoke-Sillok "/v1/status?project=demo"
Invoke-Sillok "/v1/search/docs" @{ project = "sillok"; query = "kb_events"; doc_type = "runbook"; top_k = 1 }
Invoke-Sillok "/v1/events" @{ project = "demo" }
```

마지막 줄은 거절을 보여 줍니다: 오류 응답도 같은 봉투입니다.

</details>

## AI 에이전트 연결

도구 여덟은 HTTP 입구 하나, 또는 stdio로 닿습니다.
에이전트는 첫 ingest run이 끝난 뒤에 붙이십시오 —
그 전까지는 인덱스를 완료된 것으로 보지 마십시오.

| 전송 | 닿는 법 | 메모 |
|---|---|---|
| Streamable HTTP | `POST http://127.0.0.1:8080/mcp` | `serve`와 같은 프로세스다. 스택이 떠 있어야 한다 |
| stdio | `docker compose exec -T api sillok mcp` | 별도 프로세스다. **stdout은 프로토콜만 나르고** 로그는 stderr로 간다. 파이프가 파이프로 남도록 `-T`를 뺄 수 없다 |

어느 입구든 MCP의 두 세대에 답합니다 —
`initialize` 핸드셰이크와, `server/discover`로 찾는 2026-07-28의 요청별 형식입니다.
광고하는 것은 도구뿐이고, 모든 도구가 `project` 라벨을 받습니다.

### Claude Code

```bash
claude mcp add --transport http sillok http://127.0.0.1:8080/mcp
```

### stdio로 붙는 MCP 클라이언트

`mcpServers` JSON 블록으로 설정하는 클라이언트용입니다.
경로는 받은 저장소의 절대 경로로 바꾸십시오.

```json
{
  "mcpServers": {
    "sillok": {
      "command": "docker",
      "args": ["compose", "-f", "/absolute/path/to/Sillok/docker-compose.yml",
               "exec", "-T", "api", "sillok", "mcp"]
    }
  }
}
```

### 엔드포인트를 손으로 확인

HTTP로 부르는 도구 호출에는 세션이 필요 없습니다.
결과는 HTTP 얼굴이 돌려주는 것과 **같은 봉투**를 텍스트로 나릅니다:

```bash
curl -s http://127.0.0.1:8080/mcp \
  -H 'Content-Type: application/json' \
  -H 'Accept: application/json, text/event-stream' \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/call",
       "params":{"name":"kb_status","arguments":{"project":"demo"}}}'
```

```json
{
  "jsonrpc": "2.0",
  "id": 1,
  "result": {
    "content": [
      {
        "text": "{\"ok\":true,\"data\":{\"documents\":0,\"chunks\":0,\"events\":0,\"last_ingest_at\":null,\"zero_hit_queries\":0,\"chunks_without_embedding\":0}}",
        "type": "text"
      }
    ],
    "isError": false
  }
}
```

### 저장 위치를 에이전트에게 가르치기

[docs/skills/sillok-storage/SKILL.md](docs/skills/sillok-storage/SKILL.md)는 결정 트리입니다 —
어떤 글이 문서가 되고 어떤 글이 이벤트가 되는지, 저장 위치를 정합니다.
배포용 파일이므로 에이전트가 일하는 프로젝트로 폴더째 복사해 쓰고,
고칠 때는 사본이 아니라 여기의 원본을 고치십시오.

```mermaid
flowchart TD
  start(["남길 만한 글"]) --> q1{{"1 · 이 글이 없으면 내일<br/>구현·운영 방법이 달라지는가?"}}
  q1 -- 예 --> git["Git 후보"]
  q1 -- 아니오 --> ev["이벤트 후보"]
  git --> q2{{"2 · 날짜·시도·성공실패가<br/>본문의 핵심인가?"}}
  q2 -- 예 --> ev
  q2 -- 아니오 --> q3{{"3 · 이미 Git에 같은 주제의<br/>현재 문서가 있는가?"}}
  q3 -- "사건이다" --> ev
  q3 -- "규칙을 바꾼다" --> edit["기존 Git 문서를 수정<br/>save_doc → 제안<br/>새 파일 남발 금지"]
  ev --> q4{{"4 · 이벤트인데<br/>필수 필드가 빠졌는가?"}}
  q4 -- 예 --> fill["저장하지 말고 필드를 채운다"]
  q4 -- 아니오 --> save["save_event"]
  save --> q5{{"5 · 같은 project+module<br/>+root_cause 이벤트가<br/>2회 이상인가?"}}
  q5 -- 예 --> promote["Git에 한 문단<br/>승격을 제안한다.<br/>이벤트를 문서로<br/>복사하지 않는다"]
```

에이전트 지시문에 넣을 만한 세 줄입니다. 계약에 적힌 그대로입니다:

```text
근거가 빈 배열이면 “Sillok에 없음”이라고 하고 추측하지 말 것.
status: current 문서만 현재 규칙으로 쓴다.
통계 숫자는 event_stats만 믿는다.
```

## 사용법

아래 예제는 HTTP입니다. 에이전트는 같은 기능을 MCP로 부릅니다.
여기의 이벤트는 라벨 `demo`를, 색인은 `sillok`을 씁니다 — 둘 다 원장의 라벨이지
디렉터리가 아니고, 같을 필요도 없습니다.
긴 응답은 읽기 좋게 펼쳐 적었습니다 — 서비스는 압축된 JSON을 보냅니다.
값은 서비스가 보낸 그대로이고, 고친 자리에는 그렇다고 적었습니다.

### 이벤트 기록 — 채워 주지 않고 거절한다

필수 필드는 여섯입니다: `project`, `kind`, `title`, `summary`, `occurred_at`(오프셋 포함), `result`.
하나라도 없으면 **저장하지 않습니다.**

```bash
curl -s -X POST http://127.0.0.1:8080/v1/events \
  -H 'Content-Type: application/json' -d '{"project":"demo"}'
```

```json
{"ok":false,"error":{"code":"VALIDATION","message":"missing required field: kind, title, summary, occurred_at, result"}}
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
  echo
done
```

네 번 부르면 응답도 넷입니다. 빈 DB 기준으로 `id`는 1부터 증가합니다.

```json
{"ok":true,"data":{"id":1}}
{"ok":true,"data":{"id":2}}
{"ok":true,"data":{"id":3}}
{"ok":true,"data":{"id":4}}
```

성공이든 실패든 **앱이 보내는 `/v1` 본문은 언제나 같은 봉투**입니다.
프레임워크 기본 응답이 새어 나오지 않습니다.
`save_event`는 멱등이 아닙니다 — 재시도하면 행이 하나 더 생깁니다.

### 반복은 모듈까지 갈라서 센다

같은 `root_cause`라도 모듈이 다르면 다른 반복입니다.
합치면 **있지도 않은 네 번의 반복**을 보고하게 됩니다.

```bash
curl -s "http://127.0.0.1:8080/v1/stats/events?project=demo"
```

```json
{
  "ok": true,
  "data": {
    "total": 4,
    "by_kind": { "failure": 4 },
    "by_result": { "failure": 4 },
    "by_module": { "auth": 2, "billing": 2 },
    "by_module_omitted": 0,
    "repeat_causes": [
      { "module": "auth", "root_cause": "pool exhausted", "count": 2 },
      { "module": "billing", "root_cause": "pool exhausted", "count": 2 }
    ],
    "avg_resolution_seconds": 3600
  }
}
```

통계는 **벡터를 쓰지 않고** 필터와 `COUNT`/`AVG`만 씁니다.
미해결 건은 평균에서 빠지므로 전부 미해결이면 `0`이 아니라 `null`입니다.
`by_*`는 JSON 객체라 키 순서는 보장하지 않습니다.

### 이벤트 검색

필터가 먼저입니다 — `project`, `kind`, `module`, 그리고 `[since, until)` 기간 —
키워드는 남은 집합에만 걸립니다.
여기서는 `query`가 선택이고, 없으면 거른 집합이 최신순으로 돌아옵니다.

```bash
curl -s -X POST http://127.0.0.1:8080/v1/search/events \
  -H 'Content-Type: application/json' \
  -d '{"project":"demo","query":"pool","module":"auth","top_k":2}'
```

```json
{
  "ok": true,
  "data": {
    "results": [
      {
        "id": 2,
        "title": "pool exhausted after deploy",
        "summary": "connection pool ran out",
        "kind": "failure",
        "result": "failure",
        "module": "auth",
        "occurred_at": "2026-08-31T09:00:00+00:00",
        "score": 0.016393
      },
      {
        "id": 1,
        "title": "pool exhausted after deploy",
        "summary": "connection pool ran out",
        "kind": "failure",
        "result": "failure",
        "module": "auth",
        "occurred_at": "2026-08-31T09:00:00+00:00",
        "score": 0.016129
      }
    ]
  }
}
```

두 `auth` 행은 키워드에 똑같이 걸리므로,
동점은 더 늦은 `occurred_at`이, 그다음은 더 큰 id가 이깁니다.
`score`는 그 순위를 따르고 이 응답 안에서만 비교됩니다.
여기서 `summary`는 800자에서 잘립니다 — 행 전체는 `get_event` 한 번이면 봅니다.

### 이벤트 하나 읽기

```bash
curl -s "http://127.0.0.1:8080/v1/events/1?project=demo"
```

```json
{
  "ok": true,
  "data": {
    "id": 1,
    "project": "demo",
    "module": "auth",
    "kind": "failure",
    "title": "pool exhausted after deploy",
    "summary": "connection pool ran out",
    "root_cause": "pool exhausted",
    "resolution": null,
    "result": "failure",
    "severity": null,
    "occurred_at": "2026-08-31T09:00:00+00:00",
    "resolved_at": "2026-08-31T10:00:00+00:00",
    "source": "agent",
    "related_doc_path": null,
    "payload": {},
    "created_at": "2026-12-09T00:10:23.558820+00:00",
    "created_by": null
  }
}
```

`project`는 필수입니다. 없는 id와 다른 project의 id는 같은 `NOT_FOUND`를 받습니다 —
하나를 지목한 조회라서 빈 결과 대신 404로 답합니다.

### 문서 검색

색인은 `sillok`에 있습니다. `doc_type`으로 런북에 좁혀 한 행만 물어봅니다.

```bash
curl -s -X POST http://127.0.0.1:8080/v1/search/docs \
  -H 'Content-Type: application/json' \
  -d '{"project":"sillok","query":"kb_events","doc_type":"runbook","top_k":1}'
```

```json
{
  "ok": true,
  "data": {
    "results": [
      {
        "path": "docs/operations.md",
        "heading_path": "Sillok 운영 절차 > 새 머신에서 같은 상태 만들기",
        "excerpt": "Sillok 운영 절차 > 새 머신에서 같은 상태 만들기 **옮겨야 하는 것은 `kb_events` 덤프 하나다.** …",
        "commit_sha": "",
        "status": "current",
        "score": 0.016393
      }
    ]
  }
}
```

`OPENAI_API_KEY`가 없는 설치는 키워드로 순위를 매깁니다 — 이 예제가 그렇습니다.
`score`는 유사도가 아니며 이 응답 안에서만 비교되고, 키가 있으면 달라집니다.
`excerpt`는 페이지 폭 때문에 여기서 줄인 것이고 `…`도 서비스가 아니라 이 페이지가 붙였습니다.
키워드 인덱스가 보는 텍스트에서 잘라 내는데, 그 텍스트는 heading 경로로 시작합니다.
서비스는 800자에서 자릅니다. `commit_sha`는 v1 내내 빈 문자열입니다.

### 파일의 창 읽기

```bash
curl -s "http://127.0.0.1:8080/v1/files?project=sillok&path=docs/plan.md"
```

```json
{
  "ok": true,
  "data": {
    "project": "sillok",
    "path": "docs/plan.md",
    "text": "---\ntitle: Sillok 구현 계약\ndoc_type: other\n…",
    "offset": 0,
    "next_offset": 5762,
    "total_bytes": 17309,
    "truncated": true
  }
}
```

`text`는 페이지 폭 때문에 여기서 줄인 것이고 `…`도 이 페이지가 붙였습니다.
`text`는 파일의 원본 바이트이고 정규화하지 않습니다:
줄끝이 CRLF인 체크아웃이면 여기에 `\r\n`이 오고 바이트 수도 커집니다.
`offset`·`next_offset`·`total_bytes`는 글자가 아니라 **바이트**를 세므로,
한글 창은 글자 수보다 많은 바이트에 걸칩니다. 숫자는 파일을 따라 바뀝니다.
이어 읽으려면 `offset=`에 `next_offset`을 넘깁니다.
색인된 경로만 열립니다 — 색인이 곧 허용 목록입니다.

### 문서 변경 제안

`save_doc`은 색인된 문서의 **전체** 새 본문을 받고 diff로 답합니다.
Git에는 쓰지 않습니다. `base_hash`를 주면 그사이 바뀐 문서는 거절합니다:

```bash
curl -s -X POST http://127.0.0.1:8080/v1/docs/proposals \
  -H 'Content-Type: application/json' \
  -d '{"project":"sillok","path":"docs/spec.md","body":"# Sillok\n",
       "base_hash":"sha256:0000000000000000000000000000000000000000000000000000000000000000"}'
```

```json
{"ok":false,"error":{"code":"CONFLICT","message":"document changed since base_hash"}}
```

`base_hash` 없이 같은 요청을 보내면 제안이 돌아옵니다
(`diff`는 페이지 폭 때문에 여기서 줄였습니다):

```json
{
  "ok": true,
  "data": {
    "proposal": {
      "project": "sillok",
      "path": "docs/spec.md",
      "exists": true,
      "diff": "--- a/docs/spec.md\n+++ b/docs/spec.md\n@@ … @@\n----\n-title: Sillok 명세\n…\n+# Sillok\n",
      "body": "# Sillok\n"
    }
  }
}
```

diff는 체크아웃의 줄끝과 무관하게 정규화한 텍스트 — BOM 없음, LF 줄끝 — 위에서 만듭니다.
`base_hash`는 `sha256:`에 그 같은 텍스트의 소문자 16진 64자를 붙인 것입니다.

### 현황 확인

```bash
curl -s "http://127.0.0.1:8080/v1/status?project=demo"
```

```json
{"ok":true,"data":{"documents":0,"chunks":0,"events":4,"last_ingest_at":null,"zero_hit_queries":0,"chunks_without_embedding":0}}
```

색인하지 않은 라벨로 검색하거나 세면 빈 결과가 돌아오고,
그것이 올바른 답입니다 — 여기서는 `NOT_FOUND`가 아니라 같은 0입니다.
`get_file`은 경로 하나를 지목하므로 대신 `NOT_FOUND`로 답합니다.
`zero_hit_queries`는 검색 로그에서 옵니다. 검색 도구 둘이 질의마다 한 행을 남깁니다.

## 동작 방식

### 시스템 구조

```mermaid
flowchart LR
  subgraph clients["클라이언트"]
    agent["AI 에이전트<br/>MCP 클라이언트"]
    person["사람·스크립트<br/>curl · CI"]
    operator["운영자<br/>터미널"]
  end
  subgraph api["api 컨테이너 — Knowledge Service"]
    http["HTTP API<br/>/v1/*"]
    mcp["MCP · Streamable HTTP<br/>POST /mcp"]
    stdio["MCP · stdio<br/>sillok mcp"]
    cli["CLI<br/>sillok ingest · migrate"]
    svc[["Service 함수<br/>모든 질의"]]
    mig["마이그레이션 러너<br/>serve·mcp 기동 때,<br/>또는 sillok migrate"]
  end
  db[("PostgreSQL 16 + pgvector<br/>kb_documents · kb_chunks<br/>kb_events · kb_ingest_runs<br/>kb_query_logs")]
  tree[/"Git 작업 나무<br/>/workspace에 읽기 전용"/]
  openai["OpenAI 임베딩<br/>키가 있을 때만"]
  agent -- "도구 8" --> mcp
  agent -- "도구 8" --> stdio
  person -- "JSON" --> http
  operator --> cli
  http --> svc
  mcp --> svc
  stdio --> svc
  cli --> svc
  cli -- "migrate" --> mig
  svc -- "SQL" --> db
  mig -- "DDL" --> db
  svc -. "docs/** · adr/** · README* 읽기" .-> tree
  svc -. "선택" .-> openai
```

| 층 | 구성 요소 | 책임 |
|---|---|---|
| 1 | PostgreSQL + pgvector | 이벤트 원장, 문서 인덱스, ingest run, 검색 로그 |
| 2 | Knowledge Service (FastAPI) | 검색·저장·통계·색인. DB를 만지는 유일한 문 |
| 3 | 접근 | MCP 도구(AI의 손) · 저장 위치 스킬(판단 기준) · JSON 현황 API |

- **DB에 질의하는 코드는 Service뿐입니다.**
  옆의 마이그레이션 러너는 스키마만 만듭니다.
  사람용 UI는 HTTP API를 거치고, MCP 도구와 CLI는 같은 함수를 인프로세스로 부릅니다.
  금지되는 것은 어디서든 **두 번째 SQL 계층**이 생기는 것입니다.
- **계약 하나, 얼굴 셋.** 같은 인자면 HTTP, HTTP 위의 MCP, stdio 위의 MCP가 같은 봉투를 돌려줍니다.

### 배포 토폴로지

```mermaid
flowchart LR
  client["curl · MCP 클라이언트"] -- "127.0.0.1:8080<br/>게시되는 유일한 포트" --> api
  repo[/"저장소 작업 나무"/] -- "읽기 전용<br/>/workspace" --> api
  subgraph compose["docker compose"]
    api["api<br/>uid 10001 · 읽기 전용 루트<br/>capability 전부 제거"] -- "db:5432<br/>내부 네트워크만" --> db[("db<br/>pgvector/pgvector:pg16")]
    db --- vol[("볼륨<br/>db_data")]
  end
```

커밋된 Compose 파일은 `5432`를 게시하지 않습니다.
`serve`는 bind하기 전에 마이그레이션을 전부 다시 돌립니다 — 하나하나가 멱등입니다 —
그래서 새 볼륨도 스키마를 갖춘 채로 뜹니다.

### 요청 경로

```mermaid
sequenceDiagram
  autonumber
  participant A as AI 에이전트
  participant G as HTTP 게이트
  participant E as MCP 입구
  participant S as Service
  participant P as PostgreSQL
  A->>G: POST /mcp · tools/call search_docs
  G->>E: 본문 상한, 그다음 Host/Origin 또는 Bearer
  E->>S: HTTP와 같은 함수
  S->>P: 필터 · 키워드 (+ 벡터)
  P-->>S: 순위 매긴 행
  S->>P: kb_query_logs 한 행
  S-->>E: {"ok": true, "data": {...}}
  E-->>A: 같은 봉투를 텍스트로
```

게이트는 `/mcp`를 포함한 모든 HTTP 경로를 감쌉니다. stdio는 게이트를 지나지 않습니다 —
부모 프로세스의 파이프이고 토큰을 나르지 않습니다.

### 색인

```mermaid
flowchart TD
  run["sillok ingest --project sillok"] --> lock{{"같은 project의 ingest가<br/>이미 도는가?"}}
  lock -- 예 --> refuse["거절<br/>HTTP는 CONFLICT<br/>CLI는 종료 코드 1"]
  lock -- 아니오 --> walk["세 경로를 걷는다<br/>docs/** · adr/**<br/>루트 README*"]
  walk --> skipped["보고하고 건너뛴다<br/>not-md · symlink<br/>not-regular"]
  walk --> hash[".md마다 해시<br/>BOM·줄끝 정규화"]
  walk --> gone["나무에서 사라진 파일은<br/>행을 잃는다"]
  hash --> changed{{"본문이나 유도 규칙이<br/>바뀌었는가?"}}
  changed -- 아니오 --> keep["청크를 그대로 둔다"]
  changed -- 예 --> chunk["그 경로의 청크를 지우고<br/>헤딩에서 쪼개 넣는다<br/>tsv는 Postgres가 생성"]
  keep --> embed{{"OPENAI_API_KEY가 있는가?"}}
  chunk --> embed
  embed -- 아니오 --> nulls["embedding은 NULL<br/>키워드 검색만"]
  embed -- 예 --> backfill["벡터가 빈 청크를<br/>전부 임베딩"]
  nulls --> status["run 상태<br/>ok · partial · failed"]
  backfill --> status
```

전체 스캔이 곧 삭제 판정입니다: 걸음이 더 보지 못한 것은 인덱스에서 지웁니다.
HTTP 얼굴 `POST /v1/ingest`도 같은 함수를 돌리고, MCP에는 노출하지 않습니다.

### 검색 순위

`search_docs` — 질의가 필수이고, 순위 목록 둘을 합칩니다:

```mermaid
flowchart LR
  d1["질의"] --> d2["필터<br/>project · module<br/>doc_type · status"]
  d2 --> d3["키워드 팔<br/>tsv · simple 구성"]
  d2 --> d4["벡터 팔<br/>벡터가 있을 때만"]
  d3 --> d5["RRF 병합<br/>k = 60"]
  d4 --> d5
  d5 --> d6["문서당 최대 2행<br/>top_k: 기본 8, 최대 12"]
```

`search_events` — 필터가 먼저이고, 키워드는 남은 집합을 좁히기만 합니다:

```mermaid
flowchart LR
  e1["필터 먼저<br/>project · kind · module<br/>since · until"] --> e2{"질의?"}
  e2 -- 있음 --> e3["키워드 검색<br/>title · summary<br/>root_cause · resolution"]
  e2 -- 없음 --> e4["최신순"]
  e3 --> e5["top_k 행<br/>summary는 800자에서 자름"]
  e4 --> e5
```

식별자·에러 코드·날짜·건수는 벡터로 풀지 않습니다 — 필터와 SQL이 맡습니다.
v1은 이벤트를 아예 임베딩하지 않습니다.

### 데이터 모델

```mermaid
erDiagram
  kb_documents ||--o{ kb_chunks : "쪼갬"
  kb_documents {
    bigint id PK
    text project
    text path
    text doc_type
    text status
    text content_hash
    timestamptz indexed_at
  }
  kb_chunks {
    bigint id PK
    bigint document_id FK
    int chunk_idx
    text heading_path
    text content
    vector embedding "1536차원, 키 없으면 NULL"
    tsvector tsv "생성 컬럼"
  }
  kb_events {
    bigint id PK
    text project
    text module
    text kind
    text title
    text summary
    text root_cause
    text result
    timestamptz occurred_at
    timestamptz resolved_at
    jsonb payload
    tsvector tsv "생성 컬럼"
  }
  kb_ingest_runs {
    bigint id PK
    text project
    text status
    int files_seen
    int chunks_upserted
  }
  kb_query_logs {
    bigint id PK
    text client "http 또는 mcp"
    text tool
    text query
    int hit_count
    int latency_ms
  }
```

| 테이블 | 담는 것 | 백업 |
|---|---|---|
| `kb_events` | 이벤트 원장 | **한다** — Git에 사본이 없다 |
| `kb_documents` · `kb_chunks` | 문서 인덱스 | 하지 않는다 — `sillok ingest`가 Git에서 다시 만든다 |
| `kb_ingest_runs` | 색인 run 이력 | 하지 않는다 — 색인 이력이지 지식이 아니다 |
| `kb_query_logs` | 검색마다 한 행 | 하지 않는다 — 측정이다. 잃어도 지식을 잃지 않는다 |

DDL 전문은 [docs/data-model.md](docs/data-model.md)에 있습니다.

## API 레퍼런스

### 라우트와 도구

| MCP 도구 | HTTP | 하는 일 |
|---|---|---|
| `search_docs` | `POST /v1/search/docs` | 질의에 대한 문서 행 — 순위 매김 |
| `search_events` | `POST /v1/search/events` | 사건 검색 — 필터 먼저, 그다음 키워드 |
| `get_event` | `GET /v1/events/{id}?project=` | 이벤트 하나를 id로 |
| `get_file` | `GET /v1/files?project=&path=&offset=` | 색인된 파일의 창 하나 |
| `save_event` | `POST /v1/events` | 사건을 원장에 남김. 빠진 필드가 있으면 거절 |
| `save_doc` | `POST /v1/docs/proposals` | 문서 본문 제안과 그 diff. Git에 쓰지 않음 |
| `event_stats` | `GET /v1/stats/events?project=&module=&since=` | SQL 집계 — 모듈별 반복 포함 |
| `kb_status` | `GET /v1/status?project=` | project 라벨 하나의 현황 |
| — | `POST /v1/ingest` | `sillok ingest`의 HTTP 얼굴. MCP 도구가 아니다 |

이름은 [docs/plan.md](docs/plan.md) §5가 소유합니다.
요청·응답의 필드 전부는 [docs/service-and-mcp.md](docs/service-and-mcp.md)에 있습니다.
그 밖의 경로는 정직하게 404입니다 — 스텁은 없습니다.

### 봉투와 에러 코드

```json
{ "ok": true,  "data": {} }
{ "ok": false, "error": { "code": "VALIDATION", "message": "query required" } }
```

| 코드 | HTTP | 언제 |
|---|---|---|
| `VALIDATION` | 422 | 빠졌거나 형식이 틀린 필드, 모르는 필드, 천장을 넘는 값, 로컬 모드의 루프백이 아닌 `Host`·`Origin`, 로컬 모드의 `Origin` 없는 교차 사이트 요청, ingest 의 UNC·장치 `workspace`, JSON 으로 선언되지 않은 `/v1` POST 본문 |
| `UNAUTHORIZED` | 401 | 토큰이 설정됐는데 `Authorization: Bearer` 헤더가 없거나 다르거나 둘 이상이다 |
| `NOT_FOUND` | 404 | 하나를 지목한 조회에 답이 없다. 집합 질의는 대신 빈 결과다 |
| `CONFLICT` | 409 | 같은 project를 이미 색인하고 있거나, `save_doc`의 `base_hash`가 맞지 않는다 |
| `INTERNAL` | 500 | 서버 결함. 문구는 언제나 고정 문자열 `internal error` |

빈 검색 결과는 오류가 아닙니다 — `{ "results": [] }` 그대로이고,
모델이 채울 문장을 넣지 않습니다.

### 응답 한도

| 한도 | 값 |
|---|---|
| 검색당 행 수 (`top_k`) | 기본 8, 최대 12 |
| `search_docs`의 문서당 행 수 | 2 — 그래서 `top_k`보다 적게 올 수 있다 |
| 결과의 `excerpt`와 이벤트 `summary` | 800자. 잘렸으면 마지막 한 글자가 `…` |
| `get_file` 창 | 4000자 |
| `repeat_causes` · `by_module` | 각각 12개. `by_module_omitted`는 잘라 낸 `by_module` 키 수를 센다. `repeat_causes`에는 그런 수가 없다 |
| 요청 본문 | 4 MiB. `/mcp`를 포함한 모든 경로 |
| 이벤트 `title` · `summary` | 200 · 2000자 |

## 설정

### 환경변수

| 이름 | 기본값 | 역할 |
|---|---|---|
| `DATABASE_URL` | `postgresql://sillok:sillok@127.0.0.1:5432/sillok` | 앱 DSN. URL 하나로 둔다 |
| `SILLOK_MIGRATION_DATABASE_URL` | 빈 값 | 마이그레이션 러너의 DSN — 표의 주인. 빈 값이면 러너도 `DATABASE_URL` 로 돈다. 값을 두면 `DATABASE_URL` 은 Service 의 역할이다 (D80) |
| `SILLOK_HOST` | `127.0.0.1` | bind 호스트. Compose의 api는 `0.0.0.0`으로 덮는다 |
| `SILLOK_PORT` | `8080` | bind 포트 |
| `SILLOK_WORKSPACE` | `.` | workspace 루트. 한 인스턴스는 한 workspace를 섬긴다 |
| `SILLOK_BEARER_TOKEN` | 빈 값 | 빈 값이면 로컬 무인증 모드. 값을 두면 `Authorization: Bearer`를 요구한다 |
| `OPENAI_API_KEY` | 빈 값 | 빈 값이면 `embedding`은 NULL이고 키워드 검색만 한다 |

> 정본은 ADR [D16](adr/0001-v1-stack-decisions.md)입니다 — 값이 다르면 ADR이 이깁니다.

Compose에서 `.env`가 바꾸는 것은 `SILLOK_BEARER_TOKEN`·`OPENAI_API_KEY`·`POSTGRES_*`뿐이고,
나머지 넷은 `docker-compose.yml`이 직접 정합니다.
비밀은 환경변수로만 옵니다 — [.env.example](.env.example)을 보십시오.

### 벡터 검색 켜기

임베딩은 설계상 선택입니다.
이벤트 검색은 어느 쪽이든 키워드만입니다 — v1은 이벤트를 임베딩하지 않습니다.

```bash
[ -f .env ] || cp .env.example .env   # 그다음 .env 의 OPENAI_API_KEY 에 키를 넣는다
docker compose up -d --wait
docker compose exec api sillok ingest --project sillok
```

`up`이 api 컨테이너를 다시 만들어야 키가 보입니다.
이미 색인된 청크는 ingest가 백필할 때까지 NULL로 남으므로, 마지막 줄이 색인을 한 번 더 돌립니다.

## 보안

| 층 | 통제 |
|---|---|
| 네트워크 | `127.0.0.1:8080`만 게시한다. Postgres는 내부 네트워크에서만 닿는다 |
| DB 역할 | Compose의 api는 요청을 `sillok_api`로 처리한다 — 원장은 읽고 더하기만 한다. 러너만 표의 주인으로 붙고, Service 의 역할이 다른 역할에 들었거나, 큰 객체·기본 권한·임시 객체 말고 무엇의 주인이거나, CREATE 가 있거나, 원장에 읽기·더하기 밖의 권한을 가지면 뜨지 않는다 |
| 로컬 모드 | 토큰이 없으면 모든 경로가 루프백 `Host`만 받고, `Origin`도 루프백일 때만 받는다 — 브라우저 DNS 리바인딩을 막는 경계다. `Origin` 없이 브라우저가 `Sec-Fetch-Site: cross-site` 로 표시한 요청도 거절한다(링크를 눌러 연 최상위 이동은 받는다). 두 모드에서 앱이 내는 모든 응답에 `nosniff`·`Cross-Origin-Resource-Policy: same-origin` 을 단다 |
| 노출 모드 | `SILLOK_BEARER_TOKEN`이 있으면 `/mcp`를 포함한 모든 HTTP 요청이 Bearer 헤더를 요구한다. `127.0.0.1` 밖으로 게시하기 **전에** 둔다. 없으면 `sillok serve --host` 가 루프백 밖 주소를 거절한다 |
| 컨테이너 | 비루트(uid 10001), 읽기 전용 루트 파일시스템, capability 전부 제거, 권한 상승 금지, workspace 읽기 전용 마운트 |
| 오류 | `INTERNAL`은 고정 문자열 `internal error`만 싣는다 — 예외 문구·경로·DSN·토큰·키가 새지 않는다 |
| 입력 | 게이트보다 먼저 도는 4 MiB 본문 상한, 모르는 필드 거절, 저장 필드와 질의의 길이 천장 |

로컬 모드에서 루프백이 아닌 호스트를 대는 요청은 거절됩니다:

```bash
curl -s -H 'Host: example.com' "http://127.0.0.1:8080/v1/status?project=demo"
```

```json
{"ok":false,"error":{"code":"VALIDATION","message":"host not allowed"}}
```

토큰을 설정하면 토큰 없는 요청은 `/mcp`까지 거절됩니다:

```bash
[ -f .env ] || cp .env.example .env   # 그다음 .env 의 SILLOK_BEARER_TOKEN 에 길고 무작위한 값을 넣는다
docker compose up -d --wait
TOKEN='같은 값'
curl -s "http://127.0.0.1:8080/v1/status?project=demo"
curl -s -H "Authorization: Bearer $TOKEN" "http://127.0.0.1:8080/v1/status?project=demo"
```

```json
{"ok":false,"error":{"code":"UNAUTHORIZED","message":"bearer required"}}
{"ok":true,"data":{"documents":0,"chunks":0,"events":4,"last_ingest_at":null,"zero_hit_queries":0,"chunks_without_embedding":0}}
```

healthcheck가 토큰을 스스로 보내므로 `up --wait`은 그대로 통과합니다.
Claude Code에는 `claude mcp add`에 `--header "Authorization: Bearer <token>"`을 붙여 넘깁니다.

## 운영

### 이벤트 원장 백업

이벤트는 Git이 다시 만들어 주지 못하는 유일한 데이터라 백업 대상도 이벤트뿐입니다.
인덱스는 `sillok ingest`가 Git에서 다시 만듭니다.
백업·복원·재기동·복구 절차는 [docs/operations.md](docs/operations.md)에 있습니다.

### 다른 저장소 섬기기

두 번째 저장소를 섬기려면 **스택 전체**를 복제합니다 — 자체 DB와 나무와 포트입니다.

<details>
<summary>다른 저장소용 스택을 띄우기</summary>

커밋된 Compose 파일은 고치지 않습니다. 로컬 오버라이드로 다른 나무를 가리킵니다.

```yaml
services:
  api:
    ports: !override
      - "127.0.0.1:8090:8080"
    volumes:
      - /다른/저장소/절대경로:/workspace:ro
```

```bash
docker compose -p other-repo \
  -f /경로/sillok/docker-compose.yml \
  -f other-repo.override.yml \
  up -d --wait
docker compose -p other-repo \
  -f /경로/sillok/docker-compose.yml \
  -f other-repo.override.yml \
  exec api sillok ingest --project other-repo
```

`!override`가 무게를 지고 있습니다.
Compose는 두 번째 파일의 `ports`를 바꿔치지 않고 **이어 붙이므로**,
없으면 커밋된 `127.0.0.1:8080`이 살아남아 포트가 이미 잡혀 있습니다.
`volumes`는 마운트 경로로 합쳐지므로 그것 없이도 새 나무가 `/workspace`를 대신합니다.
같은 명령에서 `up -d --wait` 대신 `config`를 주면 합쳐진 결과를 먼저 볼 수 있습니다.

`-f`를 하나라도 명시하면 `compose.override.yml`의 자동 로드도 꺼집니다.
그 파일은 이 레시피의 일부가 아니라 머신별 예외입니다 —
체인에 넣으면 `db`를 포함한 스택 전체에 적용되고,
없는 경로를 적으면 Compose가 아예 기동을 거절합니다.

`-p`가 그 스택에 자체 네트워크와 볼륨과 DB를 줍니다.
둘을 갈라 두는 것은 라벨이 아니라 그 분리입니다.
그 스택의 ingest run이 끝나면 검색·파일·통계·MCP 입구가 그 나무에 대해 답하고,
첫 스택은 그대로 돕니다.

그 스택을 백업·복원하려면 먼저 `COMPOSE_PROJECT_NAME`과 `COMPOSE_FILE`을 내보냅니다.
그러면 운영 절차의 블록이 그 스택을 따릅니다 — [docs/operations.md](docs/operations.md)를 봅니다.

</details>

### 문제 해결

| 증상 | 원인 | 해결 |
|---|---|---|
| 빌드가 호스트 이름 해석에서 실패한다 | 런타임에는 있는 프록시·DNS가 빌드 샌드박스에는 없다 | 아래 절을 본다 |
| `up`이 포트가 이미 잡혀 있다며 실패한다 | 다른 것이 `127.0.0.1:8080`에서 듣고 있다 | 그것을 멈추거나, 위 레시피처럼 오버라이드로 Sillok을 옮긴다 |
| ingest run이 본 파일 없이 `failed`로 끝난다 | 나무에 `docs/**`·`adr/**`·루트 `README*`가 하나도 없다 | 그것이 있는 나무를 색인한다. [docs/operations.md](docs/operations.md) 참조 |
| 검색이 `"results": []`를 돌려준다 | 그 라벨을 색인한 적이 없거나 걸린 것이 없다 | 그것이 올바른 답이다. `kb_status`로 라벨을 확인한다 |
| `host not allowed`와 함께 `422` | 로컬 모드에서 루프백이 아닌 이름으로 api에 닿았다 | `127.0.0.1`·`localhost`를 쓰거나, 노출 모드라면 토큰을 둔다 |
| PowerShell에서 JSON 본문이 파싱되지 않는다 | PowerShell이 `curl.exe`로 넘기는 인용을 바꾼다 | 위의 `Invoke-Sillok` 도우미, 또는 Git Bash·WSL을 쓴다 |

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

## 개발

```bash
node scripts/evidence.mjs   # 변경 하나가 보여야 할 것을 한 명령으로 전부
```

GitHub Actions가 PR마다 같은 명령을 Ubuntu에서 돌립니다.
`main`은 그것이 통과해야 머지를 받습니다 (ADR D74).

| 명령 | 무엇을 보는가 |
|---|---|
| `node scripts/check-layout.mjs` | 문서 게이트. 코드·설정도 읽는다 — Q 게이트, `pg_trgm` 금지, 폐기 문구, 비밀 — 코드만 바꿔도 실패할 수 있다 |
| `node scripts/check-layout.test.mjs` | **그 게이트가 실제로 무는지.** 저장소를 임시로 복사해 복사본에 고장을 주입한다 |
| `node scripts/check-index-parity.mjs` | 게이트의 색인 목록과 ingest의 스캔이 집는 것이 같은지. `test` 이미지에서 돌고 DB에 아무것도 쓰지 않는다 |
| `node scripts/smoke.mjs` | 살아 있는 `8080`에 대고 도는 10단계 스모크 |
| `uv run pytest -q` | 호스트 테스트. DB 검사는 skip된다 |
| `docker compose --profile test run --rm test` | DB 검사까지 전부. `5432`는 닫힌 채로 돈다 |

호스트에서 `skip 0`이 보이면 포트 오버라이드가 켜졌다는 뜻입니다.
더 나은 결과가 아니라 신호입니다.
커밋된 Compose는 `5432`를 게시하지 않습니다.
호스트에서 DB에 닿아야 하면 `compose.override.example.yml`을 복사합니다.
한 변경이 나가는 절차와 무엇이 증거인지는 [AGENTS.md](AGENTS.md)에 있습니다.

## 코드 배치

| 경로 | 역할 |
|---|---|
| `docker-compose.yml` · `Dockerfile` | `db` + `api`. `test` 서비스는 Compose 프로필 뒤에 있다 |
| `migrations/` | 버전 붙인 raw SQL. 서버가 bind하기 전에 적용된다 |
| `src/sillok/service.py` | DB를 만지는 유일한 문. 검증은 DDL 제약이 아니라 여기 있다 |
| `src/sillok/api.py` | HTTP 어댑터 — 공통 봉투, 루프백 Host 게이트, Bearer 게이트. SQL을 갖지 않는다 |
| `src/sillok/mcp_server.py` | MCP 도구 여덟과 그 전송. 각 도구가 Service를 인프로세스로 부른다 |
| `src/sillok/ingest.py` | `sillok ingest` 뒤의 걸음·해시·청크 분할 |
| `src/sillok/cli.py` | `sillok migrate` · `sillok serve` · `sillok ingest` · `sillok mcp` |
| `scripts/` | 문서 게이트, 그 게이트의 고장 주입, 증거 수집기, 색인 목록 대조, 10단계 스모크와 그 고장 주입 |
| `.github/workflows/evidence.yml` | CI. 증거 수집기 하나만 돈다 |
| `.github/assets/` | 이 페이지의 그림 |
| `tests/` | pytest |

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
| [docs/open-questions.md](docs/open-questions.md) | 명세 공백 — 열린 질문, 그리고 닫힌 질문마다 그것을 닫은 결정 |
| [AGENTS.md](AGENTS.md) | 한 변경이 나가는 절차와 무엇이 증거인가 |

**여기서는 문서가 코드를 이깁니다.** 동작이 계약과 어긋나면 코드가 틀린 것입니다.

## 진행 상태

| 영역 | 상태 |
|---|---|
| Compose · 마이그레이션 · FastAPI 골격 | 된다 |
| `POST /v1/events` · `GET /v1/stats/events` · `GET /v1/status` | 된다 |
| 검색 — `POST /v1/search/docs`와 `/v1/search/events` | 된다. 키가 없으면 벡터 검색이 비는데 그것이 설계상 정상이다 |
| `get_event` · `get_file` · `save_doc` | 된다. `get_file`은 색인된 행만 열고 4000자 창으로 답하며, `save_doc`은 제안만 돌려주고 Git을 건드리지 않는다 |
| 색인 — `sillok ingest`와 `POST /v1/ingest` | 된다. 임베딩은 키가 있어야 하고, 없으면 벡터가 NULL로 남는다 |
| MCP 도구 | 된다. `POST /mcp`와 stdio(`sillok mcp`)로 여덟 개. 각 도구는 HTTP 얼굴과 같은 봉투로 답한다 |
| 검색 로그 — `kb_query_logs` | 된다. 검색 도구 둘이 질의마다 한 행을 남기고, `kb_status`가 0건 질의를 그 표에서 센다 |

> 진행 상태의 정본은 [docs/plan.md](docs/plan.md) §7·§9입니다.

**스텁은 만들지 않습니다.**
뜨기만 하는 라우트를 완료 조건 자리에 올려 두면 진척처럼 보입니다.

열린 설계 질문이 있을 때는 [docs/open-questions.md](docs/open-questions.md)에 적습니다.
**답이 없는 질문이 막는 단계는 실제로 막힙니다** — 관례가 아니라 검사가 강제합니다.

## 라이선스

[Apache-2.0](LICENSE).

공개돼 있지만 **개인 도구**입니다.
기여 절차도, 이슈 템플릿도, 하위호환 약속도 없습니다.
