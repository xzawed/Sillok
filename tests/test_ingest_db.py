"""5단계 ingest 의 DB 경로 (D30 · D31 · D32).

workspace 는 `tmp_path` 로 만든다. 작업 트리를 마운트하지 않는 이유는
그러면 검사가 저장소의 지금 내용에 묶여 문서를 고칠 때마다 깨지기 때문이다 (D30).
원천은 커밋 트리다 (D88) — `run` 은 나무를 커밋하고 색인한다. 커밋하지 않은 것은 보이지 않는다.
"""

from __future__ import annotations

import os
import subprocess

import psycopg
import pytest
from psycopg.rows import dict_row

from sillok import service

import gitrepo
from dbcheck import DSN, LABEL_PURGE, LABEL_SIZES, needs_db

PROJECT = "t_step5"
FM = "---\ntitle: T\ndoc_type: other\nstatus: current\nmodule: null\n---\n\n"

pytestmark = [needs_db]


@pytest.fixture
def clean(db):
    def wipe():
        for table in ("kb_ingest_runs", "kb_documents"):
            db.execute(f"DELETE FROM {table} WHERE project = %s", (PROJECT,))

    wipe()
    yield PROJECT
    wipe()


@pytest.fixture
def write(tmp_path):
    """Path 에는 속성을 붙일 수 없다. 쓰기 헬퍼를 따로 둔다."""

    def _write(rel, text):
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
        return path

    return _write


@pytest.fixture
def workspace(tmp_path, write):
    write("docs/a.md", FM + "# 가\n\n본문 가\n")
    write("adr/b.md", FM + "# 나\n\n본문 나\n")
    write("README.md", "# 루트\n\n소개\n")
    return tmp_path


def run(workspace, project=PROJECT):
    return gitrepo.ingest(DSN, project, workspace)


def _entry(workspace, path, data: bytes, mode="100644"):
    """작업 트리를 거치지 않고 커밋에 항목을 넣는다 — 줄바꿈 · 제어 문자 이름은 Windows 파일시스템이 만들지 못하지만
    Linux 에서 커밋한 트리에는 있을 수 있고, 어느 PC 든 그 트리를 읽는다 (D88). UTF-8 이 아닌 이름은 APFS(macOS)가
    만들지 못한다(EILSEQ, 2026-12-22 러너 실측) — 그것도 이 길로 넣는다. 다음 색인은 `_ingest_tree` 로."""
    gitrepo.add_entry(workspace, mode, gitrepo.blob(workspace, data), path, message=f"entry {path!r}")


def _ingest_tree(workspace, project=PROJECT):
    """커밋을 새로 만들지 않고 색인한다 — `run` 의 `add -A` 는 작업 트리에 없는 `_entry` 항목을 지운다."""
    return service.ingest(DSN, project, str(workspace))


def docs(db, project=PROJECT):
    return db.execute(
        "SELECT path, doc_type, title, module, content_hash, indexed_at, commit_sha"
        # 스캔 순서와 같은 바이트 순서로 본다. 기본 ORDER BY 는 DB 콜레이션 순서다.
        " FROM kb_documents WHERE project = %s ORDER BY path COLLATE \"C\"",
        (project,),
    ).fetchall()


def chunks(db, project=PROJECT):
    return db.execute(
        "SELECT d.path, c.chunk_idx, c.heading_path, c.content, c.embedding"
        " FROM kb_chunks c JOIN kb_documents d ON d.id = c.document_id"
        " WHERE d.project = %s ORDER BY d.path COLLATE \"C\", c.chunk_idx",
        (project,),
    ).fetchall()


# --- 첫 색인 ---------------------------------------------------------------


def test_first_run_indexes_the_d9_paths(db, clean, workspace):
    got = run(workspace)
    assert got["status"] == "ok"
    assert got["files_seen"] == 3
    assert got["files_changed"] == 3
    assert got["files_deleted"] == 0
    assert got["chunks_upserted"] == 3
    assert got["skipped"] == []
    # D88 ④: 이 run 이 읽은 커밋이다 — 작업 트리를 커밋한 HEAD (origin 이 없다).
    head = gitrepo.git(workspace, "rev-parse", "HEAD")
    assert got["commit_sha"] == head

    rows = docs(db)
    assert [r["path"] for r in rows] == ["README.md", "adr/b.md", "docs/a.md"]
    readme = next(r for r in rows if r["path"] == "README.md")
    # D29: 루트 README 는 경로와 첫 H1 에서 유도한다.
    assert (readme["doc_type"], readme["title"], readme["module"]) == ("readme", "루트", None)
    # 행도 그 커밋을 갖는다 (D88 ④).
    assert {r["commit_sha"] for r in rows} == {head}


def test_chunks_carry_the_heading_path(db, clean, workspace):
    run(workspace)
    rows = [r for r in chunks(db) if r["path"] == "docs/a.md"]
    assert [(r["chunk_idx"], r["heading_path"], r["content"]) for r in rows] == [(0, "가", "본문 가")]


def test_tsv_is_generated_from_heading_and_content(db, clean, workspace):
    """발췌 입력식(`ts_headline`)과 tsv 생성식이 같은 것을 보는지 잠근다 (D33 §8 · D86).

    파이썬에서 이어 붙이면 같은 규칙의 세 번째 사본이 생겨 이 검사가 물지 않는다.
    """
    run(workspace)
    bad = db.execute(
        "SELECT count(*) AS n FROM kb_chunks c JOIN kb_documents d ON d.id = c.document_id"
        " WHERE d.project = %s"
        " AND to_tsvector('simple', " + service.CHUNK_TEXT_SQL + ") IS DISTINCT FROM c.tsv",
        (PROJECT,),
    ).fetchone()["n"]
    assert bad == 0


# --- 재실행과 재색인 --------------------------------------------------------


def test_second_run_changes_nothing(db, clean, workspace):
    """변경 판정의 근거는 content_hash 하나다 (D30 §2)."""
    run(workspace)
    before = {r["path"]: r["indexed_at"] for r in docs(db)}
    got = run(workspace)
    assert got["files_seen"] == 3
    assert got["files_changed"] == 0
    assert got["chunks_upserted"] == 0
    assert {r["path"]: r["indexed_at"] for r in docs(db)} == before


def _rows(db):
    return {
        r["path"]: r
        for r in db.execute(
            "SELECT path, content_hash, indexed_at, source_mtime, title, rules_version, commit_sha FROM kb_documents"
            " WHERE project = %s",
            (PROJECT,),
        ).fetchall()
    }


def test_a_rules_bump_rebuilds_a_same_hash_document(db, clean, workspace, write):
    """D71. 유도 규칙이 바뀌면 본문이 같아도 청크와 메타를 다시 만든다 — 해시만 보면 낡은 heading_path 가 영영 남았다
    (감사 F099: `event_stats` 가 `eventstats`). `indexed_at` 은 내용이 바뀐 시각이라 그대로이고 `files_changed` 에 세지 않는다."""
    write("docs/c.md", FM + "## `event_stats` 응답\n\n본문 다\n")
    run(workspace)
    # 옛 판의 행을 흉내 낸다 — 옛 규칙이 남긴 heading_path 와 판 0.
    db.execute(
        "UPDATE kb_chunks SET heading_path = 'eventstats 응답' WHERE document_id ="
        " (SELECT id FROM kb_documents WHERE project = %s AND path = 'docs/c.md')",
        (PROJECT,),
    )
    db.execute("UPDATE kb_documents SET rules_version = 0 WHERE project = %s", (PROJECT,))
    before = _rows(db)
    chunk_ids = _chunk_ids(db)
    # 시각을 정한 새 커밋 — 판만 낡은 재작성도 행을 쓰므로 `commit_sha`·`source_mtime` 이 짝으로 바뀐다 (D88 ④).
    sha = gitrepo.commit_all(workspace, "later", at=1_700_000_000)

    got = service.ingest(DSN, PROJECT, str(workspace))
    assert got["status"] == "ok"
    assert got["files_changed"] == 0
    assert got["chunks_upserted"] == len(chunks(db))
    after = _rows(db)
    for path, row in after.items():
        assert row["rules_version"] == service.ingest_rules.RULES_VERSION
        assert row["content_hash"] == before[path]["content_hash"]
        assert row["indexed_at"] == before[path]["indexed_at"], "내용이 바뀌지 않았다 (D71)"
        assert row["commit_sha"] == sha
        assert row["source_mtime"].timestamp() == 1_700_000_000
    assert [c["heading_path"] for c in chunks(db) if c["path"] == "docs/c.md"] == ["event_stats 응답"]
    # 청크가 새로 들어갔다 — 그래서 벡터는 NULL 이 되고 백필이 채운다 (D71 ② · D31).
    assert not chunk_ids & _chunk_ids(db)
    assert all(c["embedding"] is None for c in chunks(db))

    # 판이 맞으면 다시 쓰지 않는다 (D30 §2 그대로) — 새 커밋이어도 행은 옛 커밋을 그대로 갖는다 (D88 ④).
    again = run(workspace)
    assert again["chunks_upserted"] == 0
    assert _rows(db) == after


def _chunk_ids(db) -> set[int]:
    return {
        r["id"]
        for r in db.execute(
            "SELECT c.id FROM kb_chunks c JOIN kb_documents d ON d.id = c.document_id WHERE d.project = %s",
            (PROJECT,),
        ).fetchall()
    }


def test_a_newer_rules_version_is_left_alone(db, clean, workspace):
    """D71 ② 는 `>=` 다 — 새 판의 코드가 쓴 행을 옛 판의 코드가 다시 쓰지 않는다.

    순서 가드가 먼저 `outdated-software` 로 건너뛴다 (D89). 그 분기까지 가는 것은 `force` 로 부른 run 이다 —
    가드 없이 재면 건너뜀의 0 이 단언을 채워 `>=` 를 `==` 로 바꿔도 통과했다 (PR #163 1라운드 리뷰)."""
    run(workspace)
    db.execute(
        "UPDATE kb_documents SET rules_version = %s WHERE project = %s",
        (service.ingest_rules.RULES_VERSION + 1, PROJECT),
    )
    assert run(workspace)["skip_reason"] == "outdated-software"
    got = gitrepo.ingest(DSN, PROJECT, workspace, force=True)
    assert (got["status"], got["chunks_upserted"]) == ("ok", 0)
    assert {r["rules_version"] for r in _rows(db).values()} == {service.ingest_rules.RULES_VERSION + 1}


def test_a_changed_body_stores_the_current_rules_version(db, clean, workspace, write):
    """새로 넣거나 본문이 바뀐 문서는 지금 판으로 적힌다 — 다음 run 이 판 때문에 다시 쓰지 않는다.
    본문이 바뀐 쪽은 D30 §2 그대로 `indexed_at` 을 올리고 `source_mtime` 을 새로 적는다 — 이제 그것이 플래그에 달렸다."""
    run(workspace)
    before = _rows(db)
    write("docs/a.md", FM + "# 가\n\n바뀐 본문\n")
    sha = gitrepo.commit_all(workspace, "edit", at=1_700_000_000)
    got = service.ingest(DSN, PROJECT, str(workspace))
    assert got["files_changed"] == 1
    after = _rows(db)
    assert {r["rules_version"] for r in after.values()} == {service.ingest_rules.RULES_VERSION}
    assert after["docs/a.md"]["indexed_at"] > before["docs/a.md"]["indexed_at"]
    assert after["docs/a.md"]["source_mtime"].timestamp() == 1_700_000_000
    assert after["docs/a.md"]["commit_sha"] == sha
    for path in ("adr/b.md", "README.md"):
        assert after[path]["indexed_at"] == before[path]["indexed_at"]
        # 쓰지 않은 행은 옛 커밋을 그대로 갖는다 (D88 ④).
        assert after[path]["commit_sha"] == before[path]["commit_sha"] != sha


