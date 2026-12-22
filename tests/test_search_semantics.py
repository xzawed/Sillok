"""검색·필터의 뜻과 모르는 키 (D69). **DB 가 필요 없다.**

2026-09-26 감사가 잰 것이다 — 두 얼굴 모두 모르는 키를 조용히 버렸다(`root_casue` 는 NULL 로 저장되고
`kindd` 는 필터 없는 검색이 됐다). 필터의 오타(`kind="error"`)는 200 빈 결과로 끝나
`zero_hit_queries` 를 부풀렸다. **DSN 이 죽어 있는 것이 판정 장치다** — 검증이 거절하면 422,
못 하면 연결까지 내려가 500 이다.
"""

from __future__ import annotations

import json

import psycopg
import pytest
from fastapi.testclient import TestClient

from sillok import api, service
from sillok.config import Config

DEAD_DSN = "postgresql://sillok:x@127.0.0.1:1/sillok"
MCP_HEADERS = {
    "Content-Type": "application/json",
    "Accept": "application/json, text/event-stream",
    "Host": "127.0.0.1:8080",
}


def _config(**overrides) -> Config:
    base = dict(
        database_url=DEAD_DSN, host="127.0.0.1", port=8080, workspace=".",
        bearer_token="",
    )
    base.update(overrides)
    return Config(**base)


@pytest.fixture
def client():
    with TestClient(
        api.create_app(_config()), base_url="http://127.0.0.1:8080", raise_server_exceptions=False
    ) as c:
        yield c


def _unknown(name: str) -> dict:
    return {"ok": False, "error": {"code": "VALIDATION", "message": f"unknown field: {name}"}}


EVENT = {
    "project": "t_semantics", "kind": "failure", "title": "t", "summary": "s",
    "occurred_at": "2026-01-01T00:00:00Z", "result": "failure",
}


# --- 문구 -------------------------------------------------------------------------------


def test_the_first_unknown_key_by_code_point_is_named():
    """순서가 정해진 입력이다 — 집합이면 정렬을 빼도 해시 시드에 따라 통과한다 (리뷰 지적)."""
    with pytest.raises(service.ValidationFailed) as exc:
        service.reject_unknown(["project", "zeta", "b", "Alpha"], {"project"})
    assert str(exc.value) == "unknown field: Alpha"  # 'A' < 'b' < 'z'


def test_a_name_at_exactly_the_cap_is_named():
    name = "k" * service.TITLE_MAX
    with pytest.raises(service.ValidationFailed) as exc:
        service.reject_unknown([name], {"project"})
    assert str(exc.value) == f"unknown field: {name}"


@pytest.mark.parametrize("name", ["", "k" * (service.TITLE_MAX + 1), "a\x00b", "a\ud800b"])
def test_a_key_that_cannot_be_named_gets_the_fixed_message(name):
    """이름을 잘라 싣지 않는다 — D68 이 긴 질의를 잘라 기록하는 안을 버린 그 이유다."""
    with pytest.raises(service.ValidationFailed) as exc:
        service.reject_unknown({name}, {"project"})
    assert str(exc.value) == "unknown field"


# --- HTTP 얼굴: 업무 라우트 아홉 ------------------------------------------------------------


@pytest.mark.parametrize(
    ("path", "body", "extra"),
    [
        ("/v1/events", EVENT, "root_casue"),
        ("/v1/search/docs", {"project": "t_semantics", "query": "q"}, "kindd"),
        ("/v1/search/events", {"project": "t_semantics"}, "kindd"),
        ("/v1/docs/proposals", {"project": "t_semantics", "path": "docs/a.md", "body": "x"}, "base_hsah"),
        ("/v1/ingest", {"project": "t_semantics"}, "workspce"),
        ("/v1/search/events", {"project": "t_semantics"}, "client"),  # D49 — 호출자가 얼굴을 위장한다
    ],
)
def test_an_unknown_body_key_is_refused_on_every_post(client, path, body, extra):
    r = client.post(path, json={**body, extra: "x"})
    assert r.status_code == 422
    assert r.json() == _unknown(extra)


