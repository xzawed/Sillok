"""6단계 검색의 DB 경로 (D33 · D34).

키가 없으므로 벡터 팔은 언제나 비어 있다 — 그것이 D2 가 정한 정상 상태다.
그 상태에서도 병합·상한·정렬·`excerpt` 는 전부 관측된다.
"""

from __future__ import annotations

import re

import psycopg
import pytest

from sillok import search, service

import gitrepo
from dbcheck import DSN, needs_db
from test_service import vector_mechanism_in

PROJECT = "t_step6"
FM = "---\ntitle: T\ndoc_type: other\nstatus: current\nmodule: null\n---\n\n"

pytestmark = [needs_db]


@pytest.fixture
def clean(db):
    def wipe():
        for table in ("kb_query_logs", "kb_ingest_runs", "kb_documents", "kb_events"):
            db.execute(f"DELETE FROM {table} WHERE project = %s", (PROJECT,))

    wipe()
    yield PROJECT
    wipe()


@pytest.fixture
def indexed(tmp_path, clean):
    """작은 workspace 를 만들어 실제 ingest 로 색인한다."""

    def write(rel, text):
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")

    write("docs/alpha.md", FM + "# 알파\n\n검색 낱말 하나\n")
    write("docs/beta.md", FM + "# 베타\n\n검색 낱말 둘\n\n## 다른 절\n\n검색 낱말 셋\n")
    write("adr/gamma.md", FM + "# 감마\n\n관계없는 본문\n")
    gitrepo.ingest(DSN, PROJECT, tmp_path)
    return tmp_path


def docs(body):
    return service.search_docs(DSN, {"project": PROJECT, **body})["results"]


def events(body):
    return service.search_events(DSN, {"project": PROJECT, **body})["results"]


# --- 요청 검증 (D33 §6) ------------------------------------------------------


def test_docs_query_is_required(clean):
    """문서 검색에는 질의 말고 신호가 없다 — 필터만으로는 "관련 문서 전부" 가 된다."""
    for bad in (None, "", "   "):
        with pytest.raises(service.ValidationFailed, match="query"):
            service.search_docs(DSN, {"project": PROJECT, "query": bad})


def test_events_query_is_optional(clean, db):
    """이벤트는 필터만으로도 완결된 요청이 된다 — "지난 달 auth 의 실패"."""
    _add_event(db, "락 경쟁", "요약")
    got = events({})
    assert len(got) == 1
    # 순위가 없는 것이지 0점이 아니다 (D23 의 avg_resolution_seconds 선례).
    assert got[0]["score"] is None


def test_top_k_out_of_range_is_rejected_not_clamped(indexed):
    """조용히 12 로 접으면 호출자가 자기 요청을 오해한다 (D25 선례)."""
    for bad in (0, -1, 13, 100):
        with pytest.raises(service.ValidationFailed, match="top_k"):
            docs({"query": "검색", "top_k": bad})
    assert docs({"query": "검색", "top_k": 12})


# --- 병합과 점수 (D33 §2·§5) -------------------------------------------------


def test_the_top_score_is_one_over_k_plus_one(indexed):
    """목록이 하나뿐인 오늘, 결과가 있는 모든 질의의 1위 점수가 같다.

    임계값을 걸려는 소비자는 즉시 그것이 불가능함을 본다 — 정규화의 정반대다.
    """
    got = docs({"query": "검색"})
    assert got[0]["score"] == round(1.0 / (search.RRF_K + 1), search.SCORE_DIGITS)


def test_empty_result_is_not_an_error(indexed):
    """빈 결과는 200 에 빈 배열이다 (D21). 모델이 채울 문장을 넣지 않는다."""
    assert docs({"query": "이런낱말은없다xyz"}) == []


def test_a_query_with_no_lexemes_returns_nothing(indexed):
    """그 갈래를 "질의 없음" 으로 접으면 필터 집합이 검색 결과로 나간다."""
    assert docs({"query": "???"}) == []


def test_stored_vectors_are_never_read_by_search_docs(indexed, db, monkeypatch):
    """**D86 — 문서 검색은 키워드 팔 하나다.** 컬럼에 값이 있어도 검색은 그것을 보지 않는다.

    벡터 팔이 살아 있으면 거리 임계값이 없어 필터 없는 0건이 사라졌다 (D65). 스키마의 `embedding` 은
    남아 있으므로(D86 ④) 값을 넣어 두고 잰다 — ① 맞지 않는 질의는 여전히 0건이다 ② Postgres 로 간
    질의문 어디에도 벡터 기전(`<=>` 등 · `embedding`)이 없다. ② 가 없으면 `ORDER BY embedding <=> …` 를
    키워드 결과 뒤에 붙인 구현이 ① 만으로는 초록이다.
    """
    known = "[" + ",".join(["0.5", "-0.25", "0.125"] + ["0"] * 1533) + "]"
    db.execute(
        "UPDATE kb_chunks SET embedding = %s::vector WHERE document_id IN"
        " (SELECT id FROM kb_documents WHERE project = %s)",
        (known, PROJECT),
    )
    db.commit()

    assert docs({"query": "이런낱말은없다xyz"}) == []
    # **대조군.** 이것이 없으면 `언제나 빈 배열` 버그도 초록이다.
    assert docs({"query": "검색"}), "키워드로 맞는 질의가 0건이다"

    seen = _captured_sql(monkeypatch, lambda: docs({"query": "검색"}))
    assert seen, "질의를 하나도 잡지 못했다 — 캡처가 비면 이 검사는 공허하다"
    offenders = {sql: found for sql in seen if (found := vector_mechanism_in(sql))}
    assert offenders == {}, f"search_docs 가 벡터 기전을 썼다: {offenders}"


