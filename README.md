<div align="center">

<img src=".github/assets/logo.svg" alt="Sillok logo — a seal on a ledger" width="96" height="96">

# Sillok · 실록

**A local knowledge ledger for AI agents.**<br>
Current truth lives in Git. What happened lives in Postgres.
The agent gets a few rows, not a pile of files.

[![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16%20%2B%20pgvector-4169E1?logo=postgresql&logoColor=white)](https://github.com/pgvector/pgvector)
[![Docker Compose](https://img.shields.io/badge/Docker%20Compose-2496ED?logo=docker&logoColor=white)](https://docs.docker.com/compose/)
[![uv](https://img.shields.io/badge/uv-managed-DE5FE9?logo=astral&logoColor=white)](https://docs.astral.sh/uv/)
[![MCP](https://img.shields.io/badge/MCP-stdio%20%2B%20HTTP-000000?logo=modelcontextprotocol&logoColor=white)](https://modelcontextprotocol.io/)
[![License: Apache-2.0](https://img.shields.io/badge/License-Apache--2.0-blue)](LICENSE)

[Quick start](#quick-start) ·
[Connect an agent](#connect-an-ai-agent) ·
[Usage](#usage) ·
[How it works](#how-it-works) ·
[API reference](#api-reference) ·
[Documentation](#documentation)

[한국어 README](README.ko.md) · this English page is canonical; the Korean one is a copy (D27)

</div>

<p align="center">
  <img src=".github/assets/hero.svg" width="100%"
    alt="Git and PostgreSQL sit behind one Knowledge Service, the only door to the database.
    An AI agent reaches it through eight MCP tools that return a few rows.">
</p>

> [!NOTE]
> A personal tool that happens to be public — no support, no compatibility promise.
> Every response on this page was captured from a running stack.

<details>
<summary><b>Table of contents</b></summary>

- [Overview](#overview) — what Sillok keeps, and where
- [Why Sillok](#why-sillok) — the problems it is built against
- [Quick start](#quick-start) — install, check, index, stop
- [Connect an AI agent](#connect-an-ai-agent) — Claude Code, any stdio client, the storage skill
- [Usage](#usage) — every tool, with real requests and responses
- [How it works](#how-it-works) — architecture, deployment, requests, indexing, search, data model
- [API reference](#api-reference) — routes, envelope, error codes, response limits
- [Configuration](#configuration) — environment variables, vector search
- [Security](#security) — what is open, what is gated, what never leaves
- [Operations](#operations) — backup, a second repository, troubleshooting
- [Development](#development) — the evidence command and the checks behind it
- [Project layout](#project-layout) · [Documentation](#documentation) ·
  [Project status](#project-status) · [License](#license)

</details>

---

## Overview

Sillok is a small, opinionated store. You point it at one Git working tree.
It keeps a project's **rules** and its **history** in separate places, on purpose —
so a wiki never turns into a log. It is **not** a RAG platform.

The point is that **token cost per query stays roughly flat as the corpus grows** —
the agent is sent a handful of rows, not the matching files.
Returning "all the relevant documents" is treated as a design violation, not a feature.

### At a glance

| Store | Holds | Tense | Written by | Read through |
|---|---|---|---|---|
| **Git** — `docs/**`, `adr/**`, root `README*` | Current rules, architecture, decisions | Present. One latest version | People, through review. `save_doc` only proposes | `search_docs` · `get_file` |
| **Postgres** — `kb_events` | What happened: attempts, incidents, results | Past. Rows accumulate | `save_event` | `search_events` · `get_event` · `event_stats` |
| **Postgres** — `kb_documents` · `kb_chunks` | A search index over the Git documents | Rebuilt from Git at any time | `sillok ingest` | `search_docs` |

### Design principles

| Principle | What it means in practice |
|---|---|
| **Rows, not files** | Tools return ranked rows. `get_file` is a 4000-character window into one indexed path, not a dump |
| **One door to the database** | Only the Service queries the database; the migration runner only builds the schema. HTTP, MCP and the CLI call the same functions |
| **Refuse, don't fill in** | A request missing a required field is rejected and **not stored** |
| **Counting is SQL** | Statistics are filters plus `COUNT` / `AVG`. Vectors are never used to count |
| **Works without a key** | No `OPENAI_API_KEY` means keyword search only. That is the designed normal state |
| **Proposals, not commits** | `save_doc` returns a diff. Nothing writes to Git |
| **Documents beat code** | If behaviour and the contract disagree, the code is wrong |

## Why Sillok

| Symptom | What goes wrong | What Sillok does |
|---|---|---|
| The wiki becomes a log | Rules and dated attempts pile up in one file | Norms go to Git, "what happened when" goes to an event ledger. There is no path that mixes them |
| The model reads a huge file and gets it wrong | Tokens are spent and the middle is missed | Tools return **rows**, not documents |
| You cannot count incidents or repeats from prose | Numbers have to be guessed from text | Events are aggregated in SQL. `repeat_causes` counts recurring causes per module |

> [!IMPORTANT]
> **What Sillok is not.** It is not enterprise search over chat or drives, not a public-library
> documentation service, not a knowledge graph, and v1 has no web UI.
> It never commits to Git and never promotes repeated events into documents on its own —
> it counts them and leaves the proposal to you.

## Quick start

### Prerequisites

| Requirement | Why |
|---|---|
| **Docker** with Compose v2 (`docker compose`) | Runs `db` + `api`. The api image carries its own Python — nothing else to install |
| **Git** | To clone the repository |
| Port **`127.0.0.1:8080`** free | The only published port |
| Network during the first build | The image build pulls from PyPI, Docker Hub and `ghcr.io` |
| `curl` and a POSIX shell for the examples | Git Bash, WSL, macOS, Linux. The quick start also has a PowerShell version below |

The API runs as a non-root user.
On Linux that means any tree it mounts has to be readable by other users.
Files need `o+r` and directories `o+rx`.

### 1. Install and start

```bash
git clone https://github.com/xzawed/Sillok.git
cd Sillok
docker compose up -d --wait
```

The first `up` builds the api image, applies the migrations and waits until both containers
report healthy. Later runs reuse the image.
By default the api mounts this repository at `/workspace`, read-only —
so Sillok can index its own documents straight away.

### 2. Check that it answers

```bash
curl -s "http://127.0.0.1:8080/v1/status?project=demo"
```

```json
{"ok":true,"data":{"documents":0,"chunks":0,"events":0,"last_ingest_at":null,"zero_hit_queries":0,"chunks_without_embedding":0}}
```

Only `8080` is published.
Postgres stays on the internal Compose network, so nothing outside it reaches the database.

### 3. Index the documents

```bash
docker compose exec api sillok ingest --project sillok
```

It prints one summary line — the run id, the status (`ok`, `partial` or `failed`)
and how many files it saw, changed and deleted — and exits `0` only when the run is `ok`.
`--project` is a **label on the ledger**, not a directory.
The indexed paths are always the same three: `docs/**`, a root `README*`, and `adr/**`.

### 4. Stop or remove

```bash
docker compose stop      # stop the containers, keep everything
docker compose down      # remove the containers, keep the database volume
```

> [!WARNING]
> `docker compose down -v` also deletes the volume — and the event ledger with it.
> Events are the only data Git cannot rebuild. Back them up first:
> see [docs/operations.md](docs/operations.md).

<details>
<summary><b>Windows PowerShell</b></summary>

Windows PowerShell aliases `curl` to `Invoke-WebRequest` and mangles the quoting of a JSON body
on its way to `curl.exe`. Its `Invoke-RestMethod` also reads a JSON response as Latin-1,
which garbles Korean text. The helper below sends and reads UTF-8 —
it was run in Windows PowerShell 5.1.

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

The last line shows a refusal: an error answer is still the envelope.

</details>

## Connect an AI agent

The eight tools are reached over one HTTP entrance or over stdio.
Point the agent at Sillok after the first ingest run finishes —
until then do not treat the index as complete.

| Transport | How to reach it | Notes |
|---|---|---|
| Streamable HTTP | `POST http://127.0.0.1:8080/mcp` | The same process as `serve`, so the stack has to be up |
| stdio | `docker compose exec -T api sillok mcp` | A separate process. **stdout carries the protocol and nothing else**; logs go to stderr. Keep `-T` so the pipe stays a pipe |

Either entrance speaks both MCP generations — the `initialize` handshake and
2026-07-28's per-request form, found through `server/discover` — and advertises the tools only.
Every tool takes the `project` label.

### Claude Code

```bash
claude mcp add --transport http sillok http://127.0.0.1:8080/mcp
```

### Any MCP client over stdio

For a client configured with an `mcpServers` JSON block.
Replace the path with the absolute path of your clone.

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

### Check the endpoint by hand

A tool call over HTTP needs no session. The result is the **same envelope** the HTTP face returns,
carried as text:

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

### Teach the agent where things go

[docs/skills/sillok-storage/SKILL.md](docs/skills/sillok-storage/SKILL.md) is the storage decision
tree — which writing becomes a document and which becomes an event.
It is a distributable file: copy the folder into the project your agent works on,
and edit the original here rather than the copy.

```mermaid
flowchart TD
  start(["Something worth keeping"]) --> q1{{"1 · Without it, would<br/>tomorrow's implementation<br/>or operation differ?"}}
  q1 -- yes --> git["Git candidate"]
  q1 -- no --> ev["Event candidate"]
  git --> q2{{"2 · Are dates, attempts<br/>and success or failure<br/>the core of it?"}}
  q2 -- yes --> ev
  q2 -- no --> q3{{"3 · Is there already a<br/>current Git document<br/>on the topic?"}}
  q3 -- "it records an incident" --> ev
  q3 -- "it changes the rule" --> edit["Edit the existing document<br/>save_doc → a proposal<br/>no needless new files"]
  ev --> q4{{"4 · Is a required<br/>field missing?"}}
  q4 -- yes --> fill["Do not save — fill the fields"]
  q4 -- no --> save["save_event"]
  save --> q5{{"5 · Same project + module<br/>+ root_cause<br/>two or more times?"}}
  q5 -- yes --> promote["Propose one paragraph<br/>for Git. Never copy<br/>events into documents"]
```

Three lines worth putting in the agent's instructions, from the contract:

```text
If the evidence array is empty, say "not in Sillok" and do not guess.
Use only documents with status: current as current rules.
Trust event_stats alone for numbers.
```

## Usage

The examples use HTTP; an agent reaches the same functions over MCP.
Events here use the label `demo` and indexing uses `sillok` — two labels on the ledger,
not directories, and they do not have to match.
Long responses are pretty-printed for the page — the service sends compact JSON.
The values are what the service sent, except where a note says so.

### Record events — refused, not filled in

Six fields are required: `project`, `kind`, `title`, `summary`, `occurred_at` (with an offset) and
`result`. A request missing any of them is **not stored**.

```bash
curl -s -X POST http://127.0.0.1:8080/v1/events \
  -H 'Content-Type: application/json' -d '{"project":"demo"}'
```

```json
{"ok":false,"error":{"code":"VALIDATION","message":"missing required field: kind, title, summary, occurred_at, result"}}
```

Record the same failure twice in `auth` and twice in `billing`:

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

Four calls, four envelopes. Ids start at 1 on an empty database and increment.

```json
{"ok":true,"data":{"id":1}}
{"ok":true,"data":{"id":2}}
{"ok":true,"data":{"id":3}}
{"ok":true,"data":{"id":4}}
```

Success or failure, **every `/v1` body the app sends is the same envelope.**
Framework defaults never leak through. `save_event` is not idempotent — a retry stores a second row.

### Count repeats per module

The same `root_cause` in a different module is a different repeat.
Collapsing them would report **four recurrences that never happened**.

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

Statistics **never use vectors** — filters plus `COUNT` / `AVG` only.
Unresolved events are excluded from the average,
so an all-unresolved window returns `null` rather than `0`.
`by_*` are JSON objects; key order is not guaranteed.

### Search events

Filters go first — `project`, `kind`, `module`, and a `[since, until)` window —
and the keyword runs over what is left.
`query` is optional here; without it the filtered set comes back newest first.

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

Both `auth` rows match the keyword equally, so the tie goes to the newer `occurred_at`,
then the higher id. `score` follows that rank and compares rows inside this response only.
`summary` is clipped at 800 characters here — the whole row is one `get_event` away.

### Read one event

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

`project` is required. An id that does not exist and an id from another project get the same
`NOT_FOUND` — a lookup names one thing, so it answers 404 instead of an empty result.

### Search documents

The index is on `sillok`. Ask for one row, narrowed to the runbook with `doc_type`:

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

An install without `OPENAI_API_KEY` — this example — ranks by keyword.
`score` is not a similarity; it is only comparable inside this response, and a key changes it.
`excerpt` is shortened here for page width — that `…` is the page's, not the service's.
It is cut from the text the keyword index sees, which starts with the heading path,
and the service clips it at 800 characters. `commit_sha` is empty for all of v1.

### Read a window of a file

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

`text` is shortened here for page width — that `…` is the page's, not the service's.
It is the file's raw bytes, never normalised:
a checkout with CRLF line endings returns `\r\n` here, and larger byte counts.
`offset`, `next_offset` and `total_bytes` count **bytes**, not characters,
so a Korean window spans more bytes than it has characters. The numbers follow the file.
Pass `offset=` the `next_offset` to read on. Only indexed paths open; the index is the allow-list.

### Propose a document change

`save_doc` takes the **whole** new body of an indexed document and answers with a diff.
It never writes to Git. With `base_hash`, a document that changed underneath is refused:

```bash
curl -s -X POST http://127.0.0.1:8080/v1/docs/proposals \
  -H 'Content-Type: application/json' \
  -d '{"project":"sillok","path":"docs/spec.md","body":"# Sillok\n",
       "base_hash":"sha256:0000000000000000000000000000000000000000000000000000000000000000"}'
```

```json
{"ok":false,"error":{"code":"CONFLICT","message":"document changed since base_hash"}}
```

Without `base_hash` the same request returns the proposal
(`diff` is shortened here for page width):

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

The diff is taken over normalised text — no BOM, LF line ends — whatever the checkout uses.
`base_hash` is `sha256:` and the 64 lowercase hex digits of that same text.

### Check status

```bash
curl -s "http://127.0.0.1:8080/v1/status?project=demo"
```

```json
{"ok":true,"data":{"documents":0,"chunks":0,"events":4,"last_ingest_at":null,"zero_hit_queries":0,"chunks_without_embedding":0}}
```

Searching or counting a label you never indexed returns an empty result,
and that is the correct answer — here, the same zeros rather than `NOT_FOUND`.
`get_file` names one path, so it answers `NOT_FOUND` instead.
`zero_hit_queries` comes from the search log; the two search tools write one row per query.

## How it works

### System architecture

```mermaid
flowchart LR
  subgraph clients["Clients"]
    agent["AI agent<br/>MCP client"]
    person["Person or script<br/>curl · CI"]
    operator["Operator<br/>terminal"]
  end
  subgraph api["api container — Knowledge Service"]
    http["HTTP API<br/>/v1/*"]
    mcp["MCP · Streamable HTTP<br/>POST /mcp"]
    stdio["MCP · stdio<br/>sillok mcp"]
    cli["CLI<br/>sillok ingest · migrate"]
    svc[["Service functions<br/>every query"]]
    mig["Migration runner<br/>at serve and mcp start,<br/>or sillok migrate"]
  end
  db[("PostgreSQL 16 + pgvector<br/>kb_documents · kb_chunks<br/>kb_events · kb_ingest_runs<br/>kb_query_logs")]
  tree[/"Git working tree<br/>read-only at /workspace"/]
  openai["OpenAI embeddings<br/>only when a key is set"]
  agent -- "8 tools" --> mcp
  agent -- "8 tools" --> stdio
  person -- "JSON" --> http
  operator --> cli
  http --> svc
  mcp --> svc
  stdio --> svc
  cli --> svc
  cli -- "migrate" --> mig
  svc -- "SQL" --> db
  mig -- "DDL" --> db
  svc -. "reads docs/** · adr/** · README*" .-> tree
  svc -. "optional" .-> openai
```

| Layer | Component | Responsibility |
|---|---|---|
| 1 | PostgreSQL + pgvector | The event ledger, the document index, ingest runs and the search log |
| 2 | Knowledge Service (FastAPI) | Search, save, statistics and indexing. The only door to the database |
| 3 | Access | MCP tools (the agent's hands) · the storage skill (the rule) · the JSON status API |

- **Only the Service queries the database.**
  The migration runner beside it only builds the schema.
  A human UI goes through the HTTP API;
  the MCP tools and the CLI call the same functions in-process.
  What is forbidden is a second SQL layer anywhere.
- **One contract, three faces.** The same arguments produce the same envelope over HTTP,
  MCP over HTTP and MCP over stdio.

### Deployment topology

```mermaid
flowchart LR
  client["curl · MCP client"] -- "127.0.0.1:8080<br/>the only published port" --> api
  repo[/"Repository working tree"/] -- "read-only<br/>at /workspace" --> api
  subgraph compose["docker compose"]
    api["api<br/>uid 10001 · read-only root<br/>all capabilities dropped"] -- "db:5432<br/>internal network only" --> db[("db<br/>pgvector/pgvector:pg16")]
    db --- vol[("volume<br/>db_data")]
  end
```

The committed Compose file never publishes `5432`.
Before it binds, `serve` re-runs every migration — each one is idempotent —
so a fresh volume comes up with the schema in place.

### Request path

```mermaid
sequenceDiagram
  autonumber
  participant A as AI agent
  participant G as HTTP gates
  participant E as MCP entrance
  participant S as Service
  participant P as PostgreSQL
  A->>G: POST /mcp · tools/call search_docs
  G->>E: body cap, then Host/Origin or Bearer
  E->>S: the same function as HTTP
  S->>P: filters · keyword (+ vector)
  P-->>S: ranked rows
  S->>P: one kb_query_logs row
  S-->>E: {"ok": true, "data": {...}}
  E-->>A: the same envelope, as text
```

The gates wrap every HTTP path, `/mcp` included. stdio skips them —
it is the parent process's pipe and carries no token.

### Indexing

```mermaid
flowchart TD
  run["sillok ingest --project sillok"] --> lock{{"Another ingest of the<br/>same project running?"}}
  lock -- yes --> refuse["Refused<br/>CONFLICT over HTTP<br/>exit 1 from the CLI"]
  lock -- no --> walk["Walk the three paths<br/>docs/** · adr/**<br/>root README*"]
  walk --> skipped["Report and skip<br/>not-md · symlink<br/>not-regular"]
  walk --> hash["Hash each .md file<br/>BOM and line endings<br/>normalised"]
  walk --> gone["Files no longer in the tree<br/>lose their rows"]
  hash --> changed{{"Text or derivation<br/>rules changed?"}}
  changed -- no --> keep["Keep its chunks"]
  changed -- yes --> chunk["Delete that path's chunks,<br/>split at headings, insert<br/>tsv is generated by Postgres"]
  keep --> embed{{"OPENAI_API_KEY set?"}}
  chunk --> embed
  embed -- no --> nulls["embedding stays NULL<br/>keyword search only"]
  embed -- yes --> backfill["Embed every chunk<br/>whose vector is empty"]
  nulls --> status["run status<br/>ok · partial · failed"]
  backfill --> status
```

A full scan is the delete decision: whatever the walk no longer sees is removed from the index.
The HTTP face `POST /v1/ingest` runs the same function; it is not exposed over MCP.

### Search ranking

`search_docs` — the query is required, and two ranked lists are merged:

```mermaid
flowchart LR
  d1["query"] --> d2["filters<br/>project · module<br/>doc_type · status"]
  d2 --> d3["keyword arm<br/>tsv · simple config"]
  d2 --> d4["vector arm<br/>only if vectors exist"]
  d3 --> d5["RRF merge<br/>k = 60"]
  d4 --> d5
  d5 --> d6["at most 2 rows<br/>per document<br/>top_k: 8 by default<br/>and 12 at most"]
```

`search_events` — filters first, and the keyword only narrows what is left:

```mermaid
flowchart LR
  e1["filters first<br/>project · kind · module<br/>since · until"] --> e2{"query?"}
  e2 -- yes --> e3["keyword over<br/>title · summary<br/>root_cause · resolution"]
  e2 -- no --> e4["newest first"]
  e3 --> e5["top_k rows<br/>summary clipped at 800"]
  e4 --> e5
```

Identifiers, error codes, dates and counts are never solved with vectors — they are filters and SQL.
v1 does not embed events at all.

### Data model

```mermaid
erDiagram
  kb_documents ||--o{ kb_chunks : "split into"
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
    vector embedding "1536 dims, NULL without a key"
    tsvector tsv "generated"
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
    tsvector tsv "generated"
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
    text client "http or mcp"
    text tool
    text query
    int hit_count
    int latency_ms
  }
```

| Table | Holds | Back up? |
|---|---|---|
| `kb_events` | The event ledger | **Yes** — Git has no copy |
| `kb_documents` · `kb_chunks` | The document index | No — `sillok ingest` rebuilds it from Git |
| `kb_ingest_runs` | Index run history | No — history of indexing, not knowledge |
| `kb_query_logs` | One row per search | No — a measurement; losing it loses no knowledge |

The full DDL is in [docs/data-model.md](docs/data-model.md).

## API reference

### Routes and tools

| MCP tool | HTTP | Purpose |
|---|---|---|
| `search_docs` | `POST /v1/search/docs` | Ranked document rows for a query |
| `search_events` | `POST /v1/search/events` | Events — filtered first, then keyword |
| `get_event` | `GET /v1/events/{id}?project=` | One event, by id |
| `get_file` | `GET /v1/files?project=&path=&offset=` | A window of an indexed file |
| `save_event` | `POST /v1/events` | Append an event; a missing required field is refused |
| `save_doc` | `POST /v1/docs/proposals` | A proposed document body and its diff; Git is never written |
| `event_stats` | `GET /v1/stats/events?project=&module=&since=` | SQL aggregates, including repeats per module |
| `kb_status` | `GET /v1/status?project=` | A snapshot for one project label |
| — | `POST /v1/ingest` | The HTTP face of `sillok ingest`. Not an MCP tool |

The names are fixed in [docs/plan.md](docs/plan.md) §5.
Every field of every request and response is in [docs/service-and-mcp.md](docs/service-and-mcp.md).
Any other path is an honest 404 — there are no stubs.

### Envelope and error codes

```json
{ "ok": true,  "data": {} }
{ "ok": false, "error": { "code": "VALIDATION", "message": "query required" } }
```

| Code | HTTP | When |
|---|---|---|
| `VALIDATION` | 422 | A missing or malformed field, an unknown field, a value over its ceiling, a non-loopback `Host` or `Origin` in local mode, a cross-site request with no `Origin` in local mode, a UNC or device `workspace` for ingest, a `/v1` POST body not declared as JSON |
| `UNAUTHORIZED` | 401 | A token is configured and the `Authorization: Bearer` header is missing, wrong, or sent more than once |
| `NOT_FOUND` | 404 | A lookup of one thing found nothing. A query over a set returns an empty result instead |
| `CONFLICT` | 409 | The same project is already being indexed, or `save_doc`'s `base_hash` no longer matches |
| `INTERNAL` | 500 | A server fault. The message is always the fixed string `internal error` |

An empty search result is not an error — it is `{ "results": [] }`, with no sentence for the
model to fill in.

### Response limits

| Limit | Value |
|---|---|
| Rows per search (`top_k`) | 8 by default, 12 at most |
| Rows per document in `search_docs` | 2 — so fewer than `top_k` rows can come back |
| `excerpt` and event `summary` in results | 800 characters, the last one `…` when clipped |
| `get_file` window | 4000 characters |
| `repeat_causes` · `by_module` | 12 entries each. `by_module_omitted` counts the `by_module` keys cut; `repeat_causes` has no such counter |
| Request body | 4 MiB, on every path including `/mcp` |
| Event `title` · `summary` | 200 · 2000 characters |

## Configuration

### Environment variables

| Name | Default | Role |
|---|---|---|
| `DATABASE_URL` | `postgresql://sillok:sillok@127.0.0.1:5432/sillok` | The app's DSN, as one URL |
| `SILLOK_MIGRATION_DATABASE_URL` | empty | The migration runner's DSN, the table owner. Empty means the runner uses `DATABASE_URL`. When set, `DATABASE_URL` is the service role (D80) |
| `SILLOK_HOST` | `127.0.0.1` | Bind host. The Compose api overrides it with `0.0.0.0` |
| `SILLOK_PORT` | `8080` | Bind port |
| `SILLOK_WORKSPACE` | `.` | The workspace root. One instance serves one workspace |
| `SILLOK_BEARER_TOKEN` | empty | Empty means local, unauthenticated mode. Set it to require `Authorization: Bearer` |
| `OPENAI_API_KEY` | empty | Empty means `embedding` stays NULL and search is keyword only |

> The source of truth is ADR [D16](adr/0001-v1-stack-decisions.md) — if values differ, the ADR wins.

Under Compose, `.env` changes only `SILLOK_BEARER_TOKEN`, `OPENAI_API_KEY` and `POSTGRES_*`;
the other four are set by `docker-compose.yml` itself.
Secrets come from the environment only — see [.env.example](.env.example).

### Turn on vector search

Embeddings are optional by design.
Event search is keywords only either way — v1 does not embed events.

```bash
[ -f .env ] || cp .env.example .env   # then set OPENAI_API_KEY in .env
docker compose up -d --wait
docker compose exec api sillok ingest --project sillok
```

`up` recreates the api container so it sees the key.
Chunks already indexed keep their NULL embeddings until an ingest run backfills them,
which is why the last line indexes again.

## Security

| Layer | Control |
|---|---|
| Network | Only `127.0.0.1:8080` is published. Postgres is reachable on the internal network only |
| Database role | In Compose, `api` serves requests as `sillok_api`, which can only read and append to the event ledger. Only the migration runner connects as the table owner, and it refuses to start if the service role belongs to another role, owns anything besides large objects, default privileges or temporary objects, has CREATE in the database, or holds any ledger privilege beyond read and append |
| Local mode | With no token, every path accepts a loopback `Host` only, and an `Origin` only if it is loopback too — the boundary against browser DNS rebinding. A request with no `Origin` that the browser marks `Sec-Fetch-Site: cross-site` is refused too, unless it is a top-level navigation such as a clicked link. Every response the app sends, in both modes, carries `nosniff` and `Cross-Origin-Resource-Policy: same-origin` |
| Exposed mode | With `SILLOK_BEARER_TOKEN` set, every HTTP request — `/mcp` included — needs the bearer header. Set it **before** publishing beyond `127.0.0.1`. Without it, `sillok serve --host` refuses an address beyond loopback |
| Container | Non-root (uid 10001), read-only root filesystem, all capabilities dropped, no privilege escalation, workspace mounted read-only |
| Errors | `INTERNAL` carries the fixed string `internal error` — no exception text, paths, DSNs, tokens or keys |
| Input | A 4 MiB body cap that runs before the gates, unknown fields refused, length ceilings on stored fields and queries |

A request that names a host other than loopback is refused in local mode:

```bash
curl -s -H 'Host: example.com' "http://127.0.0.1:8080/v1/status?project=demo"
```

```json
{"ok":false,"error":{"code":"VALIDATION","message":"host not allowed"}}
```

With a token configured, a request without it is refused — `/mcp` included:

```bash
[ -f .env ] || cp .env.example .env   # then set SILLOK_BEARER_TOKEN in .env to a long random value
docker compose up -d --wait
TOKEN='the same value'
curl -s "http://127.0.0.1:8080/v1/status?project=demo"
curl -s -H "Authorization: Bearer $TOKEN" "http://127.0.0.1:8080/v1/status?project=demo"
```

```json
{"ok":false,"error":{"code":"UNAUTHORIZED","message":"bearer required"}}
{"ok":true,"data":{"documents":0,"chunks":0,"events":4,"last_ingest_at":null,"zero_hit_queries":0,"chunks_without_embedding":0}}
```

The healthcheck sends the token itself, so `up --wait` still passes.
Claude Code takes the header with `--header "Authorization: Bearer <token>"` on `claude mcp add`.

## Operations

### Back up the event ledger

Events are the only data Git cannot rebuild, so they are the only backup target.
The index is regenerated from Git by `sillok ingest`.
Backup, restore, restart and recovery steps are in [docs/operations.md](docs/operations.md).

### Serve another repository

Serving a second repository means replicating the **whole stack** — its own database, tree and port.

<details>
<summary>Bringing up a stack for another repository</summary>

The committed Compose file is never edited. Point it at the other tree with a local override:

```yaml
services:
  api:
    ports: !override
      - "127.0.0.1:8090:8080"
    volumes:
      - /absolute/path/to/other-repo:/workspace:ro
```

```bash
docker compose -p other-repo \
  -f /path/to/sillok/docker-compose.yml \
  -f other-repo.override.yml \
  up -d --wait
docker compose -p other-repo \
  -f /path/to/sillok/docker-compose.yml \
  -f other-repo.override.yml \
  exec api sillok ingest --project other-repo
```

`!override` is load-bearing. Compose **appends** a second file's `ports` instead of replacing them,
so without it the committed `127.0.0.1:8080` survives and the port is already taken.
`volumes` merge by mount path, so the new tree replaces `/workspace` without it.
Run the same command with `config` in place of `up -d --wait` to see the merged result first.

Naming any `-f` also turns off the automatic pickup of `compose.override.yml`.
That file is a machine-local exception, not part of this recipe —
adding it to the chain applies it to the whole stack, `db` included,
and naming a path that does not exist makes Compose refuse to start at all.

`-p` gives the stack its own network, volume and database.
That separation, not the label, is what keeps the two apart.
Once its ingest run finishes, its search, files, statistics and MCP entrance answer for that tree,
while the first stack carries on untouched.

To back up or restore that stack, export `COMPOSE_PROJECT_NAME` and `COMPOSE_FILE` first.
The runbook blocks then follow that stack — see [docs/operations.md](docs/operations.md).

</details>

### Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| The build fails resolving a host | The build sandbox has no proxy or DNS that the runtime has | See the section below |
| `up` fails with the port already allocated | Something else listens on `127.0.0.1:8080` | Stop it, or move Sillok with an override as in the recipe above |
| An ingest run ends `failed` with no files seen | The tree has none of `docs/**`, `adr/**`, a root `README*` | Index a tree that has them. See [docs/operations.md](docs/operations.md) |
| Search returns `"results": []` | The label was never indexed, or nothing matched | That is the correct answer. Check the label with `kb_status` |
| `422` with `host not allowed` | The request reached the api under a non-loopback name in local mode | Use `127.0.0.1` or `localhost`, or set a token for exposed mode |
| A JSON body fails to parse from PowerShell | PowerShell rewrites the quoting on its way to `curl.exe` | Use the `Invoke-Sillok` helper above, Git Bash or WSL |

<details>
<summary>If <code>docker compose build</code> fails on DNS</summary>

Some environments attach a proxy to runtime containers but not to the build sandbox.
Pass the proxy through only in that case:

```bash
docker compose build \
  --build-arg HTTP_PROXY="$HTTP_PROXY" \
  --build-arg HTTPS_PROXY="$HTTPS_PROXY" api
```

It is an environment problem, so it is never baked into the image.

A sandbox can also resolve `pypi.org` and still fail on `files.pythonhosted.org`, the host the
wheels come from. Pin that one. Keep it in `compose.override.yml`, which is gitignored — the
address moves, so it is not ours to commit. The `test` service builds separately and needs it too.

```yaml
services:
  api:
    build:
      # Look the current address up.
      # 203.0.113.10 is a documentation placeholder, not a real host.
      extra_hosts: ["files.pythonhosted.org:203.0.113.10"]
  test:
    build:
      extra_hosts: ["files.pythonhosted.org:203.0.113.10"]
```

</details>

## Development

```bash
node scripts/evidence.mjs   # runs everything a change must show, in one command
```

GitHub Actions runs the same command on Ubuntu for every pull request.
`main` requires it to pass before a merge (ADR D74).

| Command | What it checks |
|---|---|
| `node scripts/check-layout.mjs` | The documentation gate. It reads code and config too — the Q gate, the `pg_trgm` ban, retired phrases, secrets — so a code-only change can fail it |
| `node scripts/check-layout.test.mjs` | **Whether that gate actually bites.** It copies the repo to a temp directory and injects faults into the copy |
| `node scripts/check-index-parity.mjs` | Whether the gate's index list matches what ingest's scan picks up. Runs in the `test` image and writes nothing to the database |
| `node scripts/smoke.mjs` | The stage-10 smoke run against a live `8080` |
| `uv run pytest -q` | Host tests. Database tests are skipped |
| `docker compose --profile test run --rm test` | Everything, including database tests, with `5432` still closed |

Seeing `skip 0` on the host means the port override is on — it is a signal, not a better result.
The committed Compose file does not publish `5432`;
copy `compose.override.example.yml` if you need to reach the database from the host.
How a change ships, and what counts as evidence, is in [AGENTS.md](AGENTS.md).

## Project layout

| Path | Role |
|---|---|
| `docker-compose.yml` · `Dockerfile` | `db` + `api`. A `test` service sits behind a Compose profile |
| `migrations/` | Versioned raw SQL, applied before the server binds |
| `src/sillok/service.py` | The only door to the database. Validation lives here, not in DDL constraints |
| `src/sillok/api.py` | The HTTP adapter — the common envelope, the loopback host gate and the bearer gate. Holds no SQL |
| `src/sillok/mcp_server.py` | The eight MCP tools and their transport. Each calls the Service in-process |
| `src/sillok/ingest.py` | The walk, the hash and the chunker behind `sillok ingest` |
| `src/sillok/cli.py` | `sillok migrate` · `sillok serve` · `sillok ingest` · `sillok mcp` |
| `scripts/` | Documentation gate, its fault-injection harness, evidence collector, index-list parity check, stage-10 smoke and its fault injection |
| `.github/workflows/evidence.yml` | CI. Runs the evidence collector and nothing else |
| `.github/assets/` | The images on this page |
| `tests/` | pytest |

## Documentation

The design documents are written in Korean.

| Document | What it owns |
|---|---|
| [docs/plan.md](docs/plan.md) | The implementation contract. Build order, v1 done criteria |
| [adr/0001-v1-stack-decisions.md](adr/0001-v1-stack-decisions.md) | Every settled value — stack, dimensions, paths, auth, error mapping, licence |
| [docs/conventions.md](docs/conventions.md) | Document map, conflict resolution, the documentation gate |
| [docs/spec.md](docs/spec.md) · [docs/data-model.md](docs/data-model.md) · [docs/service-and-mcp.md](docs/service-and-mcp.md) | Problem framing · schema · API and MCP contract |
| [docs/skills/sillok-storage/SKILL.md](docs/skills/sillok-storage/SKILL.md) | The storage decision tree — which writes become documents and which become events |
| [docs/operations.md](docs/operations.md) | Backup, restore and restart. Events are the only backup target |
| [docs/open-questions.md](docs/open-questions.md) | Spec gaps — the open questions, and which decision closed each closed one |
| [AGENTS.md](AGENTS.md) | How a change ships, and what counts as evidence |

**Documents beat code here.** If behaviour and the contract disagree, the code is wrong.

## Project status

| Area | State |
|---|---|
| Compose, migrations, FastAPI skeleton | Working |
| `POST /v1/events`, `GET /v1/stats/events`, `GET /v1/status` | Working |
| Search — `POST /v1/search/docs` and `/v1/search/events` | Working. Without a key vector search is empty, which is the designed normal state |
| `get_event`, `get_file`, `save_doc` | Working. `get_file` opens indexed rows only and answers with a 4000-character window; `save_doc` returns a proposal and never writes Git |
| Indexing — `sillok ingest` and `POST /v1/ingest` | Working. Embeddings need a key; without one the vectors stay NULL |
| MCP tools | Working. Eight tools over `POST /mcp` and stdio (`sillok mcp`); each answers with the same envelope as its HTTP face |
| Search log — `kb_query_logs` | Working. The two search tools write one row per query; `kb_status` counts the zero-hit ones from it |

> The source of truth for progress is [docs/plan.md](docs/plan.md) §7 and §9.

**No stubs.**
A route that merely responds, parked on a completion criterion, would look like progress.

Open design questions, if any, are recorded in [docs/open-questions.md](docs/open-questions.md).
An unanswered one **blocks the stages that depend on it** — enforced by a check, not by convention.

## License

[Apache-2.0](LICENSE).

This is a **personal tool** that happens to be public. There is no contribution process,
no issue template, and no backward-compatibility promise.
