"""D92 — 스키마 도장과 Service 전용. 주인이 적용하고 도장을 찍으면, Service 의 DSN 하나만 든 PC 는 적용하지 않고 잰다.

`DSN` 은 표의 주인이다. Service 의 역할은 `sillok_test_stamp*` 이고 검사마다 만들고 지운다(역할은 클러스터의 것이다).
도장을 낮추거나 지운 검사는 끝에 되돌린다 — 다른 파일의 검사가 같은 DB 를 쓴다.
"""

from __future__ import annotations

import secrets

import psycopg
import psycopg.conninfo
import pytest
from psycopg import sql

from sillok import migrations

from dbcheck import DSN, needs_db

pytestmark = needs_db

ROLE = "sillok_test_stamp"
OTHER = "sillok_test_stamp_other"
OWNER = psycopg.conninfo.conninfo_to_dict(DSN).get("user")
LATEST = migrations.latest_version()


def owner(statement: str | sql.Composable, params: tuple = ()) -> list[tuple]:
    with psycopg.connect(DSN, autocommit=True) as conn:
        cur = conn.execute(statement, params)
        return cur.fetchall() if cur.description else []


def drop(*names: str) -> None:
    for name in names:
        if owner("SELECT 1 FROM pg_roles WHERE rolname = %s", (name,)):
            owner(sql.SQL("DROP OWNED BY {}").format(sql.Identifier(name)))
            owner(sql.SQL("DROP ROLE {}").format(sql.Identifier(name)))


def set_stamp(version: int | None) -> None:
    owner("DELETE FROM kb_schema")
    if version is not None:
        owner("INSERT INTO kb_schema (id, version) VALUES (true, %s)", (version,))


@pytest.fixture
def svc():
    """주인이 적용하고 넣고 도장을 찍은 뒤의 Service 의 DSN — 운영자의 업그레이드 한 번이 끝난 상태다."""
    migrations.apply(DSN)
    drop(ROLE, OTHER)
    password = secrets.token_urlsafe(18)
    owner(sql.SQL("CREATE ROLE {} LOGIN PASSWORD {}").format(sql.Identifier(ROLE), sql.Literal(password)))
    dsn = psycopg.conninfo.make_conninfo(DSN, user=ROLE, password=password)
    migrations.grant_service(DSN, dsn)
    migrations.stamp(DSN, LATEST)
    yield dsn
    set_stamp(LATEST)
    owner("DROP SCHEMA IF EXISTS sillok_test_stamp_stray CASCADE")
    for stmt in (
        "REVOKE DELETE ON kb_ingest_runs FROM sillok_service",
        "REVOKE UPDATE ON kb_schema FROM sillok_service",
        "REVOKE UPDATE (version) ON kb_schema FROM sillok_service",
        "REVOKE UPDATE ON SEQUENCE kb_events_id_seq FROM sillok_service",
        "REVOKE GRANT OPTION FOR SELECT ON kb_events FROM sillok_service CASCADE",
    ):
        owner(stmt)
    drop(ROLE, OTHER)


def test_the_stamp_only_goes_up_and_stays_one_row():
    """D92 ② — 문장 하나의 `GREATEST`. 옛 판의 러너가 뒤에 돌아도 내려가지 않는다."""
    migrations.apply(DSN)
    try:
        set_stamp(None)
        assert migrations.stamp(DSN, LATEST) == LATEST
        assert migrations.stamp(DSN, LATEST - 3) == LATEST
        assert migrations.stamp(DSN, LATEST + 2) == LATEST + 2
        assert owner("SELECT id, version FROM kb_schema") == [(True, LATEST + 2)]
        with pytest.raises(psycopg.errors.CheckViolation):
            owner("INSERT INTO kb_schema (id, version) VALUES (false, 1)")
    finally:
        set_stamp(LATEST)


