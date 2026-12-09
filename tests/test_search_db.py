"""6단계 검색의 DB 경로 (D33 · D34).

키가 없으므로 벡터 팔은 언제나 비어 있다 — 그것이 D2 가 정한 정상 상태다.
그 상태에서도 병합·상한·정렬·`excerpt` 는 전부 관측된다.
"""

from __future__ import annotations

import re

import psycopg
import pytest
from psycopg.rows import dict_row

from sillok import search, service

from dbcheck import DSN, needs_db, needs_walk
from test_service import vector_mechanism_in

PROJECT = "t_step6"
FM = "---\ntitle: T\ndoc_type: other\nstatus: current\nmodule: null\n---\n\n"

pytestmark = [needs_db, needs_walk]


@pytest.fixture
def db():
    with psycopg.connect(DSN, row_factory=dict_row) as conn:
        conn.autocommit = True
        yield conn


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
        path.write_text(text, encoding="utf-8")

    write("docs/alpha.md", FM + "# 알파\n\n검색 낱말 하나\n")
    write("docs/beta.md", FM + "# 베타\n\n검색 낱말 둘\n\n## 다른 절\n\n검색 낱말 셋\n")
    write("adr/gamma.md", FM + "# 감마\n\n관계없는 본문\n")
    service.ingest(DSN, PROJECT, str(tmp_path))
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


def test_a_key_without_vectors_still_returns_nothing(indexed, db, monkeypatch):
    """**D65 의 조건은 키가 아니라 문서 벡터다.**

    키만 있고 `embedding` 이 NULL 이면 벡터 팔이 `IS NOT NULL` 에 걸려 비므로
    필터 없는 0건이 그대로 난다. 문서가 `키가 있으면 0건이 안 난다` 로 적었던 자리이고,
    실제로 그 상태의 원장에 필터 없는 `hit_count=0` 행이 남아 있다.

    실제 키를 쓰지 않는다 — `_embed` 를 갈아끼워 질의 벡터만 만든다.
    """
    # 영벡터를 쓰지 않는다 — 코사인 거리가 `0/0` 이라 NaN 이고(실측), 그러면 이 검사가
    # `팔이 찬다` 가 아니라 `NaN 이 정렬된다` 를 잠근다. 거리가 정의되는 값을 쓴다.
    KNOWN = [0.5, -0.25, 0.125] + [0.0] * 1533
    monkeypatch.setattr(service, "_embed", lambda texts, api_key: [KNOWN])

    null_chunks = db.execute(
        "SELECT count(*) AS n FROM kb_chunks c JOIN kb_documents d ON d.id = c.document_id"
        " WHERE d.project = %s AND c.embedding IS NULL",
        (PROJECT,),
    ).fetchone()["n"]
    assert null_chunks > 0, "이 fixture 는 키 없이 색인한다"

    body = {"project": PROJECT, "query": "이런낱말은없다xyz"}
    assert service.search_docs(DSN, body, "sk-not-real")["results"] == []

    # **대조군.** 이것이 없으면 `언제나 빈 배열` 버그도 초록이다.
    db.execute(
        "UPDATE kb_chunks SET embedding = %s::vector WHERE id = ("
        "  SELECT c.id FROM kb_chunks c JOIN kb_documents d ON d.id = c.document_id"
        "  WHERE d.project = %s ORDER BY c.id LIMIT 1)",
        (str(KNOWN), PROJECT),
    )
    assert len(service.search_docs(DSN, body, "sk-not-real")["results"]) >= 1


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
        (docs_dir / f"z{i:03d}.md").write_text(body, encoding="utf-8")
    # 같은 낱말을 갖지만 `doc_type` 이 다르고, **이름이 홍수보다 뒤다.**
    # `adr/` 에 두면 경로가 `docs/` 보다 앞서 정렬돼 필터 없이도 늘 1위가 된다 —
    # 그러면 아래 대조군이 아무것도 증명하지 못한다 (실측으로 한 번 걸렸다).
    # `doc_type` 은 경로가 아니라 front matter 가 정한다 (D29).
    (docs_dir / "zzzz-target.md").write_text(
        "---\ntitle: T\ndoc_type: adr\nstatus: current\nmodule: null\n---\n\n# 대상\n\n필터낱말 본문\n",
        encoding="utf-8",
    )
    service.ingest(DSN, PROJECT, str(tmp_path))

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

    `plainto_tsquery` 는 `-` 를 부정으로 읽지 않는다 — 어디에도 없는 낱말이면 0건이다.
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
    (tmp_path / "docs" / "many.md").write_text(FM + "# 많음\n\n" + body + "\n", encoding="utf-8")
    service.ingest(DSN, PROJECT, str(tmp_path))

    got = docs({"query": "반복", "top_k": 8})
    assert len(got) == 2
    assert {r["path"] for r in got} == {"docs/many.md"}


