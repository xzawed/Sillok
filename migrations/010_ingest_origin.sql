-- 010: 색인이 실린 저장소 (D102)
--
-- DDL 정본은 docs/data-model.md 다. 이 파일은 그 SQL 을 실행할 뿐 두 번째 스키마 정의가 아니다.
--
-- 라벨은 `origin` 의 이름일 뿐이라 이름이 같은 다른 저장소나 포크와 겹친다. run 마다 `origin` 의 호스트와 경로를 적어 두고
-- 순서 가드가 비교한다. NULL 은 모른다는 뜻이다 — 원격이 없거나, PC 의 경로이거나, 이 컬럼 전의 run 이다.
--
-- DO 블록으로 감싼 이유는 003 의 머리 주석이다 (D81).

DO $$
BEGIN
  IF NOT EXISTS (SELECT FROM pg_attribute WHERE attrelid = 'public.kb_ingest_runs'::regclass
                 AND attname = 'origin' AND NOT attisdropped) THEN
    ALTER TABLE kb_ingest_runs ADD COLUMN IF NOT EXISTS origin text;
  END IF;
END
$$;
