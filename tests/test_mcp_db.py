"""D46 — 두 얼굴이 같은 것을 내는가. **여기가 그 판정 기준이다.**

같은 인자로 Service 함수를 직접 부른 결과와 `tools/call` 이 돌려준 텍스트를
**글자까지 같은 봉투**로 대조한다. HTTP 상태코드와 JSON-RPC 껍데기는 대조에서 뺀다 —
전송이 다르니 당연히 다르다. `UNAUTHORIZED` 는 HTTP 전용이라 대상이 아니다.

**두 세대로 돈다** (D73). 핸드셰이크 세대와 2026-07-28 이 같은 Service 를 같은 봉투로 낸다 —
`client` 픽스처가 세대를 갈라 이 파일의 모든 검사를 두 번 태운다.

DB 가 필요하므로 D22 의 `--profile test` 에서 돈다.
"""

from __future__ import annotations

import ast
import json
import threading
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from sillok import api, ingest as ingest_rules, service
from sillok.config import Config

from dbcheck import DSN, needs_db, require_walk

import mcpwire
from mcpwire import ERAS

PROJECT = "t_step8"
FM = "---\ntitle: T\ndoc_type: other\nstatus: current\nmodule: null\n---\n\n"
ONE = FM + "# 하나\n\n본문 한 줄 가나다\n"
HEADERS = {
    "Content-Type": "application/json",
    "Accept": "application/json, text/event-stream",
    "Host": "127.0.0.1:8080",
}

pytestmark = needs_db


@pytest.fixture
def ws(tmp_path, db):
    def wipe():
        for table in ("kb_query_logs", "kb_ingest_runs", "kb_documents", "kb_events"):
            db.execute(f"DELETE FROM {table} WHERE project = %s", (PROJECT,))

    require_walk()
    wipe()
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "one.md").write_text(ONE, encoding="utf-8")
    service.ingest(DSN, PROJECT, str(tmp_path))
    yield tmp_path
    wipe()


@pytest.fixture
def event(ws):
    return service.save_event(
        DSN,
        {
            "project": PROJECT,
            "kind": "failure",
            "title": "제목",
            "summary": "요약 가나다",
            "occurred_at": "2026-08-31T09:00:00Z",
            "result": "failure",
        },
    )["id"]


@pytest.fixture(params=ERAS)
def client(request, ws):
    cfg = Config(
        database_url=DSN,
        host="127.0.0.1",
        port=8080,
        workspace=str(ws),
        bearer_token="",
    )
    with TestClient(api.create_app(cfg)) as c:
        c.mcp_era = request.param  # call() 이 읽는다
        yield c


def call(client: TestClient, name: str, arguments: dict) -> dict:
    """그 세대로 도구를 부른다. 결과가 정말 그 세대의 길로 왔는지는 `mcpwire.result` 가 본다."""
    params = {"name": name, "arguments": arguments}
    result = mcpwire.result(mcpwire.post(client, "tools/call", params, client.mcp_era), client.mcp_era)
    assert result.get("isError") is False, result
    return json.loads(result["content"][0]["text"])


def direct(fn, *args, **kwargs) -> dict:
    """Service 를 직접 불러 **같은 봉투**를 만든다. 매핑은 api.classify 하나뿐이다."""
    try:
        return api.envelope_ok(fn(*args, **kwargs))
    except Exception as exc:  # noqa: BLE001
        body, _status = api.envelope_error(*api.classify(exc))
        return body


def compare(client: TestClient, name: str, arguments: dict, fn, *args) -> dict:
    mine = direct(fn, *args)
    theirs = call(client, name, arguments)
    assert theirs == mine, f"{name}: 두 얼굴이 다르다"
    return theirs


# --- 성공 (D46) --------------------------------------------------------------


def test_kb_status_matches(client):
    body = compare(client, "kb_status", {"project": PROJECT}, service.kb_status, DSN, PROJECT)
    assert body["ok"] is True and body["data"]["documents"] == 1


def test_the_two_faces_agree_byte_for_byte(client):
    """D44 는 `같은 문자열` 이라고 했다. 파싱해서 같은 것으로는 부족하다 —

    한쪽이 들여쓰기를 바꾸면 그 문장이 조용히 거짓이 된다 (Grok 지적).
    """
    http = client.get(f"/v1/status?project={PROJECT}", headers=HEADERS)
    params = {"name": "kb_status", "arguments": {"project": PROJECT}}
    rpc = mcpwire.result(mcpwire.post(client, "tools/call", params, client.mcp_era), client.mcp_era)
    text = rpc["content"][0]["text"]
    assert text == http.text