def test_line_ending_change_alone_is_not_a_change(db, clean, workspace):
    """같은 커밋을 두 OS 에서 색인해도 전량 재색인이 되지 않는다."""
    run(workspace)
    path = workspace / "docs" / "a.md"
    path.write_bytes(path.read_text(encoding="utf-8").replace("\n", "\r\n").encode())
    assert run(workspace)["files_changed"] == 0


def test_reindex_replaces_chunks_and_keeps_the_document_row(db, clean, workspace, write):
    """재색인은 문서 행을 유지한 채 청크만 지우고 다시 넣는다 (D30 §4)."""
    run(workspace)
    doc_id = db.execute(
        "SELECT id FROM kb_documents WHERE project = %s AND path = 'docs/a.md'", (PROJECT,)
    ).fetchone()["id"]

    write("docs/a.md", FM + "# 가\n\n바뀐 본문\n\n## 새 절\n\n둘\n")
    got = run(workspace)
    assert got["files_changed"] == 1
    assert got["chunks_upserted"] == 2

    same = db.execute(
        "SELECT id FROM kb_documents WHERE project = %s AND path = 'docs/a.md'", (PROJECT,)
    ).fetchone()["id"]
    assert same == doc_id
    rows = [r for r in chunks(db) if r["path"] == "docs/a.md"]
    assert [r["heading_path"] for r in rows] == ["가", "가 > 새 절"]


# --- 삭제 (D30 §4) ----------------------------------------------------------


def test_missing_file_is_deleted_with_its_chunks(db, clean, workspace):
    run(workspace)
    (workspace / "docs" / "a.md").unlink()
    got = run(workspace)
    assert got["files_deleted"] == 1
    # 삭제는 files_changed 에 접지 않는다 — 접으면 원장에서 사라진다.
    assert got["files_changed"] == 0
    assert [r["path"] for r in docs(db)] == ["README.md", "adr/b.md"]
    assert all(r["path"] != "docs/a.md" for r in chunks(db))


def test_empty_scan_deletes_nothing_and_fails(db, clean, workspace, tmp_path):
    """--workspace 를 잘못 준 한 번이 인덱스를 통째로 지우는 것이 유일한 파국이다."""
    run(workspace)
    empty = tmp_path / "empty"
    empty.mkdir()
    # 빈 나무는 다른 저장소다 — 순서 가드가 먼저 건너뛴다 (D89). 가드를 지나도 빈 스캔이 지우지 않는지는 `force` 로 본다.
    assert run(empty)["skip_reason"] == "unknown-base"
    got = gitrepo.ingest(DSN, PROJECT, empty, force=True)
    assert got["status"] == "failed"
    assert got["files_deleted"] == 0
    assert len(docs(db)) == 3


def test_skipped_file_is_not_a_deletion_candidate(db, clean, workspace):
    """제외를 삭제 후보로 삼으면 링크로 바꾸는 것만으로 문서가 지워진다."""
    run(workspace)
    target = workspace / "docs" / "a.md"
    body = target.read_text(encoding="utf-8")
    target.unlink()
    outside = workspace.parent / "moved.md"
    outside.write_text(body, encoding="utf-8", newline="\n")
    try:
        target.symlink_to(outside)
    except (OSError, NotImplementedError):
        pytest.skip("이 환경에서는 심볼릭 링크를 만들 수 없다")

    got = run(workspace)
    assert got["skipped"] == [{"path": "docs/a.md", "reason": "symlink"}]
    # 링크가 된 파일은 색인 대상이 아니지만 **지우지도 않는다.**
    assert got["files_deleted"] == 0
    assert "docs/a.md" in [r["path"] for r in docs(db)]


# --- run 행과 status (D32) --------------------------------------------------


def test_run_row_records_the_counters_and_status(db, clean, workspace):
    got = run(workspace)
    row = db.execute(
        "SELECT * FROM kb_ingest_runs WHERE id = %s", (got["run_id"],)
    ).fetchone()
    assert row["status"] == "ok"
    assert row["error"] is None
    assert row["finished_at"] is not None
    assert (row["files_seen"], row["files_changed"], row["files_deleted"]) == (3, 3, 0)


def test_failed_run_records_the_error(db, clean, tmp_path):
    empty = tmp_path / "none"
    empty.mkdir()
    got = run(empty)
    row = db.execute("SELECT * FROM kb_ingest_runs WHERE id = %s", (got["run_id"],)).fetchone()
    assert row["status"] == "failed"
    assert row["error"]
    assert len(row["error"]) <= service.ERROR_MAX


def test_an_unreadable_document_leaves_the_rest_indexed(db, clean, workspace, write):
    """문서 하나를 못 읽어도 정렬상 뒤의 문서가 실리고 사라진 문서가 지워진다 (D98 ①②). 예전에는 그 자리에서 멈췄다."""
    run(workspace)
    (workspace / "docs" / "bad.md").write_bytes(b"\xff\xfe\x00\x01")
    write("docs/z_after.md", FM + "# 뒤\n\n뒤의 본문\n")
    (workspace / "adr" / "b.md").unlink()
    got = run(workspace)
    assert got["status"] == "partial"
    assert got["failed"] == [{"path": "docs/bad.md", "reason": "not-utf8"}]
    assert (got["files_seen"], got["files_changed"], got["files_deleted"], got["files_failed"]) == (4, 1, 1, 1)
    assert [r["path"] for r in docs(db)] == ["README.md", "docs/a.md", "docs/z_after.md"]
    row = db.execute("SELECT * FROM kb_ingest_runs WHERE id = %s", (got["run_id"],)).fetchone()
    assert (row["status"], row["files_failed"], row["failures"]) == ("partial", 1, got["failed"])
    assert row["error"] == "UTF-8 로 읽을 수 없다: docs/bad.md"
    assert row["finished_at"] is not None


@pytest.mark.parametrize(("data", "reason"), [(b"\xff\xfe\x00\x01", "not-utf8"), (b"# N\n\na\x00b\n", "nul")])
def test_an_indexed_document_that_became_unreadable_loses_its_old_row(db, clean, workspace, data, reason):
    """옛 청크를 두면 지금은 없는 글이 표시 없이 검색에 나온다 (D98 ②)."""
    run(workspace)
    (workspace / "docs" / "a.md").write_bytes(data)
    got = run(workspace)
    assert (got["status"], got["files_deleted"]) == ("partial", 1)
    assert got["failed"] == [{"path": "docs/a.md", "reason": reason}]
    assert [r["path"] for r in docs(db)] == ["README.md", "adr/b.md"]


def test_a_run_that_reads_nothing_fails_and_deletes_nothing(db, clean, workspace):
    """하나도 읽지 못했으면 0건 스캔과 같다 — `partial` 로 삭제를 반영하면 색인이 통째로 빈다 (D98 ①)."""
    run(workspace)
    for rel in ("docs/a.md", "adr/b.md", "README.md"):
        (workspace / rel).write_bytes(b"\xff")
    got = run(workspace)
    assert (got["status"], got["files_failed"], got["files_deleted"]) == ("failed", 3, 0)
    assert [f["path"] for f in got["failed"]] == ["README.md", "adr/b.md", "docs/a.md"]
    assert len(docs(db)) == 3
    # 문서의 사유가 이미 다 있다 — run 의 사유를 따로 만들지 않는다.
    assert service.kb_status(DSN, PROJECT)["last_run"]["failures"] == got["failed"]


def test_the_row_keeps_the_first_failures_and_the_whole_count(db, clean, workspace):
    """`kb_status` 는 모델이 읽는다 — 목록은 자르고 수는 다 센다 (D98 ③). 응답의 `failed` 는 자르지 않는다."""
    many = service.FAILURES_KEPT + 3
    for i in range(many):
        (workspace / "docs" / f"bad{i:02}.md").write_bytes(b"\xff")
    got = run(workspace)
    assert (got["status"], got["files_failed"], len(got["failed"])) == ("partial", many, many)
    last = service.kb_status(DSN, PROJECT)["last_run"]
    assert last["files_failed"] == many
    assert last["failures"] == got["failed"][: service.FAILURES_KEPT]


def test_status_reports_the_last_run_whatever_its_status(db, clean, workspace, tmp_path):
    """`last_ingest_at` 의 null 은 "돈 적이 없다" 와 "매번 실패한다" 를 가르지 못했다 (D98 ⑥)."""
    assert service.kb_status(DSN, PROJECT)["last_run"] is None
    empty = tmp_path / "none"
    empty.mkdir()
    failed = run(empty)
    got = service.kb_status(DSN, PROJECT)
    assert got["last_ingest_at"] is None
    last = got["last_run"]
    assert set(last) == {"status", "started_at", "finished_at", "commit_sha", "files_failed", "failures"}  # `error` 는 싣지 않는다 (D32)
    assert (last["status"], last["commit_sha"], last["files_failed"]) == ("failed", failed["commit_sha"], 0)
    assert last["failures"] == [{"path": None, "reason": "no-docs"}]
    assert last["finished_at"] is not None

    ok = run(workspace)
    last = service.kb_status(DSN, PROJECT)["last_run"]
    assert (last["status"], last["commit_sha"], last["failures"]) == ("ok", ok["commit_sha"], [])
    # 카운터를 쓰기 전의 행(도는 중이거나 죽은 run)도 읽는다.
    db.execute("INSERT INTO kb_ingest_runs (project, status) VALUES (%s, 'running')", (PROJECT,))
    last = service.kb_status(DSN, PROJECT)["last_run"]
    assert (last["status"], last["finished_at"], last["commit_sha"], last["files_failed"], last["failures"]) == (
        "running", None, "", 0, [],
    )


@pytest.mark.parametrize("exc", [psycopg.errors.DiskFull("disk"), psycopg.errors.InsufficientPrivilege("no")])
def test_a_database_failure_that_is_not_the_document_stops_the_run(db, clean, workspace, write, monkeypatch, exc):
    """다음 문서에서도 같을 오류를 문서마다 `error` 로 적으면 삭제까지 반영한다 (D98 ①)."""
    run(workspace)
    tried = []

    def boom(conn, project, item, *a, **k):
        tried.append(item)
        raise exc

    monkeypatch.setattr(service, "_write_document", boom)
    (workspace / "docs" / "m_bad.md").write_bytes(b"\xff")
    write("docs/n1.md", FM + "# 새\n")
    write("docs/n2.md", FM + "# 새\n")
    (workspace / "adr" / "b.md").unlink()
    got = run(workspace)
    assert (got["status"], got["files_deleted"], len(tried)) == ("failed", 0, 1)
    assert got["failed"] == [{"path": "docs/m_bad.md", "reason": "not-utf8"}]
    assert _error(db, got["run_id"]).startswith("docs/n1.md: ")
    # run 의 사유가 맨 앞이다 — 문서의 실패가 많아도 잘려 나가지 않는다 (D98 ③).
    assert service.kb_status(DSN, PROJECT)["last_run"]["failures"] == [{"path": None, "reason": "error"}, *got["failed"]]