# --- 필터 (D33 §1) ----------------------------------------------------------


def test_filters_are_applied_in_the_arm_not_after_the_merge(indexed, tmp_path):
    """병합 뒤에 거르면 걸러질 행이 후보 칸을 먹는다.

    **옛 본문은 이 고장을 못 봤다.** 색인에 `doc_type=adr` 문서가 없어서 두 구현이
    똑같이 빈 목록을 냈다 — 팔에서 걸러도 병합 뒤에 걸러도 결과가 같다 (Grok 지적).

    고장이 보이려면 **풀이 실제로 자라야 한다.** 걸릴 문서를 `CANDIDATE_POOL` 보다 많이
    쌓고, 찾는 문서 하나를 그 홍수보다 뒤로 보낸다. 팔에서 걸면 필터가 홍수를 먼저
    지워 그 하나가 풀에 들고, 병합 뒤에 걸면 홍수가 풀을 채워 그 하나가 사라진다.
    """
    docs_dir = tmp_path / "docs"
    body = FM + "# 홍수\n\n필터낱말 본문\n"
    for i in range(search.CANDIDATE_POOL + 5):
        (docs_dir / f"z{i:03d}.md").write_text(body, encoding="utf-8", newline="\n")
    # 같은 낱말을 갖지만 `doc_type` 이 다르고, **이름이 홍수보다 뒤다.**
    # `adr/` 에 두면 경로가 `docs/` 보다 앞서 정렬돼 필터 없이도 늘 1위가 된다 —
    # 그러면 아래 대조군이 아무것도 증명하지 못한다 (실측으로 한 번 걸렸다).
    # `doc_type` 은 경로가 아니라 front matter 가 정한다 (D29).
    (docs_dir / "zzzz-target.md").write_text(
        "---\ntitle: T\ndoc_type: adr\nstatus: current\nmodule: null\n---\n\n# 대상\n\n필터낱말 본문\n",
        encoding="utf-8", newline="\n")
    gitrepo.ingest(DSN, PROJECT, tmp_path)

    got = docs({"query": "필터낱말", "doc_type": "adr", "top_k": 8})
    assert [r["path"] for r in got] == ["docs/zzzz-target.md"], (
        "필터가 팔이 아니라 병합 뒤에 걸렸다 — 홍수가 후보 칸을 먹었다"
    )
    # 필터 없이 부르면 홍수가 상위를 채운다. 위 결과가 우연이 아님을 보인다.
    flooded = {r["path"] for r in docs({"query": "필터낱말", "top_k": 8})}
    assert "docs/zzzz-target.md" not in flooded

    # 집합을 비우는 필터는 여전히 빈 목록이다 (D33 §1).
    assert docs({"query": "검색", "status": "stale"}) == []


# --- 질의 파서 (D33 §3 · D34 §3, 두 비명 표가 약속한 검사) ----------------------
#
# **두 파서 다 예외를 내지 않는 종류다.** `to_tsquery` 로 바꾸면 사용자 오타 하나가
# `INTERNAL 500` 이 된다 — 클라이언트 잘못도 서버 결함도 아닌 것이 서버 결함으로 나간다.
# 두 표의 그 칸이 약속한 검사인데 트리에 없었다 (2026-09-16 전수 대조).

# **생존 집합이다.** `to_tsquery` 가 거절하는 입력들이 아니라, 두 검색이 어느 것에도
# 예외를 내지 않아야 하는 입력들이다. 클라이언트는 문자열 하나를 칠 뿐 파서를 고르지 않는다.
# 상수를 한곳에 둬 두 검색이 **같은 입력**으로 잠긴다.
#
# 전부가 가르지는 않는다 — 세 호출부를 `to_tsquery` 로 바꿔 주입하니 **스물둘 중 열여덟**이
# 물었다. 남은 넷은 `-단어`·`""` **두 입력이 두 검사에 걸린 것**이고(입력 넷이 아니다),
# 그 둘은 그 파서도 받는다. 그래도 뺄 수 없다 — **D33 비명 표가 이름으로 든 셋이 그 둘을 포함한다.**
# 빼면 검사가 자기가 인용한 문장보다 좁아진다.
SURVIVAL_QUERIES = ["&", "|", "!", "-단어", '""', "(", ")", "( 검색", "a & & b", ":*", "<->"]


@pytest.mark.parametrize("bad", SURVIVAL_QUERIES)
def test_docs_survive_a_query_that_would_break_to_tsquery(indexed, bad):
    """D33 §3·비명 표 — `&`·`-단어`·`""` 입력이 예외 없이 지나는지.

    걸리는 것을 요구하지 않는다. **예외가 나지 않고 봉투가 성립하는 것**이 계약이다.
    `to_tsquery` 로 바꾸면 여기서 psycopg 구문 오류가 나고 D21 이 그것을 500 으로 접는다.
    """
    got = docs({"query": bad})
    assert isinstance(got, list)
    for row in got:
        assert "path" in row and "score" in row


