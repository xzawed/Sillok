"""8단계 MCP 표면 (D42–D46). **DB 가 필요 없다.**

여기서 보는 것은 도구 목록·스키마·봉투·경로다. 실제 데이터로 두 얼굴을 대조하는 것은
`tests/test_mcp_db.py` 가 한다 (D46).

**클라이언트 SDK 를 쓰지 않고 JSON-RPC 를 그대로 때린다.** 전선 위의 모양이 계약이라서다.
`Host` 를 바꿔 보내는 이유는 D67 에 적혀 있다 — 로컬 모드의 HostGate 는 루프백 Host 만 받는다.
검사가 막히면 게이트를 끄지 말고 헤더를 고친다.
"""

from __future__ import annotations

import json
import logging
import queue
import re
import subprocess
import sys
import threading
import time
from datetime import datetime
from importlib.metadata import version as metadata_version

import anyio
import pytest
from fastapi.testclient import TestClient

from sillok import api, mcp_server, service
from sillok.config import Config

import mcpwire
from mcpwire import ERAS, HANDSHAKE, HANDSHAKE_VERSIONS, MODERN, MODERN_VERSIONS

DEAD_DSN = "postgresql://sillok:x@127.0.0.1:1/sillok"

# D67: 로컬 모드의 게이트가 받는 루프백 주소다 (D16 의 주소이기도 하다).
# TestClient 의 기본 Host 는 `testserver` 라 막힌다 — 보호를 끄지 말고 헤더를 고친다.
HEADERS = {
    "Content-Type": "application/json",
    "Accept": "application/json, text/event-stream",
    "Host": "127.0.0.1:8080",
}

# 이름은 docs/service-and-mcp.md 의 MCP 도구 절이 소유한다(plan.md §5 의 표는 사본). 여기서 발명하지 않는다.
TOOL_NAMES = [
    "search_docs",
    "search_events",
    "get_event",
    "get_file",
    "save_event",
    "save_doc",
    "event_stats",
    "kb_status",
]


def _config(**overrides) -> Config:
    base = dict(
        database_url=DEAD_DSN,
        host="127.0.0.1",
        port=8080,
        workspace=".",
        bearer_token="",
    )
    base.update(overrides)
    return Config(**base)


@pytest.fixture
def client(request):
    overrides = getattr(request, "param", {})
    with TestClient(api.create_app(_config(**overrides))) as c:
        yield c


def rpc(client: TestClient, method: str, params: dict | None = None, path: str = "/mcp"):
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}
    return client.post(path, json=body, headers=HEADERS)


def tools(client: TestClient) -> dict[str, dict]:
    result = rpc(client, "tools/list").json()["result"]
    return {t["name"]: t for t in result["tools"]}


def call(client: TestClient, name: str, arguments: dict | None = None) -> dict:
    """도구를 부르고 **봉투를 돌려준다.** 실패도 정상 결과여야 한다 (D44)."""
    response = rpc(client, "tools/call", {"name": name, "arguments": arguments or {}})
    assert response.status_code == 200, response.text
    result = response.json()["result"]
    assert result.get("isError") is False, result
    contents = result["content"]
    assert len(contents) == 1 and contents[0]["type"] == "text", contents
    return json.loads(contents[0]["text"])


# --- 신원 (initialize) -------------------------------------------------------


def test_initialize_reports_a_real_version(client):
    """`serverInfo.version` 이 비어 있지 않고 패키지 메타데이터와 같다.

    SDK 는 `version` 을 넘기지 않으면 빈 문자열을 쓴다. initialize 의 serverInfo 는
    에이전트가 보는 유일한 신원 표면이라, 빈 값이면 클라이언트에 신원이 없는 서버로 간다.
    문자열을 소스에 박아 잠그지 않는다 — 그러면 pyproject 와 갈라지는 사본이 하나 더 는다.
    """
    installed = metadata_version("sillok")
    result = rpc(client, "initialize", {
        "protocolVersion": "2024-11-05",
        "capabilities": {},
        "clientInfo": {"name": "test", "version": "1"},
    }).json()["result"]

    assert result["serverInfo"]["version"] == installed
    assert result["serverInfo"]["version"] != ""


def test_the_instructions_agree_with_the_service(client):
    """D109 · D110. 안내문이 적은 도구 · 필드 · 값은 있는 것 그대로다 — 갈라지면 모델이 적힌 대로 불러도 거절당한다.
    모델이 그 말대로 찾고 남기는지는 여기서 재지 않는다. 고치면 D109 · D110 의 상황으로 손으로 다시 잰다."""
    text = mcp_server.INSTRUCTIONS
    names = set(re.findall(r"(?<![A-Za-z_])[a-z][a-z0-9_]*(?![A-Za-z0-9_])", text))  # 글에 적힌 영어 소문자 낱말 전부
    assert {"save_event", "search_events", "search_docs", "root_cause", "resolution"} <= names
    # D110 ②. 이 말이 없던 시안은 검색 대부분에서 `project` 를 빼 진짜 서버가 거절했다.
    assert "모든 호출에 project" in text
    known = service.SAVE_EVENT_KEYS | set(tools(client)) | service.KINDS | service.RESULTS | service.SOURCES
    assert names <= known | {"origin"}, names - known
    assert re.findall(r"[A-Z][A-Z0-9_]{3,}", text) == ["SILLOK_PROJECT"]
    required = re.search(r"^필수: (.*)$", text, re.M)[1]
    assert tuple(re.findall(r"([a-z_]+)(?:\([^)]*\))?(?:, |\.$)", required)) == service.REQUIRED_FIELDS
    for field, allowed in (("kind", service.KINDS), ("result", service.RESULTS)):
        assert set(re.search(rf"\b{field}\(([a-z|]+)\)", text)[1].split("|")) == allowed, field
    assert f"summary({service.SUMMARY_MAX}자까지)" in text
    assert re.search(r"source 는 (\w+)", text)[1] in service.SOURCES
    example = re.search(r"예 (\S+)\)", text)[1]
    assert datetime.fromisoformat(example).utcoffset() is not None


def test_the_instructions_stay_short():
    """D109 ②. 세션마다 모델의 컨텍스트에 실린다. Claude Code 는 4,096자 뒤를 자른다."""
    assert 0 < len(mcp_server.INSTRUCTIONS) <= 1000


