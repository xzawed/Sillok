"""D94 — 러너는 파일마다 그 트랜잭션 안에서 `kb_` 표·시퀀스의 남의 권한을 걷는다.

`DSN` 은 표의 주인이다. 남은 `sillok_test_foreign_*` 역할이고 검사마다 만들고 지운다(역할은 클러스터의 것이다).
Supabase 의 기본 권한(`postgres` 가 만드는 표에 `anon` 등에게 전부)을 같은 꼴로 만들어 잰다.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import psycopg
import pytest
from psycopg import sql

from sillok import migrations

from dbcheck import DSN, needs_db

pytestmark = needs_db

ANON = "sillok_test_foreign_anon"
RELAY = "sillok_test_foreign_relay"
COLUMN = "sillok_test_foreign_column"  # 컬럼 권한만 가진다 — 표의 ACL 에는 없다
PROBE = "kb_zz_d94_probe"


def owner(statement, params=()):
    with psycopg.connect(DSN, autocommit=True) as conn:
        cur = conn.execute(statement, params)
        return cur.fetchall() if cur.description else []


def foreign():
    with psycopg.connect(DSN) as conn:
        return migrations._foreign_grants(conn)


def drop_all():
    owner(sql.SQL("DROP TABLE IF EXISTS {}").format(sql.Identifier(PROBE)))
    for name in (RELAY, ANON, COLUMN):
        if owner("SELECT 1 FROM pg_roles WHERE rolname = %s", (name,)):
            owner(sql.SQL("ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON TABLES FROM {}").format(sql.Identifier(name)))
            owner(sql.SQL("ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON SEQUENCES FROM {}").format(sql.Identifier(name)))
            owner(sql.SQL("DROP OWNED BY {} CASCADE").format(sql.Identifier(name)))
            owner(sql.SQL("DROP ROLE {}").format(sql.Identifier(name)))


@pytest.fixture
def roles():
    migrations.apply(DSN)
    drop_all()
    owner(sql.SQL("CREATE ROLE {} NOLOGIN").format(sql.Identifier(ANON)))
    owner(sql.SQL("CREATE ROLE {} NOLOGIN").format(sql.Identifier(RELAY)))
    owner(sql.SQL("CREATE ROLE {} NOLOGIN").format(sql.Identifier(COLUMN)))
    yield
    drop_all()
    migrations.apply(DSN)


def service_grants():
    return owner(
        """
        SELECT c.relname, p.privilege_type FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
        CROSS JOIN LATERAL aclexplode(c.relacl) p
        WHERE n.nspname = 'public' AND c.relname LIKE 'kb\\_%%' AND p.grantee = 'sillok_service'::regrole
        ORDER BY 1, 2
        """
    )


def test_foreign_table_column_sequence_and_chained_grants_are_revoked(roles, caplog):
    before = service_grants()
    owner(sql.SQL("GRANT SELECT ON kb_events TO PUBLIC"))
    owner(sql.SQL("GRANT DELETE, TRUNCATE ON kb_events TO {}").format(sql.Identifier(ANON)))
    owner(sql.SQL("GRANT UPDATE (title) ON kb_documents TO {}").format(sql.Identifier(COLUMN)))  # 컬럼 권한만
    owner(sql.SQL("GRANT USAGE ON SEQUENCE kb_events_id_seq TO {}").format(sql.Identifier(ANON)))
    # 받은 이가 다시 준 사슬 — 주인이 RELAY 의 권한만 걷으면 `dependent privileges exist` 다(PG17 실측)
    owner(sql.SQL("GRANT SELECT ON kb_query_logs TO {} WITH GRANT OPTION").format(sql.Identifier(RELAY)))
    owner(sql.SQL("SET ROLE {}; GRANT SELECT ON kb_query_logs TO {}").format(sql.Identifier(RELAY), sql.Identifier(ANON)))
    assert {rel for rel, _, _ in foreign()} == {"kb_documents", "kb_events", "kb_events_id_seq", "kb_query_logs"}

    with caplog.at_level("INFO", logger="sillok.migrations"):
        migrations.apply(DSN)

    assert foreign() == []
    assert not owner("SELECT 1 FROM pg_attribute WHERE attrelid = 'kb_documents'::regclass AND attacl IS NOT NULL")
    assert service_grants() == before  # 묶음의 권한은 걷지 않는다 (D94 ⑤)
    assert any("권한을 걷었다 kb_events" in r.getMessage() for r in caplog.records)


def test_nothing_to_revoke_issues_no_statement(roles, caplog):
    """D81 — 걷을 것이 없으면 REVOKE 를 내지 않는다."""
    with caplog.at_level("INFO", logger="sillok.migrations"):
        migrations.apply(DSN)
    assert not [r for r in caplog.records if "권한을 걷었다" in r.getMessage()]


def test_new_table_never_commits_with_default_privilege_grants(roles, tmp_path: Path):
    """D94 ① — 파일의 트랜잭션 안이다. 기본 권한이 남에게 준 표를 만든 파일이 커밋되면 그 순간 이미 걷혀 있다.
    다음 파일이 실패해 마지막 확인(③)이 돌지 않아도 그렇다 — 끝에 한 번 걷는 구현이면 여기서 남는다."""
    owner(sql.SQL("ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON TABLES TO {}").format(sql.Identifier(ANON)))
    owner(sql.SQL("ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON SEQUENCES TO {}").format(sql.Identifier(ANON)))
    probe_dir = tmp_path / "migrations"
    shutil.copytree(migrations.DEFAULT_MIGRATIONS_DIR, probe_dir)
    last = max(m.version for m in migrations.discover(probe_dir))
    (probe_dir / f"{last + 1:03d}_probe.sql").write_text(
        f"CREATE TABLE {PROBE} (id bigserial PRIMARY KEY, note text);\n", encoding="utf-8", newline="\n"
    )
    (probe_dir / f"{last + 2:03d}_boom.sql").write_text("SELECT 1 / 0;\n", encoding="utf-8", newline="\n")

    with pytest.raises(migrations.MigrationFailed, match="_boom.sql"):
        migrations.apply(DSN, probe_dir)

    assert owner("SELECT 1 FROM pg_class WHERE relname = %s", (PROBE,))  # 앞 파일은 커밋됐다
    assert [rel for rel, _, _ in foreign() if rel.startswith(PROBE)] == []


def test_grant_the_owner_cannot_revoke_stops_the_runner(roles):
    """D94 ③ — 걷고도 남으면 멈춘다. 주인이 아닌 grantor(묶음이 GRANT OPTION 으로 준 것)는 주인의 REVOKE 가 닿지 않는다."""
    owner(sql.SQL("GRANT SELECT ON kb_documents TO sillok_service WITH GRANT OPTION"))
    try:
        owner(sql.SQL("SET ROLE sillok_service; GRANT SELECT ON kb_documents TO {}").format(sql.Identifier(ANON)))
        with pytest.raises(migrations.MigrationFailed, match=r"kb_documents → .*sillok_test_foreign_anon.*\(D94\)"):
            migrations.apply(DSN)
    finally:
        owner(sql.SQL("REVOKE GRANT OPTION FOR SELECT ON kb_documents FROM sillok_service CASCADE"))


UPPER = "PUBLIC"  # 역할 이름 — 키워드 PUBLIC(받은 이 0)과 다른 것이다


def test_a_role_literally_named_public_is_revoked_by_oid(roles):
    """PR #167 리뷰 — 받은 이를 이름으로 가르면 `"PUBLIC"` 역할을 키워드 `PUBLIC` 으로 걷어 그 권한이 남고, 적용이 매번
    `MigrationFailed` 로 끝났다. oid 로 가른다."""
    try:
        owner(sql.SQL("CREATE ROLE {} NOLOGIN").format(sql.Identifier(UPPER)))
    except psycopg.errors.ReservedName:
        pytest.skip("이 서버는 그 이름을 받지 않는다")
    try:
        owner(sql.SQL("GRANT SELECT ON kb_events TO {}").format(sql.Identifier(UPPER)))
        migrations.apply(DSN)
        assert [rel for rel, _, _ in foreign()] == []
    finally:
        owner(sql.SQL("DROP OWNED BY {} CASCADE").format(sql.Identifier(UPPER)))
        owner(sql.SQL("DROP ROLE {}").format(sql.Identifier(UPPER)))


def test_a_dropped_column_s_grant_does_not_stop_the_runner(roles):
    """PR #167 리뷰 — 지운 컬럼은 표 단위 `REVOKE ALL` 이 건너뛴다. 그 컬럼의 ACL 을 세면 영영 남는다."""
    owner(sql.SQL("CREATE TABLE {} (id int, gone int)").format(sql.Identifier(PROBE)))
    owner(sql.SQL("GRANT SELECT (gone) ON {} TO {}").format(sql.Identifier(PROBE), sql.Identifier(COLUMN)))
    owner(sql.SQL("ALTER TABLE {} DROP COLUMN gone").format(sql.Identifier(PROBE)))
    migrations.apply(DSN)
    assert [rel for rel, _, _ in foreign() if rel.startswith(PROBE)] == []
