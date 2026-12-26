---
title: Sillok 데이터 모델
doc_type: schema
status: current
module: null
---

# Sillok 데이터 모델

상위: [plan.md](plan.md) · [README](../README.md)

> 이 파일은 DDL과 컬럼 enum의 정본이다.
> `vector(1536)`·모델 ID·확장 목록의 정본은 [adr/0001-v1-stack-decisions.md](../adr/0001-v1-stack-decisions.md)다.

PostgreSQL 16+ , 확장: `vector`, `pg_trgm`.  
임베딩: **채우는 코드가 없다 (D86).** `embedding vector(1536)` 두 컬럼은 스키마에 남고 서비스가 읽거나 쓰지 않는다 — 검색은 키워드(`tsv`)만이다.
D86 이전에 채운 값이 있으면 그대로 남는다. 컬럼 · 확장 · 이미지는 **지우지 않는다 (D87)** — 옛 원장 덤프가 `embedding` 열을 싣는다.

문자셋: UTF-8. 검색 구성: 우선 `simple` (한국어·식별자 혼용).

## 확장

**테이블보다 먼저 실행한다.** `vector` 없이 `vector(1536)` 컬럼을 만들 수 없다.

```sql
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;
```

이미지에 확장 파일이 들어 있어도(`pgvector/pgvector:pg16` 등) `CREATE EXTENSION`은 DB마다 따로 필요하다.
적용 수단은 D17 — 버전 붙인 raw `.sql`을 `sillok serve` 기동 시 bind 전에 멱등 적용한다.
`001`이 확장, `002`가 아래 스키마, `007` 이 아래 권한이다. **마이그레이션 파일은 이 문서의 SQL을 실행할 뿐 두 번째 스키마 정의가 아니다.**
그 문장은 검사가 지킨다 — `tests/test_schema_contract.py` 가 아래 SQL 의 확장·컬럼 정의·표 제약·인덱스·역할·권한을
마이그레이션을 차례로 적용한 결과와 글자까지 대조하고(따옴표 밖의 공백만 접는다), `-- a | b` 꼴의 enum 주석을 코드의 집합과 대조한다.
인덱스의 예외는 `USING hnsw` 하나다 — 정본에는 있고 마이그레이션에는 없어야 한다 (D33).
CHECK 가 없으므로(D25) 집합의 주인은 코드다. 마이그레이션 뒤의 카탈로그는 같은 파일이 DB 에서 대조한다.

## 문서 헤더

Git 현재 문서의 인덱스 헤더. 원문은 Git.

```sql
CREATE TABLE kb_documents (
  id            bigserial PRIMARY KEY,
  project       text NOT NULL,
  repo          text NOT NULL DEFAULT '',
  path          text NOT NULL,
  doc_type      text NOT NULL DEFAULT 'other',
  -- adr | api | runbook | readme | schema | other
  module        text,
  status        text NOT NULL DEFAULT 'current',
  -- current | draft | superseded | stale
  title         text,
  commit_sha    text NOT NULL DEFAULT '',
  content_hash  text NOT NULL,
  source_mtime  timestamptz,
  indexed_at    timestamptz NOT NULL DEFAULT now(),
  token_count   int,
  rules_version int NOT NULL DEFAULT 0,  -- D71. 유도 규칙의 판. 006 이 더한다
  UNIQUE (project, repo, path)
);
```

`commit_sha` 는 그 행을 마지막으로 쓴 run 의 커밋이다 — 본문도 유도 규칙의 판도 바뀌지 않고 커밋이 새 커밋의 조상인 행은 옛 커밋을 그대로 갖는다 (D88 ④).
`get_file`·`save_doc` 은 행의 커밋에서 그 경로의 blob 을 읽는다. `source_mtime` 은 그 커밋의 committer 시각이다 (D88).
D88 이전에 쓴 행의 `commit_sha` 는 빈 문자열이고, `RULES_VERSION` 4 의 첫 run 이 스캔이 받아들인 행을 모두 다시 쓰며 채운다 (D71). 링크 · 서브모듈로 건너뛰어 남긴 행은 빈 채로 남는다 (D88 대가).

