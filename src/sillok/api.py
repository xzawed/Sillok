"""FastAPI 어댑터 (plan.md §7 3–7단계, D21·D23–D25·D35–D41).

**여기에는 SQL이 없다.** 라우트는 인자를 읽어 `service.py`의 함수를 부를 뿐이다 (D19).
`api.py`가 직접 DB를 만지기 시작하면 데이터 접근 계층이 둘이 된다.

무엇이 오든 공통 봉투로 답한다 — FastAPI 기본 응답 `{"detail": ...}`은
service-and-mcp.md 계약 위반이므로 전부 덮는다.

붙어 있는 업무 라우트는 4단계의 셋, 5단계의 ingest, 6단계의 검색 둘, 7단계의 단건·제안 셋이고,
8단계의 MCP 전송이 `POST /mcp`·`POST /mcp/` 둘로 붙는다 (D43).
`GET /v1/docs`는 **만들지 않기로 정했다** (D64). 소비자가 없다 —
MCP 비노출·UI 비범위이고 지목 읽기는 `get_file` 이 한다.
뜨기만 하는 스텁을 §9 판정 대상에 올리지 않는다.
"""

from __future__ import annotations

import logging
import re
import secrets
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Any

from fastapi import FastAPI
from fastapi.routing import APIRoute
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.routing import Match, Route

from . import __version__, service
from .config import Config

log = logging.getLogger(__name__)


class ErrorCode:
    """정본: docs/service-and-mcp.md. 매핑 정본: adr/0001 §D21."""

    VALIDATION = "VALIDATION"
    UNAUTHORIZED = "UNAUTHORIZED"
    NOT_FOUND = "NOT_FOUND"
    CONFLICT = "CONFLICT"
    INTERNAL = "INTERNAL"
    BUSY = "BUSY"
    UNAVAILABLE = "UNAVAILABLE"


STATUS_FOR_CODE = {
    ErrorCode.VALIDATION: 422,
    ErrorCode.UNAUTHORIZED: 401,
    ErrorCode.NOT_FOUND: 404,
    ErrorCode.CONFLICT: 409,
    ErrorCode.INTERNAL: 500,
    ErrorCode.BUSY: 503,
    ErrorCode.UNAVAILABLE: 503,
}

# 역방향. 프레임워크가 상태코드만 들고 올 때 쓴다. 503 은 둘이고 먼저 적힌 `BUSY` 다 — `UNAVAILABLE` 은 쓰기의 결과를
# 말하는 코드라 프레임워크의 503 에 붙이지 않는다 (D100).
_CODE_FOR_STATUS = {status: code for code, status in reversed(STATUS_FOR_CODE.items())}

# INTERNAL 은 고정 문자열이다. 예외 문구를 실어 보내지 않는다 —
# psycopg 예외는 DSN 을 품는 일이 잦고 토큰·키도 같은 길로 샌다 (D21).
INTERNAL_MESSAGE = "internal error"

# NOT_FOUND 의 문구는 service 가 소유한 세 상수뿐이다 (D35: 없는 것과 남의 것은 같은 답).
# 그 밖의 문구는 버린다 — 이 핸들러만 `str(exc)` 를 그대로 흘리므로, 나중에 누가
# `NotFound(f"...{exc}")` 를 쓰면 경로나 DSN 이 여기로 새어 나간다 (Grok 지적).
# D21 이 INTERNAL 에 건 이유와 같다: **호출자를 믿지 않는다.**
NOT_FOUND_FALLBACK = "not found"
NOT_FOUND_MESSAGES = frozenset(
    {service.NOT_FOUND_EVENT, service.NOT_FOUND_FILE, service.NOT_FOUND_DOC}
)
UNAVAILABLE_MESSAGES = frozenset({service.UNREACHABLE_MESSAGE, service.LOST_MESSAGE})  # D100


def envelope_ok(data: object = None) -> dict[str, Any]:
    """성공 봉투. **모양이 한 곳에만 있어야 두 얼굴이 같은 문자열을 낸다** (D46)."""
    return {"ok": True, "data": data if data is not None else {}}


def envelope_error(code: str, message: str) -> tuple[dict[str, Any], int]:
    """실패 봉투와 그 상태코드. **실패 응답은 반드시 이 함수를 지난다.**

    라우트나 MCP 도구가 봉투를 손으로 조립하면 여기의 고정 장치가 통째로 우회된다.
    """
    status = STATUS_FOR_CODE.get(code)
    if status is None:
        # 계약에 없는 코드를 내보내느니 INTERNAL 로 떨어뜨린다.
        log.error("계약에 없는 에러 코드: %s (message=%r)", code, message)
        code, status = ErrorCode.INTERNAL, 500

    if code == ErrorCode.INTERNAL:
        # **호출자를 믿지 않는다.** INTERNAL 의 본문은 여기서 무조건 고정한다 (D21).
        # 이 한 줄이 없으면 HTTPException(500, detail=...) 하나로 DSN 이 새어 나간다.
        # 넘어온 문구는 서버 로그에만 남긴다.
        if message != INTERNAL_MESSAGE:
            log.error("INTERNAL 메시지를 버렸다: %r", message)
        message = INTERNAL_MESSAGE
    elif code == ErrorCode.BUSY:
        # 같은 이유로 BUSY 의 본문도 여기서 고정한다 (D82). 자리의 수나 막힌 표를 싣지 않는다.
        message = service.BUSY_MESSAGE

    return {"ok": False, "error": {"code": code, "message": message}}, status


