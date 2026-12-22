"""D80 — Service 의 역할. 러너가 `DATABASE_URL` 의 역할을 `sillok_service` 에 넣고, 그 역할은 원장을 고치지 못한다.

`DSN` 은 표의 주인(compose 의 `POSTGRES_USER`)이다. 검사가 쓰는 Service 의 역할은 `sillok_test_*` 이고
검사마다 만들고 지운다 — 역할은 클러스터 전체의 것이라 다른 파일의 검사와 겹치지 않게 이름을 따로 둔다.
**같은 DSN 의 다른 사용자로 붙는다** — 이미지의 pg_hba 는 TCP 에 암호를 묻는다. 암호가 실제로 걸렸는지까지 잰다.
"""

from __future__ import annotations

import logging
import re
import secrets
import threading

import psycopg
import psycopg.conninfo
import pytest
from psycopg import errors, sql

from sillok import migrations, service

import gitrepo
from dbcheck import DSN, needs_db

pytestmark = needs_db

ROLE = "sillok_test_api"
OTHER = "sillok_test_other"
PROJECT = "t_d80"
OWNER = psycopg.conninfo.conninfo_to_dict(DSN).get("user")
FM = "---\ntitle: T\ndoc_type: other\nstatus: current\nmodule: null\n---\n\n"


def dsn_as(user: str, password: str) -> str:
    return psycopg.conninfo.make_conninfo(DSN, user=user, password=password)


def drop(*names: str) -> None:
    with psycopg.connect(DSN, autocommit=True) as conn:
        for name in names:
            if conn.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (name,)).fetchone():
                conn.execute(sql.SQL("DROP OWNED BY {}").format(sql.Identifier(name)))
                conn.execute(sql.SQL("DROP ROLE {}").format(sql.Identifier(name)))


def owner(statement: str | sql.Composable, params: tuple = ()) -> list[tuple]:
    with psycopg.connect(DSN, autocommit=True) as conn:
        cur = conn.execute(statement, params)
        return cur.fetchall() if cur.description else []


def wipe() -> None:
    for table in ("kb_query_logs", "kb_ingest_runs", "kb_documents", "kb_events"):
        owner(sql.SQL("DELETE FROM {} WHERE project = %s").format(sql.Identifier(table)), (PROJECT,))


@pytest.fixture
def role():
    """`(Service 의 DSN, 암호)`. 아직 넣지 않았다 — 넣는 것이 검사다."""
    migrations.apply(DSN)
    drop(ROLE, OTHER)
    wipe()
    password = secrets.token_urlsafe(18)
    yield dsn_as(ROLE, password), password
    wipe()
    drop(ROLE, OTHER)


def event(**extra) -> dict:
    return {
        "project": PROJECT,
        "kind": "decision",
        "title": "역할을 나눴다",
        "summary": "D80 의 검사가 남긴 이벤트",
        "occurred_at": "2026-12-10T09:00:00+09:00",
        "result": "success",
        **extra,
    }


# --- 넣는다 ---------------------------------------------------------------------------


def test_the_runner_makes_a_login_member_of_the_bundle(role):
    dsn, _ = role
    assert migrations.grant_service(DSN, dsn) == ROLE
    [(login, superuser, member)] = owner(
        "SELECT rolcanlogin, rolsuper, pg_has_role(rolname, %s, 'MEMBER') FROM pg_roles WHERE rolname = %s",
        (migrations.SERVICE_ROLE, ROLE),
    )
    assert (login, superuser, member) == (True, False, True)
    with psycopg.connect(dsn) as conn:  # 암호가 실제로 걸렸다
        assert conn.execute("SELECT current_user").fetchone()[0] == ROLE


def test_the_bundle_cannot_log_in_and_is_not_a_superuser(role):
    [(login, superuser)] = owner(
        "SELECT rolcanlogin, rolsuper FROM pg_roles WHERE rolname = %s", (migrations.SERVICE_ROLE,)
    )
    assert (login, superuser) == (False, False)


