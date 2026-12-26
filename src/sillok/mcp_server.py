"""MCP 도구 표면 (plan.md §7 8단계, D42–D46).

**여기에는 SQL 도 파일 접근도 없다.** 도구는 인자를 모아 `service` 함수를 인프로세스로 부르고
그 결과를 같은 봉투로 감싼다 — HTTP 얼굴과 **같은 함수, 같은 봉투**다 (D46).
HTTP 루프백을 만들지 않는다: 그 순간 "같은 함수를 탄다"는 D6·D19의 문장이 거짓이 된다.

**인자는 전부 선택이다 (D42).** 필수 판정은 Service 가 한다 — 스키마에 필수로 선언하면
SDK 가 도구를 부르기도 전에 거절하고, 모델은 계약이 약속한 거절 문구
(`필드 없으면 에러 메시지를 그대로 돌려줌`) 대신 pydantic 문구를 받는다.
기본값도 여기 복제하지 않는다. `top_k` 를 비우면 Service 가 D33 의 기본값을 쓴다.

설명문은 **짧게** 쓴다. 길면 모델이 도구를 안 고른다 (service-and-mcp.md).
"""

from __future__ import annotations

import json
import logging
from typing import Annotated, Any, Callable

from mcp.server.mcpserver import MCPServer
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import CallToolResult, TextContent
from pydantic import Field

from . import __version__, api, service
from .config import Config

log = logging.getLogger(__name__)

# D43. 표면은 이 경로와 여기에 슬래시를 붙인 것 둘뿐이다.
MCP_PATH = "/mcp"
SERVER_NAME = "sillok"

# D109. 도구를 뒤늦게 싣는 클라이언트(Claude Code)는 세션을 열 때 도구 이름과 이 글만 모델에 보인다 —
# 언제 찾고 언제 남기는지를 도구 설명에 적으면 아무도 읽지 않는다. 전문의 정본이 여기다. 고치면 D109 · D110 의 상황으로 다시 잰다.
INSTRUCTIONS = """\
문서 색인과 사건 원장이다. 모든 호출에 project 를 준다. 시키지 않아도 먼저 찾는다.
- 오류를 고치기 전, 방식을 정하거나 바꾸기 전: 전에도 있었는지 search_events 로 본다
- 규칙이나 절차가 적힌 곳을 모를 때: 파일을 훑기 전에 search_docs 로 찾는다
오류 문구나 이름의 낱말 두셋으로 찾고, 0건이면 하나로 줄여 다시 찾는다. 사건과 문서가 다르면 문서를 따른다. 오타나 설명 같은 일에는 찾지 않는다.
일을 마치기 전에 아래 가운데 하나가 있으면 시키지 않아도 save_event 로 남긴다. 일 하나에 한 건이다.
- 장애의 원인을 찾아 고쳤다
- 앞으로의 방식을 바꾸는 결정을 했거나 뒤집었다. 사건에는 언제 왜 정했는지를 적고, 새 규칙은 그것을 다루는 Git 문서를 고쳐 적는다. 그런 문서가 없으면 만들지 말고 제안만 한다
- 시도가 실패했고 까닭을 안다
평범한 커밋·머지·오타·테스트·기능 추가는 남기지 않는다. 이어받은 일이면 이미 남겼는지 search_events 로 먼저 본다.
지우는 도구가 없다. 비밀(암호·토큰·접속 문자열)과 개인정보는 질의에도 적지 않는다.
필수: project, kind(success|failure|incident|decision), title, summary(2000자까지), \
occurred_at(오프셋까지, 예 2026-01-02T09:00:00+09:00), result(success|failure|partial|unknown).
project 는 저장소의 지침이 정한 라벨이다. 없으면 환경변수 SILLOK_PROJECT, 그것도 없으면 origin 의 저장소 이름, origin 이 없으면 Git 최상위 폴더 이름이다. 그것도 없거나 그 이름이 거절되면 남기지 않는다.
일어난 시각을 모르면 알아낸 시각을 적고 summary 에 그렇다고 적는다.
원인과 조치는 root_cause, resolution 에 적고 source 는 agent 로 적는다. 모르는 선택 필드는 지어내지 않고 뺀다."""

# D73 ③. 서버가 섬기는 요청 메서드는 이 넷뿐이다 — 도구 둘과 프로토콜 자체의 둘
# (`ping` 은 핸드셰이크 세대의 생존 확인, `server/discover` 는 2026-07-28 의 `initialize` 자리).
# `initialize` 는 SDK 의 러너가 따로 쥐고 있어 처리기 사전에 없다.
SERVED_METHODS = frozenset({"ping", "server/discover", "tools/list", "tools/call"})


