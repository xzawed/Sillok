"""D92 — 스키마 도장과 Service 전용. 주인이 적용하고 도장을 찍으면, Service 의 DSN 하나만 든 PC 는 적용하지 않고 잰다.

`DSN` 은 표의 주인이다. Service 의 역할은 `sillok_test_stamp*` 이고 검사마다 만들고 지운다(역할은 클러스터의 것이다).
도장을 낮추거나 지운 검사는 끝에 되돌린다 — 다른 파일의 검사가 같은 DB 를 쓴다.
"""

from __future__ import annotations

import logging
import re
import secrets
import shutil

import psycopg
import psycopg.conninfo
import pytest
from psycopg import sql

from sillok import cli, migrations

import gitrepo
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
    set_stamp(LATEST)  # `stamp` 는 올리기만 한다 — 도중에 죽은 검사가 남긴 더 큰 도장을 그대로 둔다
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


@pytest.fixture
def old_db():
    """방금 만든 빈 DB 의 DSN. 검사마다 필요한 데까지만 적용한다."""
    name = f"sillok_test_old_{secrets.token_hex(4)}"
    owner(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    yield psycopg.conninfo.make_conninfo(DSN, dbname=name)
    owner(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name)))


@pytest.mark.parametrize("force", [[], ["--force"]])
@pytest.mark.parametrize("upto", [0, 7, 9])  # 빈 DB · 도장 전의 판 · ingest 가 읽는 컬럼을 더한 010 의 앞
def test_ingest_on_an_old_schema_names_the_upgrade(old_db, tmp_path, monkeypatch, capsys, upto, force):
    """`sillok ingest` 는 뜰 때 도장을 보지 않는다 — 없는 표·컬럼에 걸리면 할 일을 말한다 (2026-12-24)."""
    files = tmp_path / "migrations"
    files.mkdir()
    for m in migrations.discover():
        if m.version <= upto:
            shutil.copy(m.path, files)
    if upto:
        migrations.apply(old_db, files)
    if upto >= 8:
        migrations.stamp(old_db, upto)
    repo = tmp_path / "repo"
    (repo / "docs").mkdir(parents=True)
    (repo / "docs" / "a.md").write_text("# 가\n\n본문\n", encoding="utf-8")
    gitrepo.init(repo)
    gitrepo.commit_all(repo)
    monkeypatch.setenv("DATABASE_URL", old_db)
    monkeypatch.setenv("SILLOK_WORKSPACE", str(repo))
    monkeypatch.setenv("SILLOK_PROJECT", "t_old")
    assert cli.main(["ingest", *force]) == 1
    err = capsys.readouterr().err
    assert len(err.splitlines()) == 1 and f"이 판은 {LATEST} 까지" in err and "sillok migrate" in err

    migrations.apply(old_db)  # 문구가 시킨 일을 하면 돈다
    migrations.stamp(old_db, LATEST)
    assert migrations.upgrade_needed(old_db) is None
    assert cli.main(["ingest", *force]) == 0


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
    # D80 의 문구로 멈춘다 — 주인 이름(`sillok`)만 보면 역할 이름·묶음 이름에도 들어 맞았다 (PR #168 1차 리뷰)
    with pytest.raises(migrations.RoleRefused, match=rf"이 (?:\S+, )*{re.escape(OWNER)}(?:, \S+)* 의 구성원이다"):
        migrations.check_service_only(svc)


def test_a_foreign_grant_left_on_a_kb_table_stops_the_start(svc):
    """D94 — 걷은 뒤에 생긴 남의 권한은 다음 적용까지 남는다. Service 전용 PC 가 뜰 때 잰다 (D92 ④).
    도장이 더 커도 잰다 — 남의 권한은 판과 상관없다 (PR #168 1차 리뷰)."""
    owner(sql.SQL("CREATE ROLE {}").format(sql.Identifier(OTHER)))
    owner(sql.SQL("GRANT SELECT ON kb_chunks TO {}").format(sql.Identifier(OTHER)))
    for version in (LATEST, LATEST + 1):
        set_stamp(version)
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
        with pytest.raises(migrations.RoleRefused, match="kb_schema UPDATE") as exc:
            migrations.check_service_only(svc)
        assert "원장 밖의 표" not in str(exc.value)  # ⑦ 이 미루는 표에는 적용 중이라는 안내가 없다
        assert "그 권한을 거둔다" in str(exc.value)
        owner("REVOKE UPDATE ON kb_schema FROM sillok_service")
        owner("GRANT UPDATE ON SEQUENCE kb_events_id_seq TO sillok_service")  # 원장의 시퀀스도 늘 본다 (5차 리뷰)
        with pytest.raises(migrations.RoleRefused, match="kb_events_id_seq UPDATE"):
            migrations.check_service_only(svc)
        owner("REVOKE UPDATE ON SEQUENCE kb_events_id_seq FROM sillok_service")
        set_stamp(LATEST)  # 같은 판이면 선언 밖이다 — 새 판을 적용하는 중일 수 있다고 알린다 (PR #168 1차 리뷰)
        with pytest.raises(migrations.RoleRefused, match=r"kb_zz_newer.*원장 밖의 표\(kb_zz_newer\)"):
            migrations.check_service_only(svc)
    finally:
        owner("DROP TABLE IF EXISTS kb_zz_newer")