# --- 목록과 스키마 (D42) -----------------------------------------------------


def test_exactly_eight_tools(client):
    """도구는 여덟뿐이다. resources·prompts 를 v1 에 만들지 않는다."""
    assert sorted(tools(client)) == sorted(TOOL_NAMES)


def test_no_tool_declares_a_required_argument(client):
    """**전부 선택이다** (D42).

    필수로 선언하면 SDK 가 도구를 부르기도 전에 거절하고, 모델은 계약이 약속한
    거절 문구 대신 pydantic 문구를 받는다.
    """
    for name, tool in tools(client).items():
        assert not tool["inputSchema"].get("required"), name


def test_save_event_offers_every_required_field(client):
    """스키마와 Service 가 갈라지지 않게 묶는다 — 필드 목록이 두 벌인 값을 치르는 자리다."""
    properties = tools(client)["save_event"]["inputSchema"]["properties"]
    for field in service.REQUIRED_FIELDS:
        assert field in properties, field


def test_descriptions_stay_short(client):
    """길면 모델이 도구를 안 고른다 (service-and-mcp.md)."""
    for name, tool in tools(client).items():
        assert 0 < len(tool.get("description", "")) <= 40, (name, tool.get("description"))


# --- 봉투 (D44) --------------------------------------------------------------


def test_missing_fields_come_back_as_the_service_message(client):
    """계약이 약속한 문장이다 — `필드 없으면 에러 메시지를 그대로 돌려줌`.

    스키마가 필수를 선언하면 이 검사가 붉어진다: 모델이 pydantic 문구를 받게 되기 때문이다.
    """
    body = call(client, "save_event")
    assert body["ok"] is False
    assert body["error"]["code"] == "VALIDATION"
    assert body["error"]["message"].startswith("missing required field")


def test_validation_failures_are_normal_results(client):
    """`VALIDATION`·`NOT_FOUND`·`CONFLICT` 를 프로토콜 오류로 접지 않는다 (D44)."""
    assert call(client, "get_event", {"project": "t_sillok"})["error"] == {
        "code": "VALIDATION",
        "message": "event_id must be an integer",
    }
    assert call(client, "get_file", {"project": "t_sillok", "path": "x", "offset": -1})["error"][
        "code"
    ] == "VALIDATION"


def test_a_dead_database_is_unavailable_with_the_fixed_message(client):
    """드라이버의 문구는 호스트와 DSN 조각을 품는다. MCP 얼굴에도 같은 고정 장치가 걸린다 (D21 · D100)."""
    body = call(client, "kb_status", {"project": "t_sillok"})
    assert body == {"ok": False, "error": {"code": "UNAVAILABLE", "message": service.UNREACHABLE_MESSAGE}}


def test_the_envelope_is_the_only_shape(client):
    """`structuredContent` 를 함께 내보내지 않는다 — 두 모양은 두 계약이 된다 (D44)."""
    result = rpc(
        client, "tools/call", {"name": "kb_status", "arguments": {"project": "t_sillok"}}
    ).json()["result"]
    assert "structuredContent" not in result or result["structuredContent"] is None


# --- 타입이 걸린 두 자리 (D42) ---------------------------------------------------
# D42 는 검증 계층이 하나라고 하면서 둘을 예외로 적었다 — SDK 가 넓혀 받는 것과 거절하는 것.
# 문서가 SDK 의 동작을 현재형으로 적었으므로 SDK 를 올리면 그 문장이 거짓이 될 수 있다 (2026-12-08 PR #81 의 교훈).
# 그래서 Service 가 **실제로 받는 값**을 전선 위에서 잰다. DB 없이 돈다.

_SEEN = {
    "search_docs": lambda args: args[1]["top_k"],
    "get_event": lambda args: args[1],
    "save_event": lambda args: args[1]["payload"],
}


@pytest.mark.parametrize(
    ("tool", "arguments", "seen"),
    [
        ("search_docs", {"project": "t_sillok", "query": "q", "top_k": "8"}, 8),
        ("search_docs", {"project": "t_sillok", "query": "q", "top_k": True}, 1),
        ("search_docs", {"project": "t_sillok", "query": "q", "top_k": False}, 0),
        ("search_docs", {"project": "t_sillok", "query": "q", "top_k": 5.0}, 5),
        ("get_event", {"project": "t_sillok", "event_id": True}, 1),
        ("save_event", {"payload": '{"a": 1}'}, {"a": 1}),
    ],
)
def test_the_sdk_widens_what_d42_lists_before_the_service_sees_it(
    monkeypatch, client, tool, arguments, seen
):
    """HTTP 얼굴은 같은 글자를 `VALIDATION` 으로 거절한다 — POST 본문은 Service 가(정수 자리의 bool 도, bool 가드),
    `get_event` 의 경로 값 `true` 는 FastAPI 가 먼저 (tests/test_api.py 가 GET 쪽을 잰다).

    **값과 형을 함께 본다.** `True == 1` 이라 값만 보면 넓히지 않고 그대로 넘겨도 초록이다.
    """
    received: list[tuple] = []
    monkeypatch.setattr(service, tool, lambda *args, **kwargs: received.append(args) or {})
    assert call(client, tool, arguments)["ok"] is True
    assert len(received) == 1
    got = _SEEN[tool](received[0])
    assert (type(got), got) == (type(seen), seen)


@pytest.mark.parametrize(
    "arguments",
    [
        {"project": "t_sillok", "query": "q", "top_k": 5.5},
        {"project": "t_sillok", "query": 5},
    ],
)
def test_the_sdk_refuses_a_wrong_type_with_a_result_that_is_not_the_envelope(
    monkeypatch, client, arguments
):
    """D42 의 첫 예외다. 거절은 도구 실행 전이고, 결과는 `isError` 이며 본문은 봉투가 아니다."""
    received: list[tuple] = []
    monkeypatch.setattr(service, "search_docs", lambda *args, **kwargs: received.append(args) or {})
    result = rpc(client, "tools/call", {"name": "search_docs", "arguments": arguments}).json()["result"]
    assert received == []
    assert result["isError"] is True
    with pytest.raises(ValueError):
        json.loads(result["content"][0]["text"])


# --- 경로와 게이트 (D43) ------------------------------------------------------


