"""라벨의 대소문자 (D108). DB 가 필요하다 — 호스트에서는 skip 되는 것이 정상이다 (D16 · D22).

한 표면이라도 접지 않으면 그 표면만 다른 project 를 본다 — 쓰는 쪽과 읽는 쪽을 서로 다른 철자로 태운다.
"""

from __future__ import annotations

import re

import psycopg
import pytest

from sillok import service

import gitrepo
from dbcheck import DSN, LABEL_CASE_FIND, LABEL_CASE_MOVE, LABEL_CASE_OWNERS, LABEL_CASE_WIDE, needs_db

LABEL = "t_label_case"
SPELLED = "T_Label_Case"
SHOUTED = "T_LABEL_CASE"
FM = "---\ntitle: T\ndoc_type: other\nstatus: current\nmodule: null\n---\n\n"
BODY = FM + "# 하나\n\nlabelcaseword 본문\n"

pytestmark = [needs_db]


@pytest.fixture
def clean(db):
    def wipe():
        for table in ("kb_query_logs", "kb_ingest_runs", "kb_documents", "kb_events"):
            db.execute(f"DELETE FROM {table} WHERE lower(project) = %s", (LABEL,))

    wipe()
    yield db
    wipe()


def event(project, title):
    return service.save_event(DSN, {
        "project": project, "kind": "failure", "title": title, "summary": "labelcaseword", "result": "failure",
        "occurred_at": "2026-12-24T00:00:00Z", "module": "m", "root_cause": "같은 원인",
    })


def test_events_saved_under_any_spelling_are_one_project(clean):
    """원장은 append-only 다 — 갈라져 저장된 이벤트는 Service 로 되돌릴 길이 없다."""
    ids = [event(project, f"t{i}")["id"] for i, project in enumerate((SPELLED, LABEL, SHOUTED))]
    assert clean.execute(
        "SELECT DISTINCT project FROM kb_events WHERE lower(project) = %s", (LABEL,)
    ).fetchall() == [{"project": LABEL}]
    for project in (LABEL, SPELLED):
        assert service.event_stats(DSN, project)["total"] == 3
        assert len(service.search_events(DSN, {"project": project, "query": "labelcaseword"})["results"]) == 3
        assert service.get_event(DSN, ids[0], project)["id"] == ids[0]
        assert service.kb_status(DSN, project)["events"] == 3


def test_documents_answer_to_any_spelling(clean, tmp_path):
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "one.md").write_text(BODY, encoding="utf-8", newline="\n")
    assert gitrepo.ingest(DSN, SPELLED, tmp_path)["status"] == "ok"
    instance = service.instance_label(SHOUTED, str(tmp_path))
    for project in (LABEL, SPELLED):
        assert service.kb_status(DSN, project)["documents"] == 1
        found = service.search_docs(DSN, {"project": project, "query": "labelcaseword"})["results"]
        assert [r["path"] for r in found] == ["docs/one.md"]
        assert service.get_file(DSN, project, "docs/one.md", 0, str(tmp_path), instance)["text"] == BODY
        proposal = service.save_doc(DSN, {"project": project, "path": "docs/one.md", "body": BODY}, str(tmp_path), instance)
        assert (proposal["proposal"]["project"], proposal["proposal"]["exists"]) == (LABEL, True)
    # 질의 원장도 접은 라벨로 남는다 — `zero_hit_queries` 가 철자마다 갈라지지 않는다.
    assert clean.execute(
        "SELECT DISTINCT project FROM kb_query_logs WHERE lower(project) = %s", (LABEL,)
    ).fetchall() == [{"project": LABEL}]


TABLES = ("kb_events", "kb_query_logs", "kb_documents", "kb_ingest_runs")


