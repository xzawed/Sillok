"""한국어 질의의 덮음 규칙 — DB 경로 (D96).

조사가 붙은 어절 · 묻는 말 · 색인 밖 주제 · 필터와 무게 · 낱말 상한 · 이벤트의 두 길.
히트 집합은 SQL 과 따로 파이썬에서 다시 계산한 값(`_expected`)과 맞춘다 — 같은 식을 두 번 쓰는 대조다.
"""

from __future__ import annotations

import math

import pytest

from sillok import search, service

import gitrepo
from dbcheck import DSN, needs_db

PROJECT = "t_korean"
FM = "---\ntitle: T\ndoc_type: {doc_type}\nstatus: current\nmodule: null\n---\n\n"

pytestmark = [needs_db]


@pytest.fixture
def clean(db):
    def wipe():
        for table in ("kb_query_logs", "kb_ingest_runs", "kb_documents", "kb_events"):
            db.execute(f"DELETE FROM {table} WHERE project = %s", (PROJECT,))

    wipe()
    yield PROJECT
    wipe()


def _index(tmp_path, files: dict[str, tuple[str, str]]):
    for rel, (doc_type, body) in files.items():
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(FM.format(doc_type=doc_type) + body, encoding="utf-8", newline="\n")
    gitrepo.ingest(DSN, PROJECT, tmp_path)


def docs(body):
    return service.search_docs(DSN, {"project": PROJECT, "top_k": 12, **body})["results"]


def _add_event(db, title, *, kind="failure", occurred_at="2026-01-01T00:00:00Z"):
    return db.execute(
        "INSERT INTO kb_events (project, kind, title, summary, result, occurred_at)"
        " VALUES (%s, %s, %s, '요약', 'failure', %s) RETURNING id",
        (PROJECT, kind, title, occurred_at),
    ).fetchone()["id"]


def events(body):
    return service.search_events(DSN, {"project": PROJECT, **body})["results"]


def _terms(db, query):
    lexemes = db.execute(
        "SELECT coalesce(array_agg(lexeme ORDER BY positions[1]), '{}') AS l FROM unnest(to_tsvector('simple', %s))",
        (query,),
    ).fetchone()["l"]
    return search.query_terms(lexemes)


def _expected(db, query, *, doc_type=None):
    """D96 ③④ 를 파이썬에서 다시 센다 — 청크마다 어느 낱말을 맞혔는지만 DB 에 묻는다."""
    terms = _terms(db, query)
    rows = db.execute(
        "SELECT d.path, d.doc_type, c.tsv::text AS tsv,"
        " array(SELECT i FROM unnest(%s::text[]) WITH ORDINALITY AS u(q, i) WHERE c.tsv @@ u.q::tsquery) AS hits"
        " FROM kb_chunks c JOIN kb_documents d ON d.id = c.document_id WHERE d.project = %s",
        ([search.prefix_lexeme(t) for t in terms], PROJECT),
    ).fetchall()
    n = len(rows)
    df = {i: sum(1 for r in rows if i in r["hits"]) for i in range(1, len(terms) + 1)}
    w = {i: math.log((n + 1) / (df[i] + 0.5)) for i in df}
    total = sum(w.values())
    return {
        r["path"]
        for r in rows
        if r["hits"]
        and (doc_type is None or r["doc_type"] == doc_type)
        and sum(w[i] for i in r["hits"]) >= search.COVER_MIN * total
    }


@pytest.fixture
def corpus(tmp_path, clean):
    _index(
        tmp_path,
        {
            "docs/backup.md": ("runbook", "# 운영\n\n## 이벤트 백업\n\n원장은 매일 백업을 뜬다. 덤프를 저장소 밖에 둔다.\n"),
            "docs/port.md": ("runbook", "# 포트\n\n## 충돌\n\n8080 포트가 이미 쓰이면 기동이 멈춘다.\n"),
            "docs/search.md": ("api", "# 검색\n\n## 순위\n\n키워드 순위는 RRF 로 매긴다.\n"),
            "adr/role.md": ("adr", "# 역할\n\n## 권한\n\n요청은 원장을 고치지 못하는 역할로 붙는다.\n"),
        },
    )
    return tmp_path