def test_both_paths_are_the_same_handler(client):
    for path in ("/mcp", "/mcp/"):
        response = rpc(client, "tools/list", path=path)
        assert response.status_code == 200, path
        assert len(response.json()["result"]["tools"]) == len(TOOL_NAMES)


@pytest.mark.parametrize("method", ["GET", "DELETE", "PUT"])
def test_only_post_reaches_the_transport(client, method):
    """D43 은 `POST /mcp` 라고만 했다. GET 은 SSE 를 열고 DELETE 는 세션을 끝내는데

    우리는 세션을 두지 않고 요청-응답만 쓴다 — 열어 두면 계약에 없는 표면이 는다.
    다른 메서드는 이 앱의 405 를 D21 이 접어 봉투로 내보낸다.
    """
    response = client.request(method, "/mcp", headers=HEADERS)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION"


def test_below_mcp_is_this_app_not_the_sdk(client):
    """마운트했다면 여기서 SDK 의 맨 `Not Found` 가 나온다 (D43)."""
    response = client.get("/mcp/nope", headers=HEADERS)
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


def test_v1_routes_keep_their_envelope(client):
    """뿌리에 마운트했다면 없는 경로가 SDK 로 흘러 봉투를 잃는다 (D43)."""
    response = client.get("/v1/nope", headers=HEADERS)
    assert response.status_code == 404
    assert response.json() == {
        "ok": False,
        "error": {"code": "NOT_FOUND", "message": "Not Found"},
    }


@pytest.mark.parametrize("client", [{"bearer_token": "secret-token"}], indirect=True)
def test_the_bearer_gate_covers_mcp(client):
    """D7 게이트는 앱 미들웨어라 `/mcp` 도 덮는다. 라우트 의존성으로 옮기면 여기서 붉어진다."""
    response = rpc(client, "tools/list")
    assert response.status_code == 401
    assert response.json()["error"] == {"code": "UNAUTHORIZED", "message": "bearer required"}


def test_local_mode_refuses_a_foreign_host_on_mcp_with_the_envelope():
    """로컬 모드의 리바인딩 보호는 앱 게이트가 먼저 낸다 (D67) — SDK 의 평문 421 이 아니다.

    검사가 막히면 보호를 끄지 말고 헤더를 고친다 (D43 그대로).
    """
    with TestClient(api.create_app(_config())) as c:
        response = c.post(
            "/mcp",
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
            headers={k: v for k, v in HEADERS.items() if k != "Host"},
        )
    assert response.status_code == 422
    assert response.json() == {
        "ok": False,
        "error": {"code": "VALIDATION", "message": "host not allowed"},
    }


def test_exposure_mode_serves_mcp_behind_a_real_hostname():
    """토큰이 있으면 Bearer 가 경계다 (D67). SDK 의 루프백 목록을 남기면 맞는 토큰에도 421 이었다."""
    cfg = _config(bearer_token="secret-token")
    with TestClient(api.create_app(cfg), base_url="http://sillok.example.com") as c:
        headers = {k: v for k, v in HEADERS.items() if k != "Host"}
        headers["Origin"] = "https://agent.example.com"
        refused = c.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
                         headers=headers)
        headers["Authorization"] = "Bearer secret-token"
        served = c.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
                        headers=headers)
    assert refused.status_code == 401
    assert served.status_code == 200, served.text
    assert {t["name"] for t in served.json()["result"]["tools"]} == set(TOOL_NAMES)


# --- 두 얼굴이 같은 것을 탄다 (D46) -------------------------------------------


def test_tools_call_the_service_in_process(monkeypatch, client):
    """HTTP 루프백을 만들면 `같은 함수를 탄다`는 D6·D19 의 문장이 거짓이 된다."""
    seen: dict[str, object] = {}

    def _fake_status(dsn, project):
        seen["args"] = (dsn, project)
        return {"documents": 1}

    monkeypatch.setattr(service, "kb_status", _fake_status)
    assert call(client, "kb_status", {"project": "t_sillok"}) == {
        "ok": True,
        "data": {"documents": 1},
    }
    assert seen["args"] == (DEAD_DSN, "t_sillok")


def test_both_faces_fold_failures_with_the_same_mapping(client):
    """매핑이 두 벌이면 한쪽만 고쳐지는 날이 온다 (D46)."""
    for exc, expected in (
        (service.ValidationFailed("나쁜 인자"), ("VALIDATION", "나쁜 인자")),
        (service.NotFound(service.NOT_FOUND_EVENT), ("NOT_FOUND", service.NOT_FOUND_EVENT)),
        (service.BaseHashMismatch("무시된다"), ("CONFLICT", service.BASE_HASH_MESSAGE)),
        (service.IngestLocked("무시된다"), ("CONFLICT", service.LOCKED_MESSAGE)),
        (service.Busy("자리 32 개가 다 찼다"), ("BUSY", service.BUSY_MESSAGE)),  # D82
        (service.Unavailable(service.LOST_MESSAGE, "host db.internal"), ("UNAVAILABLE", service.LOST_MESSAGE)),  # D100
        (service.Unavailable("host db.internal"), ("UNAVAILABLE", service.LOST_MESSAGE)),
        (RuntimeError("postgresql://u:hunter2@h/db"), ("INTERNAL", "internal error")),
    ):
        code, message = api.classify(exc)
        body, status = api.envelope_error(code, message)
        assert (code, body["error"]["message"]) == expected
        assert status == api.STATUS_FOR_CODE[code]


def test_the_mcp_path_is_one_place(client):
    """경로를 두 곳에 적지 않는다 — 라우트도 이 상수에서 나온다 (D43)."""
    assert mcp_server.MCP_PATH == "/mcp"
    paths = {getattr(route, "path", None) for route in client.app.router.routes}
    assert {"/mcp", "/mcp/"} <= paths


_BAD_PROJECT = "t\x1bx"


