"""도중에 죽은 검사가 남긴 것을 다음 실행이 지운다 (`leftovers.sweep`). DB 가 필요하다 (D16 · D22)."""

from __future__ import annotations

import secrets

import psycopg
import pytest
from psycopg import sql

from sillok import migrations

import leftovers
from dbcheck import DSN, needs_db

OWNER = psycopg.conninfo.conninfo_to_dict(DSN).get("user")

pytestmark = [needs_db]


@pytest.fixture
def clean(db):
    leftovers.sweep(DSN)
    yield db
    leftovers.sweep(DSN)


@pytest.fixture
def spare(clean):
    """방금 만든 빈 DB 의 DSN. `clean` 의 `sweep` 이 지운다."""
    name = f"sillok_test_old_{secrets.token_hex(4)}"
    clean.execute(f"CREATE DATABASE {name}")
    return psycopg.conninfo.make_conninfo(DSN, dbname=name)


def test_a_ledger_left_with_a_test_role_is_taken_back_not_dropped(clean, spare):
    """원장의 주인을 시험 역할로 바꾼 검사가 돌려놓기 전에 죽으면 다음 실행의 `DROP OWNED BY` 가 원장을 지웠다 (2026-12-25 실측).

    지금 그런 검사는 없지만, 새로 생기거나 옛 판이 같은 볼륨에서 돌면 다시 남는다. 원장의 주인을 바꾸는 시험은 임시 DB 에서만 한다."""
    migrations.apply(spare)
    clean.execute("CREATE ROLE sillok_test_stamp LOGIN")
    with psycopg.connect(spare, autocommit=True) as conn:
        conn.execute(
            "INSERT INTO kb_events (project, kind, title, summary, occurred_at, result)"
            " VALUES ('t_leftovers', 'success', 't', 's', now(), 'success')")
        conn.execute("ALTER TABLE public.kb_events OWNER TO sillok_test_stamp")
        leftovers.sweep(spare)
        assert conn.execute("SELECT count(*) FROM kb_events").fetchone() == (1,)
        assert conn.execute("SELECT pg_get_userbyid(relowner) FROM pg_class WHERE oid = 'public.kb_events'::regclass").fetchone() == (OWNER,)
    assert clean.execute("SELECT to_regrole('sillok_test_stamp') AS r").fetchone()["r"] is None


def test_a_ledger_outside_public_left_by_a_test_does_not_stop_every_run(clean):
    """세션을 시작하는 `migrations.apply` 가 거절해 손으로 지울 때까지 모든 DB 검사가 ERROR 였다 (2026-12-25 실측)."""
    clean.execute("CREATE SCHEMA sillok_test_stamp_stray")
    clean.execute("CREATE TABLE sillok_test_stamp_stray.kb_events (id int)")
    clean.execute("CREATE ROLE sillok_test_other LOGIN")
    clean.execute(sql.SQL("CREATE SCHEMA {} AUTHORIZATION sillok_test_other").format(sql.Identifier(OWNER)))
    clean.execute(sql.SQL("CREATE TABLE {}.kb_events (id int)").format(sql.Identifier(OWNER)))  # 주인을 넘기기 전에 죽었다
    with pytest.raises(migrations.MigrationFailed, match="public 밖에 원장 표가 있다"):
        migrations.apply(DSN)
    leftovers.sweep(DSN)
    migrations.apply(DSN)


def test_a_grant_the_bundle_handed_on_does_not_keep_the_role(clean):
    """묶음(`sillok_service`)이 준 권한은 주인의 `DROP OWNED BY` 가 걷지 못한다 — 역할이 남으면 러너가 매번 멈춘다 (D94 ③)."""
    clean.execute("CREATE ROLE sillok_test_foreign_anon NOLOGIN")
    clean.execute("GRANT SELECT ON kb_documents TO sillok_service WITH GRANT OPTION")
    clean.execute("SET ROLE sillok_service")
    clean.execute("GRANT SELECT ON kb_documents TO sillok_test_foreign_anon")
    clean.execute("RESET ROLE")
    leftovers.sweep(DSN)
    migrations.apply(DSN)
    assert clean.execute("SELECT to_regrole('sillok_test_foreign_anon') AS r").fetchone()["r"] is None


def test_a_grant_one_test_role_gave_another_does_not_keep_the_roles(clean):
    """ANON 을 먼저 지우려 하면 RELAY 가 준 권한이 남아 거절된다 — 러너보다 먼저 돌므로 여기서 멈추면 낫지 않는다 (PR #187 리뷰)."""
    for role in ("sillok_test_foreign_anon", "sillok_test_foreign_relay"):
        clean.execute(f"CREATE ROLE {role} NOLOGIN")
    clean.execute("GRANT SELECT ON kb_query_logs TO sillok_test_foreign_relay WITH GRANT OPTION")
    clean.execute("SET ROLE sillok_test_foreign_relay")
    clean.execute("GRANT SELECT ON kb_query_logs TO sillok_test_foreign_anon")
    clean.execute("RESET ROLE")
    leftovers.sweep(DSN)
    assert clean.execute("SELECT count(*) AS n FROM pg_roles WHERE rolname ~ '^sillok_test_foreign_'").fetchone()["n"] == 0


def test_a_database_without_the_ledger_reaches_the_runner(spare):
    """새 DB 와, 원장 표를 잃은 DB. 여기서 멈추면 표를 만들 러너에 닿지 못한다 (PR #187 리뷰)."""
    leftovers.sweep(spare)
    migrations.apply(spare)
    with psycopg.connect(spare, autocommit=True) as conn:
        conn.execute("DROP TABLE kb_events")
    leftovers.sweep(spare)
    migrations.apply(spare)


def test_a_leftover_someone_is_using_is_left_for_the_next_run(clean):
    """열린 트랜잭션이 쥔 표를 기다리다 멈추면 그 표와 무관한 검사까지 전부 ERROR 다 (PR #187 리뷰)."""
    clean.execute("CREATE TABLE public.t_mig_survivor (id int)")
    with psycopg.connect(DSN) as reader:
        reader.execute("SELECT * FROM public.t_mig_survivor")
        leftovers.sweep(DSN)
        assert clean.execute("SELECT to_regclass('public.t_mig_survivor') IS NOT NULL AS kept").fetchone()["kept"]
    leftovers.sweep(DSN)
    assert clean.execute("SELECT to_regclass('public.t_mig_survivor') IS NULL AS gone").fetchone()["gone"]