def classify(exc: BaseException) -> tuple[str, str]:
    """예외를 계약의 코드와 문구로 접는다.

    **HTTP 핸들러와 MCP 도구가 같은 이것을 쓴다** (D46). 두 얼굴이 매핑을 따로 가지면
    한쪽만 고쳐지는 날이 온다 — 이 저장소의 재발 1위 부류다.
    INTERNAL 이 아닌 분기는 `service.ContractFailure` 의 하위 클래스만 받는다 — HTTP 핸들러가 그 부모에만 걸려 있다.
    """
    if not isinstance(exc, service.ContractFailure):
        # 구조로 막는다 — 아래에 sillok 밖 예외(`ValueError`·psycopg 타임아웃 …)의 분기를 더해도 두 얼굴이 같은
        # INTERNAL 이다. 없으면 MCP 만 그 코드이고 HTTP 는 포괄 핸들러의 500 이었다 (#159 5차 리뷰 실측).
        return ErrorCode.INTERNAL, INTERNAL_MESSAGE
    if isinstance(exc, service.ValidationFailed):
        # D21: VALIDATION 만 메시지를 그대로 돌려준다. 클라이언트가 고쳐야 하는 것이라서다.
        return ErrorCode.VALIDATION, str(exc)
    if isinstance(exc, service.NotFound):
        # D35: 없는 id 와 남의 id 는 같은 응답이다. 문구는 service 의 세 상수뿐이고,
        # **그 목록 밖이면 버린다** — 이 분기만 예외 문구를 그대로 흘리므로 나중에
        # NotFound(f"...{exc}") 가 하나 들어오면 경로나 DSN 이 그 길로 샌다.
        # **없는 경로**의 404 는 여기로 오지 않는다 (그쪽은 StarletteHTTPException 이다).
        message = str(exc)
        if message not in NOT_FOUND_MESSAGES:
            log.error("계약에 없는 NOT_FOUND 문구를 버렸다: %r", message)
            message = NOT_FOUND_FALLBACK
        return ErrorCode.NOT_FOUND, message
    if isinstance(exc, service.BaseHashMismatch):
        # CONFLICT 의 둘째 발신자다 (D38). D32 의 문구를 쓰지 않는다 — 원인이 다르다.
        return ErrorCode.CONFLICT, service.BASE_HASH_MESSAGE
    if isinstance(exc, service.IngestLocked):
        # D32 가 만든 첫 발신자. 이 분기가 없으면 락 거절이 409 가 아니라 500 이 된다.
        return ErrorCode.CONFLICT, service.LOCKED_MESSAGE
    if isinstance(exc, service.Busy):
        # D82. 포괄 예외 핸들러에 걸리면 붐빔이 서버 결함(500)으로 보고된다.
        return ErrorCode.BUSY, service.BUSY_MESSAGE
    if isinstance(exc, service.Unavailable):
        # D100. 포괄 예외 핸들러에 걸리면 DB 가 닿지 않는 것이 서버 결함(500)으로 보고되고, 쓰기가 남았는지도 말하지 못한다.
        # 사유에는 호스트 이름과 드라이버의 말이 있어 두 문구 밖이면 버린다 — 더 조심스러운 쪽(썼을 수도 있다)으로.
        message = str(exc)
        if message not in UNAVAILABLE_MESSAGES:
            log.error("계약에 없는 UNAVAILABLE 문구를 버렸다: %r", message)
            message = service.LOST_MESSAGE
        return ErrorCode.UNAVAILABLE, message
    return ErrorCode.INTERNAL, INTERNAL_MESSAGE


def ok(data: object = None) -> JSONResponse:
    return JSONResponse(envelope_ok(data))


def error(code: str, message: str) -> JSONResponse:
    body, status = envelope_error(code, message)
    return JSONResponse(body, status_code=status)


def _code_for_status(status: int) -> str:
    """상태코드만 있을 때 계약 안의 코드로 되돌린다.

    enum 에 없는 상태(405 등)는 새 코드를 발명하지 않고 4xx 는 VALIDATION,
    5xx 는 INTERNAL 로 둔다. 코드를 늘리는 것은 계약 변경이다.
    """
    known = _CODE_FOR_STATUS.get(status)
    if known is not None:
        return known
    return ErrorCode.INTERNAL if status >= 500 else ErrorCode.VALIDATION