def test_event_stats_matches(client, event):
    compare(
        client,
        "event_stats",
        {"project": PROJECT},
        service.event_stats,
        DSN,
        PROJECT,
        None,
        None,
    )


def test_search_docs_matches(client):
    body = compare(
        client,
        "search_docs",
        {"project": PROJECT, "query": "가나다"},
        service.search_docs,
        DSN,
        {"project": PROJECT, "query": "가나다"},
    )
    assert body["data"]["results"], "검색이 비면 이 대조가 아무것도 보지 않는다"


def test_search_events_matches(client, event):
    body = compare(
        client,
        "search_events",
        {"project": PROJECT, "query": "가나다"},
        service.search_events,
        DSN,
        {"project": PROJECT, "query": "가나다"},
    )
    assert body["data"]["results"]


def test_get_event_matches(client, event):
    body = compare(
        client,
        "get_event",
        {"event_id": event, "project": PROJECT},
        service.get_event,
        DSN,
        event,
        PROJECT,
    )
    assert body["data"]["id"] == event


def test_get_file_matches(client, ws):
    body = compare(
        client,
        "get_file",
        {"project": PROJECT, "path": "docs/one.md"},
        service.get_file,
        DSN,
        PROJECT,
        "docs/one.md",
        None,
        str(ws),
    )
    assert body["data"]["text"] == ONE


def test_save_doc_matches(client, ws):
    body = compare(
        client,
        "save_doc",
        {"project": PROJECT, "path": "docs/one.md", "body": ONE},
        service.save_doc,
        DSN,
        {"project": PROJECT, "path": "docs/one.md", "body": ONE},
        str(ws),
    )
    assert body["data"]["proposal"]["diff"] == ""


def test_save_event_writes_one_row(client, db, ws):
    """id 가 매번 달라 봉투를 대조할 수 없다. **행이 하나 생기는지**로 본다 (D24: 멱등이 아니다)."""
    before = db.execute(
        "SELECT count(*) AS n FROM kb_events WHERE project = %s", (PROJECT,)
    ).fetchone()["n"]
    body = call(
        client,
        "save_event",
        {
            "project": PROJECT,
            "kind": "decision",
            "title": "MCP 로 남긴다",
            "summary": "요약",
            "occurred_at": "2026-09-02T09:00:00Z",
            "result": "success",
        },
    )
    assert body["ok"] is True and isinstance(body["data"]["id"], int)
    after = db.execute(
        "SELECT count(*) AS n FROM kb_events WHERE project = %s", (PROJECT,)
    ).fetchone()["n"]
    assert after == before + 1

    # 저장한 것을 MCP 로 다시 읽어도 같은 행이다 — 두 도구가 같은 원장을 본다.
    got = call(client, "get_event", {"event_id": body["data"]["id"], "project": PROJECT})
    assert got["data"]["title"] == "MCP 로 남긴다"
    assert got["data"]["source"] == "agent", "source 를 비우면 Service 가 기본값을 넣는다 (D25)"


def test_the_indexed_hash_is_what_save_doc_compares(client, ws):
    """MCP 로 들어온 제안도 **지금 파일**과 대조된다 (D41). 얼굴이 달라도 규칙은 하나다."""
    digest = ingest_rules.content_hash(ONE)
    body = call(
        client,
        "save_doc",
        {
            "project": PROJECT,
            "path": "docs/one.md",
            "body": ONE + "덧붙임\n",
            "base_hash": f"sha256:{digest}",
        },
    )
    assert body["ok"] is True
    assert body["data"]["proposal"]["diff"].startswith("--- a/docs/one.md")


# --- 오류 (D46: 그 도구가 낼 수 있는 코드를 전부) -----------------------------
#
# **표가 곧 검사다** (감사 F076). 한 행이 (도구, 코드, MCP 인자, Service 호출) 이고,
# `test_each_error_matches` 가 행마다 두 얼굴을 대조한 뒤 **돌아온 코드가 그 행의 코드인지**까지 본다 —
# 그래서 표의 (도구, 코드) 는 선언이 아니라 관측이다. `test_the_table_covers_every_code_every_tool_can_emit`
# 가 그 집합을 `EMITS` 와 맞추고, `EMITS` 의 도구를 서버가 광고하는 도구와 맞춘다 —
# 도구가 늘면 표에서 빠뜨릴 수 없다.
#
# 옛 본문은 같은 약속을 주석으로만 달았다. 단언이 없어 `get_event` 의 `VALIDATION` 과
# `kb_status` 말고 일곱 도구의 `INTERNAL` 이 빠진 채 초록이었다.

