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
- [빠른 시작](#빠른-시작) — 플러그인, 또는 Docker 스택의 설치·확인·색인·정지
- [AI 에이전트 연결](#ai-에이전트-연결) — Claude Code, stdio 클라이언트, 저장 위치 스킬
- [사용법](#사용법) — 호출 셋과 도구마다의 약속
- [동작 방식](#동작-방식) — 구조, 배포, 요청 경로, 색인, 검색, 데이터 모델
- [API 레퍼런스](#api-레퍼런스) — 라우트, 봉투, 에러 코드, 응답 한도
- [설정](#설정) — 환경변수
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
| **모델을 부르지 않는다** | 검색은 키워드만이다. 임베딩 제공자에게 아무것도 보내지 않는다 (D86). Sillok은 문서와 이벤트를 사용자의 Postgres에만 저장한다 |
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

| 길 | 이럴 때 | 데이터가 있는 곳 |
|---|---|---|
| [Claude Code 플러그인](#claude-code-플러그인) | 여러 저장소를 열거나 PC 여럿에서 일한다 | 모든 PC가 닿는 Postgres 하나. 한 번만 준비한다 |
| Docker 스택 — [준비물](#준비물)부터 | PC 한 대에서 전부 로컬로 쓴다 | 그 PC의 컨테이너 |

### Claude Code 플러그인

명령 하나로 도구 여덟과 저장 위치 스킬이 여는 저장소마다 들어옵니다 (D97).
PC마다 [uv](https://docs.astral.sh/uv/)와 Git이 있어야 합니다. 파이썬은 uv가 받습니다.
Windows x64, Apple Silicon Mac, Linux(x64·arm64, glibc)에서 돕니다.
Intel Mac과 Windows ARM64는 미리 빌드된 파일이 없는 의존성이 있어 지원하지 않습니다 (D107).
그 PC에서는 Docker 스택을 씁니다. 그 원장은 그 PC에만 있고 다른 PC와 나누지 않습니다.
DB는 플러그인에 들어 있지 않습니다 —
[docs/operations.md](docs/operations.md#공유-db-를-처음-세울-때)의 절차로 한 번만 세우면
플러그인을 쓰는 모든 PC가 같이 씁니다.

**1. PC에 DB 주소를 넣습니다.** Service 역할의 DSN을
사용자 환경변수 `SILLOK_DATABASE_URL`에 둡니다.
Windows PowerShell에서는 아래 줄이 값을 물어보므로 셸 기록에 남지 않습니다.

```powershell
[Environment]::SetEnvironmentVariable('SILLOK_DATABASE_URL', (Read-Host 'DSN'), 'User')
```

macOS와 Linux에서는 셸의 시작 파일에 `export SILLOK_DATABASE_URL='…'`을 적습니다.
그다음 터미널을 새로 엽니다.

**2. 설치합니다.**

```bash
claude plugin install sillok --marketplace xzawed/Sillok
```

**3. 확인합니다.** 저장소에서 Claude Code를 띄우고 `/mcp`를 실행하면 `sillok`이 연결돼 있습니다.
처음 뜰 때는 의존성을 설치하느라 그다음보다 오래 걸립니다.

> [!IMPORTANT]
> 플러그인은 **신뢰하고 여는 모든 Git 저장소**에서 돕니다. 세션이 뜨면
> 그 저장소의 `docs/**`·`adr/**`·루트 `README*`가 DB에 색인됩니다.
> 문서가 거기로 가면 안 되는 저장소는 Claude Code로 열기 **전에** 끄십시오 —
> 그 저장소의 폴더에서 돌립니다:
>
> ```bash
> claude plugin disable sillok@sillok --scope local
> ```
>
> **하위 폴더에는 듣지 않을 수 있습니다.** Windows에서는 바로 그 폴더에서 연 세션에만 듣고,
> 하위 폴더에서 연 세션에는 듣지 않습니다. 다른 worktree에는 듣지 않을 때가 있습니다.
> Linux에서는 대개 저장소 전체에 듣지만 늘 그렇지는 않습니다.
> 그러니 세션이 도는 폴더마다 `claude plugin list`를 돌리십시오. Claude Code를 여는 폴더,
> `/cd`로 옮겨 갈 폴더, `git worktree list`가 보여 주는 worktree 전부입니다
> (`claude --worktree`가 만든 것도 듭니다).
> `sillok@sillok`이 `enabled`이면 거기서도 위의 명령을 돌립니다.
> 이 설정은 커밋되지 않습니다. PC마다, 클론마다 다시 돌립니다.
>
> 색인할 저장소보다 빼야 할 저장소가 더 많으면 대신 PC마다 한 번 `--scope user`로 돌리고,
> Sillok을 쓸 저장소에서만 `claude plugin enable sillok@sillok --scope local`을 돌리십시오.
> 그 폴더들도 `claude plugin list`로 확인합니다.
> 커밋된 `.claude/settings.json`으로 플러그인을 켜 둔 저장소는 그래도 켜져 있습니다.
> 거기서는 위의 `--scope local` 명령으로 끕니다.
>
> 서버는 에이전트에게 **먼저 찾아보라고** 안내합니다. 오류를 고치기 전, 방식을 정하거나 바꾸기 전,
> 따를 규칙이 어느 문서에 있는지 모를 때입니다 (D110). 던진 질의는 같은 DB에 기록됩니다.
>
> 서버는 에이전트에게 **시키지 않아도 사건을 남기라고**도 안내합니다. 장애를 고쳤을 때,
> 결정을 하거나 뒤집었을 때, 시도가 실패한 까닭을 알았을 때입니다 (D109).
> 사건은 같은 DB로 가고, 지우는 도구는 없습니다.
> 검색만 쓰고 사건은 남기지 않으려면 그 저장소의 `.claude/settings.json`에서 도구 하나를 막으십시오.
> 이 규칙은 그 폴더에서 연 세션에만 듣고, 하위 폴더에서 연 세션에는 듣지 않습니다.
> `~/.claude/settings.json`에 두면 그 PC의 모든 저장소에 듣습니다:
>
> ```json
> { "permissions": { "deny": ["mcp__plugin_sillok_sillok__save_event"] } }
> ```

Claude Code는 제3자 플러그인을 스스로 올리지 않습니다.
`/plugin`의 Marketplaces 탭에서 `sillok`의 자동 업데이트를 켜거나, PC마다 아래를 돌리십시오 —
더 새 Sillok이 색인 규칙을 바꾸면 옛 Sillok은 색인을 멈춥니다.
마이그레이션이 든 판은 주인이 먼저 적용합니다. 그 전에 올린 PC는 연결되지 않습니다
([절차](docs/operations.md#공유-db-를-올릴-때-service-전용-pc)).

```bash
claude plugin update sillok@sillok
```

Grok CLI도 같은 매니페스트를 읽습니다: `grok plugin install xzawed/Sillok`.

이 절의 나머지는 Docker 스택입니다.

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
{"ok":true,"data":{"documents":0,"chunks":0,"events":0,"last_ingest_at":null,"last_run":null,"index_origin":null,"zero_hit_queries":0,"zero_hit_window_days":30,"software":{"version":"0.0.1","rules_version":5,"schema_version":10}}}
```

게시되는 포트는 `8080` 하나입니다.
Postgres는 Compose 내부 네트워크에 남으므로 그 바깥에서는 DB에 닿지 않습니다.

### 3. 문서 색인

```bash
docker compose exec api sillok ingest --project sillok
```

요약 한 줄을 찍습니다 — run id, 상태(`ok`·`partial`·`failed`),
본·바뀐·지운·싣지 못한 파일 수입니다.
`partial`은 싣지 못한 문서가 있고 나머지는 색인됐다는 뜻입니다.
싣지 못한 문서는 사유와 함께 한 줄씩 찍습니다.
그 문서는 검색에서 빠지거나, 전에 색인된 옛 내용이 남습니다.
run이 `ok`이면 종료 코드 `0`, 아니면 `1`로 끝납니다.
커밋이 마지막으로 색인한 커밋의 조상(더 옛 커밋)이거나, 그 마지막 커밋을 이 저장소가 모르거나,
기록이 갈라졌거나, 그 라벨의 색인이 다른 저장소나 포크의 것이거나,
색인 규칙의 판(`RULES_VERSION`)이 더 높은 Sillok이 이미 색인을 썼으면
run을 시작하지 않습니다.
그때는 사유를 stderr 한 줄에 쓰고 `0`으로 끝납니다.
마지막 커밋을 모르는 것은 대개 다른 PC가 더 새 커밋을 색인한 것입니다.
그때는 `git fetch`(얕은 클론이면 `git fetch --unshallow`) 뒤에 다시 돌립니다.
그래도 같으면 라벨이 겹친 다른 저장소이거나 기록을 다시 쓴 것입니다.
라벨이 겹쳤으면 한쪽에 `SILLOK_PROJECT`를 따로 주고, 그 라벨을 그 저장소의 `CLAUDE.md`에도 적습니다 —
찾거나 사건을 남길 때의 `project`는 에이전트가 직접 적습니다 (D109 · D110).
다른 저장소가 마지막으로 색인했어도 멈춥니다. 내 저장소가 옮겨 간 것이면
모든 PC의 `origin`을 새 주소로 고치고, 받아 온 뒤 `--force`를 한 번 씁니다.
`--force`는 가드를 건너뜁니다 — 받아 온 뒤, 이사와 의도한 기록 재작성에만 씁니다.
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
어느 입구든 에이전트에게 언제 먼저 찾고 어떤 사건을 시키지 않아도 남길지 안내합니다 —
[Claude Code 플러그인](#claude-code-플러그인)의 안내 상자에 있습니다 (D109 · D110).
HTTP 위의 도구 호출에는 세션이 필요 없습니다. HTTP 얼굴과 같은 봉투를 텍스트로 실어 돌려줍니다 —
결과는 [docs/service-and-mcp.md](docs/service-and-mcp.md)가 설명합니다.
손으로 부를 때는 헤더 둘을 보냅니다 —
`Content-Type: application/json`, `Accept: application/json, text/event-stream`.

### Claude Code

```bash
claude mcp add --transport http sillok http://127.0.0.1:8080/mcp
```

Docker 스택의 명령입니다. [플러그인](#claude-code-플러그인)은 자기 서버를 스스로 등록합니다.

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

### 저장 위치를 에이전트에게 가르치기

[docs/skills/sillok-storage/SKILL.md](docs/skills/sillok-storage/SKILL.md)는 결정 트리입니다 —
어떤 글이 문서가 되고 어떤 글이 이벤트가 되는지, 저장 위치를 정합니다.
플러그인에는 이 폴더가 들어 있습니다.
플러그인 없이 쓰면 에이전트가 일하는 프로젝트로 폴더째 복사하고,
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

에이전트 지시문에 넣을 만한 줄입니다. 계약에 적힌 그대로입니다:

```text
근거가 빈 배열이면 “Sillok에 없음”이라고 하고 추측하지 말 것.
다만 문서 검색이 비었으면 kb_status 의 last_run 을 먼저 본다 —
null 이면 색인한 적이 없는 것이고, running 이면 잠시 뒤에 다시 찾고, partial · failed 이면 “없음” 대신 색인이 온전하지 않다고 말한다.
행이 있으면 발췌가(이벤트는 get_event 로 본문이) 질의에 맞는지 본다 — 질의의 일부만 맞힌 행일 수 있다.
status: current 문서만 현재 규칙으로 쓴다.
통계 숫자는 event_stats만 믿는다.
```

## 사용법

아래 예제는 HTTP입니다. 에이전트는 같은 기능을 MCP로 부릅니다.
여기의 이벤트는 라벨 `demo`를, 색인은 `sillok`을 씁니다 — 둘 다 원장의 라벨이지
디렉터리가 아니고, 같을 필요도 없습니다.
긴 응답은 읽기 좋게 펼쳐 적었습니다 — 서비스는 압축된 JSON을 보냅니다.
값은 서비스가 보낸 그대로이고, 고친 자리에는 그렇다고 적었습니다.
요청과 응답의 필드 전부, 그리고 JSON 예시는 따로 있습니다 —
[docs/service-and-mcp.md](docs/service-and-mcp.md)를 보십시오.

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

여섯이 다 있으면 저장하고 그 id를 돌려줍니다.
빈 DB에서 id는 1부터 시작해 하나씩 늘어납니다.

```bash
curl -s -X POST http://127.0.0.1:8080/v1/events \
  -H 'Content-Type: application/json' \
  -d '{"project":"demo","kind":"failure","title":"pool exhausted after deploy",
       "summary":"connection pool ran out","occurred_at":"2026-08-31T09:00:00Z",
       "result":"failure","module":"auth","root_cause":"pool exhausted"}'
```

```json
{"ok":true,"data":{"id":1}}
```

성공이든 실패든 **앱이 보내는 `/v1` 본문은 언제나 같은 봉투**입니다.
프레임워크 기본 응답이 새어 나오지 않습니다.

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
        "heading_path": "Sillok 운영 절차 > 무엇을 백업하는가",
        "excerpt": "Sillok 운영 절차 > 무엇을 백업하는가 | 대상 | 백업 | 이유 |\n|---|---|---|\n| `kb_events` | **한다** | …",
        "commit_sha": "9b7e80bbae2a2cd93a473dfab4e4a94dbaf08fd4",
        "status": "current",
        "score": 0.016393
      }
    ]
  }
}
```

검색은 키워드로만 순위를 매깁니다.
`score`는 유사도가 아니며 이 응답 안에서만 비교됩니다.
`excerpt`는 페이지 폭 때문에 여기서 줄인 것이고 `…`도 서비스가 아니라 이 페이지가 붙였습니다.
키워드 인덱스가 보는 텍스트에서 잘라 내는데, 그 텍스트는 heading 경로로 시작합니다.
서비스는 800자에서 자릅니다. `commit_sha`는 그 행을 읽은 커밋입니다 (D88).

### 도구마다의 약속

- **`save_event`** — 필수 필드 여섯이 다 있거나, 아니면 `VALIDATION`으로 거절합니다.
  반쯤 채운 행은 저장하지 않습니다. 멱등이 아니라서 재시도하면 행이 하나 더 생깁니다.
  앞의 기록이 틀렸으면 고치는 대신 새 사건의 `supersedes`에 그 id를 적습니다.
  그러면 검색이 앞의 사건에 `superseded_by`를 붙여 지금 따를 사건을 가리킵니다 (D113).
- **`event_stats`** — 필터와 `COUNT` / `AVG`만 쓰고 벡터는 쓰지 않습니다.
  `repeat_causes`에는 한 모듈 안에서 두 번 이상 나온 `root_cause`만 들어갑니다.
  적은 글이 달라도 `repeats`로 이은 사건은 한 원인으로 셉니다 (D113).
  잇지 않은 원인이 두 모듈에 한 번씩 있으면 반복이 아닙니다.
  해결되지 않은 이벤트는 평균에서 빠집니다 — 전부 미해결인 구간은 `0`이 아니라 `null`입니다.
  `by_*`는 JSON 객체라 키 순서는 보장하지 않습니다.
- **`search_events`** — 필터: `project`, `kind`, `module`, `[since, until)` 구간.
  필터 안의 행만 돌려주고, `query`가 없으면 최신순입니다.
  동점은 `occurred_at`이 늦은 쪽, 다음은 id가 큰 쪽입니다. `summary`는 800자에서 자릅니다.
- **`get_event`** — 행 하나를 통째로 돌려줍니다. `project`는 필수이고,
  없는 id와 다른 project의 id는 똑같이 `NOT_FOUND`입니다.
- **`search_docs`** — `query`가 필수입니다. `score`는 한 응답 안에서만 비교됩니다.
  한 문서에서는 두 행까지만 나옵니다.
- **`get_file`** — 색인된 경로 하나의 4000자 창을 파일의 원래 바이트 그대로 돌려줍니다.
  `offset`·`next_offset`·`total_bytes`는 바이트를 셉니다.
  이어 읽으려면 `next_offset`을 `offset=`에 넘깁니다.
  색인된 경로만 열립니다 — 인덱스가 곧 허용 목록입니다.
- **`save_doc`** — 색인된 문서의 새 본문 **전체**를 받아 diff로 답합니다.
  Git에는 절대 쓰지 않습니다. `base_hash`를 주면, 그사이 바뀐 문서는 `CONFLICT`로 거절합니다.
- **`kb_status`** — 라벨 하나의 스냅숏입니다.
  한 번도 본 적 없는 라벨은 `NOT_FOUND`가 아니라 0을 보입니다.
  `last_run`은 가장 최근 색인 run입니다.
  상태와, 싣지 못한 문서를 사유와 함께 보입니다.
  `index_origin`은 실패하지 않은 마지막 색인의 저장소입니다. 예: `github.com/you/app`.
  그 색인이 원격 주소를 적지 않았으면 `null`입니다.
  소유자와 이름이 내 것과 다르면 다른 저장소가 같은 라벨을 쓰거나,
  내 저장소가 옮겨 간 것입니다.
  `zero_hit_queries`는 0행을 돌려준 검색의 수입니다.
  최근 `zero_hit_window_days`일 동안만 셉니다.
  그보다 오래된 행은 원장에 남지만 세지 않으므로 이 수는 줄 수 있습니다.
  `software`는 답한 Sillok의 판입니다.
  PC마다 다르면 `rules_version`이나 `schema_version`이 낮은 쪽을 올립니다.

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
  db[("PostgreSQL 16<br/>kb_documents · kb_chunks<br/>kb_events · kb_ingest_runs<br/>kb_query_logs")]
  tree[/"Git 작업 나무<br/>/workspace에 읽기 전용"/]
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
```

- **DB에 질의하는 코드는 Service뿐입니다.**
  옆의 마이그레이션 러너는 스키마만 만듭니다.
  사람용 UI는 HTTP API를 거치고, MCP 도구와 CLI는 같은 함수를 인프로세스로 부릅니다.
  금지되는 것은 어디서든 **두 번째 SQL 계층**이 생기는 것입니다.
- **계약 하나, 얼굴 셋.** 같은 인자면 HTTP, HTTP 위의 MCP, stdio 위의 MCP가 같은 봉투를 돌려줍니다.

### 배포와 요청

Compose는 내부 네트워크에 컨테이너 둘을 띄웁니다: `db`와 `api`.
api는 uid 10001, 읽기 전용 루트, 모든 capability를 뗀 채로 돌고,
작업 트리를 `/workspace`에 읽기 전용으로 마운트합니다.
커밋된 Compose 파일은 `5432`를 절대 게시하지 않습니다 — 게시하는 포트는 `127.0.0.1:8080` 하나입니다.
`serve`는 bind 하기 전에 마이그레이션을 전부 다시 돌립니다 — 하나하나가 멱등이라
새 볼륨도 스키마를 갖춘 채로 뜹니다.

HTTP 경로는 `/mcp`까지 전부 본문 상한을 지나고,
다음에 `Host`/`Origin` 게이트나 bearer 게이트를 지나서야 Service에 닿습니다.
stdio는 게이트를 건너뜁니다 — 부모 프로세스의 파이프라서 토큰이 없습니다.

### 색인

`sillok ingest`는 세 경로를 걷습니다 — `docs/**`, `adr/**`, 루트의 `README*`.
건너뛰는 것은 보고합니다: 마크다운이 아닌 파일, 심볼릭 링크, 정규 파일이 아닌 것.
`.md` 파일은 BOM과 줄 끝을 정규화한 뒤 해시합니다.
본문이나 유도 규칙이 바뀌면 그 경로의 청크를 지우고 제목에서 다시 나눕니다.
`tsv`는 Postgres가 만듭니다.
전체 스캔이 곧 삭제 판정입니다: 걸음에 더는 보이지 않는 것은 인덱스에서 지웁니다.

청크는 임베딩하지 않습니다 — `embedding` 컬럼은 쓰지 않은 채 스키마에 남습니다 (D86).
같은 라벨의 ingest가 도는 중에 하나 더 오면 거절합니다 —
HTTP에서는 `CONFLICT`, CLI에서는 종료 코드 `1`입니다.
HTTP 얼굴 `POST /v1/ingest`는 같은 함수를 부릅니다. MCP에는 노출하지 않습니다.

### 검색 순위

`search_docs`에는 질의가 필수입니다. `project`·`module`·`doc_type`·`status`로 거른 뒤
키워드 팔(`tsv`, `simple` 구성) 하나로 순위를 매기고, `score`는 그 위의 RRF(`k = 60`)입니다.
한 문서에서는 두 행까지만 나옵니다 — 기본 8행, 최대 12행입니다.
지난 일을 적은 문서는 비슷하게 맞은 지금의 문서 뒤에 나옵니다 (D111).
`history`·`plans`·`releases`·`reports` 폴더의 문서와 `status`가 `stale`·`superseded`인 문서입니다.

질의의 낱말을 모두 요구하지 않습니다.
낱말 끝의 한글 조사·어미를 떼고 낱말 머리로 맞춘 뒤,
드문 낱말일수록 무겁게 쳐서 질의 무게의 40% 이상을 맞힌 행만 돌려줍니다 (D96 · D112).
서로 다른 낱말을 셋 이상 맞힌 행은 30%면 됩니다.
한글이 없는 질의에서는 `the`·`does` 같은 기능어를 뺍니다.
묻는 말로 물어도 찾지만 낱말 몇 개로 묻는 편이 더 잘 찾고, 색인에 없는 주제는 대개 빈 결과입니다.
빈 결과가 나오면 핵심 낱말 하나로 다시 찾아 보세요.
겹치지 않는 낱말이 16개를 넘는 질의는 `VALIDATION` 으로 거절합니다 —
하이픈으로 이은 낱말은 전체와 조각을 따로 셉니다.

`search_events`는 필터(`project`, `kind`, `module`, `since`, `until`) 안의 행만 돌려줍니다.
`title`·`summary`·`root_cause`·`resolution`에 거는 키워드는 그 안에서 더 좁힙니다.
키워드는 문서와 같은 규칙입니다.
다만 `"구문"`·`OR`·`-낱말`을 쓴 질의는 그 연산자대로 찾습니다.

식별자·에러 코드·날짜·건수는 필터와 SQL로 풉니다.
문서도 이벤트도 임베딩하지 않습니다 (D86).

### 데이터 모델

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
| `search_events` | `POST /v1/search/events` | 사건 검색 — 필터 안에서 키워드로 |
| `get_event` | `GET /v1/events/{id}?project=` | 이벤트 하나를 id로 |
| `get_file` | `GET /v1/files?project=&path=&offset=` | 색인된 파일의 창 하나 |
| `save_event` | `POST /v1/events` | 사건을 원장에 남김. 빠진 필드가 있으면 거절 |
| `save_doc` | `POST /v1/docs/proposals` | 문서 본문 제안과 그 diff. Git에 쓰지 않음 |
| `event_stats` | `GET /v1/stats/events?project=&module=&since=` | SQL 집계 — 모듈별 반복 포함 |
| `kb_status` | `GET /v1/status?project=` | project 라벨 하나의 현황 |
| — | `POST /v1/ingest` | `sillok ingest`의 HTTP 얼굴. MCP 도구가 아니다 |

이름은 바뀌지 않습니다 ([docs/plan.md](docs/plan.md) §5).
이름과 요청·응답의 필드 전부는 [docs/service-and-mcp.md](docs/service-and-mcp.md)가 소유합니다.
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
| `BUSY` | 503 | 요청의 DB 연결 자리가 다 찼다. 기다리지 않고 바로 거절한다. 문구는 고정 문자열 `server busy` |
| `UNAVAILABLE` | 503 | DB에 붙지 못했거나, 붙은 연결이 끊겼거나 시한을 넘겼다. 어느 쪽인지는 문구가 말한다 — `database unreachable; nothing was written` 또는 `database connection lost; a write may or may not have been saved` |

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
| `SILLOK_MIGRATION_DATABASE_URL` | 빈 값 | 마이그레이션 러너의 DSN — 표의 주인. 빈 값이면 러너도 `DATABASE_URL` 로 돈다. 값을 두면 `DATABASE_URL` 은 Service 의 역할이고 꼭 있어야 한다 — 기본값을 쓰지 않는다 (D80 · D97) |
| `SILLOK_HOST` | `127.0.0.1` | bind 호스트. Compose의 api는 `0.0.0.0`으로 덮는다 |
| `SILLOK_PORT` | `8080` | bind 포트 |
| `SILLOK_WORKSPACE` | `.` | workspace 루트. 한 인스턴스는 한 workspace를 섬긴다. git 최상위로 올려 쓰고, 문서는 작업 트리가 아니라 기본값 브랜치의 커밋에서 읽는다 (D88) |
| `SILLOK_PROJECT` | 빈 값 | 이 인스턴스의 라벨. 빈 값이면 `origin` 이름이다. 어느 쪽이든 소문자로 접는다. `get_file`·`save_doc`·ingest는 이 라벨만 연다 (D89 · D90 · D108) |
| `SILLOK_AUTO_INGEST` | 빈 값 | `0`이면 `sillok mcp`가 뜰 때 뒤에서 하는 일을 끈다 — `origin`을 가져오고 기본값 브랜치의 커밋을 색인한다. 도구는 곧바로 답하고 결과는 stderr 한 줄이다 (D90). 저장소 설정에 Sillok이 모르는 키가 있으면 가져오지 않는다 (D99). 원격의 기본값 브랜치가 바뀌었으면 이 클론의 `origin/HEAD`도 그리로 옮긴다 (D103) |
| `SILLOK_BEARER_TOKEN` | 빈 값 | 빈 값이면 로컬 무인증 모드. 값을 두면 `Authorization: Bearer`를 요구한다 |

> 정본은 ADR [D16](adr/0001-v1-stack-decisions.md)입니다 — 값이 다르면 ADR이 이깁니다.

Compose에서 `.env`가 바꾸는 것은 `SILLOK_BEARER_TOKEN`·`POSTGRES_*`뿐이고,
나머지 다섯은 `docker-compose.yml`이 직접 정합니다.
비밀은 환경변수로만 옵니다 — [.env.example](.env.example)을 보십시오.
플러그인은 `SILLOK_DATABASE_URL`을 자기 서버의 `DATABASE_URL`로 넘깁니다.
그래서 작업 중인 프로젝트의 `DATABASE_URL`은 쓰이지 않습니다.
Sillok 자신은 그 이름을 읽지 않습니다 (D97).

## 보안

| 층 | 통제 |
|---|---|
| 네트워크 | Compose는 `127.0.0.1:8080`만 게시하고 Postgres는 내부 네트워크에 둔다. 플러그인은 아무것도 게시하지 않고 사용자의 Postgres로 나가 붙는다. Supabase 호스트는 동봉한 루트 인증서로 검증한다 (D95) |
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
{"ok":true,"data":{"documents":0,"chunks":0,"events":1,"last_ingest_at":null,"last_run":null,"index_origin":null,"zero_hit_queries":0,"zero_hit_window_days":30,"software":{"version":"0.0.1","rules_version":5,"schema_version":10}}}
```

healthcheck가 토큰을 스스로 보내므로 `up --wait`은 그대로 통과합니다.
Claude Code에는 `claude mcp add`에 `--header "Authorization: Bearer <token>"`을 붙여 넘깁니다.

## 운영

### 이벤트 원장 백업

이벤트는 Git이 다시 만들어 주지 못하는 유일한 데이터라 백업 대상도 이벤트뿐입니다.
인덱스는 `sillok ingest`가 Git에서 다시 만듭니다.
백업·복원·재기동·복구 절차는 [docs/operations.md](docs/operations.md)에 있습니다.

### 다른 저장소 섬기기

모든 PC를 순서 가드가 있는 같은 판의 Sillok으로 올리면,
두 번째 저장소나 두 번째 PC는 같은 DB를 같이 써도 됩니다.
저장소마다 자기 라벨로 색인하고, 색인은 커밋 순서로만 앞으로 갑니다.
저장소를 완전히 떼어 두려면 **스택 전체**를 복제합니다 — 자체 DB와 나무와 포트입니다.
그 절차와 백업은 [docs/operations.md](docs/operations.md#다른-저장소를-섬기는-스택)에 있습니다.

### 문제 해결

| 증상 | 원인 | 해결 |
|---|---|---|
| 빌드가 호스트 이름 해석에서 실패한다 | 런타임에는 있는 프록시·DNS가 빌드 샌드박스에는 없다 | 아래 절을 본다 |
| `up`이 포트가 이미 잡혀 있다며 실패한다 | 다른 것이 `127.0.0.1:8080`에서 듣고 있다 | 그것을 멈추거나, `ports`에 `!override`를 단 로컬 오버라이드로 Sillok을 옮긴다 — 예는 [docs/operations.md](docs/operations.md#다른-저장소를-섬기는-스택) |
| ingest run이 본 파일 없이 `failed`로 끝난다 | 나무에 `docs/**`·`adr/**`·루트 `README*`가 하나도 없다 | 그것이 있는 나무를 색인한다. [docs/operations.md](docs/operations.md) 참조 |
| 검색이 `"results": []`를 돌려준다 | 그 라벨을 색인한 적이 없거나, 마지막 run이 문서를 빠뜨렸거나, 질의를 충분히 맞힌 행이 없다 | `kb_status`로 라벨과 `last_run`을 확인하고 핵심 낱말 하나로 다시 찾는다. 그래도 비면 그것이 올바른 답이다 |
| `host not allowed`와 함께 `422` | 로컬 모드에서 루프백이 아닌 이름으로 api에 닿았다 | `127.0.0.1`·`localhost`를 쓰거나, 노출 모드라면 토큰을 둔다 |
| Claude Code에 `sillok`이 연결 실패로 나온다 | Claude Code를 띄운 터미널에 `SILLOK_DATABASE_URL`이 없거나, 올린 판의 마이그레이션을 주인이 아직 적용하지 않았다 | 변수를 넣은 뒤 터미널을 새로 열거나 [마이그레이션을 적용한다](docs/operations.md#공유-db-를-올릴-때-service-전용-pc). 까닭은 Claude Code의 MCP 로그의 `Server stderr` 줄에 있다 — Windows에서는 `%LOCALAPPDATA%\claude-cli-nodejs\Cache` 아래의 `mcp-logs-plugin-sillok-sillok` |
| `sillok` 도구가 전부 `UNAVAILABLE`로 답한다 | 세션을 시작할 때부터 DB에 닿지 못했다 — 망이 없거나, DB가 꺼졌거나, 암호가 틀렸다 | 망이나 DB를 되살리고 다시 부른다. 세션을 새로 열 필요는 없다. 암호가 틀렸으면 변수를 고치고 터미널을 새로 연다 |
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
| `node scripts/check-layout.mjs` | 문서 게이트. 코드·설정도 읽어 코드만 바꿔도 실패할 수 있다 — 전체 목록은 [게이트가 검사하는 것](docs/conventions.md#문서-게이트가-검사하는-것) |
| `node scripts/check-layout.test.mjs` | **그 게이트가 실제로 무는지.** 저장소를 임시로 복사해 복사본에 고장을 주입한다 |
| `node scripts/check-index-parity.mjs` | 게이트의 색인 목록과 ingest의 스캔이 체크아웃한 `HEAD` 커밋에서 집는 것이 같은지. 도커 없이 호스트의 uv로 돌고 DB에 아무것도 쓰지 않는다 |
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
| `.claude-plugin/` | Claude Code 플러그인. 마켓플레이스 항목 · 서버 명령 · 스킬 폴더 |
| `migrations/` | 버전 붙인 raw SQL. 서버가 bind하기 전에 적용된다 |
| `src/sillok/service.py` | DB를 만지는 유일한 문. 검증은 DDL 제약이 아니라 여기 있다 |
| `src/sillok/api.py` | HTTP 어댑터 — 공통 봉투, 루프백 Host 게이트, Bearer 게이트. SQL을 갖지 않는다 |
| `src/sillok/mcp_server.py` | MCP 도구 여덟과 그 전송. 각 도구가 Service를 인프로세스로 부른다 |
| `src/sillok/ingest.py` | `sillok ingest` 뒤의 걸음·해시·청크 분할 |
| `src/sillok/cli.py` | `sillok migrate` · `sillok serve` · `sillok ingest` · `sillok mcp` |
| `scripts/` | 문서 게이트, 그 게이트의 고장 주입, 증거 수집기, 색인 목록 대조, 10단계 스모크와 그 고장 주입 |
| `.github/workflows/evidence.yml` | CI. 증거 수집기 하나만 돈다 |
| `.github/workflows/native.yml` | CI. Docker 없이 Windows · macOS · Linux 에서 Postgres 17 로 pytest 전체와 네이티브 스모크를 돈다 (D91) |
| `scripts/native_smoke.py` | 네이티브 스모크. 임시 저장소 → `sillok ingest` → `sillok mcp` stdio 도구와 자동 색인 한 줄, 그다음 플러그인 매니페스트로 같은 것을 한 번 더 |
| `.github/assets/` | 이 페이지의 그림 |
| `tests/` | pytest |

## 문서

설계 문서는 한국어로 씁니다.

각 문서가 무엇을 정본으로 소유하는지는 [문서 지도](docs/conventions.md#문서-지도)가 정합니다.
이 표는 무엇을 위한 문서인지만 적습니다.

| 문서 | 무엇을 위한 문서인가 |
|---|---|
| [docs/plan.md](docs/plan.md) | 구현 계약. 여기서 시작한다 |
| [adr/0001-v1-stack-decisions.md](adr/0001-v1-stack-decisions.md) | 확정 결정 |
| [docs/conventions.md](docs/conventions.md) | 문서를 관리하는 규약 |
| [docs/spec.md](docs/spec.md) · [docs/data-model.md](docs/data-model.md) · [docs/service-and-mcp.md](docs/service-and-mcp.md) | 문제 정의 · 스키마 · API와 MCP 계약 |
| [docs/skills/sillok-storage/SKILL.md](docs/skills/sillok-storage/SKILL.md) | 쓸 것을 어디에 둘지 가른다 — 문서인가 이벤트인가 |
| [docs/operations.md](docs/operations.md) | 스택 운영 절차 |
| [docs/open-questions.md](docs/open-questions.md) | 명세 공백 |
| [AGENTS.md](AGENTS.md) | 한 변경이 나가는 절차 |

**여기서는 문서가 코드를 이깁니다.** 동작이 계약과 어긋나면 코드가 틀린 것입니다.

## 진행 상태

| 영역 | 상태 |
|---|---|
| Compose · 마이그레이션 · FastAPI 골격 | 된다 |
| `POST /v1/events` · `GET /v1/stats/events` · `GET /v1/status` | 된다 |
| 검색 — `POST /v1/search/docs`와 `/v1/search/events` | 된다. 키워드만이다 (D86) |
| `get_event` · `get_file` · `save_doc` | 된다. `get_file`은 색인된 행만 열고 4000자 창으로 답하며, `save_doc`은 제안만 돌려주고 Git을 건드리지 않는다 |
| 색인 — `sillok ingest`와 `POST /v1/ingest` | 된다. 임베딩 패스는 없다 (D86) |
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