def _flatten(exc: RequestValidationError) -> str:
    """Pydantic 의 오류 목록을 한 줄로 만든다.

    봉투의 message 는 문자열이다 (예시는 service-and-mcp.md 의 공통 응답).
    loc 배열을 그대로 실을 자리가 없다.
    """
    parts = []
    for err in exc.errors():
        location = ".".join(str(x) for x in err.get("loc", ()) if x != "body")
        parts.append(f"{location}: {err.get('msg', '')}".strip(": "))
    return "; ".join(parts) or "invalid request"


def _encode(value: str, encoding: str) -> bytes | None:
    """인코딩할 수 없으면 None. 인증 경로에서 예외를 올리지 않기 위해서다."""
    try:
        return value.encode(encoding)
    except UnicodeError:
        return None


class BearerGate(BaseHTTPMiddleware):
    """D7 게이트. 토큰이 설정됐을 때만 켜진다.

    미들웨어로 두는 이유는 없는 경로까지 포함해 **모든** 요청을 덮기 위해서다.
    라우트 의존성으로 두면 404 경로가 인증 없이 응답한다.

    기본 `fastapi.security.HTTPBearer`를 쓰지 않는다 — 그쪽은
    `{"detail": "Not authenticated"}`를 돌려주어 공통 봉투를 깬다.
    """

    def __init__(self, app, token: str) -> None:
        super().__init__(app)
        self._token = token

    async def dispatch(self, request: Request, call_next):
        # 헤더가 여러 개면 거절한다. Headers.get 은 첫 번째만 보므로,
        # 맞는 토큰 뒤에 아무 값이나 덧붙여 보내는 요청이 통과해 버린다.
        presented_headers = request.headers.getlist("authorization")
        if len(presented_headers) != 1:
            return error(ErrorCode.UNAUTHORIZED, "bearer required")

        scheme, _, presented = presented_headers[0].partition(" ")
        # 바이트로 비교한다. compare_digest 는 비-ASCII str 에 TypeError 를 내고,
        # 헤더는 latin-1 이라 0x80~0xFF 가 그대로 들어온다. str 로 비교하면
        # 인증 실패가 INTERNAL 500 으로 새어 나간다 (실측으로 확인).
        #
        # 인코딩이 양쪽에서 다르다는 점이 함정이다. Starlette 은 헤더를 latin-1 로
        # 디코드하므로 latin-1 로 되돌려야 클라이언트가 보낸 원래 바이트가 나온다.
        # 반면 self._token 은 os.environ 이 UTF-8 로 디코드한 값이다.
        # 둘을 맞추지 않으면 ASCII 밖 토큰이 영원히 불일치한다.
        presented_bytes = _encode(presented.strip(), "latin-1")
        expected_bytes = _encode(self._token, "utf-8")
        if (
            scheme.lower() != "bearer"
            or presented_bytes is None
            or expected_bytes is None
            or not secrets.compare_digest(presented_bytes, expected_bytes)
        ):
            # 무엇이 틀렸는지(헤더 없음/스킴 오류/토큰 불일치)를 구분해 알려주지 않는다.
            return error(ErrorCode.UNAUTHORIZED, "bearer required")
        return await call_next(request)


# D68. 요청 본문 상한 — MCP SDK 가 `/mcp` 에 두는 수와 같고 비교도 같다(`>`).
# 이 층이 바깥에서 같은 문턱으로 먼저 거절하므로 SDK 의 평문 413 에는 닿지 않는다.
BODY_MAX = 4 * 1024 * 1024


class BodyLimit:
    """D68. **순수 ASGI 층이고 두 게이트보다 바깥이다** — 모든 경로(`/mcp` 포함)가 게이트 판정과
    무관하게 같은 문턱을 먼저 본다. 그래서 토큰 모드에서 인증 없는 큰 본문도 401 이 아니라 422 다.

    예외를 올리지 않는다 — 미들웨어에서 나온 예외는 `ValidationFailed` 핸들러 밖이라 500 이 된다.
    봉투를 직접 보내고 안쪽 앱을 부르지 않는다.

    `Content-Length` 가 문턱을 넘으면 읽지 않고 거절한다. 그래도 **바이트를 센다** —
    청크 전송에는 그 헤더가 없고, 작은 값이 더 큰 본문을 숨길 수 있다. 덧붙이기 **전에** 재므로
    문턱을 넘는 메시지는 버퍼에 들어오지 않는다. 통과한 본문은 한 메시지로 다시 흘린다.
    본문이 끝나기 전에 연결이 끊기면 안쪽 앱을 부르지 않는다 — 앞부분을 완결 본문으로 바꾸지 않는다.
    """

    def __init__(self, app, limit: int = BODY_MAX) -> None:
        self.app = app
        self.limit = limit

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        declared = [v for k, v in scope["headers"] if k == b"content-length"]
        if declared and declared[0].isdigit() and int(declared[0]) > self.limit:
            await self._refuse(scope, receive, send)
            return
        body = bytearray()
        more = True
        while more:
            message = await receive()
            if message["type"] != "http.request":
                return  # 본문 도중 http.disconnect — 받을 사람이 없다
            chunk = message.get("body", b"")
            if len(body) + len(chunk) > self.limit:
                await self._refuse(scope, receive, send)
                return
            body += chunk
            more = message.get("more_body", False)
        replay = [{"type": "http.request", "body": bytes(body), "more_body": False}]

        async def replayed():
            return replay.pop(0) if replay else await receive()

        await self.app(scope, replayed, send)

    async def _refuse(self, scope, receive, send) -> None:
        response = error(ErrorCode.VALIDATION, f"body larger than {self.limit} bytes")
        await response(scope, receive, send)