## 청크

```sql
CREATE TABLE kb_chunks (
  id            bigserial PRIMARY KEY,
  document_id   bigint NOT NULL REFERENCES kb_documents(id) ON DELETE CASCADE,
  chunk_idx     int NOT NULL,
  heading_path  text,
  content       text NOT NULL,
  embedding     vector(1536),  -- text-embedding-3-small
  tsv           tsvector GENERATED ALWAYS AS
                  (to_tsvector('simple', coalesce(heading_path,'') || ' ' || content)) STORED,
  token_count   int,
  UNIQUE (document_id, chunk_idx)
);
```

청크 경계의 정본은 **D30**이다 — 헤딩 우선, 블록 채우기로 소프트 상한 1200자, 하드 상한 4000자, overlap 없음.  
파일 단위로 옛 청크를 지우고 다시 넣는다.

## 이벤트 원장

```sql
CREATE TABLE kb_events (
  id                bigserial PRIMARY KEY,
  project           text NOT NULL,
  module            text,          -- 200자 이하 (D68 — 인덱스 행 한도 앞에서 서비스가 막는다)
  kind              text NOT NULL,
  -- success | failure | incident | decision
  title             text NOT NULL,
  summary           text NOT NULL,
  root_cause        text,          -- 2000자 이하 (D68 — 천장은 서비스가 건다, CHECK 없음 D25)
  resolution        text,          -- 2000자 이하 (D68)
  result            text NOT NULL,
  -- success | failure | partial | unknown
  severity          text,
  -- low | medium | high | critical
  occurred_at       timestamptz NOT NULL,
  resolved_at       timestamptz,
  source            text NOT NULL DEFAULT 'agent',
  -- manual | github_issue | markdown | agent  (서비스가 거절한다. CHECK 없음 D25)
  related_doc_path  text,          -- 200자 이하 (D68)
  payload           jsonb NOT NULL DEFAULT '{}'::jsonb,  -- 키 repeats · supersedes 는 앞의 사건의 id 다 (D113)
  embedding         vector(1536),  -- text-embedding-3-small, summary만. v1 은 채우지 않는다 (D34)
  created_at        timestamptz NOT NULL DEFAULT now(),
  created_by        text,          -- 200자 이하 (D68)
  tsv               tsvector GENERATED ALWAYS AS
                      (to_tsvector('simple',
                        coalesce(title,'')      || ' ' || coalesce(summary,'')    || ' ' ||
                        coalesce(root_cause,'') || ' ' || coalesce(resolution,''))) STORED
  -- D34. 네 필드를 전부 coalesce 로 감싼다 — 하나가 NULL 이면 tsv 가 통째로 NULL 이 된다.
);

CREATE INDEX kb_events_project_time ON kb_events (project, occurred_at DESC);
CREATE INDEX kb_events_filter ON kb_events (project, kind, result, module);
```

통계는 이 테이블의 필터 + `COUNT` / `AVG(resolved_at - occurred_at)` 로만 계산한다.

## 운영