@pytest.mark.parametrize(
    ("path", "extra"),
    [
        ("/v1/stats/events?project=t_semantics&modul=auth", "modul"),
        ("/v1/status?project=t_semantics&verbose=1", "verbose"),
        ("/v1/files?project=t_semantics&path=docs/a.md&ofset=4", "ofset"),
        ("/v1/events/1?project=t_semantics&projct=x", "projct"),
    ],
)
def test_an_unknown_query_key_is_refused_on_every_get(client, path, extra):
    """GET 은 FastAPI 가 선언 밖 질의 인자를 함수에 넣지 않는다 — `?modul=` 이 필터 없는 집계였다."""
    r = client.get(path)
    assert r.status_code == 422
    assert r.json() == _unknown(extra)


def test_a_typo_in_save_event_does_not_store_a_null():
    """되돌릴 수 없는 쪽이다 — 원장은 append-only 이고(D24) 수정 경로가 없다(D59)."""
    with pytest.raises(service.ValidationFailed) as exc:
        service.build_event({**EVENT, "root_casue": "pool"})
    assert str(exc.value) == "unknown field: root_casue"


# --- MCP 얼굴 — SDK 가 선언 밖 인자를 Service 전에 떨어뜨린다 -------------------------------


def _call(client, name, arguments):
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": arguments}}
    r = client.post("/mcp", json=body, headers=MCP_HEADERS)
    assert r.status_code == 200, r.text
    result = r.json()["result"]
    assert result.get("isError") is False, result  # D44 — 실패도 정상 결과다
    return json.loads(result["content"][0]["text"])


@pytest.mark.parametrize(
    ("tool", "arguments", "extra"),
    [
        ("save_event", {k: v for k, v in EVENT.items()}, "root_casue"),
        ("search_docs", {"project": "t_semantics", "query": "q"}, "kindd"),
        ("search_events", {"project": "t_semantics"}, "kindd"),
        ("get_event", {"project": "t_semantics", "event_id": 1}, "projct"),
        ("get_file", {"project": "t_semantics", "path": "docs/a.md"}, "ofset"),
        ("save_doc", {"project": "t_semantics", "path": "docs/a.md", "body": "x"}, "base_hsah"),
        ("event_stats", {"project": "t_semantics"}, "modul"),
        ("kb_status", {"project": "t_semantics"}, "verbose"),
    ],
)
def test_an_unknown_tool_argument_gets_the_same_envelope(client, tool, arguments, extra):
    """두 얼굴이 같은 인자에 같은 봉투를 낸다 (D46) — 여분 키도 그 인자다."""
    assert _call(client, tool, {**arguments, extra: "x"}) == _unknown(extra)


# --- 필터 enum --------------------------------------------------------------------------


def test_an_unknown_kind_filter_is_refused_not_logged_as_a_zero_hit():
    with pytest.raises(service.ValidationFailed) as exc:
        service.search_events(DEAD_DSN, {"project": "t_semantics", "kind": "error"}, client="http")
    assert str(exc.value).startswith("kind must be one of")


@pytest.mark.parametrize(("field", "bad"), [("doc_type", "bogus"), ("status", "live")])
def test_an_unknown_doc_filter_is_refused_before_sql(field, bad):
    """죽은 DSN 이 순서를 잰다 — 연결 실패가 아니라 VALIDATION 이면 DB 에 닿기 전에 거절했다."""
    with pytest.raises(service.ValidationFailed) as exc:
        service.search_docs(DEAD_DSN, {"project": "t_semantics", "query": "q", field: bad})
    assert str(exc.value).startswith(f"{field} must be one of")


@pytest.mark.parametrize("value", ["  failure  ", "   "])
def test_filters_are_stripped_before_the_enum_check(value):
    """벗긴 뒤에 본다 — `"  failure  "` 는 통과하고 공백뿐이면 필터가 아니다. 순서가 바뀌면 둘 다 거절된다."""
    with pytest.raises(psycopg.OperationalError):  # 검증을 지나 죽은 DSN 에서 멈춘다
        service.search_events(DEAD_DSN, {"project": "t_semantics", "kind": value}, client="http")