# 도구마다 낼 수 있는 오류 코드 (D46). `UNAUTHORIZED` 는 HTTP 전용이라 대상이 아니다.
# - `VALIDATION`·`INTERNAL` — 여덟 다 낸다. 모두 `project` 를 검증하고(D35) 모두 DB 를 만진다
# - `NOT_FOUND` — **하나를 지목한 조회**만 낸다 (D35). `get_event`·`get_file`, 그리고 `get_file` 과
#   같은 판정을 받는 `save_doc` (D36·D38). 집합 질의는 404 가 아니라 빈 결과다
# - `CONFLICT` — `save_doc` 의 `base_hash` 뿐이다 (D38). ingest 의 `CONFLICT`(D32) 는 MCP 에 없다 (D64)
# - `BUSY` — 여덟 다 낸다. DB 를 만지는 자리(`service.connect`)가 자리를 잡는다 (D82)
EMITS = {
    "search_docs": {"VALIDATION", "INTERNAL", "BUSY"},
    "search_events": {"VALIDATION", "INTERNAL", "BUSY"},
    "get_event": {"VALIDATION", "NOT_FOUND", "INTERNAL", "BUSY"},
    "get_file": {"VALIDATION", "NOT_FOUND", "INTERNAL", "BUSY"},
    "save_event": {"VALIDATION", "INTERNAL", "BUSY"},
    "save_doc": {"VALIDATION", "NOT_FOUND", "CONFLICT", "INTERNAL", "BUSY"},
    "event_stats": {"VALIDATION", "INTERNAL", "BUSY"},
    "kb_status": {"VALIDATION", "INTERNAL", "BUSY"},
}

# `INTERNAL` 은 죽은 DSN 으로 낸다. 두 얼굴이 **같은 Service 호출**에서 같은 고장을 만나야
# 대조가 된다 — 얼굴 하나에만 고장을 넣으면 같은 자리가 아니다. 포트 1 은 아무도 듣지 않는다.
DEAD_DSN = "postgresql://sillok:x@127.0.0.1:1/sillok"
STALE_HASH = "sha256:" + "0" * 64
VALID_EVENT = {
    "project": PROJECT,
    "kind": "decision",
    "title": "제목",
    "summary": "요약",
    "occurred_at": "2026-09-02T09:00:00Z",
    "result": "success",
}


@dataclass(frozen=True)
class Case:
    """한 행. 인자는 호출마다 새로 만든다 — Service 가 dict 를 건드려도 다음 세대가 같은 것을 받는다."""

    tool: str
    code: str
    arguments: Callable[[dict], dict]  # ctx → MCP 인자
    fn: Callable[..., Any]  # Service 함수
    args: Callable[[str, dict], tuple]  # (dsn, ctx) → Service 인자
    message: str | None = None  # 문구까지 못 박을 때