def test_the_cap_does_not_refill(indexed, tmp_path):
    """여덟을 요청해 적게 오는 것이 정상이다 — 메우면 상한이 도는지 아무도 모른다."""
    body = "\n\n".join(f"## 절 {i}\n\n유일낱말 {i}" for i in range(6))
    (tmp_path / "docs" / "many.md").write_text(FM + "# 많음\n\n" + body + "\n", encoding="utf-8")
    service.ingest(DSN, PROJECT, str(tmp_path))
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
        (docs_dir / f"a{i:02d}.md").write_text(body, encoding="utf-8")
    (docs_dir / "_x.md").write_text(body, encoding="utf-8")
    service.ingest(DSN, PROJECT, str(tmp_path))

    got = docs({"query": "풀경계낱말", "top_k": 12})
    paths = [r["path"] for r in got]
    assert len(got) == 12
    # 전부 동점이므로 파이썬 정렬은 키 오름차순이고, `_` 는 `a` 보다 앞이다.
    assert paths[0] == "docs/_x.md", f"풀이 C 순서로 잘리지 않았다: {paths[:3]}"


def test_the_candidate_pool_is_sixty_per_arm_whatever_top_k(clean, tmp_path, db, monkeypatch):
    """D33 §2 — **후보 풀은 팔마다 60행이고 `top_k` 와 무관하다.** 두 팔이 다 차야 보인다.

    팔이 하나면 풀이 몇이든 앞 열둘이 같다 — 순위가 그대로 점수라서다. 두 팔이 모두 60행을 넘게
    차 있고, **각 팔의 60번째와 61번째 행이 다른 팔의 풀 안에** 서야 팔마다의 경계가 결과를 가른다.
    두 팔에 든 행은 `1/61 + 1/(60+r)` 로 한 팔에만 든 어느 행(`≤ 1/61`)보다 앞선다.

        행     키워드 팔  벡터 팔
        k057     58        60      ← 벡터 풀이 59 면 빠진다
        k058     59        61      ← 벡터 풀이 61 이면 들어와 셋째가 된다
        k059     60        58      ← 키워드 풀이 59 면 빠진다
        k060     61        59      ← 키워드 풀이 61 이면 들어와 둘째가 된다

    풀이 `top_k` 에 비례하면(`top_k × 5`) 12 에서는 둘이 들고 8 에서는 빠진다 —
    `top_k=8` 의 결과가 `top_k=12` 의 앞 여덟이 아니게 된다.

    **옛 구성은 두 팔에 같은 자리를 줬다** — 60번째와 61번째가 두 팔 모두 같은 행이라, 한 팔만
    풀이 61 이 되면 그 행이 한 팔에만 들어 `1/61` 동점 무리에 묻혔다. 리뷰가 한 팔짜리 주입
    넷(`+1`·`×2`, 팔마다)이 초록인 것을 실측으로 보였다 (2026-12-08). 그래서 자리를 엇갈려 놓는다.

    키워드 팔은 동점이라 풀의 경계를 경로가 정한다(`COLLATE "C"`). 벡터 팔은 거리가 정한다 —
    질의 벡터에서 각이 점점 벌어지게 놓는다. 키는 쓰지 않는다. `_embed` 를 갈아끼워 질의 벡터만
    만들고 청크 벡터는 직접 넣는다 (`test_a_key_without_vectors_still_returns_nothing` 과 같은 길).
    ADR D33 의 검사표가 이 행을 `없다` 로 적었던 자리다 (감사 F075).
    """
    # 상수를 읽지 않는다 — 읽으면 상수를 바꿔도 이 검사가 따라 움직여 아무것도 잠그지 않는다.
    pool = 60
    query_vector = [1.0] + [0.0] * 1535

    def angled(t: float) -> str:
        return str([1.0, t] + [0.0] * 1534)  # 질의와의 코사인 거리가 t 와 함께 커진다

    def k(i: int) -> str:
        return f"docs/k{i:03d}.md"

    def v(i: int) -> str:
        return f"docs/v{i:03d}.md"

    docs_dir = tmp_path / "docs"
    docs_dir.mkdir()
    keyword_body = FM + "# 키워드\n\n풀고정낱말 본문\n"
    vector_body = FM + "# 벡터\n\n벡터전용 본문\n"
    for i in range(pool + 10):  # k000..k069 — 키워드 팔 70행, 전부 동점
        (tmp_path / k(i)).write_text(keyword_body, encoding="utf-8")
    for i in range(pool + 9):  # v000..v068 — 낱말이 없다. 벡터 팔에만 든다
        (tmp_path / v(i)).write_text(vector_body, encoding="utf-8")
    service.ingest(DSN, PROJECT, str(tmp_path))

    # 벡터 팔의 순서: v000..v056 (57행) → k059 → k060 → k057 → k058 → v057..v068.
    near = pool - 3
    angles = {v(i): 0.1 * (i + 1) for i in range(near)}
    angles[k(pool - 1)] = 0.1 * near + 0.05  # 58번째
    angles[k(pool)] = 0.1 * near + 0.07  # 59번째
    angles[k(pool - 3)] = 0.1 * near + 0.09  # 60번째
    angles[k(pool - 2)] = 0.1 * near + 0.11  # 61번째
    angles.update({v(i): 0.1 * (i + 1) + 0.2 for i in range(near, pool + 9)})
    for path, t in angles.items():
        db.execute(
            "UPDATE kb_chunks SET embedding = %s::vector WHERE document_id ="
            " (SELECT id FROM kb_documents WHERE project = %s AND path = %s)",
            (angled(t), PROJECT, path),
        )

    # **전제를 먼저 본다.** 두 팔이 풀보다 많이 차 있지 않으면 아래 단언은 공허하다.
    counts = db.execute(
        """
        SELECT count(*) FILTER (WHERE c.embedding IS NOT NULL) AS embedded,
               count(*) FILTER (WHERE c.tsv @@ plainto_tsquery('simple', '풀고정낱말')) AS matched,
               count(*) AS chunks
        FROM kb_chunks c JOIN kb_documents d ON d.id = c.document_id
        WHERE d.project = %s
        """,
        (PROJECT,),
    ).fetchone()
    assert counts["chunks"] == 2 * pool + 19, "문서 하나가 청크 하나여야 순위를 셀 수 있다"
    assert counts["embedded"] == pool + 13 and counts["matched"] == pool + 10
    # 벡터 팔의 자리가 표대로인지 SQL 로 직접 본다 — 각도 계산이 틀리면 아래 단언이 엉뚱한 것을 잠근다.
    ranked = [
        r["path"]
        for r in db.execute(
            """
            SELECT d.path FROM kb_chunks c JOIN kb_documents d ON d.id = c.document_id
            WHERE d.project = %s AND c.embedding IS NOT NULL
            ORDER BY c.embedding <=> %s::vector, d.path COLLATE "C"
            """,
            (PROJECT, str(query_vector)),
        )
    ]
    assert ranked[near : near + 4] == [k(pool - 1), k(pool), k(pool - 3), k(pool - 2)], ranked[near - 1 : near + 5]

    monkeypatch.setattr(service, "_embed", lambda texts, api_key: [query_vector])

    def paths(top_k: int) -> list[str]:
        body = {"project": PROJECT, "query": "풀고정낱말", "top_k": top_k}
        return [r["path"] for r in service.search_docs(DSN, body, "sk-not-real")["results"]]

    full = paths(12)
    # 두 팔에 든 둘(k059·k057)이 앞이고, 한 팔의 61번째(k060·k058)는 없다. 나머지는 1/61 동점이라 키 순서다.
    assert full == [k(pool - 1), k(pool - 3)] + [k(i) for i in range(10)], full
    for top_k in range(1, 12):
        assert paths(top_k) == full[:top_k], f"top_k={top_k} 가 결과의 내용을 바꿨다"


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
        FM + "# 제목에만있는낱말\n\n본문에는 그 말이 없다\n", encoding="utf-8"
    )
    service.ingest(DSN, PROJECT, str(tmp_path))
    got = docs({"query": "제목에만있는낱말"})
    assert got
    assert "제목에만있는낱말" in got[0]["excerpt"]


