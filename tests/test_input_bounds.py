"""입력 경계 (D68). **DB 가 필요 없다.**

2026-09-26 감사가 잰 구멍들이다 — 클라이언트 값이 `INTERNAL 500` 이 되거나, 천장 없는 필드가
모델이 읽는 응답을 통째로 부풀렸다. D25·D58 이 이미 이름 붙인 부류를 **나머지 자리까지** 닫는다.

**DSN 이 죽어 있는 것이 HTTP 검사의 판정 장치다** (test_unstorable_input 과 같다).
검증이 거절하면 `VALIDATION` 422 이고, 거절하지 못하면 연결까지 내려가 `INTERNAL` 500 이 된다.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient

from sillok import api, service
from sillok.config import Config

DEAD_DSN = "postgresql://sillok:x@127.0.0.1:1/sillok"
BODY_REJECTED = {
    "ok": False,
    "error": {"code": "VALIDATION", "message": f"body larger than {api.BODY_MAX} bytes"},
}


def _config(**overrides) -> Config:
    base = dict(
        database_url=DEAD_DSN,
        host="127.0.0.1",
        port=8080,
        workspace=".",
        bearer_token="",
        openai_api_key="",
    )
    base.update(overrides)
    return Config(**base)


@pytest.fixture
def client():
    # D67: 토큰 없는 앱은 루프백 Host 만 받는다.
    with TestClient(
        api.create_app(_config()), base_url="http://127.0.0.1:8080", raise_server_exceptions=False
    ) as c:
        yield c


def _event(**over) -> dict:
    body = {
        "project": "t_bounds",
        "kind": "success",
        "title": "제목",
        "summary": "요약",
        "occurred_at": "2026-01-01T00:00:00+00:00",
        "result": "success",
    }
    body.update(over)
    return body


def _rejected(**over) -> str:
    with pytest.raises(service.ValidationFailed) as exc:
        service.build_event(_event(**over))
    return str(exc.value)


# --- 타입이 틀린 enum 이 500 이 되지 않는다 ------------------------------------


@pytest.mark.parametrize("field", ["kind", "result"])
@pytest.mark.parametrize("bad", [["success"], {"a": 1}])
def test_unhashable_enum_values_are_validation(field, bad):
    """`not in` 이 집합에 대해 TypeError 를 냈다 — 리스트·딕트는 해시되지 않는다."""
    assert _rejected(**{field: bad}).startswith(f"{field} must be one of")


@pytest.mark.parametrize("field", ["kind", "result"])
def test_unhashable_enum_over_http_is_422_not_500(client, field):
    r = client.post("/v1/events", json=_event(**{field: ["success"]}))
    assert r.status_code == 422
    assert r.json()["error"]["message"].startswith(f"{field} must be one of")


# --- payload 의 NaN·Infinity ---------------------------------------------------


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_non_finite_payload_numbers_are_validation(value):
    """`json.dumps` 기본값은 NaN 을 내보내고 Postgres `jsonb` 가 그것을 거절했다 → 500."""
    assert _rejected(payload={"x": [1, {"y": value}]}) == "payload must not contain NaN or Infinity"


@pytest.mark.parametrize("literal", ["NaN", "Infinity", "-Infinity", "1e999"])
def test_non_finite_payload_over_http_is_422_not_500(client, literal):
    """파이썬 `json` 은 이 넷을 받아들인다(`1e999` 는 inf 가 된다). 전선 위의 모양 그대로 보낸다."""
    raw = (
        '{"project":"t_bounds","kind":"success","title":"t","summary":"s",'
        '"occurred_at":"2026-01-01T00:00:00Z","result":"success","payload":{"x":' + literal + "}}"
    )
    r = client.post("/v1/events", content=raw, headers={"Content-Type": "application/json"})
    assert r.status_code == 422, r.text
    assert r.json()["error"]["message"] == "payload must not contain NaN or Infinity"


# --- 천장 (D58 확장) ------------------------------------------------------------


@pytest.mark.parametrize(
    ("field", "cap"),
    [
        ("root_cause", service.SUMMARY_MAX),
        ("resolution", service.SUMMARY_MAX),
        ("module", service.TITLE_MAX),
        ("created_by", service.TITLE_MAX),
        ("related_doc_path", service.TITLE_MAX),
    ],
)
def test_optional_text_fields_have_a_ceiling(field, cap):
    """`get_event` 는 행을 통째로 돌려준다 (D39). 감사에서 한 번에 120,383자가 나왔다."""
    assert _rejected(**{field: "a" * (cap + 1)}) == f"{field} longer than {cap}"
    event = service.build_event(_event(**{field: "a" * cap}))
    assert getattr(event, field) == "a" * cap


def test_a_long_module_over_http_is_422_not_500(client):
    """btree 인덱스 행 한도(약 2.7KB)를 넘는 module 이 500 이었다."""
    r = client.post("/v1/events", json=_event(module="m" * 3000))
    assert r.status_code == 422
    assert r.json()["error"]["message"] == f"module longer than {service.TITLE_MAX}"


# --- project 의 공백 --------------------------------------------------------------


@pytest.mark.parametrize(
    "inner", ["\u3000", "\u00a0", "\x0b", "\x0c", "\u2028", "\u0085", "\x1c", "\u2003"]
)
def test_project_rejects_every_unicode_whitespace_inside(inner):
    """앞뒤는 `strip()` 이 유니코드 공백을 다 벗기는데 가운데는 넷만 봤다 — 겉보기에 같은 다른 project."""
    with pytest.raises(service.ValidationFailed) as exc:
        service.normalize_project("t" + inner + "x")
    assert str(exc.value) == "project must not contain whitespace, slash or NUL"


# --- project 의 제어문자 (D75) -------------------------------------------------------

_CONTROLS = [chr(c) for c in [*range(0x20), *range(0x7F, 0xA0)]]  # 유니코드 일반 범주 Cc 전부
_D25_CONTROLS = [ch for ch in _CONTROLS if ch.isspace() or ch == "\x00"]


@pytest.mark.parametrize("inner", [ch for ch in _CONTROLS if ch not in _D25_CONTROLS])
def test_project_rejects_every_other_control_character(inner):
    """공백이 아닌 제어문자는 D68 ⑥ 을 지나 저장됐다 — 보이지 않거나 터미널을 움직이는 라벨 (감사 F052)."""
    for project in ("t" + inner + "x", inner + "t", "t" + inner):
        with pytest.raises(service.ValidationFailed) as exc:
            service.normalize_project(project)
        assert str(exc.value) == "project must not contain control characters"


@pytest.mark.parametrize("inner", _D25_CONTROLS)
def test_whitespace_and_nul_controls_keep_their_older_message(inner):
    """D75 는 문구를 넓히지 않는다 — 공백(D68 ⑥)과 NUL(D25)은 먼저 걸리고 문구가 그대로다."""
    with pytest.raises(service.ValidationFailed) as exc:
        service.normalize_project("t" + inner + "x")
    assert str(exc.value) == "project must not contain whitespace, slash or NUL"


@pytest.mark.parametrize("inner", ["\u200b", "\u00ad", "\u200d", "\ue000"])
def test_project_still_accepts_format_and_private_use_characters(inner):
    """D75 는 Cc 만이다. 폭 없는 문자(Cf)는 D68 이 남긴 그대로 받는다 — 넓히면 다른 결정이다."""
    assert service.normalize_project("t" + inner + "x") == "t" + inner + "x"


def test_a_control_character_project_is_422_on_every_http_route_that_takes_project(client):
    """`normalize_project` 한 자리라서 라우트마다 같아야 한다 — 고치기 전에는 DB 까지 가서 500 이었다.
    MCP 도구 여덟은 `tests/test_mcp.py` 가 같은 것을 잰다."""
    bad = "t\x1bx"
    responses = [
        client.post("/v1/events", json=_event(project=bad)),
        client.get("/v1/stats/events", params={"project": bad}),
        client.get("/v1/status", params={"project": bad}),
        client.post("/v1/search/events", json={"project": bad, "query": "q"}),
        client.post("/v1/search/docs", json={"project": bad, "query": "q"}),
        client.get("/v1/files", params={"project": bad, "path": "docs/plan.md"}),
        client.post("/v1/docs/proposals", json={"project": bad, "path": "docs/plan.md", "body": "x"}),
        client.post("/v1/ingest", json={"project": bad}),
        client.get("/v1/events/1", params={"project": bad}),
    ]
    for r in responses:
        assert (r.status_code, r.json()["error"]["message"]) == (
            422,
            "project must not contain control characters",
        ), r.request.url


# --- 공백뿐인 필수 텍스트 ---------------------------------------------------------


@pytest.mark.parametrize("field", ["title", "summary"])
@pytest.mark.parametrize("blank", ["   ", "\u3000", "\t\n"])
def test_blank_title_or_summary_counts_as_missing(field, blank):
    assert _rejected(**{field: blank}) == f"missing required field: {field}"


def test_required_text_is_stored_as_sent():
    """벗겨서 판정하지만 **벗겨서 저장하지 않는다** — D25 의 정규화는 project 만이다."""
    event = service.build_event(_event(title="  제목  ", summary=" 요약 "))
    assert (event.title, event.summary) == ("  제목  ", " 요약 ")


# --- 질의 길이 -----------------------------------------------------------------------


def test_search_docs_rejects_a_long_query_before_embedding(monkeypatch):
    """임베딩 호출 전이다 — 긴 질의가 제공자로 가거나 원장에 남지 않는다."""
    embedded = []
    monkeypatch.setattr(service, "_embed", lambda *a, **k: embedded.append(a) or [[0.0] * 1536])
    body = {"project": "t_bounds", "query": "가" * (service.QUERY_MAX + 1)}
    with pytest.raises(service.ValidationFailed) as exc:
        service.search_docs(DEAD_DSN, body, "sk-test", client="http")
    assert str(exc.value) == f"query longer than {service.QUERY_MAX}"
    assert embedded == []


def test_search_events_rejects_a_long_query_before_sql():
    body = {"project": "t_bounds", "query": "a " * service.QUERY_MAX}
    with pytest.raises(service.ValidationFailed) as exc:
        service.search_events(DEAD_DSN, body, client="http")
    assert str(exc.value) == f"query longer than {service.QUERY_MAX}"


def test_the_query_cap_counts_the_stripped_query():
    """공백만 늘린 질의는 길이가 아니라 **빈 질의**로 판정된다 — 두 도구의 기존 규칙 그대로다.

    search_docs 는 빈 질의를 거절하고(D33 §6), search_events 는 술어 없이 필터로만 돈다(D34 §3).
    """
    blank = " " * (service.QUERY_MAX * 3)
    with pytest.raises(service.ValidationFailed) as exc:
        service.search_docs(DEAD_DSN, {"project": "t_bounds", "query": blank}, "", client="http")
    assert "longer" not in str(exc.value)
    with pytest.raises(psycopg.OperationalError) as exc:  # 죽은 DSN 까지 내려간다 — 길이로 거절되지 않았다
        service.search_events(DEAD_DSN, {"project": "t_bounds", "query": blank}, client="http")
    assert not isinstance(exc.value, service.ValidationFailed)


@pytest.mark.parametrize("tool", ["search_docs", "search_events"])
def test_padding_does_not_count_toward_the_query_cap(tool):
    """앞뒤 공백으로 부풀린 짧은 질의는 통과한다 — 원문 길이를 재는 구현과 가르는 검사다.

    공백**뿐인** 질의는 빈 질의 규칙이 먼저 걸러 이 차이를 보지 못한다 (주입으로 확인).
    """
    body = {"project": "t_bounds", "query": "  a" + " " * (service.QUERY_MAX + 10)}
    call = (
        (lambda: service.search_docs(DEAD_DSN, body, "", client="http"))
        if tool == "search_docs"
        else (lambda: service.search_events(DEAD_DSN, body, client="http"))
    )
    with pytest.raises(psycopg.OperationalError) as exc:  # 검증을 지나 죽은 DSN 에서 멈춘다
        call()
    assert not isinstance(exc.value, service.ValidationFailed), exc.value


def test_a_query_at_the_cap_is_accepted():
    body = {"project": "t_bounds", "query": "a" * service.QUERY_MAX}
    with pytest.raises(psycopg.OperationalError) as exc:  # 검증을 지나 죽은 DSN 에서 멈춘다
        service.search_events(DEAD_DSN, body, client="http")
    assert not isinstance(exc.value, service.ValidationFailed)


# --- 요청 본문 상한 --------------------------------------------------------------------


def _big(n: int) -> bytes:
    return b"x" * n


@pytest.mark.parametrize("path", ["/v1/events", "/v1/search/events", "/v1/docs/proposals", "/mcp"])
def test_an_oversized_body_is_refused_before_it_is_read(client, monkeypatch, path):
    """`/mcp` 도 같은 문턱이다 — 한쪽만 평문 413 이면 D67 이 닫은 갈라짐이 되살아난다."""
    called = []
    monkeypatch.setattr(service, "save_event", lambda *a, **k: called.append(a))
    r = client.post(
        path,
        content=_big(api.BODY_MAX + 1),
        headers={"Content-Type": "application/json", "Accept": "application/json, text/event-stream"},
    )
    assert r.status_code == 422
    assert r.json() == BODY_REJECTED
    assert called == []


def test_a_chunked_body_is_counted_not_trusted(client):
    """`Content-Length` 가 없는 청크 전송도 센다 — 헤더만 믿으면 이 길로 무제한이 된다."""

    def chunks():
        for _ in range(5):
            yield _big(api.BODY_MAX // 4)

    r = client.post("/v1/events", content=chunks(), headers={"Content-Type": "application/json"})
    assert r.status_code == 422
    assert r.json() == BODY_REJECTED


def test_a_body_at_the_limit_reaches_the_app(client):
    """문턱은 `>` 다 — SDK 의 `/mcp` 한도와 같은 비교라 두 얼굴이 같은 바이트에서 갈린다."""
    r = client.post(
        "/v1/events", content=_big(api.BODY_MAX), headers={"Content-Type": "application/json"}
    )
    assert r.status_code == 422
    assert r.json()["error"]["message"] != BODY_REJECTED["error"]["message"]  # JSON 파싱에서 걸렸다


def test_an_ordinary_request_is_untouched(client):
    """상한이 본문을 다시 흘려보내는지 — 삼키면 평범한 요청이 빈 본문이 된다."""
    r = client.post("/v1/events", json=_event(kind="typo"))
    assert r.json()["error"]["message"].startswith("kind must be one of")


# --- ASGI 수준 — TestClient 는 청크를 한 메시지로 합쳐 버려 누적 계수를 못 잰다 (D68 리뷰) --------------

CHUNK = 64 * 1024


def _run_asgi(app, messages, headers=()):
    """`app` 에 요청 하나를 흘리고 (보낸 응답 메시지들, receive 호출 수, 안쪽이 본 것) 을 돌려준다."""
    import asyncio

    queue = list(messages)
    calls = {"n": 0}
    sent = []

    async def receive():
        calls["n"] += 1
        return queue.pop(0) if queue else {"type": "http.disconnect"}

    async def send(message):
        sent.append(message)

    scope = {
        "type": "http", "method": "POST", "path": "/v1/events", "raw_path": b"/v1/events",
        "query_string": b"", "headers": list(headers), "http_version": "1.1", "scheme": "http",
        "server": ("127.0.0.1", 8080), "client": ("127.0.0.1", 1),
    }
    asyncio.run(app(scope, receive, send))
    return sent, calls["n"]


def _inner():
    seen = {"called": False, "body": None, "more": None}

    async def app(scope, receive, send):
        seen["called"] = True
        message = await receive()
        seen["body"], seen["more"] = message["body"], message["more_body"]
        await send({"type": "http.response.start", "status": 204, "headers": []})
        await send({"type": "http.response.body", "body": b""})

    return app, seen


def _chunks(total: int) -> list[dict]:
    n = -(-total // CHUNK)
    return [
        {"type": "http.request", "body": b"x" * min(CHUNK, total - i * CHUNK), "more_body": i < n - 1}
        for i in range(n)
    ]


def test_bodylimit_counts_across_messages_and_stops_reading():
    """여러 메시지에 걸친 합을 센다. 메시지마다 재거나 끝까지 읽은 뒤 재면 여기서 붉어진다."""
    inner, seen = _inner()
    sent, reads = _run_asgi(api.BodyLimit(inner), _chunks(api.BODY_MAX + 5 * CHUNK))
    assert sent[0]["status"] == 422
    assert not seen["called"]
    assert reads <= -(-api.BODY_MAX // CHUNK) + 1  # 문턱을 넘는 순간 멈춘다


def test_bodylimit_refuses_a_declared_oversize_without_reading():
    """`Content-Length` 선검사 — Expect: 100-continue 클라이언트가 4 MiB 를 올리지 않게 한다."""
    inner, seen = _inner()
    headers = [(b"content-length", str(api.BODY_MAX + 1).encode())]
    sent, reads = _run_asgi(api.BodyLimit(inner), _chunks(api.BODY_MAX + 1), headers)
    assert sent[0]["status"] == 422
    assert reads == 0
    assert not seen["called"]


def test_bodylimit_replays_a_multi_message_body_whole():
    inner, seen = _inner()
    sent, _ = _run_asgi(api.BodyLimit(inner), _chunks(3 * CHUNK + 7))
    assert sent[0]["status"] == 204
    assert seen["body"] == b"x" * (3 * CHUNK + 7)
    assert seen["more"] is False


def test_bodylimit_does_not_turn_a_disconnect_into_a_complete_body():
    """본문 도중 끊기면 앞부분이 우연히 유효한 JSON 이어도 요청으로 처리하지 않는다."""
    inner, seen = _inner()
    messages = [{"type": "http.request", "body": b'{"a":1}', "more_body": True}, {"type": "http.disconnect"}]
    sent, _ = _run_asgi(api.BodyLimit(inner), messages)
    assert sent == []
    assert not seen["called"]


def test_the_body_limit_comes_before_the_bearer_gate():
    """토큰 모드에서도 같은 문턱이 먼저다 — 인증 없는 큰 본문은 401 이 아니라 422 (D68)."""
    with TestClient(
        api.create_app(_config(bearer_token="secret-token")),
        base_url="http://sillok.example.com",
        raise_server_exceptions=False,
    ) as c:
        for headers in ({}, {"Authorization": "Bearer secret-token"}):
            for path in ("/v1/events", "/mcp"):
                r = c.post(path, content=_big(api.BODY_MAX + 1),
                           headers={"Content-Type": "application/json", **headers})
                assert r.json() == BODY_REJECTED, (path, headers, r.status_code)


def test_mcp_at_exactly_the_limit_is_not_the_sdk_413(client):
    """SDK 가 비교를 바꾸거나 수를 줄여도 `/mcp` 가 평문 413 으로 갈리지 않는지 경계에서 본다."""
    r = client.post(
        "/mcp",
        content=_big(api.BODY_MAX),
        headers={"Content-Type": "application/json", "Accept": "application/json, text/event-stream"},
    )
    assert r.status_code != 413, r.text


# --- 경계의 나머지 — 주입해도 초록이던 자리 (D68 리뷰) ----------------------------------------


@pytest.mark.parametrize("field", ["title", "summary"])
@pytest.mark.parametrize("bad", [5, ["x"], {"a": 1}])
def test_non_string_title_or_summary_is_validation_not_500(client, field, bad):
    """`_is_missing` 이 `.strip()` 앞에서 타입을 본다. 그 가드가 빠지면 여기서 500 이다."""
    assert _rejected(**{field: bad}) == "title and summary must be strings"
    r = client.post("/v1/events", json=_event(**{field: bad}))
    assert r.status_code == 422


@pytest.mark.parametrize("field", ["project", "kind", "title", "summary", "occurred_at", "result"])
def test_an_empty_string_is_missing_for_every_required_field(field):
    assert _rejected(**{field: ""}) == f"missing required field: {field}"


@pytest.mark.parametrize(
    ("field", "message"),
    [
        ("project", "project required"),
        ("kind", "kind must be one of"),
        ("result", "result must be one of"),
        ("occurred_at", "occurred_at is not ISO-8601"),
    ],
)
def test_blank_only_is_missing_for_title_and_summary_only(field, message):
    """⑦ 은 두 필드뿐이다. 모든 필수 필드로 넓히면 이 넷의 문구가 바뀐다."""
    assert _rejected(**{field: "   "}).startswith(message)


_LONGEST = "x" * service.TITLE_MAX


@pytest.mark.parametrize(
    ("raw", "message"),
    [
        # 실을 수 있는 값은 그대로 싣는다 — 200자까지.
        (_LONGEST, f"occurred_at is not ISO-8601: {_LONGEST!r}"),
        ("2026-08-31T09:00:00", "occurred_at needs a UTC offset (Z or ±HH:MM): '2026-08-31T09:00:00'"),
        (
            "0001-01-01T00:00:00+23:59",
            "occurred_at is outside the representable range once shifted to UTC: '0001-01-01T00:00:00+23:59'",
        ),
        # 실을 수 없는 값은 자르지 않고 문구만 낸다 (D69 의 키 이름 규칙 — D68 의 2026-12-18 주석).
        (_LONGEST + "x", "occurred_at is not ISO-8601"),
        ("x\x00", "occurred_at is not ISO-8601"),
        ("x\ud800", "occurred_at is not ISO-8601"),
    ],
)
def test_a_timestamp_message_quotes_the_value_only_when_it_is_nameable(raw, message):
    assert _rejected(occurred_at=raw) == message


@pytest.mark.parametrize(
    ("raw", "message"),
    [
        ("2026-08-31T09:00:00", "since needs a UTC offset (Z or ±HH:MM): '2026-08-31T09:00:00'"),
        (_LONGEST + "x", "since is not ISO-8601"),
    ],
)
def test_every_timestamp_field_follows_the_same_quoting_rule(raw, message):
    """같은 함수를 지나는 다른 필드도 같은 규칙이다 — 한 자리만 되돌리면 여기가 붉다."""
    with pytest.raises(service.ValidationFailed) as exc:
        service.parse_timestamp(raw, "since")
    assert str(exc.value) == message


def test_a_foreign_workspace_is_quoted_only_when_nameable(tmp_path):
    """ingest 의 `workspace` 도 같은 규칙이다 (2026-12-18 #137 리뷰 — 32,000자 경로에 32,079자 문구였다)."""
    short, long = str(tmp_path / "x"), str(tmp_path / ("x" * service.TITLE_MAX))
    with pytest.raises(service.ValidationFailed) as exc:
        service.resolve_workspace(short, str(tmp_path))
    assert str(exc.value) == f"workspace must be the configured SILLOK_WORKSPACE (D37): {short!r} is a different tree"
    with pytest.raises(service.ValidationFailed) as exc:
        service.resolve_workspace(long, str(tmp_path))
    assert str(exc.value) == "workspace must be the configured SILLOK_WORKSPACE (D37): a different tree"


FOREIGN = "workspace must be the configured SILLOK_WORKSPACE (D37): a different tree"


def test_a_workspace_too_long_to_resolve_is_refused_not_a_server_error(tmp_path):
    """2026-12-18 실측 — Windows 호스트에서 4만 자 `workspace` 는 `Path.resolve()` 가 `ValueError` 를 던져 INTERNAL 500 이었다.

    300자·5,000자는 같은 호스트에서 VALIDATION 이었다. 풀 수 없는 경로는 설정된 나무일 수 없다 — D37 의 거절이다.
    Linux 에서 이 입력이 던지는지는 플랫폼이 정한다; 아래 주입 검사가 플랫폼과 상관없이 갈래를 잠근다.
    """
    with pytest.raises(service.ValidationFailed) as exc:
        service.resolve_workspace("a" * 40_000, str(tmp_path))
    assert str(exc.value) == FOREIGN


def test_a_workspace_on_a_link_loop_is_refused_not_a_server_error(tmp_path):
    """2026-12-18 #144 리뷰 실측 — 순환 junction 을 가리키는 workspace 는 `RuntimeError`(Symlink loop)로 500 이었다.

    Windows 는 관리자 권한 없이 만들 수 있는 junction 으로, 그 밖은 symlink 로 순환을 만든다 — CI(ubuntu)에서도 문다.
    """
    ja, jb = tmp_path / "ja", tmp_path / "jb"
    if sys.platform == "win32":
        import _winapi

        jb.mkdir()
        _winapi.CreateJunction(str(jb), str(ja))
        jb.rmdir()
        _winapi.CreateJunction(str(ja), str(jb))
    else:
        os.symlink(jb, ja)
        os.symlink(ja, jb)
    with pytest.raises(RuntimeError):
        Path(ja).resolve()  # 대조 — 이 입력이 실제로 순환을 만든다
    with pytest.raises(service.ValidationFailed) as exc:
        service.resolve_workspace(str(ja), str(tmp_path))
    assert str(exc.value).endswith("is a different tree")


@pytest.mark.parametrize(
    "error",
    [
        ValueError("stat: path too long for Windows"),
        RuntimeError("Symlink loop from 'x'"),
        RecursionError("maximum recursion depth exceeded"),
        OSError(36, "File name too long"),
    ],
)
def test_an_unresolvable_requested_workspace_is_a_validation_failure(error, tmp_path, monkeypatch):
    """요청 쪽 경로를 푸는 데 실패하면 D37 의 거절이다. 문구는 값을 싣는 규칙(D69)을 그대로 따른다."""
    configured = str(tmp_path)
    real = service._real

    def _resolve(path):
        if path != configured:
            raise error
        return real(path)

    monkeypatch.setattr(service, "_real", _resolve)
    with pytest.raises(service.ValidationFailed) as exc:
        service.resolve_workspace("elsewhere", configured)
    assert str(exc.value) == "workspace must be the configured SILLOK_WORKSPACE (D37): 'elsewhere' is a different tree"
    with pytest.raises(service.ValidationFailed) as exc:
        service.resolve_workspace("x" * (service.TITLE_MAX + 1), configured)
    assert str(exc.value) == FOREIGN


def test_an_unresolvable_configured_workspace_stays_a_server_error(tmp_path, monkeypatch):
    """대조군 — 설정된 나무를 못 푸는 것은 클라이언트가 고칠 수 없다. VALIDATION 으로 접지 않는다."""
    configured = str(tmp_path)
    real = service._real

    def _resolve(path):
        if path == configured:
            raise ValueError("configured tree is broken")
        return real(path)

    monkeypatch.setattr(service, "_real", _resolve)
    with pytest.raises(ValueError):
        service.resolve_workspace("elsewhere", configured)
    # 요청이 설정과 같은 글자일 때도 — 요청 쪽 실패를 먼저 보면 여기가 D37 거절로 접혔다 (#144 Grok 리뷰).
    with pytest.raises(ValueError):
        service.resolve_workspace(configured, configured)


def test_a_huge_timestamp_does_not_come_back_in_the_response(client):
    """2026-12-18 감사 — 백만 자 `occurred_at` 에 422 응답이 약 1MB 였다. 문구만 나가야 한다."""
    r = client.post("/v1/events", json=_event(occurred_at="x" * 1_000_000))
    assert r.status_code == 422
    assert r.json() == {"ok": False, "error": {"code": "VALIDATION", "message": "occurred_at is not ISO-8601"}}


@pytest.mark.parametrize("field", ["kind", "result"])
@pytest.mark.parametrize("bad", [1, True, 1.5])
def test_hashable_non_string_enums_keep_the_same_message(field, bad):
    assert _rejected(**{field: bad}).startswith(f"{field} must be one of")


def test_the_numbers_the_documents_state():
    """ADR D68 · service-and-mcp · SKILL 이 적은 수다. 코드만 바꾸면 여기서 붉어진다 — 문서를 같이 고친다."""
    assert (service.TITLE_MAX, service.SUMMARY_MAX, service.QUERY_MAX) == (200, 2000, 2000)
    assert api.BODY_MAX == 4194304
    assert service._OPTIONAL_TEXT_MAX == {
        "root_cause": 2000, "resolution": 2000,
        "module": 200, "created_by": 200, "related_doc_path": 200,
    }
