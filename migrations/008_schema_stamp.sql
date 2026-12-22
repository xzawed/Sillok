-- 008: 스키마 도장 (D92)
--
-- DDL 정본은 docs/data-model.md 다. 이 파일은 그 SQL 을 실행할 뿐 두 번째 스키마 정의가 아니다.
--
-- 러너가 다 적용한 뒤 `version` 을 자기가 아는 가장 큰 마이그레이션 번호로 올린다 — 낮추지 않는다(`migrations.stamp`).
-- Service 전용 PC(D92 ③)는 적용하지 않고 이 값만 읽는다. 행은 하나다 — `id` 는 참만 받는 기본 키다.
-- 값을 넣는 문장을 여기 두지 않는다. 이 파일은 적용할 때마다 다시 돈다 (D17).

CREATE TABLE IF NOT EXISTS kb_schema (
  id       boolean PRIMARY KEY DEFAULT true CHECK (id),
  version  int NOT NULL
);

GRANT SELECT ON kb_schema TO sillok_service;