def _text(call: Callable[[], Any]) -> str:
    """Service 를 부르고 봉투 JSON 한 덩이를 만든다.

    **실패도 정상 결과다 (D44).** 프로토콜 오류로 접으면 `VALIDATION`·`NOT_FOUND`·`CONFLICT`
    셋이 "도구가 실패했다" 하나가 되고, 모델은 같은 인자로 재시도한다.
    코드와 문구는 `api.classify` 가 정한다 — HTTP 얼굴과 같은 매핑이어야 한다 (D46).
    """
    try:
        body: dict[str, Any] = api.envelope_ok(call())
    except Exception as exc:  # noqa: BLE001 - 계약의 코드로 접는 자리다
        code, message = api.classify(exc)
        if code == api.ErrorCode.INTERNAL:
            # 클라이언트에는 고정 문구만 가고, 무엇이 터졌는지는 서버 로그에 남는다 (D21).
            log.exception("MCP 도구에서 처리되지 않은 예외")
        body, _status = api.envelope_error(code, message)
    # **Starlette 의 JSONResponse 와 같은 인자다.** ensure_ascii=False 는 한국어를
    # \uXXXX 로 부풀리지 않기 위한 것이고, separators 는 두 얼굴의 문자열을
    # 바이트까지 같게 만든다 — D44 가 `같은 문자열` 이라고 했다 (Grok 지적).
    return json.dumps(body, ensure_ascii=False, separators=(",", ":"))


class _Server(MCPServer):
    """선언 밖 인자를 **Service 에 닿기 전에** 같은 봉투로 거절한다 (D69).

    SDK 는 도구 함수의 서명으로 인자 모델을 만들고 모르는 키를 조용히 버린다 — 오타 `root_casue` 가
    NULL 로 저장되고 `kindd` 가 필터 없는 검색이 됐다(2026-09-26 감사). HTTP 얼굴은 Service 가
    `reject_unknown` 으로 막으므로 여기서 같은 함수를 먼저 부른다. SDK 의 `extra='forbid'` 는 쓰지 않는다 —
    그 실패는 봉투가 아닌 오류라 두 얼굴이 갈린다 (D42·D44·D46).
    공개 메서드 `call_tool` 만 덮는다. 선언된 인자 이름은 공개 `list_tools` 의 입력 스키마에서 읽는다.
    """

    _declared: dict[str, frozenset[str]] | None = None

    async def call_tool(self, name, arguments, context=None):
        # 모르는 도구 이름이면 한 번 다시 읽는다 — 첫 호출 뒤에 등록된 도구가 검사를 건너뛰지 않게.
        # 그래도 없으면 SDK 가 알 수 없는 도구로 답한다.
        if self._declared is None or name not in self._declared:
            self._declared = {
                tool.name: frozenset((tool.input_schema or {}).get("properties", {}))
                for tool in await self.list_tools()
            }
        declared = self._declared.get(name)
        if declared is not None:
            text = _text(lambda: service.reject_unknown((arguments or {}).keys(), declared))
            if not json.loads(text)["ok"]:
                return CallToolResult(content=[TextContent(type="text", text=text)], is_error=False)
        return await super().call_tool(name, arguments, context)