def test_the_runbook_moves_one_label_and_touches_no_other(clean):
    """첫 판은 대문자 라벨을 한꺼번에 옮겼고, 안내대로 새 이름을 적으면 모든 project 의 이벤트가 한 라벨이 되고
    문서가 다 지워졌다 (PR #182 리뷰 실측). 문서와 글자가 같은지는 test_documented_surface 가 본다."""
    # 하나는 옮길 라벨, 하나는 대소문자만 다른 다른 철자, 하나는 소문자의 진짜 행이다.
    for project in (SPELLED, SHOUTED, LABEL):
        clean.execute(
            "INSERT INTO kb_events (project, kind, title, summary, occurred_at, result)"
            " VALUES (%s, 'success', 't', 's', now(), 'success')", (project,))
        clean.execute("INSERT INTO kb_documents (project, path, content_hash) VALUES (%s, 'docs/a.md', 'x')", (project,))
        clean.execute("INSERT INTO kb_query_logs (project, tool, client) VALUES (%s, 'search_docs', 'http')", (project,))
    for project in (SPELLED, LABEL):  # SHOUTED 는 run 이 없다 — 그래도 보여야 한다
        clean.execute("INSERT INTO kb_ingest_runs (project, status, origin) VALUES (%s, 'ok', %s)", (project, f"h/{project}"))

    def counts(conn):
        return {t: {r["project"]: r["n"] for r in conn.execute(f"SELECT project, count(*) AS n FROM {t} GROUP BY project").fetchall()}
                for t in TABLES}

    before = counts(clean)
    seen = {(r["source"], r["project"]) for r in clean.execute(LABEL_CASE_FIND).fetchall()}
    assert {(t, p) for t in TABLES[:3] for p in (SPELLED, SHOUTED)} <= seen
    assert not any(project == LABEL for _, project in seen)
    owners = clean.execute(LABEL_CASE_OWNERS.replace("'myapp'", f"'{LABEL}'")).fetchall()
    # 소문자 라벨과 이벤트만 있는 라벨도 보여야 한다 — 보이지 않으면 다른 저장소의 것인 줄 모르고 합친다.
    assert {(r["source"], r["project"], r["clue"]) for r in owners} == {
        *(("kb_ingest_runs", p, f"h/{p}") for p in (SPELLED, LABEL)),
        *(("kb_events", p, "1: t / t") for p in (SPELLED, SHOUTED, LABEL))}

    move = LABEL_CASE_MOVE.replace("'MyApp'", f"'{SPELLED}'").replace("'myapp'", f"'{LABEL}'")
    # 커밋까지 하는 SQL 이다 — 상수의 예시 이름이 바뀌어 치환이 빗나가면 진짜 행을 옮긴다. 돌리기 전에 멈춘다.
    assert set(re.findall(r"'([^']*)'", move)) == {SPELLED, LABEL}
    clean.execute(move)
    expected = {t: dict(rows) for t, rows in before.items()}
    for table in ("kb_events", "kb_query_logs"):
        expected[table][LABEL] += expected[table].pop(SPELLED)
    expected["kb_documents"].pop(SPELLED)
    # 다른 연결로 센다 — `COMMIT` 이 빠지면 옮긴 것이 psql 을 닫을 때 말없이 사라진다. run 은 그대로여야 한다 (D108).
    with psycopg.connect(DSN, row_factory=psycopg.rows.dict_row) as other:
        assert counts(other) == expected


def test_the_runbook_lists_labels_the_database_cannot_fold(clean):
    """`lower()` 는 DB 의 로캘을 따른다 — `C` 로캘은 `İ` 를 바꾸지 않아 첫 SQL 이 그 라벨을 빠뜨린다 (2026-12-24 실측).
    글자 수와 바이트 수의 비교는 로캘을 타지 않는다."""
    wide = ("t_\u0130stanbul", "t_\u212aapp")
    try:
        for project in (*wide, SPELLED):
            clean.execute(
                "INSERT INTO kb_events (project, kind, title, summary, occurred_at, result)"
                " VALUES (%s, 'success', 't', 's', now(), 'success')", (project,))
            clean.execute("INSERT INTO kb_documents (project, path, content_hash) VALUES (%s, 'docs/a.md', 'x')", (project,))
            clean.execute("INSERT INTO kb_query_logs (project, tool, client) VALUES (%s, 'search_docs', 'http')", (project,))
        seen = {(r["source"], r["project"]) for r in clean.execute(LABEL_CASE_WIDE).fetchall()}
        assert {(t, p) for t in TABLES[:3] for p in wide} <= seen
        assert not any(project == SPELLED for _, project in seen)
    finally:
        for table in TABLES[:3]:
            clean.execute(f"DELETE FROM {table} WHERE project = ANY(%s)", (list(wide),))