CONTENT_TYPE_MESSAGE = "content type must be application/json"


def _declares_json(headers: list[tuple[bytes, bytes]]) -> bool:
    """Content-Type 이 꼭 하나이고 미디어 타입이 `application/json` 인가. `charset` 같은 매개변수는 된다."""
    values = [v for k, v in headers if k == b"content-type"]
    if len(values) != 1:
        return False
    return values[0].decode("latin-1").split(";", 1)[0].strip().lower() == "application/json"


class JsonBody:
    """D67 (2026-09-27). `/v1` 의 POST 본문은 `application/json` 이어야 한다.

    단순 요청 CSRF 의 경계다. Content-Type 이 없는 본문은 FastAPI 0.132 의 기본값(`strict_content_type`)에만
    기대고 있었고, 선언한 하한 0.115 는 그 기본값이 없는 판을 허용했다 (감사 F105). 프레임워크 기본값을 잠가 두지
    않고 앱이 직접 본다 — D69 가 되풀이 인자에서 한 것과 같은 판단이다.

    **게이트 안쪽이다** — 낯선 Host·토큰 없는 요청은 게이트가 먼저 답한다. 대상은 **등록된** `/v1` POST 라우트이고
    라우터의 판정(`matches`)을 그대로 쓴다 — 경로 접두만 보면 없는 경로가 404 가 아니라 422 가 되고, 경로 문자열을
    모아 비교하면 `{name}` 이 든 라우트와 root_path 아래의 요청을 놓친다 (2026-09-27 리뷰 실측). `/mcp` 는 SDK 가 본다.
    `APIRoute` 만 본다 — `include_router` 로 싼 라우트는 보이지 않으므로 앱의 라우트 형을 검사가 잠근다.
    BodyLimit 과 같은 이유로 순수 ASGI 이고 봉투를 직접 보낸다.
    """

    def __init__(self, app, routes) -> None:
        self.app = app
        self._routes = routes

    def _targeted(self, scope) -> bool:
        return any(
            isinstance(r, APIRoute) and r.path.startswith("/v1/") and r.matches(scope)[0] is Match.FULL
            for r in self._routes()
        )

    async def __call__(self, scope, receive, send) -> None:
        if (
            scope["type"] == "http"
            and scope["method"] == "POST"
            and self._targeted(scope)
            and not _declares_json(scope["headers"])
        ):
            await error(ErrorCode.VALIDATION, CONTENT_TYPE_MESSAGE)(scope, receive, send)
            return
        await self.app(scope, receive, send)


# D77. 응답마다 붙는다 — 두 모드, 모든 경로(`/mcp`·게이트의 거절·처리되지 않은 예외의 500 포함).
# 교차 사이트 페이지의 `<img>`·`<script>` 는 이 두 헤더가 있으면 상태와 무관하게 같은 실패를 본다.
SECURITY_HEADERS = (
    ("x-content-type-options", "nosniff"),
    ("cross-origin-resource-policy", "same-origin"),
)
_SECURITY_HEADER_NAMES = frozenset(name.encode("latin-1") for name, _ in SECURITY_HEADERS)
_SECURITY_HEADER_BYTES = [(name.encode("latin-1"), value.encode("latin-1")) for name, value in SECURITY_HEADERS]


class SecurityHeaders:
    """D77. **순수 ASGI 층이고 가장 바깥이다** — 본문 문턱(D68)·두 게이트의 거절까지 덮는다.

    처리되지 않은 예외의 500 은 Starlette 의 `ServerErrorMiddleware` 가 이 층보다 바깥에서 보낸다.
    그 응답은 핸들러(`_unhandled`)가 같은 헤더를 직접 단다. 이미 있는 같은 이름은 갈아 끼운다 — 둘이 되지 않는다.
    """

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message) -> None:
            if message["type"] == "http.response.start":
                kept = [(k, v) for k, v in message.get("headers", []) if k.lower() not in _SECURITY_HEADER_NAMES]
                message = {**message, "headers": kept + _SECURITY_HEADER_BYTES}
            await send(message)

        await self.app(scope, receive, send_with_headers)


CROSS_SITE_MESSAGE = "cross-site request not allowed"


