"""HTTP 어댑터 검증 — 무엇이 오든 공통 봉투로 답하는가 (D21) + 4단계 라우트.

핸들러 자체(검증 실패·없는 경로·예외)를 때리는 라우트는 테스트가 직접 붙인다.
앱에 스텁 라우트를 심으면 아직 안 만든 단계가 구현된 것처럼 보인다.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Callable

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel

from sillok import api, service
from sillok.config import Config


def _config(**overrides) -> Config:
    base = dict(
        database_url="postgresql://sillok:sillok@127.0.0.1:5432/sillok",
        host="127.0.0.1",
        port=8080,
        workspace=".",
        bearer_token="",
    )
    base.update(overrides)
    return Config(**base)


# plan.md §5 의 업무 라우트 아홉. 경로로 고른다 — 함수 이름을 바꿔도 검사가 따라온다.
BUSINESS_ROUTES = [
    "/v1/events",
    "/v1/stats/events",
    "/v1/status",
    "/v1/search/docs",
    "/v1/search/events",
    "/v1/ingest",
    "/v1/events/{event_id}",
    "/v1/files",
    "/v1/docs/proposals",
]


def test_business_routes_are_not_coroutines(monkeypatch):
    """업무 라우트는 `def` 여야 한다 — `async def` 면 모든 요청이 줄을 선다.

    본문이 동기 `service.*` 한 번이라 `await` 할 것이 없는데 `async def` 로 두면
    그 DB 왕복 동안 이벤트 루프가 잡힌다. 실측으로 동시 여덟 건이 이상적 병렬의
    여덟 배였다. `def` 면 Starlette 가 스레드풀에서 돌린다.

    **시간을 재지 않는다** — 느린 기계에서 거짓 실패가 난다. **술어도 옮기지 않는다** — 업무 라우트는 `APIRoute` 라
    FastAPI 가 자기 술어로 가르고, 그것은 `functools.wraps` 의 `__wrapped__` 까지 따라간다. 옮겨 쓴 Starlette 술어는
    그 꼴과 `partial(async __call__)` 을 틀리게 봤다 (2026-12-09 리뷰 실측). 대신 각 라우트가 부르는 Service 함수
    자리에서 이벤트 루프가 도는지 본다 — 스레드풀이면 `get_running_loop` 가 RuntimeError 다.
    """
    # ingest 는 라벨이 아닌 project 를 Service 앞에서 거절한다 (D89 ⑤) — 라벨을 맞춰 본문까지 닿게 한다.
    app = api.create_app(_config(project="t_dispatch"))
    paths = {r.path for r in app.routes if hasattr(r, "endpoint")}
    assert [p for p in BUSINESS_ROUTES if p not in paths] == []
    assert sorted(p for p, *_ in _DISPATCH) == sorted(BUSINESS_ROUTES)

    seen: dict[str, str] = {}

    # 대조군 — 루프 위에서 부르면 `loop` 다. 이것이 없으면 `_where` 가 늘 `thread` 여도 아래가 통과한다.
    control = FastAPI()

    @control.get("/c")
    async def _on_the_loop():
        seen["control"] = _where()
        return {}

    TestClient(control).get("/c")
    assert seen.pop("control") == "loop"

    for path, fn, _method, _kwargs in _DISPATCH:
        def probe(*_a, _path=path, **_k):
            seen[_path] = _where()
            return {}

        monkeypatch.setattr(service, fn, probe)
    client = TestClient(app, base_url="http://127.0.0.1:8080", raise_server_exceptions=False)
    for path, _fn, method, kwargs in _DISPATCH:
        kw = dict(kwargs)
        r = getattr(client, method)(kw.pop("url", path), **kw)
        assert r.status_code == 200, (path, r.text)
    assert seen == dict.fromkeys(BUSINESS_ROUTES, "thread")


def _where() -> str:
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return "thread"
    return "loop"


# 업무 라우트마다 — 그 라우트가 부르는 Service 함수, 메서드, 핸들러 본문까지 닿는 최소 요청.
_DISPATCH = [
    ("/v1/events", "save_event", "post", {"json": {}}),
    ("/v1/stats/events", "event_stats", "get", {"params": {"project": "t_dispatch"}}),
    ("/v1/status", "kb_status", "get", {"params": {"project": "t_dispatch"}}),
    ("/v1/search/docs", "search_docs", "post", {"json": {}}),
    ("/v1/search/events", "search_events", "post", {"json": {}}),
    ("/v1/ingest", "ingest", "post", {"json": {"project": "t_dispatch"}}),
    ("/v1/events/{event_id}", "get_event", "get", {"url": "/v1/events/1", "params": {"project": "t_dispatch"}}),
    ("/v1/files", "get_file", "get", {"params": {"project": "t_dispatch", "path": "docs/a.md"}}),
    ("/v1/docs/proposals", "save_doc", "post", {"json": {}}),
]


class _Body(BaseModel):
    result: str


# 4단계 검증 케이스의 바탕. 유효한 최소 이벤트다.
_EVENT = {
    "project": "t_api",
    "kind": "failure",
    "title": "제목",
    "summary": "요약",
    "occurred_at": "2026-08-31T09:00:00Z",
    "result": "failure",
}


def _client(**overrides) -> TestClient:
    """핸들러를 때릴 수 있는 임시 라우트를 붙인 클라이언트."""
    app = api.create_app(_config(**overrides))

    @app.post("/t/validate")
    async def _validate(body: _Body):
        return api.ok({"result": body.result})

    @app.get("/t/boom")
    async def _boom():
        raise RuntimeError("암호는 hunter2 이고 DSN 은 postgresql://u:pw@h/db 다")

    # D67: 토큰 없는 앱은 루프백 Host 만 받는다. TestClient 기본값 `testserver` 는 막힌다.
    return TestClient(app, base_url="http://127.0.0.1:8080", raise_server_exceptions=False)


# --- 봉투 -----------------------------------------------------------------


def test_success_is_wrapped():
    r = _client().post("/t/validate", json={"result": "success"})
    assert r.status_code == 200
    assert r.json() == {"ok": True, "data": {"result": "success"}}


def test_unknown_path_is_envelope_not_fastapi_detail():
    """FastAPI 기본은 {"detail": "Not Found"} 다. 그것이 새어 나오면 계약 위반이다."""
    r = _client().get("/no/such/path")
    assert r.status_code == 404
    body = r.json()
    assert "detail" not in body
    assert body["ok"] is False
    assert body["error"]["code"] == "NOT_FOUND"


def test_request_validation_is_envelope_not_detail_array():
    r = _client().post("/t/validate", json={})
    assert r.status_code == 422
    body = r.json()
    assert "detail" not in body
    assert body["ok"] is False
    assert body["error"]["code"] == "VALIDATION"
    # 무엇이 빠졌는지는 알려준다 — save_event 의 "메시지를 그대로" 규칙이 여기에 해당한다.
    assert "result" in body["error"]["message"]


def test_status_outside_the_contract_is_normalised():
    """405 는 계약 enum 에 없다.

    새 코드를 발명하지 않고 VALIDATION 으로 접는다. 그러면 D21 의 코드↔상태가
    1:1 로 유지되므로 나가는 상태는 405 가 아니라 422 다 — 405 는 살아남지 않는다.
    """
    r = _client().get("/t/validate")
    assert r.status_code == 422
    body = r.json()
    assert "detail" not in body
    assert body["error"]["code"] == "VALIDATION"


# --- INTERNAL 은 아무것도 흘리지 않는다 ------------------------------------


def test_unhandled_exception_leaks_nothing():
    r = _client().get("/t/boom")
    assert r.status_code == 500
    body = r.json()
    assert body == {"ok": False, "error": {"code": "INTERNAL", "message": "internal error"}}
    raw = r.text
    for secret in ("hunter2", "postgresql://", "RuntimeError", "Traceback"):
        assert secret not in raw


def _serve_once(app, path: str) -> int:
    """**진짜 uvicorn** 에 앱을 싣고 요청 하나를 보낸 뒤 내린다. 상태 코드를 돌려준다.

    TestClient 는 uvicorn 의 `run_asgi` 를 지나지 않는다 — 서버가 남기는 줄은 서버를 띄워야 보인다.
    `log_config=None` 이라 uvicorn 의 기록이 루트로 올라가 caplog 에 닿는다 — 같은 프로세스에서 먼저
    uvicorn 의 `LOGGING_CONFIG` 를 적용한 것이 없을 때다(그것은 `uvicorn` 의 `propagate` 를 끈다). 그때는
    아래 대조군이 붉어진다. 포트는 운영체제가 고른다.

    `Connection: close` 로 서버가 먼저 닫게 하고 본문을 끝까지 읽는다 — 클라이언트가 먼저 끊으면 Windows 의
    Proactor 루프가 `ConnectionResetError` 를 남기고 연결이 남아 서버가 내리지 못했다(2026-12-18 #145 리뷰 실측).
    """
    import http.client
    import socket
    import threading
    import time

    import uvicorn

    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, log_config=None, log_level="info", lifespan="off"))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()
    try:
        deadline = time.monotonic() + 10
        while not server.started:
            assert time.monotonic() < deadline, "uvicorn 이 뜨지 않았다"
            time.sleep(0.02)
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        conn.request("GET", path, headers={"Host": f"127.0.0.1:{port}", "Connection": "close"})
        response = conn.getresponse()
        response.read()
        conn.close()
        return response.status
    finally:
        server.should_exit = True
        thread.join(10)
        sock.close()
        assert not thread.is_alive(), "uvicorn 이 10초 안에 내리지 못했다"


def _tracebacks(caplog) -> list[str]:
    # 이벤트 루프의 연결 정리 기록(asyncio 의 `ConnectionResetError`, Windows Proactor)만 뺀다 — 이 검사가 묻는 것이 아니다.
    # 로거 이름으로 넓게 거르면 같은 예외를 다른 로거가 한 번 더 남기는 회귀를 못 본다 (#145 2차 리뷰).
    return [
        f"{r.name}: {r.getMessage()}"
        for r in caplog.records
        if r.exc_info and not (r.name == "asyncio" and isinstance(r.exc_info[1], ConnectionResetError))
    ]


def test_an_unhandled_exception_leaves_one_traceback_under_a_real_server(caplog, monkeypatch):
    """2026-12-18 실측 — INTERNAL 500 하나에 트레이스백이 둘이었다: 우리 줄과 uvicorn 의 `Exception in ASGI application`.

    Starlette 의 ServerErrorMiddleware 가 핸들러 뒤에도 예외를 다시 던지기 때문이다. 운영 문서가 찾게 하는 우리 줄 하나만 남는다.
    """
    def boom(*_a, **_k):
        raise RuntimeError("injected")

    monkeypatch.setattr(service, "kb_status", boom)
    app = api.create_app(_config())
    with caplog.at_level(logging.INFO):
        status = _serve_once(app, "/v1/status?project=t_sillok")
    assert status == 500
    assert _tracebacks(caplog) == ["sillok.api: 처리되지 않은 예외: GET /v1/status"]


def test_the_server_still_logs_an_exception_our_handler_never_saw(caplog):
    """대조군 — 우리 핸들러를 지나지 않은 예외는 서버 줄이 그대로 남는다. 필터가 서버 로그를 통째로 삼키면 여기가 붉다."""
    app = api.create_app(_config())

    async def raw(scope, receive, send):
        if scope["type"] == "http":
            raise RuntimeError("never handled")
        await app(scope, receive, send)

    with caplog.at_level(logging.INFO):
        status = _serve_once(raw, "/anything")
    assert status == 500
    assert [t for t in _tracebacks(caplog) if t.startswith("uvicorn.error: Exception in ASGI application")], caplog.text


def test_the_server_keeps_its_line_when_our_logger_is_silenced(caplog, monkeypatch):
    """우리 줄이 나가지 않는 설정에서는 서버 줄이 그 실패의 유일한 기록이다 — 지우지 않는다 (#145 Grok 리뷰)."""
    def boom(*_a, **_k):
        raise RuntimeError("injected")

    monkeypatch.setattr(service, "kb_status", boom)
    app = api.create_app(_config())
    previous = api.log.level
    api.log.setLevel(logging.CRITICAL)
    try:
        with caplog.at_level(logging.INFO):
            status = _serve_once(app, "/v1/status?project=t_sillok")
    finally:
        api.log.setLevel(previous)
    assert status == 500
    got = _tracebacks(caplog)
    assert len(got) == 1 and got[0].startswith("uvicorn.error: Exception in ASGI application"), got


def test_the_server_log_filter_is_installed_once():
    """create_app 은 검사마다 불린다 — 필터가 쌓이지 않는다."""
    for _ in range(3):
        api.create_app(_config())
    server = logging.getLogger("uvicorn.error")
    assert sum(isinstance(f, api._DropLoggedServerTraceback) for f in server.filters) == 1


# --- D7 게이트 -------------------------------------------------------------


def test_no_bearer_gate_when_token_is_empty():
    """D7: 로컬은 무인증. 빈 토큰이면 Bearer 게이트가 없다 — 대신 D67 의 Host 게이트가 선다."""
    r = _client().post("/t/validate", json={"result": "success"})
    assert r.status_code == 200


@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"Authorization": "Bearer wrong"},
        {"Authorization": "Basic secret-token"},
        {"Authorization": "secret-token"},
        {"Authorization": "Bearer "},
    ],
)
def test_gate_rejects_with_unauthorized(headers):
    r = _client(bearer_token="secret-token").post(
        "/t/validate", json={"result": "success"}, headers=headers
    )
    assert r.status_code == 401
    body = r.json()
    assert body["error"]["code"] == "UNAUTHORIZED"
    # 기대 토큰을 되돌려 주지 않는다.
    assert "secret-token" not in r.text


