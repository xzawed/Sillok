"""D100. DB 에 닿지 못하면 `UNAVAILABLE` 503 이고, 어떤 왕복도 시한 없이 기다리지 않는다.

DB 없이 도는 검사가 먼저다. DB 검사는 락 뒤에 선 질의 · 조용히 끊긴 망(가운데에 세운 중계기가 바이트를 멈춘다) ·
서버가 끊은 연결을 실제로 만든다.
"""

from __future__ import annotations

import logging
import socket
import threading
import time
from datetime import datetime, timezone

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg.conninfo import conninfo_to_dict, make_conninfo

from sillok import api, autoingest, cli, migrations, service
from sillok.config import Config

import gitrepo
from dbcheck import DSN, needs_db

DEAD_DSN = "postgresql://sillok:SeCrEt@127.0.0.1:1/sillok"
PROJECT = "t_unavailable"


def _client(dsn: str, tmp_path) -> TestClient:
    return TestClient(api.create_app(Config(
        database_url=dsn, host="127.0.0.1", port=8080, workspace=str(tmp_path), bearer_token="", project=PROJECT,
    )), base_url="http://127.0.0.1:8080")


# --- 붙지 못했다 -----------------------------------------------------------------------


def test_an_unreachable_database_is_unavailable_and_says_nothing_was_written(tmp_path, caplog):
    with caplog.at_level(logging.WARNING, logger=service.log.name):
        r = _client(DEAD_DSN, tmp_path).get(f"/v1/status?project={PROJECT}")
    assert r.status_code == 503
    assert r.json() == {"ok": False, "error": {"code": "UNAVAILABLE", "message": service.UNREACHABLE_MESSAGE}}
    assert "D100" in caplog.text and "SeCrEt" not in caplog.text  # 사유는 로그에만, 암호는 거기에도 없다


def test_a_dsn_nobody_can_read_is_still_a_server_fault(tmp_path):
    """형식이 틀린 DSN 은 다시 시도해도 같다 — 기다리면 풀리는 503 으로 말하지 않는다."""
    with pytest.raises(psycopg.ProgrammingError):
        service.connect("host=127.0.0.1 broken")


@pytest.mark.parametrize("message", ["failed to resolve host 'db.internal'", "", service.BUSY_MESSAGE])
def test_unavailable_carries_only_the_two_sentences(message):
    assert api.classify(service.Unavailable(message)) == (api.ErrorCode.UNAVAILABLE, service.LOST_MESSAGE)
    for known in (service.UNREACHABLE_MESSAGE, service.LOST_MESSAGE):
        assert api.classify(service.Unavailable(known, "host db.internal")) == (api.ErrorCode.UNAVAILABLE, known)


def test_a_framework_503_is_not_a_word_about_the_database():
    assert api._code_for_status(503) == api.ErrorCode.BUSY