def test_a_document_too_large_for_the_database_keeps_its_old_row(db, clean, workspace, monkeypatch):
    """한도는 이 프로그램의 사정이다 — 지우면 검색에서 사라진다 (D98 ②). SQLSTATE 54 는 `DataError` 가 아니다."""
    run(workspace)

    def boom(*a, **k):
        raise psycopg.errors.ProgramLimitExceeded("string is too long for tsvector")

    monkeypatch.setattr(service, "_write_document", boom)
    (workspace / "docs" / "a.md").write_text(FM + "# 가\n\n바뀐 본문\n", encoding="utf-8", newline="\n")
    got = run(workspace)
    assert (got["status"], got["files_deleted"]) == ("partial", 0)
    assert got["failed"] == [{"path": "docs/a.md", "reason": "too-large"}]
    assert "본문 가" in _texts(db)


def test_a_stale_running_row_is_reclaimed(db, clean, workspace):
    """락이 그 행이 죽었다는 증거다 — 살아 있었다면 락을 못 얻었다."""
    stale = db.execute(
        "INSERT INTO kb_ingest_runs (project, status) VALUES (%s, 'running') RETURNING id",
        (PROJECT,),
    ).fetchone()["id"]
    run(workspace)
    row = db.execute("SELECT * FROM kb_ingest_runs WHERE id = %s", (stale,)).fetchone()
    assert row["status"] == "failed"
    assert row["error"] == service.INTERRUPTED
    assert row["failures"] == [{"path": None, "reason": service.INTERRUPTED}]  # D98 ③
    # 언제 죽었는지 모르는데 지금 시각을 넣으면 그것이 새 거짓말이다.
    assert row["finished_at"] is None


def test_a_foreign_taxonomy_value_is_stored_as_written(db, clean, workspace, write):
    """남의 저장소의 말을 접지 않는다 — `rejected` 가 `current` 로 읽히면 안 된다 (D98 ⑤). 검증도 CHECK 도 없다 (D25)."""
    write("docs/bad.md", "---\ntitle: T\ndoc_type: 발명\nstatus: rejected\nmodule: null\n---\n\nx\n")
    got = run(workspace)
    assert (got["status"], got["failed"]) == ("ok", [])
    row = db.execute(
        "SELECT doc_type, status FROM kb_documents WHERE project = %s AND path = 'docs/bad.md'", (PROJECT,)
    ).fetchone()
    assert (row["doc_type"], row["status"]) == ("발명", "rejected")


# --- 동시 실행 (D32) --------------------------------------------------------


def test_second_run_is_rejected_while_the_lock_is_held(db, clean, workspace):
    """블로킹 락은 매달린다 — 느린 색인과 구분되지 않는다. 그래서 즉시 거절한다."""
    with psycopg.connect(DSN, row_factory=dict_row) as holder:
        holder.autocommit = True
        got = holder.execute(
            "SELECT pg_try_advisory_lock(hashtext(%s), hashtext(%s)) AS got",
            (service.LOCK_NAMESPACE, PROJECT),
        ).fetchone()["got"]
        assert got
        try:
            with pytest.raises(service.IngestLocked) as exc:
                run(workspace)
            assert str(exc.value) == service.LOCKED_MESSAGE
        finally:
            holder.execute(
                "SELECT pg_advisory_unlock(hashtext(%s), hashtext(%s))",
                (service.LOCK_NAMESPACE, PROJECT),
            )
    # 거절된 시도는 행을 만들지 않는다.
    assert db.execute(
        "SELECT count(*) AS n FROM kb_ingest_runs WHERE project = %s", (PROJECT,)
    ).fetchone()["n"] == 0


def test_a_different_project_is_not_blocked(db, clean, workspace):
    other = PROJECT + "_other"
    with psycopg.connect(DSN, row_factory=dict_row) as holder:
        holder.autocommit = True
        holder.execute(
            "SELECT pg_try_advisory_lock(hashtext(%s), hashtext(%s))",
            (service.LOCK_NAMESPACE, other),
        )
        try:
            assert run(workspace)["status"] == "ok"
        finally:
            holder.execute(
                "SELECT pg_advisory_unlock(hashtext(%s), hashtext(%s))",
                (service.LOCK_NAMESPACE, other),
            )


def test_the_lock_is_released_when_the_run_ends(db, clean, workspace):
    """serve 는 장수 프로세스다. 안 풀면 세션 락이 남는다."""
    run(workspace)
    assert run(workspace)["status"] == "ok"


# --- 트랜잭션 경계 (D32) ----------------------------------------------------


def test_each_file_is_committed_on_its_own(db, clean, workspace, monkeypatch):
    """autocommit 을 안 켜면 파일 단위 커밋이 조용히 사라진다.

    블록 밖 문장 하나가 암묵 트랜잭션을 열면 이후 트랜잭션 블록이 전부
    세이브포인트가 되어 run 전체가 한 트랜잭션이 된다 — 실패가 아니라 통과로 나온다.
    그래서 **별도 연결에서** 그 행이 이미 보이는지 확인한다.
    """
    seen: list[int] = []
    real = service._write_document

    def spy(conn, project, doc):
        out = real(conn, project, doc)
        with psycopg.connect(DSN, row_factory=dict_row) as other:
            seen.append(
                other.execute(
                    "SELECT count(*) AS n FROM kb_documents WHERE project = %s", (project,)
                ).fetchone()["n"]
            )
        return out

    monkeypatch.setattr(service, "_write_document", spy)
    run(workspace)
    # 파일마다 커밋됐다면 밖에서 본 수가 1, 2, 3 으로 는다.
    assert seen == [1, 2, 3]


def test_a_document_sends_its_chunks_in_one_batch(db, clean, workspace, write, monkeypatch):
    """2026-12-18 감사 — 청크마다 INSERT 하면 문서 한 편이 청크 수만큼 왕복한다(잰 값은 `_write_document` 의 주석).

    문서마다 `executemany` 한 번이고, 청크 INSERT 를 `execute` 로 보내는 길은 없다. 행은 그대로 다 들어간다.
    청크가 없는 문서도 빈 배치 하나로 지나간다.
    """
    write("docs/many.md", FM + "".join(f"## 절 {i}\n\n본문 {i}\n\n" for i in range(7)))
    write("docs/empty.md", FM + "# 빈\n")
    batches: list[int] = []
    single: list[str] = []
    real_execute, real_many = psycopg.Cursor.execute, psycopg.Cursor.executemany

    def execute(self, query, *args, **kwargs):
        if "INSERT INTO kb_chunks" in str(query):
            single.append(str(query))
        return real_execute(self, query, *args, **kwargs)

    def executemany(self, query, params_seq, *args, **kwargs):
        rows = list(params_seq)
        if "INSERT INTO kb_chunks" in str(query):
            batches.append(len(rows))
        return real_many(self, query, rows, *args, **kwargs)

    monkeypatch.setattr(psycopg.Cursor, "execute", execute)
    monkeypatch.setattr(psycopg.Cursor, "executemany", executemany)
    got = run(workspace)
    monkeypatch.undo()

    assert single == []
    assert len(batches) == got["files_changed"] == 5
    assert sum(batches) == got["chunks_upserted"] == len(chunks(db))
    assert sorted(batches)[0] == 0 and max(batches) == 7


def test_a_batch_that_fails_in_the_database_rolls_the_whole_document_back(db, clean, workspace, monkeypatch):
    """#138 리뷰 — 실패하는 청크 INSERT 가 일괄 전송 안에서 나도 문서 하나가 통째로 되돌아간다 (D32).

    다른 실패 검사는 `_write_document` 를 통째로 바꿔 이 길에 닿지 않는다. 여기서는 재색인 때 같은 `chunk_idx` 를
    둘 내게 해 `UNIQUE (document_id, chunk_idx)` 가 배치의 둘째 행에서 터지게 한다 — 사유에 그 제약 이름이 있어야
    다른 실패 길(쓰기 전 검증 따위)이 아니라 이 길을 지난 것이다. 옛 문서 행과 옛 청크(DELETE 전)가 남고,
    같은 연결에서 run 이 `partial` 로 닫힌다(연결이 성하다는 증거, D98). 고친 뒤 다음 run 은 새 본문으로 회복한다.
    """
    run(workspace)
    before_docs = db.execute(
        "SELECT path, content_hash FROM kb_documents WHERE project = %s ORDER BY path", (PROJECT,)
    ).fetchall()
    before = [(c["path"], c["chunk_idx"], c["content"]) for c in chunks(db)]
    real_chunks = service.ingest_rules.measured_chunks

    def twins(path, body, limit):
        pieces, size = real_chunks(path, body, limit)
        return ([pieces[0], pieces[0]] if pieces else pieces), size

    monkeypatch.setattr(service.ingest_rules, "measured_chunks", twins)
    (workspace / "docs" / "a.md").write_text(FM + "# 가\n\n바뀐 본문\n", encoding="utf-8", newline="\n")
    got = run(workspace)
    monkeypatch.undo()

    assert got["status"] == "partial"
    assert got["failed"] == [{"path": "docs/a.md", "reason": "error"}]
    row = db.execute("SELECT status, error FROM kb_ingest_runs WHERE id = %s", (got["run_id"],)).fetchone()
    assert row["status"] == "partial"
    assert row["error"].startswith("docs/a.md: ")
    assert "kb_chunks_document_id_chunk_idx_key" in row["error"]
    assert db.execute(
        "SELECT path, content_hash FROM kb_documents WHERE project = %s ORDER BY path", (PROJECT,)
    ).fetchall() == before_docs
    assert [(c["path"], c["chunk_idx"], c["content"]) for c in chunks(db)] == before
    assert run(workspace)["status"] == "ok"
    assert "바뀐 본문" in next(c["content"] for c in chunks(db) if c["path"] == "docs/a.md")


# --- 임베딩 패스가 없다 (D86) --------------------------------------------


def test_the_run_has_no_embedding_pass_and_leaves_vectors_alone(db, clean, workspace):
    """D86. 백필이 없다 — 응답에 임베딩 필드가 없고, 상태는 `ok` 이며, 컬럼은 손대지 않는다.

    **값이 있는 벡터도 그대로다.** 바뀌지 않은 문서는 다시 쓰지 않으므로(D30) 넣어 둔 값이 남아야 한다 —
    run 이 그 컬럼을 지우거나 채우는 길이 생기면 이 검사가 문다.
    """
    got = run(workspace)
    assert got["status"] == "ok"
    assert not {k for k in got if "embed" in k or k == "chunks_pending"}, sorted(got)
    assert all(r["embedding"] is None for r in chunks(db))

    known = "[" + ",".join(["0.5"] + ["0"] * 1535) + "]"
    db.execute(
        "UPDATE kb_chunks SET embedding = %s::vector WHERE document_id IN"
        " (SELECT id FROM kb_documents WHERE project = %s)",
        (known, PROJECT),
    )
    db.commit()
    again = run(workspace)
    assert again["status"] == "ok" and again["files_changed"] == 0
    assert all(r["embedding"] is not None for r in chunks(db))


# --- HTTP 얼굴 (D32) --------------------------------------------------------