def test_gate_accepts_the_token():
    r = _client(bearer_token="secret-token").post(
        "/t/validate",
        json={"result": "success"},
        headers={"Authorization": "Bearer secret-token"},
    )
    assert r.status_code == 200


def test_gate_covers_unknown_paths_too():
    """라우트 의존성으로 두면 404 경로가 인증 없이 응답한다."""
    r = _client(bearer_token="secret-token").get("/no/such/path")
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "UNAUTHORIZED"


# --- 계약 표면 -------------------------------------------------------------


def test_mapping_matches_d21():
    assert api.STATUS_FOR_CODE == {
        "VALIDATION": 422,
        "UNAUTHORIZED": 401,
        "NOT_FOUND": 404,
        "CONFLICT": 409,
        "INTERNAL": 500,
        "BUSY": 503,  # D82
        "UNAVAILABLE": 503,  # D100
    }


def test_unknown_code_degrades_to_internal():
    r = api.error("TEAPOT", "postgresql://u:pw@h/db 와 hunter2")
    assert r.status_code == 500
    assert r.body == b'{"ok":false,"error":{"code":"INTERNAL","message":"internal error"}}'


@pytest.mark.parametrize(
    "message",
    ["postgresql://sillok:hunter2@db:5432/sillok", "Traceback (most recent call last)"],
)
def test_busy_message_is_pinned_regardless_of_caller(message):
    """D82. BUSY 도 호출자를 믿지 않는다 — 자리 수나 막힌 표를 싣는 문구가 들어와도 고정 문구로 나간다."""
    r = api.error(api.ErrorCode.BUSY, message)
    assert r.status_code == 503
    assert r.body == b'{"ok":false,"error":{"code":"BUSY","message":"server busy"}}'


@pytest.mark.parametrize(
    "message",
    ["postgresql://sillok:hunter2@db:5432/sillok", "Traceback (most recent call last)"],
)
def test_internal_message_is_pinned_regardless_of_caller(message):
    """호출자를 믿지 않는다.

    이 고정이 없으면 4단계에서 HTTPException(500, detail=...) 하나로 DSN 이 샌다.
    """
    r = api.error(api.ErrorCode.INTERNAL, message)
    assert r.status_code == 500
    assert b"hunter2" not in r.body
    assert b"Traceback" not in r.body
    assert b'"message":"internal error"' in r.body


def test_http_exception_5xx_does_not_leak_detail():
    app = api.create_app(_config())

    @app.get("/t/raise5xx")
    async def _raise():
        from fastapi import HTTPException

        raise HTTPException(status_code=502, detail="postgresql://u:hunter2@h/db")

    r = TestClient(
        app, base_url="http://127.0.0.1:8080", raise_server_exceptions=False
    ).get("/t/raise5xx")
    assert r.status_code == 500
    assert "hunter2" not in r.text
    assert r.json()["error"] == {"code": "INTERNAL", "message": "internal error"}


@pytest.mark.parametrize(
    "path",
    [
        # GET /v1/docs 는 만들지 않기로 정했다 (D64). 이 404 가 답의 전부다.
        "/v1/docs",
        # MCP 는 /mcp 하나다 (D43). 접두사를 붙인 자리는 없다.
        "/v1/mcp",
        # 마운트가 아니라 두 경로만 이었으므로 그 아래는 이 앱의 404 봉투다 (D43).
        "/mcp/nope",
    ],
)
def test_unbuilt_routes_stay_unbuilt(path):
    """뒤 단계의 계약 경로가 통과하는 것처럼 보이면 안 된다.

    `app.routes` 를 훑는 대신 **실제로 때린다.** 라우터를 mount 로 붙이면
    경로 비교는 조용히 통과하지만 요청은 통과하지 않는다.
    """
    client = _client()
    for method in ("GET", "POST"):
        r = client.request(method, path)
        assert r.status_code == 404, f"{method} {path} -> {r.status_code}"
        assert r.json()["error"]["code"] == "NOT_FOUND"


@pytest.mark.parametrize(
    ("method", "path"),
    [("GET", "/v1/events/1"), ("GET", "/v1/files"), ("POST", "/v1/docs/proposals")],
)
def test_step7_routes_exist(method, path):
    """7단계 경로는 이제 있어야 한다. 404 면 붙지 않은 것이다 (D35·D36·D38)."""
    r = _client().request(method, path)
    assert r.status_code != 404


def test_get_event_requires_project_and_an_integer_id():
    """D35: `project` 는 필수다. 정수가 아닌 id 도 같은 자리에서 걸린다 (D21)."""
    client = _client(database_url="postgresql://sillok:x@127.0.0.1:1/sillok")
    for path in ("/v1/events/1", "/v1/events/abc?project=t_sillok"):
        r = client.get(path)
        assert r.status_code == 422, path
        assert r.json()["error"]["code"] == "VALIDATION"


def test_get_file_requires_project_and_path():
    client = _client(database_url="postgresql://sillok:x@127.0.0.1:1/sillok")
    for path in ("/v1/files", "/v1/files?project=t_sillok", "/v1/files?path=docs/plan.md"):
        r = client.get(path)
        assert r.status_code == 422, path
        assert r.json()["error"]["code"] == "VALIDATION"