def test_a_new_grant_on_a_known_table_at_the_same_stamp_names_the_upgrade(svc):
    """PR #168 2차 리뷰 — ⑦ 은 새 판이 이 판도 아는 원장 밖의 표에 권한을 더하는 것을 막지 않는다. 적용 도중의 같은 도장에서
    그 권한도 "거둔다" 만 적으면 새 판에 필요한 권한을 걷는다."""
    owner("GRANT DELETE ON kb_ingest_runs TO sillok_service")
    try:
        set_stamp(LATEST)
        with pytest.raises(migrations.RoleRefused, match=r"kb_ingest_runs DELETE.*원장 밖의 표\(kb_ingest_runs\)") as exc:
            migrations.check_service_only(svc)
        # 거두라는 말이 안내보다 먼저 오지 않는다 (PR #168 2차 리뷰, Grok)
        message = str(exc.value)
        assert "그 권한을 거둔다" not in message
        assert message.index("거두지 말고") < message.index("거둔다.")
    finally:
        owner("REVOKE DELETE ON kb_ingest_runs FROM sillok_service")



def test_the_right_to_grant_onward_on_a_known_table_gets_no_upgrade_hint(svc):
    """PR #168 3차 리뷰 — 줄 권리는 어느 판의 마이그레이션도 주지 않는다. 적용 중이라는 안내 없이 거두라고만 한다."""
    owner("GRANT INSERT ON kb_ingest_runs TO sillok_service WITH GRANT OPTION")
    try:
        set_stamp(LATEST)
        with pytest.raises(migrations.RoleRefused, match="kb_ingest_runs INSERT WITH GRANT OPTION") as exc:
            migrations.check_service_only(svc)
        assert "원장 밖의 표" not in str(exc.value)
        assert "그 권한을 거둔다" in str(exc.value)
    finally:
        owner("REVOKE GRANT OPTION FOR INSERT ON kb_ingest_runs FROM sillok_service CASCADE")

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
    for version in (LATEST, LATEST + 1):  # 도장이 더 커도 (PR #168 1차 리뷰)
        set_stamp(version)
        with pytest.raises(migrations.RoleRefused, match="sillok_test_stamp_stray.kb_events"):
            migrations.check_service_only(svc)


def test_the_right_to_hand_the_bundle_on_stops_the_start(svc):
    """PR #168 1차 리뷰 — 묶음의 ADMIN OPTION 이 있으면 Service 의 DSN 이 `GRANT sillok_service TO anon` 으로 원장을 연다."""
    owner(sql.SQL("GRANT sillok_service TO {} WITH ADMIN OPTION").format(sql.Identifier(ROLE)))
    with pytest.raises(migrations.RoleRefused, match="ADMIN OPTION"):
        migrations.check_service_only(svc)


def test_a_kb_table_with_a_quoted_name_is_measured_by_oid(svc):
    """PR #168 1차 리뷰 — 이름 글자로 넘기면 `"kb_Upper"` 가 `kb_upper` 로 접혀 없는 표 오류로 모든 PC 가 멈췄다."""
    owner('CREATE TABLE public."kb_Upper" (id int)')
    try:
        assert migrations.check_service_only(svc) == LATEST
        owner('GRANT SELECT ON public."kb_Upper" TO sillok_service')
        with pytest.raises(migrations.RoleRefused, match="kb_Upper SELECT"):
            migrations.check_service_only(svc)
    finally:
        owner('DROP TABLE IF EXISTS public."kb_Upper"')


def test_a_higher_stamp_leaves_a_line_on_the_log(svc, caplog):
    caplog.set_level(logging.INFO, logger="sillok.migrations")
    set_stamp(LATEST + 1)
    migrations.check_service_only(svc)
    assert "높다" in caplog.text


def test_a_superuser_that_inherits_the_bundle_is_not_service_only(svc):
    """D92 ⑥ — superuser 는 주인이 아니어도 D80 그대로 적용한다. 주인 조건과 따로 문다 (PR #168 1차 리뷰)."""
    su = OTHER
    password = secrets.token_urlsafe(18)
    owner(sql.SQL("CREATE ROLE {} LOGIN SUPERUSER PASSWORD {}").format(sql.Identifier(su), sql.Literal(password)))
    owner(sql.SQL("GRANT sillok_service TO {}").format(sql.Identifier(su)))
    assert migrations.service_only(psycopg.conninfo.make_conninfo(DSN, user=su, password=password)) is False


def test_the_owner_of_the_ledger_is_not_service_only_even_when_it_inherits_the_bundle(svc, old_db):
    """D92 ⑥ — 주인 그 자체면 superuser 가 아니어도 적용 쪽이다. superuser 조건과 따로 문다 (PR #168 1차 리뷰).

    같은 볼륨의 원장이 아니라 임시 DB 의 표로 잰다 — 원장의 주인을 시험 역할로 바꾼 사이에 Ctrl+C 가 들어오면
    `svc` 의 뒷정리(`DROP OWNED BY`)가 원장을 지웠다 (2026-12-25 실측)."""
    migrations.apply(old_db)
    mine = psycopg.conninfo.make_conninfo(svc, dbname=psycopg.conninfo.conninfo_to_dict(old_db)["dbname"])
    assert migrations.service_only(mine) is True
    with psycopg.connect(old_db, autocommit=True) as conn:
        conn.execute(sql.SQL("ALTER TABLE public.kb_events OWNER TO {}").format(sql.Identifier(ROLE)))
    assert migrations.service_only(mine) is False


def test_a_missing_bundle_reads_as_not_inheriting(svc):
    """D92 ③ — 묶음이 아직 없으면 `pg_has_role` 이 오류다. 부르기 전에 거른다 (PR #168 1차 리뷰 — superuser 아닌 세션으로)."""
    query = migrations._SERVICE_ONLY.replace("'sillok_service'", "'sillok_test_no_such_bundle'")
    assert query != migrations._SERVICE_ONLY
    with psycopg.connect(svc) as conn:
        assert conn.execute(query).fetchone()[0] is False