# --- 기간 -----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("since", "until"),
    [("2026-02-01T00:00:00Z", "2026-01-01T00:00:00Z"), ("2026-01-01T00:00:00Z", "2026-01-01T00:00:00Z")],
)
def test_a_period_that_holds_no_instant_is_refused(since, until):
    """`[t, t)` 는 순간이 하나도 없는 창이다 — 0건으로 원장에 남기지 않는다."""
    body = {"project": "t_semantics", "since": since, "until": until}
    with pytest.raises(service.ValidationFailed) as exc:
        service.search_events(DEAD_DSN, body, client="http")
    assert str(exc.value) == "since is not before until"


def test_a_real_period_passes():
    body = {"project": "t_semantics", "since": "2026-01-01T00:00:00Z", "until": "2026-01-01T00:00:01Z"}
    with pytest.raises(psycopg.OperationalError):
        service.search_events(DEAD_DSN, body, client="http")


# --- 리뷰가 찾은 문 — POST 의 질의 인자, GET 의 필수 인자 오타, 되풀이된 질의 인자 (D69) ---------------


@pytest.mark.parametrize(
    ("path", "body", "query"),
    [
        ("/v1/events", EVENT, "root_cause=pool"),
        ("/v1/search/events", {"project": "t_semantics"}, "kind=decision"),
        ("/v1/search/docs", {"project": "t_semantics", "query": "q"}, "doc_type=adr"),
        ("/v1/docs/proposals", {"project": "t_semantics", "path": "docs/a.md", "body": "x"}, "base_hash=sha256:x"),
        ("/v1/ingest", {"project": "t_semantics"}, "workspace=elsewhere"),
    ],
)
def test_a_post_refuses_any_query_argument(client, path, body, query):
    """POST 는 질의 인자를 받지 않는다. `?root_cause=` 가 원인 없이 저장되고 `?base_hash=` 가 CONFLICT 를 건너뛰었다."""
    r = client.post(f"{path}?{query}", json=body)
    assert r.status_code == 422
    assert r.json() == _unknown(query.split("=")[0])


@pytest.mark.parametrize(
    ("path", "tool", "arguments", "typo"),
    [
        ("/v1/status?projct=t_semantics", "kb_status", {"projct": "t_semantics"}, "projct"),
        ("/v1/stats/events?projct=t_semantics", "event_stats", {"projct": "t_semantics"}, "projct"),
        ("/v1/files?project=t_semantics&pth=docs/a.md", "get_file", {"project": "t_semantics", "pth": "docs/a.md"}, "pth"),
        ("/v1/events/1?projct=t_semantics", "get_event", {"event_id": 1, "projct": "t_semantics"}, "projct"),
    ],
)
def test_a_typo_in_a_required_get_argument_is_unknown_on_both_faces(client, path, tool, arguments, typo):
    """오타는 누락이 아니다 — 필수 인자를 서명에 두면 FastAPI 의 누락 판정이 먼저 돌아 MCP 와 갈렸다."""
    r = client.get(path)
    assert r.status_code == 422
    assert r.json() == _unknown(typo) == _call(client, tool, arguments)


@pytest.mark.parametrize(
    ("path", "tool", "arguments"),
    [
        ("/v1/status", "kb_status", {}),
        ("/v1/stats/events", "event_stats", {}),
        ("/v1/files?project=t_semantics", "get_file", {"project": "t_semantics"}),
        ("/v1/events/1", "get_event", {"event_id": 1}),
    ],
)
def test_a_missing_required_get_argument_reads_the_same_on_both_faces(client, path, tool, arguments):
    """필수 판정을 Service 가 한다 (D42) — 두 얼굴이 같은 문구다. 예전에는 `query.project: Field required` 였다."""
    r = client.get(path)
    assert r.status_code == 422
    assert r.json() == _call(client, tool, arguments)


