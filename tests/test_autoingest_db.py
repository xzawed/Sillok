"""자동 색인의 DB 쪽 (D90 ①). 진짜 락과 진짜 순서 가드를 거친다."""

from __future__ import annotations

import logging

import psycopg
import pytest

from sillok import autoingest, config, service

import gitrepo
from dbcheck import DSN, needs_db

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
