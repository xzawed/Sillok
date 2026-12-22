-- 007: Service 의 권한 묶음 (D80)
--
-- DDL 정본은 docs/data-model.md 다. 이 파일은 그 SQL 을 실행할 뿐 두 번째 스키마 정의가 아니다.
--
-- `sillok_service` 는 로그인하지 않는다. `SILLOK_MIGRATION_DATABASE_URL` 이 있으면 러너가 `DATABASE_URL` 의 역할을
-- 이 묶음의 구성원으로 넣는다(`migrations.grant_service`). 그 변수가 비면 이 묶음에 구성원이 없고 아무것도 바꾸지 않는다.
-- **원장(`kb_events`)에는 읽기와 더하기뿐이다** — 수정도 삭제도 하지 않는다는 D59 를 DB 가 집행한다.
-- `kb_query_logs` 도 지우지 않는다 (D51). 문서 인덱스는 재색인이 지우고 다시 만든다 (D9).
--
-- 역할을 처음 만들 때만 CREATEROLE 이 든다 — `001` 의 확장처럼 이미 있으면 권한이 들지 않는다.
-- 표를 더하는 마이그레이션은 그 파일에 권한도 더한다(`008` 처럼) — 이미 있는 파일은 만드는 것을 바꾸지 않는다 (D92 ⑦).
-- 빠뜨리면 `api` 가 그 표에서 permission denied 로 시끄럽게 죽는다.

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