def _client(workspace):
    from fastapi.testclient import TestClient

    gitrepo.commit_all(workspace)  # 원천은 커밋이다 (D88)

    from sillok import api
    from sillok.config import Config

    return TestClient(
        api.create_app(
            Config(
                database_url=DSN,
                host="127.0.0.1",
                port=8080,
                workspace=str(workspace),
                bearer_token="",
                project=PROJECT,  # 라벨 (D89 ⑤)
            )
        ),
        base_url="http://127.0.0.1:8080",  # D67: 토큰 없는 앱은 루프백 Host 만 받는다
        raise_server_exceptions=False,
    )


def test_http_ingest_returns_the_same_envelope(db, clean, workspace):
    """같은 Service 함수의 HTTP 얼굴이고 인자까지 같다 (D20·D30)."""
    res = _client(workspace).post("/v1/ingest", json={"project": PROJECT})
    assert res.status_code == 200
    body = res.json()
    assert body["ok"] is True
    assert body["data"]["status"] == "ok"
    assert body["data"]["files_seen"] == 3
    # error 는 응답에 싣지 않는다 (D32).
    assert "error" not in body["data"]


def test_http_ingest_rejects_a_concurrent_run_with_conflict(db, clean, workspace):
    """**발신 경로를 잠근다.** 이 핸들러가 없으면 락 거절이 포괄 예외에 걸려

    409 가 아니라 500 으로 나간다 — 상태 매핑 표만 봐서는 드러나지 않는 자리다 (D32).
    """
    with psycopg.connect(DSN, row_factory=dict_row) as holder:
        holder.autocommit = True
        holder.execute(
            "SELECT pg_try_advisory_lock(hashtext(%s), hashtext(%s))",
            (service.LOCK_NAMESPACE, PROJECT),
        )
        try:
            res = _client(workspace).post("/v1/ingest", json={"project": PROJECT})
        finally:
            holder.execute(
                "SELECT pg_advisory_unlock(hashtext(%s), hashtext(%s))",
                (service.LOCK_NAMESPACE, PROJECT),
            )

    assert res.status_code == 409
    assert res.json() == {
        "ok": False,
        "error": {"code": "CONFLICT", "message": service.LOCKED_MESSAGE},
    }


def test_http_ingest_rejects_a_missing_project(db, clean, workspace):
    """D25 의 검증은 HTTP 얼굴에서도 같은 코드로 나간다."""
    res = _client(workspace).post("/v1/ingest", json={})
    assert res.status_code == 422
    assert res.json()["error"]["code"] == "VALIDATION"


def test_an_unknown_run_status_is_rejected(db, clean, workspace, monkeypatch):
    """D25 는 DDL 에 CHECK 를 넣지 않기로 했다 — 값 집합을 지키는 것은 이 가드뿐이다.

    아무도 읽지 않는 값 집합은 틀려도 드러나지 않는다.
    """
    real = service._finish
    monkeypatch.setattr(
        service, "_finish", lambda conn, run_id, status, error, counters, failures: real(
            conn, run_id, "발명한상태", error, counters, failures
        )
    )
    with pytest.raises(service.IngestFailed, match="unknown ingest status"):
        run(workspace)


@pytest.mark.parametrize("item", [{"path": None, "reason": "nul"}, {"path": "docs/a.md", "reason": "git"}])
def test_an_unknown_failure_reason_is_rejected(db, clean, workspace, monkeypatch, item):
    """사유는 닫힌 코드이고 run 의 것과 문서의 것이 다르다 (D98 ③)."""
    real = service._finish
    monkeypatch.setattr(service, "_finish", lambda *a: real(*a[:-1], [item]))
    with pytest.raises(service.IngestFailed, match="unknown failure reason"):
        run(workspace)


def test_kb_status_counts_exactly_the_declared_statuses(db, clean, workspace):
    """last_ingest_at 이 세는 집합 (D32). **기대값을 리터럴로 못 박는다.**

    상수와 대조하면 상수를 바꿀 때 기대값도 같이 바뀌어 자기 자신과 비교하게 된다 —
    주입으로 확인했다: COUNTED 에 failed 를 더해도 그런 검사는 그대로 통과한다.
    """
    # `partial` 은 읽을 수 있는 문서를 다 실은 run 이다 (D98) — `last_ingest_at` 이 센다.
    assert service.INGEST_STATUSES == {"running", "ok", "partial", "failed"}
    assert service.INGEST_COUNTED_STATUSES == {"ok", "partial"}
    for status, counted in (("ok", True), ("partial", True), ("failed", False)):
        db.execute("DELETE FROM kb_ingest_runs WHERE project = %s", (clean,))
        db.execute(
            "INSERT INTO kb_ingest_runs (project, finished_at, status)"
            " VALUES (%s, now(), %s)",
            (clean, status),
        )
        got = service.kb_status(DSN, clean)["last_ingest_at"]
        assert (got is not None) == counted, f"{status} 처리가 D32 와 다르다"


# --- run 행이 생긴 뒤의 실패는 전부 failed 로 끝나고 정상 반환한다 (D32 — 2026-09-26 감사 F070) --------


def test_an_unexpected_failure_on_one_document_is_that_documents(db, clean, workspace, monkeypatch):
    """예전에는 failed 를 적고 다시 올려 HTTP 가 INTERNAL 500, CLI 가 트레이스백이었다.
    D32: run 행이 생긴 모든 경우에 ok:true 와 data.status 다. D98: 나머지는 이어 간다."""
    run(workspace)

    def boom(*a, **k):
        raise OSError("디스크가 사라졌다")

    monkeypatch.setattr(service, "_write_document", boom)
    (workspace / "docs" / "new.md").write_text(FM + "# 새\n\n본문\n", encoding="utf-8", newline="\n")
    got = run(workspace)
    assert got["status"] == "partial"
    assert got["failed"] == [{"path": "docs/new.md", "reason": "error"}]
    row = db.execute("SELECT status, error FROM kb_ingest_runs WHERE id = %s", (got["run_id"],)).fetchone()
    assert row["status"] == "partial"
    assert "디스크가 사라졌다" in row["error"]


def test_a_failure_outside_the_documents_returns_failed(db, clean, workspace, monkeypatch):
    """문서 밖(나열)에서 난 예외는 run 의 실패다 — 정상 반환하고 삭제를 반영하지 않는다 (D32 · D98 ①)."""
    run(workspace)

    def boom(*a, **k):
        raise OSError("디스크가 사라졌다")

    monkeypatch.setattr(service.gitsource, "list_entries", boom)
    got = run(workspace)
    assert (got["status"], got["files_deleted"], got["failed"]) == ("failed", 0, [])
    assert "디스크가 사라졌다" in _error(db, got["run_id"])
    assert len(docs(db)) == 3


def test_a_foreign_reason_attribute_is_not_a_run_reason(db, clean, workspace, monkeypatch):
    """`UnicodeError.reason` 은 자유 문구다 — 닫힌 코드로 읽으면 `_finish` 가 거절해 run 이 `running` 으로 남고 500 이 됐다
    (#171 1차 리뷰 실측)."""

    def boom(*a, **k):
        "\U0001f600".encode("cp949")

    monkeypatch.setattr(service.gitsource, "commit_time", boom)
    got = run(workspace)
    assert (got["status"], got["failed"]) == ("failed", [])
    assert service.kb_status(DSN, PROJECT)["last_run"]["failures"] == [{"path": None, "reason": "error"}]


def test_a_statement_level_db_error_names_the_document(db, clean, workspace, monkeypatch, caplog):
    """OSError 만 보면 '문장 수준 DB 오류' 를 다시 올리는 회귀가 초록이었다 (2026-09-26 리뷰 주입).
    사유에 어느 파일인지 붙고, 서버 로그에는 트레이스백이 남는다 (D21)."""
    import logging

    run(workspace)

    def boom(*a, **k):
        raise psycopg.errors.DataError("string is too long for tsvector")

    monkeypatch.setattr(service, "_write_document", boom)
    (workspace / "docs" / "long.md").write_text(FM + "# 긴\n\n본문\n", encoding="utf-8", newline="\n")
    with caplog.at_level(logging.ERROR, logger="sillok.service"):
        got = run(workspace)
    assert got["status"] == "partial"
    assert got["failed"] == [{"path": "docs/long.md", "reason": "error"}]
    row = db.execute("SELECT error FROM kb_ingest_runs WHERE id = %s", (got["run_id"],)).fetchone()
    assert row["error"].startswith("docs/long.md: ")
    assert "tsvector" in row["error"]
    assert any(r.exc_info for r in caplog.records if r.name == "sillok.service")


def test_an_expected_failure_leaves_no_traceback(db, clean, workspace, caplog):
    """디코드·NUL 은 예상한 실패다 — 사유 한 줄이면 되고 트레이스백은 소음이다."""
    import logging

    (workspace / "docs" / "nulbyte.md").write_bytes(b"# N\n\na\x00b\n")
    with caplog.at_level(logging.ERROR, logger="sillok.service"):
        assert run(workspace)["status"] == "partial"
    assert not [r for r in caplog.records if r.name == "sillok.service" and r.levelno >= logging.ERROR]


def test_a_nul_document_is_reported_with_its_path(db, clean, workspace):
    run(workspace)
    (workspace / "docs" / "nulbyte.md").write_bytes(b"# N\n\na\x00b\n")
    got = run(workspace)
    assert got["status"] == "partial"
    assert got["failed"] == [{"path": "docs/nulbyte.md", "reason": "nul"}]
    assert got["files_deleted"] == 0
    assert len(docs(db)) == 3
    assert "docs/nulbyte.md" in _error(db, got["run_id"])


def test_http_ingest_reports_a_failed_run_as_ok_true(db, clean, workspace, monkeypatch):
    def boom(*a, **k):
        raise OSError("x")

    monkeypatch.setattr(service, "_write_document", boom)
    res = _client(workspace).post("/v1/ingest", json={"project": PROJECT})
    assert res.status_code == 200
    body = res.json()
    assert body["ok"] is True
    assert body["data"]["status"] == "failed"
    assert "error" not in body["data"]  # 사유는 HTTP 에 싣지 않는다 (D32)


def test_the_cli_prints_the_failure_reason(db, clean, workspace, monkeypatch, capsys):
    """사유가 `kb_ingest_runs.error` 에만 있어 5432 를 열지 않고는 볼 수 없었다. stderr 에 싣는다 (D32·D19)."""
    from sillok import cli

    (workspace / "docs" / "nulbyte.md").write_bytes(b"# N\n\na\x00b\n")
    gitrepo.commit_all(workspace)
    monkeypatch.setenv("SILLOK_PROJECT", PROJECT)
    monkeypatch.setenv("DATABASE_URL", DSN)
    monkeypatch.setenv("SILLOK_WORKSPACE", str(workspace))
    assert cli.main(["ingest", "--project", PROJECT]) == 1  # `partial` 도 1 이다 (D98 ⑦)
    err = capsys.readouterr().err
    assert "못 실음 docs/nulbyte.md (nul)" in err
    assert err.rstrip().endswith("NUL 을 담을 수 없다: docs/nulbyte.md")


# --- 파일시스템의 가장자리 (D30 §1 · D36 · D70) ------------------------------


def _link(link, target, *, directory=False):
    try:
        link.symlink_to(target, target_is_directory=directory)
    except (OSError, NotImplementedError):
        pytest.skip("이 환경에서는 심볼릭 링크를 만들 수 없다")