@pytest.mark.parametrize("bad", SURVIVAL_QUERIES)
def test_events_survive_a_query_that_would_break_to_tsquery(clean, db, bad):
    """D34 §3 — 깨진 질의 문자열에 200 과 빈 배열을 단언 (D34 비명 표, 감사 F051).

    이벤트 쪽 파서는 `websearch_to_tsquery` 다. 괄호 하나가 `INTERNAL` 이 되면 안 된다.

    **빈 배열이다.** `-단어` 는 `websearch_to_tsquery` 에서 유효한 NOT 이고 아래 이벤트에 참이다 —
    그래도 0건인 것은 빈 tsvector 에도 참인 질의를 0건으로 두는 D69 ⑤ 때문이다. 예전 docstring 은 D69 전의
    의미론으로 `행을 돌려준다` 고 적고 빈 배열을 단언하지 않았다. 이벤트는 NOT 이 참이 되도록 고른 것이다.
    HTTP 얼굴로도 부른다 — 표가 요구하는 것은 함수의 리스트가 아니라 **200 과 빈 배열**이다.
    """
    _add_event(db, "제목", "요약")
    assert events({"query": bad}) == []
    res = _client().post("/v1/search/events", json={"project": PROJECT, "query": bad})
    assert res.status_code == 200, res.text
    # 봉투 전체다 — `data` 에 모델이 채울 문장 같은 다른 키가 끼면 금지 조항 위반이다 (CLAUDE.md)
    assert res.json() == {"ok": True, "data": {"results": []}}


def test_docs_negation_does_not_match_the_whole_index(indexed):
    """D33 비명 표의 다른 반쪽 — `색인 전체가 매칭된다`. 위 생존 검사는 모양만 봐서 이것을 물지 못했다.

    문서 검색은 `-` 를 부정으로 읽지 않는다 (D96 ①) — 어디에도 없는 낱말이면 0건이다.
    `websearch_to_tsquery` 로 바꾸면 `!'낱말'` 이 되어 그 낱말이 없는 청크 **전부**가 걸린다 (2026-12-09 리뷰).
    """
    assert docs({"query": "어디에도없는낱말zq"}) == []  # 대조군 — 부정 없이도 0건이어야 아래가 뜻을 갖는다
    assert docs({"query": "-어디에도없는낱말zq"}) == []


def test_a_null_filter_field_does_not_filter(indexed):
    assert len(docs({"query": "검색", "module": None})) == len(docs({"query": "검색"}))


# --- 문서당 상한 (D33 §6) ----------------------------------------------------


def test_one_document_takes_at_most_two_rows(indexed, tmp_path):
    """상한이 없으면 한 파일이 칸을 다 가져간다."""
    body = "\n\n".join(f"## 절 {i}\n\n검색 낱말 반복 {i}" for i in range(5))
    (tmp_path / "docs" / "many.md").write_text(FM + "# 많음\n\n" + body + "\n", encoding="utf-8", newline="\n")
    gitrepo.ingest(DSN, PROJECT, tmp_path)

    got = docs({"query": "반복", "top_k": 8})
    assert len(got) == 2
    assert {r["path"] for r in got} == {"docs/many.md"}


def test_the_cap_does_not_refill(indexed, tmp_path):
    """여덟을 요청해 적게 오는 것이 정상이다 — 메우면 상한이 도는지 아무도 모른다."""
    body = "\n\n".join(f"## 절 {i}\n\n유일낱말 {i}" for i in range(6))
    (tmp_path / "docs" / "many.md").write_text(FM + "# 많음\n\n" + body + "\n", encoding="utf-8", newline="\n")
    gitrepo.ingest(DSN, PROJECT, tmp_path)
    assert len(docs({"query": "유일낱말", "top_k": 8})) == 2


# --- 순서 (D33 §7) ----------------------------------------------------------


def test_the_candidate_pool_boundary_uses_c_collation(indexed, tmp_path, db):
    """D33 §3 의 `COLLATE "C"` 행. **위 동점 검사로는 못 잡는다** — 실측으로 확인했다.

    최종 순서는 파이썬이 정하므로(`order_and_cut`) SQL 의 `COLLATE` 를 지워도 출력 순서가
    안 바뀐다. `COLLATE "C"` 가 실제로 사는 자리는 **후보 풀 60행을 고르는 `ORDER BY`** 다.
    그래서 **풀이 실제로 자를 만큼** 동점 행을 만들어야 이 규칙이 보인다.

    동점 청크를 `CANDIDATE_POOL + 1` 개 만든다. 이름 하나만 로케일이 가르는 것으로 둔다:
        C 정렬   docs/_x.md < docs/a00.md      → `_x` 가 풀에 들고 `a59` 가 잘린다
        DB 기본  docs/a00.md < … < docs/_x.md → `_x` 가 잘린다
    `COLLATE "C"` 를 지우면 `_x` 가 결과에서 사라진다.

    **이 검사가 무는 것은 키워드 팔의 `COLLATE` 다.** 벡터 팔의 같은 절은 키가 없는
    v1 에서 아예 실행되지 않으므로 여기서 잠기지 않는다 (Grok 지적).
    """
    # **공허해질 수 있는 검사라 먼저 대조한다.** DB 기본 정렬이 이미 C 면 `COLLATE` 를
    # 지워도 순서가 같아 이 검사가 초록인 채로 아무것도 증명하지 않는다 — #66 이
    # 없애려던 바로 그 부류다. 조용히 지나가지 않게 이유를 적고 skip 한다.
    #
    # `VALUES (...)` 로 쓰지 않는다 — `test_db_tests_only_touch_their_own_project` 의
    # 그물이 그 모양의 첫 문자열을 project 이름으로 읽는다. 실제로 한 번 물렸다.
    row = db.execute(
        """
        SELECT ('_x' < 'a00') AS by_default,
               ('_x' COLLATE "C" < 'a00' COLLATE "C") AS by_c
        """
    ).fetchone()
    if row["by_default"] == row["by_c"]:
        pytest.skip("이 DB 의 기본 정렬이 C 와 같아 COLLATE 제거를 관측할 수 없다")
    docs_dir = tmp_path / "docs"
    body = FM + "# 동점\n\n풀경계낱말 본문이 완전히 같다\n"
    for i in range(search.CANDIDATE_POOL):
        (docs_dir / f"a{i:02d}.md").write_text(body, encoding="utf-8", newline="\n")
    (docs_dir / "_x.md").write_text(body, encoding="utf-8", newline="\n")
    gitrepo.ingest(DSN, PROJECT, tmp_path)

    got = docs({"query": "풀경계낱말", "top_k": 12})
    paths = [r["path"] for r in got]
    assert len(got) == 12
    # 전부 동점이므로 파이썬 정렬은 키 오름차순이고, `_` 는 `a` 보다 앞이다.
    assert paths[0] == "docs/_x.md", f"풀이 C 순서로 잘리지 않았다: {paths[:3]}"