# --- ① 조사 · 어미 · 묻는 말 ----------------------------------------------------------------


def test_the_old_and_query_finds_nothing_here(corpus, db):
    """대조 — D33 의 AND · 정확 일치로 걸면 0건이다. 아래 검사들이 새 규칙의 것임을 보인다 (2026-12-20 실측의 꼴)."""
    for query in ("덤프 백업", "포트가 충돌하면 어떻게 되나요"):
        hits = db.execute(
            "SELECT count(*) AS n FROM kb_chunks c JOIN kb_documents d ON d.id = c.document_id"
            " WHERE d.project = %s AND c.tsv @@ plainto_tsquery('simple', %s)",
            (PROJECT, query),
        ).fetchone()["n"]
        assert hits == 0, query


def test_a_keyword_query_finds_words_with_particles(corpus):
    """`덤프` · `백업` 은 문서의 `덤프를` · `백업을` 에 맞는다 — 정확 일치였던 D33 에서는 0건이다."""
    assert [r["path"] for r in docs({"query": "덤프 백업"})] == ["docs/backup.md"]


def test_a_question_finds_its_section(corpus):
    """묻는 말의 `어떻게` 는 빼고 `되나요` 는 뗀다."""
    got = docs({"query": "포트가 충돌하면 어떻게 되나요"})
    assert got and got[0]["path"] == "docs/port.md"


# --- ③④⑤ 무게와 덮음 --------------------------------------------------------------------


@pytest.mark.parametrize(
    "query",
    ["백업 방법", "덤프 백업", "원장 백업", "백업 포트", "원장", "역할 권한 원장", "쿠버네티스 파드 재시작", "백업 쿠버네티스", "검색 순위 키워드"],
)
def test_hits_match_the_rule_computed_apart(corpus, db, query):
    """히트 집합이 D96 ③④ 를 따로 센 값과 같다 — 부분 일치가 나오고(`백업 포트`) 색인 밖 주제는 빈다."""
    assert {r["path"] for r in docs({"query": query})} == _expected(db, query)


def test_an_off_topic_query_is_empty(corpus):
    """색인 밖 주제는 빈 결과다 — "없음" 이 뜻을 지킨다 (D96 ⑦)."""
    assert docs({"query": "쿠버네티스 파드 재시작"}) == []


def test_a_missing_term_outweighs_a_present_one(corpus, db):
    """어디에도 없는 낱말이 가장 무겁다 (D96 ③) — 한 낱말만 맞은 청크는 덮음에 못 미친다."""
    assert _expected(db, "백업 쿠버네티스") == set(), "전제: 이 색인에서 백업 하나로는 0.45 에 못 미친다"
    assert docs({"query": "백업 쿠버네티스"}) == []
    assert docs({"query": "백업"}), "대조: 백업 하나로는 찾는다"


def test_covering_more_weight_ranks_first(tmp_path, clean):
    """맞힌 무게가 `ts_rank` 보다 먼저다 (D96 ⑤). 짧아 `ts_rank` 가 높은 한 낱말 청크가 두 낱말을 다 맞힌 긴 청크를 앞서지 못한다."""
    filler = " ".join(f"채움{i}" for i in range(80))
    _index(
        tmp_path,
        {
            "docs/both.md": ("other", f"# 둘\n\n{filler} 알파낱말 베타낱말\n"),
            "docs/one.md": ("other", "# 하나\n\n알파낱말\n"),
            **{f"docs/beta{i}.md": ("other", f"# 베타{i}\n\n베타낱말 {i}\n") for i in range(3)},
        },
    )
    got = [r["path"] for r in docs({"query": "알파낱말 베타낱말"})]
    assert got[0] == "docs/both.md"
    assert "docs/one.md" in got


def test_filters_do_not_change_the_weights(tmp_path, clean, db):
    """무게는 project 전체에서 센다 (D96 ③). 필터 안에서 세면 필터 밖에 흔한 낱말이 무거워져 히트가 사라진다."""
    files = {f"docs/common{i}.md": ("runbook", f"# 흔함{i}\n\n공통낱말 이야기 {i}\n") for i in range(8)}
    files["adr/target.md"] = ("adr", "# 표적\n\n드문낱말 하나만 있다\n")
    _index(tmp_path, files)
    got = docs({"query": "공통낱말 드문낱말", "doc_type": "adr"})
    assert [r["path"] for r in got] == ["adr/target.md"]
    assert _expected(db, "공통낱말 드문낱말", doc_type="adr") == {"adr/target.md"}