def _move_out(workspace, rel):
    """workspace 안의 디렉터리를 밖으로 옮기고 그 자리를 링크로 바꾼다."""
    inside = workspace / rel
    outside = workspace.parent / f"{workspace.name}-{rel.replace('/', '-')}-real"
    inside.rename(outside)
    _link(inside, outside, directory=True)
    return outside


def _error(db, run_id):
    return db.execute("SELECT error FROM kb_ingest_runs WHERE id = %s", (run_id,)).fetchone()["error"]


def _texts(db):
    return " ".join(r["content"] for r in chunks(db))


def test_a_linked_directory_keeps_the_rows_under_it(db, clean, workspace, write):
    """디렉터리를 링크로 바꾸는 것만으로 그 아래 문서가 지워졌다 — `skip 은 삭제 후보가 아니다` 의 한 층 위 (D30 §1)."""
    write("docs/sub/c.md", FM + "# 다\n\n본문 다\n")
    run(workspace)
    outside = _move_out(workspace, "docs/sub")
    (outside / "secret.md").write_text(FM + "# 비밀\n\n밖에 있는 비밀\n", encoding="utf-8", newline="\n")

    got = run(workspace)
    assert got["status"] == "ok"
    assert got["skipped"] == [{"path": "docs/sub", "reason": "symlink"}]
    assert got["files_deleted"] == 0
    paths = [r["path"] for r in docs(db)]
    assert "docs/sub/c.md" in paths
    assert "docs/sub/secret.md" not in paths


def test_a_linked_top_level_docs_is_reported_and_keeps_its_rows(db, clean, workspace):
    """`docs` 자체가 링크면 경로 판정에 걸리지 않아 조용히 사라졌고 docs/** 가 전부 지워졌다."""
    run(workspace)
    _move_out(workspace, "docs")

    got = run(workspace)
    assert got["status"] == "ok"
    assert {"path": "docs", "reason": "symlink"} in got["skipped"]
    assert got["files_deleted"] == 0
    assert "docs/a.md" in [r["path"] for r in docs(db)]


def test_a_link_prefix_does_not_keep_a_sibling(db, clean, workspace, write):
    """대조군. 접두는 `링크 + '/'` 다 — 슬래시가 없으면 `docs/sub` 가 `docs/sub2.md` 를 살린다."""
    write("docs/sub/c.md", FM + "# 다\n\n본문 다\n")
    write("docs/sub2.md", FM + "# 라\n\n본문 라\n")
    run(workspace)
    _move_out(workspace, "docs/sub")
    (workspace / "docs" / "sub2.md").unlink()

    got = run(workspace)
    assert got["status"] == "ok"
    assert got["files_deleted"] == 1
    paths = [r["path"] for r in docs(db)]
    assert "docs/sub/c.md" in paths
    assert "docs/sub2.md" not in paths


undecodable_names = pytest.mark.skipif(
    os.fsencode("\udcff") != b"\xff",
    reason="이름에 비-UTF-8 바이트를 넣을 수 있는 파일시스템 인코딩이 아니다",
)


@undecodable_names
def test_an_undecodable_md_name_is_reported_with_a_display_path(db, clean, workspace):
    """예전에는 정렬 키가 터져 사유에 경로가 없었다 (D70 ②)."""
    run(workspace)
    _entry(workspace, os.fsdecode(b"docs/\xff.md"), FM.encode("utf-8"))

    got = _ingest_tree(workspace)
    assert got["status"] == "partial"
    assert got["failed"] == [{"path": "docs/\\udcff.md", "reason": "name"}]
    assert got["files_deleted"] == 0
    # 문구까지 본다 — 이 판정이 빠져도 드라이버의 인코드 오류가 경로를 달고 와 `in` 은 초록이었다 (2026-09-26 주입).
    assert _error(db, got["run_id"]) == "경로를 UTF-8 로 담을 수 없다: docs/\\udcff.md"


@undecodable_names
def test_failures_come_in_sort_order(db, clean, workspace, write):
    """이름 실패도 **정렬 순서의 제자리에서** 난다 (D30 §2 · D70 ②). 예전 구현은 스캔에서 터뜨려
    앞 순서의 NUL 실패보다 먼저 나왔고, 앞 파일의 변경도 색인되지 않았다 (2026-09-26 리뷰 실측)."""
    run(workspace)
    write("docs/0.md", FM + "# 영\n\n새로 바뀐 본문\n")
    (workspace / "docs" / "a.md").write_bytes(FM.encode("utf-8") + b"a\x00b\n")
    gitrepo.commit_all(workspace)
    _entry(workspace, os.fsdecode(b"docs/\xff.md"), FM.encode("utf-8"))

    got = _ingest_tree(workspace)
    assert got["status"] == "partial"
    assert _error(db, got["run_id"]) == "NUL 을 담을 수 없다: docs/a.md"  # 순서상 먼저인 실패
    assert [f["reason"] for f in got["failed"]] == ["nul", "name"]
    assert got["files_changed"] == 1  # docs/0.md
    assert "새로 바뀐 본문" in _texts(db)
    assert got["files_seen"] == 5


@undecodable_names
def test_an_undecodable_link_name_is_not_a_prefix_key(db, clean, workspace, write):
    """표시형 링크 이름이 접두 키가 되면 글자 그대로 같은 **진짜 디렉터리**의 옛 행을 살린다 (D70 ②, 2026-09-26 리뷰)."""
    literal = "docs/\\udcff"
    write(literal + "/k.md", FM + "# 글자 그대로\n\n본문\n")
    run(workspace)
    assert literal + "/k.md" in [r["path"] for r in docs(db)]

    (workspace / literal / "k.md").unlink()
    (workspace / literal).rmdir()
    gitrepo.commit_all(workspace)
    _entry(workspace, os.fsdecode(b"docs/\xff"), b"/nowhere", mode="120000")

    got = _ingest_tree(workspace)
    assert got["status"] == "ok"
    assert got["skipped"] == [{"path": literal, "reason": "symlink"}]
    assert got["files_deleted"] == 1
    assert literal + "/k.md" not in [r["path"] for r in docs(db)]


def test_rows_and_the_run_carry_the_commit_and_its_time(db, clean, workspace):
    """원천은 커밋이다 (D88 ④). 행 · run 행 · 응답이 같은 SHA 를 갖고, `source_mtime` 은 그 커밋의 committer 시각이다."""
    sha = gitrepo.commit_all(workspace, "first", at=1_700_000_123)
    got = service.ingest(DSN, PROJECT, str(workspace))
    assert got["status"] == "ok" and got["commit_sha"] == sha
    run_row = db.execute("SELECT commit_sha FROM kb_ingest_runs WHERE id = %s", (got["run_id"],)).fetchone()
    assert run_row["commit_sha"] == sha
    rows = _rows(db)
    assert {r["commit_sha"] for r in rows.values()} == {sha}
    assert {r["source_mtime"].timestamp() for r in rows.values()} == {1_700_000_123}


def test_uncommitted_changes_are_not_indexed(db, clean, workspace, write):
    """커밋하지 않은 수정은 보이지 않는다 (D88 의 대가). 작업 트리를 고쳐도 색인은 커밋 그대로다."""
    run(workspace)
    before = _rows(db)
    write("docs/a.md", FM + "# 가\n\n커밋하지 않은 수정\n")
    write("docs/new.md", FM + "# 새\n\n커밋하지 않은 새 문서\n")
    (workspace / "adr" / "b.md").unlink()
    got = service.ingest(DSN, PROJECT, str(workspace))
    assert got["status"] == "ok"
    assert (got["files_changed"], got["files_deleted"]) == (0, 0)
    assert _rows(db) == before


def test_the_origin_default_branch_is_the_source_not_local_head(db, clean, tmp_path_factory):
    """대상은 `origin/HEAD` 다 (D88 ①). 푸시하지 않은 로컬 커밋은 색인되지 않는다."""
    upstream = tmp_path_factory.mktemp("upstream")
    (upstream / "docs").mkdir()
    (upstream / "docs" / "a.md").write_text(FM + "# 가\n\n올라간 본문\n", encoding="utf-8", newline="\n")
    pushed = gitrepo.commit_all(upstream, "pushed")
    clone = tmp_path_factory.mktemp("clone") / "repo"
    gitrepo.git(upstream.parent, "clone", "-q", str(upstream), str(clone))
    (clone / "docs" / "a.md").write_text(FM + "# 가\n\n로컬에만 있는 본문\n", encoding="utf-8", newline="\n")
    local = gitrepo.commit_all(clone, "local only")
    assert local != pushed
    got = service.ingest(DSN, PROJECT, str(clone))
    assert got["status"] == "ok" and got["commit_sha"] == pushed
    assert "로컬에만" not in _texts(db)
    assert "올라간 본문" in _texts(db)


def test_a_row_on_an_abandoned_commit_moves_to_the_new_one(db, clean, workspace):
    """본문이 같아도 행의 커밋이 새 커밋의 조상이 아니면 새 커밋으로 다시 찍는다 (D88 ④) — 기록을 다시 쓴 뒤
    그대로 두면 버려진 커밋을 가리켜 새 클론에서 그 행을 열 수 없다. 청크와 `indexed_at` 은 그대로다."""
    run(workspace)
    before = _rows(db)
    chunk_ids = _chunk_ids(db)
    # 같은 나무를 뿌리 없는 새 기록으로 다시 쓴다 — 옛 커밋은 새 커밋의 조상이 아니다.
    gitrepo.git(workspace, "checkout", "-q", "--orphan", "rewritten")
    sha = gitrepo.commit_all(workspace, "rewritten", at=1_700_000_456)
    got = service.ingest(DSN, PROJECT, str(workspace), force=True)
    assert got["status"] == "ok" and got["commit_sha"] == sha
    assert (got["files_changed"], got["chunks_upserted"]) == (0, 0)
    after = _rows(db)
    for path, row in after.items():
        assert row["commit_sha"] == sha
        assert row["source_mtime"].timestamp() == 1_700_000_456
        assert row["indexed_at"] == before[path]["indexed_at"]
    assert _chunk_ids(db) == chunk_ids


def test_a_row_on_a_commit_this_repository_lacks_is_restamped_and_the_run_is_ok(db, clean, workspace):
    """이 저장소에 없는 커밋도 조상이 아니다 — 다시 찍고, run 은 실패하지 않는다 (D88 ④, 1라운드 리뷰)."""
    sha = run(workspace)["commit_sha"]
    chunk_ids = _chunk_ids(db)
    db.execute("UPDATE kb_documents SET commit_sha = %s WHERE project = %s", ("f" * 40, PROJECT))
    got = service.ingest(DSN, PROJECT, str(workspace))
    assert got["status"] == "ok" and (got["files_changed"], got["chunks_upserted"]) == (0, 0)
    assert {row["commit_sha"] for row in _rows(db).values()} == {sha}
    assert _chunk_ids(db) == chunk_ids