def test_a_second_start_is_quiet_and_follows_a_new_password(role):
    """러너는 매 기동 돈다 (D17). 두 번째는 아무것도 깨지 않고, DSN 의 암호가 바뀌면 그것을 따른다 — 환경이 진실이다."""
    dsn, old = role
    migrations.grant_service(DSN, dsn)
    migrations.grant_service(DSN, dsn)
    new = secrets.token_urlsafe(18)
    migrations.grant_service(DSN, dsn_as(ROLE, new))
    with pytest.raises(psycopg.OperationalError):
        psycopg.connect(dsn_as(ROLE, old)).close()
    with psycopg.connect(dsn_as(ROLE, new)) as conn:
        assert conn.execute("SELECT current_user").fetchone()[0] == ROLE


# --- 그 역할이 하는 일 ------------------------------------------------------------------


def test_the_service_functions_run_as_the_service_role(role, tmp_path):
    """Service 가 쓰는 표의 권한이 모자라면 여기서 permission denied 로 죽는다. 질의 원장 기록은 실패해도 검색을
    깨지 않으므로(D50) 행이 남았는지 따로 센다 — 그러지 않으면 INSERT 권한이 빠져도 초록이다."""
    dsn, _ = role
    migrations.grant_service(DSN, dsn)
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "a.md").write_text(FM + "# 가\n\n역할 본문\n", encoding="utf-8", newline="\n")
    (tmp_path / "docs" / "b.md").write_text(FM + "# 나\n\n지울 본문\n", encoding="utf-8", newline="\n")

    run = gitrepo.ingest(dsn, PROJECT, tmp_path)
    assert run["status"] == "ok", run
    assert gitrepo.ingest(dsn, PROJECT, tmp_path)["status"] == "ok"  # 두 번째는 갱신 길을 탄다
    (tmp_path / "docs" / "a.md").write_text(FM + "# 가\n\n바뀐 본문\n", encoding="utf-8", newline="\n")
    assert gitrepo.ingest(dsn, PROJECT, tmp_path)["status"] == "ok"  # 청크를 지우고 다시 넣는다
    (tmp_path / "docs" / "b.md").unlink()
    run = gitrepo.ingest(dsn, PROJECT, tmp_path)  # 문서를 지운다. 나무가 비면 권한과 무관하게 failed 다 (D32)
    assert (run["status"], run["files_deleted"]) == ("ok", 1), run

    saved = service.save_event(dsn, event())
    assert service.get_event(dsn, saved["id"], PROJECT)["id"] == saved["id"]
    assert service.event_stats(dsn, PROJECT)["total"] == 1
    service.search_events(dsn, {"project": PROJECT, "query": "역할"})
    service.search_docs(dsn, {"project": PROJECT, "query": "본문"})
    assert service.kb_status(dsn, PROJECT)["events"] == 1
    [(logged,)] = owner("SELECT count(*) FROM kb_query_logs WHERE project = %s", (PROJECT,))
    assert logged == 2


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE kb_events SET title = 'x' WHERE project = %s",
        "DELETE FROM kb_events WHERE project = %s",
        "TRUNCATE kb_events",
        "UPDATE kb_query_logs SET hit_count = 0 WHERE project = %s",
        "DELETE FROM kb_query_logs WHERE project = %s",
        "SELECT setval('kb_events_id_seq', 1)",
        "CREATE TABLE kb_shadow (id int)",
        "COPY kb_events (project) FROM PROGRAM 'true'",
        "ALTER TABLE kb_events DISABLE TRIGGER ALL",
    ],
)
def test_the_service_role_cannot_change_the_ledger(role, statement):
    """Q47 이 물은 것 — `api` 의 연결로 원장을 고치거나 지우거나, 서버에서 명령을 돌릴 수 있는가. 전부 거절이다."""
    dsn, _ = role
    migrations.grant_service(DSN, dsn)
    saved = service.save_event(dsn, event())
    with psycopg.connect(dsn) as conn:
        with pytest.raises(errors.InsufficientPrivilege):
            conn.execute(statement, (PROJECT,) if "%s" in statement else ())
    [(title,)] = owner("SELECT title FROM kb_events WHERE id = %s", (saved["id"],))
    assert title == "역할을 나눴다"


# --- 손대지 않고 멈춘다 ------------------------------------------------------------------