def _cross_site(values: list[str]) -> bool:
    # 한 줄에 쉼표로 이은 값도 하나씩 본다. 브라우저는 하나만 보내지만 첫 값만 보는 우회를 남기지 않는다.
    return any(part.strip().lower() == "cross-site" for value in values for part in value.split(","))


def _top_level_navigation(request: Request) -> bool:
    """D77. 다른 사이트에서 연 최상위 이동(GET·HEAD — 링크든 스크립트로 연 창이든)이다 — Fetch Metadata 의 자원 격리 정책이 받는 자리다.

    여는 쪽 페이지는 그 창의 상태(200·404)를 보지 못한다. `iframe`·`<object>` 로 여는 이동은 `Sec-Fetch-Dest` 가
    `document` 가 아니라 받지 않는다. 두 헤더 다 정확히 하나여야 한다 — 받는 쪽으로 넓히는 자리라 엄격하게 본다.
    """
    modes = request.headers.getlist("sec-fetch-mode")
    dests = request.headers.getlist("sec-fetch-dest")
    return (
        request.method in ("GET", "HEAD")
        and [m.strip().lower() for m in modes] == ["navigate"]
        and [d.strip().lower() for d in dests] == ["document"]
    )


# D67. 로컬 모드가 받는 이름은 이 셋뿐이다. 포트는 어느 것이든 된다 (D66 복제 스택).
_LOOPBACK_NAMES = frozenset({"localhost", "127.0.0.1", "[::1]"})
_HOST = re.compile(r"(?P<name>\[[^\]]*\]|[^:\[\]]+)(?::\d+)?")
_ORIGIN = re.compile(r"(?:http|https)://(?P<host>[^/]+)", re.IGNORECASE)


def _loopback_host(value: str) -> bool:
    m = _HOST.fullmatch(value)
    return m is not None and m.group("name").lower() in _LOOPBACK_NAMES


def _loopback_origin(value: str) -> bool:
    m = _ORIGIN.fullmatch(value)
    return m is not None and _loopback_host(m.group("host"))


class HostGate(BaseHTTPMiddleware):
    """D67 게이트. **토큰이 없을 때만** 켜진다 — BearerGate 와 서로를 배제한다.

    브라우저의 DNS 리바인딩은 `Host` 를 공격자 이름으로 바꿔 루프백 서비스에 같은 출처로 닿는다.
    D43 은 그것을 `/mcp` 에만 막았고 같은 Service 를 내는 `/v1` 이 열려 있었다.
    BearerGate 와 같은 이유로 미들웨어다 — 없는 경로와 `/mcp` 까지 덮는다.

    **브라우저 경계이지 네트워크 경계가 아니다.** 모든 인터페이스에 연 포트로 `Host: 127.0.0.1` 을
    붙이는 비브라우저 클라이언트는 통과한다. 외부에 열 때의 경계는 토큰이다 (D7).
    거절 문구는 고정이다 — 받은 값을 되싣지 않는다.
    """

    async def dispatch(self, request: Request, call_next):
        hosts = request.headers.getlist("host")
        if len(hosts) != 1 or not _loopback_host(hosts[0]):
            return error(ErrorCode.VALIDATION, "host not allowed")
        # Origin 은 브라우저만 보낸다. 없으면 보지 않는다.
        origins = request.headers.getlist("origin")
        if origins and (len(origins) != 1 or not _loopback_origin(origins[0])):
            return error(ErrorCode.VALIDATION, "origin not allowed")
        # D77. 브라우저는 단순 GET(`<img>`·`<script>`)에 Origin 을 싣지 않는다 — 그때는 `Sec-Fetch-Site` 를 본다.
        # Origin 이 있으면 위가 정확한 출처로 이미 판정했다(루프백 페이지는 교차 사이트여도 받는다, D67).
        # 그 헤더가 없는 클라이언트(curl·MCP)와 최상위 이동(링크·스크립트로 연 창)은 그대로 받는다.
        if (
            not origins
            and _cross_site(request.headers.getlist("sec-fetch-site"))
            and not _top_level_navigation(request)
        ):
            return error(ErrorCode.VALIDATION, CROSS_SITE_MESSAGE)
        return await call_next(request)


# 처리되지 않은 예외를 우리 핸들러가 이미 남겼다는 표식은 예외의 속성 `_sillok_logged` 다 — 내장 예외는 weakref 를
# 받지 않는다. 이름은 두 자리에 **문자열 그대로** 쓴다: `getattr`·`setattr` 의 이름이 상수가 아니면 D46 유도 걸음의
# 정적 검사(`test_nothing_finds_a_function_by_string`)가 거절한다 (#145 CI 실측).
# uvicorn 이 ASGI 앱에서 올라온 예외를 남기는 로거와 문구 (uvicorn h11_impl · httptools_impl 의 `run_asgi`).
_SERVER_LOGGER = "uvicorn.error"
_SERVER_MESSAGE = "Exception in ASGI application"


