"""4단계 Service 함수 검증 (D23·D24·D25).

검증 규칙은 명세에 답이 있는 순수 로직이라 여기부터 쓴다 (AGENTS 테스트 방식).
DB 가 필요한 검사는 아래 `needs_db` 묶음에 있다.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone

import psycopg
import pytest

from sillok import service

from dbcheck import DSN, needs_db

VALID = {
    "project": "t_step4",
    "kind": "failure",
    "title": "배포 후 커넥션 풀 고갈",
    "summary": "요약",
    "occurred_at": "2026-08-31T09:00:00Z",
    "result": "failure",
}


def body(**overrides):
    return {**VALID, **overrides}


# --- D25 검증 (DB 불필요) --------------------------------------------------


@pytest.mark.parametrize("field", service.REQUIRED_FIELDS)
def test_missing_required_field_is_rejected(field):
    """D10: 관대하게 채우지 않는다."""
    payload = body()
    del payload[field]
    with pytest.raises(service.ValidationFailed, match=field):
        service.build_event(payload)


@pytest.mark.parametrize("field", service.REQUIRED_FIELDS)
def test_empty_required_field_is_rejected(field):
    with pytest.raises(service.ValidationFailed, match=field):
        service.build_event(body(**{field: ""}))


@pytest.mark.parametrize(
    "raw",
    [
        "2026-08-31T09:00:00",  # 오프셋 없음
        "2026-08-31",  # 날짜만
        "31/08/2026",  # ISO 아님
        12345,  # 문자열 아님
    ],
)
def test_timestamp_without_offset_is_rejected(raw):
    """드라이버가 접속 TimeZone 으로 해석하게 두면 Compose 에서 우연히 UTC 가 된다."""
    with pytest.raises(service.ValidationFailed):
        service.build_event(body(occurred_at=raw))


@pytest.mark.parametrize("raw", ["2026-08-31T09:00:00Z", "2026-08-31T18:00:00+09:00"])
def test_timestamp_with_offset_is_accepted(raw):
    event = service.build_event(body(occurred_at=raw))
    assert event.occurred_at.tzinfo is timezone.utc


def test_resolved_before_occurred_is_rejected():
    with pytest.raises(service.ValidationFailed, match="resolved_at"):
        service.build_event(body(resolved_at="2026-08-31T08:00:00Z"))


def test_resolved_equal_to_occurred_is_allowed():
    event = service.build_event(body(resolved_at=VALID["occurred_at"]))
    assert event.resolved_at == event.occurred_at


@pytest.mark.parametrize(
    "project",
    ["", "   ", "a" * 65, "with space", "with/slash", "with\\backslash", "with\x00nul"],
)
def test_bad_project_is_rejected(project):
    with pytest.raises(service.ValidationFailed, match="project"):
        service.normalize_project(project)


def test_project_is_stripped_but_not_casefolded():
    """D25: 슬러그 알파벳을 발명하지 않는다. Sillok 과 sillok 은 다른 프로젝트다."""
    assert service.normalize_project("  Sillok  ") == "Sillok"


def test_title_and_summary_caps():
    with pytest.raises(service.ValidationFailed, match="title"):
        service.build_event(body(title="a" * (service.TITLE_MAX + 1)))
    with pytest.raises(service.ValidationFailed, match="summary"):
        service.build_event(body(summary="a" * (service.SUMMARY_MAX + 1)))


@pytest.mark.parametrize(
    ("field", "bad"),
    [("kind", "typo"), ("result", "typo"), ("severity", "typo"), ("source", "typo")],
)
def test_enum_values_are_checked_in_the_service(field, bad):
    """DDL 에 CHECK 를 두지 않는다 (D25) — 그래서 여기서 걸려야 한다."""
    with pytest.raises(service.ValidationFailed, match=field):
        service.build_event(body(**{field: bad}))


def test_source_defaults_to_agent():
    assert service.build_event(body()).source == "agent"


# --- DB 필요 ---------------------------------------------------------------


@pytest.fixture
def db():
    """단언·정리용 연결.

    **격리 장치가 아니다.** `save_event` 는 자기 연결에서 커밋하므로 여기서 롤백해도
    그 행은 남는다. 실제 정리는 아래 `clean_project` 의 커밋된 DELETE 다.
    """
    with psycopg.connect(DSN) as conn:
        try:
            yield conn
        finally:
            conn.rollback()


def _wipe(db, project):
    # kb_documents 는 청크를 ON DELETE CASCADE 로 끌고 간다.
    for table in ("kb_query_logs", "kb_events", "kb_ingest_runs", "kb_documents"):
        db.execute(f"DELETE FROM {table} WHERE project = %s", (project,))
    db.commit()


@pytest.fixture
def clean_project(db):
    """이 파일이 쓰는 project 의 잔여 행을 지운 상태로 시작하고, 끝나면 지운다."""
    _wipe(db, "t_step4")
    yield "t_step4"
    _wipe(db, "t_step4")


@needs_db
def test_save_event_returns_id(clean_project):
    assert service.save_event(DSN, body())["id"] > 0


@needs_db
def test_save_event_is_not_idempotent(clean_project, db):
    """D24: 재시도는 행을 하나 더 넣는다. 이것이 받아들인 대가다."""
    first = service.save_event(DSN, body())
    second = service.save_event(DSN, body())
    assert first["id"] != second["id"]
    n = db.execute(
        "SELECT count(*) FROM kb_events WHERE project = %s", (clean_project,)
    ).fetchone()[0]
    assert n == 2


@needs_db
def test_stats_groups_repeat_causes_by_module(clean_project):
    """D23 의 핵심. module 없이 묶으면 auth 와 billing 이 한 줄로 합쳐진다."""
    for module in ("auth", "auth", "billing", "billing"):
        service.save_event(DSN, body(module=module, root_cause="pool exhausted"))

    stats = service.event_stats(DSN, clean_project)
    causes = {(c["module"], c["root_cause"]): c["count"] for c in stats["repeat_causes"]}
    assert causes == {("auth", "pool exhausted"): 2, ("billing", "pool exhausted"): 2}


@needs_db
def test_repeat_causes_order_is_total(clean_project):
    """D23: count 와 root_cause 가 같아도 순서가 흔들리면 LIMIT 이 자르는 대상이 달라진다.

    module 까지 정렬 키에 넣어야 순서가 완전해진다. NULL module 은 마지막이다.
    """
    # NULL 그룹을 가운데 넣는다. 마지막에 넣으면 NULLS LAST 가 삽입 순서와 구분되지 않아
    # 그 절반이 검사되지 않는다.
    for module in ("zeta", "zeta", None, None, "alpha", "alpha"):
        service.save_event(DSN, body(module=module, root_cause="pool exhausted"))

    causes = service.event_stats(DSN, clean_project)["repeat_causes"]
    assert [c["module"] for c in causes] == ["alpha", "zeta", None]


@needs_db
def test_event_stats_text_is_bounded_by_the_field_caps_and_the_row_limits(clean_project):
    """감사 F004 — 응답은 원장이 커져도 고정 상한 안에 있다 (`docs/service-and-mcp.md` 반환 크기).

    문자열 값은 `by_module` 의 키 `BY_MODULE_LIMIT` 개와 `repeat_causes` 의 `module`·`root_cause` `REPEAT_LIMIT` 쌍이
    전부다. 천장(D68)을 꽉 채운 반복을 한도보다 많이 넣고, 그 상한에 **넘지 않고 닿는지** 잰다 —
    한도를 어기면(자르지 않으면) 여기가 붉다. 천장 자체는 `tests/test_input_bounds.py` 가 잠근다.
    """
    n = max(service.BY_MODULE_LIMIT, service.REPEAT_LIMIT) + 2
    for i in range(n):
        module = f"{i:02d}" + "m" * (service.TITLE_MAX - 2)
        cause = f"{i:02d}" + "r" * (service.SUMMARY_MAX - 2)
        for _ in range(2):
            service.save_event(DSN, body(module=module, root_cause=cause))

    stats = service.event_stats(DSN, clean_project)
    texts = [
        *stats["by_module"],
        *(c["module"] for c in stats["repeat_causes"]),
        *(c["root_cause"] for c in stats["repeat_causes"]),
    ]
    bound = service.BY_MODULE_LIMIT * service.TITLE_MAX + service.REPEAT_LIMIT * (
        service.TITLE_MAX + service.SUMMARY_MAX
    )
    assert sum(map(len, texts)) == bound
    # 위 셋이 **전부**인지도 잠근다 — 반환에 글 필드를 하나 더해도(예: project 를 되돌려주기) 초록이었다
    # (2026-12-10 리뷰). `by_kind`·`by_result` 의 키는 닫힌 enum 이라 상한 밖이 아니다.
    assert set(stats) == {
        "total", "by_kind", "by_result", "by_module", "by_module_omitted", "repeat_causes", "avg_resolution_seconds",
    }
    assert all(set(c) == {"module", "root_cause", "count"} for c in stats["repeat_causes"])
    assert set(stats["by_kind"]) <= {"success", "failure", "incident", "decision"}
    assert set(stats["by_result"]) <= {"success", "failure", "partial", "unknown"}
    assert (service.BY_MODULE_LIMIT, service.REPEAT_LIMIT, service.TITLE_MAX, service.SUMMARY_MAX) == (12, 12, 200, 2000)


@needs_db
def test_event_stats_counts_every_bucket_from_one_snapshot(clean_project, monkeypatch):
    """2026-12-18 감사 — 다섯 문장이 각자 스냅숏이면 그 틈에 커밋된 행이 일부 칸에만 들어간다.

    첫 문장(`total`) 바로 뒤에 다른 연결이 행 둘을 커밋하게 끼운다. 끼운 행은 `module`·`root_cause` 까지 채워
    다섯 칸 모두에 들어갈 수 있게 한다. 문장마다 서버가 연 트랜잭션의 격리 수준·read_only·스냅숏을
    같은 연결의 다른 커서로 잰다 — 연결 속성만 보면 BEGIN 뒤에 바꾼 값도 맞아 보이고,
    한 문장만 다른 연결로 옮겨도 그 문장의 스냅숏이 달라 여기가 붉다.
    """
    for _ in range(2):
        service.save_event(DSN, body(module="auth", root_cause="pool exhausted"))
    original = psycopg.Cursor.execute
    seen: list[dict] = []
    busy = False

    def spy(self, query, *args, **kwargs):
        nonlocal busy
        result = original(self, query, *args, **kwargs)
        if busy:  # 끼우는 INSERT 가 다시 이 spy 를 지난다
            return result
        busy = True
        try:
            with self.connection.cursor() as probe:
                seen.append(
                    original(
                        probe,
                        "SELECT current_setting('transaction_isolation') AS iso,"
                        " current_setting('transaction_read_only') AS ro,"
                        " pg_current_snapshot()::text AS snap",
                    ).fetchone()
                )
            if len(seen) == 1:
                with psycopg.connect(DSN, autocommit=True) as other:
                    for _ in range(2):
                        other.execute(
                            "INSERT INTO kb_events (project, kind, title, summary, result, occurred_at,"
                            " module, root_cause) VALUES (%s, 'incident', 't', 's', 'partial', now(),"
                            " 'auth', 'pool exhausted')",
                            (clean_project,),
                        )
        finally:
            busy = False
        return result

    monkeypatch.setattr(psycopg.Cursor, "execute", spy)
    stats = service.event_stats(DSN, clean_project)
    monkeypatch.undo()

    assert len(seen) == 5  # 합계 · kind · result · module · repeat_causes
    assert {(s["iso"], s["ro"]) for s in seen} == {("repeatable read", "on")}
    assert len({s["snap"] for s in seen}) == 1
    assert stats["total"] == 2
    assert stats["by_kind"] == {"failure": 2}
    assert stats["by_result"] == {"failure": 2}
    assert stats["by_module"] == {"auth": 2}
    assert stats["repeat_causes"] == [{"module": "auth", "root_cause": "pool exhausted", "count": 2}]
    assert service.event_stats(DSN, clean_project)["total"] == 4  # 끼운 행은 정말 커밋됐다


@needs_db
def test_repeat_causes_needs_two(clean_project):
    """Skill 의 '2회 이상' 이 임계값이다."""
    service.save_event(DSN, body(module="auth", root_cause="once only"))
    assert service.event_stats(DSN, clean_project)["repeat_causes"] == []


@needs_db
def test_repeat_causes_skips_null_root_cause(clean_project):
    for _ in range(3):
        service.save_event(DSN, body(module="auth"))
    assert service.event_stats(DSN, clean_project)["repeat_causes"] == []


@needs_db
def test_by_module_omits_null_but_total_keeps_it(clean_project):
    """JSON 키는 null 일 수 없다. 그 행은 total 에 남는다 (D23)."""
    service.save_event(DSN, body(module="auth"))
    service.save_event(DSN, body())  # module 없음
    stats = service.event_stats(DSN, clean_project)
    assert stats["by_module"] == {"auth": 1}
    assert stats["total"] == 2
    assert sum(stats["by_module"].values()) < stats["total"]


@needs_db
def test_avg_resolution_is_null_when_nothing_resolved(clean_project):
    """전부 미해결이면 0 이 아니라 null 이다 — 0 이면 '즉시 해결' 로 읽힌다."""
    service.save_event(DSN, body())
    assert service.event_stats(DSN, clean_project)["avg_resolution_seconds"] is None


@needs_db
def test_avg_resolution_excludes_unresolved_rows(clean_project):
    service.save_event(DSN, body(resolved_at="2026-08-31T10:00:00Z"))  # 3600초
    service.save_event(DSN, body())  # 미해결 — 평균을 끌어내리면 안 된다
    assert service.event_stats(DSN, clean_project)["avg_resolution_seconds"] == 3600


@needs_db
def test_stats_filters_by_module_and_since(clean_project):
    service.save_event(DSN, body(module="auth", occurred_at="2026-01-01T00:00:00Z"))
    service.save_event(DSN, body(module="billing", occurred_at="2026-12-01T00:00:00Z"))

    assert service.event_stats(DSN, clean_project, module="auth")["total"] == 1
    since = datetime(2026, 6, 1, tzinfo=timezone.utc)
    assert service.event_stats(DSN, clean_project, since=since)["total"] == 1


# --- event_stats 는 벡터를 쓰지 않는다 (D23) -------------------------------
#
# CLAUDE.md `절대 금지` 와 AGENTS.md `통계는 SQL 집계` 가 같은 것을 말하고
# event_stats 의 docstring 도 그렇게 적는데, 그것을 무는 검사가 없었다.
#
# `inspect.getsource(event_stats)` 로 보지 않는다. 이 저장소의 선례는
# test_hnsw_is_absent_in_v1 의 `이름이 아니라 접근 방법(pg_am)으로 본다` 이고,
# 벡터 금지의 기전은 소스 텍스트가 아니라 **Postgres 에 가는 질의문**이다.
# 소스로 보면 셋을 놓친다: _event_filters 가 만드는 조각, 본문이
# `return _stats(...)` 로 바뀌는 순간, 그리고 연산자를 변수로 이어 붙이는 경우.

VECTOR_OPERATORS = ("<=>", "<->", "<#>", "::vector")


def vector_mechanism_in(sql: str) -> str | None:
    """질의문이 쓰는 벡터 기전을 돌려준다. 없으면 None.

    한글 `벡터` 는 찾지 않는다 — event_stats 의 docstring 이 그 말을 쓴다.
    """
    lowered = str(sql).lower()
    for operator in VECTOR_OPERATORS:
        if operator in lowered:
            return operator
    # `::vector` 만 보면 같은 캐스트의 다른 표기를 놓친다.
    if re.search(r"\bas\s+vector\b", lowered):
        return "cast as vector"
    if re.search(r"\bembedding\b", lowered):
        return "embedding"
    return None


def test_predicate_passes_the_shape_event_stats_actually_sends():
    assert (
        vector_mechanism_in(
            "SELECT count(*) AS total, ROUND(EXTRACT(EPOCH FROM"
            " AVG(resolved_at - occurred_at))) FROM kb_events WHERE project = %(project)s"
        )
        is None
    )
    assert vector_mechanism_in("SELECT kind, count(*) FROM kb_events GROUP BY kind") is None


@pytest.mark.parametrize(
    ("sql", "expected"),
    [
        ("SELECT id FROM kb_events ORDER BY embedding <=> %(q)s", "<=>"),
        ("SELECT id FROM kb_chunks ORDER BY embedding <-> %(q)s", "<->"),
        ("SELECT id FROM kb_chunks ORDER BY embedding <#> %(q)s", "<#>"),
        ("SELECT %(q)s::vector", "::vector"),
        ("SELECT CAST(%(q)s AS vector)", "cast as vector"),
        ("SELECT embedding FROM kb_events", "embedding"),
        ("select EMBEDDING from kb_events", "embedding"),
        # 점은 낱말 경계다. 한정 이름도 잡혀야 한다.
        ("SELECT kb_chunks.embedding FROM kb_chunks", "embedding"),
    ],
)
def test_predicate_catches_vector_mechanisms(sql, expected):
    """주입: 이 술어가 무는지 여기서 본다. 없으면 아래 캡처 검사가 공허해진다."""
    assert vector_mechanism_in(sql) == expected


def test_predicate_does_not_fire_on_a_similar_word():
    """`embedding` 은 낱말 경계로 본다. 아니면 컬럼 이름 하나가 못 지나간다."""
    assert vector_mechanism_in("SELECT embeddings_disabled FROM t") is None


@needs_db
def test_event_stats_never_sends_a_vector_query(clean_project, monkeypatch):
    """event_stats 가 실제로 execute 에 넘긴 질의문을 전부 모아 본다.

    감싸는 곳은 psycopg 의 Connection·Cursor 두 클래스다. 로컬 커서만 감싸면
    도우미가 connect() 를 새로 여는 순간 새어 나간다.
    """
    seen: list[str] = []

    # Connection 에는 executemany 가 없다. 클래스마다 있는 것만 감싼다 —
    # 없는 이름을 감싸려 들면 AttributeError 로 죽고, 있는데 빠뜨리면 조용히 샌다.
    # ClientCursor·ServerCursor 는 오늘 event_stats 가 타지 않는다. 그래도 감싼다 —
    # `conn.cursor(name=...)` 하나면 ServerCursor 로 새고, 그때 이 검사는 **초록으로** 샌다.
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

    service.save_event(DSN, body(module="auth"))
    since = datetime(2026, 1, 1, tzinfo=timezone.utc)
    seen.clear()  # save_event 의 질의는 이 검사의 대상이 아니다
    service.event_stats(DSN, clean_project, module="auth", since=since)

    assert seen, "질의를 하나도 잡지 못했다 — 캡처가 비면 이 검사는 공허하다"
    offenders = {sql: found for sql in seen if (found := vector_mechanism_in(sql))}
    assert offenders == {}, f"event_stats 가 벡터 기전을 썼다: {offenders}"


@needs_db
def test_status_counts_and_nulls(clean_project):
    """성공한 run 이 없으면 빈 값이 정상이지 스텁이 아니다.

    `zero_hit_queries` 는 9단계가 붙어 이제 자란다 — 이 검사는 아무 질의도 하지 않은
    project 를 보므로 그래도 0 이다.
    """
    service.save_event(DSN, body())
    status = service.kb_status(DSN, clean_project)
    assert status["events"] == 1
    assert status["documents"] == 0
    assert status["chunks"] == 0
    assert status["last_ingest_at"] is None
    assert status["zero_hit_queries"] == 0
    # D31. 청크가 없으면 0 이다. 이 값이 chunks 와 같아지는 것이 "키 없이 색인했다" 는 신호다.
    assert status["chunks_without_embedding"] == 0


@needs_db
def test_status_keys_are_the_whole_contract(clean_project):
    """service-and-mcp.md 의 상태 응답이 이 키들이다. 늘거나 줄면 사본이 낡는다."""
    assert set(service.kb_status(DSN, clean_project)) == {
        "documents",
        "chunks",
        "events",
        "last_ingest_at",
        "zero_hit_queries",
        "zero_hit_window_days",  # D83
        "chunks_without_embedding",
    }


def _add_run(db, project, status):
    """kb_status 는 자기 연결로 읽는다. 커밋하지 않으면 보이지 않는다."""
    db.execute(
        "INSERT INTO kb_ingest_runs (project, finished_at, status) VALUES (%s, now(), %s)",
        (project, status),
    )
    db.commit()


@needs_db
def test_status_ignores_failed_ingest_runs(db, clean_project):
    """D32. 실패한 run 을 세면 실패가 마지막 색인으로 보고된다."""
    _add_run(db, clean_project, "failed")
    assert service.kb_status(DSN, clean_project)["last_ingest_at"] is None
    # partial 은 텍스트 색인이 끝까지 간 run 이다. 세지 않으면 그것도 거짓말이 된다.
    _add_run(db, clean_project, "partial")
    assert service.kb_status(DSN, clean_project)["last_ingest_at"] is not None


@needs_db
def test_status_counts_chunks_without_embedding(db, clean_project):
    """D31. 빈 project 의 0 은 SQL 을 증명하지 못한다 — 틀린 FROM 도 0 을 준다."""
    doc = db.execute(
        "INSERT INTO kb_documents (project, path, content_hash)"
        " VALUES (%s, %s, %s) RETURNING id",
        (clean_project, "docs/x.md", "h"),
    ).fetchone()[0]  # db 픽스처는 dict_row 가 아니다
    db.execute(
        "INSERT INTO kb_chunks (document_id, chunk_idx, content) VALUES (%s, 0, %s), (%s, 1, %s)",
        (doc, "가", doc, "나"),
    )
    db.commit()

    status = service.kb_status(DSN, clean_project)
    assert status["chunks"] == 2
    assert status["chunks_without_embedding"] == 2

    db.execute(
        "UPDATE kb_chunks SET embedding = %s WHERE document_id = %s AND chunk_idx = 0",
        ("[" + ",".join(["0"] * 1536) + "]", doc),
    )
    db.commit()

    status = service.kb_status(DSN, clean_project)
    assert status["chunks"] == 2
    assert status["chunks_without_embedding"] == 1


@needs_db
def test_status_for_unknown_project_is_zeros_not_error():
    """404 대 빈 결과는 Q12(get_event)의 문제다. 여기서는 0 을 준다."""
    assert service.kb_status(DSN, "t_step4_never_used")["events"] == 0


# --- _clip 이 컬럼에 무엇을 남기는가 (D31 · D32) -------------------------------
#
# 이 묶음은 DB 가 필요 없다. 세정기는 순수 로직이고, 이 저장소는 세정기가
# 검사 없이 나가서 결함을 낸 적이 있다 (`redact_dsn` 의 libpq 대체 형식).
#
# **문자열 안에 `sk-` + 영숫자 16자 이상을 리터럴로 쓰지 않는다** — 게이트의
# 키 모양 검사(D56)가 `tests/` 도 본다. 아래 둘째 검사는 런타임에 이어 붙인다.

# 2026-09-16 실측에서 `kb_ingest_runs.error` 에 실제로 들어 있던 문자열이다.
# `*` 는 키 모양의 문자 집합 밖이라 이 리터럴은 게이트를 물지 않는다.
MEASURED_OPENAI_FAILURE = (
    "Error code: 401 - {'error': {'message': 'Incorrect API key provided: "
    "sk-proj-************************-use. You can find your API key at "
    "https://platform.openai.com/account/api-keys.', 'type': 'invalid_request_error', "
    "'code': 'invalid_api_key', 'param': None}, 'status': 401}"
)


def test_clip_drops_the_provider_response_body():
    """D31: `키·DSN·응답 본문을 싣지 않는다`. 실측한 그 문자열로 잠근다.

    장난감 예외(`RuntimeError("401 Unauthorized")`)로는 이 자리가 보이지 않았다 —
    본문도 키도 없는 입력이라 세정기가 할 일이 없었고 검사는 늘 초록이었다.
    """
    got = service._clip(MEASURED_OPENAI_FAILURE)

    # **남은 것까지 못 박는다.** 부재만 단언하면 앞머리에 쓰레기가 붙어도 통과한다 (Grok 지적).
    # 이 값은 복제 스택에서 고친 코드가 실제로 저장한 그것이다.
    # 꼬리의 ` -` 는 제공자가 쓴 구분자다. 떼지 않는다 — 떼면 구분자 규약을 발명하는 것이고,
    # 자른 자리가 보이는 편이 정직하다.
    assert got == "Error code: 401 -"
    assert "401" in got
    assert "{" not in got
    assert "Incorrect API key" not in got
    assert "invalid_api_key" not in got
    assert "platform.openai.com" not in got
    assert "sk-" not in got


def test_clip_redacts_a_key_shape_that_has_no_body_around_it():
    """본문 자르기만으로는 부족하다 — 중괄호 없이 키만 오는 예외가 있을 수 있다.

    리터럴로 쓰면 게이트가 이 파일을 비밀 보유로 문다. 런타임에 만든다.
    """
    key = "sk-" + "a" * 20
    got = service._clip(f"auth failed for {key} at the edge")

    assert key not in got
    assert "***" in got
    assert got.startswith("auth failed for ")


def test_clip_cuts_json_payloads_too_not_just_dict_reprs():
    """제공자가 JSON 으로 오면 `{"` 다. 둘 다 직렬화의 시작이다."""
    assert service._clip('Error code: 500 - {"error": {"message": "boom"}}') == "Error code: 500 -"


def test_clip_keeps_a_brace_that_is_not_a_payload():
    """**맨 `{` 로 끊으면 안 된다.** 중괄호가 든 도메인 요약이 통째로 날아간다.

    첫 판이 그랬다 — `doc_type "{invented}" is outside the taxonomy` 가
    `doc_type "` 만 남았다. 그 값이야말로 이 컬럼이 있는 이유다 (Grok 이 자기 설계에서 찾았다).
    front matter 는 YAML 파서를 타지 않아 값에 무엇이 오든 그대로 문구가 된다.
    """
    taxonomy = 'docs/bad.md: doc_type "{invented}" is outside the taxonomy'
    assert service._clip(taxonomy) == taxonomy

    braced_path = "UTF-8 로 읽을 수 없다: docs/{slug}.md"
    assert service._clip(braced_path) == braced_path


def test_clip_keeps_bracketed_errno_summaries():
    """`[` 로는 끊지 않는다 — `[Errno 111]` 은 직렬화가 아니라 실패 요약 그 자체다.

    끊으면 DB 연결 실패가 `connection failed: ` 만 남아 아무 말도 못 한다 (Grok 지적).
    """
    got = service._clip("connection failed: [Errno 111] Connection refused")
    assert got == "connection failed: [Errno 111] Connection refused"


def test_clip_still_redacts_a_dsn_in_the_summary():
    """D32 의 DSN 규칙을 되돌리지 않는다."""
    got = service._clip("could not connect to postgresql://sillok:hunter2@db:5432/sillok")
    assert "hunter2" not in got
    assert "***" in got


def test_clip_still_takes_the_first_line_and_the_cap():
    """D32 의 크기 규칙도 그대로다 — 자르기를 더하면서 잃기 쉬운 자리다."""
    assert service._clip("first line\nsecond line") == "first line"
    assert len(service._clip("x" * (service.ERROR_MAX + 200))) == service.ERROR_MAX


def test_clip_keeps_the_domain_summaries_untouched():
    """오늘 이 컬럼에 실제로 들어가는 문구들은 하나도 바뀌지 않아야 한다."""
    for summary in (
        "UTF-8 로 읽을 수 없다: docs/spec.md",
        "scan found no .md under the D9 paths",
        "interrupted",
    ):
        assert service._clip(summary) == summary


# --- run 의 error 는 비지 않는다 (D32 — 2026-09-26 감사 F072) ----------------------------------


@pytest.mark.parametrize(
    "exc",
    [TimeoutError(), RuntimeError(""), RuntimeError('{"error": {"message": "본문"}}'), OSError("\nsecond")],
)
def test_a_run_error_is_never_empty(exc):
    """`_clip` 이 빈 문자열을 내는 모양이다 — 메시지 없음, 직렬화로 시작, 첫 줄이 빔. 그때는 예외 클래스 이름이다."""
    text = service._run_error(exc)
    # 상수를 넣어도 통과하지 않게 값을 본다 — 클래스 이름이다 (리뷰 지적)
    assert text == type(exc).__name__
    assert "본문" not in text  # 세정은 그대로다 (D31)


def test_the_embedding_client_has_explicit_bounds(monkeypatch):
    """SDK 기본값(읽기 600초·재시도 2)이면 search_docs 요청 하나가 작업 스레드를 30분 넘게 잡았다 (감사 F013).
    값은 구현이다 (D31) — 여기서는 **기본값에 맡기지 않는다**는 것을 잠근다. 네트워크는 쓰지 않는다.

    **진짜 클라이언트를 만든다** — 생성자를 가짜로 바꾸면 인자의 타입이 런타임 이미지에 있는지를 못 본다.
    첫 판은 `httpx.Timeout` 을 넘겼고 가짜 생성자 검사는 통과했지만, httpx 는 dev 의존성이라 이미지에서는
    키가 있는 모든 임베딩이 ModuleNotFoundError 였다 (2026-09-27 리뷰). 그래서 httpx 를 막고 돈다.
    """
    import sys
    import types

    import openai

    monkeypatch.setitem(sys.modules, "httpx", None)
    built = []

    class Spy(openai.OpenAI):
        def __init__(self, **kwargs):
            super().__init__(**kwargs)
            built.append(self)
            self.embeddings = types.SimpleNamespace(
                create=lambda model, input: types.SimpleNamespace(
                    data=[types.SimpleNamespace(embedding=[0.0] * 3) for _ in input]
                )
            )

    monkeypatch.setattr(openai, "OpenAI", Spy)
    assert service._embed(["가"], "not-a-real-key") == [[0.0, 0.0, 0.0]]
    (client,) = built
    assert client.max_retries == service.EMBED_MAX_RETRIES == 0
    assert client.timeout.read == client.timeout.write == client.timeout.pool == service.EMBED_TIMEOUT_SECONDS == 10.0
    assert client.timeout.connect == service.EMBED_CONNECT_SECONDS == 3.0