def test_the_owner_is_not_service_only_and_the_service_role_is(svc):
    assert migrations.service_only(DSN) is False  # superuser 이자 주인 — D80 그대로 적용한다
    assert migrations.service_only(svc) is True


def test_a_clean_service_role_passes_and_reads_the_stamp(svc):
    assert migrations.check_service_only(svc) == LATEST


def test_a_higher_stamp_starts_and_a_lower_or_missing_one_stops(svc):
    set_stamp(LATEST + 1)
    assert migrations.check_service_only(svc) == LATEST + 1  # 이 PC 가 뒤처졌다 — 새 표는 IF NOT EXISTS 의 바깥이다
    set_stamp(LATEST - 1)
    with pytest.raises(migrations.SchemaStale, match="sillok migrate"):
        migrations.check_service_only(svc)
    set_stamp(None)
    with pytest.raises(migrations.SchemaStale, match="도장이 없다"):
        migrations.check_service_only(svc)


def test_the_service_role_cannot_write_the_stamp(svc):
    with psycopg.connect(svc) as conn, pytest.raises(psycopg.errors.InsufficientPrivilege):
        conn.execute("UPDATE kb_schema SET version = 0")


@pytest.mark.parametrize(
    ("grant", "named"),
    [
        ("GRANT DELETE ON kb_ingest_runs TO sillok_service", "kb_ingest_runs DELETE"),  # 원장 둘 밖의 표 (Grok 2차)
        ("GRANT UPDATE ON kb_schema TO sillok_service", "kb_schema UPDATE"),  # 도장을 내려 모든 PC 를 세운다
        ("GRANT UPDATE (version) ON kb_schema TO sillok_service", "kb_schema UPDATE"),  # 컬럼 권한도
        # 6차 리뷰 — 선언 안의 권한이라도 남에게 줄 권리는 선언 밖이다(원장을 anon 에 열 수 있다)
        ("GRANT SELECT ON kb_events TO sillok_service WITH GRANT OPTION", "kb_events SELECT WITH GRANT OPTION"),
    ],
)
def test_a_privilege_beyond_the_migrations_stops_the_start(svc, grant, named):
    owner(grant)
    with pytest.raises(migrations.RoleRefused, match=named):
        migrations.check_service_only(svc)


def test_a_service_role_that_inherits_the_owner_stays_service_only_and_stops(svc):
    """PR #166 2차 리뷰 — 주인을 상속하게 된 Service 의 역할이 적용 쪽으로 빠지지 않는다. Service 전용으로 남아 멈춘다."""
    owner(sql.SQL("GRANT {} TO {}").format(sql.Identifier(OWNER), sql.Identifier(ROLE)))
    assert migrations.service_only(svc) is True
    with pytest.raises(migrations.RoleRefused, match=OWNER):
        migrations.check_service_only(svc)


def test_a_foreign_grant_left_on_a_kb_table_stops_the_start(svc):
    """D94 — 걷은 뒤에 생긴 남의 권한은 다음 적용까지 남는다. Service 전용 PC 가 뜰 때 잰다 (D92 ④)."""
    owner(sql.SQL("CREATE ROLE {}").format(sql.Identifier(OTHER)))
    owner(sql.SQL("GRANT SELECT ON kb_chunks TO {}").format(sql.Identifier(OTHER)))
    with pytest.raises(migrations.RoleRefused, match=OTHER):
        migrations.check_service_only(svc)