def test_the_candidate_pool_is_sixty_whatever_top_k(clean, tmp_path):
    """D33 §2 — **후보 풀은 60행이고 `top_k` 와 무관하다.** 팔은 하나다 (D86).

    팔이 하나면 순위가 그대로 점수라 풀이 몇이든 앞 열둘이 같다 — 풀의 경계가 보이려면
    **문서당 상한(2)이 풀 안의 행을 걷어내야 한다.** 모든 청크가 동점이고 순서는 경로·청크 번호다:

        docs/a.md  30청크   1–30위   → 둘만 남는다
        docs/b.md  29청크   31–59위  → 둘만 남는다
        docs/c.md   1청크   60위     ← 풀이 59 면 빠진다
        docs/d.md   1청크   61위     ← 풀이 61 이면 들어온다
        docs/e*.md  10개    62위–    ← 풀이 61 을 넘으면 들어온다

    그래서 결과는 `a a b b c` 다섯 행이어야 하고, `top_k` 를 줄이면 그 앞자리다.
    2026-12-20 전에는 두 팔의 경계를 엇갈려 쟀다 — 벡터 팔이 없어진 뒤 같은 규칙을 이 모양으로 잰다.
    """
    pool = 60  # 상수를 읽지 않는다 — 읽으면 상수를 바꿔도 이 검사가 따라 움직인다
    docs_dir = tmp_path / "docs"
    docs_dir.mkdir()

    def sections(n: int) -> str:
        # 절마다 청크 하나다. 제목 낱말의 길이를 같게 두어 `ts_rank` 가 전부 동점이 되게 한다.
        return FM + "\n\n".join(f"# 절{i:03d}\n\n풀고정낱말 본문" for i in range(n)) + "\n"

    (docs_dir / "a.md").write_text(sections(30), encoding="utf-8", newline="\n")
    (docs_dir / "b.md").write_text(sections(pool - 31), encoding="utf-8", newline="\n")
    (docs_dir / "c.md").write_text(sections(1), encoding="utf-8", newline="\n")
    (docs_dir / "d.md").write_text(sections(1), encoding="utf-8", newline="\n")
    for i in range(10):
        (docs_dir / f"e{i}.md").write_text(sections(1), encoding="utf-8", newline="\n")
    gitrepo.ingest(DSN, PROJECT, tmp_path)

    full = docs({"query": "풀고정낱말", "top_k": 12})
    # **전제를 먼저 본다** — 동점이 아니면 경계를 경로가 정하지 않아 아래 단언이 엉뚱한 것을 잠근다.
    assert len({r["score"] for r in full}) == 1, full
    paths = [r["path"] for r in full]
    assert paths == ["docs/a.md", "docs/a.md", "docs/b.md", "docs/b.md", "docs/c.md"], paths
    for top_k in range(1, 12):
        assert [r["path"] for r in docs({"query": "풀고정낱말", "top_k": top_k})] == paths[:top_k], top_k


def test_the_same_query_returns_the_same_rows(indexed):
    """순서가 실행마다 달라지면 9단계의 원장이 무엇의 기록도 아니다."""
    first = [(r["path"], r["heading_path"]) for r in docs({"query": "검색"})]
    for _ in range(3):
        assert [(r["path"], r["heading_path"]) for r in docs({"query": "검색"})] == first


def test_results_are_sorted_by_score_then_key(indexed):
    got = docs({"query": "검색", "top_k": 12})
    keys = [(-r["score"], r["path"]) for r in got]
    assert keys == sorted(keys)


# --- excerpt (D33 §8) -------------------------------------------------------


def test_excerpt_shows_why_the_chunk_matched(indexed, tmp_path):
    """`content` 에만 걸면 제목으로 매칭된 청크가 강조 없는 앞머리를 돌려준다."""
    (tmp_path / "docs" / "title_only.md").write_text(
        FM + "# 제목에만있는낱말\n\n본문에는 그 말이 없다\n", encoding="utf-8", newline="\n")
    gitrepo.ingest(DSN, PROJECT, tmp_path)
    got = docs({"query": "제목에만있는낱말"})
    assert got
    assert "제목에만있는낱말" in got[0]["excerpt"]


def _picked(cur, query, project=PROJECT):
    """`_decorate` 에 넘길 것을 실제 병합 경로로 만든다. 손으로 dict 를 빚지 않는다."""
    where, params = service._doc_filters({"project": project}, project)
    keyword = service._keyword_arm(cur, where, params, service._query_terms(cur, query))
    return keyword, search.order_and_cut(search.rrf(keyword), 12)