def test_the_runner_refuses_its_own_role_without_touching_it(role):
    """`DATABASE_URL` 이 소유자를 가리키면 멈춘다 — 그 역할의 암호를 DSN 의 것으로 바꾸지 않는다.

    문구가 원인을 댄다. compose 의 주인은 superuser 라 다음 거름(superuser)도 멈추지만, 그 문구로는 운영자가
    `DATABASE_URL` 을 주인에게 겨눈 것을 모른다 — 주인이 superuser 가 아닌 DB 에서는 이 거름만 남는다 (변이 M17)."""
    with pytest.raises(migrations.RoleRefused) as exc:
        migrations.grant_service(DSN, dsn_as(OWNER, "not-the-owner-password"))
    assert "마이그레이션의 역할과 같다" in str(exc.value)
    assert "not-the-owner-password" not in str(exc.value)
    with psycopg.connect(DSN) as conn:  # 소유자의 암호는 그대로다
        assert conn.execute("SELECT current_user").fetchone()[0] == OWNER


def test_the_runner_refuses_a_superuser_without_touching_it(role):
    owner(sql.SQL("CREATE ROLE {} SUPERUSER LOGIN PASSWORD 'before-d80'").format(sql.Identifier(OTHER)))
    with pytest.raises(migrations.RoleRefused) as exc:
        migrations.grant_service(DSN, dsn_as(OTHER, "after-d80"))
    assert "superuser" in str(exc.value) and "after-d80" not in str(exc.value)
    with psycopg.connect(dsn_as(OTHER, "before-d80")) as conn:
        assert conn.execute("SELECT current_user").fetchone()[0] == OTHER
    [(member,)] = owner("SELECT pg_has_role(%s, %s, 'MEMBER')", (OTHER, migrations.SERVICE_ROLE))
    assert member  # superuser 는 모든 역할의 구성원으로 친다 — 넣었기 때문이 아니다
    [(granted,)] = owner(
        "SELECT count(*) FROM pg_auth_members m JOIN pg_roles r ON r.oid = m.member WHERE r.rolname = %s", (OTHER,)
    )
    assert granted == 0


def bundled(name: str) -> bool:
    """묶음에 **넣었는가** — `pg_has_role` 은 superuser 를 모든 역할의 구성원으로 쳐서 넣기를 가리지 못한다."""
    [(count,)] = owner(
        "SELECT count(*) FROM pg_auth_members WHERE member = to_regrole(%s) AND roleid = to_regrole(%s)",
        (name, migrations.SERVICE_ROLE),
    )
    return count > 0


@pytest.mark.parametrize(
    ("grant", "held"),
    [
        ("GRANT UPDATE ON kb_events TO {}", "public.kb_events UPDATE"),
        ("GRANT DELETE, TRUNCATE ON kb_events TO {}", "public.kb_events DELETE, public.kb_events TRUNCATE"),
        ("GRANT UPDATE (title) ON kb_events TO {}", "public.kb_events UPDATE"),  # 컬럼 권한 — 표 권한만 재면 지나갔다
        ("GRANT REFERENCES (id) ON kb_events TO {}", "public.kb_events REFERENCES"),
        ("GRANT TRIGGER ON kb_events TO {}", "public.kb_events TRIGGER"),
        ("GRANT UPDATE, DELETE ON kb_query_logs TO {}", "public.kb_query_logs DELETE, public.kb_query_logs UPDATE"),
    ],
)
def test_the_runner_refuses_a_role_that_can_still_change_the_ledger(role, grant, held):
    """원장 둘에 읽기·더하기 밖의 권한이 하나라도 있으면 멈춘다 — 컬럼에 준 것도. 넣은 것은 되돌린다."""
    dsn, password = role
    owner(sql.SQL("CREATE ROLE {} LOGIN").format(sql.Identifier(ROLE)))
    owner(sql.SQL(grant).format(sql.Identifier(ROLE)))
    with pytest.raises(migrations.RoleRefused) as exc:
        migrations.grant_service(DSN, dsn)
    assert f"이 {held} 를 가진다" in str(exc.value)
    assert password not in str(exc.value)
    assert not bundled(ROLE)