def build(cfg: Config, ready: Callable[[], None] | None = None) -> MCPServer:
    """도구 여덟을 단 서버. 이름은 docs/service-and-mcp.md 의 MCP 도구 절이 소유한다 — 여기서 바꾸지 않는다.

    `ready` 는 도구를 부를 때마다 먼저 도는 확인이다 (D104) — stdio 만 준다. HTTP 얼굴은 뜨기 전에 끝냈다.
    """

    def run(call: Callable[[], Any]) -> str:
        def checked() -> Any:
            if ready is not None:
                ready()
            return call()

        return _text(checked)

    # version 을 넘기지 않으면 SDK 기본값이 빈 문자열이라 initialize 의
    # serverInfo.version 이 "" 로 나간다 — 에이전트가 보는 유일한 신원 표면이다 (실측).
    mcp = _Server(name=SERVER_NAME, version=__version__, instructions=INSTRUCTIONS)
    # 인스턴스의 라벨 (D90). 이 라벨의 문서만 연다 (D89 ⑤). 기동 때 한 번 정한다.
    label = service.instance_label(cfg.project, cfg.workspace)
    service.software()  # 뜰 때 읽어 둔다 (D104 ④)
    # 원문을 읽는 뿌리 (D88 ⑦). 기동 때 한 번 정한다.
    root = service.workspace_root(cfg.workspace)

    # structured_output=False: 봉투 하나만 내보낸다 (D44). 켜 두면 같은 사실이
    # 텍스트와 structuredContent 두 모양으로 나가고, 두 모양은 곧 두 계약이 된다.
    @mcp.tool(name="search_docs", description="Git 문서 검색. query 필수", structured_output=False)
    def search_docs(
        project: str | None = None,
        query: str | None = None,
        top_k: int | None = None,
        doc_type: str | None = None,
        status: str | None = None,
        module: str | None = None,
    ) -> str:
        body = {
            "project": project,
            "query": query,
            "top_k": top_k,
            "doc_type": doc_type,
            "status": status,
            "module": module,
        }
        # D49. 얼굴을 원장에 남긴다. 인자가 아니라 호출자가 자기를 밝히는 값이라
        # 도구 스키마에도 body 에도 넣지 않는다 — 넣으면 HTTP 호출자가 mcp 를 위장한다.
        return run(lambda: service.search_docs(cfg.database_url, body, client="mcp"))

    @mcp.tool(
        name="search_events",
        description="사건 원장 검색. 필터 먼저, query 는 선택",
        structured_output=False,
    )
    def search_events(
        project: str | None = None,
        query: str | None = None,
        kind: str | None = None,
        module: str | None = None,
        since: str | None = None,
        until: str | None = None,
        top_k: int | None = None,
    ) -> str:
        body = {
            "project": project,
            "query": query,
            "kind": kind,
            "module": module,
            "since": since,
            "until": until,
            "top_k": top_k,
        }
        return run(lambda: service.search_events(cfg.database_url, body, client="mcp"))

    @mcp.tool(name="get_event", description="이벤트 원문 하나", structured_output=False)
    def get_event(event_id: int | None = None, project: str | None = None) -> str:
        return run(lambda: service.get_event(cfg.database_url, event_id, project))

    @mcp.tool(
        name="get_file", description="색인된 문서의 원문 창 (4000자)", structured_output=False
    )
    def get_file(
        project: str | None = None, path: str | None = None, offset: int | None = None
    ) -> str:
        return run(
            lambda: service.get_file(cfg.database_url, project, path, offset, root, label)
        )

    @mcp.tool(
        name="save_event",
        description="사건을 원장에 남긴다. 필수 필드 없으면 거절",
        structured_output=False,
    )
    def save_event(
        project: str | None = None,
        kind: str | None = None,
        title: str | None = None,
        summary: str | None = None,
        occurred_at: str | None = None,
        result: str | None = None,
        module: str | None = None,
        root_cause: str | None = None,
        resolution: str | None = None,
        severity: str | None = None,
        resolved_at: str | None = None,
        source: str | None = None,
        related_doc_path: str | None = None,
        payload: dict[str, Any] | None = None,
        created_by: str | None = None,
        # strict — SDK 의 넓힘(D42)이 `true` 를 1 로 바꾸면 엉뚱한 사건에 이어지고, 원장이라 고칠 수 없다.
        repeats: Annotated[int | None, Field(strict=True, description="같은 원인으로 먼저 났던 사건의 id")] = None,
        supersedes: Annotated[
            int | None,
            Field(strict=True, description="거기 적힌 원인·조치·결정이 이제 틀린 사건의 id. repeats 와 같은 id 여도 된다"),
        ] = None,
    ) -> str:
        body = {
            "project": project,
            "kind": kind,
            "title": title,
            "summary": summary,
            "occurred_at": occurred_at,
            "result": result,
            "module": module,
            "root_cause": root_cause,
            "resolution": resolution,
            "severity": severity,
            "resolved_at": resolved_at,
            "source": source,
            "related_doc_path": related_doc_path,
            "payload": payload,
            "created_by": created_by,
            "repeats": repeats,
            "supersedes": supersedes,
        }
        # source 를 비우면 Service 가 기본값 agent 를 넣는다 (D25). 여기서 채우지 않는다.
        return run(lambda: service.save_event(cfg.database_url, _without_none(body)))

    @mcp.tool(
        name="save_doc", description="문서 패치 제안. Git 에 쓰지 않는다", structured_output=False
    )
    def save_doc(
        project: str | None = None,
        path: str | None = None,
        body: str | None = None,
        base_hash: str | None = None,
    ) -> str:
        request = {"project": project, "path": path, "body": body, "base_hash": base_hash}
        return run(lambda: service.save_doc(cfg.database_url, request, root, label))

    @mcp.tool(
        name="event_stats", description="사건 집계. 벡터를 쓰지 않는다", structured_output=False
    )
    def event_stats(
        project: str | None = None, module: str | None = None, since: str | None = None
    ) -> str:
        return run(
            lambda: service.event_stats(
                cfg.database_url, project, module, api.since_filter(since)
            )
        )

    @mcp.tool(name="kb_status", description="현황. 검색이 비면 last_run, 남의 글이면 index_origin", structured_output=False)
    def kb_status(project: str | None = None) -> str:
        return run(lambda: service.kb_status(cfg.database_url, project))

    _serve_only(mcp, SERVED_METHODS)
    return mcp