@pytest.mark.parametrize(
    ("query", "fragment"),
    [("&offset=-1", "negative"), ("&offset=x", "offset")],
)
def test_get_file_offset_validation_reaches_the_client(query, fragment):
    """DB 에 닿기 전에 걸린다 — 죽은 DSN 이어도 422 다 (D36)."""
    client = _client(database_url="postgresql://sillok:x@127.0.0.1:1/sillok")
    r = client.get(f"/v1/files?project=t_sillok&path=docs/plan.md{query}")
    assert r.status_code == 422
    assert fragment in r.json()["error"]["message"]


@pytest.mark.parametrize(
    ("payload", "fragment"),
    [
        ({"project": "t_sillok", "path": "docs/plan.md"}, "body required"),
        ({"project": "t_sillok", "path": "docs/plan.md", "body": 7}, "body required"),
        (
            {"project": "t_sillok", "path": "docs/plan.md", "body": "새 본문", "base_hash": "a" * 64},
            "base_hash",
        ),
    ],
)
def test_save_doc_validation_reaches_the_client(payload, fragment):
    """D40: 접두사 없는 16진도 거절이다. 관대하게 벗기지 않는다."""
    client = _client(database_url="postgresql://sillok:x@127.0.0.1:1/sillok")
    r = client.post("/v1/docs/proposals", json=payload)
    assert r.status_code == 422
    assert fragment in r.json()["error"]["message"]


def test_nul_in_path_is_validation_over_http():
    """살아 있는 Service 에서 이것이 INTERNAL 500 이었다 (Grok 이 라이브에서 찾았다)."""
    client = _client(database_url="postgresql://sillok:x@127.0.0.1:1/sillok")
    r = client.get("/v1/files", params={"project": "t_sillok", "path": "docs/plan.md\x00.txt"})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "VALIDATION"


def test_ingest_refuses_another_workspace_over_http(tmp_path):
    """D37: 같은 거절이 HTTP 얼굴에도 걸린다 — CLI 에만 걸면 이 문으로 우회된다."""
    client = _client(
        database_url="postgresql://sillok:x@127.0.0.1:1/sillok", workspace=str(tmp_path)
    )
    r = client.post("/v1/ingest", json={"project": "t_sillok", "workspace": str(tmp_path.parent)})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "VALIDATION"
    assert "SILLOK_WORKSPACE" in r.json()["error"]["message"]


@pytest.mark.parametrize(
    ("method", "path"),
    [("POST", "/v1/events"), ("GET", "/v1/stats/events"), ("GET", "/v1/status")],
)
def test_step4_routes_exist(method, path):
    """4단계 경로는 이제 있어야 한다. 404 면 붙지 않은 것이다."""
    r = _client().request(method, path)
    assert r.status_code != 404


def test_step4_routes_stay_in_the_envelope_without_a_db():
    """DB 가 없어도 봉투를 깨지 않는다 — UNAVAILABLE(D100)이지 스택 트레이스가 아니다."""
    client = _client(database_url="postgresql://sillok:x@127.0.0.1:1/sillok")
    r = client.get("/v1/status?project=t_sillok")
    assert r.status_code == 503
    assert r.json()["error"]["code"] == "UNAVAILABLE"


@pytest.mark.parametrize("site", ["service", "runner"])
def test_every_connect_passes_the_one_timeout(monkeypatch, site):
    """타임아웃이 없으면 DB 가 닿지 않을 때 요청이 매달린다 (실측 130초).

    경과 시간으로 재면 OS 마다 다르다 — 리눅스는 죽은 포트에 즉시 RST 를 보내므로
    타임아웃이 없어도 빨리 끝나 검사가 공허해진다(Grok 지적).
    그래서 시간이 아니라 **인자가 넘어가는지**를 본다.

    값은 상수 하나이고 연결하는 두 자리(Service · 러너)가 같이 쓴다 (D16, 감사 F014).
    DSN 이 `connect_timeout` 을 들고 와도 그 상수가 넘어간다.
    """
    from sillok import migrations

    seen = {}

    def _fake_connect(dsn, **kwargs):
        seen.update(kwargs)
        raise RuntimeError("연결하지 않는다")

    monkeypatch.setattr(service.psycopg, "connect", _fake_connect)
    # Service 는 자리를 놓는 연결 클래스로 붙는다 (D82) — 그 클래스의 생성자도 같은 가짜로 바꾼다
    monkeypatch.setattr(service._Counted, "connect", staticmethod(_fake_connect))
    # 상수를 다른 수로 바꿔 둔다 — 그대로 두면 두 자리 중 하나가 `10` 을 글자로 박아도 초록이다(리뷰 실측).
    monkeypatch.setattr(migrations, "CONNECT_TIMEOUT_SECONDS", 7)
    dsn = "postgresql://x/y?connect_timeout=2"
    with pytest.raises(RuntimeError):
        service.connect(dsn) if site == "service" else migrations.apply(dsn)

    assert seen.get("connect_timeout") == 7


def test_the_timeout_argument_beats_the_dsn_and_pgconnect_timeout(monkeypatch):
    """D16 이 적은 앞섬이다 — 인자가 DSN 의 값과 `PGCONNECT_TIMEOUT` 을 둘 다 덮는다.

    타임아웃을 집행하는 것은 libpq 가 아니라 psycopg 다(`timeout_from_conninfo`, 리뷰 2차 실측) —
    그 함수가 인자를 먼저, 환경을 나중에 본다. psycopg 가 이것을 바꾸면 D16 의 문장이 거짓이 된다.
    """
    from psycopg.conninfo import conninfo_to_dict, make_conninfo, timeout_from_conninfo

    from sillok import migrations

    ours = migrations.CONNECT_TIMEOUT_SECONDS
    monkeypatch.setenv("PGCONNECT_TIMEOUT", "2")
    # 대조: 인자가 없으면 환경이 읽힌다 — 이것이 2 가 아니면 아래 비교가 공허하다.
    assert timeout_from_conninfo(conninfo_to_dict("host=h dbname=d")) == 2
    for dsn in ("postgresql://u@h/d?connect_timeout=2", "host=h dbname=d connect_timeout=2", "host=h dbname=d"):
        merged = conninfo_to_dict(make_conninfo(dsn, connect_timeout=ours))
        assert merged["connect_timeout"] == str(ours)
        assert timeout_from_conninfo(merged) == ours


def test_get_path_and_query_integers_widen_as_d42_says(monkeypatch):
    """D42 2 항의 GET 문장이다 — FastAPI 가 경로·질의의 `5.0` 을 정수 `5` 로 넓히고 `true` 는 거절한다.

    프레임워크의 동작을 현재형으로 적었으므로 올리면 거짓이 될 수 있다 — MCP 쪽을 tests/test_mcp.py 가 재는 것과 같은 이유다.
    """
    seen = []
    monkeypatch.setattr(service, "get_event", lambda dsn, event_id, project: seen.append(event_id) or {"id": 1})
    monkeypatch.setattr(service, "get_file", lambda dsn, project, path, offset, ws, label: seen.append(offset) or {})
    client = _client()
    for url in ("/v1/events/5.0?project=t_api", "/v1/files?project=t_api&path=a.md&offset=5.0"):
        assert client.get(url).status_code == 200, url
    assert [(type(v), v) for v in seen] == [(int, 5), (int, 5)]
    for url in ("/v1/events/true?project=t_api", "/v1/files?project=t_api&path=a.md&offset=true"):
        r = client.get(url)
        assert (r.status_code, r.json()["error"]["code"]) == (422, "VALIDATION"), url
    assert len(seen) == 2  # 거절된 둘은 Service 에 닿지 않았다


@pytest.mark.parametrize(
    ("payload", "fragment"),
    [
        ({}, "missing required field"),
        ({**_EVENT, "occurred_at": "2026-08-31T09:00:00"}, "offset"),
        ({**_EVENT, "resolved_at": "2026-08-31T08:00:00Z"}, "resolved_at"),
        ({**_EVENT, "title": "a" * 201}, "title"),
        ({**_EVENT, "project": "has/slash"}, "project"),
        ({**_EVENT, "kind": "typo"}, "kind"),
    ],
)
def test_save_event_validation_reaches_the_client(payload, fragment):
    """D21: VALIDATION 만 메시지를 그대로 돌려준다. 모델이 무엇을 고칠지 알아야 한다.

    DB 에 닿기 전에 걸리므로 DSN 이 죽어 있어도 422 다.
    """
    client = _client(database_url="postgresql://sillok:x@127.0.0.1:1/sillok")
    r = client.post("/v1/events", json=payload)
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "VALIDATION"
    assert fragment in r.json()["error"]["message"]


def test_stats_and_status_require_project():
    """D5: project 필수. 없으면 FastAPI 요청 검증이 VALIDATION 으로 나간다."""
    client = _client()
    for path in ("/v1/stats/events", "/v1/status"):
        r = client.get(path)
        assert r.status_code == 422
        assert r.json()["error"]["code"] == "VALIDATION"


@pytest.mark.parametrize("path", ["/docs", "/redoc", "/openapi.json"])
def test_no_human_facing_surface(path):
    """v1은 웹 페이지 비범위 (D12).

    docs_url 만 끄면 /openapi.json 이 살아남아 **봉투 밖 200**을 돌려준다.
    """
    r = _client().get(path)
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "NOT_FOUND"