@pytest.mark.parametrize(
    ("tool", "arguments"),
    [
        ("save_event", {"project": _BAD_PROJECT, "kind": "success", "title": "t", "summary": "s",
                        "occurred_at": "2026-01-01T00:00:00Z", "result": "success"}),
        ("event_stats", {"project": _BAD_PROJECT}),
        ("kb_status", {"project": _BAD_PROJECT}),
        ("search_events", {"project": _BAD_PROJECT, "query": "q"}),
        ("search_docs", {"project": _BAD_PROJECT, "query": "q"}),
        ("get_file", {"project": _BAD_PROJECT, "path": "docs/plan.md"}),
        ("save_doc", {"project": _BAD_PROJECT, "path": "docs/plan.md", "body": "x"}),
        ("get_event", {"project": _BAD_PROJECT, "event_id": 1}),
    ],
)
def test_a_control_character_project_is_validation_on_every_tool(client, tool, arguments):
    """D75 는 `normalize_project` 한 자리라 MCP 도구 여덟도 HTTP 와 같은 문구다 (D46). 죽은 DSN 이라 DB 에 닿으면 다른 답이다."""
    assert call(client, tool, arguments) == {
        "ok": False,
        "error": {"code": "VALIDATION", "message": "project must not contain control characters"},
    }


# --- Service 의 처리되지 않은 예외, MCP 얼굴 (D21 · D44 · D46) -----------------------
#
# 2026-12-20 까지는 질의 임베딩을 터뜨려 이 길을 쟀다. 임베딩이 없어진 뒤(D86)에도 길은 그대로라
# Service 함수 자체를 터뜨려 같은 세 주장을 잰다 — 고정 봉투, 로그 줄, 전문에 비밀이 없다.

# `sk-` 뒤를 16자 이상으로 늘리지 않는다 — 게이트의 키 모양 검사가 `tests/` 도 본다 (D56).
SERVICE_SECRET = "key=sk-live-hunter2 dsn=postgresql://u:pw@h/db"


def _break_search_docs(monkeypatch):
    def boom(*args, **kwargs):  # noqa: ARG001 - 서명만 같으면 된다
        raise RuntimeError(SERVICE_SECRET)

    monkeypatch.setattr(service, "search_docs", boom)


def test_an_unhandled_service_failure_is_a_normal_result_with_the_fixed_message(client, monkeypatch):
    """HTTP 얼굴과 **같은 봉투다** (D46). 프로토콜 오류로 접지 않는다 (D44).

    `_text` 가 `api.classify` 를 타므로 매핑은 한 벌이어야 한다. 도구 실패가
    JSON-RPC `error` 로 나가면 모델은 코드를 못 보고 같은 인자로 재시도한다.
    """
    _break_search_docs(monkeypatch)
    body = call(client, "search_docs", {"project": "t_sillok", "query": "검색"})
    assert body == {"ok": False, "error": {"code": "INTERNAL", "message": "internal error"}}


def test_an_unhandled_service_failure_is_logged_on_the_mcp_face(client, monkeypatch, caplog):
    """런북(`docs/operations.md`)이 MCP 로 부른 실패를 이 로그 줄로 찾게 한다 (감사 F002). 원래 예외가 실려야 한다."""
    _break_search_docs(monkeypatch)
    with caplog.at_level(logging.ERROR, logger="sillok.mcp_server"):
        call(client, "search_docs", {"project": "t_sillok", "query": "검색"})
    hits = [rec for rec in caplog.records if rec.getMessage() == "MCP 도구에서 처리되지 않은 예외"]
    assert len(hits) == 1, [rec.getMessage() for rec in caplog.records]
    assert hits[0].exc_info is not None and hits[0].exc_info[0] is RuntimeError


@pytest.mark.parametrize("era", ERAS)
def test_an_unhandled_service_failure_leaks_nothing_on_the_mcp_face(client, monkeypatch, era):
    """**전문 전체를 본다.** 위 검사의 `call()` 은 `result.content[0].text` 만 펼친다 —
    `isError`·프로토콜 `error`·둘째 `content`·`structuredContent` 는 안 본다.
    안쪽 봉투가 고정 문구인 채로 바깥이 비밀을 실을 수 있고, 그것이 다른 주장이다.

    먼저 **고정 봉투가 실제로 들어 있는지** 못 박는다. 그러지 않으면 다른 본문에도
    이 훑기가 통과한다 — 훑는 대상이 정해지지 않는다 (Grok 지적).
    2026-07-28 결과는 `_meta` 를 더 싣는다 — 그 껍데기도 같이 훑는다 (D73).
    """
    _break_search_docs(monkeypatch)
    params = {"name": "search_docs", "arguments": {"project": "t_sillok", "query": "검색"}}
    response = mcpwire.post(client, "tools/call", params, era)
    mcpwire.assert_era(response.json()["result"], era)
    raw = response.text

    assert '\\"code\\":\\"INTERNAL\\"' in raw, raw
    for secret in ("sk-live-hunter2", "postgresql://", "hunter2", "Traceback", "RuntimeError"):
        assert secret not in raw, raw


# --- 두 세대와 광고 (D73) ----------------------------------------------------
#
# `/mcp` 와 stdio 는 핸드셰이크 세대와 2026-07-28 을 다 섬긴다. 위의 약속(D42–D46·D67–D69)은
# 두 세대 모두에서 성립하고, 도구 말고는 아무것도 광고하지 않는다.

# D42–D46 이 `만들지 않는다` 고 한 표면과, 광고가 없으면 부를 까닭이 없는 메서드들.
# 핸드셰이크 세대에서는 HTTP 200 + JSON-RPC 오류, 2026-07-28 에서는 HTTP 404 + 같은 오류다.
#
# **모든 갈래가 허용 목록을 재는 것은 아니다** (두 리뷰의 고장 주입 실측).
# - 넷은 무엇으로도 붉어지지 않는다 — 2026-07-28 의 `logging/setLevel`·`resources/subscribe`·
#   `resources/unsubscribe` 와 핸드셰이크의 `subscriptions/listen` 은 그 세대에 없는 메서드라 SDK 의 세대 경계가
#   처리기와 상관없이 `Method not found` 를 낸다. "그 세대에서 없다" 를 잠글 뿐이다.
# - `resources/(un)subscribe`·`completion/complete`·`logging/setLevel` 은 `MCPServer` 가 처음부터 달지 않는다 —
#   고치기 전 코드로 되돌려도 초록이고, SDK 가 그 처리기를 달기 시작하면 운다(회귀 감시).
# 고치기 전으로 되돌리면 붉어지는 것은 나머지 열하나다(resources 셋·prompts 둘 × 두 세대 + 2026-07-28 listen).
NOT_SERVED = {
    "resources/list": {},
    "resources/templates/list": {},
    "resources/read": {"uri": "file:///etc/passwd"},
    "resources/subscribe": {"uri": "file:///etc/passwd"},
    "resources/unsubscribe": {"uri": "file:///etc/passwd"},
    "prompts/list": {},
    "prompts/get": {"name": "x"},
    # 매개변수가 맞아야 한다 — 빈 `{}` 는 처리기가 있어도 없어도 같은 -32602 라 아무것도 가르지 못한다.
    # 고치기 전에는 이 요청이 **끝나지 않는 스트림**을 열었다 (2026-12-08 실측, D73).
    "subscriptions/listen": {"notifications": {"toolsListChanged": True}},
    "completion/complete": {
        "ref": {"type": "ref/prompt", "name": "x"},
        "argument": {"name": "a", "value": "b"},
    },
    "logging/setLevel": {"level": "debug"},
}
METHOD_NOT_FOUND = -32601