@pytest.mark.parametrize(
    "grant",
    [
        "GRANT pg_write_all_data TO {}",
        "GRANT pg_execute_server_program TO {}",  # COPY … TO PROGRAM — Q47 이 짚은 길
        f"GRANT {OWNER} TO {{}} WITH INHERIT FALSE",  # 상속하지 않아도 SET ROLE 로 주인이 된다
        "GRANT pg_read_all_data TO {}",  # 쓰지 못해도 같다 — 묶음 말고는 어떤 역할에도 들지 않는다
    ],
)
def test_the_runner_refuses_a_member_of_any_other_role(role, grant):
    """권한의 결과만 재면 `SET ROLE` 의 길을 못 본다 — 리뷰가 NOINHERIT 구성원과 `pg_execute_server_program` 으로
    지나갔다. 그래서 구성원 자격 자체를 본다."""
    dsn, password = role
    owner(sql.SQL("CREATE ROLE {} LOGIN").format(sql.Identifier(ROLE)))
    owner(sql.SQL(grant).format(sql.Identifier(ROLE)))
    with pytest.raises(migrations.RoleRefused) as exc:
        migrations.grant_service(DSN, dsn)
    named = re.search(r"이 (.+) 의 구성원이다", str(exc.value))
    assert named and grant.split()[1] in named.group(1).split(", ")  # 주인이면 pg_database_owner 도 따라 나온다
    assert password not in str(exc.value)
    assert not bundled(ROLE)


def test_the_runner_refuses_a_role_that_can_hand_the_bundle_on(role):
    """D92 — 묶음을 남에게 줄 권리(`ADMIN OPTION`)는 구성원 목록이 묶음을 빼서 보이지 않았다. 두 DSN 의 러너도
    Service 전용 기동과 같은 확인으로 멈춘다 (PR #168 2차 리뷰)."""
    dsn, password = role
    owner(sql.SQL("CREATE ROLE {} LOGIN").format(sql.Identifier(ROLE)))
    owner(sql.SQL("GRANT {} TO {} WITH ADMIN OPTION").format(sql.Identifier(migrations.SERVICE_ROLE), sql.Identifier(ROLE)))
    with pytest.raises(migrations.RoleRefused, match="ADMIN OPTION") as exc:
        migrations.grant_service(DSN, dsn)
    assert password not in str(exc.value)


def test_a_refused_role_is_left_as_it_was(role):
    """거절은 원자적이다 — 로그인하지 않던 역할에 로그인도 DSN 의 암호도 구성원 자격도 남기지 않는다.
    첫 판은 넣고 커밋한 뒤에 재서, 거절한 그 역할이 DSN 의 암호로 열려 있었다(리뷰 실측)."""
    dsn, _ = role
    owner(sql.SQL("CREATE ROLE {} NOLOGIN").format(sql.Identifier(ROLE)))
    owner(sql.SQL("GRANT UPDATE ON kb_events TO {}").format(sql.Identifier(ROLE)))
    with pytest.raises(migrations.RoleRefused):
        migrations.grant_service(DSN, dsn)
    [(login, password)] = owner("SELECT rolcanlogin, rolpassword IS NOT NULL FROM pg_authid WHERE rolname = %s", (ROLE,))
    assert (login, password, bundled(ROLE)) == (False, False, False)


@pytest.mark.parametrize(
    "setup",
    [
        ["CREATE ROLE {} LOGIN NOINHERIT"],
        ["CREATE ROLE {} LOGIN", f"GRANT {migrations.SERVICE_ROLE} TO {{}} WITH INHERIT FALSE"],  # 손으로 넣은 구성원
    ],
)
def test_a_noinherit_role_still_gets_the_bundle(role, setup):
    """NOINHERIT 역할은 기본으로 묶음의 권한을 상속하지 않는다 — 넣기만 하면 뜬 뒤 첫 요청이 permission denied 였다
    (리뷰 실측). 러너는 `INHERIT TRUE` 로 넣는다 — 이미 상속하지 않는 구성원이면 그 선택지를 고친다(PG16 실측)."""
    dsn, _ = role
    for statement in setup:
        owner(sql.SQL(statement).format(sql.Identifier(ROLE)))
    migrations.grant_service(DSN, dsn)
    assert service.save_event(dsn, event())["id"]
    assert service.kb_status(dsn, PROJECT)["events"] == 1