def test_stale_rules_win_over_a_restamp(db, clean, workspace):
    """판이 낡은 행은 커밋이 조상이 아니어도 다시 찍기가 아니라 다시 쓰기다 — 청크를 새로 만든다 (D88 ④ · D71, 1라운드 리뷰)."""
    sha = run(workspace)["commit_sha"]
    chunk_ids = _chunk_ids(db)
    db.execute("UPDATE kb_documents SET rules_version = 0, commit_sha = %s WHERE project = %s", ("f" * 40, PROJECT))
    got = service.ingest(DSN, PROJECT, str(workspace))
    # 판만 낡은 재작성은 `files_changed` 에 세지 않는다 (D71) — 청크 수로 다시 쓴 것을 본다.
    assert got["status"] == "ok" and got["files_changed"] == 0 and got["chunks_upserted"] == len(chunks(db))
    rows = _rows(db)
    assert {row["commit_sha"] for row in rows.values()} == {sha}
    assert _chunk_ids(db).isdisjoint(chunk_ids)


def test_an_automatic_run_measures_a_partial_clone_and_still_leaves_a_run(db, clean, workspace, write):
    """크기를 재는 길도 없는 blob · 없는 트리를 만난다 — 거기서 죽으면 사유가 run 에 남지 않는다 (D105 ②)."""
    write("docs/zz_last.md", FM + "# 끝\n\n본문\n")
    sha = gitrepo.commit_all(workspace, "zz")
    gitrepo.drop_blob(workspace, sha, "docs/zz_last.md")
    got = service.ingest(DSN, PROJECT, str(workspace), auto=True)
    assert (got["status"], got["failed"]) == ("partial", [{"path": "docs/zz_last.md", "reason": "blob-missing"}])
    gitrepo.drop_blob(workspace, sha, "docs")  # 트리 객체다
    got = service.ingest(DSN, PROJECT, str(workspace), auto=True)
    assert got["status"] == "failed" and got["run_id"] is not None and _error(db, got["run_id"])


def test_a_missing_blob_is_that_documents_failure(db, clean, workspace, write):
    """부분 클론에서 받지 않은 blob 은 빈 본문이 아니라 그 경로의 실패다 — 다른 문서는 색인된다
    (D88 대가 · D98 ①, 2라운드 리뷰). 빈 본문으로 떨어지면 run 이 `ok` 로 끝나 문서가 비었다."""
    write("docs/zz_last.md", FM + "# 끝\n\n본문\n")
    sha = gitrepo.commit_all(workspace, "zz")
    gitrepo.drop_blob(workspace, sha, "docs/zz_last.md")
    got = service.ingest(DSN, PROJECT, str(workspace))
    assert got["status"] == "partial"
    assert got["failed"] == [{"path": "docs/zz_last.md", "reason": "blob-missing"}]
    assert _error(db, got["run_id"]).startswith("docs/zz_last.md:")
    paths = [r["path"] for r in docs(db)]
    assert "docs/zz_last.md" not in paths
    assert "docs/a.md" in paths


def test_a_missing_blob_keeps_the_row_another_pc_wrote(db, clean, workspace, write):
    """blob 이 없는 것은 이 PC 의 사정이다 — 지우면 다른 PC 가 실은 문서가 사라진다 (D98 ②)."""
    run(workspace)
    write("docs/a.md", FM + "# 가\n\n새 본문\n")
    sha = gitrepo.commit_all(workspace, "new a")
    gitrepo.drop_blob(workspace, sha, "docs/a.md")
    got = service.ingest(DSN, PROJECT, str(workspace))
    assert (got["status"], got["files_deleted"]) == ("partial", 0)
    assert "본문 가" in _texts(db)


def test_git_s_own_words_stay_on_this_pc(db, clean, tmp_path_factory, caplog):
    """저장소는 열리는데 객체를 찾지 못한다. git 의 줄에는 디스크 경로가 있고 `error` 는 공유 DB 에 남는다 (D103 ②)."""
    top = tmp_path_factory.mktemp("lost_base")
    (top / "base" / "docs").mkdir(parents=True)
    (top / "base" / "docs" / "a.md").write_text(FM + "# 가\n\n본문\n", encoding="utf-8", newline="\n")
    gitrepo.commit_all(top / "base")
    # Git for Windows 의 기본값(`core.autocrlf=true`)으로 풀면 다음 커밋이 `docs` 의 트리를 이쪽에 새로 쓴다 — 그러면 잃을 객체가 없다.
    subprocess.run(["git", "-c", "core.autocrlf=false", "clone", "-q", "--shared", str(top / "base"), str(top / "copy")], check=True)
    gitrepo.git(top / "copy", "remote", "remove", "origin")
    (top / "copy" / "new.txt").write_text("새 커밋은 여기 있다\n", encoding="utf-8")
    gitrepo.commit_all(top / "copy", "after")  # 새 커밋은 있고 `docs` 의 트리만 기준 클론에 있다
    (top / "base").rename(top / "elsewhere")
    got = service.ingest(DSN, PROJECT, str(top / "copy"))
    assert got["status"] == "failed"
    assert _error(db, got["run_id"]) and top.name not in _error(db, got["run_id"])
    assert top.name in caplog.text, _error(db, got["run_id"])


def test_a_workspace_that_is_not_a_repository_fails(db, clean, tmp_path_factory):
    """저장소가 아니면 run 이 그 사유로 `failed` 다 (D88 ⑥). 트레이스백 없이 사유 한 줄이다."""
    bare_dir = tmp_path_factory.mktemp("not_a_repo")
    (bare_dir / "docs").mkdir()
    (bare_dir / "docs" / "a.md").write_text(FM + "# 가\n\n본문\n", encoding="utf-8", newline="\n")
    got = service.ingest(DSN, PROJECT, str(bare_dir))
    assert got["status"] == "failed" and got["commit_sha"] == ""
    assert "Git 저장소가 아니다" in _error(db, got["run_id"])
    assert service.kb_status(DSN, PROJECT)["last_run"]["failures"] == [{"path": None, "reason": "git"}]
    assert docs(db) == []


def test_a_submodule_keeps_the_rows_under_it(db, clean, workspace, write):
    """서브모듈도 링크와 같다 — 그 경로와 그 아래의 행을 지우지 않는다 (D88 ② · D30 §1)."""
    write("docs/sub/x.md", FM + "# 엑스\n\n본문\n")
    sha = run(workspace)["commit_sha"]
    gitrepo.git(workspace, "rm", "-q", "-r", "--cached", "docs/sub")
    gitrepo.add_entry(workspace, "160000", sha, "docs/sub", "to submodule")
    got = service.ingest(DSN, PROJECT, str(workspace))
    assert got["status"] == "ok"
    assert {"path": "docs/sub", "reason": "submodule"} in got["skipped"]
    assert got["files_deleted"] == 0
    assert "docs/sub/x.md" in [r["path"] for r in docs(db)]


@undecodable_names
def test_a_display_path_is_not_a_deletion_key(db, clean, workspace, write):
    """표시형은 진단이다 — 이름이 글자 그대로 `\\udcff.md` 인 진짜 파일의 행을 살려 두면 안 된다 (D70 ②)."""
    literal = "docs/\\udcff.md"
    write(literal, FM + "# 글자 그대로\n\n본문\n")
    run(workspace)
    assert literal in [r["path"] for r in docs(db)]

    (workspace / literal).unlink()
    gitrepo.commit_all(workspace)
    _entry(workspace, os.fsdecode(b"docs/\xff.md"), b"/nowhere", mode="120000")

    got = _ingest_tree(workspace)
    assert got["status"] == "ok"
    assert got["skipped"] == [{"path": literal, "reason": "symlink"}]
    assert got["files_deleted"] == 1
    assert literal not in [r["path"] for r in docs(db)]


def test_a_line_break_in_a_path_stays_on_one_line_in_the_error(db, clean, workspace, write, monkeypatch, caplog):
    """경로의 줄바꿈이 첫 줄 규칙으로 사유를 경로 한가운데서 잘랐다 (D32). 서버 로그도 표시형이다.
    응답의 `skipped[].path` 는 원문이다 — JSON 이 이스케이프한다."""
    import logging

    run(workspace)
    _entry(workspace, "docs/x\ny.json", b"{}")

    def boom(*a, **k):
        raise OSError("디스크가 사라졌다")

    monkeypatch.setattr(service, "_write_document", boom)
    _entry(workspace, "docs/a\nb.md", (FM + "# 새\n\n본문\n").encode())
    with caplog.at_level(logging.ERROR, logger="sillok.service"):
        got = _ingest_tree(workspace)
    assert got["status"] == "partial"
    assert got["skipped"] == [{"path": "docs/x\ny.json", "reason": "not-md"}]
    assert got["failed"] == [{"path": "docs/a\nb.md", "reason": "error"}]
    error = _error(db, got["run_id"])
    assert error.startswith("docs/a\\x0ab.md: ")
    assert "디스크가 사라졌다" in error
    logged = [r.getMessage() for r in caplog.records if r.name == "sillok.service"]
    assert logged
    assert all("\n" not in m for m in logged)


def test_the_cli_escapes_what_it_prints(db, clean, workspace, write, monkeypatch, capsys):
    """ESC 가 운영자 터미널에 그대로 닿았다 (D32). 경로도 사유 줄도 표시형으로 싣는다."""
    from sillok import cli

    gitrepo.commit_all(workspace)
    _entry(workspace, "docs/\x1b[31mred.json", b"{}")
    _entry(workspace, "docs/bad\x07.md", b"\xff\xfe")
    monkeypatch.setenv("SILLOK_PROJECT", PROJECT)
    monkeypatch.setenv("DATABASE_URL", DSN)
    monkeypatch.setenv("SILLOK_WORKSPACE", str(workspace))
    assert cli.main(["ingest", "--project", PROJECT]) == 1
    err = capsys.readouterr().err
    assert "\x1b" not in err
    assert "\x07" not in err
    assert "docs/\\x1b[31mred.json (not-md)" in err
    assert "docs/bad\\x07.md" in err
    # CLI 가 싣기 전에 행 자체가 표시형이다 — 서버 로그와 DB 도 같은 사유를 본다.
    stored = db.execute(
        "SELECT error FROM kb_ingest_runs WHERE project = %s ORDER BY id DESC LIMIT 1", (PROJECT,)
    ).fetchone()["error"]
    assert stored == "UTF-8 로 읽을 수 없다: docs/bad\\x07.md"


def test_a_foreign_taxonomy_value_is_stored_in_display_form(db, clean, workspace):
    """모델이 읽는 응답에 실리는 값이다 — 제어 문자는 표시형이고 길이를 자른다 (D98 ⑤)."""
    gitrepo.commit_all(workspace)
    text = FM.replace("doc_type: other", "doc_type: bo\x1b[31mgus").replace("status: current", "status: " + "길" * 100)
    _entry(workspace, "docs/c\nd.md", (text + "# 다\n").encode())
    assert _ingest_tree(workspace)["status"] == "ok"
    row = db.execute(
        "SELECT doc_type, status FROM kb_documents WHERE project = %s AND path = %s", (PROJECT, "docs/c\nd.md")
    ).fetchone()
    assert (row["doc_type"], row["status"]) == ("bo\\x1b[31mgus", "길" * 64)


# --- 순서 가드 (D89 ①–④) -----------------------------------------------------
# 대상 커밋은 원격이 없으면 HEAD 다 (D88). HEAD 를 옮겨 N 을 고른다.

from sillok import ingest as ingest_rules  # noqa: E402

_SKIPPED_ZERO = {
    "files_seen": 0, "files_changed": 0, "files_deleted": 0, "files_failed": 0, "chunks_upserted": 0,
    "skipped": [], "failed": [],
}


def _ingest(workspace, **kwargs):
    return service.ingest(DSN, PROJECT, str(workspace), **kwargs)