def test_the_cli_prints_the_reason_on_one_line(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("SILLOK_WORKSPACE", str(tmp_path))
    monkeypatch.setenv("SILLOK_PROJECT", PROJECT)
    monkeypatch.setenv("DATABASE_URL", DEAD_DSN)
    assert cli.main(["ingest"]) == 1
    err = capsys.readouterr().err.strip()
    last = err.splitlines()[-1]
    assert last.startswith(service.UNREACHABLE_MESSAGE + ": ") and len(last) > len(service.UNREACHABLE_MESSAGE) + 5
    assert "Traceback" not in err and "SeCrEt" not in err


def test_the_session_line_says_the_database_was_not_reached(tmp_path, monkeypatch):
    monkeypatch.setattr(autoingest.gitsource, "has_origin", lambda root: False)
    cfg = Config(database_url=DEAD_DSN, host="127.0.0.1", port=8080, workspace=str(tmp_path), bearer_token="", project=PROJECT)
    assert service.UNREACHABLE_MESSAGE in autoingest.run_once(cfg, str(tmp_path), PROJECT)


def test_a_reason_cannot_draw_on_the_terminal(tmp_path, monkeypatch, capsys):
    """사유는 드라이버와 서버의 말이다 — 제어 문자를 그대로 찍으면 화면을 바꾼다 (D70)."""
    def lost(*_a, **_k):
        raise service.Unavailable(service.LOST_MESSAGE, "gone\x1b[2J")

    monkeypatch.setattr(service, "ingest", lost)
    monkeypatch.setenv("SILLOK_WORKSPACE", str(tmp_path))
    monkeypatch.setenv("SILLOK_PROJECT", PROJECT)
    monkeypatch.setenv("DATABASE_URL", DEAD_DSN)
    assert cli.main(["ingest"]) == 1
    err = capsys.readouterr().err
    assert "gone" in err and "\x1b" not in err


def test_a_query_log_that_cannot_connect_says_why(caplog):
    caplog.set_level(logging.WARNING, logger="sillok")
    service._log_query(
        DEAD_DSN, client="http", tool="search_docs", project=PROJECT, query="q", params={}, results=[], with_paths=True,
        started=time.perf_counter(),
    )
    line = next(r.getMessage() for r in caplog.records if "질의 로그" in r.getMessage())
    assert line.partition("): ")[2] and "SeCrEt" not in line and service.UNREACHABLE_MESSAGE not in line  # 문구는 OS 마다 다르다


def test_a_query_log_reason_cannot_draw_on_the_terminal(monkeypatch, caplog):
    def lost(*_a, **_k):
        raise service.Unavailable(service.LOST_MESSAGE, "gone\x1b[2J")

    monkeypatch.setattr(service, "connect", lost)
    caplog.set_level(logging.WARNING, logger="sillok")
    service._log_query(
        DEAD_DSN, client="http", tool="search_docs", project=PROJECT, query="q", params={}, results=[], with_paths=True,
        started=time.perf_counter(),
    )
    assert "gone" in caplog.text and "\x1b" not in caplog.text


# --- 시한 ----------------------------------------------------------------------------


def _drive(gen, answer, every: float = 0.01):
    """psycopg 의 기다림 고리 — 부를 때마다 `answer` 를 돌려준다(0 은 "아직 아무것도 오지 않았다")."""
    try:
        next(gen)
        while True:
            time.sleep(every)
            gen.send(answer)
    except StopIteration as done:
        return done.value


@pytest.mark.parametrize("answer", [0, 1], ids=["silent", "trickling"])
def test_a_round_trip_ends_at_its_limit_even_if_bytes_trickle_in(answer):
    def forever():
        while True:
            yield 1

    started = time.monotonic()
    with pytest.raises(service._TimedOut):
        _drive(service._within(forever(), 0.2), answer)
    assert 0.2 <= time.monotonic() - started < 2


def test_a_round_trip_inside_its_limit_returns_what_the_driver_returned():
    def quick():
        got = yield 1
        return ("done", got)

    def at_once():
        return "now"
        yield

    assert _drive(service._within(quick(), 5), 3) == ("done", 3)
    assert _drive(service._within(at_once(), 5), 0) == "now"


def test_a_long_read_is_allowed_more_time_than_a_ledger_write():
    assert service.LOG_LIMIT < service.REQUEST_LIMIT < service.INGEST_LIMIT


@pytest.mark.parametrize(("state", "lost"), [
    ("57P01", True), ("57P03", True), ("08006", True), ("25P03", True),
    ("57014", False), ("25P02", False), ("23505", False), (None, False),
])
def test_the_servers_goodbye_counts_even_before_the_socket_closes(state, lost):
    """작별의 말이 닫힘보다 먼저 닿는 틈은 만들 수 없어 판정식만 본다. `57014` 는 서버가 살아 있는 채 취소한 문장이다."""
    exc = psycopg.OperationalError()
    exc.sqlstate = state
    assert service._is_lost(exc, closed=False) is lost
    assert service._is_lost(exc, closed=True)


# --- 끊긴 연결 (DB) --------------------------------------------------------------------


@pytest.fixture
def slots(monkeypatch):
    slots = threading.BoundedSemaphore(1)
    monkeypatch.setattr(service, "_SLOTS", slots)
    yield slots
    assert slots.acquire(blocking=False), "자리가 돌아오지 않았다 (D82)"


def _event(title: str) -> dict:
    return {"project": PROJECT, "kind": "decision", "title": title, "summary": "본문", "result": "success",
            "occurred_at": datetime.now(timezone.utc).isoformat()}


@needs_db
def test_a_write_behind_a_lock_ends_at_the_limit_and_leaves_no_backend_waiting(monkeypatch, slots):
    """시한이 지나면 클라이언트만 떠나는 것이 아니라 서버의 질의도 끊는다 — 아니면 락이 풀릴 때까지 백엔드가 요청마다 쌓이고,
    락이 풀리는 순간 떠난 요청의 쓰기가 실린다."""
    monkeypatch.setattr(service, "REQUEST_LIMIT", 0.5)
    title = f"unavailable-{time.time_ns()}"
    with psycopg.connect(DSN) as holder, psycopg.connect(DSN, autocommit=True) as watch:
        holder.execute("LOCK TABLE kb_events IN ACCESS EXCLUSIVE MODE")
        release = threading.Timer(10, holder.rollback)  # 시한이 사라진 판에서 검사가 영영 서지 않게
        release.daemon = True
        release.start()
        started = time.monotonic()
        with pytest.raises(service.Unavailable) as caught:
            service.save_event(DSN, _event(title))
        assert time.monotonic() - started < 5
        assert str(caught.value) == service.LOST_MESSAGE and "0.5s" in caught.value.reason
        waiting = "SELECT count(*) FROM pg_locks l WHERE l.relation = 'kb_events'::regclass AND NOT l.granted"
        for _ in range(50):
            left = watch.execute(waiting).fetchone()[0]
            if not left:
                break
            time.sleep(0.05)
        assert left == 0, "떠난 요청의 백엔드가 락을 기다린다"
        release.cancel()
        holder.rollback()
        assert watch.execute("SELECT count(*) FROM kb_events WHERE title = %s", (title,)).fetchone()[0] == 0


class _Relay:
    """DSN 의 DB 로 바이트를 나르는 중계기. `freeze()` 뒤에는 연결을 닫지 않은 채 아무것도 나르지 않는다 — 조용히 끊긴 망이다."""

    def __init__(self) -> None:
        there = conninfo_to_dict(DSN)
        self._to = (there.get("host") or "127.0.0.1", int(there.get("port") or 5432))
        self._frozen = threading.Event()
        self._open: list[socket.socket] = []
        self._door = socket.create_server(("127.0.0.1", 0))
        self.dsn = make_conninfo(DSN, host="127.0.0.1", port=self._door.getsockname()[1], sslmode="disable")
        threading.Thread(target=self._accept, daemon=True).start()

    def _accept(self) -> None:
        while True:
            try:
                near, _ = self._door.accept()
            except OSError:
                return
            self._open.append(near)
            if self._frozen.is_set():
                continue
            far = socket.create_connection(self._to)
            self._open.append(far)
            for a, b in ((near, far), (far, near)):
                threading.Thread(target=self._carry, args=(a, b), daemon=True).start()

    def _carry(self, a: socket.socket, b: socket.socket) -> None:
        try:
            while data := a.recv(65536):
                if self._frozen.is_set():
                    return
                b.sendall(data)
        except OSError:
            pass

    def freeze(self) -> None:
        self._frozen.set()
        give_up = threading.Timer(10, self.close)  # 시한이 사라진 판에서 검사가 영영 서지 않게
        give_up.daemon = True
        give_up.start()

    def close(self) -> None:
        for s in (self._door, *self._open):
            try:
                s.shutdown(socket.SHUT_RDWR)  # `close` 만으로는 recv 에 선 스레드가 연결을 쥔다 — 백엔드가 락을 쥔 채 남는다
            except OSError:
                pass
            s.close()


@pytest.fixture
def relay():
    relay = _Relay()
    yield relay
    relay.close()


@needs_db
def test_a_network_that_went_silent_does_not_hold_the_request(monkeypatch, slots, relay):
    """TCP 는 상대가 사라진 것을 모른다 — 시한이 없던 판은 운영체제가 포기할 때까지(기본값으로 수십 분) 섰다."""
    monkeypatch.setattr(service, "REQUEST_LIMIT", 0.5)
    monkeypatch.setattr(service, "CANCEL_LIMIT", 0.5)
    started = time.monotonic()
    with pytest.raises(service.Unavailable) as caught:
        with service.connect(relay.dsn) as conn:
            assert conn.execute("SELECT 1 AS one").fetchone()["one"] == 1  # 대조 — 중계기는 나른다
            relay.freeze()
            conn.execute("SELECT 1")
    assert str(caught.value) == service.LOST_MESSAGE
    assert time.monotonic() - started < 5


@needs_db
@pytest.mark.parametrize("autocommit", [False, True])
def test_a_connection_the_server_ends_is_lost_not_a_server_fault(slots, autocommit):
    with pytest.raises(service.Unavailable) as caught:
        with service.connect(DSN, autocommit=autocommit) as conn:
            conn.execute("SELECT pg_terminate_backend(pg_backend_pid())")
    assert str(caught.value) == service.LOST_MESSAGE


@needs_db
def test_the_first_reason_survives_a_body_that_swallowed_it(slots, caplog):
    """끊긴 까닭은 첫 오류에만 있다. 그것을 삼키고 같은 연결을 다시 쓰면 드라이버는 "닫혔다" 라고만 한다."""
    caplog.set_level(logging.WARNING, logger="sillok")
    with pytest.raises(service.Unavailable) as caught:
        with service.connect(DSN, autocommit=True) as conn:
            with pytest.raises(psycopg.Error):
                conn.execute("SELECT pg_terminate_backend(pg_backend_pid())")
            conn.execute("SELECT 1")
    assert "administrator command" in caught.value.reason


@needs_db
def test_a_lost_connection_reason_hides_the_password_and_control_characters(slots, caplog):
    caplog.set_level(logging.WARNING, logger="sillok")
    with pytest.raises(service.Unavailable) as caught:
        with service.connect(DSN, autocommit=True) as conn:
            conn._dsn = DEAD_DSN  # 이 연결의 암호는 `sillok` 이라 문구에 흔하다
            conn.execute("DO $$ BEGIN RAISE EXCEPTION USING ERRCODE = '57P01', MESSAGE = E'gone SeCrEt \\x1b[2J'; END $$")
    assert "gone" in caught.value.reason and "SeCrEt" not in caught.value.reason
    assert "SeCrEt" not in caplog.text and "\x1b" not in caplog.text


@needs_db
def test_a_connection_lost_before_commit_is_lost_even_if_the_body_succeeded(slots):
    """몸은 성공했고 `COMMIT` 이 끊긴 연결에 부딪힌다 — 쓰였는지 아무도 모르는 바로 그 자리다."""
    with pytest.raises(service.Unavailable) as caught:
        with service.connect(DSN) as conn:
            pid = conn.execute("SELECT pg_backend_pid() AS pid").fetchone()["pid"]
            with psycopg.connect(DSN, autocommit=True) as other:
                other.execute("SELECT pg_terminate_backend(%s, 5000)", (pid,))
    assert str(caught.value) == service.LOST_MESSAGE


@needs_db
def test_a_refused_statement_on_a_live_connection_is_not_unavailable(slots):
    """대조 — 서버가 문장을 거절한 것은 연결이 끊긴 것이 아니다. 다시 시도해도 같다."""
    with pytest.raises(psycopg.errors.UndefinedTable):
        with service.connect(DSN) as conn:
            conn.execute("SELECT * FROM kb_no_such_table")


@needs_db
def test_our_own_refusal_inside_a_connection_keeps_its_code(slots):
    with pytest.raises(service.NotFound):
        with service.connect(DSN) as conn:
            conn.close()
            raise service.NotFound(service.NOT_FOUND_EVENT)


@needs_db
def test_ingest_waits_longer_than_a_request(monkeypatch, tmp_path):
    seen = []
    real = service.connect
    monkeypatch.setattr(service, "connect", lambda dsn, **k: seen.append(k.get("limit")) or real(dsn, **k))
    service.ingest(DSN, PROJECT, str(tmp_path))
    assert seen == [service.INGEST_LIMIT]


@needs_db
def test_the_query_log_waits_less_than_a_request(monkeypatch):
    seen = []
    real = service.connect
    monkeypatch.setattr(service, "connect", lambda dsn, **k: seen.append(k.get("limit")) or real(dsn, **k))
    service.search_events(DSN, {"project": PROJECT, "query": "q"})
    assert seen == [None, service.LOG_LIMIT]


@needs_db
def test_an_index_run_that_lost_its_connection_says_the_first_reason(monkeypatch, tmp_path, slots, relay):
    """색인은 첫 오류를 삼키고 닫힌 연결로 뒷정리를 한다 — 사유가 `the connection is closed` 뿐이던 자리다."""
    gitrepo.init(tmp_path)
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "a.md").write_text("# a\n\n본문\n", encoding="utf-8")
    gitrepo.commit_all(tmp_path)
    monkeypatch.setattr(service, "INGEST_LIMIT", 0.5)
    monkeypatch.setattr(service, "CANCEL_LIMIT", 0.5)
    real = service.gitsource.commit_time
    monkeypatch.setattr(service.gitsource, "commit_time", lambda *a: relay.freeze() or real(*a))
    with pytest.raises(service.Unavailable) as caught:
        service.ingest(relay.dsn, PROJECT, str(tmp_path))
    assert str(caught.value) == service.LOST_MESSAGE
    assert caught.value.reason == "no answer from the database within 0.5s"