@pytest.mark.parametrize("path", ["/t/validate/", "/v1/nope/", "/openapi.json/"])
def test_trailing_slash_does_not_redirect(path):
    """라우터의 슬래시 리다이렉트는 핸들러보다 먼저 **빈 본문 307**을 낸다.

    계약 밖 상태에 봉투도 없는 응답이므로 꺼야 한다.
    """
    r = _client().get(path, follow_redirects=False)
    assert r.status_code != 307
    assert r.json()["ok"] is False


@pytest.mark.parametrize("path", ["/v1/nope", "/mcp"])
@pytest.mark.parametrize(
    "values",
    [
        ("Bearer secret-token", "Bearer wrong"),
        ("Bearer wrong", "Bearer secret-token"),
        ("Bearer secret-token", "Bearer secret-token"),
    ],
    ids=["right-first", "right-last", "both-right"],
)
def test_duplicate_authorization_headers_are_rejected(path, values):
    """둘 이상이면 하나가 맞아도 `UNAUTHORIZED` 다 (D16, 감사 F121).

    `Headers.get` 은 첫 번째만 보고 마지막만 보는 구현도 있다 — 맞는 토큰의 자리를 바꿔 둘 다 막는다.
    한 순서만 보던 동안 마지막 헤더만 보게 바꿔도 호스트 검사 전체가 초록이었다 (2026-12-09 리뷰 주입).
    """
    app = api.create_app(_config(bearer_token="secret-token"))
    client = TestClient(app, raise_server_exceptions=False)
    r = client.request("POST" if path == "/mcp" else "GET", path, headers=[("authorization", v) for v in values])
    assert r.status_code == 401
    assert r.json()["error"] == {"code": "UNAUTHORIZED", "message": "bearer required"}


@pytest.mark.parametrize(
    ("token", "presented"),
    [
        # 헤더는 latin-1 이라 0x80~0xFF 가 비-ASCII str 로 들어온다.
        ("secret-token", b"Bearer \xe9\xff"),
        # 토큰 자체가 ASCII 밖인 구성.
        ("비밀토큰", b"Bearer wrong"),
        ("비밀토큰", "Bearer 다른토큰".encode()),
    ],
)
def test_non_ascii_never_degrades_to_internal(token, presented):
    """compare_digest 는 비-ASCII str 에 TypeError 를 낸다.

    그대로 두면 인증 실패가 INTERNAL 500 으로 새어 나간다 — 서버 결함이 아닌데도.
    """
    client = TestClient(
        api.create_app(_config(bearer_token=token)), raise_server_exceptions=False
    )
    r = client.get("/v1/nope", headers={"Authorization": presented})
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "UNAUTHORIZED"


def test_non_ascii_token_still_accepts_the_right_value():
    """양쪽 인코딩이 어긋나면 맞는 토큰도 영원히 불일치한다.

    Starlette 은 헤더를 latin-1 로 디코드하고 os.environ 은 UTF-8 로 디코드한다.
    """
    client = TestClient(
        api.create_app(_config(bearer_token="비밀토큰")), raise_server_exceptions=False
    )
    # 클라이언트가 실제로 보내는 것은 UTF-8 바이트다.
    r = client.get("/v1/nope", headers={"Authorization": "Bearer 비밀토큰".encode()})
    assert r.status_code == 404  # 게이트는 통과, 라우트가 없어 404


# --- 로컬 모드의 Host·Origin 게이트 (D67) -------------------------------------
#
# 토큰이 없으면 브라우저의 DNS 리바인딩이 경계를 넘는 길은 낯선 `Host` 다. D43 은 그것을 `/mcp` 에만
# 막았고 같은 Service 를 내는 `/v1` 이 열려 있었다(2026-09-26 감사 실측: 낯선 Host 의 POST 가 원장에 행을 남겼다).
# 검사는 **없는 경로와 `/mcp` 까지** 본다 — 라우트 의존성이면 없는 경로가 빠진다.

HOST_REJECTED = {"ok": False, "error": {"code": "VALIDATION", "message": "host not allowed"}}
ORIGIN_REJECTED = {"ok": False, "error": {"code": "VALIDATION", "message": "origin not allowed"}}
MCP_BODY = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}
MCP_ACCEPT = "application/json, text/event-stream"


def _local_hit(path: str, headers, **overrides):
    """토큰 없는 앱에 요청 하나. `/mcp` 는 POST 로, 나머지는 GET 으로.

    `with` 로 연다 — lifespan 이 돌아야 `/mcp` 가 게이트 뒤에서 실제로 답한다.
    """
    with TestClient(
        api.create_app(_config(**overrides)),
        base_url="http://127.0.0.1:8080",
        raise_server_exceptions=False,
    ) as client:
        if path == "/mcp":
            extra = [("accept", MCP_ACCEPT)]
            return client.post(path, json=MCP_BODY, headers=list(headers) + extra)
        return client.get(path, headers=list(headers))


@pytest.mark.parametrize(
    "host",
    [
        "evil.example",
        "evil.example:8080",
        "127.0.0.1.evil.example",
        "localhost.",  # 끝의 점도 다른 이름이다
        "0.0.0.0:8080",
        "user@127.0.0.1",
        "testserver",  # TestClient 기본값 — 검사를 위해 코드에 예외를 두지 않는다
        "api:8080",  # compose 네트워크 안의 이름. 쓰려면 토큰을 켠다
        "127.0.0.1:8080.evil.example",  # 이름 뒤 찌꺼기 — fullmatch 가 아니면 통과한다
        "localhost:80@evil.example",
        "user:pass@127.0.0.1",
        "127.0.0.2",  # 다른 루프백도 D67 이 이름으로 든 셋이 아니다
        "host.docker.internal",
    ],
)
@pytest.mark.parametrize("path", ["/v1/status?project=t_api", "/v1/nope", "/mcp"])
def test_local_mode_rejects_a_foreign_host_on_every_path(path, host):
    r = _local_hit(path, [("host", host)])
    assert r.status_code == 422
    assert r.json() == HOST_REJECTED
    assert host not in r.text  # 받은 값을 되싣지 않는다


def test_local_mode_refuses_a_rebound_write_before_the_service(monkeypatch):
    """감사가 잰 그 요청이다 — 낯선 Host 의 `POST /v1/events` 가 원장에 행을 남겼다.

    Service 에 닿기 전에 끝나야 한다. 게이트를 GET 에만 걸면 여기서 붉어진다.
    """
    called = []
    monkeypatch.setattr(service, "save_event", lambda *a, **k: called.append(a) or {"id": 1})
    client = TestClient(
        api.create_app(_config()), base_url="http://127.0.0.1:8080", raise_server_exceptions=False
    )
    r = client.post(
        "/v1/events",
        json=_EVENT,
        headers={"Host": "rebind.evil:8080", "Origin": "http://rebind.evil:8080"},
    )
    assert r.json() == HOST_REJECTED
    assert called == []


def test_local_mode_rejects_two_host_headers():
    """하나가 루프백이어도 거절한다. 첫 값만 보는 우회를 막는다 (BearerGate 와 같은 이유)."""
    r = _local_hit("/v1/nope", [("host", "127.0.0.1:8080"), ("host", "evil.example")])
    assert r.json() == HOST_REJECTED


def _passed_the_gate(path: str, r) -> bool:
    """게이트를 지났는가. `/v1/nope` 는 라우트가 없어 404 봉투, `/mcp` 는 JSON-RPC 200 이다."""
    if path == "/mcp":
        return r.status_code == 200 and "result" in r.json()
    return r.status_code == 404 and r.json()["error"]["code"] == "NOT_FOUND"


# `/mcp` 를 함께 때린다. SDK 의 루프백 목록은 게이트보다 좁아서(포트 필수·http 만),
# 켜 두면 게이트가 통과시킨 요청을 `/mcp` 만 평문 421·403 으로 거절했다 (2026-09-26 리뷰 실측).
@pytest.mark.parametrize(
    "host", ["127.0.0.1", "127.0.0.1:8080", "localhost", "LocalHost:1234", "[::1]", "[::1]:8090"]
)
@pytest.mark.parametrize("path", ["/v1/nope", "/mcp"])
def test_local_mode_lets_loopback_hosts_through(path, host):
    """포트는 어느 것이든 된다 — D66 복제 스택은 다른 포트로 뜬다. 두 얼굴이 같게 답한다."""
    assert _passed_the_gate(path, _local_hit(path, [("host", host)]))


@pytest.mark.parametrize(
    "origin",
    [
        "http://evil.example",
        "http://127.0.0.1.evil.example:8080",
        "http://evil.example@localhost",  # userinfo 뒤의 이름을 취하는 파서로 바뀌면 통과한다
        "null",  # 샌드박스 iframe·file: 이 보내는 값
        "http://localhost:8080/path",
        "ftp://localhost",
    ],
)
@pytest.mark.parametrize("path", ["/v1/nope", "/mcp"])
def test_local_mode_rejects_a_foreign_origin(path, origin):
    r = _local_hit(path, [("host", "127.0.0.1:8080"), ("origin", origin)])
    assert r.status_code == 422
    assert r.json() == ORIGIN_REJECTED


def test_local_mode_rejects_two_origin_headers():
    """첫 값만 보는 파서로 바뀌어도 막히게 — 루프백을 앞에 둔다."""
    r = _local_hit(
        "/v1/nope",
        [("host", "127.0.0.1:8080"), ("origin", "http://localhost"), ("origin", "http://evil.example")],
    )
    assert r.json() == ORIGIN_REJECTED