```sql
CREATE TABLE kb_ingest_runs (
  id               bigserial PRIMARY KEY,
  project          text NOT NULL,
  started_at       timestamptz NOT NULL DEFAULT now(),
  finished_at      timestamptz,
  commit_sha       text,
  origin           text,       -- D102. 색인한 저장소의 `호스트/경로`. NULL 은 모름. 010 이 더한다
  files_seen       int,
  files_changed    int,
  files_deleted    int,        -- D30. 삭제는 files_changed 에 접지 않는다
  files_failed     int,        -- D98. 싣지 못한 문서 수. 009 가 더한다
  chunks_upserted  int,
  status           text NOT NULL DEFAULT 'running',
  -- running | ok | partial | failed  (D32. CHECK 를 걸지 않는다 — D25)
  failures         jsonb,      -- D98. [{"path", "reason"}] 의 앞 열둘. run 의 실패는 path 가 null
  error            text
);

CREATE TABLE kb_query_logs (
  id          bigserial PRIMARY KEY,
  created_at  timestamptz NOT NULL DEFAULT now(),
  project     text,
  client      text,       -- http | mcp  (D49. 얼굴이다. 전송은 구분하지 않는다)
  tool        text NOT NULL,
  -- search_docs | search_events  (D48. 검색 둘만 남긴다)
  query       text,       -- D49. search_events 가 질의 없이 불리면 NULL. D68 이후 행은 벗긴 2000자 이하
  filters     jsonb,      -- D49. 실제로 SQL 에 걸린 필터만. project·query·top_k 는 넣지 않는다
  hit_paths   text[],     -- D49. 문서는 결과 순서대로 중복을 접지 않고, 이벤트는 NULL
  hit_count   int,        -- D49. 돌려준 행 수. 고유 문서 수가 아니다
  latency_ms  int         -- D49. Service 진입부터 로그 쓰기 직전까지
);
```

`kb_ingest_runs.commit_sha` 는 그 run 이 읽은 커밋이다 (D88). 순서 가드가 건너뛴 ingest 는 행을 남기지 않는다 —
`skipped` 는 응답에만 있는 상태다 (D89).
`partial` 은 싣지 못한 문서가 있는 채 끝까지 간 run 이다 (D98). 이 저장소의 taxonomy 밖의 `doc_type`·`status` 는 실패가 아니다 —
다른 저장소가 적은 값이 `kb_documents` 에 그대로(표시형으로 64자까지) 들어간다.

## 인덱스

```sql
CREATE INDEX kb_chunks_hnsw
  ON kb_chunks USING hnsw (embedding vector_cosine_ops);
CREATE INDEX kb_chunks_tsv ON kb_chunks USING gin (tsv);
CREATE INDEX kb_docs_lookup ON kb_documents (project, doc_type, status, module);

CREATE INDEX kb_events_tsv ON kb_events USING gin (tsv);

CREATE INDEX kb_events_hnsw
  ON kb_events USING hnsw (embedding vector_cosine_ops);

CREATE INDEX kb_query_logs_project_time ON kb_query_logs (project, created_at DESC);
```

**v1 은 HNSW 를 만들지 않는다 (D33).** D86 이후로는 둘 다 쓸 길이 없다. 원래 `kb_chunks_hnsw` 는 *행이 적어서* 미룬 것이고,
`kb_events_hnsw` 는 **채울 값이 없어서**다 — v1 은 이벤트를 임베딩하지 않는다 (D34).
이유가 다르므로 다르게 적는다. 빈 컬럼에 인덱스가 있으면 벡터 갈래가 있다는 증거로 읽힌다.

`kb_query_logs_project_time` 은 `005` 가 만든다 (D51). `kb_status` 가 부를 때마다
`project` 로 좁혀 `hit_count = 0` 을 세는데 이 표에는 PK 말고 인덱스가 없었다.
D83 부터 그 집계는 최근 창만 세고 이 인덱스의 `created_at` 범위로 걷는다.

## 권한

D80. `api` 의 요청을 처리하는 연결은 이 묶음의 구성원이다 — 표의 주인이 아니다.
묶음은 로그인하지 않는다. `SILLOK_MIGRATION_DATABASE_URL` 이 있으면 러너가 `DATABASE_URL` 의 역할을 구성원으로 넣는다 —
그 역할은 묶음 말고 어떤 역할에도 들지 않고, 아무것의 주인도 아니고(큰 객체·제 기본 권한·임시 객체 말고), `CREATE` 가 없고, 원장 둘에 읽기·더하기 밖의 권한이 없어야 한다.
러너가 커밋 전에 잰다.