def _picked(cur, query, project=PROJECT):
    """`_decorate` 에 넘길 것을 실제 병합 경로로 만든다. 손으로 dict 를 빚지 않는다."""
    where, params = service._doc_filters({"project": project}, project)
    keyword = service._keyword_arm(cur, where, params, query)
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
        FM + "# 긺\n\n" + ("길다 " * 900) + "긴낱말표식\n", encoding="utf-8"
    )
    service.ingest(DSN, PROJECT, str(tmp_path))

    with service.connect(DSN) as conn, conn.cursor() as cur:
        _, picked = _picked(cur, "길다")
        assert picked, "후보가 없으면 이 검사는 아무것도 보지 못한다"
        # 키워드 히트로 보지 않는다 → ts_headline 대신 본문 앞머리를 가져온다.
        rows = service._decorate(cur, picked, "길다", set())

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
        rows = service._decorate(cur, picked, "검색", {r.key for r in keyword})

    assert [r["path"] for r in rows] == [p["path"] for p in picked[1:]]
    assert [r["score"] for r in rows] == [p["score"] for p in picked[1:]]


def test_commit_sha_is_empty_and_status_comes_from_the_document(indexed):
    got = docs({"query": "검색"})
    # D30: v1 내내 빈 문자열이다. 필드는 계약이라 지우지 않는다.
    assert all(r["commit_sha"] == "" for r in got)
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
    이 검사가 그 상수를 살아 있게 만든다 — D31 이 EMBED_INPUT_SQL 에 한 것과 같다.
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
    configs = {c for sql in seen for c in re.findall(r"to_tsquery\(\s*'([^']+)'", sql)}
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
                openai_api_key="",
            )
        ),
        base_url="http://127.0.0.1:8080",  # D67: 토큰 없는 앱은 루프백 Host 만 받는다
        raise_server_exceptions=False,
    )