def test_excerpt_is_clipped_with_a_mark(indexed, tmp_path):
    """**잘린 행을 실제로 본다** (D33 §8).

    옛 검사는 `len <= EXCERPT_MAX` 만 봤다. 짧은 발췌도 그것을 만족하므로
    `clip_excerpt` 를 통째로 들어내도 초록이었다 — 무는 것이 없었다.

    잘리는 자리는 **키워드로 걸리지 않은 행**이다. 걸린 행은 `ts_headline` 이 짧은 조각을
    돌려주기 때문이다 (실측: 179자). 그래서 `matched` 를 비워 `left(c.content, …)` 가지를
    태운다 — 벡터 팔만 올린 행이 그 상태이고, 키가 있으면 실제로 생긴다.
    """
    (tmp_path / "docs" / "long.md").write_text(
        FM + "# 긺\n\n" + ("길다 " * 900) + "긴낱말표식\n", encoding="utf-8", newline="\n")
    gitrepo.ingest(DSN, PROJECT, tmp_path)

    with service.connect(DSN) as conn, conn.cursor() as cur:
        _, picked = _picked(cur, "길다")
        assert picked, "후보가 없으면 이 검사는 아무것도 보지 못한다"
        # 키워드 히트로 보지 않는다 → ts_headline 대신 본문 앞머리를 가져온다.
        rows = service._decorate(cur, picked, search.query_terms(["길다"]), set())

    clipped = [r for r in rows if r["excerpt"].endswith(search.ELLIPSIS)]
    assert clipped, "잘린 행이 하나도 없다 — clip_excerpt 가 도는지 보지 못한다"
    for row in clipped:
        # 잘린 행은 정확히 상한이다. `EXCERPT_MAX - 1` 자 + 말줄임표 한 글자.
        assert len(row["excerpt"]) == search.EXCERPT_MAX
    assert all(len(r["excerpt"]) <= search.EXCERPT_MAX for r in rows)


def test_a_keyword_hit_is_not_clipped_and_carries_no_mark(indexed):
    """대조군 둘을 겸한다.

    말줄임표가 **잘린 행에만** 붙는지, 그리고 키워드로 걸린 행은 `ts_headline` 이라
    애초에 짧은지. 이것이 없으면 위 검사는 `clip_excerpt` 가 모든 발췌에 말줄임표를
    붙여도 통과한다.
    """
    rows = docs({"query": "검색"})
    assert rows
    assert all(len(r["excerpt"]) < search.EXCERPT_MAX for r in rows)
    assert not any(r["excerpt"].endswith(search.ELLIPSIS) for r in rows)


def test_a_chunk_deleted_under_us_is_dropped_not_a_500(indexed, db):
    """팔 질의와 `excerpt` 질의는 **같은 스냅숏이 아니다** (READ COMMITTED).

    그 사이 동시 ingest 가 청크를 지우면 옛 코드는 `by_id[...]` 에서 KeyError 를 냈고,
    D21 의 포괄 예외가 그것을 `INTERNAL 500` 으로 접었다 — 클라이언트 잘못도
    서버 결함도 아닌 것이 서버 결함으로 보고되는 자리다.

    사라진 행은 빠지기만 하고 **남은 행의 순서와 점수는 그대로**여야 한다 (D33 §5).
    """
    with service.connect(DSN) as conn, conn.cursor() as cur:
        keyword, picked = _picked(cur, "검색")
        assert len(picked) >= 2, "지울 행과 남을 행이 함께 있어야 한다"
        # **다른 연결의 커밋이다.** autocommit 인 `db` 픽스처라 다음 문장이 그것을 본다.
        db.execute("DELETE FROM kb_chunks WHERE id = %s", (picked[0]["id"],))
        rows = service._decorate(cur, picked, search.query_terms(["검색"]), {r.key for r in keyword})

    assert [r["path"] for r in rows] == [p["path"] for p in picked[1:]]
    assert [r["score"] for r in rows] == [p["score"] for p in picked[1:]]


def test_commit_sha_is_the_rows_commit_and_status_comes_from_the_document(indexed):
    got = docs({"query": "검색"})
    # D88 ④: 그 행을 마지막으로 쓴 run 의 커밋이다 — 40자 16진.
    assert got and all(len(r["commit_sha"]) == 40 and int(r["commit_sha"], 16) >= 0 for r in got)
    assert all(r["status"] == "current" for r in got)


# --- 이벤트 (D34) -----------------------------------------------------------


def _captured_sql(monkeypatch, call) -> list[str]:
    """`call()` 이 Postgres 로 실제로 보낸 질의문을 전부 모아 돌려준다.

    감싸는 곳은 psycopg 의 Connection·Cursor 네 클래스다. 로컬 커서만 감싸면
    도우미가 `connect()` 를 새로 여는 순간 새어 나간다.
    `test_event_stats_never_sends_a_vector_query` 와 같은 기전이다.
    """
    seen: list[str] = []
    for target, names in (
        (psycopg.Connection, ("execute",)),
        (psycopg.Cursor, ("execute", "executemany")),
        (psycopg.ClientCursor, ("execute", "executemany")),
        (psycopg.ServerCursor, ("execute", "executemany")),
    ):
        for name in names:
            original = getattr(target, name)

            def spy(self, query, *args, _original=original, **kwargs):
                seen.append(str(query))
                return _original(self, query, *args, **kwargs)

            monkeypatch.setattr(target, name, spy)
    call()
    return seen