class _DropLoggedServerTraceback(logging.Filter):
    """우리가 이미 남긴 **바로 그 예외 객체**에 대한 서버의 두 번째 트레이스백만 떨어뜨린다.

    Starlette 의 `ServerErrorMiddleware` 는 핸들러가 응답한 뒤에도 늘 예외를 다시 던지고(서버가 남기라고),
    uvicorn 은 그것을 `Exception in ASGI application` 으로 또 남겼다 — 500 하나에 트레이스백 둘 (2026-12-18 실측).
    운영 문서가 찾게 하는 것은 우리 줄이다(`처리되지 않은 예외: …`, 감사 F002) — 그쪽을 남긴다.
    우리 핸들러를 지나지 않은 예외(표식이 없다)와 표식 단 예외를 품은 예외 묶음은 걸러내지 않는다 — 같은 객체만 본다.
    """

    def filter(self, record: logging.LogRecord) -> bool:
        exc = record.exc_info[1] if record.exc_info else None
        if exc is None or not getattr(exc, "_sillok_logged", False):
            return True
        return not record.getMessage().startswith(_SERVER_MESSAGE)


def _install_server_log_filter() -> None:
    # 멱등이다 — 검사는 create_app 을 여러 번 부른다. 로거 하나에 필터가 쌓이지 않게 한다.
    server = logging.getLogger(_SERVER_LOGGER)
    if not any(isinstance(f, _DropLoggedServerTraceback) for f in server.filters):
        server.addFilter(_DropLoggedServerTraceback())


def create_app(cfg: Config) -> FastAPI:
    # 설정은 언제나 호출자가 준다(`sillok serve`·검사). 빈 기본값은 호출자가 없는 길이었다 (감사 F025).

    # `sillok serve` 든 create_app 을 싣는 다른 서버든 같은 자리에서 건다 (2026-12-18 Grok 판정).
    _install_server_log_filter()

    # **여기서 부른다.** mcp_server 가 이 파일의 봉투와 매핑을 쓰므로 (D46) 모듈 층에서
    # 서로를 import 하면 순환이 된다. cli.py 가 uvicorn 을 늦게 부르는 것과 같은 이유다.
    from . import mcp_server as mcp_tools

    mcp = mcp_tools.build(cfg)
    mcp_transport = mcp_tools.transport(mcp)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        # 이것을 돌리지 않으면 /mcp 가 "Task group is not initialized" 로 죽는다.
        # 마운트한 앱의 lifespan 은 Starlette 이 돌려 주지 않고, 우리는 마운트도 하지 않는다 (D43).
        async with mcp.session_manager.run():
            yield

    app = FastAPI(
        lifespan=lifespan,
        title="Sillok",
        version=__version__,
        # D12: 사람이 볼 웹 페이지는 v1 비범위. openapi_url 까지 꺼야 한다 —
        # docs_url 만 끄면 /openapi.json 이 살아남아 봉투 밖 200 을 돌려준다.
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        # 슬래시 리다이렉트는 라우터가 **핸들러보다 먼저** 빈 본문 307 을 낸다.
        # 계약 밖 상태에 봉투도 없는 응답이라 끈다. 경로는 정확히 일치해야 한다.
        redirect_slashes=False,
    )

    # **가장 먼저 더한다 — 게이트 안쪽이 된다** (D67, 2026-09-27). 게이트가 먼저 답하고 그다음에 본문 타입을 본다.
    app.add_middleware(JsonBody, routes=lambda: app.routes)
    # 둘 중 하나만 선다 (D7·D67). 토큰이 있으면 그것이 경계이고, 없으면 루프백 Host 가 경계다.
    if cfg.auth_required:
        app.add_middleware(BearerGate, token=cfg.bearer_token)
    else:
        app.add_middleware(HostGate)
    # **게이트보다 바깥에 더한다** (D68). 모든 경로가 게이트 판정과 무관하게
    # 같은 문턱을 먼저 본다. 순서를 바꾸면 토큰 모드의 인증 없는 큰 본문이 422 가 아니라 401 이 된다.
    app.add_middleware(BodyLimit)
    # **마지막에 더한다 — 가장 바깥이 된다** (D77). 본문 문턱의 거절에도 헤더가 붙는다.
    app.add_middleware(SecurityHeaders)

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        return error(ErrorCode.VALIDATION, _flatten(exc))

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        # 없는 **경로**의 404 가 여기로 온다. 없는 **행**의 404 는 service.NotFound 다 (D35).
        return error(_code_for_status(exc.status_code), str(exc.detail))

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception) -> JSONResponse:
        # 서버 로그에는 전부 남기고 클라이언트에는 고정 문구만 준다.
        log.exception("처리되지 않은 예외: %s %s", request.method, request.url.path)
        # 이 예외는 이 뒤 ServerErrorMiddleware 가 다시 던진다 — 서버가 같은 것을 또 남기지 않게 표식을 단다.
        # **이 로거가 ERROR 를 받을 때만** — 로거를 끄거나 수준을 올린 설정에서 표식을 달면 서버의 줄이 그 실패의
        # 유일한 기록인데 그것까지 지워진다 (2026-12-18 #145 Grok 리뷰). 로거·핸들러에 단 Filter 와 핸들러 수준은
        # 이 관문이 보지 않는다 — `sillok serve` 의 로그 설정(cli 의 basicConfig)에는 그런 것이 없다.
        if log.isEnabledFor(logging.ERROR):
            try:
                setattr(exc, "_sillok_logged", True)
            except Exception:  # noqa: BLE001 - 표식이 없으면 서버 줄이 남을 뿐이다. 응답은 그대로 나가야 한다
                # 속성 설정을 거절하는 예외가 있다 — mcp 의 frozen dataclass 예외(`AttributeError` 하위의
                # `FrozenInstanceError`, #145 리뷰 실측). `__setattr__` 을 덮어 다른 예외를 내는 것까지 여기서 삼킨다.
                pass
        response = error(ErrorCode.INTERNAL, INTERNAL_MESSAGE)
        # 이 응답은 SecurityHeaders 보다 바깥(ServerErrorMiddleware)에서 나간다 — 헤더를 여기서 단다 (D77).
        response.headers.update(dict(SECURITY_HEADERS))
        return response

    async def _service_failure(_: Request, exc: Exception) -> JSONResponse:
        # 매핑은 classify 하나뿐이다 — MCP 도구가 같은 것을 쓴다 (D46).
        return error(*classify(exc))

    # 계약 예외의 부모 하나에 건다 — Starlette 가 MRO 로 찾으므로 하위 클래스가 다 여기로 온다.
    # 목록은 classify 하나뿐이다 (C3). 하위 클래스를 따로 걸지 않는다.
    app.add_exception_handler(service.ContractFailure, _service_failure)

    _mount_v1(app, cfg)
    _mount_mcp(app, mcp_transport)
    return app


