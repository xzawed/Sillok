"""라벨의 대소문자 (D108). DB 가 필요하다 — 호스트에서는 skip 되는 것이 정상이다 (D16 · D22).

한 표면이라도 접지 않으면 그 표면만 다른 project 를 본다 — 쓰는 쪽과 읽는 쪽을 서로 다른 철자로 태운다.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from sillok import service

import gitrepo
from dbcheck import DSN, needs_db

LABEL = "t_label_case"
SPELLED = "T_Label_Case"
SHOUTED = "T_LABEL_CASE"
FM = "---\ntitle: T\ndoc_type: other\nstatus: current\nmodule: null\n---\n\n"
BODY = FM + "# 하나\n\nlabelcaseword 본문\n"

OPERATIONS = Path(__file__).resolve().parents[1] / "docs" / "operations.md"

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


def _runbook_sql() -> tuple[str, str]:
    section = OPERATIONS.read_text(encoding="utf-8").split("## 대문자 라벨의 행을 옮길 때\n")[1].split("\n## ")[0]
    look, move = re.findall(r"```sql\n(.*?)```", section, re.S)
    return look, move


@pytest.mark.skipif(not OPERATIONS.exists(), reason="test 이미지에는 docs/ 가 없다 (D22). 호스트에서 돈다.")
def test_the_runbook_moves_one_label_and_touches_no_other(clean):
    """운영 문서의 SQL 을 글 그대로 돌린다. 첫 판은 대문자 라벨을 한꺼번에 옮겼고, 안내대로 새 이름을 적으면
    모든 project 의 이벤트가 한 라벨이 되고 문서가 다 지워졌다 (PR #182 리뷰 실측)."""
    look, move = _runbook_sql()
    # 하나는 옮길 라벨, 하나는 대소문자만 다른 다른 철자, 하나는 소문자의 진짜 행이다.
    for project in (SPELLED, SHOUTED, LABEL):
        clean.execute(
            "INSERT INTO kb_events (project, kind, title, summary, occurred_at, result)"
            " VALUES (%s, 'success', 't', 's', now(), 'success')", (project,))
        clean.execute("INSERT INTO kb_documents (project, path, content_hash) VALUES (%s, 'docs/a.md', 'x')", (project,))
        clean.execute("INSERT INTO kb_query_logs (project, tool, client) VALUES (%s, 'search_docs', 'http')", (project,))

    def counts(table):
        rows = clean.execute(f"SELECT project, count(*) AS n FROM {table} GROUP BY project").fetchall()
        return {r["project"]: r["n"] for r in rows}

    before = {t: counts(t) for t in ("kb_events", "kb_query_logs", "kb_documents")}
    seen = {(r["source"], r["project"]) for r in clean.execute(look).fetchall()}
    assert {(t, p) for t in before for p in (SPELLED, SHOUTED)} <= seen
    assert not any(project == LABEL for _, project in seen)

    clean.execute(move.replace("'MyApp'", f"'{SPELLED}'").replace("'myapp'", f"'{LABEL}'"))
    for table in ("kb_events", "kb_query_logs"):
        expected = dict(before[table])
        expected[LABEL] += expected.pop(SPELLED)
        assert counts(table) == expected
    expected = dict(before["kb_documents"])
    expected.pop(SPELLED)
    assert counts("kb_documents") == expected