@pytest.mark.parametrize(
    "origin", ["http://localhost:5173", "https://127.0.0.1", "http://[::1]:3000", "HTTP://LOCALHOST"]
)
@pytest.mark.parametrize("path", ["/v1/nope", "/mcp"])
def test_local_mode_lets_a_loopback_origin_through(path, origin):
    """Origin 이 없으면 보지 않는다 — 브라우저가 아닌 클라이언트는 보내지 않는다."""
    assert _passed_the_gate(path, _local_hit(path, [("host", "127.0.0.1:8080"), ("origin", origin)]))


def test_exposure_mode_leaves_host_to_the_bearer_token():
    """토큰이 있으면(D7 노출) 게이트를 설치하지 않는다 — 진짜 호스트 이름 뒤에서도 돌아야 한다.

    브라우저는 Authorization 을 스스로 붙이지 않으므로 리바인딩된 페이지는 토큰을 넘지 못한다.
    """
    client = TestClient(
        api.create_app(_config(bearer_token="secret-token")),
        base_url="http://sillok.example.com",
        raise_server_exceptions=False,
    )
    passed = client.get(
        "/v1/nope",
        headers={"Authorization": "Bearer secret-token", "Origin": "https://agent.example.com"},
    )
    assert passed.status_code == 404
    refused = client.get("/v1/nope")
    assert refused.status_code == 401


# --- 교차 사이트 요청과 응답 헤더 (D77) ----------------------------------------
#
# D67 은 `Origin` 이 있을 때만 본다. 브라우저는 `<img>`·`<script>` 같은 단순 GET 에 `Origin` 을 싣지 않아,
# 교차 사이트 페이지가 있는 이벤트(200)와 없는 이벤트(404)를 가를 수 있었다 (2026-12-10 격리 스택 실측, Q44).
# 그 요청에도 브라우저는 `Sec-Fetch-Site` 를 싣는다.

CROSS_SITE_REJECTED = {"ok": False, "error": {"code": "VALIDATION", "message": "cross-site request not allowed"}}


@pytest.mark.parametrize("path", ["/v1/status?project=t_api", "/v1/events/1?project=t_api", "/v1/nope", "/mcp"])
@pytest.mark.parametrize("site", ["cross-site", "CROSS-SITE", " cross-site "])
def test_local_mode_rejects_a_cross_site_request_that_carries_no_origin(path, site, monkeypatch):
    """감사가 잰 그 요청이다 — `Origin` 없이 `Sec-Fetch-Site: cross-site` 인 GET. Service 에 닿기 전에 끝난다."""
    called = []
    for fn in ("kb_status", "get_event"):
        monkeypatch.setattr(service, fn, lambda *a, **k: called.append(a) or {})
    r = _local_hit(path, [("host", "127.0.0.1:8080"), ("sec-fetch-site", site)])
    assert r.status_code == 422
    assert r.json() == CROSS_SITE_REJECTED
    assert called == []


def test_a_second_sec_fetch_site_header_cannot_hide_cross_site():
    """첫 값만 보는 파서로 바뀌어도 막히게 — 같은 출처 값을 앞에 둔다. 한 줄에 쉼표로 이어도 같다."""
    for headers in (
        [("sec-fetch-site", "same-origin"), ("sec-fetch-site", "cross-site")],
        [("sec-fetch-site", "same-origin, cross-site")],
    ):
        r = _local_hit("/v1/nope", [("host", "127.0.0.1:8080"), *headers])
        assert r.json() == CROSS_SITE_REJECTED, headers


@pytest.mark.parametrize("site", ["same-origin", "same-site", "none"])
@pytest.mark.parametrize("path", ["/v1/nope", "/mcp"])
def test_local_mode_lets_same_site_and_typed_navigation_through(path, site):
    """대조군. `none` 은 주소창에 친 요청이고, `same-site` 는 같은 호스트 이름의 다른 포트 페이지다 — D67 이 받는 쪽이다."""
    assert _passed_the_gate(path, _local_hit(path, [("host", "127.0.0.1:8080"), ("sec-fetch-site", site)]))


@pytest.mark.parametrize("path", ["/v1/nope", "/mcp"])
def test_a_cross_site_request_with_a_loopback_origin_is_d67s_to_judge(path):
    """`Origin` 이 있으면 D67 이 정확한 출처로 판정한다 — `localhost` 페이지가 `127.0.0.1` 을 부르면 교차 사이트지만 루프백이다."""
    headers = [("host", "127.0.0.1:8080"), ("origin", "http://localhost:5173"), ("sec-fetch-site", "cross-site")]
    assert _passed_the_gate(path, _local_hit(path, headers))


NAVIGATE = [("sec-fetch-site", "cross-site"), ("sec-fetch-mode", "navigate"), ("sec-fetch-dest", "document")]


def test_a_cross_site_top_level_navigation_goes_through():
    """다른 사이트의 링크로 연 JSON 현황이다 (D12 의 사람 UI). 여는 쪽 페이지는 상태를 보지 못한다."""
    assert _passed_the_gate("/v1/nope", _local_hit("/v1/nope", [("host", "127.0.0.1:8080"), *NAVIGATE]))


@pytest.mark.parametrize(
    "headers",
    [
        [("sec-fetch-site", "cross-site"), ("sec-fetch-mode", "navigate"), ("sec-fetch-dest", "iframe")],
        [("sec-fetch-site", "cross-site"), ("sec-fetch-mode", "navigate"), ("sec-fetch-dest", "object")],
        [("sec-fetch-site", "cross-site"), ("sec-fetch-mode", "no-cors"), ("sec-fetch-dest", "document")],
        [("sec-fetch-site", "cross-site"), ("sec-fetch-mode", "navigate")],
        [*NAVIGATE, ("sec-fetch-mode", "no-cors")],
        [*NAVIGATE, ("sec-fetch-dest", "image")],
    ],
    ids=["iframe", "object", "no-cors-document", "no-dest", "two-modes", "two-dests"],
)
def test_a_cross_site_request_that_is_not_a_top_level_navigation_is_refused(headers):
    """`iframe`·`<object>` 로 여는 이동은 그 창을 품은 페이지가 있다 — 받지 않는다. 받는 쪽으로 넓히는 조건은 엄격하다."""
    r = _local_hit("/v1/nope", [("host", "127.0.0.1:8080"), *headers])
    assert r.json() == CROSS_SITE_REJECTED


def test_a_cross_site_navigation_shaped_post_is_refused():
    """이동의 예외는 GET·HEAD 뿐이다. 브라우저의 POST 이동은 `Origin` 을 싣는다 — 없는데 이동이라 하면 받지 않는다."""
    with TestClient(api.create_app(_config()), base_url="http://127.0.0.1:8080", raise_server_exceptions=False) as client:
        r = client.post("/v1/nope", json={}, headers=dict(NAVIGATE))
    assert r.json() == CROSS_SITE_REJECTED


def test_exposure_mode_leaves_sec_fetch_site_to_the_bearer_token():
    """토큰이 경계다 (D7·D67). 브라우저는 `Authorization` 을 스스로 붙이지 않는다."""
    client = TestClient(
        api.create_app(_config(bearer_token="secret-token")),
        base_url="http://sillok.example.com",
        raise_server_exceptions=False,
    )
    r = client.get("/v1/nope", headers={"Authorization": "Bearer secret-token", "Sec-Fetch-Site": "cross-site"})
    assert r.status_code == 404


SECURITY_HEADERS = {"x-content-type-options": "nosniff", "cross-origin-resource-policy": "same-origin"}


def _has_security_headers(r) -> bool:
    return all(r.headers.get_list(name) == [value] for name, value in SECURITY_HEADERS.items())


def test_every_kind_of_response_carries_the_security_headers(monkeypatch):
    """두 모드, 모든 경로 — 게이트의 거절·본문 문턱·라우트 404·Service 의 응답·`/mcp`·처리되지 않은 예외의 500 까지."""
    monkeypatch.setattr(service, "kb_status", lambda *a, **k: {"project": "t_api"})
    local = _client()
    seen = {
        "status-200": local.get("/v1/status?project=t_api"),
        "route-404": local.get("/v1/nope"),
        "host-gate-422": local.get("/v1/nope", headers={"Host": "evil.example"}),
        "cross-site-422": local.get("/v1/nope", headers={"Sec-Fetch-Site": "cross-site"}),
        "body-limit-422": local.post("/v1/events", content=b"x" * (api.BODY_MAX + 1),
                                     headers={"Content-Type": "application/json"}),
        "validation-422": local.post("/t/validate", json={}),
        "unhandled-500": local.get("/t/boom"),
    }
    exposed = TestClient(api.create_app(_config(bearer_token="secret-token")), raise_server_exceptions=False)
    seen["bearer-401"] = exposed.get("/v1/nope")
    assert [r.status_code for r in seen.values()] == [200, 404, 422, 422, 422, 422, 500, 401]
    with TestClient(api.create_app(_config()), base_url="http://127.0.0.1:8080") as client:
        seen["mcp-200"] = client.post(
            "/mcp", json=MCP_BODY, headers={"accept": MCP_ACCEPT}
        )
    assert seen["mcp-200"].status_code == 200
    assert [name for name, r in seen.items() if not _has_security_headers(r)] == []