def test_the_runner_refuses_a_service_dsn_on_another_database(role):
    """`DATABASE_URL` 이 원장이 없는 DB 를 가리키면 멈춘다 — 잴 표가 없다고 트레이스백을 내지 않는다."""
    dsn, password = role
    elsewhere = psycopg.conninfo.make_conninfo(dsn, dbname="postgres")
    with pytest.raises(migrations.RoleRefused) as exc:
        migrations.grant_service(DSN, elsewhere)
    assert "'postgres' 가 러너의 DB" in str(exc.value)
    assert password not in str(exc.value)


# --- 러너 둘 ----------------------------------------------------------------------------


@pytest.mark.parametrize("step", ["apply", "grant"])
def test_a_runner_waits_for_another_runner(role, step, caplog):
    """러너는 주인의 연결에서 같은 advisory 락을 잡는다 — 누가 쥐고 있으면 기다리고(그렇다고 남기고), 놓으면 끝낸다."""
    caplog.set_level(logging.INFO, logger="sillok.migrations")
    dsn, _ = role
    done: list[bool] = []

    def run() -> None:
        migrations.apply(DSN) if step == "apply" else migrations.grant_service(DSN, dsn)
        done.append(True)

    with psycopg.connect(DSN, autocommit=True) as holder:
        holder.execute("SELECT pg_advisory_lock(%s)", (migrations.MIGRATION_LOCK_KEY,))
        worker = threading.Thread(target=run, daemon=True)
        worker.start()
        worker.join(1.5)
        assert worker.is_alive() and not done  # 기다린다
        holder.execute("SELECT pg_advisory_unlock(%s)", (migrations.MIGRATION_LOCK_KEY,))
        worker.join(60)
    assert done == [True]
    assert "다른 러너가 끝나기를 기다린다" in caplog.text


def test_runners_started_together_all_succeed(role):
    """`sillok mcp` 둘이 함께 뜨거나 `api` 가 도는 중에 `sillok migrate` 를 돌리면 러너 둘이 겹친다.
    락이 없을 때 같은 카탈로그 행을 함께 고치다 `tuple concurrently updated` 로 죽었다(리뷰 실측 — 4 × 25 회에 16 번)."""
    dsn, _ = role
    failures: list[str] = []

    def run() -> None:
        try:
            for _ in range(6):
                migrations.apply(DSN)
                migrations.grant_service(DSN, dsn)
        except Exception as exc:  # noqa: BLE001 — 무엇이든 실패다
            failures.append(f"{type(exc).__name__}: {exc}")

    workers = [threading.Thread(target=run) for _ in range(4)]
    for worker in workers:
        worker.start()
    for worker in workers:
        worker.join(180)
    assert not any(worker.is_alive() for worker in workers)  # 걸린 스레드는 실패를 적지 못한다
    assert failures == []


@pytest.mark.parametrize("step", ["apply", "grant"])
def test_a_runner_cut_off_while_waiting_names_the_lock(role, step):
    """락을 기다리다 끊기면(`statement_timeout`) 드라이버 예외가 아니라 러너의 거절이다 — CLI 가 트레이스백을 찍지 않는다."""
    dsn, _ = role
    impatient = psycopg.conninfo.make_conninfo(DSN, options="-c statement_timeout=500")
    with psycopg.connect(DSN, autocommit=True) as holder:
        holder.execute("SELECT pg_advisory_lock(%s)", (migrations.MIGRATION_LOCK_KEY,))
        if step == "apply":
            with pytest.raises(migrations.MigrationFailed, match="러너의 락을 잡지 못했다"):
                migrations.apply(impatient)
        else:
            with pytest.raises(migrations.RoleRefused, match="넣지 못했다"):
                migrations.grant_service(impatient, dsn)


# --- 주인의 세션을 부리지 못한다 (리뷰 2판) -------------------------------------------------


@pytest.fixture
def public_create():
    """`PUBLIC` 에 `public` 의 CREATE 를 준 DB 흉내 — PG14 이하에서 만든 클러스터의 기본값이다. 끝나면 되돌린다."""
    owner("GRANT CREATE ON SCHEMA public TO PUBLIC")
    yield
    owner("REVOKE CREATE ON SCHEMA public FROM PUBLIC")