def test_the_excerpt_highlights_by_the_prefix_query(tmp_path, clean):
    """발췌는 히트를 고른 질의(머리 일치)로 만든다 (D96 ⑤) — 낱말이 청크 끝에 있어도 발췌가 그 자리를 보인다.
    정확 일치 질의로 만들면 `백업을` 이 맞지 않아 `ts_headline` 이 앞머리를 낸다."""
    filler = " ".join(f"채움{i}" for i in range(200))
    _index(tmp_path, {"docs/long.md": ("other", f"# 긴글\n\n{filler} 끝에서 백업을 뜬다\n")})
    got = docs({"query": "백업"})
    assert len(got) == 1 and "백업을" in got[0]["excerpt"]
    assert "채움0 " not in got[0]["excerpt"]


# --- ② 낱말 상한 --------------------------------------------------------------------------


def test_more_than_sixteen_terms_is_rejected(corpus, db):
    words = " ".join(f"낱말{i}" for i in range(search.TERM_MAX + 1))
    with pytest.raises(service.ValidationFailed, match=r"^query has more than 16 terms$"):
        docs({"query": words})
    with pytest.raises(service.ValidationFailed, match=r"^query has more than 16 terms$"):
        events({"query": words})
    # D50 — VALIDATION 은 원장에 남지 않는다.
    assert db.execute("SELECT count(*) AS n FROM kb_query_logs WHERE project = %s", (PROJECT,)).fetchone()["n"] == 0


def test_sixteen_terms_and_folded_repeats_pass(corpus):
    """상한은 접은 낱말을 센다 — 조사만 다른 되풀이는 하나다."""
    docs({"query": " ".join(f"낱말{i}" for i in range(search.TERM_MAX))})
    assert docs({"query": " ".join(["백업", "백업을", "백업은", "백업의"] * 10)})


def test_an_operator_event_query_has_no_term_cap(clean):
    """연산자를 쓴 이벤트 질의는 D34 의 길이라 낱말 상한이 없다 (D96 ⑥)."""
    events({"query": " ".join(f"낱말{i}" for i in range(search.TERM_MAX + 4)) + " -빠짐"})


def test_a_query_with_no_lexeme_is_empty_and_logged(corpus, db):
    assert docs({"query": "!!! ???"}) == []
    row = db.execute(
        "SELECT hit_count FROM kb_query_logs WHERE project = %s ORDER BY id DESC LIMIT 1", (PROJECT,)
    ).fetchone()
    assert row["hit_count"] == 0


# --- ⑥ 이벤트의 두 길 ---------------------------------------------------------------------


def test_a_plain_event_query_uses_coverage(clean, db):
    hit = _add_event(db, "배포가 타임아웃으로 실패했다")
    _add_event(db, "인증서를 갱신했다")
    _add_event(db, "색인을 다시 만들었다")
    assert [r["id"] for r in events({"query": "배포는 왜 실패했나요"})] == [hit]
    assert [r["id"] for r in events({"query": "배포 타임아웃"})] == [hit]
    assert events({"query": "쿠버네티스 파드"}) == []


def test_an_event_query_with_operators_keeps_websearch(clean, db):
    """연산자가 있으면 D34 의 길 그대로다 — 부정이 돌고, 조사가 붙은 낱말은 여전히 다른 낱말이다 (D96 이 닫지 않는 것)."""
    _add_event(db, "배포 타임아웃으로 실패")
    kept = _add_event(db, "배포 실패")
    assert [r["id"] for r in events({"query": "배포 -타임아웃으로"})] == [kept]
    assert events({"query": '"배포 실패했나요"'}) == []


def test_event_filters_narrow_but_do_not_reweigh(clean, db):
    """이벤트의 무게도 project 전체에서 센다 — `kind` 필터 안에서 세면 표적이 덮음을 넘지 못한다."""
    for i in range(8):
        _add_event(db, f"공통낱말 성공 {i}", kind="success")
    target = _add_event(db, "드문낱말 실패", kind="failure")
    assert [r["id"] for r in events({"query": "공통낱말 드문낱말", "kind": "failure"})] == [target]