def _serve_only(server: MCPServer, methods: frozenset[str]) -> None:
    """허용 목록 밖의 요청 처리기를 걷어낸다 (D73 ③).

    `MCPServer` 는 resources·prompts·`subscriptions/listen` 처리기를 기본으로 달고, SDK 는 capabilities 를
    **처리기의 유무**로 유도한다. 그래서 v1 에 없는 표면(D42–D46)이 빈 목록으로 답하고 광고까지 됐다 —
    2026-07-28 의 `server/discover` 는 세 표면 모두 `listChanged: true` 였다(실측).
    처리기를 걷어내면 그 메서드는 `Method not found` 이고 광고에서도 빠진다.
    처리기를 `Method not found` 를 던지는 것으로 바꿔 달면 유무가 그대로라 광고가 남는다.

    **SDK 의 비공개 사전을 만진다** — resources·prompts 는 끄는 공개 API 가 없다(`subscriptions/listen` 의
    `subscriptions=False` 는 2.3.0 에 생겼지만 셋을 한 길로 다룬다). 허용 목록이라 SDK 가 기본 처리기를
    더해도 따라 들어오지 않는다. SDK 를 올려 이 자리가 바뀌면 test_mcp.py 의 광고·`Method not found`
    검사가 두 세대·두 전송에서 운다.
    """
    handlers = server._lowlevel_server._request_handlers  # noqa: SLF001 - 위 설명
    for method in [m for m in handlers if m not in methods]:
        del handlers[method]


def _without_none(body: dict[str, Any]) -> dict[str, Any]:
    """비운 인자를 아예 없는 것으로 만든다.

    `build_event` 는 `body.get(f) in (None, "")` 로 필수를 보므로 결과는 같지만,
    `source` 처럼 **없을 때 기본값이 붙는** 필드는 키가 없어야 그 규칙이 그대로 돈다.
    """
    return {k: v for k, v in body.items() if v is not None}


class Transport:
    """ASGI 핸들러. **마운트가 아니라 두 경로에만 붙는다** (D43).

    마운트하면 그 아래 아무 경로나 SDK 의 맨 `Not Found` 를 돌려주어 D21 의 봉투가 깨진다.
    """

    def __init__(self, server: MCPServer) -> None:
        self._server = server

    async def __call__(self, scope, receive, send) -> None:
        await self._server.session_manager.handle_request(scope, receive, send)


def transport(server: MCPServer) -> Transport:
    """전송을 만든다. **세션을 두지 않고 응답은 JSON 이다** (D43).

    `session_manager` 는 `streamable_http_app()` 을 한 번 부른 뒤에야 생긴다(실측).
    그래서 여기서 부르고 만들어진 앱은 쓰지 않는다 — 우리가 쓰는 것은 세션 관리자뿐이다.

    **SDK 의 DNS 리바인딩 보호는 두 모드 모두 끈다** (D67). 경계는 앱에 하나씩 있다 —
    로컬 모드는 `api.HostGate`, 노출 모드는 `api.BearerGate`. SDK 의 루프백 목록은 게이트보다
    좁아서(포트 필수·http 만) 켜 두면 게이트가 통과시킨 요청을 `/mcp` 만 평문 421·403 으로
    거절했고(2026-09-26 리뷰 실측), 노출 모드에서는 맞는 토큰에도 421 이었다.
    """
    server.streamable_http_app(
        streamable_http_path="/",
        json_response=True,
        stateless_http=True,
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
        # D68. 앱의 본문 상한과 같은 수를 **명시한다** — SDK 기본값에 기대면 SDK 가 수를 바꾸는 날
        # `/mcp` 만 평문 413 으로 갈린다. 같은 수·같은 비교(`>`)라 앱 층이 먼저 거절한다.
        max_request_body_size=api.BODY_MAX,
    )
    return Transport(server)