def _at(workspace, sha):
    gitrepo.git(workspace, "checkout", "-q", "--detach", sha)


def _run_count(db):
    return db.execute("SELECT count(*) AS n FROM kb_ingest_runs WHERE project = %s", (PROJECT,)).fetchone()["n"]


@pytest.fixture
def history(clean, workspace, write):
    """C1 → C2. 둘 다 같은 나무에서 본문 하나만 다르다."""
    c1 = gitrepo.commit_all(workspace, "c1")
    write("docs/a.md", FM + "# 가\n\n본문 가 둘\n")
    c2 = gitrepo.commit_all(workspace, "c2")
    return c1, c2


def _skip(reason, commit):
    return {"run_id": None, "project": PROJECT, "status": "skipped", "skip_reason": reason, "commit_sha": commit,
            **_SKIPPED_ZERO}


def test_forward_proceeds(db, workspace, history):
    c1, c2 = history
    _at(workspace, c1)
    assert _ingest(workspace)["status"] == "ok"
    _at(workspace, c2)
    got = _ingest(workspace)
    assert (got["status"], got["commit_sha"], "skip_reason" in got) == ("ok", c2, False)


def test_behind_skips(db, workspace, history):
    """S = C2 뒤에 N = C1 — fetch 를 못 한 PC 가 공유 색인을 옛 커밋으로 되돌리지 않는다 (D89 ②)."""
    c1, c2 = history
    assert _ingest(workspace)["status"] == "ok"
    before, runs = docs(db), _run_count(db)
    _at(workspace, c1)
    assert _ingest(workspace) == _skip("behind", c1)
    assert (docs(db), _run_count(db)) == (before, runs)


def test_unknown_base_skips(db, workspace, history, tmp_path_factory):
    """S 가 이 저장소에 없다 — 같은 라벨을 쓰는 다른 저장소가 먼저 색인했다 (D89 대가)."""
    other = tmp_path_factory.mktemp("other")
    (other / "docs").mkdir()
    (other / "docs" / "x.md").write_text(FM + "# 남\n", encoding="utf-8", newline="\n")
    gitrepo.commit_all(other, "other")
    assert service.ingest(DSN, PROJECT, str(other))["status"] == "ok"
    runs = _run_count(db)
    assert _ingest(workspace) == _skip("unknown-base", history[1])
    assert _run_count(db) == runs


def _clone_of(workspace, url):
    """지금 HEAD 가 원격의 기본값 브랜치인 클론이 된다."""
    gitrepo.set_origin(workspace, url)
    gitrepo.git(workspace, "update-ref", "refs/remotes/origin/main", "HEAD")


def _index_origin():
    return service.kb_status(DSN, PROJECT)["index_origin"]


def test_a_fork_does_not_take_over_the_index(db, workspace, history):
    """포크는 S 를 품고 커밋을 하나 더 얹는다 — 커밋만 보면 앞으로 간 것이라 공유 색인이 포크의 것이 됐다 (D102, 감사 실측)."""
    c1, c2 = history
    _at(workspace, c1)
    _clone_of(workspace, "https://github.com/up/x.git")
    assert _ingest(workspace)["status"] == "ok" and _index_origin() == "github.com/up/x"
    before, runs = docs(db), _run_count(db)
    _at(workspace, c2)
    _clone_of(workspace, "git@github.com:me/x.git")
    assert _ingest(workspace) == _skip("other-origin", c2)
    assert (docs(db), _run_count(db), _index_origin()) == (before, runs, "github.com/up/x")
    # 같은 저장소를 다른 꼴로 받은 PC 는 지나간다
    _clone_of(workspace, "ssh://git@github.com/Up/X")
    assert _ingest(workspace)["status"] == "ok"
    _clone_of(workspace, "git@github.com-work:up/x.git")  # `~/.ssh/config` 의 별칭
    assert _ingest(workspace)["status"] == "ok"
    _clone_of(workspace, "git@github.com-work:me/x.git")
    assert _ingest(workspace)["skip_reason"] == "other-origin"


def test_the_first_run_after_the_upgrade_claims_the_index(db, workspace, history):
    """주인을 모르는 색인에서는 `up-to-date` 로 끝내지 않는다 — 원본의 PC 가 주인을 적기 전에 앞서간 포크가 가져갔다 (리뷰 실측)."""
    c1, c2 = history
    _at(workspace, c1)
    _clone_of(workspace, "https://github.com/up/x.git")
    assert _ingest(workspace)["status"] == "ok"
    db.execute("UPDATE kb_ingest_runs SET origin = NULL WHERE project = %s", (PROJECT,))
    assert _ingest(workspace, auto=True)["status"] == "ok" and _index_origin() == "github.com/up/x"
    assert _ingest(workspace, auto=True) == _skip("up-to-date", c1)
    _at(workspace, c2)
    _clone_of(workspace, "https://github.com/me/x.git")
    assert _ingest(workspace, auto=True) == _skip("other-origin", c2)


def test_the_owner_is_per_label_and_a_partial_run_counts(db, workspace, history):
    _clone_of(workspace, "https://github.com/up/x.git")
    db.execute("INSERT INTO kb_ingest_runs (project, status, commit_sha, origin) VALUES ('t_another', 'ok', %s, 'github.com/me/x')",
               (history[1],))
    try:
        assert _index_origin() is None and _ingest(workspace)["status"] == "ok"
        db.execute("INSERT INTO kb_ingest_runs (project, status, commit_sha, origin) VALUES ('t_another', 'ok', %s, 'github.com/me/x')",
                   (history[1],))
        assert _index_origin() == "github.com/up/x" and _ingest(workspace)["status"] == "ok"
    finally:
        db.execute("DELETE FROM kb_ingest_runs WHERE project = 't_another'")
    db.execute("INSERT INTO kb_ingest_runs (project, status, commit_sha, origin) VALUES (%s, 'partial', %s, 'github.com/new/x')",
               (PROJECT, history[1]))
    assert _index_origin() == "github.com/new/x" and _ingest(workspace)["skip_reason"] == "other-origin"


def test_other_origin_is_judged_before_the_commits(db, workspace, history):
    """같은 커밋이거나 모르는 커밋이어도 사유는 `other-origin` 이다 — 다음 걸음이 fetch 가 아니라 라벨이다."""
    _clone_of(workspace, "https://github.com/up/x.git")
    assert _ingest(workspace)["status"] == "ok"
    _clone_of(workspace, "https://github.com/me/x.git")
    assert _ingest(workspace) == _skip("other-origin", history[1])
    assert _ingest(workspace, auto=True) == _skip("other-origin", history[1])


def test_force_moves_the_index_to_the_new_origin(db, workspace, history):
    """저장소가 옮겨 갔다 — 한 번 `force` 면 그 뒤로는 새 주소의 것이다."""
    _clone_of(workspace, "https://github.com/up/x.git")
    assert _ingest(workspace)["status"] == "ok"
    _clone_of(workspace, "https://github.com/new/x.git")
    assert _ingest(workspace, force=True)["status"] == "ok" and _index_origin() == "github.com/new/x"
    assert _ingest(workspace)["status"] == "ok"
    _clone_of(workspace, "https://github.com/up/x.git")
    assert _ingest(workspace)["skip_reason"] == "other-origin"


def test_a_run_of_unknown_origin_does_not_open_the_index_to_others(db, workspace, history):
    """원격을 모르는 run 은 지금처럼 커밋으로만 본다. 그 뒤에도 색인의 주인은 마지막으로 알려진 저장소다."""
    c1, c2 = history
    _at(workspace, c1)
    assert _ingest(workspace)["status"] == "ok" and _index_origin() is None
    _clone_of(workspace, "https://github.com/up/x.git")
    assert _ingest(workspace)["status"] == "ok" and _index_origin() == "github.com/up/x"  # 처음 알려진 쪽이 주인이다
    gitrepo.git(workspace, "remote", "remove", "origin")
    _at(workspace, c2)
    assert _ingest(workspace)["status"] == "ok" and _index_origin() is None  # 본문이 온 곳은 모른다고 답한다
    _clone_of(workspace, "https://github.com/me/x.git")
    assert _ingest(workspace)["skip_reason"] == "other-origin"


def test_a_failed_run_does_not_claim_the_index(db, workspace, history):
    _clone_of(workspace, "https://github.com/up/x.git")
    assert _ingest(workspace)["status"] == "ok"
    db.execute("INSERT INTO kb_ingest_runs (project, status, commit_sha, origin) VALUES (%s, 'failed', %s, 'github.com/me/x')",
               (PROJECT, history[1]))
    assert _index_origin() == "github.com/up/x" and _ingest(workspace)["status"] == "ok"


def test_diverged_skips_and_force_proceeds(db, workspace, history, write):
    """서로 조상이 아니면 건너뛴다 — 의도한 재작성은 `force` 로 한다 (D89 ② · ④)."""
    c1, c2 = history
    assert _ingest(workspace)["status"] == "ok"
    _at(workspace, c1)
    write("docs/a.md", FM + "# 가\n\n다른 길\n")
    side = gitrepo.commit_all(workspace, "side")
    runs = _run_count(db)
    assert _ingest(workspace) == _skip("diverged", side)
    assert _run_count(db) == runs
    got = _ingest(workspace, force=True)
    assert (got["status"], got["commit_sha"]) == ("ok", side)
    assert {d["commit_sha"] for d in docs(db)} == {side}


def test_outdated_software_skips(db, workspace, history):
    """이 프로그램보다 새 판이 쓴 행이 있으면 옛 판이 옛 규칙으로 덮지 않는다 — S 와 무관하게 먼저 본다."""
    c1, c2 = history
    _at(workspace, c1)
    _clone_of(workspace, "https://github.com/up/x.git")
    assert _ingest(workspace)["status"] == "ok"
    db.execute(
        "UPDATE kb_documents SET rules_version = %s WHERE project = %s AND path = 'docs/a.md'",
        (ingest_rules.RULES_VERSION + 1, PROJECT),
    )
    _at(workspace, c2)
    _clone_of(workspace, "https://github.com/me/x.git")  # 다른 저장소여도 옛 판이라는 말이 먼저다 (D102 ②)
    assert _ingest(workspace) == _skip("outdated-software", c2)
    assert _ingest(workspace, force=True)["status"] == "ok"


def test_up_to_date_only_for_auto(db, workspace, history):
    """S = N 이어도 손으로 부른 ingest 는 run 을 돈다. 자동 색인만 run 없이 끝난다 (D89 빠른 끝)."""
    c1, c2 = history
    assert _ingest(workspace)["status"] == "ok"
    runs = _run_count(db)
    assert _ingest(workspace, auto=True) == _skip("up-to-date", c2)
    assert _run_count(db) == runs
    got = _ingest(workspace)
    assert (got["status"], _run_count(db)) == ("ok", runs + 1)


def test_failed_run_after_ok_defeats_fast_path(db, workspace, history):
    """N 에서 끝난 ok 뒤에 실패한 run 이 있으면 그 run 이 행을 고쳤을 수 있다 — 자동 색인도 run 을 돈다."""
    c1, c2 = history
    assert _ingest(workspace)["status"] == "ok"
    db.execute(
        "INSERT INTO kb_ingest_runs (project, status, commit_sha, finished_at) VALUES (%s, 'failed', %s, now())",
        (PROJECT, c2),
    )
    runs = _run_count(db)
    got = _ingest(workspace, auto=True)
    assert (got["status"], _run_count(db)) == ("ok", runs + 1)