def since_filter(raw: str | None) -> datetime | None:
    """`since` 질의 인자를 시각으로 바꾼다. **두 얼굴이 같은 것을 쓴다** (D46)."""
    if raw is None:
        return None
    return service.parse_timestamp(raw, "since")


def _mount_v1(app: FastAPI, cfg: Config) -> None:
    """4–7단계의 라우트 (plan §7). 여기서 SQL 을 쓰지 않는다 — service 함수만 부른다."""

    # **업무 라우트는 `def` 다.** 본문이 동기 `service.*` 한 번이라 `await` 할 것이 없는데
    # `async def` 로 두면 그 DB 왕복 동안 이벤트 루프를 잡아 **모든 요청이 줄을 선다**
    # (실측: 동시 8건이 이상적 병렬 예상의 여덟 배였다). `def` 면 Starlette 가
    # 스레드풀에서 돌려 서로를 막지 않는다. 풀·비동기 드라이버·워커는 더하지 않는다 —
    # `connect()` 는 호출마다 새 연결이고 D32 가 v1 에 풀이 없음을 전제한다.
    # 인스턴스의 라벨 (D90). 이 라벨의 문서만 열고 이 라벨로만 색인한다 (D89 ⑤). 기동 때 한 번 정한다.
    label = service.instance_label(cfg.project, cfg.workspace)
    # 원문을 읽는 뿌리 (D88 ⑦). 기동 때 한 번 정한다.
    root = service.workspace_root(cfg.workspace)

    @app.post("/v1/events")
    def save_event(request: Request, body: dict[str, Any]) -> JSONResponse:
        _query(request)  # POST 는 질의 인자를 받지 않는다 — `?root_cause=` 가 원인 없이 저장됐다 (D69)
        return ok(service.save_event(cfg.database_url, body))

    @app.get("/v1/stats/events")
    def event_stats(
        request: Request,
        project: str | None = None,
        module: str | None = None,
        since: str | None = None,
    ) -> JSONResponse:
        # 선언 밖 질의 인자는 FastAPI 가 함수에 넣지 않는다 — `?modul=` 이 필터 없는 집계였다 (D69).
        # `project` 를 서명에서 필수로 두지 않는다. 그러면 FastAPI 의 누락 판정이 이 검사보다 먼저 돌아
        # `?projct=` 가 `query.project: Field required` 가 되고 MCP 와 봉투가 갈린다. 필수는 Service 가 본다 (D42).
        _query(request, service.EVENT_STATS_KEYS)
        return ok(service.event_stats(cfg.database_url, project, module, since_filter(since)))

    @app.get("/v1/status")
    def kb_status(request: Request, project: str | None = None) -> JSONResponse:
        _query(request, service.KB_STATUS_KEYS)  # D69 — 필수는 Service 가 본다
        return ok(service.kb_status(cfg.database_url, project))

    @app.post("/v1/search/docs")
    def search_docs(request: Request, body: dict[str, Any]) -> JSONResponse:
        _query(request)  # D69
        # 빈 결과는 오류가 아니다 — 200 에 {"results": []} 다 (D21).
        # 모델이 채울 문장을 여기서 넣지 않는다.
        return ok(service.search_docs(cfg.database_url, body))

    @app.post("/v1/search/events")
    def search_events(request: Request, body: dict[str, Any]) -> JSONResponse:
        _query(request)  # D69
        return ok(service.search_events(cfg.database_url, body))

    @app.post("/v1/ingest")
    def run_ingest(request: Request, body: dict[str, Any]) -> JSONResponse:
        _query(request)  # D69
        # 운영자 진입점은 CLI 다 (D20). 여기는 같은 Service 함수의 HTTP 얼굴이고
        # 인자까지 같다 — 변경 파일 목록을 받지 않는다 (D30).
        # run 행이 생긴 모든 경우에 ok: true 다. ok: false 는 그 전의 거절(VALIDATION·CONFLICT)과
        # DB 연결이 끊긴 경우의 UNAVAILABLE 뿐이다 (D32 · D100).
        # **같은 거절이 이 얼굴에도 걸린다** — CLI 에만 걸면 이 문으로 우회된다 (D37).
        # `workspce` 같은 오타는 설정된 나무로 조용히 떨어졌다 (D69).
        service.reject_unknown(body, service.INGEST_KEYS)
        # UNC·장치 경로는 무엇보다 먼저다 (D78). 그다음 라벨이 아닌 project 를 거절한다 — CLI 와 같은 함수다 (D89 ⑤ · D20).
        workspace = service.resolve_workspace(body.get("workspace"), cfg.workspace)
        project = service.require_label(body.get("project"), label)
        # `force` 는 거절의 마지막이다 (D89 ④). 이 얼굴은 자동 색인이 아니다 — `auto` 를 받지 않는다.
        force = service.require_force(body.get("force"))
        return ok(service.ingest(cfg.database_url, project, workspace, force=force))

    @app.get("/v1/events/{event_id}")
    def get_event(request: Request, event_id: int, project: str | None = None) -> JSONResponse:
        _query(request, service.GET_EVENT_KEYS)  # D69 — 필수는 Service 가 본다
        # project 는 필수다 (D35) — 없으면 Service 가 VALIDATION 으로 거절한다(서명에서 필수로 두지 않는다, D42).
        # 정수가 아닌 {id} 는 FastAPI 요청 검증이 VALIDATION 으로 접는다.
        return ok(service.get_event(cfg.database_url, event_id, project))

    @app.get("/v1/files")
    def get_file(
        request: Request,
        project: str | None = None,
        path: str | None = None,
        offset: int | None = None,
    ) -> JSONResponse:
        _query(request, service.GET_FILE_KEYS)  # D69 — 필수는 Service 가 본다
        # 뿌리는 하나다 (D37). project 는 원장의 라벨이지 경로 성분이 아니다.
        # offset 의 기본값(0)은 **Service 한 곳에만** 둔다 — 두 얼굴이 같은 값을 쓰게 (D36·D46).
        return ok(service.get_file(cfg.database_url, project, path, offset, root, label))

    @app.post("/v1/docs/proposals")
    def save_doc(request: Request, body: dict[str, Any]) -> JSONResponse:
        _query(request)  # D69 — `?base_hash=` 가 CONFLICT 검사를 건너뛰었다
        # v1 은 제안 본문과 diff 만 돌려준다. Git 에 쓰지 않는다 (D3·D38).
        return ok(service.save_doc(cfg.database_url, body, root, label))


