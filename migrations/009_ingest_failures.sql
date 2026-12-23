-- 009: 싣지 못한 문서와 그 사유 (D98)
--
-- DDL 정본은 docs/data-model.md 다. 이 파일은 그 SQL 을 실행할 뿐 두 번째 스키마 정의가 아니다.
--
-- 문서 하나의 실패는 run 을 멈추지 않는다 — run 은 `partial` 로 끝나고 무엇이 왜 빠졌는지가 여기 남는다.
-- `failures` 는 `[{"path", "reason"}]` 의 앞 몇 개이고 사유는 닫힌 코드다. `path` 가 null 인 항목은 run 자체의 실패다.
-- 사람이 읽는 문구는 지금처럼 `error` 에 있고 HTTP · MCP 에는 싣지 않는다 (D32) — `kb_status` 는 수와 사유 코드만 싣는다.
--
-- DO 블록으로 감싼 이유는 003 의 머리 주석이다 (D81).

DO $$
BEGIN
  IF NOT EXISTS (SELECT FROM pg_attribute WHERE attrelid = 'public.kb_ingest_runs'::regclass
                 AND attname = 'files_failed' AND NOT attisdropped) THEN
    ALTER TABLE kb_ingest_runs ADD COLUMN IF NOT EXISTS files_failed int;
  END IF;
END
$$;

DO $$
BEGIN
  IF NOT EXISTS (SELECT FROM pg_attribute WHERE attrelid = 'public.kb_ingest_runs'::regclass
                 AND attname = 'failures' AND NOT attisdropped) THEN
    ALTER TABLE kb_ingest_runs ADD COLUMN IF NOT EXISTS failures jsonb;
  END IF;
END
$$;