@pytest.mark.parametrize(
    ("path", "name"),
    [
        ("/v1/stats/events?project=t_semantics&module=authx&module=", "module"),
        ("/v1/events/1?project=t_other&project=t_semantics", "project"),
        ("/v1/status?project=t_semantics&project=t_semantics", "project"),
    ],
)
def test_a_repeated_query_argument_is_refused(client, path, name):
    """FastAPI 는 마지막 값만 넘긴다 — `module=authx&module=` 이 필터 없는 집계였다."""
    r = client.get(path)
    assert r.status_code == 422
    assert r.json() == {"ok": False, "error": {"code": "VALIDATION", "message": f"duplicate field: {name}"}}


def test_a_typo_is_reported_before_the_missing_field_on_both_faces(client):
    """누락보다 먼저다 — `titel` 은 "제목을 비웠다" 가 아니라 "철자를 틀렸다" 이다."""
    body = {k: v for k, v in EVENT.items() if k != "title"} | {"titel": "t"}
    r = client.post("/v1/events", json=body)
    assert r.json() == _unknown("titel") == _call(client, "save_event", body)


def test_the_mcp_client_argument_is_unknown(client):
    """`client` 는 호출자가 자기를 밝히는 값이지 인자가 아니다 (D49) — MCP 에서도 위장할 수 없다."""
    assert _call(client, "search_events", {"project": "t_semantics", "client": "http"}) == _unknown("client")


def test_service_key_sets_match_the_tool_signatures(client):
    """키 목록이 두 벌이다(Service · 도구 서명). 이 검사가 둘을 묶는다 — `get_event` 만 경로 인자 `event_id` 가 더 있다."""
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}
    tools = client.post("/mcp", json=body, headers=MCP_HEADERS).json()["result"]["tools"]
    declared = {t["name"]: set(t["inputSchema"]["properties"]) for t in tools}
    assert declared == {
        "save_event": set(service.SAVE_EVENT_KEYS),
        "search_docs": set(service.SEARCH_DOCS_KEYS),
        "search_events": set(service.SEARCH_EVENTS_KEYS),
        "save_doc": set(service.SAVE_DOC_KEYS),
        "event_stats": set(service.EVENT_STATS_KEYS),
        "kb_status": set(service.KB_STATUS_KEYS),
        "get_file": set(service.GET_FILE_KEYS),
        "get_event": set(service.GET_EVENT_KEYS) | {"event_id"},
    }


# --- D76 파싱 실패만 VALIDATION 으로 접는다 -------------------------------------------------------


class _Cursor:
    """`fail(sql)` 이 참인 문장에서 `exc` 를 던진다. 나머지 문장은 빈 결과다."""

    def __init__(self, fail, exc):
        self.fail, self.exc, self.sql = fail, exc, []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, sql, params=None):
        self.sql.append(" ".join(sql.split()))
        if self.fail(self.sql[-1]):
            raise self.exc
        return self

    def fetchall(self):
        return []

    # 파싱 문장과 낱말 문장의 답이다. `q` 가 부정을 읽은 꼴이면 이벤트 질의가 D34 의 길로 간다 (D96 ⑥).
    row = {"q": "'낱말' & !'다른'", "l": ["낱말"]}

    def fetchone(self):
        return self.row


def _fake_db(monkeypatch, fail, exc):
    cur = _Cursor(fail, exc)

    class _Conn:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def cursor(self):
            return cur

    monkeypatch.setattr(service, "connect", lambda *a, **k: _Conn())
    return cur


def _parse_only(sql):
    return sql.startswith("SELECT websearch_to_tsquery(")


def test_a_parser_failure_is_validation(monkeypatch):
    """D76 — 질의만 파싱하는 문장은 사용자 표를 읽지 않는다. 거기서 난 내부 오류는 질의의 것으로 본다."""
    _fake_db(monkeypatch, _parse_only, psycopg.errors.InternalError_("tsquery stack too small"))
    with pytest.raises(service.ValidationFailed, match=r"^query could not be parsed$"):
        service.search_events(DEAD_DSN, {"project": "t_semantics", "query": "-" * 33})


