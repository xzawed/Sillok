"""D80 — Service 의 역할. 러너가 `DATABASE_URL` 의 역할을 `sillok_service` 에 넣고, 그 역할은 원장을 고치지 못한다.

`DSN` 은 표의 주인(compose 의 `POSTGRES_USER`)이다. 검사가 쓰는 Service 의 역할은 `sillok_test_*` 이고
검사마다 만들고 지운다 — 역할은 클러스터 전체의 것이라 다른 파일의 검사와 겹치지 않게 이름을 따로 둔다.
**같은 DSN 의 다른 사용자로 붙는다** — 이미지의 pg_hba 는 TCP 에 암호를 묻는다. 암호가 실제로 걸렸는지까지 잰다.
"""

from __future__ import annotations

import secrets

import psycopg
import psycopg.conninfo
import pytest
from psycopg import errors, sql

from sillok import migrations, service

from dbcheck import DSN, needs_db, require_walk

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
    require_walk()
    dsn, _ = role
    migrations.grant_service(DSN, dsn)
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "a.md").write_text(FM + "# 가\n\n역할 본문\n", encoding="utf-8")
    (tmp_path / "docs" / "b.md").write_text(FM + "# 나\n\n지울 본문\n", encoding="utf-8")

    run = service.ingest(dsn, PROJECT, str(tmp_path))
    assert run["status"] == "ok", run
    assert service.ingest(dsn, PROJECT, str(tmp_path))["status"] == "ok"  # 두 번째는 갱신 길을 탄다
    (tmp_path / "docs" / "a.md").write_text(FM + "# 가\n\n바뀐 본문\n", encoding="utf-8")
    assert service.ingest(dsn, PROJECT, str(tmp_path))["status"] == "ok"  # 청크를 지우고 다시 넣는다
    (tmp_path / "docs" / "b.md").unlink()
    run = service.ingest(dsn, PROJECT, str(tmp_path))  # 문서를 지운다. 나무가 비면 권한과 무관하게 failed 다 (D32)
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


@pytest.mark.parametrize(
    ("grant", "held"),
    [
        ("GRANT UPDATE ON kb_events TO {}", "UPDATE"),
        ("GRANT DELETE, TRUNCATE ON kb_events TO {}", "DELETE, TRUNCATE"),
        ("GRANT pg_write_all_data TO {}", "UPDATE, DELETE"),
    ],
)
def test_the_runner_refuses_a_role_that_can_still_change_the_ledger(role, grant, held):
    """방법이 아니라 결과를 잰다 — 누가 따로 준 권한도, 원장을 쓰는 다른 묶음도 같은 거절이다."""
    dsn, password = role
    owner(sql.SQL("CREATE ROLE {} LOGIN").format(sql.Identifier(ROLE)))
    owner(sql.SQL(grant).format(sql.Identifier(ROLE)))
    with pytest.raises(migrations.RoleRefused) as exc:
        migrations.grant_service(DSN, dsn)
    assert f"kb_events 에 {held} 를 가진다" in str(exc.value)
    assert password not in str(exc.value)