# --- 시작 확인 (D104) -----------------------------------------------------------------------


_CHECKS = [migrations.service_only, migrations.check_service_only]


@needs_db
@pytest.mark.parametrize("check", _CHECKS)
def test_a_check_on_a_silent_network_ends_and_counts_as_unreachable(check, monkeypatch):
    """도구 호출 안에서 돈다 — 끝나지 않으면 그 뒤의 모든 도구가 줄을 선다."""
    relay = _Relay()
    pinned = migrations._PINNED_PATH

    real = psycopg.Connection.execute

    def execute(self, query, *args, **kwargs):
        if query is pinned:
            relay.freeze()
        return real(self, query, *args, **kwargs)

    monkeypatch.setattr(psycopg.Connection, "execute", execute)
    monkeypatch.setattr(migrations, "CHECK_LIMIT", 0.5)
    started = time.monotonic()
    try:
        with pytest.raises(migrations.Unreachable):
            check(relay.dsn)
    finally:
        relay.close()
    assert time.monotonic() - started < 8


@needs_db
@pytest.mark.parametrize("check", _CHECKS)
@pytest.mark.parametrize(("sql", "lost"), [("SELECT pg_terminate_backend(pg_backend_pid())", True), ("SELECT 1/0", False)])
def test_only_a_lost_connection_is_unreachable(check, sql, lost, monkeypatch):
    """확인하는 도중에 끊긴 것은 기다리면 된다. 연결은 살아 있는데 서버가 거절한 문장은 아니다."""
    monkeypatch.setattr(migrations, "_PINNED_PATH", sql)
    with pytest.raises(migrations.ConnectionFailed) as failed:
        check(DSN)
    assert isinstance(failed.value, migrations.Unreachable) is lost