# 열린 스트림은 `TestClient` 를 끝없이 붙잡는다 — 요청 스레드가 막히고, 정리가 그 스레드를 기다리고,
# 프로세스 종료가 다시 기다린다(스레드 풀로 감싸 본 시행이 스위트를 멈췄다, 고장 주입 실측).
# 그래서 이 검사만은 앱을 새로 만들어 **ASGI 로 직접** 부르고 anyio 의 시간 제한 안에 둔다.
# 시간이 다하면 요청이 취소되어 회귀가 멈춤이 아니라 실패로 끝난다.
_ANSWER_WITHIN = 30


async def _asgi_post(app, method: str, params: dict, era: str, *, accept: str | None = None):
    """`TestClient` 없이 한 요청을 보낸다. (상태코드, 본문) 을 돌려준다 — 본문은 JSON 이거나, 비었으면 None."""
    body = json.dumps(mcpwire.message(method, params, era), ensure_ascii=False).encode("utf-8")
    wire_headers = mcpwire.headers(method, params, era)
    if accept is not None:
        wire_headers["Accept"] = accept
    raw_headers = [(k.lower().encode("latin-1"), v.encode("latin-1")) for k, v in wire_headers.items()]
    raw_headers.append((b"content-length", str(len(body)).encode("ascii")))
    scope = {
        "type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "POST",
        "scheme": "http", "path": "/mcp", "raw_path": b"/mcp", "root_path": "", "query_string": b"",
        "headers": raw_headers, "client": ("127.0.0.1", 50000), "server": ("127.0.0.1", 8080),
    }
    delivered = False

    async def receive():
        nonlocal delivered
        if not delivered:
            delivered = True
            return {"type": "http.request", "body": body, "more_body": False}
        await anyio.sleep_forever()  # 연결 끊김을 기다리는 쪽은 취소될 때까지 기다린다

    status: list[int] = []
    chunks: list[bytes] = []

    async def send(message):
        if message["type"] == "http.response.start":
            status.append(message["status"])
        elif message["type"] == "http.response.body":
            chunks.append(message.get("body", b""))

    with anyio.move_on_after(_ANSWER_WITHIN) as waited:
        await app(scope, receive, send)
    if waited.cancelled_caught:
        pytest.fail(f"{era} {method}: {_ANSWER_WITHIN}초 안에 끝나지 않았다 — 스트림이 열렸다 "
                    f"(상태 {status}, 받은 것 {b''.join(chunks)[:200]!r})")
    raw = b"".join(chunks)
    return status[0], (json.loads(raw) if raw else None)

# 광고는 이것 하나다. `listChanged` 는 false — 도구 여덟은 바뀌지 않고 서버가 먼저 보낼 것이 없다 (D43).
# **원본 그대로 비교한다** — 빈 `experimental` 도 걷지 않는다. 문서가 이 모양을 적는다.
# 빈 값을 걷던 판은 `mcp 2.1.1` 의 빈 `experimental` 을 못 봤고, 2.3.0 이 그것을 뺐을 때 문서 문장만 거짓이 됐다 (리뷰 실측).
# SDK 를 올려 모양이 바뀌면 여기서 운다 — 그때 문서와 함께 다시 잰다.
TOOLS_ONLY = {"tools": {"listChanged": False}}


def test_the_eras_d73_names_are_the_eras_the_sdk_speaks():
    """SDK 를 올려 세대가 늘거나 줄면 여기서 운다.

    새 세대는 SDK 가 헤더 하나로 데려온다 — 우리 코드는 한 줄도 바뀌지 않는다.
    그래서 목록을 대조한다. 울면 D73 ②·③ 이 그 세대에서 성립하는지 재고 `mcpwire` 의 목록을 고친다.
    """
    from mcp_types.version import HANDSHAKE_PROTOCOL_VERSIONS, MODERN_PROTOCOL_VERSIONS

    assert tuple(HANDSHAKE_PROTOCOL_VERSIONS) == HANDSHAKE_VERSIONS
    assert tuple(MODERN_PROTOCOL_VERSIONS) == MODERN_VERSIONS


@pytest.mark.parametrize("version", HANDSHAKE_VERSIONS)
def test_initialize_advertises_tools_only(client, version):
    """핸드셰이크 세대의 광고 (D73 ③). SDK 기본값은 `prompts`·`resources` 까지 광고했다."""
    response = rpc(client, "initialize", {
        "protocolVersion": version,
        "capabilities": {},
        "clientInfo": {"name": "test", "version": "1"},
    })
    result = mcpwire.result(response, HANDSHAKE)
    assert result["protocolVersion"] == version  # 그 세대로 협상됐다는 증거
    assert result["capabilities"] == TOOLS_ONLY
    assert result["instructions"] == mcp_server.INSTRUCTIONS  # D109


@pytest.mark.parametrize("version", MODERN_VERSIONS)
def test_discover_advertises_tools_only(client, version):
    """2026-07-28 의 광고 (D73 ③). SDK 기본값은 세 표면 모두 `listChanged: true` 에
    `resources.subscribe: true` 였다 — `resources/subscribe` 는 그때도 없는 메서드였다."""
    result = mcpwire.result(mcpwire.post(client, "server/discover", {}, version), version)
    assert result["supportedVersions"] == list(MODERN_VERSIONS)
    assert result["capabilities"] == TOOLS_ONLY
    assert result["instructions"] == mcp_server.INSTRUCTIONS  # D109


