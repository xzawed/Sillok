"""5단계 ingest 의 DB 경로 (D30 · D31 · D32).

workspace 는 `tmp_path` 로 만든다. 작업 트리를 마운트하지 않는 이유는
그러면 검사가 저장소의 지금 내용에 묶여 문서를 고칠 때마다 깨지기 때문이다 (D30).
"""

from __future__ import annotations

import os
import signal
from contextlib import contextmanager

import psycopg
import pytest
from psycopg.rows import dict_row

from sillok import service

from test_service import MEASURED_OPENAI_FAILURE

from dbcheck import DSN, needs_db, needs_walk

PROJECT = "t_step5"
FM = "---\ntitle: T\ndoc_type: other\nstatus: current\nmodule: null\n---\n\n"

pytestmark = [needs_db, needs_walk]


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
        path.write_text(text, encoding="utf-8")
        return path

    return _write


@pytest.fixture
def workspace(tmp_path, write):
    write("docs/a.md", FM + "# 가\n\n본문 가\n")
    write("adr/b.md", FM + "# 나\n\n본문 나\n")
    write("README.md", "# 루트\n\n소개\n")
    return tmp_path


def run(workspace, project=PROJECT, key=""):
    return service.ingest(DSN, project, str(workspace), key)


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
    # D30 §3: v1 은 채우지 않는다. 필드는 계약이라 지우지 않는다.
    assert got["commit_sha"] == ""

    rows = docs(db)
    assert [r["path"] for r in rows] == ["README.md", "adr/b.md", "docs/a.md"]
    readme = next(r for r in rows if r["path"] == "README.md")
    # D29: 루트 README 는 경로와 첫 H1 에서 유도한다.
    assert (readme["doc_type"], readme["title"], readme["module"]) == ("readme", "루트", None)
    # NOT NULL DEFAULT '' 라 빈 문자열이 곧 부재다.
    assert readme["commit_sha"] == ""


def test_chunks_carry_the_heading_path(db, clean, workspace):
    run(workspace)
    rows = [r for r in chunks(db) if r["path"] == "docs/a.md"]
    assert [(r["chunk_idx"], r["heading_path"], r["content"]) for r in rows] == [(0, "가", "본문 가")]