@pytest.mark.parametrize(
    ("method", "path", "kwargs"),
    [
        ("get", "/v1/status", {"params": {"project": PROJECT}}),
        ("get", "/v1/stats/events", {"params": {"project": PROJECT}}),
        ("post", "/v1/search/events", {"json": {"project": PROJECT, "query": "검색"}}),
    ],
)
def test_a_dead_key_leaves_status_and_event_routes_green(indexed, monkeypatch, method, path, kwargs):
    """런북의 `키가 죽어도 헬스체크는 초록이다` 를 DB 끝까지 잰다 (감사 F002).

    호스트 검사(`test_api.py`)는 지뢰선으로 **연결 앞**의 임베딩 호출만 잡는다 — DB 를 읽은 **뒤**에 부르게 바꿔도
    초록이었다 (2026-12-09 리뷰 주입). 여기는 키를 주고 임베딩을 터뜨린 채 라우트가 끝까지 200 인지 본다.
    """
    from fastapi.testclient import TestClient

    from sillok import api
    from sillok.config import Config

    def boom(texts, api_key):  # noqa: ARG001 - 서명만 같으면 된다
        raise RuntimeError("embedder down")

    monkeypatch.setattr(service, "_embed", boom)
    client = TestClient(
        api.create_app(
            Config(
                database_url=DSN,
                host="127.0.0.1",
                port=8080,
                workspace=".",
                bearer_token="",
                openai_api_key="sk-dead",
            )
        ),
        base_url="http://127.0.0.1:8080",
        raise_server_exceptions=False,
    )
    r = getattr(client, method)(path, **kwargs)
    assert r.status_code == 200, r.text
    assert r.json()["ok"] is True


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
        "id", "title", "summary", "kind", "result", "module", "occurred_at", "score",
    }


def test_http_empty_result_is_two_hundred_with_an_empty_array(indexed):
    """빈 결과는 오류가 아니다 (D21). 모델이 채울 문장을 API 가 넣지 않는다."""
    res = _client().post("/v1/search/docs", json={"project": PROJECT, "query": "없는낱말zzz"})
    assert res.status_code == 200
    assert res.json() == {"ok": True, "data": {"results": []}}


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
            FM + "# 같음\n\n동점낱말 본문이 완전히 같다\n", encoding="utf-8"
        )
    service.ingest(DSN, PROJECT, str(tmp_path))

    got = docs({"query": "동점낱말", "top_k": 12})
    assert {r["path"] for r in got} == {"docs/aaa.md", "docs/zzz.md"}
    assert got[0]["score"] == got[1]["score"], "타이브레이크가 점수로 샜다"
    # 순서는 여전히 총순서다 — 점수가 같아도 경로가 자른다.
    assert [r["path"] for r in got] == ["docs/aaa.md", "docs/zzz.md"]