@pytest.mark.parametrize("method", sorted(NOT_SERVED))
@pytest.mark.parametrize("era", ERAS)
def test_methods_v1_does_not_make_are_not_found(era, method):
    """resources·prompts·구독은 **없는 메서드**다 (D42–D46 · D73 ③). 빈 목록으로 답하지 않는다.

    **대조군을 같은 자리에서 부른다.** 서버가 무엇에나 `Method not found` 를 내도 이 검사는 초록이다 —
    같은 세대·같은 클라이언트로 `tools/list` 가 도구 여덟을 돌려주는지 먼저 본다.
    """
    app = api.create_app(_config())

    async def both():
        async with app.router.lifespan_context(app):  # MCP 세션 관리자가 여기서 돈다 (api.create_app)
            return (
                await _asgi_post(app, "tools/list", {}, era),
                await _asgi_post(app, method, NOT_SERVED[method], era),
            )

    (listed_status, listed), (status, body) = anyio.run(both)
    assert listed_status == 200, listed
    mcpwire.assert_era(listed["result"], era)
    assert sorted(t["name"] for t in listed["result"]["tools"]) == sorted(TOOL_NAMES)

    assert status == (200 if era == HANDSHAKE else 404), body
    assert body["error"]["code"] == METHOD_NOT_FOUND, body


# --- SDK 가 처리기보다 먼저 서는 검사 (D73) ----------------------------------
#
# D73 이 잠그는 것은 **처리기가 없다** 이지 오류 번호가 아니다. 그래도 문서가 적은 앞단 검사는 하나하나 잠근다 —
# 문서가 "전부 Method not found" 라고 적었다가 리뷰 세 판에 차례로 뒤집혔다. SDK 를 올려 순서가 바뀌면 여기서 운다.
# 이 검사들은 허용 목록을 재지 않는다(처리기를 되살려도 같은 오류다). 허용 목록은 위의 갈래들이 잰다.

# 처리기를 찾기 전에 SDK 가 `requestState` 를 보는 메서드. 셋째는 우리가 섬기는 도구다.
_STATE_CARRIERS = {
    "resources/read": NOT_SERVED["resources/read"],
    "prompts/get": NOT_SERVED["prompts/get"],
    "tools/call": {"name": "kb_status", "arguments": {"project": "t_sillok"}},
}


@pytest.mark.parametrize("method", sorted(_STATE_CARRIERS))
@pytest.mark.parametrize("era", ERAS)
def test_request_state_is_checked_before_any_handler(client, era, method):
    """틀린 `requestState` 는 처리기 전에 `-32602` 다. 같은 요청에서 그 필드만 빼면
    없는 둘은 `Method not found`(위), `tools/call` 은 봉투다(위)."""
    params = dict(_STATE_CARRIERS[method], requestState="garbage")
    response = mcpwire.post(client, method, params, era)
    assert response.status_code == (200 if era == HANDSHAKE else 400)
    body = response.json()
    assert "result" not in body
    assert body["error"] == {
        "code": -32602,
        "message": "Invalid or expired requestState",
        "data": {"reason": "invalid_request_state"},
    }


@pytest.mark.parametrize("method", ["resources/read", "prompts/get"])
@pytest.mark.parametrize("era", ERAS)
def test_parameter_shape_is_checked_before_the_missing_method(client, era, method):
    """**그 세대** 명세의 메서드는 처리기가 없어도 매개변수 모양부터 본다 (SDK 러너의 `Pinned compat`).

    그 세대에 없는 메서드는 모양을 보지 않고 `Method not found` 다(2026-07-28 의 `resources/subscribe {}`).
    `NOT_SERVED` 의 빈 `{}` 갈래는 모양이 맞아 처리기 조회까지 가서 `Method not found` 다.
    """
    response = mcpwire.post(client, method, {}, era)
    assert response.status_code == (200 if era == HANDSHAKE else 400)
    body = response.json()
    assert "result" not in body
    assert body["error"]["code"] == -32602
    assert body["error"]["message"] == "Invalid request parameters"


# (메서드, Accept) → 2026-07-28 의 기대 상태. 그 세대의 406 은 본문이 없다.
_ACCEPT_CASES = [
    ("subscriptions/listen", "application/json", 406),
    ("subscriptions/listen", "text/event-stream", 406),  # listen 은 둘 다 받아야 한다
    ("tools/list", "text/event-stream", 406),
    ("tools/list", "application/json", 200),  # 대조군: 같은 세대가 맞는 Accept 로는 답한다
]


@pytest.mark.parametrize(("method", "accept", "expected"), _ACCEPT_CASES)
def test_a_failed_accept_is_a_bodyless_406_on_the_modern_era(method, accept, expected):
    """`Accept` 협상은 SDK 전송층의 것이고 처리기보다 앞이다 (D73).

    ASGI 로 직접 부르는 것은 시간 제한 때문이다 — 고장이 나면 이 요청이 스트림을 열 수 있다.
    """
    app = api.create_app(_config())
    params = NOT_SERVED.get(method, {})

    async def once():
        async with app.router.lifespan_context(app):
            return await _asgi_post(app, method, params, MODERN, accept=accept)

    status, body = anyio.run(once)
    assert status == expected, body
    if expected == 406:
        assert body is None
    else:
        mcpwire.assert_era(body["result"], MODERN)


# (세대, Content-Type) → 기대. SDK 는 앞자리 `application/json` 만 본다 — 그 뒤는 세대마다 다르다 (재검토 실측).
_CONTENT_TYPE_CASES = [
    (HANDSHAKE, "text/plain", "plain 400"),
    (MODERN, "text/plain", "plain 400"),
    (HANDSHAKE, "application/jsonx", "json-rpc 415"),
    (HANDSHAKE, "APPLICATION/JSON", "json-rpc 415"),
    (MODERN, "application/jsonx", "served"),
    (MODERN, "APPLICATION/JSON", "served"),
    (HANDSHAKE, "application/json; charset=utf-8", "served"),  # 대조군
]


