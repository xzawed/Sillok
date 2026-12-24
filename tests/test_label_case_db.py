"""라벨의 대소문자 (D108). DB 가 필요하다 — 호스트에서는 skip 되는 것이 정상이다 (D16 · D22).

한 표면이라도 접지 않으면 그 표면만 다른 project 를 본다 — 쓰는 쪽과 읽는 쪽을 서로 다른 철자로 태운다.
"""

from __future__ import annotations

import pytest

from sillok import service

import gitrepo
from dbcheck import DSN, needs_db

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