CASES = (
    # --- VALIDATION ---
    Case(
        "search_docs", "VALIDATION",
        lambda c: {"project": PROJECT},
        service.search_docs, lambda dsn, c: (dsn, {"project": PROJECT}),
    ),
    Case(
        "search_events", "VALIDATION",
        lambda c: {"project": PROJECT, "top_k": 99},
        service.search_events, lambda dsn, c: (dsn, {"project": PROJECT, "top_k": 99}),
    ),
    Case(
        # D76 — Postgres 가 해석하지 못하는 질의. 두 얼굴이 같은 고정 문구를 낸다
        "search_events", "VALIDATION",
        lambda c: {"project": PROJECT, "query": "-" * 33},
        service.search_events, lambda dsn, c: (dsn, {"project": PROJECT, "query": "-" * 33}),
        message="query could not be parsed",
    ),
    Case(
        "get_event", "VALIDATION",
        lambda c: {"project": PROJECT},
        service.get_event, lambda dsn, c: (dsn, None, PROJECT),
    ),
    Case(
        "get_file", "VALIDATION",
        lambda c: {"project": PROJECT, "path": "docs/one.md", "offset": -1},
        service.get_file, lambda dsn, c: (dsn, PROJECT, "docs/one.md", -1, c["ws"]),
    ),
    Case(
        "save_event", "VALIDATION",
        lambda c: {"project": PROJECT},
        service.save_event, lambda dsn, c: (dsn, {"project": PROJECT}),
    ),
    Case(
        "save_doc", "VALIDATION",
        lambda c: {"project": PROJECT, "path": "docs/one.md", "body": "x", "base_hash": "없는접두사"},
        service.save_doc,
        lambda dsn, c: (
            dsn,
            {"project": PROJECT, "path": "docs/one.md", "body": "x", "base_hash": "없는접두사"},
            c["ws"],
        ),
    ),
    # `since` 의 파싱은 **얼굴**이 한다 (`api.since_filter`). Service 를 직접 부르면
    # 이미 datetime 이라 같은 자리가 아니다 — D46 의 대조는 *같은 Service 호출*이 기준이다.
    # 그래서 event_stats 는 Service 자신이 내는 거절로 민다.
    Case(
        "event_stats", "VALIDATION",
        lambda c: {"project": "has/slash"},
        service.event_stats, lambda dsn, c: (dsn, "has/slash"),
    ),
    Case(
        "kb_status", "VALIDATION",
        lambda c: {"project": "has/slash"},
        service.kb_status, lambda dsn, c: (dsn, "has/slash"),
    ),
    # --- NOT_FOUND --- 없는 id 와 남의 id 는 같은 응답이다 (D35)
    Case(
        "get_event", "NOT_FOUND",
        lambda c: {"event_id": c["event"], "project": PROJECT + "_other"},
        service.get_event, lambda dsn, c: (dsn, c["event"], PROJECT + "_other"),
    ),
    Case(
        "get_file", "NOT_FOUND",
        lambda c: {"project": PROJECT, "path": "docs/none.md"},
        service.get_file, lambda dsn, c: (dsn, PROJECT, "docs/none.md", None, c["ws"]),
    ),
    # 색인에 없는 경로의 제안은 `NOT_FOUND` 다 (D36·D38).
    Case(
        "save_doc", "NOT_FOUND",
        lambda c: {"project": PROJECT, "path": "docs/없는문서.md", "body": "x", "base_hash": STALE_HASH},
        service.save_doc,
        lambda dsn, c: (
            dsn,
            {"project": PROJECT, "path": "docs/없는문서.md", "body": "x", "base_hash": STALE_HASH},
            c["ws"],
        ),
    ),
    # --- CONFLICT --- ingest 의 고정 문구를 쓰지 않는다 (D38)
    Case(
        "save_doc", "CONFLICT",
        lambda c: {"project": PROJECT, "path": "docs/one.md", "body": ONE, "base_hash": STALE_HASH},
        service.save_doc,
        lambda dsn, c: (
            dsn,
            {"project": PROJECT, "path": "docs/one.md", "body": ONE, "base_hash": STALE_HASH},
            c["ws"],
        ),
        message=service.BASE_HASH_MESSAGE,
    ),
    # --- INTERNAL --- 인자는 전부 **통과하는 것**이다. 검증에서 걸리면 DB 에 닿지 않는다
    Case(
        "search_docs", "INTERNAL",
        lambda c: {"project": PROJECT, "query": "가나다"},
        service.search_docs, lambda dsn, c: (dsn, {"project": PROJECT, "query": "가나다"}),
    ),
    Case(
        "search_events", "INTERNAL",
        lambda c: {"project": PROJECT},
        service.search_events, lambda dsn, c: (dsn, {"project": PROJECT}),
    ),
    Case(
        "get_event", "INTERNAL",
        lambda c: {"event_id": c["event"], "project": PROJECT},
        service.get_event, lambda dsn, c: (dsn, c["event"], PROJECT),
    ),
    Case(
        "get_file", "INTERNAL",
        lambda c: {"project": PROJECT, "path": "docs/one.md"},
        service.get_file, lambda dsn, c: (dsn, PROJECT, "docs/one.md", None, c["ws"]),
    ),
    Case(
        "save_event", "INTERNAL",
        lambda c: dict(VALID_EVENT),
        service.save_event, lambda dsn, c: (dsn, dict(VALID_EVENT)),
    ),
    Case(
        "save_doc", "INTERNAL",
        lambda c: {"project": PROJECT, "path": "docs/one.md", "body": ONE},
        service.save_doc,
        lambda dsn, c: (dsn, {"project": PROJECT, "path": "docs/one.md", "body": ONE}, c["ws"]),
    ),
    Case(
        "event_stats", "INTERNAL",
        lambda c: {"project": PROJECT},
        service.event_stats, lambda dsn, c: (dsn, PROJECT),
    ),
    Case(
        "kb_status", "INTERNAL",
        lambda c: {"project": PROJECT},
        service.kb_status, lambda dsn, c: (dsn, PROJECT),
    ),
)
# --- BUSY --- (D82) INTERNAL 행과 같은 인자다 — 검증을 지나 DB 에 닿아야 자리를 청한다
CASES += tuple(replace(c, code="BUSY") for c in CASES if c.code == "INTERNAL")


