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
OTHER = "t_korean_other"  # 같은 DB 를 쓰는 다른 project (D89) — 무게에 들어오지 않아야 한다
FM = "---\ntitle: T\ndoc_type: {doc_type}\nstatus: current\nmodule: null\n---\n\n"

pytestmark = [needs_db]


@pytest.fixture
def clean(db):
    def wipe():
        for table in ("kb_query_logs", "kb_ingest_runs", "kb_documents", "kb_events"):
            db.execute(f"DELETE FROM {table} WHERE project = ANY(%s)", ([PROJECT, OTHER],))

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
        ([search.prefix_lexeme(t.text) for t in terms], PROJECT),
    ).fetchall()
    n = len(rows)
    df = {i: sum(1 for r in rows if i in r["hits"]) for i in range(1, len(terms) + 1)}
    w = {i: math.log((max(n, search.WEIGHT_FLOOR) + 1) / (df[i] + 0.5)) for i in df}
    total = sum(w.values())

    def least(hits):  # D112 ①
        return search.COVER_MANY_MIN if len(hits) >= search.COVER_MANY_TERMS else search.COVER_MIN

    return {
        r["path"]
        for r in rows
        if r["hits"]
        and (doc_type is None or r["doc_type"] == doc_type)
        and sum(w[i] for i in r["hits"]) >= least(r["hits"]) * total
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
    """묻는 말의 `어떻게` 와 `되나요` 는 뺀다 — `되나요` 는 꼬리만으로 된 낱말이다 (D96 ①)."""
    got = docs({"query": "포트가 충돌하면 어떻게 되나요"})
    assert got and got[0]["path"] == "docs/port.md"


# --- ③④⑤ 무게와 덮음 --------------------------------------------------------------------


@pytest.mark.parametrize(
    "query",
    ["백업 방법", "덤프 백업", "원장 백업", "백업 포트", "원장", "역할 권한 원장", "쿠버네티스 파드 재시작", "백업 쿠버네티스", "검색 순위 키워드",
     "원장 백업 덤프 쿠버네티스 파드 재시작 결제"],
)
def test_hits_match_the_rule_computed_apart(corpus, db, query):
    """히트 집합이 D96 ③④ 를 따로 센 값과 같다 — 부분 일치가 나오고(`백업 포트`) 색인 밖 주제는 빈다."""
    assert {r["path"] for r in docs({"query": query})} == _expected(db, query)


def test_an_off_topic_query_is_empty(corpus):
    """색인 밖 주제는 빈 결과다 — "없음" 이 뜻을 지킨다 (D96 ⑦)."""
    assert docs({"query": "쿠버네티스 파드 재시작"}) == []


def test_a_missing_term_outweighs_a_present_one(clean, db):
    """어디에도 없는 낱말이 가장 무겁다 (D96 ③) — 네 행에 있는 낱말 하나로는 없는 낱말 하나를 이기지 못한다."""
    for i in range(4):
        _add_event(db, f"백업 이야기 {i}")
    assert events({"query": "백업 쿠버네티스"}) == []
    assert len(events({"query": "백업"})) == 4, "대조: 백업 하나로는 찾는다"


def test_a_small_project_still_finds_by_one_of_two_words(clean, db):
    """행이 적은 project 도 두 낱말 가운데 하나를 맞힌 하나뿐인 행을 낸다 (D96 ③ 의 바닥).
    바닥이 없으면 행이 적은 동안 0건이다 — 새 project 의 문장 질의가 거의 다 그렇다."""
    hit = _add_event(db, "백업 절차를 정했다")
    for i in range(5):
        _add_event(db, f"다른 이야기 {i}")
    assert [r["id"] for r in events({"query": "백업 방법"})] == [hit]
    assert [r["id"] for r in events({"query": "백업은 어떻게 뜨나요"})] == [hit]


def test_the_exact_word_comes_before_its_longer_namesakes(tmp_path, clean, db):
    """`D9` 는 `D90` 보다 먼저다 (D96 ⑤). 머리 일치만 보면 덮은 무게가 같아 `ts_rank` 가 긴 이름들을 앞세운다."""
    many = "\n\n".join(f"## 절 {i}\n\nD90 D91 D92 D93" for i in range(12))
    filler = " ".join(f"채움{i}" for i in range(60))
    _index(
        tmp_path,
        {
            **{f"docs/n{i}.md": ("other", f"# 번호\n\n{many}\n") for i in range(6)},
            "docs/exact.md": ("other", f"# 하나\n\n{filler} D9 를 정했다\n"),
        },
    )
    got = docs({"query": "D9"})
    assert got[0]["path"] == "docs/exact.md"
    assert len(got) > 1, "대조: 머리가 같은 낱말도 히트다 — 순서만 바뀐다"

    exact = _add_event(db, f"{filler} D9 를 정했다", occurred_at="2025-01-01T00:00:00Z")
    for _ in range(3):
        _add_event(db, "D90 D91 D92")
    assert events({"query": "D9"})[0]["id"] == exact


def test_a_noun_that_ends_like_a_particle_is_not_cut_to_one_syllable(clean, db):
    """`평가` 는 `평` + `가` 가 아니다 (D96 ①) — 자르면 `평소` 가 걸려 없는 것을 있다고 말한다."""
    _add_event(db, "평소처럼 돌았다")
    assert events({"query": "평가"}) == []


def test_equal_weights_tie_whatever_the_order_of_addition(clean, db):
    """무게 합이 수학적으로 같으면 동점이고 최근 것이 먼저다 (D96 ⑤⑥). 접지 않으면 더한 순서의 끝자리가 순서를 정한다."""
    rare, common = (
        db.execute("SELECT ln(301::float8 / %s) AS w", (df + 0.5,)).fetchone()["w"] for df in (1, 2)
    )
    first, second = rare + rare + common, common + rare + rare
    assert first != second, "전제: 더하는 순서가 끝자리를 바꾼다"
    # 끝자리가 큰 쪽을 오래된 행으로 둔다 — 접지 않으면 그것이 앞선다.
    old, new = "2025-01-01T00:00:00Z", "2026-01-01T00:00:00Z"
    a = _add_event(db, "가갸낱말 나냐낱말 다댜낱말", occurred_at=old if first > second else new)
    b = _add_event(db, "라랴낱말 마먀낱말 바뱌낱말", occurred_at=new if first > second else old)
    _add_event(db, "다댜낱말", occurred_at=old)
    _add_event(db, "라랴낱말", occurred_at=old)
    got = [r["id"] for r in events({"query": "가갸낱말 나냐낱말 다댜낱말 라랴낱말 마먀낱말 바뱌낱말"})]
    assert got == ([b, a] if first > second else [a, b])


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


def test_covered_weight_outranks_exact_matches(tmp_path, clean, db):
    """덮은 무게가 그대로 맞힌 무게보다 먼저다 (D96 ⑤). 둘 다 머리로만 맞힌 청크가 하나를 그대로 맞힌 청크 여든보다 앞선다 —
    후보 60행을 고르는 정렬과 `rank()` 둘 다 그래야 한다."""
    ones = "\n\n".join(f"## 절 {i}\n\n{'알파낱말' if i % 2 else '베타낱말'} {i}" for i in range(80))
    _index(
        tmp_path,
        {
            "docs/a-ones.md": ("other", f"# 하나씩\n\n{ones}\n"),
            "docs/z-both.md": ("other", "# 둘\n\n알파낱말집 베타낱말집\n"),
        },
    )
    got = [r["path"] for r in docs({"query": "알파낱말 베타낱말"})]
    assert got[0] == "docs/z-both.md"
    assert "docs/a-ones.md" in got, "전제: 하나만 맞힌 청크도 히트다"

    both = _add_event(db, "알파낱말집 베타낱말집", occurred_at="2025-01-01T00:00:00Z")
    for word in ("알파낱말", "베타낱말"):
        _add_event(db, word)
    got = [r["id"] for r in events({"query": "알파낱말 베타낱말"})]
    assert got[0] == both and len(got) == 3


def test_ts_rank_breaks_ties_of_equal_weight(tmp_path, clean, db):
    """무게가 같으면 `ts_rank` 가 가른다 (D96 ⑤⑥) — 경로 순이나 최근 순보다 먼저다."""
    filler = " ".join(f"채움{i}" for i in range(60))
    dense = "알파낱말 하나"  # 낱말 수는 같고 짧다 — `ts_rank` 의 길이 정규화(인자 1)만이 둘을 가른다 (D33 §1)
    _index(
        tmp_path,
        {
            "docs/a-thin.md": ("other", f"# 옅다\n\n{filler} 알파낱말\n"),
            "docs/z-dense.md": ("other", f"# 짙다\n\n{dense}\n"),
        },
    )
    got = docs({"query": "알파낱말"})
    assert [r["path"] for r in got] == ["docs/z-dense.md", "docs/a-thin.md"]
    assert got[0]["score"] > got[1]["score"], "동점이 아니다"

    old = _add_event(db, dense, occurred_at="2025-01-01T00:00:00Z")
    new = _add_event(db, f"{filler} 알파낱말", occurred_at="2026-01-01T00:00:00Z")
    assert [r["id"] for r in events({"query": "알파낱말"})] == [old, new]


@pytest.mark.parametrize("query", ["`타임아웃`을", "(타임아웃)으로", "docs/plan.md를", "docs/plan.md에서만", "v1.2.3으로"])
def test_a_particle_the_parser_splits_off_is_not_a_missing_word(tmp_path, clean, db, query):
    """코드 스팬 · 경로 · 버전 뒤의 조사는 따로 선 렉심이 된다 — 없는 낱말로 세면 있는 행을 0건으로 답한다 (D96 ①)."""
    text = "타임아웃 docs/plan.md v1.2.3"
    ids = {_add_event(db, f"{text} {i}") for i in range(3)}
    _add_event(db, "다른 이야기")
    assert {r["id"] for r in events({"query": query})} == ids
    _index(tmp_path, {f"docs/t{i}.md": ("other", f"# 제목{i}\n\n{text}\n") for i in range(3)})
    assert len(docs({"query": query})) == 3


def test_the_pool_is_cut_by_ts_rank(tmp_path, clean):
    """무게가 같은 청크가 60 을 넘으면 `ts_rank` 가 높은 것이 후보에 남는다 (D96 ⑤) — 경로 순이 먼저면 여기서 사라진다."""
    filler = " ".join(f"채움{i}" for i in range(20))
    thin = "\n\n".join(f"## 절 {i}\n\n{filler} 알파낱말" for i in range(70))
    _index(tmp_path, {"docs/a.md": ("other", f"# 옅다\n\n{thin}\n"), "docs/z.md": ("other", "# 짙다\n\n알파낱말\n")})
    assert docs({"query": "알파낱말"})[0]["path"] == "docs/z.md"


def test_the_floor_is_not_a_ceiling(clean, db):
    """300 은 바닥이다 (D96 ③) — 행이 그보다 많으면 실제 수로 센다. 아홉 행에 있는 낱말 하나와 한 행에 있는 낱말 하나의
    질의는 행이 약 380 을 넘어야 앞의 낱말만으로 0.40 을 덮는다."""
    common = [_add_event(db, f"알파낱말 {i}") for i in range(9)]
    rare = _add_event(db, "베타낱말")
    assert [r["id"] for r in events({"query": "알파낱말 베타낱말"})] == [rare], "전제: 적을 때는 못 미친다"
    many = (
        "INSERT INTO kb_events (project, kind, title, summary, result, occurred_at)"
        " SELECT %s, 'failure', %s || g, '요약', 'failure', '2024-01-01T00:00:00Z' FROM generate_series(1, 800) AS g"
    )
    db.execute(many, (OTHER, "베타낱말 "))  # `N` 에도 `df` 에도 들어오지 않아야 한다
    assert [r["id"] for r in events({"query": "알파낱말 베타낱말"})] == [rare], "다른 project 의 행은 세지 않는다"
    db.execute(many, (PROJECT, "다른 이야기 "))
    assert {r["id"] for r in events({"query": "알파낱말 베타낱말", "top_k": 12})} == {rare, *common}


def test_other_projects_do_not_change_document_weights(tmp_path, clean, db):
    """문서의 `N` · `df` 도 그 project 의 청크만 센다 (D96 ③) — 한 DB 를 여러 저장소가 같이 쓴다 (D89)."""
    files = {f"docs/a{i}.md": ("other", f"# 가{i}\n\n알파낱말 {i}\n") for i in range(9)}
    _index(tmp_path, {**files, "docs/b.md": ("other", "# 나\n\n베타낱말\n")})
    many = (
        "INSERT INTO kb_chunks (document_id, chunk_idx, content) SELECT id, 1000 + g, %s || g"
        " FROM (SELECT min(id) AS id FROM kb_documents WHERE project = %s) AS d, generate_series(1, 800) AS g"
    )
    db.execute("INSERT INTO kb_documents (project, path, content_hash) VALUES (%s, 'docs/x.md', 'x')", (OTHER,))
    db.execute(many, ("베타낱말 ", OTHER))
    assert [r["path"] for r in docs({"query": "알파낱말 베타낱말"})] == ["docs/b.md"]
    db.execute(many, ("다른 이야기 ", PROJECT))
    assert len(docs({"query": "알파낱말 베타낱말"})) == 10, "대조: 같은 수가 이 project 에 있으면 문턱을 넘는다"


def test_the_weight_adds_a_half_to_the_row_count(clean, db):
    """무게의 분모는 `df + 0.5` 다 (D96 ③). 없는 낱말 둘과 네 행에 있는 낱말 둘로 된 질의에서 있는 둘은 0.396 만 덮는다 —
    1 을 더했다면 0.418 로 문턱을 넘는다."""
    for i in range(4):
        _add_event(db, f"감마낱말 델타낱말 {i}")
    assert events({"query": "카타낱말 파하낱말 감마낱말 델타낱말"}) == []
    assert events({"query": "카타낱말 감마낱말 델타낱말"}), "대조: 없는 낱말이 하나면 덮는다"


def test_three_words_together_need_less_of_the_query(clean, db):
    """D112 ①. 서로 다른 낱말 셋이 한 행에 있으면 0.30 이면 된다 — 없는 낱말이 다섯이면 0.332, 여섯이면 0.293 이다."""
    hit = _add_event(db, "가갸낱말 나냐낱말 다댜낱말")
    missing = [f"없는{c}{c}" for c in "각낙닥락막박"]
    query = "가갸낱말 나냐낱말 다댜낱말 " + " ".join(missing[:5])
    assert [r["id"] for r in events({"query": query})] == [hit]
    assert events({"query": f"{query} {missing[5]}"}) == []


def test_two_words_do_not_pass_the_lower_bar_however_often_they_repeat(clean, db):
    """D112 ①. 세는 것은 서로 다른 낱말이다. 둘은 0.356 을 덮어도 0.40 에 못 미쳐 나오지 않는다."""
    _add_event(db, "가갸낱말 나냐낱말 가갸낱말 나냐낱말")
    assert events({"query": "가갸낱말 나냐낱말 없는각각 없는낙낙 없는닥닥"}) == []
    assert events({"query": "가갸낱말 나냐낱말 없는각각 없는낙낙"}), "대조: 0.453 이면 나온다"


def test_the_english_function_words_are_the_ones_postgres_ships(db):
    """D112 ②. 목록은 PostgreSQL 의 `english.stop` 이다 — 사전이 버리는 낱말인지 하나씩 묻는다."""
    kept = db.execute(
        "SELECT w FROM unnest(%s::text[]) AS w WHERE ts_lexize('english_stem', w) IS DISTINCT FROM '{}'",
        (sorted(search.EN_STOP_WORDS),),
    ).fetchall()
    assert kept == []
    assert len(search.EN_STOP_WORDS) == 127, "그 파일의 줄 수다 — 빠진 낱말은 위의 물음에 걸리지 않는다"


def test_a_long_english_sentence_is_a_query(tmp_path, clean):
    """D112 ②. 상한 열여섯은 기능어를 뺀 뒤에 센다 — 전에는 이 문장이 `VALIDATION` 이었다."""
    _index(tmp_path, {"docs/port.md": ("other", "# Port\n\nThe service listens on a loopback port.\n")})
    query = "Which of the ports does the service listen on, and is it the same one when it is not on a loopback?"
    assert [r["path"] for r in docs({"query": query})] == ["docs/port.md"]


def test_the_event_search_drops_english_function_words_too(clean, db):
    """D112 ③. 두면 `does` · `the` · `when` 이 없는 낱말로 세어져 있는 낱말 하나를 덮는다."""
    hit = _add_event(db, "Deployment stalled")
    assert [r["id"] for r in events({"query": "when does the deployment break"})] == [hit]


def test_a_word_as_written_counts_as_exact(clean, db):
    """`재시도` 의 줄기는 `재시` 지만 적힌 그대로 맞힌 행이 `재시작` 보다 먼저다 (D96 ⑤)."""
    written = _add_event(db, "재시도 횟수", occurred_at="2025-01-01T00:00:00Z")
    _add_event(db, "재시작 재시작 재시작", occurred_at="2026-01-01T00:00:00Z")
    got = [r["id"] for r in events({"query": "재시도"})]
    assert got[0] == written and len(got) == 2


def test_filters_do_not_change_the_weights(tmp_path, clean, db):
    """무게는 project 전체에서 센다 (D96 ③). 필터 안에서 세면 필터 밖에 흔한 낱말이 무거워져 히트가 사라진다."""
    common = "\n\n".join(f"## 절 {i}\n\n공통낱말 흔한낱말 {i}" for i in range(40))
    files = {"docs/common.md": ("runbook", f"# 흔함\n\n{common}\n")}
    files["adr/target.md"] = ("adr", "# 표적\n\n드문낱말 하나만 있다\n")
    _index(tmp_path, files)
    got = docs({"query": "공통낱말 흔한낱말 드문낱말", "doc_type": "adr"})
    assert [r["path"] for r in got] == ["adr/target.md"]
    assert _expected(db, "공통낱말 흔한낱말 드문낱말", doc_type="adr") == {"adr/target.md"}


def test_the_excerpt_highlights_by_the_prefix_query(tmp_path, clean):
    """발췌는 히트를 고른 질의(머리 일치)로 만든다 (D96 ⑤) — 낱말이 청크 끝에 있어도 발췌가 그 자리를 보인다.
    정확 일치 질의로 만들면 `백업을` 이 맞지 않아 `ts_headline` 이 앞머리를 낸다."""
    filler = " ".join(f"채움{i}" for i in range(200))
    _index(tmp_path, {"docs/long.md": ("other", f"# 긴글\n\n{filler} 끝에서 백업을 뜬다\n")})
    got = docs({"query": "백업"})
    assert len(got) == 1 and "백업을" in got[0]["excerpt"]
    assert "채움0 " not in got[0]["excerpt"]


def test_the_excerpt_shows_every_word_the_row_matched(tmp_path, clean):
    """발췌는 그 행이 맞힌 낱말을 함께 보인다 (D96 ⑤) — 흔한 낱말이 앞에 여러 번 나오고 드문 낱말이 멀리 있어도.
    클라이언트는 발췌로 행을 가린다. 어디에도 없는 낱말은 발췌를 앞머리로 되돌리지 않는다."""
    gap = " ".join(f"채움{i}" for i in range(70))
    body = f"{gap} 공통낱말 {gap} 공통낱말 {gap} 공통낱말 {gap} 드문낱말 끝"
    _index(tmp_path, {"docs/long.md": ("other", f"# 긴글\n\n{body}\n"), "docs/b.md": ("other", "# 다른\n\n공통낱말\n")})
    got = {r["path"]: r["excerpt"] for r in docs({"query": "공통낱말 드문낱말 카타낱말"})}
    excerpt = got["docs/long.md"]
    assert "공통낱말" in excerpt and "드문낱말" in excerpt
    assert " … " in excerpt, "떨어진 두 조각이다"
    assert len(excerpt) <= search.EXCERPT_MAX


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
    for i in range(40):
        _add_event(db, f"공통낱말 흔한낱말 {i}", kind="success")
    target = _add_event(db, "드문낱말 실패", kind="failure")
    assert [r["id"] for r in events({"query": "공통낱말 흔한낱말 드문낱말", "kind": "failure"})] == [target]


def test_event_order_after_coverage_is_newest_first(clean, db):
    """덮음과 `ts_rank` 가 같으면 `occurred_at DESC` · `id DESC` 다 (D96 ⑥)."""
    older = _add_event(db, "배포 실패", occurred_at="2025-01-01T00:00:00Z")
    newer = _add_event(db, "배포 실패", occurred_at="2026-01-01T00:00:00Z")
    same_time = _add_event(db, "배포 실패", occurred_at="2026-01-01T00:00:00Z")
    assert [r["id"] for r in events({"query": "배포 실패"})] == [same_time, newer, older]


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