@needs_db
@pytest.mark.parametrize("lost", [True, False])
def test_the_last_look_through_the_service_dsn_has_a_limit_too(lost, monkeypatch):
    """역할을 넣은 뒤 그 DSN 으로 붙어 보는 자리다. 날 드라이버 예외면 도구가 `INTERNAL` 을 답하고, 시한이 없으면 모든 도구가 줄을 선다."""
    role = "t_d104_last"
    real = migrations._connect

    def connect(dsn, name, timed=False):
        conn = real(dsn, name, timed)
        if name == "DATABASE_URL":
            assert timed
            broken = "SELECT pg_terminate_backend(pg_backend_pid())" if lost else "SELECT 1/0"
            run = conn.execute
            monkeypatch.setattr(conn, "execute", lambda *a, **k: run(broken))
        return conn

    monkeypatch.setattr(migrations, "_connect", connect)
    try:
        with pytest.raises(migrations.ConnectionFailed) as failed:
            migrations.grant_service(DSN, psycopg.conninfo.make_conninfo(DSN, user=role, password="pw-d104"))
    finally:
        with psycopg.connect(DSN, autocommit=True) as conn:
            conn.execute(f"DROP ROLE IF EXISTS {role}")
    assert isinstance(failed.value, migrations.Unreachable) is lost