@contextmanager
def _dead_twin(era: str, ws):
    """같은 세대의 클라이언트를 **죽은 DSN** 으로 하나 더 세운다. 작업 나무는 같다."""
    cfg = Config(
        database_url=DEAD_DSN,
        host="127.0.0.1",
        port=8080,
        workspace=str(ws),
        bearer_token="",
    )
    with TestClient(api.create_app(cfg)) as c:
        c.mcp_era = era
        yield c


@pytest.mark.parametrize("case", CASES, ids=lambda c: f"{c.tool}-{c.code}" + (f"-{c.message}" if c.message else ""))
def test_each_error_matches(case, client, event, ws, monkeypatch):
    """두 얼굴이 같은 봉투를 내고, **그 봉투의 코드가 표의 코드다** (D46)."""
    ctx = {"event": event, "ws": str(ws)}
    if case.code == "BUSY":
        # 자리가 하나도 없는 문으로 바꾼다 — 두 얼굴이 같은 프로세스의 같은 문을 지난다 (D82)
        monkeypatch.setattr(service, "_SLOTS", threading.BoundedSemaphore(1))
        service._SLOTS.acquire()
        body = compare(client, case.tool, case.arguments(ctx), case.fn, *case.args(DSN, ctx))
        assert body["error"] == {"code": "BUSY", "message": service.BUSY_MESSAGE}, body
    elif case.code == "INTERNAL":
        with _dead_twin(client.mcp_era, ws) as dead:
            body = compare(dead, case.tool, case.arguments(ctx), case.fn, *case.args(DEAD_DSN, ctx))
        assert body["error"] == {"code": "INTERNAL", "message": "internal error"}, body
    else:
        body = compare(client, case.tool, case.arguments(ctx), case.fn, *case.args(DSN, ctx))
    assert body["ok"] is False and body["error"]["code"] == case.code, (case.tool, body)
    if case.message is not None:
        assert body["error"]["message"] == case.message


def test_the_table_covers_every_code_every_tool_can_emit(client):
    """`EMITS` 의 도구가 서버가 광고하는 도구이고, 표가 `EMITS` 의 칸을 하나도 빠뜨리지 않는다."""
    listed = mcpwire.result(mcpwire.post(client, "tools/list", None, client.mcp_era), client.mcp_era)
    assert set(EMITS) == {t["name"] for t in listed["tools"]}, "광고하는 도구와 EMITS 가 다르다"
    universe = set(api.STATUS_FOR_CODE) - {api.ErrorCode.UNAUTHORIZED}
    for tool, codes in EMITS.items():
        assert codes <= universe, (tool, codes - universe)
        # 바닥이다. 여덟 다 project 를 검증하고 DB 를 만진다 — EMITS 와 표를 함께 줄여도 여기서 걸린다.
        assert {"VALIDATION", "INTERNAL"} <= codes, tool
    covered = {(c.tool, c.code) for c in CASES}
    wanted = {(tool, code) for tool, codes in EMITS.items() for code in codes}
    assert covered == wanted, {"빠졌다": sorted(wanted - covered), "남는다": sorted(covered - wanted)}


# --- EMITS 를 코드에서 유도해 맞춘다 ----------------------------------------------------------
#
# EMITS 는 손으로 쓴 선언이다. 위 완결성 검사는 표가 EMITS 를 덮는지만 보므로, **EMITS 와 표를 함께
# 줄이거나**(get_event 의 NOT_FOUND) **Service 에 새 오류 경로를 더해도**(search_events 의 NotFound)
# 초록이었다 (2026-12-08 리뷰 실측). 그래서 같은 집합을 코드에서 한 번 더 유도해 둘을 맞춘다.
#
# 출발점은 **MCP 도구 함수**다 — 이름이 같은 Service 함수에서 출발하면 도구가 다른 함수를 부르게
# 바뀌어도 초록이었다. 그리고 `sillok` 의 **모든 모듈**을 걷는다 — `service.py` 만 읽으면 `api` 의
# 길이 유도 밖에 섰다 (둘 다 2회차 리뷰 실측).

SRC_DIR = Path(service.__file__).parent
# 문자열로 이름을 찾아 부르는 길. 정적 걸음이 따라가지 못하므로 소스에 없음을 잠근다.
_DYNAMIC = {"globals", "locals", "vars", "eval", "exec", "__import__", "import_module"}


@dataclass(frozen=True)
class _Module:
    defs: dict[str, ast.AST]  # 모듈 수준 이름 → 걸을 노드 (함수·클래스·대입)
    imports: dict[str, tuple[str, str | None]]  # 지역 이름 → (모듈, None=모듈 자체 | 그 모듈의 이름)
    contract: dict[str, str]  # 모듈 수준 이름 → 그 이름이 묶인 계약 예외의 코드 (별칭·하위 클래스 포함)