def test_a_route_that_sets_the_header_itself_still_carries_one_value():
    """층은 같은 이름을 갈아 끼운다 — 둘이 되지 않는다 (D77)."""
    from fastapi.responses import JSONResponse as Plain

    app = api.create_app(_config())

    @app.get("/t/own-headers")
    async def _own():
        return Plain({}, headers={"X-Content-Type-Options": "sniff", "Cross-Origin-Resource-Policy": "cross-origin"})

    r = TestClient(app, base_url="http://127.0.0.1:8080").get("/t/own-headers")
    assert _has_security_headers(r)


def test_the_http_face_refuses_a_unc_workspace_before_the_service_runs(monkeypatch):
    """D78 은 CLI 와 같은 함수다 (D20·D37). 거절이 ingest 보다 먼저다 — run 행이 생기지 않는다."""
    ran = []
    monkeypatch.setattr(service, "ingest", lambda *a, **k: ran.append(a) or {})
    monkeypatch.setattr(service, "_real", lambda path: ran.append(path) or path)
    r = _client().post("/v1/ingest", json={"project": "t_api", "workspace": "\\\\nohost\\share"})
    assert r.status_code == 422
    assert r.json()["error"] == {"code": "VALIDATION", "message": "workspace must not be a UNC or device path (D78)"}
    assert ran == []


# --- 7단계 라우트의 HTTP 층 (D21 · D35 · D38) --------------------------------
#
# service 층 검사는 `tests/test_stage7_db.py` 가 한다. **여기는 어댑터다** —
# 핸들러가 등록되지 않으면 저쪽은 초록인 채 여기서만 500 이 된다 (Grok 지적).

_STAGE7 = [
    ("GET", "/v1/events/1?project=t_sillok", "get_event", None),
    ("GET", "/v1/files?project=t_sillok&path=docs/plan.md", "get_file", None),
    ("POST", "/v1/docs/proposals", "save_doc", {"project": "t_sillok", "path": "docs/plan.md", "body": "x"}),
]
_NOT_FOUND_MESSAGE = {
    "get_event": service.NOT_FOUND_EVENT,
    "get_file": service.NOT_FOUND_FILE,
    "save_doc": service.NOT_FOUND_DOC,
}


def _hit(method, path, payload, **overrides):
    return _client(**overrides).request(method, path, json=payload)


def _raiser(exc):
    def _raise(*args, **kwargs):
        raise exc

    return _raise


@pytest.mark.parametrize(("method", "path", "func", "payload"), _STAGE7)
def test_service_not_found_becomes_404(monkeypatch, method, path, func, payload):
    """D35 의 404 는 **없는 경로**가 아니라 없는 행이다. 핸들러가 없으면 500 이 된다."""
    message = _NOT_FOUND_MESSAGE[func]
    monkeypatch.setattr(service, func, _raiser(service.NotFound(message)))
    r = _hit(method, path, payload)
    assert r.status_code == 404
    assert r.json() == {"ok": False, "error": {"code": "NOT_FOUND", "message": message}}


def test_not_found_text_outside_the_contract_is_dropped(monkeypatch):
    """이 핸들러만 `str(exc)` 를 흘린다 — 계약 밖 문구는 버린다 (D21 이 INTERNAL 에 건 이유)."""
    monkeypatch.setattr(
        service, "get_file", _raiser(service.NotFound("postgresql://u:hunter2@h/db 없다"))
    )
    r = _hit("GET", "/v1/files?project=t_sillok&path=docs/plan.md", None)
    assert r.status_code == 404
    assert "hunter2" not in r.text
    assert r.json()["error"]["message"] == api.NOT_FOUND_FALLBACK


def test_base_hash_mismatch_becomes_409_with_the_fixed_message(monkeypatch):
    """CONFLICT 의 둘째 발신자다 (D38). D32 의 문구를 쓰지 않고 예외 문구도 싣지 않는다."""
    monkeypatch.setattr(
        service,
        "save_doc",
        _raiser(service.BaseHashMismatch("postgresql://u:hunter2@h/db " + service.LOCKED_MESSAGE)),
    )
    r = _hit("POST", "/v1/docs/proposals", _STAGE7[2][3])
    assert r.status_code == 409
    assert r.json()["error"] == {"code": "CONFLICT", "message": service.BASE_HASH_MESSAGE}
    assert "hunter2" not in r.text
    assert service.LOCKED_MESSAGE not in r.text


@pytest.mark.parametrize(("method", "path", "func", "payload"), _STAGE7)
def test_stage7_routes_do_not_leak_exception_text(monkeypatch, method, path, func, payload):
    """psycopg 예외는 DSN 을 품는다. 라우트가 늘 때마다 이 자리가 새로 생긴다 (D21)."""
    monkeypatch.setattr(service, func, _raiser(RuntimeError("postgresql://u:hunter2@h/db")))
    r = _hit(method, path, payload)
    assert r.status_code == 500
    assert r.json() == {"ok": False, "error": {"code": "INTERNAL", "message": "internal error"}}
    assert "hunter2" not in r.text


@pytest.mark.parametrize(("method", "path", "func", "payload"), _STAGE7)
def test_stage7_routes_answer_through_the_envelope(monkeypatch, method, path, func, payload):
    """성공도 봉투다. 라우트가 dict 를 그대로 돌려주면 계약 밖으로 나간다 (D21)."""
    monkeypatch.setattr(service, func, lambda *a, **k: {"x": 1})
    r = _hit(method, path, payload)
    assert r.status_code == 200
    assert r.json() == {"ok": True, "data": {"x": 1}}


@pytest.mark.parametrize(("method", "path", "func", "payload"), _STAGE7)
def test_stage7_routes_are_behind_the_bearer_gate(method, path, func, payload):
    """D7 게이트는 미들웨어라 모든 요청을 덮는다 — 라우트가 늘어도 그래야 한다.

    라우트 의존성으로 옮기면 이 검사만 붉어진다. 인자가 유효해도 401 이 먼저다.
    """
    r = _hit(method, path, payload, bearer_token="secret-token")
    assert r.status_code == 401
    assert r.json()["error"] == {"code": "UNAUTHORIZED", "message": "bearer required"}


@pytest.mark.parametrize(("method", "path", "func", "payload"), _STAGE7)
def test_stage7_failures_stay_inside_the_error_table(method, path, func, payload):
    """D21 의 코드 표는 닫혀 있다. 새 코드를 발명하면 여기서 걸린다 (D35 의 FORBIDDEN 도)."""
    # DSN 이 죽어 있으므로 이 셋은 전부 실패한다. 무엇으로 실패하든 표 안이어야 한다.
    r = _hit(method, path, payload, database_url="postgresql://sillok:x@127.0.0.1:1/sillok")
    body = r.json()
    assert body["ok"] is False
    code = body["error"]["code"]
    assert code in api.STATUS_FOR_CODE
    assert r.status_code == api.STATUS_FOR_CODE[code]
    assert isinstance(body["error"]["message"], str)


# --- 반복된 질의 인자 (D69) --------------------------------------------------
#
# 예전에는 계약에 문장이 없어 프레임워크 기본값(마지막 값이 이긴다)을 찾은 자리에서 잠가 두었다.
# D69 가 그것을 결정으로 뒤집었다 — 마지막 값이 `module=authx&module=` 의 필터를 조용히 지웠다.
# 되풀이된 키는 `duplicate field: <이름>` 이고 **Service 에 닿기 전에** 끝난다. 두 값이 실제로 다른
# 요청을 보내 가짜 Service 가 불리지 않는지 본다 — 검사가 빠지면 어느 값이든 함수까지 간다.


def _capture(seen):
    def _fake(*args, **kwargs):
        seen["args"] = args + tuple(kwargs.values())
        return {}

    return _fake


@pytest.mark.parametrize(
    ("path", "func"),
    [
        ("/v1/events/1?project=t_first&project=t_last", "get_event"),
        ("/v1/files?path=docs/a.md&project=t_first&project=t_last", "get_file"),
        ("/v1/status?project=t_first&project=t_last", "kb_status"),
        ("/v1/stats/events?project=t_first&project=t_last", "event_stats"),
    ],
)
def test_a_repeated_query_parameter_is_refused(monkeypatch, path, func):
    """D69 가 뒤집었다. 예전에는 마지막 값이 이겼다 — 결정이 아니라 프레임워크 기본값을 잠가 둔 것이었고
    (open-questions G절 주석), `module=authx&module=` 이 필터를 조용히 지웠다(2026-09-26 리뷰 실측).
    Service 에 닿기 전에 끝난다."""
    seen: dict[str, tuple] = {}
    monkeypatch.setattr(service, func, _capture(seen))
    r = _client().get(path)
    assert r.status_code == 422
    assert r.json()["error"] == {"code": "VALIDATION", "message": "duplicate field: project"}
    assert seen == {}


def test_a_repeated_offset_is_refused(monkeypatch):
    """숫자 인자도 같다. 두 번 붙여 보낸 창 번호 중 무엇을 뜻했는지 서버가 고르지 않는다 (D69)."""
    seen: dict[str, tuple] = {}
    monkeypatch.setattr(service, "get_file", _capture(seen))
    r = _client().get("/v1/files?project=t_p&path=docs/a.md&offset=1&offset=2")
    assert r.status_code == 422
    assert r.json()["error"]["message"] == "duplicate field: offset"
    assert seen == {}


# --- Content-Type (D67, 2026-09-27 감사 F105) ------------------------------------------