def _add_event(db, title, summary, root_cause=None, resolution=None, kind="failure"):
    return db.execute(
        "INSERT INTO kb_events (project, kind, title, summary, root_cause, resolution,"
        " result, occurred_at) VALUES (%s, %s, %s, %s, %s, %s, 'failure', now()) RETURNING id",
        (PROJECT, kind, title, summary, root_cause, resolution),
    ).fetchone()["id"]


def test_events_are_found_by_all_four_fields(clean, db):
    """D34 §2. `root_cause`·`resolution` 을 빼면 "왜 깨졌나" 를 묻는 질의를 놓친다."""
    _add_event(db, "제목낱말", "요약낱말", "원인낱말", "해결낱말")
    for word in ("제목낱말", "요약낱말", "원인낱말", "해결낱말"):
        assert len(events({"query": word})) == 1, f"{word} 로 못 찾았다"


def test_an_event_with_a_null_field_is_still_searchable(clean, db):
    """coalesce 를 하나만 빼도 그 행이 검색에서 통째로 사라진다. 오류는 없다."""
    _add_event(db, "널제목낱말", "요약", root_cause=None, resolution=None)
    assert len(events({"query": "널제목낱말"})) == 1


def test_events_with_a_value_but_no_lexemes_return_nothing(clean, db):
    """`"???"` 를 친 사람이 최근 이벤트를 검색 결과로 받으면 안 된다."""
    _add_event(db, "무엇", "요약")
    assert events({"query": "???"}) == []
    # 반대로 질의가 없으면 필터 집합이 결과다.
    assert len(events({})) == 1


def test_events_without_a_query_are_newest_first(clean, db):
    first = _add_event(db, "먼저", "요약")
    second = _add_event(db, "나중", "요약")
    got = events({})
    assert [r["id"] for r in got] == [second, first]


def test_event_filters_come_first(clean, db):
    _add_event(db, "필터낱말", "요약", kind="failure")
    _add_event(db, "필터낱말", "요약", kind="decision")
    assert len(events({"query": "필터낱말"})) == 2
    assert len(events({"query": "필터낱말", "kind": "decision"})) == 1


def test_event_score_is_the_single_list_rrf(clean, db):
    _add_event(db, "점수낱말", "요약")
    got = events({"query": "점수낱말"})
    assert got[0]["score"] == round(1.0 / (search.RRF_K + 1), search.SCORE_DIGITS)


def test_events_have_no_vector_arm(clean, db, monkeypatch):
    """v1 은 이벤트를 임베딩하지 않는다 (D34 §5).

    **옛 본문은 데이터를 셌다** — `embedding IS NOT NULL` 이 0행인지. 그것으로는
    `search_events` 에 `ORDER BY embedding <=> …` 를 더해도 초록이다. 컬럼이 전부
    NULL 이면 거리 정렬이 그냥 물리 순서가 되고 오류도 안 나기 때문이다 (Grok 지적).

    D34 가 약속한 것은 **SQL 에 벡터 연산자가 없다** 이므로 실행된 질의문을 잡아서 본다.
    `event_stats` 가 이미 같은 감시를 쓴다 — 잡는 대상만 틀려 있었다.
    """
    _add_event(db, "벡터없음", "요약")
    seen = _captured_sql(monkeypatch, lambda: events({"query": "벡터없음"}))

    assert seen, "질의를 하나도 잡지 못했다 — 캡처가 비면 이 검사는 공허하다"
    offenders = {sql: found for sql in seen if (found := vector_mechanism_in(sql))}
    assert offenders == {}, f"search_events 가 벡터 기전을 썼다: {offenders}"


def test_the_event_tsv_expression_matches_the_module_constant(clean, db):
    """D34 §2. 파일과 DB 가 갈라져도 러너는 성공을 보고한다 (ADD COLUMN IF NOT EXISTS).

    상수가 아무 데도 쓰이지 않으면 그것은 죽은 코드이고, 갈라짐을 아무도 못 본다.
    이 검사가 그 상수를 살아 있게 만든다 — `CHUNK_TEXT_SQL` 에 한 것과 같다 (test_ingest_db).
    """
    import re

    actual = db.execute(
        """
        SELECT pg_get_expr(d.adbin, d.adrelid) AS e
        FROM pg_attrdef d JOIN pg_attribute a
          ON a.attrelid = d.adrelid AND a.attnum = d.adnum
        WHERE d.adrelid = 'kb_events'::regclass AND a.attname = 'tsv'
        """
    ).fetchone()["e"]

    # **이름 순서만 보던 동안 구분자 ` ' ' ` 가 빠진 생성식도 초록이었다** (감사 F073) — 그러면 필드 경계의
    # 낱말이 붙어 한 렉심이 된다. 상수로 같은 꼴의 열을 임시 표에 만들고, Postgres 가 정규화한 식을 글자 그대로 맞춘다.
    # 열 타입은 실제 표에서 가져온다 — 손으로 적으면 스키마가 바뀔 때 캐스트가 끼어 "상수가 다르다" 로 오해된다.
    # 연결이 검사마다 새것이라 지울 것도 없다 — 한정하지 않은 DROP 은 같은 이름의 영구 표를 지울 수 있었다.
    db.execute(
        "CREATE TEMP TABLE _tsv_probe AS SELECT title, summary, root_cause, resolution FROM kb_events WITH NO DATA"
    )
    db.execute(
        f"ALTER TABLE pg_temp._tsv_probe ADD COLUMN tsv tsvector GENERATED ALWAYS AS "
        f"(to_tsvector('{service.TS_CONFIG}', {service.EVENT_TSV_INPUT_SQL})) STORED"
    )
    expected = db.execute(
        """
        SELECT pg_get_expr(d.adbin, d.adrelid) AS e
        FROM pg_attrdef d JOIN pg_attribute a
          ON a.attrelid = d.adrelid AND a.attnum = d.adnum
        WHERE d.adrelid = 'pg_temp._tsv_probe'::regclass AND a.attname = 'tsv'
        """
    ).fetchone()["e"]
    assert actual == expected

    fields = lambda s: re.findall(r"coalesce\(\s*(\w+)", s, re.IGNORECASE)  # noqa: E731
    assert fields(actual) == ["title", "summary", "root_cause", "resolution"]