def test_postgres_17s_limit_error_on_the_parse_step_is_validation(monkeypatch):
    """Postgres 17 은 같은 질의를 `54000 tsquery is too complex` 로 던진다 (D91 ⑤, 2026-12-22 실측).
    DB 검사는 16(evidence)과 17(native)에서 따로 도므로 그 갈래를 여기서도 맞춘다 — 필수 검사가 16 만 돌아도 운다."""
    _fake_db(monkeypatch, _parse_only, psycopg.errors.ProgramLimitExceeded("tsquery is too complex"))
    with pytest.raises(service.ValidationFailed, match=r"^query could not be parsed$"):
        service.search_events(DEAD_DSN, {"project": "t_semantics", "query": "-" * 33})


@pytest.mark.parametrize(
    ("query", "parsed"),
    [("낱말 -다른", "'낱말' & !'다른'"), ("낱말", "'낱말'")],
    ids=["websearch", "cover"],  # 본 질의는 두 길이다 (D96 ⑥)
)
def test_the_same_error_from_the_search_itself_stays_internal(monkeypatch, query, parsed):
    """접는 자리는 파싱 문장 하나다 — 표를 읽는 본 질의의 내부 오류까지 입력 탓으로 돌리지 않는다 (D76)."""
    cur = _fake_db(monkeypatch, lambda sql: "FROM kb_events" in sql, psycopg.errors.InternalError_("boom"))
    cur.row = {"q": parsed, "l": ["낱말"]}
    with pytest.raises(psycopg.errors.InternalError_):
        service.search_events(DEAD_DSN, {"project": "t_semantics", "query": query})
    assert any(_parse_only(s) for s in cur.sql), "본 질의 앞에 파싱 문장이 돌아야 한다"
    assert ("cand AS MATERIALIZED" in cur.sql[-1]) == (parsed == "'낱말'"), "전제: 두 꼴이 서로 다른 본 질의를 탄다"


# DB-API 의 `psycopg.InternalError` 는 SQLSTATE 스물을 덮는다 — 밑줄 없는 그 클래스로 넓히면 시간 초과와
# 데이터 손상까지 `VALIDATION` 이 된다 (2026-12-10 리뷰 실측). `XX000`(`InternalError_`)과 `54000`(`ProgramLimitExceeded`,
# D91 ⑤)만 접는다. 54 부류의 형제(`54001` 등)는 psycopg 에서 그 하위 클래스가 아니다 — 섞이지 않는지 여기서 맞춘다.
@pytest.mark.parametrize(
    "exc",
    [
        psycopg.OperationalError("server closed the connection"),
        psycopg.errors.TransactionTimeout("transaction timeout"),
        psycopg.errors.IdleInTransactionSessionTimeout("idle in transaction timeout"),
        psycopg.errors.DataCorrupted("data corrupted"),
        psycopg.errors.StatementTooComplex("statement too complex"),
        psycopg.errors.TooManyArguments("too many arguments"),
    ],
    ids=lambda e: type(e).__name__,
)
def test_other_errors_on_the_parse_step_are_not_validation(monkeypatch, exc):
    """파싱 문장에서도 접는 두 부류(`XX000` · `54000`)가 아닌 것 — 끊긴 연결·시간 초과·손상·54 부류의 형제 — 은 입력 오류가 아니다 (D76 · D91 ⑤)."""
    _fake_db(monkeypatch, _parse_only, exc)
    with pytest.raises(type(exc)):
        service.search_events(DEAD_DSN, {"project": "t_semantics", "query": "낱말 -다른"})


def test_a_filter_only_search_skips_the_parse_step(monkeypatch):
    """질의가 없으면 파싱할 것도 없다 — 문장이 하나 늘지 않는다."""
    cur = _fake_db(monkeypatch, lambda sql: False, None)
    service.search_events(DEAD_DSN, {"project": "t_semantics"})
    assert not any(_parse_only(s) for s in cur.sql)