def test_a_newer_version_s_grants_do_not_stop_an_older_pc(svc):
    """3차 리뷰 — 새 판이 새 표를 만들고 묶음에 권한을 주면, 도장이 더 큰 동안 옛 판의 PC 는 그 권한을 모른 채 뜬다."""
    owner("CREATE TABLE IF NOT EXISTS kb_zz_newer (id int)")
    try:
        owner("GRANT SELECT, INSERT ON kb_zz_newer TO sillok_service")
        set_stamp(LATEST + 1)
        assert migrations.check_service_only(svc) == LATEST + 1
        owner("GRANT UPDATE ON kb_schema TO sillok_service")  # 도장 표는 그래도 본다
        with pytest.raises(migrations.RoleRefused, match="kb_schema UPDATE"):
            migrations.check_service_only(svc)
        owner("REVOKE UPDATE ON kb_schema FROM sillok_service")
        owner("GRANT UPDATE ON SEQUENCE kb_events_id_seq TO sillok_service")  # 원장의 시퀀스도 늘 본다 (5차 리뷰)
        with pytest.raises(migrations.RoleRefused, match="kb_events_id_seq UPDATE"):
            migrations.check_service_only(svc)
        owner("REVOKE UPDATE ON SEQUENCE kb_events_id_seq FROM sillok_service")
        set_stamp(LATEST)  # 같은 판이면 선언 밖이다
        with pytest.raises(migrations.RoleRefused, match="kb_zz_newer"):
            migrations.check_service_only(svc)
    finally:
        owner("DROP TABLE IF EXISTS kb_zz_newer")


def test_maintain_on_a_ledger_stops_the_start_on_pg17(svc):
    """PR #166 5차 리뷰 — PG17 의 `MAINTAIN` 은 원장에 배타 락을 쥐게 한다. 판이 그 이름을 알 때만 잰다(PG16 은 모른다)."""
    if int(owner("SHOW server_version_num")[0][0]) < 170000:
        pytest.skip("MAINTAIN 은 PG17 부터다")
    owner("GRANT MAINTAIN ON kb_events TO sillok_service")
    try:
        set_stamp(LATEST + 1)  # 도장이 더 커도 원장은 늘 본다
        with pytest.raises(migrations.RoleRefused, match="kb_events MAINTAIN"):
            migrations.check_service_only(svc)
    finally:
        owner("REVOKE MAINTAIN ON kb_events FROM sillok_service")


def test_a_lower_stamp_names_the_upgrade_before_any_grant_check(svc):
    """6차 리뷰 — 새 판이 원장 권한을 바꾸면 옛 도장의 DB 에서 선언과 다르다. 권한 문구가 아니라 할 일을 알린다."""
    owner("GRANT DELETE ON kb_ingest_runs TO sillok_service")
    set_stamp(LATEST - 1)
    with pytest.raises(migrations.SchemaStale, match="sillok migrate"):
        migrations.check_service_only(svc)


def test_a_session_that_runs_as_the_owner_stays_service_only_and_stops(svc):
    """3차 리뷰 — 상속 없이 주인의 구성원이고 `role` 설정으로 세션이 주인이 되면 `current_user` 는 주인이다.
    로그인 역할로 가르므로 적용 쪽으로 빠지지 않고, 세션이 제 이름이 아니라 멈춘다."""
    owner(sql.SQL("GRANT {} TO {} WITH INHERIT FALSE").format(sql.Identifier(OWNER), sql.Identifier(ROLE)))
    owner(sql.SQL("ALTER ROLE {} SET role = {}").format(sql.Identifier(ROLE), sql.Literal(OWNER)))
    with psycopg.connect(svc) as conn:
        assert conn.execute("SELECT current_user").fetchone()[0] == OWNER  # 시나리오가 섰는지 먼저
    assert migrations.service_only(svc) is True
    with pytest.raises(migrations.RoleRefused, match="역할 설정 role"):
        migrations.check_service_only(svc)


def test_a_kb_table_outside_public_stops_the_start(svc):
    """D80 의 러너가 적용 전에 보던 것 — Service 전용은 적용하지 않으니 기동 때 본다 (PR #166 2차 리뷰)."""
    owner("CREATE SCHEMA sillok_test_stamp_stray")
    owner("CREATE TABLE sillok_test_stamp_stray.kb_events (id int)")
    with pytest.raises(migrations.RoleRefused, match="sillok_test_stamp_stray.kb_events"):
        migrations.check_service_only(svc)
