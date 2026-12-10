"""검색·필터의 뜻 — DB 경로 (D69).

부정만 있는 질의, `repeat_causes` 의 동순 정렬, 통계 `module` 의 벗김, 기간의 경계.
"""

from __future__ import annotations

import pytest

from sillok import service

from dbcheck import DSN, needs_db

PROJECT = "t_semantics"

pytestmark = needs_db


@pytest.fixture
def clean(db):
    def wipe():
        for table in ("kb_query_logs", "kb_events"):
            db.execute(f"DELETE FROM {table} WHERE project = %s", (PROJECT,))

    wipe()
    yield PROJECT
    wipe()


def _add(db, title, *, module=None, root_cause=None, occurred_at="2026-01-01T00:00:00Z"):
    return db.execute(
        "INSERT INTO kb_events (project, kind, title, summary, module, root_cause, result, occurred_at)"
        " VALUES (%s, 'failure', %s, 'summary', %s, %s, 'failure', %s) RETURNING id",
        (PROJECT, title, module, root_cause, occurred_at),
    ).fetchone()["id"]


def _events(body):
    return service.search_events(DSN, {"project": PROJECT, **body})["results"]


# --- ⑤ 부정만 있는 질의 --------------------------------------------------------------------


def test_a_negation_only_query_returns_nothing(clean, db):
    """감사 실측: `-없는낱말` 이 필터 집합 전체를 순위처럼 돌려줬다 — D33 이 websearch 를 버린 그 고장."""
    for i in range(3):
        _add(db, f"행{i} 평범한낱말")
    assert _events({"query": "-없는낱말"}) == []
    assert _events({"query": "평범한낱말 OR -없는낱말"}) == []  # 빈 tsvector 에도 참이다


def test_a_negation_with_a_positive_term_still_searches(clean, db):
    kept = _add(db, "남는낱말")
    _add(db, "남는낱말 빠질낱말")
    assert [r["id"] for r in _events({"query": "남는낱말 -빠질낱말"})] == [kept]


def test_the_negation_only_miss_is_logged(clean, db):
    """`VALIDATION` 이 아니라 술어를 적용한 미스다 — `???` 처럼 원장에 0건으로 남는다 (D50)."""
    _add(db, "무엇")
    _add(db, "다른것")  # 가드가 없으면 이 행이 `-무엇` 에 걸려 hit_count 가 1 이 된다
    assert _events({"query": "-무엇"}) == []
    row = db.execute(
        "SELECT hit_count FROM kb_query_logs WHERE project = %s ORDER BY id DESC LIMIT 1", (PROJECT,)
    ).fetchone()
    assert row["hit_count"] == 0


# --- ⑥ repeat_causes 의 동순 ------------------------------------------------------------------


def test_repeat_causes_ties_sort_bytewise(clean, db):
    """by_module 은 COLLATE "C" 였는데(D58) 여기만 DB 로케일을 따랐다 — `LIMIT 12` 가 자르는 대상이 갈린다."""
    locale_says_a_first = db.execute("SELECT 'a' < 'B' AS lt").fetchone()["lt"]
    if not locale_says_a_first:
        pytest.skip("DB 기본 콜레이션이 C 와 같은 순서라 두 정렬을 가를 수 없다")
    for cause in ("a", "a", "B", "B"):
        _add(db, "t", module="m", root_cause=cause)
    got = [r["root_cause"] for r in service.event_stats(DSN, PROJECT)["repeat_causes"]]
    assert got == ["B", "a"]


# --- ③ 통계 module 의 벗김 --------------------------------------------------------------------


def test_event_stats_module_is_stripped_like_the_search_filters(clean, db):
    _add(db, "t", module="auth")
    _add(db, "t", module="billing")
    assert service.event_stats(DSN, PROJECT, " auth ")["total"] == 1
    assert service.event_stats(DSN, PROJECT, "   ")["total"] == 2  # 공백뿐이면 필터가 아니다
    assert service.event_stats(DSN, PROJECT, "")["total"] == 2


# --- ④ 기간의 경계 ------------------------------------------------------------------------------


def test_the_period_is_half_open(clean, db):
    at = "2026-03-01T00:00:00Z"
    _add(db, "경계", occurred_at=at)
    assert len(_events({"since": at})) == 1  # since 는 포함
    assert _events({"until": at}) == []  # until 은 배제
    assert len(_events({"until": "2026-03-01T00:00:01Z"})) == 1