CT_REJECTED = {"ok": False, "error": {"code": "VALIDATION", "message": "content type must be application/json"}}
# 업무 POST 다섯. 목록을 여기 둔 것은 **검사의 대상**이지 구현의 사본이 아니다 — 구현은 라우터에서 읽는다.
JSON_POSTS = ["/v1/events", "/v1/search/docs", "/v1/search/events", "/v1/docs/proposals", "/v1/ingest"]
RAW_BODY = b'{"project": "t_api"}'


def _post(path: str, headers: dict | list, content: bytes = RAW_BODY, **overrides):
    """`content=` 로 보낸다 — `json=` 이면 httpx 가 Content-Type 을 붙여 검사할 것이 사라진다."""
    with TestClient(
        api.create_app(_config(**overrides)), base_url="http://127.0.0.1:8080", raise_server_exceptions=False
    ) as client:
        return client.post(path, content=content, headers=headers)


@pytest.mark.parametrize("path", JSON_POSTS)
@pytest.mark.parametrize(
    "content_type",
    [
        None,  # 브라우저의 타입 없는 Blob — FastAPI 0.132 기본값에만 기대던 자리다
        "text/plain",
        "application/x-www-form-urlencoded",
        "multipart/form-data; boundary=x",
        "application/jsonx",
        "application/vnd.api+json",
    ],
)
def test_v1_posts_refuse_a_body_that_is_not_declared_json(path, content_type, monkeypatch):
    """단순 요청 CSRF 의 경계를 프레임워크 기본값이 아니라 앱이 쥔다. Service 에 닿기 전에 끝난다."""
    touched = []
    monkeypatch.setattr(service, "connect", lambda *a, **k: touched.append(a))
    headers = {} if content_type is None else {"content-type": content_type}
    r = _post(path, headers)
    assert r.status_code == 422
    assert r.json() == CT_REJECTED
    assert touched == []


@pytest.mark.parametrize(
    "headers",
    [
        [("content-type", "application/json"), ("content-type", "application/json")],
        [("content-type", "application/json"), ("content-type", "text/plain")],
        [("content-type", "text/plain"), ("content-type", "application/json")],
        [("content-type", "application/json, text/plain")],
    ],
    ids=["json-twice", "json-then-text", "text-then-json", "joined"],
)
def test_a_content_type_that_is_not_exactly_one_json_is_refused(headers):
    """Content-Type 은 꼭 하나다 — 여럿 중 첫 값이나 끝 값을 고르면 어느 쪽을 믿을지가 구현마다 갈린다."""
    r = _post("/v1/events", headers)
    assert r.json() == CT_REJECTED


def test_a_route_with_a_path_parameter_is_checked_too():
    """대상은 라우터가 고른다 — 경로 문자열을 모아 비교하면 `{name}` 이 든 라우트를 놓친다 (2026-09-27 리뷰 실측)."""
    app = api.create_app(_config())

    @app.post("/v1/t_probe/{name}")
    def probe(name: str) -> dict:
        return {"reached": name}

    with TestClient(app, base_url="http://127.0.0.1:8080", raise_server_exceptions=False) as client:
        r = client.post("/v1/t_probe/x", content=b"x", headers={"content-type": "text/plain"})
    assert r.json() == CT_REJECTED


def test_the_check_holds_under_a_root_path():
    """프록시가 접두를 붙여 서빙하면 `path` 에 root_path 가 들어 있다. 라우터처럼 그것을 벗기고 봐야 한다."""
    with TestClient(
        api.create_app(_config()), base_url="http://127.0.0.1:8080", root_path="/sillok",
        raise_server_exceptions=False,
    ) as client:
        r = client.post("/sillok/v1/events", content=RAW_BODY, headers={"content-type": "text/plain"})
    assert r.json() == CT_REJECTED


@pytest.mark.parametrize("content_type", ["application/json", "application/json; charset=utf-8", "Application/JSON"])
def test_a_json_body_reaches_the_route(content_type):
    """매개변수와 대소문자는 된다 — 미디어 타입만 본다. 라우트까지 가서 Service 의 필드 검증에 걸린다."""
    r = _post("/v1/events", {"content-type": content_type})
    assert r.status_code == 422
    assert r.json()["error"]["message"] != CT_REJECTED["error"]["message"]
    assert "missing required field" in r.json()["error"]["message"]


def test_the_host_gate_answers_before_the_content_type():
    r = _post("/v1/events", {"host": "evil.example"})
    assert r.json() == HOST_REJECTED


def test_the_bearer_gate_answers_before_the_content_type():
    r = _post("/v1/events", {}, bearer_token="t0ken-for-tests")
    assert r.status_code == 401
    ok = _post("/v1/events", {"authorization": "Bearer t0ken-for-tests"}, bearer_token="t0ken-for-tests")
    assert ok.json() == CT_REJECTED


def test_an_unknown_path_is_still_404_without_a_content_type():
    """대상은 등록된 `/v1` POST 라우트다 — 경로 접두만 보면 없는 경로가 422 가 된다."""
    r = _post("/v1/nope", {})
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "NOT_FOUND"


def test_the_app_holds_only_routes_the_content_type_rule_can_see():
    """JsonBody 는 `APIRoute` 만 본다. FastAPI 0.141 의 `include_router` 는 라우트를 다른 형으로 싸서 넣고,
    그 안의 `/v1` POST 는 검사를 건너뛴 채 200 이었다 (2026-09-27 리뷰 실측). 라우터를 들이려면 JsonBody 를 먼저 고친다."""
    from fastapi.routing import APIRoute
    from starlette.routing import Route

    assert {type(r) for r in api.create_app(_config()).routes} == {APIRoute, Route}


@pytest.mark.parametrize("path", ["/v1/status", "/v1/files", "/v1/events/1"])
def test_a_post_to_a_get_route_is_still_the_routers_answer(path):
    """대상은 경로와 메서드가 **둘 다** 맞는 라우트다 (`Match.FULL`). 경로만 맞는 GET 라우트까지 넣으면
    메서드 거절이 본문 타입 거절로 바뀐다 — 고칠 것을 잘못 알려 준다."""
    r = _post(path, {})
    assert r.json() == {"ok": False, "error": {"code": "VALIDATION", "message": "Method Not Allowed"}}


@pytest.mark.parametrize("content_type", [None, "text/plain"])
def test_mcp_is_not_checked_by_the_v1_rule(content_type):
    """`/mcp` 의 본문은 SDK 의 전송 계층이 본다 (D43). **본다는 것도 잠근다** — 문서가 거기에 기대므로
    SDK 가 타입 없는 본문을 받기 시작하면 여기서 알아야 한다. 거절은 SDK 의 것이라 봉투가 아니다."""
    import json

    headers = {"accept": MCP_ACCEPT} | ({} if content_type is None else {"content-type": content_type})
    r = _post("/mcp", headers, content=json.dumps(MCP_BODY).encode())
    assert r.status_code == 400
    assert CT_REJECTED["error"]["message"] not in r.text


# --- 계약 예외의 목록은 하나다 (2026-12-19 코드 품질 검토 C3) ------------------------
#
# HTTP 는 `service.ContractFailure` 하나에 핸들러를 걸고(Starlette 는 MRO 로 찾는다) 코드와 문구는 `classify` 가 정한다.
# 핸들러 튜플과 isinstance 사슬이 같은 다섯을 따로 적던 때는 한쪽에만 더한 예외가 HTTP 에서는 INTERNAL 500,
# MCP 에서는 제 코드였다 — 두 얼굴의 봉투가 갈리는 길이다 (D46). 표 하나를 두 곳이 읽는 판(#159 앞 커밋들)은
# MCP 정적 유도기(test_mcp_db)에 잡는 표 예외를 요구했고 그 예외가 리뷰마다 새 우회로를 냈다 — 부모 클래스로 바꿨다.

# service 의 예외 중 **계약 코드로 접지 않는 것**. 새 예외를 service 에 더하면 부모를 잇거나 여기 이유와 함께 넣어야 운다.
NOT_CONTRACT_FAILURES = {
    # run 안에서만 돈다 — `_run` 이 잡아 `status: failed` 로 적는다(D32). 요청 밖으로 새면 INTERNAL 이 맞다.
    service.IngestFailed,
    # 연결의 `wait` 가 올리고 같은 연결의 `__exit__` 가 `Unavailable` 로 바꾼다 (D100).
    service._TimedOut,
}


def _subclasses(cls: type) -> set[type]:
    out = set()
    for sub in cls.__subclasses__():
        out |= {sub} | _subclasses(sub)
    return out


def _sillok_exceptions() -> set[type]:
    """`sillok` 이 정의한 예외 클래스 전부 — 모듈을 다 import 해서 모은다."""
    import importlib
    import pkgutil

    import sillok

    out = set()
    for info in pkgutil.iter_modules(sillok.__path__):
        module = importlib.import_module(f"sillok.{info.name}")
        out |= {
            obj for obj in vars(module).values()
            if isinstance(obj, type) and issubclass(obj, BaseException) and obj.__module__ == module.__name__
        }
    return out


def _instance(kind: type) -> BaseException:
    # 생성자 인자를 모르는 예외도 있다. classify 는 isinstance 와 str 만 본다.
    # `"x"` 를 못 받는 생성자는 TypeError 말고도 던진다(HTTPException 은 ValueError) — 무엇이든 __new__ 로 넘어간다.
    for build in _BUILDERS:
        if issubclass(kind, build[0]):
            return build[1](kind)
    try:
        return kind("x")
    except Exception:  # noqa: BLE001
        return kind.__new__(kind)