@pytest.mark.parametrize(("era", "content_type", "expected"), _CONTENT_TYPE_CASES)
def test_the_mcp_content_type_is_the_sdks(client, era, content_type, expected):
    """`/mcp` 의 미디어 타입은 SDK 전송층이 본다 — 봉투가 아니다 (D67 이 맡기고 D73 이 세대별로 잰다)."""
    wire = mcpwire.headers("tools/list", {}, era)
    wire["Content-Type"] = content_type
    response = mcpwire.post(client, "tools/list", {}, era, headers=wire)
    if expected == "plain 400":
        assert response.status_code == 400
        assert response.text == "Invalid Content-Type header"
    elif expected == "json-rpc 415":
        assert response.status_code == 415
        assert response.json()["error"]["code"] == -32600
    else:
        mcpwire.result(response, era)


def test_ping_stays_on_the_handshake_era(client):
    """`ping` 은 허용 목록에 있다 — 표면이 아니라 핸드셰이크 세대의 생존 확인이다 (D73 ③).
    2026-07-28 은 SDK 가 이미 `ping` 을 없앴다. 그쪽은 이 검사가 보지 않는다."""
    assert mcpwire.result(mcpwire.post(client, "ping", {}, HANDSHAKE), HANDSHAKE) == {}


@pytest.mark.parametrize("era", ERAS)
def test_tool_results_are_one_envelope_on_both_eras(client, era):
    """D44 가 두 세대에서 같다. 2026-07-28 이 더하는 것은 껍데기(`resultType`·`_meta`)뿐이다."""
    params = {"name": "kb_status", "arguments": {"project": "t_sillok"}}
    result = mcpwire.result(mcpwire.post(client, "tools/call", params, era), era)
    assert result["isError"] is False
    assert result.get("structuredContent") is None
    assert len(result["content"]) == 1 and result["content"][0]["type"] == "text"
    assert json.loads(result["content"][0]["text"]) == {
        "ok": False,
        "error": {"code": "UNAVAILABLE", "message": service.UNREACHABLE_MESSAGE},
    }


@pytest.mark.parametrize("era", ERAS)
def test_unknown_keys_are_refused_on_both_eras(client, era):
    """D69 가 두 세대에서 같다 — 선언 밖 인자는 Service 에 닿기 전에 같은 봉투로 거절된다."""
    params = {"name": "kb_status", "arguments": {"projet": "sillok"}}
    result = mcpwire.result(mcpwire.post(client, "tools/call", params, era), era)
    assert json.loads(result["content"][0]["text"]) == {
        "ok": False,
        "error": {"code": "VALIDATION", "message": "unknown field: projet"},
    }


def test_the_local_gate_covers_the_modern_era(client):
    """D67 의 게이트는 앱 미들웨어라 SDK 가 세대를 가르기 전에 선다.

    **대조군이 먼저다.** 같은 요청이 루프백 `Host` 로는 2026-07-28 결과를 내야 한다 —
    그러지 않으면 요청이 옛 길로 새도 이 검사는 초록이다(리뷰의 고장 주입).
    """
    mcpwire.result(mcpwire.post(client, "tools/list", {}, MODERN), MODERN)

    response = mcpwire.post(client, "tools/list", {}, MODERN, headers={"Host": "evil.example:8080"})
    assert response.status_code == 422
    assert response.json() == {
        "ok": False,
        "error": {"code": "VALIDATION", "message": "host not allowed"},
    }
    response = mcpwire.post(
        client, "tools/list", {}, MODERN, headers={"Origin": "https://evil.example"}
    )
    assert response.status_code == 422
    assert response.json() == {
        "ok": False,
        "error": {"code": "VALIDATION", "message": "origin not allowed"},
    }


@pytest.mark.parametrize("client", [{"bearer_token": "secret-token"}], indirect=True)
def test_the_bearer_gate_covers_the_modern_era(client):
    """대조군: 맞는 토큰이면 같은 요청이 2026-07-28 결과를 낸다."""
    served = mcpwire.post(
        client, "tools/list", {}, MODERN, headers={"Authorization": "Bearer secret-token"}
    )
    mcpwire.result(served, MODERN)

    response = mcpwire.post(client, "tools/list", {}, MODERN)
    assert response.status_code == 401
    assert response.json()["error"] == {"code": "UNAUTHORIZED", "message": "bearer required"}


def test_the_body_ceiling_covers_the_modern_era(client):
    """D68 의 4 MiB 는 앱의 가장 바깥이다 — 2026-07-28 헤더가 붙어도 SDK 의 평문 413 에 닿지 않는다."""
    response = client.post(
        "/mcp",
        content=b"{" + b" " * api.BODY_MAX + b"}",
        headers=mcpwire.headers("tools/list", {}, MODERN),
    )
    assert response.status_code == 422
    assert response.json() == {
        "ok": False,
        "error": {"code": "VALIDATION", "message": f"body larger than {api.BODY_MAX} bytes"},
    }


@pytest.mark.parametrize("method", ["GET", "DELETE"])
def test_other_methods_stay_the_app_envelope_on_the_modern_era(client, method):
    """D73 이 닫지 않은 자리 그대로다 — 2026-07-28 헤더가 붙어도 앱의 405 가 D21 봉투(422)로 접힌다."""
    response = client.request(method, "/mcp", headers=mcpwire.headers("tools/list", {}, MODERN))
    assert response.status_code == 422
    assert response.json() == {
        "ok": False,
        "error": {"code": "VALIDATION", "message": "Method Not Allowed"},
    }


def test_modern_protocol_errors_are_json_rpc_with_a_status(client):
    """2026-07-28 의 프로토콜 오류는 HTTP 상태를 갖고 본문은 JSON-RPC 다 — 봉투가 아니다 (D43 · D73)."""
    response = mcpwire.post(client, "tools/list", {}, MODERN, headers={"Mcp-Method": "tools/call"})
    assert response.status_code == 400
    body = response.json()
    assert "ok" not in body and body["jsonrpc"] == "2.0"
    assert body["error"]["code"] == -32020  # 헤더와 본문이 어긋난다


# --- stdio 도 두 세대다 (D45 · D73) ------------------------------------------