def _contract_codes(module: Any) -> dict[str, str]:
    """모듈 수준 이름 중 `sillok` 이 정의한 예외 클래스에 묶인 것 → 코드. 별칭(`_Gone = NotFound`)도 든다.

    매핑은 `api.classify` 하나뿐이다 (D46) — 여기서 다시 쓰지 않는다. INTERNAL 로 접히는 것은 계약 예외가 아니다.
    """
    message = sorted(api.NOT_FOUND_MESSAGES)[0]  # NotFound 는 계약 밖 문구를 INTERNAL 로 접는다 — 계약 안의 것을 준다
    out = {}
    for name, value in vars(module).items():
        if isinstance(value, type) and issubclass(value, Exception) and value.__module__.startswith("sillok."):
            code = api.classify(value(message))[0]
            if code != "INTERNAL":
                out[name] = code
    return out


def _modules() -> dict[str, _Module]:
    out = {}
    for path in sorted(SRC_DIR.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        defs: dict[str, ast.AST] = {}
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                defs[node.name] = node
            elif isinstance(node, (ast.Assign, ast.AnnAssign)):
                for target in node.targets if isinstance(node, ast.Assign) else [node.target]:
                    if isinstance(target, ast.Name):
                        defs[target.id] = node
        imports: dict[str, tuple[str, str | None]] = {}
        # 함수 안의 import 도 센다 (api 의 `from . import mcp_server as mcp_tools`). 넓게 잡는 쪽이다.
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.level == 1:
                for alias in node.names:
                    local = alias.asname or alias.name
                    imports[local] = (alias.name, None) if node.module is None else (node.module, alias.name)
        if path.stem == "__init__":
            contract = {}
        else:
            contract = _contract_codes(__import__(f"sillok.{path.stem}", fromlist=["_"]))
        out[path.stem] = _Module(defs, imports, contract)
    return out


def _tool_functions() -> dict[str, ast.AST]:
    """`mcp_server` 의 `@mcp.tool(name=...)` 함수들. 이름은 데코레이터의 `name=` 이다."""
    tree = ast.parse((SRC_DIR / "mcp_server.py").read_text(encoding="utf-8"))
    out = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef):
            for deco in node.decorator_list:
                if isinstance(deco, ast.Call) and getattr(deco.func, "attr", None) == "tool":
                    names = [k.value.value for k in deco.keywords if k.arg == "name"]
                    assert len(names) == 1, f"도구 이름이 데코레이터에 없다: {node.name}"
                    out[names[0]] = node
    return out


# 잡는 **표** — 각 줄의 첫 칸이 예외 종류이고 `classify` 가 그것을 `isinstance` 로만 읽는다 (C3, 2026-12-19).
# 표를 모듈 수준 대입으로 옮기자 그 참조가 `isinstance` 밖으로 나가 모든 도구가 다섯 코드를 다 낸다고 셌다(CI 실측).
# 표가 정말 잡기에만 쓰이는지는 `test_the_catch_table_is_only_read_by_isinstance` 가 잠근다.
_CATCH_TABLES = {("api", "CONTRACT_FAILURES")}  # (모듈, 이름) — 다른 모듈의 같은 이름은 예외가 아니다 (리뷰 실측)


def _catching(node: ast.AST, mod_name: str) -> set[int]:
    """예외를 **잡는** 자리의 노드 — `except X` 의 X, `isinstance(e, X)`·`issubclass(e, X)` 의 X,
    그리고 잡는 표(`_CATCH_TABLES`)의 각 줄 첫 칸.

    여기서 계약 예외를 참조하는 것은 그 코드를 내는 길이 아니다 (`api.classify` 가 다섯을 다 참조한다).
    """
    out: set[int] = set()
    if (
        isinstance(node, (ast.Assign, ast.AnnAssign))
        and any(isinstance(t, ast.Name) and (mod_name, t.id) in _CATCH_TABLES
                for t in (node.targets if isinstance(node, ast.Assign) else [node.target]))
        and isinstance(node.value, ast.Tuple)
    ):
        for row in node.value.elts:
            assert isinstance(row, ast.Tuple) and row.elts, "잡는 표의 줄은 (예외 종류, 접기) 다"
            out |= {id(n) for n in ast.walk(row.elts[0])}
    for sub in ast.walk(node):
        if isinstance(sub, ast.ExceptHandler) and sub.type is not None:
            out |= {id(n) for n in ast.walk(sub.type)}
        elif (
            isinstance(sub, ast.Call)
            and isinstance(sub.func, ast.Name)
            and sub.func.id in {"isinstance", "issubclass"}
            and len(sub.args) == 2
        ):
            out |= {id(n) for n in ast.walk(sub.args[1])}
    return out