def _builders() -> list[tuple[type, Callable[[type], BaseException]]]:
    """`"x"` 로도 `__new__` 로도 만들 수 없는 예외의 생성법 — 건너뛰면 그 클래스의 분기가 검사 밖이다 (#159 7차 리뷰 실측)."""
    import pydantic_core

    return [
        (BaseExceptionGroup, lambda k: k("x", [Exception("x")]) if issubclass(k, ExceptionGroup) else k("x", [KeyboardInterrupt()])),
        (pydantic_core.ValidationError, lambda k: k.from_exception_data("x", [])),
        (pydantic_core.PydanticCustomError, lambda k: k("x", "x")),
        (pydantic_core.PydanticKnownError, lambda k: k("missing")),
    ]


_BUILDERS = _builders()


# 모든 sillok 모듈을 **먼저** import 한 뒤에 모은다 — `__subclasses__()` 는 import 된 것만 안다.
# 그러지 않으면 수집 순서에 따라 다른 모듈의 하위 클래스가 보이거나 안 보인다 (#159 5차 리뷰 실측).
SILLOK_EXCEPTIONS = _sillok_exceptions()
CONTRACT_KINDS = sorted(_subclasses(service.ContractFailure), key=lambda k: (k.__module__, k.__qualname__))


def test_every_service_exception_is_a_contract_failure_or_named_internal():
    """service 의 예외는 계약 예외이거나 `NOT_CONTRACT_FAILURES` 에 이유와 함께 있다 — 정하지 않은 예외가 없다."""
    service_exceptions = {k for k in SILLOK_EXCEPTIONS if k.__module__ == service.__name__} - {service.ContractFailure}
    contract = {k for k in CONTRACT_KINDS if k.__module__ == service.__name__}
    assert not contract & NOT_CONTRACT_FAILURES
    assert service_exceptions == contract | NOT_CONTRACT_FAILURES


def test_only_contract_failures_fold_off_internal():
    """classify 가 INTERNAL 이 아닌 코드로 접는 예외는 **전부** `ContractFailure` 의 하위 클래스다 (Grok 지적).

    HTTP 핸들러는 그 부모에만 걸려 있다 — 부모를 잇지 않은 예외(`IngestFailed` 등)에 classify 분기만 더하면
    MCP 는 그 코드, HTTP 는 포괄 핸들러의 INTERNAL 500 이다.
    sillok 밖 예외도 본다 — classify 맨 앞의 가드 **위**에 `ValueError` 분기를 끼우면 sillok 예외만 훑는 판은
    초록이었다 (#159 6차 리뷰 실측). 프로세스에 올라온 예외 클래스 전부(수백, 수 ms)를 훑는다.
    """
    strays, unbuildable = [], []
    for kind in SILLOK_EXCEPTIONS | _subclasses(BaseException):
        if issubclass(kind, service.ContractFailure):
            continue
        try:
            instance = _instance(kind)
        except Exception as exc:  # noqa: BLE001
            # 건너뛰지 않는다 — 만들 수 없는 클래스도 제 인자로는 classify 에 온다. `_builders` 에 생성법을 더한다.
            unbuildable.append(f"{kind.__module__}.{kind.__qualname__}: {type(exc).__name__}")
            continue
        if api.classify(instance)[0] != api.ErrorCode.INTERNAL:
            strays.append(f"{kind.__module__}.{kind.__qualname__}")
    assert sorted(strays) == []
    assert sorted(unbuildable) == []


@pytest.mark.parametrize("kind", CONTRACT_KINDS, ids=lambda k: k.__name__)
def test_every_contract_failure_folds_off_internal(kind):
    """부모를 이었는데 classify 에 분기가 없으면 두 얼굴 다 INTERNAL 이다 — 계약 예외라 해 놓고 500 을 낸다."""
    assert api.classify(_instance(kind))[0] != api.ErrorCode.INTERNAL


def test_http_has_one_handler_for_contract_failures():
    """HTTP 핸들러는 부모 하나다. 하위 클래스를 따로 걸면 목록이 다시 둘이 된다.

    **키 전체를 비교한다** — sillok 예외만 거르면 `ValueError` 같은 바깥 예외에 단 핸들러가 보이지 않고,
    그 예외는 HTTP 만 제 코드, MCP 는 INTERNAL 이다 (#159 5차 리뷰 실측). 나머지 넷은 프레임워크 기본과 포괄 핸들러다.
    """
    from fastapi.exceptions import RequestValidationError, WebSocketRequestValidationError
    from starlette.exceptions import HTTPException as StarletteHTTPException

    app = api.create_app(_config())
    assert set(app.exception_handlers) == {
        Exception, RequestValidationError, WebSocketRequestValidationError, StarletteHTTPException,
        service.ContractFailure,
    }


@pytest.mark.parametrize("kind", CONTRACT_KINDS, ids=lambda k: k.__name__)
def test_each_contract_failure_answers_its_code_over_http(kind):
    """하위 클래스가 **HTTP 응답으로도** 제 코드다 — 핸들러를 MRO 로 찾는지까지 본다."""
    app = api.create_app(_config())

    @app.get("/v1/_c3_probe")
    def probe() -> None:
        raise _instance(kind)

    code, message = api.classify(_instance(kind))
    r = TestClient(app, raise_server_exceptions=False).get("/v1/_c3_probe", headers={"host": "127.0.0.1:8080"})
    # 문구까지 본다 — 코드만 보면 라우트에 닿지 못한 404(`Not Found`)·게이트의 422 가 NOT_FOUND·VALIDATION 칸을 채운다 (리뷰 실측).
    assert r.json()["error"] == {"code": code, "message": message}, r.text


# --- GET 라우트의 서명은 service 의 *_KEYS 다 (2026-12-19 코드 품질 검토 C4) --------------
#
# GET 은 질의 인자를 FastAPI 서명으로 받는다. `_query(request, KEYS)` 가 KEYS 밖을 거절하지만, **서명에서 빠진** 이름은
# 거절되지 않고 조용히 버려진다 — `module` 을 서명에서 지운 주입에서 1450 개 중 우연히 걸린 하나만 울었다(실측).
# 경로마다 KEYS 를 적는다. 새 GET 라우트가 이 표에 없으면 운다.
GET_ROUTE_KEYS = {
    "/v1/stats/events": service.EVENT_STATS_KEYS,
    "/v1/status": service.KB_STATUS_KEYS,
    "/v1/events/{event_id}": service.GET_EVENT_KEYS,
    "/v1/files": service.GET_FILE_KEYS,
}


def test_get_route_query_parameters_are_the_service_keys():
    from fastapi.routing import APIRoute

    app = api.create_app(_config())
    gets = {
        route.path: route for route in app.routes
        if isinstance(route, APIRoute) and "GET" in route.methods and route.path.startswith("/v1/")
    }
    assert set(gets) == set(GET_ROUTE_KEYS)
    for path, route in gets.items():
        # 질의 키는 `alias` 다 — `name` 은 파이썬 인자 이름이라 `alias="projct"` 같은 어긋남을 못 본다 (리뷰 실측).
        declared = {param.alias for param in route.dependant.query_params}
        assert declared == GET_ROUTE_KEYS[path], path


# --- ingest 의 `force` (D89 ④) ------------------------------------------------


@pytest.mark.parametrize("value", ["true", 1, 0, [], {}])
def test_ingest_force_must_be_boolean(monkeypatch, value):
    """불리언도 `null` 도 아니면 고정 문구의 VALIDATION 이다 — Service 에 닿지 않는다."""
    ran = []
    monkeypatch.setattr(service, "ingest", lambda *a, **k: ran.append(k) or {})
    r = _client(project="t_api").post("/v1/ingest", json={"project": "t_api", "force": value})
    assert r.status_code == 422
    assert r.json()["error"] == {"code": "VALIDATION", "message": "force must be a boolean (D89)"}
    assert ran == []


@pytest.mark.parametrize(("body", "force"), [({}, False), ({"force": None}, False), ({"force": False}, False), ({"force": True}, True)])
def test_ingest_force_reaches_the_service(monkeypatch, body, force):
    """`null` 은 없는 것이다 (D89 ④). HTTP 얼굴은 자동 색인이 아니다."""
    seen = []
    monkeypatch.setattr(service, "ingest", lambda *a, **k: seen.append(k) or {"status": "ok"})
    r = _client(project="t_api").post("/v1/ingest", json={"project": "t_api", **body})
    assert r.status_code == 200, r.text
    assert [(k.get("force"), k.get("auto", False)) for k in seen] == [(force, False)]


def test_ingest_checks_the_label_before_force(monkeypatch):
    """거절 순서는 모르는 키 → workspace → project 형식 → 라벨 → `force` 다 (D89 ④)."""
    monkeypatch.setattr(service, "ingest", lambda *a, **k: pytest.fail("Service 에 닿았다"))
    client = _client(project="t_api")
    r = client.post("/v1/ingest", json={"project": "t_other", "force": "x"})
    assert r.json()["error"]["message"] == service.LABEL_MISMATCH_MESSAGE
    r = client.post("/v1/ingest", json={"project": "has/slash", "force": "x"})
    assert "project" in r.json()["error"]["message"]
    r = client.post("/v1/ingest", json={"project": "t_api", "force": "x", "workpace": "."})
    assert "workpace" in r.json()["error"]["message"]