DBNAME = psycopg.conninfo.conninfo_to_dict(DSN).get("dbname")


@pytest.mark.parametrize(
    ("grant", "named"),
    [
        ("GRANT CREATE ON SCHEMA public TO {}", "스키마 public"),
        (f"GRANT CREATE ON DATABASE {DBNAME} TO {{}}", f"DB {DBNAME}"),  # 스키마를 만든다 — 주인의 "$user" 미끼
    ],
)
def test_the_runner_refuses_a_role_that_can_create_anything(role, grant, named):
    dsn, _ = role
    owner(sql.SQL("CREATE ROLE {} LOGIN").format(sql.Identifier(ROLE)))
    owner(sql.SQL(grant).format(sql.Identifier(ROLE)))
    with pytest.raises(migrations.RoleRefused, match=f"이 {named} 에 CREATE 를 가진다"):
        migrations.grant_service(DSN, dsn)
    assert not bundled(ROLE)


@pytest.mark.parametrize(
    "setup",
    [
        ["CREATE TABLE t_d80_owned (id int)", "ALTER TABLE t_d80_owned OWNER TO {}"],
        # 읽기 전용으로 만들려고 제 권한을 거둔 주인 — 표 권한은 0 이지만 지우고 다시 줄 수 있다(리뷰 3판 실측)
        ["CREATE TABLE t_d80_owned (id int)", "ALTER TABLE t_d80_owned OWNER TO {}", "REVOKE ALL ON t_d80_owned FROM {}"],
        ["CREATE SCHEMA t_d80_owned AUTHORIZATION {}", "REVOKE ALL ON SCHEMA t_d80_owned FROM {}"],
        # 표·스키마만 세던 판이 놓친 것 — 함수의 주인(자동 보안 검토)
        ["CREATE FUNCTION t_d80_owned() RETURNS int LANGUAGE sql AS 'SELECT 1'", "ALTER FUNCTION t_d80_owned() OWNER TO {}"],
    ],
)
def test_the_runner_refuses_a_role_that_owns_anything(role, setup):
    dsn, _ = role
    owner(sql.SQL("CREATE ROLE {} LOGIN").format(sql.Identifier(ROLE)))
    for statement in setup:
        owner(sql.SQL(statement).format(sql.Identifier(ROLE)))
    with pytest.raises(migrations.RoleRefused, match=r"t_d80_owned(\(\))? 의 주인이다"):
        migrations.grant_service(DSN, dsn)
    assert not bundled(ROLE)


def test_the_runner_refuses_a_role_that_owns_another_database(role):
    """클러스터의 것(dbid 0)도 센다 — 이 DB 만 세던 판은 다른 DB 의 주인을 받아들였다(자동 보안 검토). CREATEDB 가 없는
    역할은 스스로 만들 수 없으므로 이것으로 기동을 막지는 못한다."""
    dsn, _ = role
    owner(sql.SQL("CREATE ROLE {} LOGIN").format(sql.Identifier(ROLE)))
    try:
        owner(sql.SQL("CREATE DATABASE t_d80_other OWNER {}").format(sql.Identifier(ROLE)))
        with pytest.raises(migrations.RoleRefused, match="database t_d80_other 의 주인이다"):
            migrations.grant_service(DSN, dsn)
    finally:
        owner("DROP DATABASE IF EXISTS t_d80_other")


@pytest.fixture
def decoy(role):
    """주인의 이름으로 된 스키마(`"$user"`)에 미끼 원장 — 다른 역할(`OTHER`)이 만든다. `role` 의 뒷정리(이름으로 푸는
    DELETE)보다 먼저 미끼를 지운다 — 남아 있으면 그 DELETE 가 미끼를 친다."""
    owner(sql.SQL("CREATE ROLE {} LOGIN").format(sql.Identifier(OTHER)))
    owner(sql.SQL("CREATE SCHEMA {} AUTHORIZATION {}").format(sql.Identifier(OWNER), sql.Identifier(OTHER)))
    for table in migrations.APPEND_ONLY:
        owner(sql.SQL("CREATE TABLE {}.{} (id int)").format(sql.Identifier(OWNER), sql.Identifier(table)))
        owner(sql.SQL("ALTER TABLE {}.{} OWNER TO {}").format(sql.Identifier(OWNER), sql.Identifier(table), sql.Identifier(OTHER)))
    yield role
    drop(OTHER)