def test_tsv_is_generated_from_heading_and_content(db, clean, workspace):
    """백필 입력식과 tsv 생성식이 같은 것을 보는지 잠근다 (D31).

    파이썬에서 이어 붙이면 같은 규칙의 세 번째 사본이 생겨 이 검사가 물지 않는다.
    """
    run(workspace)
    bad = db.execute(
        "SELECT count(*) AS n FROM kb_chunks c JOIN kb_documents d ON d.id = c.document_id"
        " WHERE d.project = %s"
        " AND to_tsvector('simple', " + service.EMBED_INPUT_SQL + ") IS DISTINCT FROM c.tsv",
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
            "SELECT path, content_hash, indexed_at, source_mtime, title, rules_version FROM kb_documents"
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
    # 파일의 mtime 을 움직인다 — 그래야 `source_mtime` 을 지킨다는 단언이 빈말이 아니다 (2026-09-26 리뷰).
    os.utime(workspace / "docs" / "c.md", (1_700_000_000, 1_700_000_000))

    got = run(workspace)
    assert got["status"] == "ok"
    assert got["files_changed"] == 0
    assert got["chunks_upserted"] == len(chunks(db))
    after = _rows(db)
    for path, row in after.items():
        assert row["rules_version"] == service.ingest_rules.RULES_VERSION
        assert row["content_hash"] == before[path]["content_hash"]
        assert row["indexed_at"] == before[path]["indexed_at"]
        assert row["source_mtime"] == before[path]["source_mtime"]
    assert [c["heading_path"] for c in chunks(db) if c["path"] == "docs/c.md"] == ["event_stats 응답"]
    # 청크가 새로 들어갔다 — 그래서 벡터는 NULL 이 되고 백필이 채운다 (D71 ② · D31).
    assert not chunk_ids & _chunk_ids(db)
    assert all(c["embedding"] is None for c in chunks(db))

    # 판이 맞으면 다시 쓰지 않는다 (D30 §2 그대로).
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
    """D71 ② 는 `>=` 다 — 새 판의 코드가 쓴 행을 옛 판의 코드가 다시 쓰지 않는다."""
    run(workspace)
    db.execute(
        "UPDATE kb_documents SET rules_version = %s WHERE project = %s",
        (service.ingest_rules.RULES_VERSION + 1, PROJECT),
    )
    got = run(workspace)
    assert got["chunks_upserted"] == 0
    assert {r["rules_version"] for r in _rows(db).values()} == {service.ingest_rules.RULES_VERSION + 1}


def test_a_changed_body_stores_the_current_rules_version(db, clean, workspace, write):
    """새로 넣거나 본문이 바뀐 문서는 지금 판으로 적힌다 — 다음 run 이 판 때문에 다시 쓰지 않는다.
    본문이 바뀐 쪽은 D30 §2 그대로 `indexed_at` 을 올리고 `source_mtime` 을 새로 적는다 — 이제 그것이 플래그에 달렸다."""
    run(workspace)
    before = _rows(db)
    write("docs/a.md", FM + "# 가\n\n바뀐 본문\n")
    os.utime(workspace / "docs" / "a.md", (1_700_000_000, 1_700_000_000))
    got = run(workspace)
    assert got["files_changed"] == 1
    after = _rows(db)
    assert {r["rules_version"] for r in after.values()} == {service.ingest_rules.RULES_VERSION}
    assert after["docs/a.md"]["indexed_at"] > before["docs/a.md"]["indexed_at"]
    assert after["docs/a.md"]["source_mtime"].timestamp() == 1_700_000_000
    for path in ("adr/b.md", "README.md"):
        assert after[path]["indexed_at"] == before[path]["indexed_at"]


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
    got = run(empty)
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
    outside.write_text(body, encoding="utf-8")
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


def test_decode_failure_fails_the_run_and_skips_deletion(db, clean, workspace):
    """못 읽은 파일과 사라진 파일을 구분할 수 없다 (D30 §2)."""
    run(workspace)
    (workspace / "docs" / "bad.md").write_bytes(b"\xff\xfe\x00\x01")
    got = run(workspace)
    assert got["status"] == "failed"
    assert got["files_deleted"] == 0
    assert len(docs(db)) == 3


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
    # 언제 죽었는지 모르는데 지금 시각을 넣으면 그것이 새 거짓말이다.
    assert row["finished_at"] is None


def test_taxonomy_violation_fails_the_run(db, clean, workspace, write):
    """검증은 서비스에 두고 DDL 에 CHECK 를 넣지 않는다 (D25)."""
    write(
        "docs/bad.md", "---\ntitle: T\ndoc_type: 발명\nstatus: current\nmodule: null\n---\n\nx\n"
    )
    got = run(workspace)
    assert got["status"] == "failed"
    assert "taxonomy" in (
        db.execute("SELECT error FROM kb_ingest_runs WHERE id = %s", (got["run_id"],))
        .fetchone()["error"]
    )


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
    같은 연결에서 run 이 `failed` 로 닫힌다(연결이 성하다는 증거). 고친 뒤 다음 run 은 새 본문으로 회복한다.
    """
    run(workspace)
    before_docs = db.execute(
        "SELECT path, content_hash FROM kb_documents WHERE project = %s ORDER BY path", (PROJECT,)
    ).fetchall()
    before = [(c["path"], c["chunk_idx"], c["content"]) for c in chunks(db)]
    real_chunk = service.ingest_rules.chunk

    def twins(body):
        pieces = real_chunk(body)
        return [pieces[0], pieces[0]] if pieces else pieces

    monkeypatch.setattr(service.ingest_rules, "chunk", twins)
    (workspace / "docs" / "a.md").write_text(FM + "# 가\n\n바뀐 본문\n", encoding="utf-8")
    got = run(workspace)
    monkeypatch.undo()

    assert got["status"] == "failed"
    row = db.execute("SELECT status, error FROM kb_ingest_runs WHERE id = %s", (got["run_id"],)).fetchone()
    assert row["status"] == "failed"
    assert row["error"].startswith("docs/a.md: ")
    assert "kb_chunks_document_id_chunk_idx_key" in row["error"]
    assert db.execute(
        "SELECT path, content_hash FROM kb_documents WHERE project = %s ORDER BY path", (PROJECT,)
    ).fetchall() == before_docs
    assert [(c["path"], c["chunk_idx"], c["content"]) for c in chunks(db)] == before
    assert run(workspace)["status"] == "ok"
    assert "바뀐 본문" in next(c["content"] for c in chunks(db) if c["path"] == "docs/a.md")


# --- 백필 (D31) -------------------------------------------------------------


def test_without_a_key_the_run_is_ok_and_vectors_stay_null(db, clean, workspace):
    """키가 없는 것은 오류가 아니라 정상 상태다 (D2). partial 로 부르면 정상이 경보가 된다."""
    got = run(workspace, key="")
    assert got["status"] == "ok"
    assert got["chunks_embedded"] == 0
    assert got["chunks_pending"] == 3
    assert all(r["embedding"] is None for r in chunks(db))
    assert service.kb_status(DSN, PROJECT)["chunks_without_embedding"] == 3


def test_backfill_stops_at_the_first_failure(db, clean, workspace, monkeypatch):
    """인증·한도 실패는 남은 청크에서도 똑같이 실패한다. 계속하면 실패 호출만 는다.

    **던지는 문자열은 실측한 그것이다.** 전에는 `RuntimeError("401 Unauthorized")` 라는
    장난감이었고, 본문도 키도 없으니 `"401" in error` 가 늘 통과했다 — 그래서
    이 컬럼이 제공자 응답 본문을 통째로 들고 있는 것을 2026-09-16 까지 아무도 못 봤다.
    약한 도구가 만든 0 위반이다 (D31 은 `키·DSN·응답 본문을 싣지 않는다` 고 적혀 있었다).
    """
    calls: list[int] = []

    def boom(texts, api_key):
        calls.append(1)
        raise RuntimeError(MEASURED_OPENAI_FAILURE)

    monkeypatch.setattr(service, "_embed", boom)
    got = run(workspace, key="sk-not-real")
    assert got["status"] == "partial"
    assert got["chunks_embedded"] == 0
    assert len(calls) == 1
    row = db.execute("SELECT * FROM kb_ingest_runs WHERE id = %s", (got["run_id"],)).fetchone()
    assert row["status"] == "partial"
    # 상태는 요약이라 남는다. D31 이 버리라고 한 것은 본문이다.
    assert "401" in row["error"]
    assert "{" not in row["error"]
    assert "Incorrect API key" not in row["error"]
    assert "invalid_api_key" not in row["error"]
    assert "sk-" not in row["error"]
    # 텍스트 색인 결과는 백필 실패로 되돌아가지 않는다 (D31 이 D32 에 건 제약).
    assert len(docs(db)) == 3


def test_backfill_fills_null_vectors_only(db, clean, workspace, monkeypatch):
    monkeypatch.setattr(service, "_embed", lambda texts, key: [[0.0] * 1536 for _ in texts])
    got = run(workspace, key="sk-not-real")
    assert got["status"] == "ok"
    assert got["chunks_embedded"] == 3
    assert got["chunks_pending"] == 0
    assert service.kb_status(DSN, PROJECT)["chunks_without_embedding"] == 0

    # 이미 값이 있는 벡터는 다시 계산하지 않는다.
    again = run(workspace, key="sk-not-real")
    assert again["chunks_embedded"] == 0


def test_partial_run_still_applies_deletions(db, clean, workspace, monkeypatch):
    """D32 가 삭제를 백필 앞에 둔 이유가 이 결과다 — partial 이어도 삭제는 반영된다.

    **이 검사가 잠그는 것은 순서가 아니라 결과다.** 지금 구현은 백필 실패에서
    파이프라인을 끊지 않으므로 두 순서가 관측상 같다 — 실제로 삭제 블록을 백필 뒤로
    옮겨 보니 이 검사가 그대로 통과했다. 순서를 어겨도 삭제를 건너뛰게 되는 것은
    누군가 백필 실패에서 일찍 빠져나가게 고칠 때이고, 그때 이 검사가 문다.
    """
    run(workspace)
    (workspace / "docs" / "a.md").unlink()
    monkeypatch.setattr(service, "_embed", lambda t, k: (_ for _ in ()).throw(RuntimeError("nope")))
    got = run(workspace, key="sk-not-real")
    assert got["status"] == "partial"
    assert got["files_deleted"] == 1
    assert "docs/a.md" not in [r["path"] for r in docs(db)]


def test_vector_literal_round_trips(db, clean, workspace, monkeypatch):
    """D31 개정. 어댑터를 버린 대가를 이 검사가 갚는다.

    손으로 만든 텍스트 형식은 아무도 검사하지 않는 두 번째 직렬화가 될 수 있다.
    알려진 벡터를 넣고 다시 읽어 값이 보존되는지 본다.
    """
    known = [0.5, -0.25, 0.125] + [0.0] * 1533
    monkeypatch.setattr(service, "_embed", lambda texts, key: [list(known) for _ in texts])
    run(workspace, key="sk-not-real")

    raw = db.execute(
        "SELECT c.embedding::text AS v FROM kb_chunks c"
        " JOIN kb_documents d ON d.id = c.document_id"
        " WHERE d.project = %s ORDER BY c.id LIMIT 1",
        (PROJECT,),
    ).fetchone()["v"]
    got = [float(x) for x in raw.strip("[]").split(",")]
    assert len(got) == service.EMBED_DIM
    # 컬럼이 float4 라 서버가 정밀도를 자르는 것은 어댑터를 써도 같다.
    assert got[:3] == [0.5, -0.25, 0.125]
    assert all(v == 0.0 for v in got[3:])


# --- HTTP 얼굴 (D32) --------------------------------------------------------


def _client(workspace):
    from fastapi.testclient import TestClient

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
                openai_api_key="",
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
        service, "_finish", lambda conn, run_id, status, error, counters: real(
            conn, run_id, "발명한상태", error, counters
        )
    )
    with pytest.raises(service.IngestFailed, match="unknown ingest status"):
        run(workspace)


def test_kb_status_counts_exactly_the_declared_statuses(db, clean, workspace):
    """last_ingest_at 이 세는 집합 (D32). **기대값을 리터럴로 못 박는다.**

    상수와 대조하면 상수를 바꿀 때 기대값도 같이 바뀌어 자기 자신과 비교하게 된다 —
    주입으로 확인했다: COUNTED 에 failed 를 더해도 그런 검사는 그대로 통과한다.
    """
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


def test_an_unexpected_failure_after_the_run_row_returns_failed(db, clean, workspace, monkeypatch):
    """예전에는 failed 를 적고 다시 올려 HTTP 가 INTERNAL 500, CLI 가 트레이스백이었다.
    D32: run 행이 생긴 모든 경우에 ok:true 와 data.status 다."""
    run(workspace)

    def boom(*a, **k):
        raise OSError("디스크가 사라졌다")

    monkeypatch.setattr(service, "_write_document", boom)
    (workspace / "docs" / "new.md").write_text(FM + "# 새\n\n본문\n", encoding="utf-8")
    got = run(workspace)
    assert got["status"] == "failed"
    assert got["files_deleted"] == 0  # 실패한 run 은 삭제를 반영하지 않는다
    row = db.execute("SELECT status, error FROM kb_ingest_runs WHERE id = %s", (got["run_id"],)).fetchone()
    assert row["status"] == "failed"
    assert "디스크가 사라졌다" in row["error"]


def test_a_statement_level_db_error_also_returns_failed_with_the_path(db, clean, workspace, monkeypatch, caplog):
    """OSError 만 보면 '문장 수준 DB 오류' 를 다시 올리는 회귀가 초록이었다 (2026-09-26 리뷰 주입).
    사유에 어느 파일인지 붙고, 서버 로그에는 트레이스백이 남는다 (D21)."""
    import logging

    run(workspace)

    def boom(*a, **k):
        raise psycopg.errors.DataError("string is too long for tsvector")

    monkeypatch.setattr(service, "_write_document", boom)
    (workspace / "docs" / "long.md").write_text(FM + "# 긴\n\n본문\n", encoding="utf-8")
    with caplog.at_level(logging.ERROR, logger="sillok.service"):
        got = run(workspace)
    assert got["status"] == "failed"
    row = db.execute("SELECT error FROM kb_ingest_runs WHERE id = %s", (got["run_id"],)).fetchone()
    assert row["error"].startswith("docs/long.md: ")
    assert "tsvector" in row["error"]
    assert any(r.exc_info for r in caplog.records if r.name == "sillok.service")


def test_an_expected_failure_leaves_no_traceback(db, clean, workspace, caplog):
    """디코드·NUL·taxonomy 는 예상한 실패다 — 사유 한 줄이면 되고 트레이스백은 소음이다."""
    import logging

    (workspace / "docs" / "nul.md").write_bytes(b"# N\n\na\x00b\n")
    with caplog.at_level(logging.ERROR, logger="sillok.service"):
        assert run(workspace)["status"] == "failed"
    assert not [r for r in caplog.records if r.name == "sillok.service" and r.levelno >= logging.ERROR]


def test_a_backfill_failure_with_an_empty_summary_still_records_a_reason(db, clean, workspace, monkeypatch):
    """`_clip` 이 직렬화에서 끊어 빈 문자열이 되는 모양이다 — partial 의 error 도 비지 않는다 (D32)."""

    def boom(texts, api_key):
        raise RuntimeError('{"error": {"message": "본문"}}')

    monkeypatch.setattr(service, "_embed", boom)
    got = run(workspace, key="sk-not-real")
    assert got["status"] == "partial"
    row = db.execute("SELECT error FROM kb_ingest_runs WHERE id = %s", (got["run_id"],)).fetchone()
    assert row["error"] == "RuntimeError"


def test_a_nul_document_fails_the_run_with_its_path(db, clean, workspace):
    run(workspace)
    (workspace / "docs" / "nul.md").write_bytes(b"# N\n\na\x00b\n")
    got = run(workspace)
    assert got["status"] == "failed"
    assert got["files_deleted"] == 0
    assert len(docs(db)) == 3
    row = db.execute("SELECT error FROM kb_ingest_runs WHERE id = %s", (got["run_id"],)).fetchone()
    assert "docs/nul.md" in row["error"]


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

    (workspace / "docs" / "nul.md").write_bytes(b"# N\n\na\x00b\n")
    monkeypatch.setenv("DATABASE_URL", DSN)
    monkeypatch.setenv("SILLOK_WORKSPACE", str(workspace))
    monkeypatch.setenv("OPENAI_API_KEY", "")
    assert cli.main(["ingest", "--project", PROJECT]) == 1
    assert "docs/nul.md" in capsys.readouterr().err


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


class _Stuck(Exception):
    """`OSError` 가 아닌 것으로 깨운다 — `TimeoutError` 는 읽기 실패와 같은 부류로 접힌다."""


@contextmanager
def _deadline(seconds: int):
    """회귀하면 FIFO 의 open 에서 영영 멈춘다. 멈춤을 실패로 바꾼다."""

    def fire(signum, frame):
        raise _Stuck("FIFO 에서 멈췄다")

    previous = signal.signal(signal.SIGALRM, fire)
    signal.alarm(seconds)
    try:
        yield
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, previous)


def _error(db, run_id):
    return db.execute("SELECT error FROM kb_ingest_runs WHERE id = %s", (run_id,)).fetchone()["error"]


def _texts(db):
    return " ".join(r["content"] for r in chunks(db))


def test_a_fifo_named_md_is_skipped_and_keeps_its_row(db, clean, workspace):
    """FIFO 하나가 락을 쥔 채 ingest 를 영영 멈췄다 (2026-09-26 감사). 받아들인 내용이 아니다 (D70 ①)."""
    run(workspace)
    target = workspace / "docs" / "a.md"
    target.unlink()
    os.mkfifo(target)

    with _deadline(20):
        got = run(workspace)
    assert got["status"] == "ok"
    assert got["skipped"] == [{"path": "docs/a.md", "reason": "not-regular"}]
    assert got["files_deleted"] == 0
    assert "docs/a.md" in [r["path"] for r in docs(db)]


def test_a_linked_directory_keeps_the_rows_under_it(db, clean, workspace, write):
    """디렉터리를 링크로 바꾸는 것만으로 그 아래 문서가 지워졌다 — `skip 은 삭제 후보가 아니다` 의 한 층 위 (D30 §1)."""
    write("docs/sub/c.md", FM + "# 다\n\n본문 다\n")
    run(workspace)
    outside = _move_out(workspace, "docs/sub")
    (outside / "secret.md").write_text(FM + "# 비밀\n\n밖에 있는 비밀\n", encoding="utf-8")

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


def _swap_after_scan(monkeypatch, swap):
    """스캔이 돌려준 뒤, 읽기 전에 나무를 바꾼다 — TOCTOU 를 결정적으로 재현한다 (D70 ③)."""
    real_scan = service.ingest_rules.scan

    def scan_then_swap(root):
        result = real_scan(root)
        swap()
        return result

    monkeypatch.setattr(service.ingest_rules, "scan", scan_then_swap)


def test_a_file_swapped_for_a_link_after_the_scan_fails_the_run(db, clean, workspace, monkeypatch, caplog):
    """스캔은 `lstat` 으로 링크를 거르고 읽기는 경로를 다시 따라갔다. 밖의 내용이 색인되고 검색으로 나갔다.
    예상한 실패라 트레이스백을 남기지 않는다 — 사유가 전부다."""
    import logging

    run(workspace)
    secret = workspace.parent / f"{workspace.name}-secret.md"
    secret.write_text(FM + "# 비밀\n\n밖에 있는 비밀\n", encoding="utf-8")
    target = workspace / "docs" / "a.md"

    def swap():
        target.unlink()
        _link(target, secret)

    _swap_after_scan(monkeypatch, swap)
    with caplog.at_level(logging.ERROR, logger="sillok.service"):
        got = run(workspace)
    assert got["status"] == "failed"
    assert got["files_deleted"] == 0
    error = _error(db, got["run_id"])
    assert error.startswith("docs/a.md: ")
    assert error.count("docs/a.md") == 1  # `경로: 경로: 사유` 가 아니다
    assert "밖에 있는 비밀" not in _texts(db)
    assert not [r for r in caplog.records if r.name == "sillok.service" and r.exc_info]


def test_an_inner_directory_swapped_for_a_link_after_the_scan_fails_the_run(db, clean, workspace, monkeypatch):
    """마지막 성분만 막는 방어는 여기서 통과한다 — 성분마다 내려가는 이유다 (D36)."""
    run(workspace)
    outside = workspace.parent / f"{workspace.name}-outside"
    outside.mkdir()
    (outside / "a.md").write_text(FM + "# 비밀\n\n밖에 있는 비밀\n", encoding="utf-8")
    docs_dir = workspace / "docs"

    def swap():
        docs_dir.rename(workspace.parent / f"{workspace.name}-docs-moved")
        _link(docs_dir, outside, directory=True)

    _swap_after_scan(monkeypatch, swap)
    got = run(workspace)
    assert got["status"] == "failed"
    assert got["files_deleted"] == 0
    assert _error(db, got["run_id"]).startswith("docs/a.md: ")
    assert "밖에 있는 비밀" not in _texts(db)


def test_ingest_refuses_before_the_scan_without_the_flags(db, clean, workspace, monkeypatch, caplog):
    """D36 의 `방어 없이 읽지 않는다` 를 ingest 에도 적용한다 (D70 ③). run 행이 생긴 뒤라 D32 의 한 길을 탄다.
    예상한 실패라 트레이스백을 남기지 않는다."""
    import logging

    run(workspace)

    def must_not_scan(root):
        raise AssertionError("플래그가 없는데 스캔했다")

    monkeypatch.setattr(service.workspace_rules, "flags_supported", lambda: False)
    monkeypatch.setattr(service.ingest_rules, "scan", must_not_scan)
    with caplog.at_level(logging.ERROR, logger="sillok.service"):
        got = run(workspace)
    assert got["status"] == "failed"
    assert got["files_deleted"] == 0
    assert "O_NOFOLLOW" in _error(db, got["run_id"])
    assert not [r for r in caplog.records if r.name == "sillok.service" and r.exc_info]
    assert len(docs(db)) == 3


undecodable_names = pytest.mark.skipif(
    os.fsencode("\udcff") != b"\xff",
    reason="이름에 비-UTF-8 바이트를 넣을 수 있는 파일시스템 인코딩이 아니다",
)


@undecodable_names
def test_an_undecodable_md_name_fails_the_run_with_a_display_path(db, clean, workspace):
    """예전에는 정렬 키가 터져 사유에 경로가 없었다 (D70 ②)."""
    run(workspace)
    with open(os.path.join(os.fsencode(workspace), b"docs/\xff.md"), "wb") as f:
        f.write(FM.encode("utf-8"))

    got = run(workspace)
    assert got["status"] == "failed"
    assert got["files_deleted"] == 0
    # 문구까지 본다 — 이 판정이 빠져도 드라이버의 인코드 오류가 경로를 달고 와 `in` 은 초록이었다 (2026-09-26 주입).
    assert _error(db, got["run_id"]) == "경로를 UTF-8 로 담을 수 없다: docs/\\udcff.md"


@undecodable_names
def test_an_unstorable_name_fails_in_sort_order_like_nul(db, clean, workspace, write):
    """이름 실패도 **정렬 순서의 제자리에서** 난다 (D30 §2 · D70 ②). 예전 구현은 스캔에서 터뜨려
    앞 순서의 NUL 실패보다 먼저 나왔고, 앞 파일의 변경도 색인되지 않았다 (2026-09-26 리뷰 실측)."""
    run(workspace)
    write("docs/0.md", FM + "# 영\n\n새로 바뀐 본문\n")
    (workspace / "docs" / "a.md").write_bytes(FM.encode("utf-8") + b"a\x00b\n")
    with open(os.path.join(os.fsencode(workspace), b"docs/\xff.md"), "wb") as f:
        f.write(FM.encode("utf-8"))

    got = run(workspace)
    assert got["status"] == "failed"
    assert _error(db, got["run_id"]) == "NUL 을 담을 수 없다: docs/a.md"  # 순서상 먼저인 실패
    assert got["files_changed"] == 1  # docs/0.md 는 그 앞이라 색인됐다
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
    os.symlink(b"/nowhere", os.path.join(os.fsencode(workspace), b"docs/\xff"))

    got = run(workspace)
    assert got["status"] == "ok"
    assert got["skipped"] == [{"path": literal, "reason": "symlink"}]
    assert got["files_deleted"] == 1
    assert literal + "/k.md" not in [r["path"] for r in docs(db)]


def test_source_mtime_is_the_descriptors_not_the_paths(db, clean, workspace, monkeypatch):
    """경로를 다시 stat 하면 TOCTOU 가 돌아온다 (D70 ③). 읽은 뒤 그 경로를 다른 파일로 바꿔도
    `source_mtime` 은 **읽은 서술자의** 것이다."""
    from datetime import datetime, timezone

    target = workspace / "docs" / "a.md"
    target.write_text(FM + "# 가\n\n바뀐 본문\n", encoding="utf-8")
    read_at = datetime(2020, 1, 2, 3, 4, 5, tzinfo=timezone.utc).timestamp()
    os.utime(target, (read_at, read_at))
    real_read_all = service.workspace_rules.read_all

    def read_then_swap(fd):
        data = real_read_all(fd)
        if os.fstat(fd).st_ino == os.stat(target).st_ino:
            replacement = workspace / "docs" / "a.md.new"
            replacement.write_text("다른 파일\n", encoding="utf-8")
            later = datetime(2030, 1, 1, tzinfo=timezone.utc).timestamp()
            os.utime(replacement, (later, later))
            os.replace(replacement, target)
        return data

    monkeypatch.setattr(service.workspace_rules, "read_all", read_then_swap)
    got = run(workspace)
    assert got["status"] == "ok"
    row = db.execute(
        "SELECT source_mtime FROM kb_documents WHERE project = %s AND path = 'docs/a.md'", (PROJECT,)
    ).fetchone()
    assert row["source_mtime"].timestamp() == read_at


@undecodable_names
def test_a_display_path_is_not_a_deletion_key(db, clean, workspace, write):
    """표시형은 진단이다 — 이름이 글자 그대로 `\\udcff.md` 인 진짜 파일의 행을 살려 두면 안 된다 (D70 ②)."""
    literal = "docs/\\udcff.md"
    write(literal, FM + "# 글자 그대로\n\n본문\n")
    run(workspace)
    assert literal in [r["path"] for r in docs(db)]

    (workspace / literal).unlink()
    os.symlink(b"/nowhere", os.path.join(os.fsencode(workspace), b"docs/\xff.md"))

    got = run(workspace)
    assert got["status"] == "ok"
    assert got["skipped"] == [{"path": literal, "reason": "symlink"}]
    assert got["files_deleted"] == 1
    assert literal not in [r["path"] for r in docs(db)]


def test_a_line_break_in_a_path_stays_on_one_line_in_the_error(db, clean, workspace, write, monkeypatch, caplog):
    """경로의 줄바꿈이 첫 줄 규칙으로 사유를 경로 한가운데서 잘랐다 (D32). 서버 로그도 표시형이다.
    응답의 `skipped[].path` 는 원문이다 — JSON 이 이스케이프한다."""
    import logging

    run(workspace)
    write("docs/x\ny.json", "{}")

    def boom(*a, **k):
        raise OSError("디스크가 사라졌다")

    monkeypatch.setattr(service, "_write_document", boom)
    write("docs/a\nb.md", FM + "# 새\n\n본문\n")
    with caplog.at_level(logging.ERROR, logger="sillok.service"):
        got = run(workspace)
    assert got["status"] == "failed"
    assert got["skipped"] == [{"path": "docs/x\ny.json", "reason": "not-md"}]
    error = _error(db, got["run_id"])
    assert error.startswith("docs/a\\x0ab.md: ")
    assert "디스크가 사라졌다" in error
    logged = [r.getMessage() for r in caplog.records if r.name == "sillok.service"]
    assert logged
    assert all("\n" not in m for m in logged)


def test_the_cli_escapes_what_it_prints(db, clean, workspace, write, monkeypatch, capsys):
    """ESC 가 운영자 터미널에 그대로 닿았다 (D32). 경로도 사유 줄도 표시형으로 싣는다."""
    from sillok import cli

    write("docs/\x1b[31mred.json", "{}")
    (workspace / "docs" / "bad\x07.md").write_bytes(b"\xff\xfe")
    monkeypatch.setenv("DATABASE_URL", DSN)
    monkeypatch.setenv("SILLOK_WORKSPACE", str(workspace))
    monkeypatch.setenv("OPENAI_API_KEY", "")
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


def test_a_taxonomy_violation_names_the_path_in_display_form(db, clean, workspace, write):
    """taxonomy 사유도 경로를 앞에 단다 — 줄바꿈이 든 이름이 사유를 자르지 않는다 (D32).
    값도 표시형이다 — front matter 의 ESC 가 행에 그대로 들어갔다 (2026-09-26 리뷰)."""
    write("docs/c\nd.md", FM.replace("doc_type: other", "doc_type: bo\x1b[31mgus") + "# 다\n")
    got = run(workspace)
    assert got["status"] == "failed"
    assert _error(db, got["run_id"]) == 'docs/c\\x0ad.md: doc_type "bo\\x1b[31mgus" is outside the taxonomy'