@needs_db
def test_the_query_side_uses_the_same_dictionary(clean, db, monkeypatch):
    """**짝의 반대쪽이다.** 위 검사는 DDL 의 구성만 못 박는다.

    질의 쪽이 다른 사전을 쓰면 색인과 질의가 갈라지는데, **한국어는 어느 사전에서나
    같은 렉심이라** 네 필드 검사가 전부 초록인 채로 지나간다 (D34 §2, Grok 지적).

    `inspect.getsource` 로 보지 않는다. 이 저장소의 선례가 그것을 기각했다 —
    기전은 소스 텍스트가 아니라 **Postgres 에 가는 질의문**이고, 소스로 보면
    상수를 변수로 이어 붙이거나 본문이 위임으로 바뀌는 순간 놓친다.
    위 검사가 들인 감시가 렌더된 SQL 을 그대로 준다.
    """
    _add_event(db, "사전낱말", "요약")
    seen = _captured_sql(monkeypatch, lambda: events({"query": "사전낱말"}))

    assert seen, "질의를 하나도 잡지 못했다 — 캡처가 비면 이 검사는 공허하다"
    # D96 ⑥ — 연산자 없는 질의의 렉심은 `to_tsvector` 가 낸다. 그것도 질의 쪽 사전이다.
    configs = {c for sql in seen for c in re.findall(r"to_ts(?:query|vector)\(\s*'([^']+)'", sql)}
    assert configs, f"질의문에 tsquery 구성이 없다: {seen}"
    assert configs == {service.TS_CONFIG}, f"질의 쪽이 다른 사전을 썼다: {configs}"


# --- HTTP 얼굴 --------------------------------------------------------------


def _client():
    from fastapi.testclient import TestClient

    from sillok import api
    from sillok.config import Config

    return TestClient(
        api.create_app(
            Config(
                database_url=DSN,
                host="127.0.0.1",
                port=8080,
                workspace=".",
                bearer_token="",
            )
        ),
        base_url="http://127.0.0.1:8080",  # D67: 토큰 없는 앱은 루프백 Host 만 받는다
        raise_server_exceptions=False,
    )


def test_http_search_docs_returns_the_envelope(indexed):
    res = _client().post("/v1/search/docs", json={"project": PROJECT, "query": "검색"})
    assert res.status_code == 200
    body = res.json()
    assert body["ok"] is True
    assert body["data"]["results"]
    assert set(body["data"]["results"][0]) == {
        "path", "heading_path", "excerpt", "commit_sha", "status", "score",
    }


def test_http_search_docs_rejects_a_missing_query(clean):
    res = _client().post("/v1/search/docs", json={"project": PROJECT})
    assert res.status_code == 422
    assert res.json()["error"]["code"] == "VALIDATION"


def test_http_search_events_returns_the_envelope(clean, db):
    _add_event(db, "HTTP 이벤트", "요약")
    res = _client().post("/v1/search/events", json={"project": PROJECT, "query": "이벤트"})
    assert res.status_code == 200
    body = res.json()
    assert set(body["data"]["results"][0]) == {
        "id", "title", "summary", "kind", "result", "module", "occurred_at", "superseded_by", "score",
    }


def test_http_empty_result_is_two_hundred_with_an_empty_array(indexed):
    """빈 결과는 오류가 아니다 (D21). 모델이 채울 문장을 API 가 넣지 않는다."""
    res = _client().post("/v1/search/docs", json={"project": PROJECT, "query": "없는낱말zzz"})
    assert res.status_code == 200
    assert res.json() == {"ok": True, "data": {"results": []}}


RECORDS_FIRST = "docs/a"  # 경로 순서로는 언제나 기록이 먼저 오게 둔다 — 순위가 아니라 타이브레이크로 초록이 되지 않게


def _same_words(tmp_path, *paths, text="배포 확인 절차\n", front=None):
    for path in paths:
        target = tmp_path / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text((front or {}).get(path, FM) + "# 글\n\n" + text, encoding="utf-8", newline="\n")
    gitrepo.ingest(DSN, PROJECT, tmp_path)


@pytest.mark.parametrize("folder", sorted(search.RECORD_FOLDERS))
def test_a_current_document_comes_before_a_record_with_the_same_words(clean, tmp_path, folder):
    """D111. 지난 일을 적은 폴더의 글은 같은 낱말을 맞혀도 지금의 문서 뒤다. 폴더 이름은 대소문자를 가리지 않는다."""
    record = f"{RECORDS_FIRST}/{folder.capitalize()}/x.md"
    _same_words(tmp_path, record, "docs/z.md")
    assert [r["path"] for r in docs({"query": "배포 확인 절차"})] == ["docs/z.md", record]


@pytest.mark.parametrize("status", sorted(search.RETIRED_STATUSES))
def test_a_retired_document_comes_after_the_current_one(clean, tmp_path, status):
    """D111. 물러났다고 스스로 적은 문서도 같다."""
    _same_words(tmp_path, "docs/a.md", "docs/z.md", front={"docs/a.md": FM.replace("current", status)})
    assert [r["path"] for r in docs({"query": "배포 확인 절차"})] == ["docs/z.md", "docs/a.md"]