def test_the_runner_measures_the_real_ledger_past_a_decoy(decoy):
    """주인의 search_path 로 표를 풀면 미끼를 잰다 — 진짜 원장에 UPDATE 가 있는 역할이 받아들여졌다(리뷰 3판 실측)."""
    dsn, _ = decoy
    owner(sql.SQL("CREATE ROLE {} LOGIN").format(sql.Identifier(ROLE)))
    owner(sql.SQL("GRANT UPDATE ON public.kb_events TO {}").format(sql.Identifier(ROLE)))
    with pytest.raises(migrations.RoleRefused, match="public.kb_events UPDATE"):
        migrations.grant_service(DSN, dsn)


def test_migrations_stop_before_a_ledger_outside_public(decoy):
    """마이그레이션은 `public` 에서만 돈다 — 주인의 이름으로 된 스키마의 미끼를 고치지 않는다(고치다 심은 함수를 불렀다).
    그런데 그 자리에 옛 원장을 둔 DB 라면 조용히 public 에 새 원장을 만들어 둘로 갈라진다(리뷰 4판) — 그래서 멈춘다."""
    with pytest.raises(migrations.MigrationFailed, match=f"public 밖에 원장 표가 있다: {OWNER}.kb_events, {OWNER}.kb_query_logs"):
        migrations.apply(DSN)
    columns = owner(
        "SELECT attname FROM pg_attribute WHERE attrelid = to_regclass(%s) AND attnum > 0 AND NOT attisdropped",
        (f"{OWNER}.kb_events",),
    )
    assert columns == [("id",)]


def test_the_runner_refuses_even_its_own_role_when_public_can_create(role, public_create):
    """러너가 만든 역할도 `PUBLIC` 의 CREATE 는 물려받는다 — 첫 기동에서 멈춘다. 다음 기동까지 기다리면 이미 심었다."""
    dsn, _ = role
    with pytest.raises(migrations.RoleRefused, match="REVOKE CREATE ON SCHEMA"):
        migrations.grant_service(DSN, dsn)
    assert not owner("SELECT 1 FROM pg_roles WHERE rolname = %s", (ROLE,))  # 만든 것도 되돌렸다


@pytest.mark.parametrize(
    "planted",
    ["pg_has_role", "has_database_privilege", "has_schema_privilege", "has_table_privilege", "has_any_column_privilege"],
)
def test_the_runner_never_calls_a_function_the_role_planted(role, planted):
    """그 역할이 `public` 에 `pg_has_role(text, oid, text)` 같은 함수를 심어 두면, 묶지 않은 확인 질의가 그것을
    superuser 로 불렀다(리뷰 2판 실측 — 함수 본문은 무엇이든 주인으로 돈다). 러너는 그 세션의 이름 공간을 `pg_catalog` 로 묶는다.

    확인이 부르는 함수마다 하나씩 심는다. 심고 나서 CREATE 를 거두고 함수를 남(`OTHER`)에게 넘긴다 — 그래야 확인이
    끝까지 돌아 모든 함수에 닿는다(거절이 먼저 나면 뒤의 함수는 불리지 않아 검사가 그것을 못 본다 — 리뷰 4판. 그 역할이
    함수의 주인이면 소유 검사가 먼저 멈춘다). 흔적은 남의 시퀀스로 남긴다 — `nextval` 은 롤백이 되돌리지 않는다."""
    dsn, password = role
    owner(sql.SQL("CREATE ROLE {} LOGIN PASSWORD {}").format(sql.Identifier(ROLE), sql.Literal(password)))
    owner(sql.SQL("CREATE ROLE {} NOLOGIN").format(sql.Identifier(OTHER)))
    owner("CREATE SEQUENCE public.t_d80_probe")
    owner(sql.SQL("ALTER SEQUENCE public.t_d80_probe OWNER TO {}").format(sql.Identifier(OTHER)))
    owner(sql.SQL("GRANT CREATE ON SCHEMA public TO {}").format(sql.Identifier(ROLE)))
    with psycopg.connect(dsn, autocommit=True) as planter:
        planter.execute(
            f"CREATE FUNCTION public.{planted}(text, oid, text) RETURNS boolean LANGUAGE sql "
            "AS $$ SELECT nextval('public.t_d80_probe') < 0 $$"
        )
    owner(sql.SQL(f"ALTER FUNCTION public.{planted}(text, oid, text) OWNER TO {{}}").format(sql.Identifier(OTHER)))
    owner(sql.SQL("REVOKE CREATE ON SCHEMA public FROM {}").format(sql.Identifier(ROLE)))
    assert migrations.grant_service(DSN, dsn) == ROLE
    assert owner("SELECT is_called FROM public.t_d80_probe") == [(False,)]