def test_a_partial_run_is_the_base_but_not_the_fast_end(db, workspace, history):
    """`partial` 도 색인을 그 커밋으로 옮겼다 — S 로 세지 않으면 옛 커밋이 되돌린다 (D98 ④). 빠른 끝은 `ok` 만 본다."""
    c1, c2 = history
    _at(workspace, c1)
    assert _ingest(workspace)["status"] == "ok"
    gitrepo.git(workspace, "checkout", "-q", "--detach", c2)
    (workspace / "docs" / "bad.md").write_bytes(b"\xff")
    c3 = gitrepo.commit_all(workspace, "bad")
    assert _ingest(workspace)["status"] == "partial"
    _at(workspace, c2)
    assert _ingest(workspace) == _skip("behind", c2)
    _at(workspace, c3)
    got = _ingest(workspace, auto=True)
    assert (got["status"], got["files_changed"]) == ("partial", 0)


def test_a_stale_row_defeats_fast_path(db, workspace, history):
    """판이 낡은 행은 다시 만들어야 한다 — 그 project 의 행이 전부 `RULES_VERSION` 일 때만 빠른 끝이다."""
    assert _ingest(workspace)["status"] == "ok"
    db.execute(
        "UPDATE kb_documents SET rules_version = %s WHERE project = %s AND path = 'docs/a.md'",
        (ingest_rules.RULES_VERSION - 1, PROJECT),
    )
    got = _ingest(workspace, auto=True)
    assert (got["status"], "skip_reason" in got) == ("ok", False)


def test_skip_writes_no_run_row(db, workspace, history):
    """건너뜀은 run 행을 만들지 않는다 — 상태 집합과 "마지막 ok run" 판정이 그대로다 (D89 ③)."""
    c1, c2 = history
    assert _ingest(workspace)["status"] == "ok"
    rows = db.execute("SELECT id, status, commit_sha FROM kb_ingest_runs WHERE project = %s ORDER BY id", (PROJECT,)).fetchall()
    _at(workspace, c1)
    for _ in range(3):
        assert _ingest(workspace)["status"] == "skipped"
    assert db.execute(
        "SELECT id, status, commit_sha FROM kb_ingest_runs WHERE project = %s ORDER BY id", (PROJECT,)
    ).fetchall() == rows


def test_a_run_without_a_commit_is_not_the_base(db, workspace, history):
    """S 는 `commit_sha` 가 있는 마지막 ok run 이다 — D88 전의 run 은 S 가 아니다 (D89 ②)."""
    c1, c2 = history
    assert _ingest(workspace)["status"] == "ok"
    db.execute(
        "INSERT INTO kb_ingest_runs (project, status, commit_sha, finished_at) VALUES (%s, 'ok', NULL, now())", (PROJECT,)
    )
    _at(workspace, c1)
    assert _ingest(workspace) == _skip("behind", c1)


def test_no_base_proceeds(db, workspace, history):
    """S 가 없으면 진행한다 — 첫 run 과 D88 전의 run 만 있는 project (D89 ②)."""
    c1, _ = history
    db.execute(
        "INSERT INTO kb_ingest_runs (project, status, commit_sha, finished_at) VALUES (%s, 'ok', NULL, now())", (PROJECT,)
    )
    _at(workspace, c1)
    assert _ingest(workspace)["status"] == "ok"


# --- 크기의 상한 (D105) -------------------------------------------------------------------------------------


def test_a_document_over_the_limit_is_never_read_and_keeps_its_old_row(db, clean, workspace, monkeypatch):
    run(workspace)
    path = workspace / "docs" / "a.md"
    limit = 2 * service.ingest_rules.ROW_BYTES + len("docs/a.md") + 100  # 문서 한 행 · 청크 한 행 · 경로 · 본문 100
    assert len(FM) < 300
    monkeypatch.setattr(service.ingest_rules, "MAX_DOCUMENT_BYTES", limit)
    path.write_text(FM + "x" * limit, encoding="utf-8", newline="\n")
    read, real = [], service.gitsource.read_blobs
    monkeypatch.setattr(service.gitsource, "read_blobs", lambda root, oids: read.extend(oids) or real(root, oids))
    got = run(workspace)
    assert got["status"] == "partial"
    assert got["failed"] == [{"path": "docs/a.md", "reason": "too-large"}]
    assert gitrepo.git(workspace, "rev-parse", "HEAD:docs/a.md") not in read
    assert "본문 가" in _texts(db)
    path.write_text(FM + "x" * 101, encoding="utf-8", newline="\n")  # 파일은 작지만 실리는 크기가 하나 넘는다
    assert run(workspace)["failed"] == [{"path": "docs/a.md", "reason": "too-large"}]
    assert "본문 가" in _texts(db)
    path.write_text(FM + "x" * 100, encoding="utf-8", newline="\n")  # 딱 그 크기는 싣는다
    assert run(workspace)["status"] == "ok"


def test_repeated_headings_count_and_every_large_document_says_so(db, clean, workspace, monkeypatch, caplog):
    """청크마다 제목 경로를 다시 싣는다 — 파일의 크기로는 막지 못한다. 첫 실패가 아니어도 까닭이 남는다 (D105 ①)."""
    body = FM + "# " + "긴 제목 " * 200 + "\n" + "## a\nb\n" * 200
    for name in ("m", "n"):
        (workspace / "docs" / f"{name}.md").write_text(body, encoding="utf-8", newline="\n")
    monkeypatch.setattr(service.ingest_rules, "MAX_DOCUMENT_BYTES", 20 * len(body.encode("utf-8")))
    got = run(workspace)
    assert got["failed"] == [{"path": f"docs/{n}.md", "reason": "too-large"} for n in ("m", "n")]
    assert "docs/m.md" in _error(db, got["run_id"]) and "D105" in _error(db, got["run_id"])
    assert "docs/n.md" in caplog.text and "D105" in caplog.text


def _stored(root) -> int:
    rules, total = service.ingest_rules, 0
    for path in [*(p for d in ("docs", "adr") for p in (root / d).rglob("*.md")), *root.glob("README*.md")]:
        _, body = rules.split_front_matter(path.read_text(encoding="utf-8"))
        pieces = rules.chunk(body)
        total += len(path.relative_to(root).as_posix().encode()) + rules.ROW_BYTES * (1 + len(pieces)) + sum(len((c.heading_path or "").encode()) + len(c.content.encode()) for c in pieces)
    return total


def test_an_automatic_run_leaves_a_big_tree_to_the_user(db, clean, workspace, monkeypatch):
    """같은 내용이라도 경로마다 행이다 — 작은 파일 하나를 이름만 바꿔 늘어놓은 저장소도 센다. 빈 문서도 행이다."""
    for n in range(4):
        (workspace / "docs" / f"same{n}.md").write_text(FM + "# 같다\n", encoding="utf-8", newline="\n")
        (workspace / "docs" / f"empty{n}.md").write_text("", encoding="utf-8")
    gitrepo.commit_all(workspace)
    total = _stored(workspace)
    monkeypatch.setattr(service, "AUTO_TOTAL_BYTES", total - 1)
    got = service.ingest(DSN, PROJECT, str(workspace), auto=True)
    assert (got["status"], got["skip_reason"], got["document_bytes"], got["measured"], got["run_id"]) == ("skipped", "too-big", total, True, None)
    assert db.execute("SELECT count(*) AS n FROM kb_ingest_runs WHERE project = %s", (PROJECT,)).fetchone()["n"] == 0
    assert run(workspace)["status"] == "ok"  # 손으로 부른 것은 막지 않는다
    # 이미 끝난 커밋이면 크기를 말하지 않는다 — 순서 가드가 먼저다.
    assert service.ingest(DSN, PROJECT, str(workspace), auto=True)["skip_reason"] == "up-to-date"
    monkeypatch.setattr(service, "AUTO_TOTAL_BYTES", total)
    (workspace / "docs" / "same0.md").write_text(FM + "# 다르\n", encoding="utf-8", newline="\n")
    gitrepo.commit_all(workspace)
    assert service.ingest(DSN, PROJECT, str(workspace), auto=True)["status"] == "ok"


def test_files_that_are_too_big_together_are_not_read(db, clean, workspace, monkeypatch):
    gitrepo.commit_all(workspace)
    monkeypatch.setattr(service, "AUTO_TOTAL_BYTES", 10)
    monkeypatch.setattr(service.gitsource, "read_blobs", lambda *a: pytest.fail("읽었다"))
    got = service.ingest(DSN, PROJECT, str(workspace), auto=True)
    files = sum(p.stat().st_size for p in [*(p for d in ("docs", "adr") for p in (workspace / d).rglob("*.md")), *workspace.glob("README*.md")])
    # 이 수는 파일의 것이다 — 실리는 크기라고 말하면 사용자가 남은 용량을 잘못 견준다.
    assert (got["skip_reason"], got["document_bytes"], got["measured"]) == ("too-big", files, False)


def test_documents_that_cannot_be_indexed_do_not_count_against_the_automatic_total(db, clean, workspace, monkeypatch):
    """싣지 않을 문서 때문에 나머지까지 자동 색인에서 빠지지 않는다."""
    total = _stored(workspace)
    limit = 2 * total
    (workspace / "docs" / "big.md").write_text("x" * (limit + 1), encoding="utf-8", newline="\n")
    (workspace / "docs" / "heads.md").write_text("# " + "t" * (limit // 4) + "\n" + "## a\nb\n" * 9, encoding="utf-8", newline="\n")
    (workspace / "docs" / "latin.md").write_bytes(b"\xff" * 50)
    gitrepo.commit_all(workspace)
    monkeypatch.setattr(service.ingest_rules, "MAX_DOCUMENT_BYTES", limit)
    monkeypatch.setattr(service, "AUTO_TOTAL_BYTES", limit)
    got = service.ingest(DSN, PROJECT, str(workspace), auto=True)
    assert (got["status"], [f["path"] for f in got["failed"]]) == ("partial", ["docs/big.md", "docs/heads.md", "docs/latin.md"])


def test_the_documented_sql_removes_one_label_and_nothing_else(db, clean, workspace):
    """운영 문서의 SQL 이다 (D105 ④) — 이웃 라벨과 사건은 남아야 한다. 문서와 글자가 같은지는 test_documented_surface 가 본다."""
    other = f"{PROJECT}_other"
    try:
        run(workspace)
        run(workspace, other)
        service.save_event(DSN, {"project": PROJECT, "kind": "success", "title": "t", "summary": "s", "occurred_at": "2026-12-24T00:00:00+09:00", "result": "success"})
        assert {PROJECT, other} <= {row["project"] for row in db.execute(LABEL_SIZES).fetchall()}
        db.execute(LABEL_PURGE.replace("some-label", PROJECT))
        left = service.kb_status(DSN, PROJECT)
        assert (left["documents"], left["chunks"], left["events"]) == (0, 0, 1)
        assert service.kb_status(DSN, other)["documents"] == 3
        assert run(workspace)["files_changed"] == 3  # 다시 만들 수 있다
    finally:
        for table in ("kb_documents", "kb_ingest_runs", "kb_events"):
            db.execute(f"DELETE FROM {table} WHERE project = ANY(%s)", ([PROJECT, other],))
