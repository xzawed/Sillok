"""자동 색인의 DB 쪽 (D90 ①). 진짜 락과 진짜 순서 가드를 거친다."""

from __future__ import annotations

import json
import logging
import socket
import threading

import psycopg
import pytest

from sillok import autoingest, config, service

import gitrepo
from dbcheck import DSN, needs_db
from test_autoingest import _Child, _handshake

pytestmark = [needs_db]

PROJECT = "t_autoingest"
FM = "---\ntitle: T\ndoc_type: other\nstatus: current\nmodule: null\n---\n\n"


@pytest.fixture
def clean(db):
    def wipe():
        for table in ("kb_ingest_runs", "kb_documents"):
            db.execute(f"DELETE FROM {table} WHERE project = %s", (PROJECT,))

    wipe()
    yield
    wipe()


@pytest.fixture
def repo(tmp_path, clean):
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "a.md").write_text(FM + "# 가\n\n본문\n", encoding="utf-8", newline="\n")
    c1 = gitrepo.commit_all(tmp_path, "c1")
    (tmp_path / "docs" / "a.md").write_text(FM + "# 가\n\n본문 둘\n", encoding="utf-8", newline="\n")
    c2 = gitrepo.commit_all(tmp_path, "c2")
    return tmp_path, c1, c2


def _once(root) -> str:
    return autoingest.run_once(config.load({"DATABASE_URL": DSN}), str(root), PROJECT)


def test_first_session_indexes_then_the_next_is_up_to_date(repo):
    root, _, c2 = repo
    assert "run " in (first := _once(root)) and " ok " in first
    second = _once(root)
    assert "(up-to-date)" in second and c2[:12] in second


def test_a_session_on_an_older_commit_skips_behind(repo, db):
    root, c1, _ = repo
    assert " ok " in _once(root)
    gitrepo.git(root, "checkout", "-q", "--detach", c1)
    line = _once(root)
    assert "(behind)" in line and c1[:12] in line
    assert db.execute("SELECT count(*) AS n FROM kb_ingest_runs WHERE project = %s", (PROJECT,)).fetchone()["n"] == 1


def test_run_once_swallows_ingest_locked(repo):
    root, _, _ = repo
    with psycopg.connect(DSN, autocommit=True) as holder:
        holder.execute("SELECT pg_advisory_lock(hashtext(%s), hashtext(%s))", (service.LOCK_NAMESPACE, PROJECT))
        line = _once(root)
    assert "(locked)" in line and "\n" not in line


def test_a_skipped_session_writes_one_line_not_two(repo, caplog):
    """`up-to-date` 는 세션마다 나는 가장 흔한 결과다 — 서비스의 INFO 로그가 같은 사실을 한 줄 더 썼다 (1라운드 리뷰)."""
    root, _, _ = repo
    _once(root)
    caplog.clear()
    caplog.set_level(logging.INFO)
    assert "(up-to-date)" in _once(root)
    assert [r.getMessage() for r in caplog.records if r.levelno >= logging.INFO] == []


class _Door:
    """처음에는 닫혀 있다가 여는 순간부터 진짜 DB 로 잇는 문. 늦게 돌아온 망이다."""

    def __init__(self) -> None:
        self.want = psycopg.conninfo.conninfo_to_dict(DSN)
        hold = socket.socket()
        hold.bind(("127.0.0.1", 0))
        self.port = hold.getsockname()[1]
        hold.close()
        self.server: socket.socket | None = None

    @property
    def dsn(self) -> str:
        return psycopg.conninfo.make_conninfo(DSN, host="127.0.0.1", port=self.port)

    def open(self) -> None:
        self.server = socket.create_server(("127.0.0.1", self.port))
        threading.Thread(target=self._serve, daemon=True).start()

    def _serve(self) -> None:
        while True:
            try:
                here, _ = self.server.accept()
            except OSError:
                return
            there = socket.create_connection((self.want.get("host", "127.0.0.1"), int(self.want.get("port", 5432))))
            for a, b in ((here, there), (there, here)):
                threading.Thread(target=self._pump, args=(a, b), daemon=True).start()

    @staticmethod
    def _pump(a: socket.socket, b: socket.socket) -> None:
        try:
            while data := a.recv(65536):
                b.sendall(data)
        except OSError:
            pass
        finally:
            for s in (a, b):
                s.close()


def test_a_session_that_started_offline_gets_its_tools_and_its_index_back(repo):
    """DB 에 닿지 못한 채 뜬 `sillok mcp` 가 도구를 열고, 닿으면 그 세션에서 색인까지 한다 (D104)."""
    root, _, c2 = repo
    door = _Door()
    child = _Child(root, {"DATABASE_URL": door.dsn, "SILLOK_PROJECT": PROJECT}, code="import sys\nfrom sillok import cli\nsys.exit(cli.main(['mcp']))\n")

    def status(n: int) -> dict:
        child.send({"jsonrpc": "2.0", "id": n, "method": "tools/call", "params": {"name": "kb_status", "arguments": {"project": PROJECT}}})
        return json.loads(child.reply(120)["result"]["content"][0]["text"])

    try:
        assert "kb_status" in _handshake(child, 120)
        down = status(3)
        assert down["error"] == {"code": "UNAVAILABLE", "message": service.UNREACHABLE_MESSAGE}
        assert child.auto_lines() == []
        door.open()
        assert status(4)["ok"] is True
        assert " ok " in child.wait_auto_line(60)
        assert status(5)["data"]["last_run"]["commit_sha"] == c2
    finally:
        child.close()
        if door.server is not None:
            door.server.close()