def test_repeat_causes_module_ties_sort_bytewise_too(clean, db):
    """원인이 같으면 `module` 로 가른다 — 그 키도 COLLATE "C" 다. 모듈이 하나뿐이면 이 쪽을 못 문다."""
    if not db.execute("SELECT 'a' < 'B' AS lt").fetchone()["lt"]:
        pytest.skip("DB 기본 콜레이션이 C 와 같은 순서라 두 정렬을 가를 수 없다")
    for module in ("a", "a", "B", "B"):
        _add(db, "t", module=module, root_cause="x")
    got = [r["module"] for r in service.event_stats(DSN, PROJECT)["repeat_causes"]]
    assert got == ["B", "a"]


def test_a_stripped_kind_filter_still_filters(clean, db):
    """벗긴 필터가 **필터로 남는지** 본다 — `"  failure  "` 를 필터 없음으로 바꾸는 버그를 잡는다."""
    _add(db, "실패")
    db.execute(
        "INSERT INTO kb_events (project, kind, title, summary, result, occurred_at)"
        " VALUES (%s, 'decision', '결정', 's', 'success', now())",
        (PROJECT,),
    )
    got = _events({"kind": "  failure  "})
    assert [r["kind"] for r in got] == ["failure"]


def test_event_stats_since_is_inclusive(clean, db):
    from datetime import datetime, timezone

    at = "2026-04-01T00:00:00Z"
    _add(db, "경계", occurred_at=at)
    since = datetime(2026, 4, 1, tzinfo=timezone.utc)
    assert service.event_stats(DSN, PROJECT, since=since)["total"] == 1


# --- D76 Postgres 가 해석하지 못하는 질의 ------------------------------------------------------

# 2026-12-10 실측: `websearch_to_tsquery` 는 피연산자 없이 이어진 `-` 가 서른셋이면 `tsquery stack too small` 을 던졌다.
# 공백·괄호는 끼어도 같고, 뒤에 낱말이 와도 같다. D21 이 그것을 `INTERNAL` 500 으로 접었다.
UNPARSABLE = ["-" * 33, "- " * 40, "(-" * 40, "-" * 40 + " 낱말", "-" * 2000]


@pytest.mark.parametrize("query", UNPARSABLE, ids=["dash33", "spaced", "paren", "then-word", "ceiling"])
def test_a_query_postgres_cannot_parse_is_validation_not_internal(clean, db, query):
    """D33 이 `to_tsquery` 를 버린 까닭(오타가 서버 장애로 보인다)이 websearch 에서 되살아난 자리다 (D76)."""
    _add(db, "낱말")
    with pytest.raises(service.ValidationFailed, match=r"^query could not be parsed$"):
        _events({"query": query})
    # 거절은 원장에 남지 않는다 — 술어를 적용한 0건 미스가 아니다 (D50·D76)
    n = db.execute("SELECT count(*) AS n FROM kb_query_logs WHERE project = %s", (PROJECT,)).fetchone()["n"]
    assert n == 0


def test_what_postgres_parses_is_still_searched(clean, db):
    """경계의 대조군 — 서른둘은 파싱된다(부정만 있어 0건, D69 ⑤). 피연산자가 낀 부정은 몇 개든 검색된다."""
    kept = _add(db, "낱말")
    assert _events({"query": "-" * 32}) == []
    assert [r["id"] for r in _events({"query": "낱말 " + "-없는것 " * 200})] == [kept]


@pytest.fixture
def one_doc(db):
    """낱말 하나가 든 문서 — 빈 표면 파서를 바꿔도 플래너가 접어 오류가 안 날 수 있다(리뷰 NIT)."""
    db.execute("DELETE FROM kb_documents WHERE project = %s", (PROJECT,))
    doc = db.execute(
        "INSERT INTO kb_documents (project, path, content_hash) VALUES (%s, 'docs/d76.md', 'h') RETURNING id",
        (PROJECT,),
    ).fetchone()["id"]
    db.execute("INSERT INTO kb_chunks (document_id, chunk_idx, content) VALUES (%s, 0, '낱말')", (doc,))
    yield doc
    db.execute("DELETE FROM kb_documents WHERE project = %s", (PROJECT,))


@pytest.mark.parametrize("query", UNPARSABLE, ids=["dash33", "spaced", "paren", "then-word", "ceiling"])
def test_doc_search_does_not_read_operators_at_all(clean, one_doc, query):
    """문서 검색은 `plainto_tsquery` 다 (D33) — `-` 를 연산자로 읽지 않아 같은 입력이 결과다.
    낱말이 끼면 그 낱말로 찾는다. D76 은 이벤트 검색만의 결정이다."""
    got = service.search_docs(DSN, {"project": PROJECT, "query": query})["results"]
    assert [r["path"] for r in got] == (["docs/d76.md"] if "낱말" in query else [])