def test_event_order_after_coverage_is_newest_first(clean, db):
    """덮음과 `ts_rank` 가 같으면 `occurred_at DESC` · `id DESC` 다 (D96 ⑥)."""
    older = _add_event(db, "배포 실패", occurred_at="2025-01-01T00:00:00Z")
    newer = _add_event(db, "배포 실패", occurred_at="2026-01-01T00:00:00Z")
    assert [r["id"] for r in events({"query": "배포 실패"})] == [newer, older]


@pytest.mark.parametrize("term", ["백업", "it's", "a\\b", "a:b", "x'y\\'z", "&|!", "(", "d80:*"])
def test_a_prefixed_term_is_that_one_lexeme(db, term):
    """`prefix_lexeme` 의 글은 `::tsquery` 를 거쳐 그 렉심 하나의 머리 일치가 된다 — 따옴표·`\\` 가 연산자로 새지 않는다."""
    row = db.execute(
        "SELECT array_to_tsvector(ARRAY[%(t)s]) @@ %(q)s::tsquery AS self,"
        " array_to_tsvector(ARRAY[%(t)s || '뒤']) @@ %(q)s::tsquery AS longer,"
        " array_to_tsvector(ARRAY['다른']) @@ %(q)s::tsquery AS other,"
        " numnode(%(q)s::tsquery) AS nodes",
        {"t": term, "q": search.prefix_lexeme(term)},
    ).fetchone()
    assert (row["self"], row["longer"], row["other"], row["nodes"]) == (True, True, False, 1)


def test_operators_are_what_websearch_reads_not_a_spelling(clean, db):
    """연산자 판정은 Postgres 가 읽은 것이다 (D96 ⑥). 공백 없이 괄호 뒤에 붙은 `-` 도 websearch 에는 부정이다 —
    글자 규칙이 그것을 놓치면 `-타임아웃으로` 가 덮음 길에서 **찾을 낱말**이 되어 뜻이 뒤집힌다."""
    _add_event(db, "배포 타임아웃으로 실패")
    kept = _add_event(db, "배포 실패")
    assert [r["id"] for r in events({"query": "배포 (-타임아웃으로"})] == [kept]
    # 구는 연산자가 아니다 — `pre-commit` 이 든 질의도 덮음 길로 가서 조사가 붙은 낱말에 맞는다.
    hook = _add_event(db, "pre-commit 훅을 고쳤다")
    assert hook in [r["id"] for r in events({"query": "pre-commit 훅"})]


def test_the_pool_keeps_what_covers_more_even_with_a_low_ts_rank(clean, db):
    """히트가 풀(60)보다 많으면 풀을 자르는 정렬도 덮은 무게가 먼저다 (D96 ⑤).
    `ts_rank` 로 자르면 두 낱말을 다 맞힌 긴 청크가 짧은 한 낱말 청크들에 밀려 풀 밖으로 나가 결과에서 사라진다."""
    insert_doc = "INSERT INTO kb_documents (project, path, content_hash) VALUES (%s, %s, 'h') RETURNING id"
    short = db.execute(insert_doc, (PROJECT, "docs/short.md")).fetchone()["id"]
    long_ = db.execute(insert_doc, (PROJECT, "docs/long.md")).fetchone()["id"]
    with db.cursor() as cur:
        # 낱말마다 한쪽만 든 짧은 청크 70 개씩 — 한 낱말이 무게의 절반이라 저마다 덮음을 넘는다.
        cur.executemany(
            "INSERT INTO kb_chunks (document_id, chunk_idx, content) VALUES (%s, %s, %s)",
            [(short, i, "알파낱말" if i % 2 else "베타낱말") for i in range(140)],
        )
    filler = " ".join(f"채움{i}" for i in range(300))
    db.execute(
        "INSERT INTO kb_chunks (document_id, chunk_idx, content) VALUES (%s, 0, %s)",
        (long_, f"{filler} 알파낱말 베타낱말"),
    )
    got = docs({"query": "알파낱말 베타낱말"})
    assert got and got[0]["path"] == "docs/long.md"