def raisable_codes(tool: str) -> set[str]:
    """MCP 도구 `tool` 이 닿는 코드가 낼 수 있는 계약 예외의 코드. DB 에 닿으면(`service.connect`) INTERNAL.

    - 이름 참조를 **전부** 따라간다 — 호출이 아니어도 넘겨진 함수일 수 있다. 클래스를 참조하면 그 본문
      (메서드) 전체를, 모듈 수준 대입을 참조하면 그 오른쪽을 걷는다. `모듈.이름` 은 그 모듈로 건너간다
    - 계약 예외는 `raise` 가 아니라 **참조**를 센다 — 변수에 담았다 던지기·별칭·팩토리에 넘기기가 다 든다.
      잡는 자리(`except`·`isinstance`)의 참조만 뺀다
    - 공통 관문 `_Server` (선언 밖 인자 거절, D69) 도 출발점이다

    넓게 잡으면 붉어질 뿐 조용히 빠지지 않는다. 문자열로 이름을 찾는 길은 따라가지 못하므로
    아래 검사가 그 길이 없음을 잠근다.
    """
    modules = _modules()
    stack: list[tuple[str, ast.AST]] = [
        ("mcp_server", _tool_functions()[tool]),
        ("mcp_server", modules["mcp_server"].defs["_Server"]),
    ]
    seen: set[tuple[str, str]] = set()
    codes: set[str] = set()
    while stack:
        mod_name, node = stack.pop()
        mod = modules[mod_name]
        catching = _catching(node, mod_name)
        for sub in ast.walk(node):
            ref = None
            if isinstance(sub, ast.Name):
                if sub.id in mod.defs or sub.id in mod.contract:
                    ref = (mod_name, sub.id)
                elif sub.id in mod.imports and mod.imports[sub.id][1] is not None:
                    ref = mod.imports[sub.id]
            elif isinstance(sub, ast.Attribute) and isinstance(sub.value, ast.Name):
                imported = mod.imports.get(sub.value.id)
                if imported and imported[1] is None:
                    ref = (imported[0], sub.attr)
            if ref is None or ref[0] not in modules:
                continue
            target = modules[ref[0]]
            if ref[1] in target.contract and id(sub) not in catching:
                codes.add(target.contract[ref[1]])
            if ref[1] in target.defs and ref not in seen:
                seen.add(ref)
                stack.append((ref[0], target.defs[ref[1]]))
    if ("service", "connect") in seen:
        codes.add("INTERNAL")
    return codes