# `sillok mcp` 는 마이그레이션 뒤에 이 줄을 부른다 (cli.py). 마이그레이션은 DB 가 필요하므로
# 서버를 여는 줄만 자식 프로세스로 돌린다 — 실제 stdin·stdout 파이프다.
_STDIO_CHILD = (
    "import anyio\n"
    "from sillok import mcp_server\n"
    "from sillok.config import Config\n"
    "cfg = Config(database_url='postgresql://sillok:x@127.0.0.1:1/sillok', host='127.0.0.1',"
    " port=8080, workspace='.', bearer_token='')\n"
    "anyio.run(mcp_server.build(cfg).run_stdio_async)\n"
)


def _stdio(*messages: dict) -> dict[int, dict]:
    """한 줄에 한 메시지를 보내고 **응답이 다 온 뒤에** stdin 을 닫는다. 응답을 id 로 모은다.

    보내자마자 닫으면 서버가 EOF 에서 끝나며 아직 못 쓴 응답을 버린다 — 셋을 보내 둘만 받은 적이 있다
    (같은 메시지를 혼자 보내면 답했다). 그것은 도구의 고장이지 제품의 고장이 아니므로 기다려서 받는다.
    """
    expected = {m["id"] for m in messages if "id" in m}
    child = subprocess.Popen(
        [sys.executable, "-c", _STDIO_CHILD],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    )
    lines: queue.Queue[bytes] = queue.Queue()
    threading.Thread(target=lambda: [lines.put(line) for line in child.stdout], daemon=True).start()
    try:
        for m in messages:
            child.stdin.write((json.dumps(m, ensure_ascii=False) + "\n").encode("utf-8"))
        child.stdin.flush()
        replies: dict[int, dict] = {}
        deadline = time.monotonic() + 120
        while not expected <= replies.keys():
            line = lines.get(timeout=max(0.1, deadline - time.monotonic()))
            reply = json.loads(line)  # stdout 은 프로토콜 채널이다 — JSON 이 아닌 줄은 D45 위반이다
            replies[reply.get("id")] = reply
        return replies
    finally:
        child.stdin.close()
        child.wait(timeout=60)


def _initialize(request_id: int) -> dict:
    return {"jsonrpc": "2.0", "id": request_id, "method": "initialize", "params": {
        "protocolVersion": HANDSHAKE_VERSIONS[-1],
        "capabilities": {},
        "clientInfo": {"name": "test", "version": "1"},
    }}


_INITIALIZED = {"jsonrpc": "2.0", "method": "notifications/initialized"}


def test_stdio_handshake_era_advertises_tools_only():
    replies = _stdio(
        _initialize(1),
        _INITIALIZED,
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
        {"jsonrpc": "2.0", "id": 3, "method": "prompts/list", "params": {}},
    )
    assert replies[1]["result"]["capabilities"] == TOOLS_ONLY
    assert replies[1]["result"]["instructions"] == mcp_server.INSTRUCTIONS  # D109
    assert sorted(t["name"] for t in replies[2]["result"]["tools"]) == sorted(TOOL_NAMES)
    assert replies[3]["error"]["code"] == METHOD_NOT_FOUND


def test_stdio_modern_era_advertises_tools_only():
    replies = _stdio(
        mcpwire.message("server/discover", {}, MODERN, request_id=1),
        mcpwire.message("tools/list", {}, MODERN, request_id=2),
        mcpwire.message("resources/list", {}, MODERN, request_id=3),
        # 고치기 전 main 에서는 stdio 의 이 요청이 끝내 답하지 않았다 (리뷰 실측).
        mcpwire.message(
            "subscriptions/listen", {"notifications": {"toolsListChanged": True}}, MODERN, request_id=4
        ),
    )
    discovered = replies[1]["result"]
    mcpwire.assert_era(discovered, MODERN)
    assert discovered["capabilities"] == TOOLS_ONLY
    assert discovered["instructions"] == mcp_server.INSTRUCTIONS  # D109
    assert sorted(t["name"] for t in replies[2]["result"]["tools"]) == sorted(TOOL_NAMES)
    assert replies[3]["error"]["code"] == METHOD_NOT_FOUND
    assert replies[4]["error"]["code"] == METHOD_NOT_FOUND


def test_stdio_fixes_the_era_on_the_first_request():
    """stdio 는 **연결의 첫 요청이** 세대를 정한다 (D73). HTTP 처럼 요청마다 고르지 못한다.

    ADR 이 처음에 `줄마다 세대를 가른다` 고 적었다가 리뷰가 실측으로 뒤집었다 — 그 문장을 잠그는 자리다.
    거절은 SDK 의 것이고 앱은 막지도 열지도 않는다. 핸드셰이크 세대는 `initialize` 가 먼저다.
    """
    handshake_first = _stdio(
        _initialize(1), _INITIALIZED, mcpwire.message("tools/list", {}, MODERN, request_id=2)
    )
    assert "result" in handshake_first[1]  # 대조군: 그 연결은 핸드셰이크 세대로 열렸다
    assert handshake_first[2]["error"]["code"] == -32600

    modern_first = _stdio(mcpwire.message("server/discover", {}, MODERN, request_id=1), _initialize(2))
    mcpwire.assert_era(modern_first[1]["result"], MODERN)
    assert modern_first[2]["error"]["code"] == -32022

    no_handshake = _stdio({"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}})
    assert "result" not in no_handshake[1] and "error" in no_handshake[1]


def test_stdio_answers_ping_before_initialize():
    """stdio 의 핸드셰이크 세대는 `initialize` 가 먼저다 — `ping` 만 그 전에 답한다 (D73)."""
    replies = _stdio(
        {"jsonrpc": "2.0", "id": 1, "method": "ping", "params": {}},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
    )
    assert replies[1]["result"] == {}
    assert replies[2]["error"]["code"] == -32602


def test_every_tool_asks_first_whether_the_db_is_ready():
    """하나라도 건너뛰면 낡은 스키마에 그 도구가 닿는다 (D104 ②)."""
    import asyncio

    asked = []

    def ready():
        asked.append(1)
        raise service.Unavailable(service.UNREACHABLE_MESSAGE)

    server = mcp_server.build(_config(), ready)
    names = [t.name for t in asyncio.run(server.list_tools())]
    assert len(names) == 8
    for name in names:
        before = len(asked)
        got = json.loads(asyncio.run(server.call_tool(name, {})).content[0].text)
        assert (len(asked) - before, got["error"]["code"]) == (1, "UNAVAILABLE"), name