```sql
DO $$
BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'sillok_service') THEN
    CREATE ROLE sillok_service NOLOGIN;
  END IF;
END
$$;

GRANT SELECT, INSERT ON kb_events TO sillok_service;
GRANT SELECT, INSERT ON kb_query_logs TO sillok_service;
GRANT SELECT, INSERT, UPDATE ON kb_ingest_runs TO sillok_service;
GRANT SELECT, INSERT, UPDATE, DELETE ON kb_documents TO sillok_service;
GRANT SELECT, INSERT, UPDATE, DELETE ON kb_chunks TO sillok_service;
GRANT USAGE ON SEQUENCE kb_events_id_seq TO sillok_service;
GRANT USAGE ON SEQUENCE kb_query_logs_id_seq TO sillok_service;
GRANT USAGE ON SEQUENCE kb_ingest_runs_id_seq TO sillok_service;
GRANT USAGE ON SEQUENCE kb_documents_id_seq TO sillok_service;
GRANT USAGE ON SEQUENCE kb_chunks_id_seq TO sillok_service;
```

**원장(`kb_events`)과 질의 원장(`kb_query_logs`)에는 읽기와 더하기뿐이다** — 수정도 삭제도 하지 않는다는 D59·D51 을 DB 가 집행한다.
표를 더하면 권한도 여기와 마이그레이션에 더한다 — 검사가 표와 시리얼마다 권한이 있는지 본다.
권한을 **빼는** 변경은 이 SQL 을 고치는 것으로 되지 않는다 — `GRANT` 는 더하기만 하므로 `REVOKE` 문장이 따로 필요하다 (D80).

## 스키마 도장

D92. 러너가 다 적용한 뒤 `version` 을 자기가 아는 가장 큰 마이그레이션 번호로 올린다 — 낮추지 않는다.
`SILLOK_MIGRATION_DATABASE_URL` 없이 `sillok_service` 를 상속하는 역할로 뜨는 PC(Service 전용)는 적용하지 않고 이 값만 읽는다 —
제 번호보다 작거나 행이 없으면 `sillok migrate` 를 주인의 DSN 으로 돌리라며 멈춘다. 행은 하나다.

```sql
CREATE TABLE kb_schema (
  id       boolean PRIMARY KEY DEFAULT true CHECK (id),
  version  int NOT NULL
);

GRANT SELECT ON kb_schema TO sillok_service;
```

이미 있는 마이그레이션 파일은 만들어지는 스키마를 바꾸지 않고만 고친다 — 스키마를 바꾸는 변경은 새 번호로 온다 (D92 ⑦).

## 검색

문서: `tsv` 키워드 팔 하나이고 `score` 는 그 목록 위의 **RRF(`k=60`)** 다. 정의는 D33 · D86 · D96 · D111 · D112 가 소유한다.  
이벤트: 필터(project, kind, module, 기간) 안의 행만 내고, 찾는 것은 **키워드뿐**이다 — 낱말의 무게는 project 전체에서 센다 (D96).  
v1 은 이벤트를 임베딩하지 않는다 (D34).

식별자·에러코드·날짜·건수는 필터와 SQL 로 푼다.

## 삭제·갱신

- 문서 재색인: `(project, repo, path)` 단위로 청크 삭제 후 insert.
- 이벤트: v1은 **수정도 삭제도 하지 않는다** (D59). append-only 다 (D24) —
  수정 경로는 `repeat_causes`가 센 근거를 나중에 고쳐 쓰게 만든다. 정정은 그 자체가 이벤트다 — 앞의 사건의 id 를 `supersedes` 에 적는다 (D113).
- Git이 원본이므로 문서 인덱스는 언제든 지우고 다시 만들 수 있다. 이벤트는 Git에 없는 원장이므로 백업 대상이다.
- `kb_query_logs` 는 v1 에서 지우지 않고 **백업 대상도 아니다** (D51). 지식이 아니라 `plan.md` §9 의 마지막 완료 조건의 측정이다.
- 무엇을 어떻게 뜨는지는 [operations.md](operations.md)가 소유한다 (D54).
