<div align="center">

# Sillok · 실록

**A local knowledge ledger: current truth in Git, what happened in Postgres.
The agent gets a few rows, not the files.**

[![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16%20%2B%20pgvector-4169E1?logo=postgresql&logoColor=white)](https://github.com/pgvector/pgvector)
[![Docker Compose](https://img.shields.io/badge/Docker%20Compose-2496ED?logo=docker&logoColor=white)](https://docs.docker.com/compose/)
[![uv](https://img.shields.io/badge/uv-managed-DE5FE9?logo=astral&logoColor=white)](https://docs.astral.sh/uv/)
[![MCP](https://img.shields.io/badge/MCP-stdio%20%2B%20HTTP-000000?logo=modelcontextprotocol&logoColor=white)](https://modelcontextprotocol.io/)
[![License: Apache-2.0](https://img.shields.io/badge/License-Apache--2.0-blue)](LICENSE)

A personal tool that happens to be public — no support, no compatibility promise.

[한국어 README](README.ko.md) · this English page is canonical; the Korean one is a copy (D27)

</div>

---

## What it is

Sillok is a small, opinionated store. You point it at one Git working tree.
It keeps a project's **rules** and its **history** in separate places, on purpose —
so a wiki never turns into a log. It is **not** a RAG platform.

- **Git** holds current truth: one latest version, written in the present tense.
- **Postgres** holds the event ledger plus a search index over the Git documents.
- **An agent** reaches both through a narrow tool surface that returns rows, never a whole file.
  `get_file` is a window into one indexed path, not a dump.

The point is that **token cost per query stays roughly flat as the corpus grows** —
the agent is sent a handful of rows, not the matching files.
Returning "all the relevant documents" is treated as a design violation, not a feature.

## Why

| Symptom | What Sillok does |
|---|---|
| The wiki becomes a log | Norms go to Git, "what happened when" goes to an event ledger. There is no path that mixes them |
| The model reads a huge file and gets it wrong | Tools return **rows**, not documents |
| You cannot count incidents or repeats from prose | Events are aggregated in SQL. `repeat_causes` counts recurring causes |

## The tools

| Tool | Purpose |
|---|---|
| `search_docs` | Ranked document rows for a query |
| `search_events` | Events — filtered first, then keyword |
| `get_event` | One event, by id |
| `get_file` | A window of an indexed file |
| `save_event` | Append an event; a missing required field is refused |
| `save_doc` | A proposed document body; Git is never written |
| `event_stats` | SQL aggregates, including repeats per module |
| `kb_status` | A snapshot for one project label |

An agent reaches these eight over MCP (Model Context Protocol); each one also has an HTTP face.
The names are fixed in [docs/plan.md](docs/plan.md) §5, and the request and response JSON is in
[docs/service-and-mcp.md](docs/service-and-mcp.md).
Indexing is not one of the eight. The operator entry point is `sillok ingest`.

## Quick start

The examples below use HTTP. An agent reaches the same functions over MCP.
Events here use the label `demo` and indexing uses `sillok` — two labels on the ledger,
not directories, and they do not have to match.

Requires Docker. Nothing else — the API container carries its own Python.
The first `up` builds that image, so the build sandbox has to reach PyPI, Docker Hub and `ghcr.io`.
The API runs as a non-root user.
On Linux that means any tree it mounts has to be readable by other users.
Files need `o+r` and directories `o+rx`.

The shell examples below are POSIX — Git Bash, WSL, macOS, Linux.
They do not run as written in Windows PowerShell, which aliases `curl` to `Invoke-WebRequest`
and mangles the quoting of a JSON body on its way to `curl.exe`.

```bash
docker compose up -d --wait
curl -s "http://127.0.0.1:8080/v1/status?project=demo"
```

Only `8080` is published.
Postgres stays on the internal network, so nothing reaches the database except the service itself.

```json
{ "ok": true, "data": { "documents": 0, "chunks": 0, "events": 0, "last_ingest_at": null,
                        "zero_hit_queries": 0, "chunks_without_embedding": 0 } }
```

### Events are rejected, not filled in

Six fields are required. A request missing any of them is **not stored**.

```bash
curl -s -X POST http://127.0.0.1:8080/v1/events \
  -H 'Content-Type: application/json' -d '{"project":"demo"}'
```

```json
{ "ok": false, "error": { "code": "VALIDATION",
  "message": "missing required field: kind, title, summary, occurred_at, result" } }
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
done
```

Four calls, four envelopes. Ids start at 1 on an empty database and increment.

```json
{ "ok": true, "data": { "id": 1 } }
{ "ok": true, "data": { "id": 2 } }
{ "ok": true, "data": { "id": 3 } }
{ "ok": true, "data": { "id": 4 } }
```

Success or failure, **every `/v1` body the app sends is the same envelope.**
Framework defaults never leak through.

### Repeats are counted per module

The same `root_cause` in a different module is a different repeat.
Collapsing them would report **four recurrences that never happened**.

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

Statistics **never use vectors** — filters plus `COUNT` / `AVG` only.
Unresolved events are excluded from the average,
so an all-unresolved window returns `null` rather than `0`.
`by_*` are JSON objects; key order is not guaranteed.

### Events survive only in Postgres

Those four events live only in Postgres. Git cannot rebuild them.
`docker compose down -v` deletes the volume and the ledger with it.
Backup, restore and restart are in [docs/operations.md](docs/operations.md).

### Indexing uses a label, not a path

The examples above write events under `demo`. Documents are a separate step:

```bash
docker compose exec api sillok ingest --project sillok
```

`--project` is a **label on the ledger**, not a directory.
One instance serves one workspace, and the indexed paths are always the same three —
`docs/**`, a root `README*`, and `adr/**`.
A tree without them gives a run that ends `failed` with no files seen.

Search, `get_file` and statistics all take the same label.
Searching or counting a label you never indexed returns an empty result,
and that is the correct answer.
`get_file` names one path, so it answers `NOT_FOUND` instead.

### Search returns rows

The index is on `sillok`. Ask for one row:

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

An install without `OPENAI_API_KEY` — this example — ranks by keyword.
`score` is not a similarity; it is only comparable inside this response, and a key changes it.
`excerpt` is shortened here for page width — that `…` is the page's, not the service's.
The service clips at 800 characters.
`excerpt` begins with the heading path — that is what the service returns, not a duplicate.
`commit_sha` is empty for all of v1. The remaining fields are in
[docs/service-and-mcp.md](docs/service-and-mcp.md).

## How it works

```text
[1] PostgreSQL + pgvector   kb_documents · kb_chunks · kb_events · logs
[2] Knowledge Service       FastAPI. The only door to the database
[3] Access                  MCP tools · Skill (the storage decision tree) · JSON status API
```

Layers 1 and 2 are the running parts. Layer 3 is how you reach them —
the JSON API and the eight MCP tools.

- **The only code that talks to the database is the Service.**
  A human UI goes through the HTTP API;
  the MCP tools and the CLI call the same functions in-process.
  What is forbidden is a second SQL layer anywhere.
- **Embeddings are optional by design.** Without `OPENAI_API_KEY` the `embedding` column
  stays NULL and document search uses keyword matching only. Event search is keywords only
  either way — v1 does not embed events.
  A key turns vector search on; without one the merge runs over the keyword list alone.
  To turn it on, copy `.env.example` to `.env`, set `OPENAI_API_KEY`,
  and run `up` again so the api container is recreated.
  Chunks already indexed keep their NULL embeddings until an ingest run backfills them,
  so index again after that.
- **Secrets come from the environment only.** See [.env.example](.env.example).

### Pointing an agent at it

The eight tools are reached over one HTTP entrance — `POST http://127.0.0.1:8080/mcp`,
the same process as `serve`, so the stack has to be up — or over stdio:

```bash
# a separate process; keep -T so the pipe stays a pipe
docker compose exec -T api sillok mcp
```

On stdio, **stdout carries the protocol and nothing else**; startup logs go to stderr.
Either entrance speaks both MCP generations — the `initialize` handshake and
2026-07-28's per-request form, found through `server/discover` — and advertises the tools only.
Every tool takes the `project` label.
Point the agent at it after the ingest run finishes.
Until then do not treat the index as complete.

## Status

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
| [docs/open-questions.md](docs/open-questions.md) | What has no answer yet |
| [AGENTS.md](AGENTS.md) | How a change ships, and what counts as evidence |

**Documents beat code here.** If behaviour and the contract disagree, the code is wrong.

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
| `uv run pytest -q` | Host tests. Database tests are skipped |
| `docker compose --profile test run --rm test` | Everything, including database tests, with `5432` still closed |

Seeing `skip 0` on the host means the port override is on — it is a signal, not a better result.
The committed Compose file does not publish `5432`;
copy `compose.override.example.yml` if you need to reach the database from the host.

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

Serving a second repository means replicating the **whole stack** — its own database, tree and port.

<details>
<summary>Bringing up a stack for another repository</summary>

The committed Compose file is never edited. Point it at the other tree with a local override:

```yaml
services:
  api:
    ports: !override
      - "127.0.0.1:8090:8080"
    volumes: !override
      - /absolute/path/to/other-repo:/workspace:ro
```

```bash
docker compose -p other-repo \
  -f /path/to/sillok/docker-compose.yml \
  -f other-repo.override.yml \
  up -d --wait
```

`!override` is load-bearing. Compose **appends** to `ports` and `volumes` instead of replacing them,
so without it the committed `127.0.0.1:8080` survives and the port is already taken.

Naming any `-f` also turns off the automatic pickup of `compose.override.yml`.
That file is a machine-local exception, not part of this recipe —
adding it to the chain applies it to the whole stack, `db` included,
and naming a path that does not exist makes Compose refuse to start at all.

`-p` gives the stack its own network, volume and database.
That separation, not the label, is what keeps the two apart.
Its search, files, statistics and MCP entrance answer for that tree
while the first stack carries on untouched.

To back up or restore that stack, export `COMPOSE_PROJECT_NAME` and `COMPOSE_FILE` first.
The runbook blocks then follow that stack — see [docs/operations.md](docs/operations.md).

</details>

## Project layout

| Path | Role |
|---|---|
| `docker-compose.yml` · `Dockerfile` | `db` + `api`. A `test` service sits behind a Compose profile |
| `migrations/` | Versioned raw SQL, applied before the server binds |
| `src/sillok/service.py` | The only door to the database. Validation lives here, not in DDL constraints |
| `src/sillok/api.py` | The HTTP adapter — the common envelope, the loopback host gate and the bearer gate. Holds no SQL |
| `src/sillok/cli.py` | `sillok migrate` · `sillok serve` · `sillok ingest` · `sillok mcp` |
| `scripts/` | Documentation gate, its fault-injection harness, evidence collector, index-list parity check, stage-10 smoke and its fault injection |
| `.github/workflows/evidence.yml` | CI. Runs the evidence collector and nothing else |
| `tests/` | pytest |

## License

[Apache-2.0](LICENSE).

This is a **personal tool** that happens to be public. There is no contribution process,
no issue template, and no backward-compatibility promise.