NAMED = "Sillok-Test-Api"  # 식별자로 풀면 접히거나(대문자) 풀리지 않는다(`-`)


def test_the_runner_finds_the_role_by_its_exact_name():
    """`to_regrole` 은 이름을 식별자로 풀어 `"Rv4-Api"` 를 NULL 로 만들었고, 소유 검사가 꺼진 채 표의 주인을 받아들였다
    (리뷰 4판 실측 — 그 역할은 제게 권한을 다시 주고 원장을 지웠다)."""
    password = secrets.token_urlsafe(18)
    drop(NAMED)
    try:
        owner(sql.SQL("CREATE ROLE {} LOGIN").format(sql.Identifier(NAMED)))
        owner("CREATE TABLE t_d80_owned (id int)")
        owner(sql.SQL("ALTER TABLE t_d80_owned OWNER TO {}").format(sql.Identifier(NAMED)))
        owner(sql.SQL("REVOKE ALL ON t_d80_owned FROM {}").format(sql.Identifier(NAMED)))
        with pytest.raises(migrations.RoleRefused, match="t_d80_owned 의 주인이다"):
            migrations.grant_service(DSN, dsn_as(NAMED, password))
    finally:
        drop(NAMED)


def test_what_the_service_dsn_can_make_without_create_does_not_block_the_next_start(role):
    """CREATE 없이도 만드는 것 — 큰 객체, 제 기본 권한, 임시 스키마의 객체(표·함수·시퀀스) — 은 원장에 닿지 않는다.
    세면 Service 의 DSN 을 쥔 쪽이 그것 하나로 다음 기동을 다 막는다(리뷰 4판 실측). 임시 표는 `kb_` 이름이어도 적용을
    막지 않는다."""
    dsn, _ = role
    migrations.grant_service(DSN, dsn)
    with psycopg.connect(dsn, autocommit=True) as squatter:
        squatter.execute("SELECT lo_create(0)")
        squatter.execute("ALTER DEFAULT PRIVILEGES GRANT SELECT ON TABLES TO PUBLIC")
        squatter.execute("CREATE TEMP TABLE kb_events (id int)")  # 세션이 열려 있는 동안 남는다
        squatter.execute("CREATE TEMP SEQUENCE t_d80_tmp_seq")
        squatter.execute("CREATE FUNCTION pg_temp.t_d80_tmp() RETURNS int LANGUAGE sql AS 'SELECT 1'")
        assert migrations.grant_service(DSN, dsn) == ROLE
        migrations.apply(DSN)


def test_the_runners_own_temp_schema_is_not_a_place_the_role_can_create(role):
    """러너 세션에 임시 스키마가 있으면 그 세션에서는 TEMP 가 있는 누구나 거기에 CREATE 로 잰다 — 정상 역할을 거절했다
    (리뷰 4판 실측 "스키마 pg_temp_3"). 러너는 임시 객체를 만들지 않지만, 세션을 다시 쓰는 풀러 뒤에서는 생긴다."""
    owner(sql.SQL("CREATE ROLE {} LOGIN").format(sql.Identifier(ROLE)))
    with psycopg.connect(DSN) as conn:
        conn.execute("CREATE TEMP TABLE t_d80_runner_tmp (id int)")
        conn.execute(migrations._PINNED_PATH)
        assert migrations._service_role_problems(conn, ROLE) is None
