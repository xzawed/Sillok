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
- [Quick start](#quick-start) — the plugin, or a Docker stack: install, check, index, stop
- [Connect an AI agent](#connect-an-ai-agent) — Claude Code, any stdio client, the storage skill
- [Usage](#usage) — three calls, and what each tool promises
- [How it works](#how-it-works) — architecture, deployment, requests, indexing, search, data model
- [API reference](#api-reference) — routes, envelope, error codes, response limits
- [Configuration](#configuration) — environment variables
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
| **No model calls** | Search is keyword only. Nothing is sent to an embedding provider (D86). Sillok stores documents and events only in your own Postgres |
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

| Way in | Use it when | Where the data lives |
|---|---|---|
| [Claude Code plugin](#claude-code-plugin) | You open several repositories, or work from more than one PC | One Postgres every PC can reach, prepared once |
| Docker stack — from [Prerequisites](#prerequisites) on | One PC, everything local | A container on that PC |

### Claude Code plugin

One command brings the eight tools and the storage skill to every repository you open (D97).
Each PC needs [uv](https://docs.astral.sh/uv/) and Git; uv fetches Python itself.
It runs on Windows x64, Apple Silicon Macs, and Linux (x64 and arm64, glibc).
Intel Macs and Windows on ARM64 are not supported,
because not every dependency has a prebuilt file for them (D107). Use the Docker stack there;
its ledger stays on that PC and is not shared.
The database is not part of the plugin —
[docs/operations.md](docs/operations.md#공유-db-를-처음-세울-때) sets one up, once for all PCs that run the plugin.

**1. Give the PC the database address.** It is the service role's DSN, in a user environment
variable named `SILLOK_DATABASE_URL`. In Windows PowerShell, the line below asks for it,
so it stays out of the shell history:

```powershell
[Environment]::SetEnvironmentVariable('SILLOK_DATABASE_URL', (Read-Host 'DSN'), 'User')
```

On macOS and Linux, put `export SILLOK_DATABASE_URL='…'` in your shell's startup file.
Then open a new terminal.

**2. Install.**

```bash
claude plugin install sillok --marketplace xzawed/Sillok
```

**3. Check.** Start Claude Code in a repository and run `/mcp` — `sillok` is connected.
The first start installs the dependencies, so it takes longer than the rest.

> [!IMPORTANT]
> The plugin works in **every trusted Git repository you open**. When a session starts,
> the `docs/**`, `adr/**` and root `README*` of that repository are indexed into your database.
> If its documents must not go there, turn the plugin off **before** you open it in Claude Code —
> run this in that repository's folder:
>
> ```bash
> claude plugin disable sillok@sillok --scope local
> ```
>
> **It may not cover the subfolders.** On Windows it covers only sessions started in that same folder,
> not in a subfolder, and not in every worktree.
> On Linux it usually covers the whole repository, but not always.
> So run `claude plugin list` in every folder a session runs in — where you start Claude Code,
> where you go with `/cd`, and every worktree that `git worktree list` shows,
> those of `claude --worktree` included. If `sillok@sillok` says `enabled`, run the command there too.
> The setting is not committed — repeat it on every PC and in every clone.
>
> If you have more repositories to keep out than to index, run it with `--scope user` instead,
> once on each PC, then `claude plugin enable sillok@sillok --scope local` in the ones that use Sillok.
> Check those folders with `claude plugin list` too.
> A repository that enables the plugin in its own committed `.claude/settings.json` stays on;
> the `--scope local` command above turns it off there.
>
> The server tells the agent to **look first**: before fixing an error, before choosing or changing
> an approach, and when it does not know which document holds a rule (D110).
> The queries are logged in the same database.
>
> The server also tells the agent to **save an event without being asked** when it fixes an incident,
> makes or reverses a decision, or finds out why an attempt failed (D109).
> Events go to the same database and no tool deletes them.
> To keep the search but not the events, deny that one tool in the repository's `.claude/settings.json`.
> That rule holds only for sessions started in that folder, not in a subfolder of it;
> in `~/.claude/settings.json` it holds for every repository on that PC:
>
> ```json
> { "permissions": { "deny": ["mcp__plugin_sillok_sillok__save_event"] } }
> ```

Claude Code does not update a third-party plugin by itself.
Turn on auto-update for `sillok` in the Marketplaces tab of `/plugin`,
or run this on every PC — an older Sillok stops indexing once a newer one changed the rules.
When a release adds a migration, the owner applies it first; until then the updated PCs
do not connect ([how](docs/operations.md#공유-db-를-올릴-때-service-전용-pc)):

```bash
claude plugin update sillok@sillok
```

Grok CLI reads the same manifest: `grok plugin install xzawed/Sillok`.

The rest of this section is the Docker stack.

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
{"ok":true,"data":{"documents":0,"chunks":0,"events":0,"last_ingest_at":null,"last_run":null,"index_origin":null,"zero_hit_queries":0,"zero_hit_window_days":30,"software":{"version":"0.0.1","rules_version":5,"schema_version":10}}}
```

Only `8080` is published.
Postgres stays on the internal Compose network, so nothing outside it reaches the database.

### 3. Index the documents

```bash
docker compose exec api sillok ingest --project sillok
```

It prints one summary line — the run id, the status (`ok`, `partial` or `failed`)
and how many files it saw, changed, deleted and could not index — and exits `0` when the run is `ok`, `1` otherwise.
`partial` means some documents could not be indexed and the rest were.
Each of them gets its own line with the reason;
it is missing from search, or still shows its older text.
It starts no run when the commit is an ancestor of the last indexed one,
when that last commit is unknown to this repository, when the history diverged,
when the label's index came from another repository or a fork,
or when a Sillok with newer indexing rules (`RULES_VERSION`) already wrote the index.
It then prints the reason on one stderr line and exits `0`.
An unknown last commit usually means another PC indexed a newer one —
`git fetch` (`git fetch --unshallow` in a shallow clone) and run again.
If it stays, either another repository took the same label or the history was rewritten.
For a shared label, give one of them its own `SILLOK_PROJECT`,
and write that label in its `CLAUDE.md` too — the agent passes `project` itself when it searches and when it saves an event (D109, D110).
A last run from another repository also stops it. If your repository moved,
set the new `origin` address on every PC, then fetch and use `--force` once.
`--force` overrides the guard; use it only after fetching, for a move or an intended history rewrite.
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
Either one also tells the agent when to look first and which events to save without being asked —
the note under [Claude Code plugin](#claude-code-plugin) says which (D109, D110).
A tool call over HTTP needs no session. It returns the same envelope as the HTTP face,
carried as text — [docs/service-and-mcp.md](docs/service-and-mcp.md) describes the result.
A call by hand sends two headers —
`Content-Type: application/json` and `Accept: application/json, text/event-stream`.

### Claude Code

```bash
claude mcp add --transport http sillok http://127.0.0.1:8080/mcp
```

This is for the Docker stack. The [plugin](#claude-code-plugin) registers its own server.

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

### Teach the agent where things go

[docs/skills/sillok-storage/SKILL.md](docs/skills/sillok-storage/SKILL.md) is the storage decision
tree — which writing becomes a document and which becomes an event.
The plugin carries it. Without the plugin, copy the folder into the project your agent works on,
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

Lines worth putting in the agent's instructions, from the contract:

```text
If the evidence array is empty, say "not in Sillok" and do not guess.
If a document search is empty, check last_run in kb_status first —
null means never indexed, running means search again shortly,
partial or failed means the index is incomplete; say so instead of "not in Sillok".
If there are rows, check that the excerpt (for events, the body from get_event) answers the query —
a row may match only part of it.
Use only documents with status: current as current rules.
Trust event_stats alone for numbers.
```

## Usage

The examples use HTTP; an agent reaches the same functions over MCP.
Events here use the label `demo` and indexing uses `sillok` — two labels on the ledger,
not directories, and they do not have to match.
Long responses are pretty-printed for the page — the service sends compact JSON.
The values are what the service sent, except where a note says so.
Every field of every request and response, with JSON examples, is in
[docs/service-and-mcp.md](docs/service-and-mcp.md) (Korean).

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

With all six, the event is stored and the answer is its id.
Ids start at 1 on an empty database and increment.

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

Success or failure, **every `/v1` body the app sends is the same envelope.**
Framework defaults never leak through.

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

Search ranks by keyword only.
`score` is not a similarity; it is only comparable inside this response.
`excerpt` is shortened here for page width — that `…` is the page's, not the service's.
It is cut from the text the keyword index sees, which starts with the heading path,
and the service clips it at 800 characters. `commit_sha` is the commit the row was read from (D88).

### What each tool promises

- **`save_event`** — the six required fields, or a `VALIDATION` refusal.
  Nothing is stored half-filled. It is not idempotent: a retry stores a second row.
  A wrong record is never edited: the new event names it in `supersedes`,
  and search then marks the old one with `superseded_by`, the event to follow instead (D113).
- **`event_stats`** — filters plus `COUNT` / `AVG`, never vectors.
  `repeat_causes` lists a `root_cause` seen two or more times in one module.
  Events linked by `repeats` count as one cause even when worded differently (D113).
  An unlinked cause once in each of two modules is not a repeat.
  Unresolved events stay out of the average — an all-unresolved window gives `null`, not `0`.
  `by_*` are JSON objects; key order is not guaranteed.
- **`search_events`** — filters: `project`, `kind`, `module` and a `[since, until)` window.
  Only rows inside the filters come back; without `query` they come back newest first.
  A tie goes to the newer `occurred_at`, then the higher id. `summary` is clipped at 800 characters.
- **`get_event`** — one whole row. `project` is required,
  and an unknown id and another project's id get the same `NOT_FOUND`.
- **`search_docs`** — `query` is required. `score` compares rows inside one response only.
  At most two rows come from one document.
- **`get_file`** — a 4000-character window of an indexed path, in the file's raw bytes.
  `offset`, `next_offset` and `total_bytes` count bytes.
  Pass `next_offset` as `offset=` to read on.
  Only indexed paths open — the index is the allow-list.
- **`save_doc`** — takes the whole new body of an indexed document and answers with a diff.
  It never writes to Git. With `base_hash`, a document that changed underneath gets `CONFLICT`.
- **`kb_status`** — a snapshot of one label.
  A label Sillok has never seen shows zeros, not `NOT_FOUND`.
  `last_run` is the newest index run: its status, and the documents it could not index with a reason.
  `index_origin` is the repository of the last index run that did not fail, such as `github.com/you/app`.
  It is `null` when that run recorded no remote address.
  If its owner and name are not yours, another repository uses the same label,
  or yours has moved.
  `zero_hit_queries` counts the searches that returned no rows.
  Only the last `zero_hit_window_days` days are counted.
  Older rows stay in the ledger but are not counted, so the number can go down.
  `software` is the version of the Sillok that answered.
  If your PCs differ, update the one with the lower `rules_version` or `schema_version`.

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
  db[("PostgreSQL 16<br/>kb_documents · kb_chunks<br/>kb_events · kb_ingest_runs<br/>kb_query_logs")]
  tree[/"Git working tree<br/>read-only at /workspace"/]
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
```

- **Only the Service queries the database.**
  The migration runner beside it only builds the schema.
  A human UI goes through the HTTP API;
  the MCP tools and the CLI call the same functions in-process.
  What is forbidden is a second SQL layer anywhere.
- **One contract, three faces.** The same arguments produce the same envelope over HTTP,
  MCP over HTTP and MCP over stdio.

### Deployment and requests

Compose runs two containers on an internal network: `db` and `api`.
The api runs as uid 10001 with a read-only root and every capability dropped,
and mounts the working tree read-only at `/workspace`.
The committed Compose file never publishes `5432` — `127.0.0.1:8080` is the only published port.
Before it binds, `serve` re-runs every migration — each one is idempotent —
so a fresh volume comes up with the schema in place.

Every HTTP path, `/mcp` included, passes the body cap and then the `Host`/`Origin` or bearer gate
before it reaches the Service.
stdio skips the gates — it is the parent process's pipe and carries no token.

### Indexing

`sillok ingest` walks three paths — `docs/**`, `adr/**` and a root `README*` —
and reports what it skips: non-Markdown files, symlinks and anything that is not a regular file.
Each `.md` file is hashed with its BOM and line endings normalised.
When its text or the derivation rules change, its chunks are deleted and it is split again
at headings; Postgres generates `tsv`.
A full scan is the delete decision: whatever the walk no longer sees is removed from the index.

No chunk is embedded — the `embedding` columns stay in the schema unused (D86).
A second ingest of the same label while one runs is refused —
`CONFLICT` over HTTP, exit `1` from the CLI.
The HTTP face `POST /v1/ingest` runs the same function; it is not exposed over MCP.

### Search ranking

`search_docs` needs a query. It filters by `project`, `module`, `doc_type` and `status`,
then ranks one keyword arm (`tsv`, `simple` configuration); `score` is RRF (`k = 60`) over it.
At most two rows come from one document — 8 rows by default and 12 at most.
A record of the past comes after a current document that matches about as well (D111):
anything under a `history`, `plans`, `releases` or `reports` folder, or with `status` `stale` or `superseded`.

A query does not require every word.
Korean particles and endings are stripped from each word, words match by prefix,
and only rows that cover 40% of the query's weight come back — rarer words weigh more (D96, D112).
A row that matches three or more different words needs 30%.
A query with no Korean in it drops English function words such as `the` and `does`.
A question can work as a query, though a few keywords find more,
and a topic missing from the index usually returns no rows.
If nothing comes back, try again with the one word that matters most.
A query with more than 16 distinct words is rejected with `VALIDATION`;
a hyphenated word counts as the whole and as each of its parts.

`search_events` returns only rows inside its filters — `project`, `kind`, `module`, `since` and `until` —
and the keyword over `title`, `summary`, `root_cause` and `resolution` narrows them further.
The keyword follows the same rule as documents,
except that a query using `"phrase"`, `OR` or `-word` keeps those operators.

Identifiers, error codes, dates and counts are filters and SQL.
Neither documents nor events are embedded (D86).

### Data model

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
| `search_events` | `POST /v1/search/events` | Events inside the filters, narrowed by keyword |
| `get_event` | `GET /v1/events/{id}?project=` | One event, by id |
| `get_file` | `GET /v1/files?project=&path=&offset=` | A window of an indexed file |
| `save_event` | `POST /v1/events` | Append an event; a missing required field is refused |
| `save_doc` | `POST /v1/docs/proposals` | A proposed document body and its diff; Git is never written |
| `event_stats` | `GET /v1/stats/events?project=&module=&since=` | SQL aggregates, including repeats per module |
| `kb_status` | `GET /v1/status?project=` | A snapshot for one project label |
| — | `POST /v1/ingest` | The HTTP face of `sillok ingest`. Not an MCP tool |

The names never change ([docs/plan.md](docs/plan.md) §5).
[docs/service-and-mcp.md](docs/service-and-mcp.md) owns them,
along with every field of every request and response.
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
| `BUSY` | 503 | Every request DB slot is taken. The request is refused at once, without waiting. The message is the fixed string `server busy` |
| `UNAVAILABLE` | 503 | The database could not be reached, or the connection was lost or ran out of time. The message says which: `database unreachable; nothing was written` or `database connection lost; a write may or may not have been saved` |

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
| `SILLOK_MIGRATION_DATABASE_URL` | empty | The migration runner's DSN, the table owner. Empty means the runner uses `DATABASE_URL`. When set, `DATABASE_URL` is the service role and is required — its default is not used (D80 · D97) |
| `SILLOK_HOST` | `127.0.0.1` | Bind host. The Compose api overrides it with `0.0.0.0` |
| `SILLOK_PORT` | `8080` | Bind port |
| `SILLOK_WORKSPACE` | `.` | The workspace root. One instance serves one workspace. It is lifted to the Git top level, and documents are read from the default branch's commits, not the working tree (D88) |
| `SILLOK_PROJECT` | empty | This instance's label. Empty means the `origin` name. Either way it is lowercased. `get_file`, `save_doc` and ingest open only this label (D89, D90, D108) |
| `SILLOK_AUTO_INGEST` | empty | `0` turns off what `sillok mcp` does in the background when it starts: fetch `origin`, then index the default branch's commit. The tools answer at once; the result is one stderr line (D90). The fetch is skipped when the repository's own Git config holds a setting Sillok does not know (D99). When the remote's default branch has changed, this clone's `origin/HEAD` is moved to it (D103) |
| `SILLOK_BEARER_TOKEN` | empty | Empty means local, unauthenticated mode. Set it to require `Authorization: Bearer` |

> The source of truth is ADR [D16](adr/0001-v1-stack-decisions.md) — if values differ, the ADR wins.

Under Compose, `.env` changes only `SILLOK_BEARER_TOKEN` and `POSTGRES_*`;
the other five are set by `docker-compose.yml` itself.
Secrets come from the environment only — see [.env.example](.env.example).
The plugin passes `SILLOK_DATABASE_URL` to its server as `DATABASE_URL`, so the `DATABASE_URL`
of the project you are working on is never used. Sillok itself does not read that name (D97).

## Security

| Layer | Control |
|---|---|
| Network | In Compose, only `127.0.0.1:8080` is published and Postgres stays on the internal network. The plugin publishes nothing and connects out to your Postgres; a Supabase host is verified with the bundled root certificate (D95) |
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
{"ok":true,"data":{"documents":0,"chunks":0,"events":1,"last_ingest_at":null,"last_run":null,"index_origin":null,"zero_hit_queries":0,"zero_hit_window_days":30,"software":{"version":"0.0.1","rules_version":5,"schema_version":10}}}
```

The healthcheck sends the token itself, so `up --wait` still passes.
Claude Code takes the header with `--header "Authorization: Bearer <token>"` on `claude mcp add`.

## Operations

### Back up the event ledger

Events are the only data Git cannot rebuild, so they are the only backup target.
The index is regenerated from Git by `sillok ingest`.
Backup, restore, restart and recovery steps are in [docs/operations.md](docs/operations.md).

### Serve another repository

A second repository, or a second PC, may share the same database
once every PC runs the same Sillok release with the order guard.
Each repository indexes under its own label, and the index only moves forward in commit order.
To keep a repository fully apart instead, replicate the **whole stack** —
its own database, tree and port.
Its recipe and backup are in [docs/operations.md](docs/operations.md#다른-저장소를-섬기는-스택).

### Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| The build fails resolving a host | The build sandbox has no proxy or DNS that the runtime has | See the section below |
| `up` fails with the port already allocated | Something else listens on `127.0.0.1:8080` | Stop it, or move Sillok with a local override whose `ports` carries `!override` — [docs/operations.md](docs/operations.md#다른-저장소를-섬기는-스택) shows one |
| An ingest run ends `failed` with no files seen | The tree has none of `docs/**`, `adr/**`, a root `README*` | Index a tree that has them. See [docs/operations.md](docs/operations.md) |
| Search returns `"results": []` | The label was never indexed, the last run left documents out, or no row matched enough of the query | Check the label and `last_run` with `kb_status`, then search again with the one word that matters most. If it is still empty, that is the correct answer |
| `422` with `host not allowed` | The request reached the api under a non-loopback name in local mode | Use `127.0.0.1` or `localhost`, or set a token for exposed mode |
| Claude Code shows `sillok` as failed to connect | `SILLOK_DATABASE_URL` is missing from the terminal that started it, or an update needs a migration the owner has not applied | Open a new terminal after setting it, or [apply the migration](docs/operations.md#공유-db-를-올릴-때-service-전용-pc). The reason is the `Server stderr` line in Claude Code's MCP log — on Windows under `%LOCALAPPDATA%\claude-cli-nodejs\Cache`, in `mcp-logs-plugin-sillok-sillok` |
| Every `sillok` tool answers `UNAVAILABLE` | The database could not be reached when the session started: no network, the database is off, or the password is wrong | Bring the network or database back and call again; the session does not need a restart. If the password was wrong, fix the variable and open a new terminal |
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
| `node scripts/check-layout.mjs` | The documentation gate. It reads code and config too, so a code-only change can fail it — the full list is [what the gate checks](docs/conventions.md#문서-게이트가-검사하는-것) |
| `node scripts/check-layout.test.mjs` | **Whether that gate actually bites.** It copies the repo to a temp directory and injects faults into the copy |
| `node scripts/check-index-parity.mjs` | Whether the gate's index list matches what ingest's scan picks up from the checked-out `HEAD` commit. Runs on the host with uv, no Docker, and writes nothing to the database |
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
| `.claude-plugin/` | The Claude Code plugin: marketplace entry, server command, skill folder |
| `migrations/` | Versioned raw SQL, applied before the server binds |
| `src/sillok/service.py` | The only door to the database. Validation lives here, not in DDL constraints |
| `src/sillok/api.py` | The HTTP adapter — the common envelope, the loopback host gate and the bearer gate. Holds no SQL |
| `src/sillok/mcp_server.py` | The eight MCP tools and their transport. Each calls the Service in-process |
| `src/sillok/ingest.py` | The walk, the hash and the chunker behind `sillok ingest` |
| `src/sillok/cli.py` | `sillok migrate` · `sillok serve` · `sillok ingest` · `sillok mcp` |
| `scripts/` | Documentation gate, its fault-injection harness, evidence collector, index-list parity check, stage-10 smoke and its fault injection |
| `.github/workflows/evidence.yml` | CI. Runs the evidence collector and nothing else |
| `.github/workflows/native.yml` | CI. Windows · macOS · Linux without Docker — full pytest on Postgres 17 and the native smoke (D91) |
| `scripts/native_smoke.py` | Native smoke: temp repo → `sillok ingest` → `sillok mcp` stdio tools and the auto-ingest line, then the same from the plugin manifest |
| `.github/assets/` | The images on this page |
| `tests/` | pytest |

## Documentation

The design documents are written in Korean.

The source of truth for what each file owns is the [document map](docs/conventions.md#문서-지도).
This table only says what each one is for.

| Document | What it is for |
|---|---|
| [docs/plan.md](docs/plan.md) | The implementation contract — start here |
| [adr/0001-v1-stack-decisions.md](adr/0001-v1-stack-decisions.md) | Settled decisions |
| [docs/conventions.md](docs/conventions.md) | How the documents are kept |
| [docs/spec.md](docs/spec.md) · [docs/data-model.md](docs/data-model.md) · [docs/service-and-mcp.md](docs/service-and-mcp.md) | Problem framing · schema · API and MCP contract |
| [docs/skills/sillok-storage/SKILL.md](docs/skills/sillok-storage/SKILL.md) | Deciding where a write goes — a document or an event |
| [docs/operations.md](docs/operations.md) | Operating procedures for the stack |
| [docs/open-questions.md](docs/open-questions.md) | Spec gaps |
| [AGENTS.md](AGENTS.md) | How a change ships |

**Documents beat code here.** If behaviour and the contract disagree, the code is wrong.

## Project status

| Area | State |
|---|---|
| Compose, migrations, FastAPI skeleton | Working |
| `POST /v1/events`, `GET /v1/stats/events`, `GET /v1/status` | Working |
| Search — `POST /v1/search/docs` and `/v1/search/events` | Working. Keyword only (D86) |
| `get_event`, `get_file`, `save_doc` | Working. `get_file` opens indexed rows only and answers with a 4000-character window; `save_doc` returns a proposal and never writes Git |
| Indexing — `sillok ingest` and `POST /v1/ingest` | Working. No embedding pass (D86) |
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