def test_a_record_that_covers_more_still_wins(clean, tmp_path):
    """D111. 낮추는 것이지 숨기는 것이 아니다 — 질의를 훨씬 많이 맞힌 기록은 그대로 먼저다."""
    (tmp_path / "docs/reports").mkdir(parents=True)
    (tmp_path / "docs/reports/a.md").write_text(FM + "# 글\n\n배포 확인 절차\n", encoding="utf-8", newline="\n")
    _same_words(tmp_path, "docs/z.md", text="배포 확인\n")
    assert [r["path"] for r in docs({"query": "배포 확인 절차"})] == ["docs/reports/a.md", "docs/z.md"]


@pytest.mark.parametrize("words, first", [(12, "docs/z.md"), (9, "docs/reports/a.md")])
def test_the_weight_of_a_record_is_a_tenth_less(clean, tmp_path, words, first):
    """D111. 지금의 문서는 낱말 하나가 모자란다. 맞힌 무게의 비가 열두 낱말이면 0.91, 아홉이면 0.88 이라 0.9 의 두 쪽에 선다."""
    terms = [f"w{chr(97 + n)}x" for n in range(words)]
    (tmp_path / "docs/reports").mkdir(parents=True)
    (tmp_path / "docs/reports/a.md").write_text(FM + "# 글\n\n" + " ".join(terms) + "\n", encoding="utf-8", newline="\n")
    _same_words(tmp_path, "docs/z.md", text=" ".join(terms[:-1]) + "\n")
    assert [r["path"] for r in docs({"query": " ".join(terms)})][0] == first


def test_many_records_do_not_push_the_current_document_out_of_the_pool(clean, tmp_path, db):
    """D111. 후보 60행을 고르는 정렬도 같은 무게로 한다 — 아니면 기록 예순이 지금의 문서를 순위에 들기 전에 밀어낸다."""
    # 기록 쪽이 낱말을 더 자주 적어 `ts_rank` 로도 앞선다 — 무게를 빼먹은 정렬이 우연히 맞지 않게.
    sections = "\n".join(f"## 절 {n}\n\n" + "배포 확인 절차 " * 5 + "\n" for n in range(search.CANDIDATE_POOL + 5))
    _same_words(tmp_path, "docs/reports/a.md", text=sections)
    _same_words(tmp_path, "docs/z.md", text="배포 확인 절차 " + "다른 말 " * 20 + "\n")
    row = db.execute(
        "SELECT count(*) AS n FROM kb_chunks c JOIN kb_documents d ON d.id = c.document_id WHERE d.project = %s AND d.path = 'docs/reports/a.md'",
        (PROJECT,),
    ).fetchone()
    assert row["n"] > search.CANDIDATE_POOL
    assert docs({"query": "배포 확인 절차"})[0]["path"] == "docs/z.md"


def test_a_record_does_not_leave_the_results(clean, tmp_path):
    """D111. 히트를 정하는 것은 D96 의 덮음 규칙 그대로다 — 겨우 덮은 기록도 낮춘 무게로 떨어지지 않는다."""
    _same_words(tmp_path, "docs/reports/a.md", text="배포\n")
    got = docs({"query": "배포 승인"})
    assert [r["path"] for r in got] == ["docs/reports/a.md"]


@pytest.mark.parametrize("path", ["docs/reports.md", "docs/myreports/a.md", "docs/reports-guide/a.md", "docs/specs/a.md", "docs/a history/a.md"])
def test_only_a_whole_folder_name_marks_a_record(clean, tmp_path, path):
    """D111. 파일 이름이나 이름의 일부는 기록의 표시가 아니다 — 같은 점수면 경로 순서다."""
    _same_words(tmp_path, path, "docs/z.md")
    assert [r["path"] for r in docs({"query": "배포 확인 절차"})] == [path, "docs/z.md"]
    assert len({r["score"] for r in docs({"query": "배포 확인 절차"})}) == 1


def test_sql_rank_keeps_ties_as_ties(indexed, tmp_path, db):
    """D33 §2. `rank()` 에 타이브레이크를 넣으면 `row_number()` 와 같아져

    **동점이 사라지고 알파벳 순서가 그대로 점수가 된다.** 그것이 이 결정이 막으려는 것이다.
    같은 텍스트를 가진 두 문서는 `ts_rank` 가 같으므로 `score` 도 같아야 한다.
    """
    # 이름은 그냥 두 개면 된다. **로케일을 가르는 것은 이 검사가 아니다** —
    # `COLLATE "C"` 는 출력 순서가 아니라 후보 풀을 고르는 자리에 살고,
    # 그 자리는 아래 `test_the_candidate_pool_boundary_uses_c_collation` 이 맡는다.
    for name in ("aaa", "zzz"):
        (tmp_path / "docs" / f"{name}.md").write_text(
            FM + "# 같음\n\n동점낱말 본문이 완전히 같다\n", encoding="utf-8", newline="\n")
    gitrepo.ingest(DSN, PROJECT, tmp_path)

    got = docs({"query": "동점낱말", "top_k": 12})
    assert {r["path"] for r in got} == {"docs/aaa.md", "docs/zzz.md"}
    assert got[0]["score"] == got[1]["score"], "타이브레이크가 점수로 샜다"
    # 순서는 여전히 총순서다 — 점수가 같아도 경로가 자른다.
    assert [r["path"] for r in got] == ["docs/aaa.md", "docs/zzz.md"]