def test_the_catch_table_is_only_read_by_isinstance():
    """`_CATCH_TABLES` 가 첫 칸을 잡는 자리로 세는 근거를 잠근다.

    ① 소스 **전체**에서 표를 읽는 곳(`이름` · `모듈.이름`)은 `api` 의 `for kind, fold in 표` 루프 둘뿐이다 —
       다른 모듈이 `api.CONTRACT_FAILURES[i][0]` 를 꺼내 던지는 길이 이 예외로 숨지 않게 (리뷰 실측).
    ② 루프 변수(종류)는 **그 루프를 품은 함수 전체에서** 맨 이름 `isinstance` 의 둘째 인자나
       `app.add_exception_handler` 의 첫 인자로만 쓰인다 — 루프 뒤·`else` 에서 던지는 길까지 본다 (리뷰 실측).
    """
    (table_mod, table_name), = _CATCH_TABLES
    loops: list[tuple[ast.AST, ast.For]] = []
    other_reads: list[str] = []
    for path in sorted(SRC_DIR.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        iters: set[int] = set()
        if path.stem == table_mod:
            for func in ast.walk(tree):
                if isinstance(func, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    for node in ast.walk(func):
                        if isinstance(node, ast.For) and isinstance(node.iter, ast.Name) and node.iter.id == table_name:
                            if id(node.iter) not in iters:
                                iters.add(id(node.iter))
                                loops.append((func, node))
        for node in ast.walk(tree):
            read = (
                (isinstance(node, ast.Name) and node.id == table_name and isinstance(node.ctx, ast.Load))
                or (isinstance(node, ast.Attribute) and node.attr == table_name)
            )
            if read and id(node) not in iters:
                other_reads.append(f"{path.name}:{node.lineno}")
    assert other_reads == [], other_reads
    assert len(loops) == 2, len(loops)  # classify 와 핸들러 등록

    for func, loop in loops:
        assert isinstance(loop.target, ast.Tuple) and isinstance(loop.target.elts[0], ast.Name)
        kind = loop.target.elts[0].id
        allowed: set[int] = {id(loop.target.elts[0])}
        for call_node in ast.walk(func):
            if not isinstance(call_node, ast.Call):
                continue
            f = call_node.func
            if isinstance(f, ast.Name) and f.id == "isinstance" and len(call_node.args) == 2:
                allowed.add(id(call_node.args[1]))
            elif (
                isinstance(f, ast.Attribute) and f.attr == "add_exception_handler"
                and isinstance(f.value, ast.Name) and f.value.id == "app" and call_node.args
            ):
                allowed.add(id(call_node.args[0]))  # 그 종류를 **잡게** 건다 — 던지는 길이 아니다
        strays = [
            n.lineno for n in ast.walk(func)
            if isinstance(n, ast.Name) and n.id == kind and id(n) not in allowed
        ]
        assert strays == [], f"{func.name} 가 {kind} 를 잡기 밖에서 쓴다: 줄 {strays}"


def test_raisable_codes_reads_the_code():
    """유도기가 공허하지 않음을 먼저 본다 — 아무것도 못 읽으면 아래 대조가 `{} == {}` 가 될 수 있다."""
    assert set(_tool_functions()) == set(EMITS)
    assert set(_modules()["service"].contract) >= {"ValidationFailed", "NotFound", "BaseHashMismatch", "IngestLocked", "Busy"}
    assert raisable_codes("save_doc") == {"VALIDATION", "NOT_FOUND", "CONFLICT", "INTERNAL", "BUSY"}


def test_emits_is_what_the_tools_can_raise():
    """도구마다 EMITS == 그 MCP 도구 함수가 닿는 코드에서 유도한 것."""
    derived = {tool: raisable_codes(tool) for tool in EMITS}
    assert derived == EMITS, {t: (sorted(derived[t]), sorted(EMITS[t])) for t in EMITS if derived[t] != EMITS[t]}


def test_nothing_finds_a_function_by_string():
    """유도는 이름 참조를 따라가는 정적 걸음이다. `globals()["f"]()`·`getattr(m, name)` 은 그 밖에 선다."""
    offenders = []
    for path in sorted(SRC_DIR.glob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Name) and node.id in _DYNAMIC:
                offenders.append(f"{path.name}:{node.lineno} {node.id}")
            elif isinstance(node, ast.Attribute) and node.attr in _DYNAMIC:
                offenders.append(f"{path.name}:{node.lineno} .{node.attr}")
            elif (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id in {"getattr", "setattr"}
                and not (len(node.args) >= 2 and isinstance(node.args[1], ast.Constant))
            ):
                offenders.append(f"{path.name}:{node.lineno} {node.func.id} (이름이 상수가 아니다)")
    assert offenders == [], offenders


def test_the_mcp_face_widens_types_where_http_rejects(client):
    """D42 가 적어 둔 **의도된 비대칭**이다. 문서화된 것이므로 `다름` 을 잠근다.

    SDK 는 스키마에 맞춰 값을 넓게 받아들여 `"8"` 을 `8` 로 바꿔 Service 에 넘긴다.
    HTTP 얼굴의 POST 본문에서는 같은 글자가 `VALIDATION` 이다 —
    **같은 글자를 보내도 두 얼굴의 Service 가 다른 값을 본다.** 조용하면 구현이 발명한다.
    """
    rpc_body = call(client, "search_docs", {"project": PROJECT, "query": "가나다", "top_k": "8"})
    assert rpc_body["ok"] is True, "SDK 가 문자열을 정수로 넓혀 준다 (D42)"

    http = client.post(
        "/v1/search/docs",
        json={"project": PROJECT, "query": "가나다", "top_k": "8"},
        headers=HEADERS,
    )
    assert http.status_code == 422
    assert http.json()["error"]["code"] == "VALIDATION"

    # **`"8"` 하나로는 넓힘을 증명하지 못한다** — SDK 가 그 인자를 *버려도* Service 는
    # 기본값 8 을 써서 같은 결과를 낸다 (D33 의 TOP_K_DEFAULT). 두 갈래가 구별되지 않는
    # 유일한 값이다 (Grok 적대 리뷰). 범위 밖 문자열은 갈라진다 —
    # 넓히면 Service 가 99 를 보고 거절하고, 버리면 기본값으로 성공한다.
    widened = call(client, "search_docs", {"project": PROJECT, "query": "가나다", "top_k": "99"})
    assert widened["ok"] is False, "버려졌다면 기본값 8 로 성공했을 것이다"
    assert widened["error"]["code"] == "VALIDATION"