def _query(request: Request, allowed: frozenset[str] = frozenset()) -> None:
    """질의 인자의 키를 본다 (D69) — 모르는 키, 그다음 되풀이된 키. 값은 FastAPI 가 이미 묶었다."""
    service.reject_query([k for k, _ in request.query_params.multi_items()], allowed)


def _mount_mcp(app: FastAPI, transport: object) -> None:
    """8단계 (D43). **마운트하지 않는다** — 정확히 두 경로만 잇는다.

    뿌리에 마운트하면 라우트에 걸리지 않은 모든 경로가 MCP 앱으로 흘러 D21 의 봉투가 깨지고,
    `/mcp` 에 마운트하면 `redirect_slashes` 를 끈 탓에 맨 `/mcp` 가 잡히지 않는다 (둘 다 실측).
    두 경로만 이으면 `/mcp/아무거나` 는 이 앱의 404 봉투로 돌아온다.
    """
    from . import mcp_server as mcp_tools

    # **POST 뿐이다** (D43). 세션이 없으므로 DELETE 로 끝낼 것이 없고, GET 은 SSE 를 여는데
    # 우리는 요청-응답만 쓴다. 열어 두면 계약에 없는 표면이 둘 늘어난다 (Grok 지적).
    # 다른 메서드는 이 앱의 405 를 D21 이 접어 봉투로 내보낸다.
    for path in (mcp_tools.MCP_PATH, mcp_tools.MCP_PATH + "/"):
        app.router.routes.append(Route(path, endpoint=transport, methods=["POST"]))
