"""MCP 전선의 두 세대 (D73). DB 없는 검사와 DB 검사가 같은 요청 모양을 쓴다.

**클라이언트 SDK 를 쓰지 않는다.** 전선 위의 모양이 계약이다 (`test_mcp.py` 와 같은 이유).
세대마다 요청이 다르다.

- 핸드셰이크 세대 — 헤더 없는 JSON-RPC. HTTP 는 무상태라 `initialize` 없이 바로 부른다 (D43).
  stdio 는 다르다 — 연결의 첫 요청이 세대를 정하고, 핸드셰이크 세대는 `initialize` 가 먼저다
- `2026-07-28` — `params._meta` 의 봉투와, 그것을 되비추는 헤더(`MCP-Protocol-Version`·`Mcp-Method`·`Mcp-Name`)

**결과가 정말 그 세대의 길로 왔는지 매번 본다** (`result`). SDK 는 헤더 하나로 길을 가르고,
헤더를 빠뜨린 요청도 핸드셰이크 길에서 200 으로 성공한다. 확인하지 않으면 `2026-07-28` 검사가
실은 옛 길을 두 번 재는 **무효 시행**이 된다.
"""

from __future__ import annotations

from typing import Any

# D73 이 이름을 붙인 세대들이다. SDK 가 아는 목록과 같은지는 test_mcp.py 가 대조한다 —
# SDK 를 올려 세대가 늘거나 줄면 거기서 운다.
HANDSHAKE_VERSIONS = ("2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25")
MODERN_VERSIONS = ("2026-07-28",)

# 도구를 부르는 검사가 도는 두 갈래. 핸드셰이크 쪽은 지금까지의 검사와 같은 헤더 없는 요청이다.
HANDSHAKE = "handshake"
MODERN = MODERN_VERSIONS[-1]
ERAS = (HANDSHAKE, MODERN)

# 2026-07-28 의 `_meta` 키 (명세의 이름이다 — SDK 의 상수를 끌어오지 않는다).
PROTOCOL_VERSION_KEY = "io.modelcontextprotocol/protocolVersion"
CLIENT_CAPABILITIES_KEY = "io.modelcontextprotocol/clientCapabilities"
CLIENT_INFO_KEY = "io.modelcontextprotocol/clientInfo"
SERVER_INFO_KEY = "io.modelcontextprotocol/serverInfo"

# D67: 로컬 모드의 게이트가 받는 루프백 주소다. 막히면 게이트를 끄지 말고 헤더를 고친다.
BASE_HEADERS = {
    "Content-Type": "application/json",
    "Accept": "application/json, text/event-stream",
    "Host": "127.0.0.1:8080",
}

# 이름을 헤더로 되비추는 메서드와 그 이름이 든 인자 (2026-07-28 의 `Mcp-Name`).
_NAME_PARAM = {"tools/call": "name", "prompts/get": "name", "resources/read": "uri"}

# 핸드셰이크 세대는 SDK 가 `None` 이 아니라 아예 없는 키로 낸다 — 결과에 이 키가 있으면 그 세대가 아니다.
RESULT_TYPE = "resultType"


def message(method: str, params: dict[str, Any] | None, era: str, *, request_id: int = 1) -> dict:
    """JSON-RPC 요청 한 덩이. stdio 는 이것을 한 줄로, HTTP 는 본문으로 보낸다."""
    body = dict(params or {})
    if era != HANDSHAKE:
        body["_meta"] = {
            PROTOCOL_VERSION_KEY: era,
            CLIENT_CAPABILITIES_KEY: {},
            CLIENT_INFO_KEY: {"name": "sillok-test", "version": "1"},
        }
    return {"jsonrpc": "2.0", "id": request_id, "method": method, "params": body}


def headers(method: str, params: dict[str, Any] | None, era: str) -> dict[str, str]:
    """그 세대의 HTTP 헤더. 핸드셰이크 세대는 지금까지의 검사와 같은 헤더다."""
    out = dict(BASE_HEADERS)
    if era != HANDSHAKE:
        out["MCP-Protocol-Version"] = era
        out["Mcp-Method"] = method
        name_key = _NAME_PARAM.get(method)
        if name_key is not None and params and name_key in params:
            out["Mcp-Name"] = str(params[name_key])
    return out


def post(client, method: str, params: dict[str, Any] | None, era: str, *, path: str = "/mcp", **extra):
    """`TestClient` 로 한 번 보낸다. `extra` 는 헤더를 덮는다 (게이트 검사용)."""
    sent = headers(method, params, era)
    sent.update(extra.pop("headers", {}))
    return client.post(path, json=message(method, params, era), headers=sent, **extra)


def assert_era(result: dict, era: str) -> None:
    """결과가 그 세대의 길로 왔는가 — 2026-07-28 결과는 `resultType` 과 서버 신원을 싣는다."""
    if era == HANDSHAKE:
        assert RESULT_TYPE not in result, f"핸드셰이크 세대에 {RESULT_TYPE} 가 왔다: {result}"
    else:
        assert result.get(RESULT_TYPE) == "complete", f"{era} 의 길로 오지 않았다: {result}"
        assert SERVER_INFO_KEY in (result.get("_meta") or {}), f"{era} 의 서버 신원이 없다: {result}"


def result(response, era: str) -> dict:
    """성공 응답의 `result`. 그 세대의 길로 왔는지까지 본다."""
    assert response.status_code == 200, response.text
    body = response.json()
    assert "error" not in body, body
    out = body["result"]
    assert_era(out, era)
    return out


# 비어 있으면 아무것도 광고하지 않는 키. **이 둘뿐이다** — MCP 에서 `"logging": {}`·`"completions": {}` 는
# 빈 객체 자체가 광고다. 빈 값을 다 지우던 첫 판은 처리기를 되살린 고장 주입에서 그 광고를 숨겼다 (리뷰 실측).
_EMPTY_MEANS_NOTHING = ("experimental", "extensions")


def advertised(capabilities: dict) -> dict:
    """광고된 것만 남긴다. 빈 `experimental`·`extensions` 와 `null` 만 걷는다."""
    return {
        k: v
        for k, v in capabilities.items()
        if v is not None and not (k in _EMPTY_MEANS_NOTHING and v == {})
    }
