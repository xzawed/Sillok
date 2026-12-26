"""Service 함수 — DB를 만지는 유일한 문 (D19).

여기 있는 함수만 SQL을 안다. HTTP 어댑터(`api.py`)와 CLI는 이 함수들을 부를 뿐이다.
4단계(plan §7)의 세 가지(`save_event` · `event_stats` · `kb_status`)에서 시작해
5단계 `ingest`, 6단계 검색 둘, 7단계 단건·제안 셋까지 같은 자리에 있다.
9단계는 새 함수를 더하지 않는다 — 검색 둘이 돌아가는 길에 질의 원장을 남긴다 (D48–D52).

**파일을 여는 걸음은 여기 없다.** D36 의 `openat` 걸음은 `workspace.py` 가 갖고,
*무엇을 열어도 되는가*(= `kb_documents` 에 행이 있는가)만 이 파일이 판정한다.

**검증은 여기서 한다 (D10·D25).** DDL에 CHECK를 두지 않는 이유는, CHECK 위반이
Postgres 예외가 되고 D21이 그것을 `INTERNAL 500`으로 접기 때문이다 —
클라이언트 입력 문제가 서버 결함으로 보고되면 안 된다.
"""

from __future__ import annotations

import difflib
import functools
import json
import logging
import ntpath
import os
import re
import threading
import time
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import psycopg
from psycopg.rows import dict_row

from . import __version__
from . import ingest as ingest_rules
from . import search
from . import migrations
from .migrations import _is_lost, _TimedOut, _within
from . import gitsource
from . import workspace as workspace_rules

log = logging.getLogger(__name__)

# 정본: docs/skills/sillok-storage/SKILL.md · docs/service-and-mcp.md
REQUIRED_FIELDS = ("project", "kind", "title", "summary", "occurred_at", "result")
KINDS = frozenset({"success", "failure", "incident", "decision"})
RESULTS = frozenset({"success", "failure", "partial", "unknown"})
SEVERITIES = frozenset({"low", "medium", "high", "critical"})
SOURCES = frozenset({"manual", "github_issue", "markdown", "agent"})

# D25 · D108. project 는 앞뒤 공백을 제거하고 소문자로 접은 뒤 검사한다.
PROJECT_MAX = 64
TITLE_MAX = 200
SUMMARY_MAX = 2000
# 공백은 `str.isspace()` 전부다 (D68) — 앞뒤를 벗기는 `strip()` 과 같은 정의라야 **공백 때문에**
# 겉보기에 같은 라벨이 다른 project 가 되지 않는다(폭 없는 문자 Cf 는 D68 이 닫지 않았다).
# 여기는 공백 밖의 셋이다.
_PROJECT_FORBIDDEN = ("/", "\\", "\x00")
# D68. 공백만 있으면 누락으로 본다. 판정만 벗기고 저장은 받은 그대로다 (D25 의 정규화는 project 만).
_BLANK_IS_MISSING = frozenset({"title", "summary"})

# D68 — D58 의 확장. `get_event` 가 행을 통째로 돌려주므로(D39) 나머지 자유 텍스트에도 천장을 둔다.
# 새 숫자를 만들지 않는다: 서술은 summary 의 수, 짧은 라벨은 title 의 수다.
_OPTIONAL_TEXT_MAX = {
    "root_cause": SUMMARY_MAX,
    "resolution": SUMMARY_MAX,
    "module": TITLE_MAX,
    "created_by": TITLE_MAX,
    "related_doc_path": TITLE_MAX,
}
# D68. 검색 질의 상한 — summary 와 같은 수. **벗긴** 질의를 잰다 (빈 질의 규칙이 먼저다).
QUERY_MAX = SUMMARY_MAX

# D69. Service 입력마다 받는 키. 그 밖의 키는 VALIDATION 이다 — 오타가 NULL 로 저장되거나
# (append-only 라 되살릴 원본이 없다, D24·D59) 필터 없는 검색이 되지 않게 한다.
# MCP 얼굴은 SDK 가 선언 밖 인자를 여기 오기 전에 떨어뜨리므로 `mcp_server` 가 같은 검사를 앞에서 한다.
SAVE_EVENT_KEYS = frozenset(REQUIRED_FIELDS) | frozenset(
    {"module", "root_cause", "resolution", "severity", "resolved_at", "source",
     "related_doc_path", "payload", "created_by", "repeats", "supersedes"}
)
# D113. 앞의 사건을 가리키는 두 필드. `payload` 의 같은 이름의 키에 담는다 — 컬럼을 더하지 않는다.
EVENT_LINKS = ("repeats", "supersedes")
EVENT_ID_MAX = 2**63 - 1
SEARCH_DOCS_KEYS = frozenset({"project", "query", "top_k", "doc_type", "status", "module"})
SEARCH_EVENTS_KEYS = frozenset({"project", "query", "top_k", "kind", "module", "since", "until"})
SAVE_DOC_KEYS = frozenset({"project", "path", "body", "base_hash"})
INGEST_KEYS = frozenset({"project", "workspace", "force"})
EVENT_STATS_KEYS = frozenset({"project", "module", "since"})
KB_STATUS_KEYS = frozenset({"project"})
GET_FILE_KEYS = frozenset({"project", "path", "offset"})
GET_EVENT_KEYS = frozenset({"project"})


def reject_unknown(keys: Iterable[object], allowed: frozenset[str]) -> None:
    """모르는 키를 거절한다 (D69). 이름은 **키 하나**만 싣고 값은 싣지 않는다.

    여럿이면 코드점 순으로 첫 키다(결정적이다). 이름으로 실을 수 없는 키 — 비었거나,
    200자를 넘거나, 담을 수 없는 문자가 있는 키 — 는 잘라 싣지 않고 고정 문구만 낸다
    (D68 이 긴 질의를 잘라 기록하는 안을 버린 그 이유다).
    """
    unknown = sorted(str(k) for k in keys if k not in allowed)
    if unknown:
        raise ValidationFailed(_naming("unknown field", unknown[0]))


def reject_query(keys: list[str], allowed: frozenset[str]) -> None:
    """HTTP 질의 인자 (D69). 모르는 키를 먼저, 그다음 **되풀이된 키**를 거절한다.

    FastAPI 는 스칼라 인자에 마지막 값만 넘긴다 — `module=authx&module=` 이 필터 없는 집계가 되고
    `project=A&project=B` 가 B 로 읽혔다(2026-09-26 리뷰 실측). POST 라우트는 받는 질의 인자가 없으므로
    `allowed` 가 비어 있고, 키가 하나라도 있으면 거절된다 — `?root_cause=` 가 원인 없이 저장됐다.
    """
    reject_unknown(keys, allowed)
    repeated = sorted({k for k in keys if keys.count(k) > 1})
    if repeated:
        raise ValidationFailed(_naming("duplicate field", repeated[0]))


def _nameable(text: str) -> bool:
    """문구에 실어도 되는 클라이언트 글인가 (D69). 비지 않고 200자 이하이며 담을 수 있는 글자뿐이다."""
    return 0 < len(text) <= TITLE_MAX and "\x00" not in text and not _SURROGATE.search(text)


def _naming(message: str, name: str) -> str:
    """키 이름을 문구에 실어도 되는가 (D69). 실을 수 없으면 자르지 않고 고정 문구만 낸다."""
    return f"{message}: {name}" if _nameable(name) else message


def _quoting(message: str, raw: str) -> str:
    """받은 시각 값을 문구에 실어도 되는가 — 키 이름과 같은 규칙이다 (D68 의 2026-12-18 주석).

    예전에는 천장 없이 되읊어 백만 자 값이 약 1MB 응답이 됐다 (2026-12-18 감사 실측).
    """
    return f"{message}: {raw!r}" if _nameable(raw) else message

# 짝 없는 서로게이트. `require_text` 가 쓴다 — 왜 거르는지는 그 함수의 docstring 이다.
_SURROGATE = re.compile("[\ud800-\udfff]")

# D23. Skill 의 "2회 이상" 이 임계값이고, 상한은 검색 최대치와 같은 값이다.
REPEAT_MIN_COUNT = 2
REPEAT_LIMIT = 12

# D58. 모델이 읽는 응답에만 천장을 준다. 경계는 MCP 노출이다 —
# `ingest` 의 `skipped[]` 에 천장이 없는 것은 그것이 도구가 아니기 때문이고, 그것도 결정이다.
BY_MODULE_LIMIT = 12
PAYLOAD_MAX = 2000
# D105 ②. 자동 색인이 스스로 싣는 문서의 실리는 크기의 합(바이트). 넘으면 `too-big` 으로 건너뛰고 사람에게 맡긴다 — 방금 받은 남의 저장소도
# 열기만 하면 색인되고, 그 DB 에는 다시 만들 수 없는 원장이 같이 있다.
AUTO_TOTAL_BYTES = 20_000_000
# D83. `zero_hit_queries` 가 세는 최근 창(일). 행은 지우지 않는다(D51) — 세는 범위만 좁힌다. 응답의 `zero_hit_window_days` 가
# 이 값을 그대로 싣고, 문서의 응답 예시가 이 값과 같은지는 검사가 본다. 원장이 자라도 집계는 창 안의 행만 걷는다.
ZERO_HIT_WINDOW_DAYS = 30


class ContractFailure(Exception):
    """계약 코드로 접히는 예외의 공통 부모. HTTP 는 이 부모 하나에 핸들러를 걸고(Starlette 는 MRO 로 찾는다)
    `api.classify` 가 하위 클래스마다 코드와 문구를 정한다 — 목록은 classify 하나다 (2026-12-19 코드 품질 검토 C3).
    핸들러 튜플과 isinstance 사슬이 같은 다섯을 따로 적던 때는 한쪽에만 더한 예외가 두 얼굴에서 갈렸다 (D46).
    **하위 클래스를 더하면 classify 에 분기를 더한다** — 없으면 두 얼굴 다 INTERNAL 이고 `tests/test_api.py` 가 운다."""


class ValidationFailed(ContractFailure):
    """클라이언트 입력이 계약을 어겼다. D21의 `VALIDATION`으로 나간다."""


@dataclass(frozen=True)
class Event:
    """검증을 통과한 이벤트. DB에 넣을 수 있는 상태만 이 타입이 된다."""

    project: str
    kind: str
    title: str
    summary: str
    occurred_at: datetime
    result: str
    module: str | None = None
    root_cause: str | None = None
    resolution: str | None = None
    severity: str | None = None
    resolved_at: datetime | None = None
    source: str = "agent"
    related_doc_path: str | None = None
    payload: dict[str, Any] | None = None
    created_by: str | None = None
    repeats: int | None = None
    supersedes: int | None = None


# D82. 요청이 동시에 쥘 수 있는 DB 연결의 수 — 프로세스 하나에 하나의 문이다. 두 얼굴(HTTP 라우트·MCP 도구)의 동기 함수는
# anyio 의 기본 스레드 풀(토큰 40)에서 돈다. 락 뒤에 선 요청이 그 풀을 다 쥐자 무관한 `search_docs` 가 스레드를 기다려
# 11.25초 걸렸다(2026-12-18 감사 실측, 막힌 요청 45). 풀보다 작게 두어야 거절할 스레드가 남는다 — 검사가 그 대소를 잰다.
DB_SLOTS = 32
_SLOTS = threading.BoundedSemaphore(DB_SLOTS)
BUSY_MESSAGE = "server busy"
# D82 ④. 질의 원장 기록(자리를 세지 않는다)이 표 락을 기다리는 최대 시간.
LOG_LOCK_TIMEOUT_MS = 200


class Busy(ContractFailure):
    """요청 연결의 자리가 다 찼다 (D82). api 가 BUSY 503 으로 접는다 — 기다리지 않고 바로 거절한다."""


# D100. DB 왕복 하나를 기다리는 최대 시간(초). 요청 · 색인 · 질의 원장 기록이 저마다 갖는다. 서버의 `statement_timeout` 이 아니라
# 클라이언트의 시계다 — 망이 조용히 끊긴 연결에는 서버의 말이 오지 않는다. 자리(D82)도 이 시한이 지나면 돌아온다.
REQUEST_LIMIT = 30.0
INGEST_LIMIT = 120.0
LOG_LIMIT = 5.0
# 시한을 넘긴 질의를 서버에서도 끊는 요청의 시한. 끊지 않으면 락 뒤에 선 백엔드가 요청마다 하나씩 쌓인다.
CANCEL_LIMIT = 2.0
# 두 문구가 전부다. 사유(호스트 이름 · 드라이버의 말)는 서버 로그와 CLI 의 stderr 에만 싣는다.
UNREACHABLE_MESSAGE = "database unreachable; nothing was written"
LOST_MESSAGE = "database connection lost; a write may or may not have been saved"


# 이 판의 SQL 이 모르는 스키마를 만났을 때 난다. CLI 는 드라이버를 모르므로(D19) 여기서 이름을 준다.
SCHEMA_ERRORS = (psycopg.errors.UndefinedTable, psycopg.errors.UndefinedColumn)


class Unavailable(ContractFailure):
    """DB 에 붙지 못했거나 붙은 연결이 끊겼다 (D100). api 가 UNAVAILABLE 503 으로 접는다. 문구는 위의 둘 중 하나다."""

    def __init__(self, message: str, reason: str = "") -> None:
        super().__init__(message)
        self.reason = reason


class _Counted(psycopg.Connection):
    """닫힐 때 쥔 자리를 놓는 연결. `with connect(...)` 가 닫으므로 호출자가 따로 놓지 않는다.

    왕복마다 시한을 보고, 끊긴 연결의 오류를 `Unavailable` 로 바꾸는 것도 여기다 (D100) — 연결을 여는 자리마다 적지 않는다.
    """

    _slot: threading.BoundedSemaphore | None = None
    _limit = REQUEST_LIMIT
    _dsn = ""
    # 연결을 잃은 **첫** 사유. 색인은 첫 오류를 삼키고 뒷정리에서 닫힌 연결에 다시 부딪힌다 — 그 문구는 "닫혔다" 뿐이다.
    _why = ""

    def wait(self, gen: Any, *args: Any, **kwargs: Any) -> Any:
        try:
            return super().wait(_within(gen, self._limit), *args, **kwargs)
        except _TimedOut as timed_out:
            self._why = self._why or str(timed_out)
            try:
                self.cancel_safe(timeout=CANCEL_LIMIT)
            except Exception as exc:  # noqa: BLE001 - 닿지 않는 서버면 취소도 닿지 않는다
                log.debug("질의 취소 실패: %s", ingest_rules.printable(_clip(exc)))
            self.close()
            raise
        except psycopg.Error as exc:
            if _is_lost(exc, self.closed):
                self._why = self._why or _clip(migrations.scrub_driver_text(str(exc), self._dsn))
            raise

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        # psycopg 의 `__exit__` 는 연결이 이미 닫혔으면(끊긴 연결은 늘 `closed` 다) 바로 돌아오고, `commit()` 이
        # 실패해도 `close()` 에 닿지 않는다 — 어느 쪽이든 자리가 영영 돌아오지 않는다. 락 뒤에 선 요청들의 백엔드를
        # 운영자가 끊으면 자리가 한꺼번에 새어 재기동 전까지 모든 요청이 BUSY 다(리뷰 지적, psycopg 3.3.4 소스).
        failure, closed = exc_val, self.closed
        try:
            super().__exit__(exc_type, exc_val, exc_tb)
        except psycopg.Error as exc:  # commit 의 실패다
            failure, closed = exc, self.closed
            if not _is_lost(exc, closed):
                raise
        finally:
            self.close()
        if isinstance(failure, psycopg.Error) and _is_lost(failure, closed):
            reason = self._why or _clip(migrations.scrub_driver_text(str(failure), self._dsn))
            log.warning("DB 연결이 끊겼다 (D100): %s", ingest_rules.printable(reason))
            raise Unavailable(LOST_MESSAGE, reason) from None

    def close(self) -> None:
        try:
            super().close()
        finally:
            slot, self._slot = self._slot, None
            if slot is not None:
                slot.release()


def connect(
    dsn: str, *, autocommit: bool = False, counted: bool = True, limit: float | None = None
) -> psycopg.Connection:
    """요청의 연결. 자리(D82)가 없으면 붙지 않고 `Busy` 를 올린다. 붙지 못하면 `Unavailable` 이다 (D100).
    `limit` 은 왕복 하나의 시한이다. 없으면 `REQUEST_LIMIT` 이다.

    `counted=False` 는 질의 원장 기록(D50)만 쓴다. 기록은 요청의 연결이 닫혀 자리를 놓은 **뒤에** 붙는다 — 세면 그 틈에
    다른 요청이 자리를 채워 원장이 `Busy` 로 빠지고 D50 이 그 실패를 경고 한 줄로 삼킨다. 0건 질의가 붐빌 때 사라진다 (D82 ③).
    """
    slot = _SLOTS if counted else None
    if slot is not None and not slot.acquire(blocking=False):
        raise Busy(BUSY_MESSAGE)
    try:
        conn = _open(dsn, autocommit)
    except BaseException:
        if slot is not None:
            slot.release()
        raise
    conn._slot, conn._dsn = slot, dsn
    conn._limit = REQUEST_LIMIT if limit is None else limit
    return conn


def _open(dsn: str, autocommit: bool) -> _Counted:
    """붙지 못하면 까닭을 가리지 않고 `Unavailable` 이다 (D100) — 아무것도 쓰지 않았다. 읽을 수 없는 DSN 만 psycopg 의 예외다.

    **타임아웃을 반드시 준다.** 없으면 DB 가 닿지 않을 때 요청이 무한히 매달린다 —
    마이그레이션 러너에서 같은 결함을 이미 한 번 고쳤는데(D17 기동 경로) 여기서 되풀이했다.
    실측: 타임아웃 없이 죽은 호스트로 붙으면 한 요청이 130초를 먹었다.

    autocommit 은 D32 가 ingest 를 위해 더한 것이다. 기본값이 꺼짐이라 4단계 세 함수의
    동작은 바뀌지 않는다. 켜지 않고 파일 단위 커밋을 하려 들면 블록 밖 문장 하나가
    암묵 트랜잭션을 열어 이후 트랜잭션 블록이 전부 세이브포인트가 된다 —
    run 전체가 한 트랜잭션이 되는데 **실패가 아니라 통과로 나온다.**
    """
    refused = migrations.transaction_pooler(dsn)
    if refused:
        raise _unreachable(refused)  # D93 ④ — 붙기 전에 거절한다. 문구에 DSN 이 없다
    try:
        return _Counted.connect(
            dsn,
            row_factory=dict_row,
            connect_timeout=migrations.CONNECT_TIMEOUT_SECONDS,
            autocommit=autocommit,
            **migrations.tls_params(dsn),  # D95
        )
    except psycopg.ProgrammingError:
        # 형식이 틀린 DSN 의 구문 오류 문구는 DSN 을 되읊는다 — `sillok ingest` 는 러너를 거치지 않아
        # 그 문구가 트레이스백째 나갔다 (2026-09-27 감사 F061). 형은 두고(D21 이 INTERNAL 로 접는다) 문구를 버린다.
        raise psycopg.ProgrammingError("DATABASE_URL 형식을 읽을 수 없다") from None
    except psycopg.OperationalError as exc:
        # libpq 는 userinfo 를 첫 `@` 에서 끊어 암호의 나머지를 host 로 되읊는다(`failed to resolve host 'SeCrEt@db'`,
        # 리뷰 실측). 문구에서 암호 조각을 지운다.
        raise _unreachable(migrations.scrub_driver_text(str(exc).strip(), dsn)) from None


def _unreachable(reason: str) -> Unavailable:
    log.warning("DB 에 붙지 못했다 (D100): %s", ingest_rules.printable(_clip(reason)))
    return Unavailable(UNREACHABLE_MESSAGE, _clip(reason))


# --- 검증 (D25) ------------------------------------------------------------


def normalize_project(raw: object) -> str:
    """받은 `project` 를 라벨로 바꾼다. 라벨을 받는 표면은 모두 여기를 지난다 — 저장·검색·통계·색인이 같은 라벨을 본다.

    소문자로 접는다 (D108). `origin` 에서 유도한 라벨(D90 ③)과 같은 `str.lower()` 다. 천장보다 먼저 접는다 —
    `İ` 는 접으면 두 글자가 되고, 재는 것은 저장되는 길이다.
    """
    if not isinstance(raw, str):
        raise ValidationFailed("project must be a string")
    project = raw.strip().lower()
    if not project:
        raise ValidationFailed("project required")
    if len(project) > PROJECT_MAX:
        raise ValidationFailed(f"project longer than {PROJECT_MAX}")
    if any(ch.isspace() for ch in project) or any(bad in project for bad in _PROJECT_FORBIDDEN):
        raise ValidationFailed("project must not contain whitespace, slash or NUL")
    # D75. 공백이 아닌 제어문자(Cc)는 위를 지나 저장됐다 — 보이지 않거나 터미널을 움직이는 라벨이다.
    # 공백인 것과 NUL 은 위에서 옛 문구로 먼저 걸린다. 그 문구를 넓히지 않는다. Cf 는 받는다 (D68).
    if any(unicodedata.category(ch) == "Cc" for ch in project):
        raise ValidationFailed("project must not contain control characters")
    # NUL 은 위에서 D25 의 문구로 이미 걸렸다. 여기는 서로게이트를 받으러 온다 —
    # `_PROJECT_FORBIDDEN` 만 있던 동안 `project` 는 그 길로 500 을 냈다.
    require_text(project, "project")
    return project


def require_text(value: str, field: str) -> str:
    """`text` 컬럼에 담을 수 없는 문자열을 `VALIDATION` 으로 거절한다. **부류를 막는 한 자리다.**

    거르는 것은 둘이고 이유가 같다 — **그런 값을 담은 행은 존재할 수 없다.**

    - **NUL.** Postgres 의 `text` 가 담지 못한다.
    - **짝 없는 서로게이트.** UTF-8 로 인코딩되지 않는다 (`json` 은 `\\ud83d\\ude00` 같은
      **짝**은 이미 한 글자로 합쳐 주므로 이모지·한글은 여기 걸리지 않는다. 남아 있는
      서로게이트는 정의상 짝이 없는 것이다).

    그대로 SQL 에 넘기면 드라이버 예외(psycopg · `UnicodeEncodeError`)가 D21 의 포괄 예외에
    걸려 `INTERNAL 500` 이 되고, **클라이언트 입력 문제가 서버 결함으로 보고된다** —
    D25 가 `resolved_at` 에서 이미 이름 붙인 부류다
    (`CHECK 로 걸면 … 클라이언트 입력 문제인데 서버 결함으로 보고된다`).
    정규화가 아니라 **물어볼 수 없는 질문을 거절하는 것이다.**

    **왜 함수인가.** D25 가 `project` 에서, D36 이 `path` 에서 각각 NUL 을 막았지만
    둘 다 *자리*를 막았다. 2026-09-04 실측에서 나머지가 그대로 500 을 냈다 —
    `event_stats.module` · `search_docs` 의 `query`·`module` · `search_events` 의
    `query`·`module`·`kind` · `save_event` 의 `title`·`summary`·`module`·`root_cause` ·
    `ingest` 의 `workspace`, 그리고 서로게이트로는 **`project` 까지** 뚫렸다.
    **자리마다 고치면 다음 필드에서 또 난다.**
    """
    if "\x00" in value:
        raise ValidationFailed(f"{field} must not contain NUL")
    if _SURROGATE.search(value):
        raise ValidationFailed(f"{field} must not contain unpaired surrogates")
    return value


def parse_timestamp(raw: object, field: str) -> datetime:
    """오프셋이 없는 시각을 거절한다 (D25).

    드라이버가 접속 TimeZone 으로 해석하게 두면 Compose 에서 우연히 UTC 가 되는 것이지
    계약이 아니다. 날짜만 있는 값도 오프셋이 없으므로 여기서 함께 걸린다.
    """
    if not isinstance(raw, str):
        raise ValidationFailed(f"{field} must be an ISO-8601 string")
    try:
        parsed = datetime.fromisoformat(raw)
    except ValueError:
        raise ValidationFailed(_quoting(f"{field} is not ISO-8601", raw)) from None
    if parsed.tzinfo is None:
        raise ValidationFailed(_quoting(f"{field} needs a UTC offset (Z or ±HH:MM)", raw))
    try:
        return parsed.astimezone(timezone.utc)
    except OverflowError:
        # `0001-01-01T00:00:00+23:59` 은 ISO-8601 로도 datetime 으로도 멀쩡하다.
        # **UTC 로 옮기는 순간** 연도가 1 아래(또는 9999 위)로 나가 OverflowError 가 난다.
        # 잡지 않으면 D21 의 포괄 예외가 INTERNAL 500 으로 접는다 — 클라이언트 입력인데도.
        # 실측 2026-09-04: `occurred_at` · `stats.since` · `search_events` 의 `since`·`until`.
        raise ValidationFailed(
            _quoting(f"{field} is outside the representable range once shifted to UTC", raw)
        ) from None


def _optional_text(body: dict[str, Any], field: str) -> str | None:
    value = body.get(field)
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValidationFailed(f"{field} must be a string")
    # `module`·`root_cause`·`resolution`·`related_doc_path`·`created_by` 와 `_enum` 의 둘이
    # 이 한 줄로 함께 막힌다. 자리마다 두지 않는 이유는 `require_text` 에 적었다.
    require_text(value, field)
    cap = _OPTIONAL_TEXT_MAX.get(field)
    if cap is not None and len(value) > cap:
        raise ValidationFailed(f"{field} longer than {cap}")
    return value


def require_payload_text(payload: dict[str, Any]) -> None:
    """`payload` 는 **안쪽 문자열까지** `require_text` 를 받는다.

    `jsonb` 로 저장되므로 키든 값이든 배열 안이든 담을 수 없는 문자열이 하나라도 있으면
    그 행은 존재할 수 없다. **겉의 dict 만 검사하면 `payload` 하나로 이 부류가 되살아난다** —
    실제로 그랬다 (2026-09-04, Grok 이 라이브에서 `{"x": "\\u0000"}` 로 찾았다).

    **재귀가 아니라 스택이다.** `PAYLOAD_MAX` 2000자 안에서도 수백 단 중첩이 되고,
    재귀로 걸으면 그 깊이에서 `RecursionError` 가 난다 — 그것 역시 클라이언트 입력이 만든
    500 이라 여기서 막으려던 것과 같은 부류다.

    문구는 필드명을 `payload` 로 고정한다. 안쪽 키 경로를 실어 보내면 error 봉투가
    요청 내용을 되비추는 자리가 된다.

    **깊이도 여기서 막는다.** 길이를 재는 `_payload_text` 는 `json.dumps` 라 재귀이고,
    깊은 payload 에서 `RecursionError` 를 낸다 — 실측 2026-09-04: 호스트에서 깊이 5000 이
    터졌고 **컨테이너에서는 요청 파서가 먼저 거절해 살아남았다.** 플랫폼이 가린 것이지
    닫힌 것이 아니다 (이 저장소의 재발 부류다). 그래서 이 함수가 `_payload_text` **앞에** 선다.

    한계값을 새로 만들지 않는다 — 중첩 한 단은 직렬화에 최소 한 바이트를 쓰므로
    `PAYLOAD_MAX` 단보다 깊은 payload 는 **이미 그 상한을 넘긴 것**이다. 문구도 같은 것을 쓴다.
    """
    stack: list[tuple[Any, int]] = [(payload, 0)]
    while stack:
        node, depth = stack.pop()
        if depth > PAYLOAD_MAX:
            raise ValidationFailed(f"payload longer than {PAYLOAD_MAX}")
        if isinstance(node, str):
            require_text(node, "payload")
        elif isinstance(node, dict):
            for key, value in node.items():
                require_text(key, "payload")
                stack.append((value, depth + 1))
        elif isinstance(node, list):
            stack.extend((item, depth + 1) for item in node)


def _payload_text(payload: dict[str, Any]) -> str:
    """`payload` 의 길이를 재는 **한 가지** 방법 (D58).

    구분자를 적지 않으면 기본값이 공백을 넣어 **같은 객체가 재는 사람에 따라 갈린다.**
    저장된 `jsonb` 는 Postgres 가 정규화하므로 이 수는 *입력*을 재는 것이다.
    """
    # NaN·Infinity 는 JSON 이 아니다. 파이썬 `json` 은 받아들이고(`1e999` 는 inf 가 된다) 기본값으로
    # 도로 내보내는데, `jsonb` 가 그것을 거절해 INTERNAL 500 이 됐다 (D68, 2026-09-26 감사 실측).
    try:
        return json.dumps(payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    except ValueError:
        raise ValidationFailed("payload must not contain NaN or Infinity") from None


def _enum(body: dict[str, Any], field: str, allowed: frozenset[str]) -> str | None:
    value = _optional_text(body, field)
    if value is not None and value not in allowed:
        raise ValidationFailed(f"{field} must be one of {sorted(allowed)}")
    return value


def _event_link(body: dict[str, Any], field: str) -> int | None:
    """앞의 사건의 id (D113). 그 사건이 있는지는 `save_event` 가 본다."""
    value = body.get(field)
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= EVENT_ID_MAX:
        raise ValidationFailed(f"{field} must be an event id")
    return value


def _is_missing(field: str, value: object) -> bool:
    """필수 필드가 없는가 (D10). `title`·`summary` 는 공백뿐이어도 없는 것이다 (D68)."""
    if value is None or value == "":
        return True
    return field in _BLANK_IS_MISSING and isinstance(value, str) and not value.strip()


def build_event(body: dict[str, Any]) -> Event:
    """요청 본문을 검증된 Event 로 만든다. 관대하게 채우지 않는다 (D10)."""
    if not isinstance(body, dict):
        raise ValidationFailed("body must be an object")
    # 누락보다 먼저다 — `root_casue` 는 "원인을 비웠다" 가 아니라 "철자를 틀렸다" 이다 (D69).
    reject_unknown(body, SAVE_EVENT_KEYS)

    missing = [f for f in REQUIRED_FIELDS if _is_missing(f, body.get(f))]
    if missing:
        raise ValidationFailed("missing required field: " + ", ".join(missing))

    project = normalize_project(body["project"])

    title = body["title"]
    summary = body["summary"]
    if not isinstance(title, str) or not isinstance(summary, str):
        raise ValidationFailed("title and summary must be strings")
    require_text(title, "title")
    require_text(summary, "summary")
    if len(title) > TITLE_MAX:
        raise ValidationFailed(f"title longer than {TITLE_MAX}")
    if len(summary) > SUMMARY_MAX:
        raise ValidationFailed(f"summary longer than {SUMMARY_MAX}")

    kind = body["kind"]
    result = body["result"]
    # 타입부터 본다 (D68). 리스트·딕트는 해시되지 않아 `not in` 이 TypeError 를 냈다 → 500.
    # 문구는 값이 틀렸을 때와 같다 — `_enum` 의 `must be a string` 으로 갈라 두지 않는다.
    if not isinstance(kind, str) or kind not in KINDS:
        raise ValidationFailed(f"kind must be one of {sorted(KINDS)}")
    if not isinstance(result, str) or result not in RESULTS:
        raise ValidationFailed(f"result must be one of {sorted(RESULTS)}")

    occurred_at = parse_timestamp(body["occurred_at"], "occurred_at")
    resolved_at = None
    if body.get("resolved_at") is not None:
        resolved_at = parse_timestamp(body["resolved_at"], "resolved_at")
        if resolved_at < occurred_at:
            raise ValidationFailed("resolved_at is before occurred_at")

    payload = body.get("payload")
    if payload is not None and not isinstance(payload, dict):
        raise ValidationFailed("payload must be an object")
    if payload is not None:
        # **길이보다 먼저다.** 길이를 재는 `_payload_text` 가 재귀라 깊은 payload 에서
        # RecursionError 를 낸다 — 그 앞에서 깊이를 걸러야 이 부류가 닫힌다.
        require_payload_text(payload)
    if payload is not None and len(_payload_text(payload)) > PAYLOAD_MAX:
        raise ValidationFailed(f"payload longer than {PAYLOAD_MAX}")
    if payload is not None and any(field in payload for field in EVENT_LINKS):
        raise ValidationFailed("repeats and supersedes are fields, not payload keys")
    repeats, supersedes = (_event_link(body, field) for field in EVENT_LINKS)

    return Event(
        project=project,
        kind=kind,
        title=title,
        summary=summary,
        occurred_at=occurred_at,
        result=result,
        module=_optional_text(body, "module"),
        root_cause=_optional_text(body, "root_cause"),
        resolution=_optional_text(body, "resolution"),
        severity=_enum(body, "severity", SEVERITIES),
        resolved_at=resolved_at,
        source=_enum(body, "source", SOURCES) or "agent",
        related_doc_path=_optional_text(body, "related_doc_path"),
        payload=payload,
        created_by=_optional_text(body, "created_by"),
        repeats=repeats,
        supersedes=supersedes,
    )


# --- Service 함수 ----------------------------------------------------------


def save_event(dsn: str, body: dict[str, Any]) -> dict[str, int]:
    """이벤트를 넣고 `{"id": n}` 을 돌려준다.

    **멱등이 아니다 (D24).** 같은 요청을 두 번 보내면 행이 둘 생긴다.
    필수 필드로 만든 해시로 접으면 같은 project+module+root_cause 의 반복,
    즉 `repeat_causes` 가 탐지하려는 대상 자체가 사라진다.
    """
    event = build_event(body)
    links = {f: v for f, v in zip(EVENT_LINKS, (event.repeats, event.supersedes)) if v is not None}
    payload = {**(event.payload or {}), **links}
    with connect(dsn) as conn, conn.cursor() as cur:
        for field, target in links.items():
            # 남의 project 의 id 와 없는 id 는 같은 답이다 (D35).
            if cur.execute(
                "SELECT 1 FROM kb_events WHERE id = %s AND project = %s", (target, event.project)
            ).fetchone() is None:
                raise ValidationFailed(f"{field} is not an event of this project")
        cur.execute(
            """
            INSERT INTO kb_events (
              project, module, kind, title, summary, root_cause, resolution,
              result, severity, occurred_at, resolved_at, source,
              related_doc_path, payload, created_by
            ) VALUES (
              %(project)s, %(module)s, %(kind)s, %(title)s, %(summary)s,
              %(root_cause)s, %(resolution)s, %(result)s, %(severity)s,
              %(occurred_at)s, %(resolved_at)s, %(source)s,
              %(related_doc_path)s, COALESCE(%(payload)s, '{}'::jsonb), %(created_by)s
            ) RETURNING id
            """,
            {
                **event.__dict__,
                "payload": psycopg.types.json.Jsonb(payload),
            },
        )
        return {"id": cur.fetchone()["id"]}


def _event_links(cur: psycopg.Cursor, project: str) -> tuple[dict[int, int], dict[int, int], set[int]]:
    """`repeats` · `supersedes` 를 적은 사건 → 그것이 가리키는 앞의 사건, 그리고 그 사건들 가운데 원인을 적은 것 (D113)."""
    rows = cur.execute(
        "SELECT id, payload->'repeats' AS repeats, payload->'supersedes' AS supersedes FROM kb_events"
        " WHERE project = %s AND payload ?| %s",
        (project, list(EVENT_LINKS)),
    ).fetchall()
    if not rows:
        return {}, {}, set()
    # D113 전의 판은 `payload` 의 이 키를 막지 않는다 — id 꼴이 아니거나, 저보다 앞이 아니거나, 이 project 의
    # 사건이 아닌 값은 없는 것으로 읽는다. 앞의 것만 읽으므로 고리가 없고, 남의 사건이 새지 않는다 (D35).
    found = [{r["id"]: r[f] for r in rows if type(r[f]) is int and 0 < r[f] < r["id"]} for f in EVENT_LINKS]
    ours = {
        r["id"]: r["caused"]
        for r in cur.execute(
            "SELECT id, root_cause IS NOT NULL AS caused FROM kb_events WHERE project = %s AND id = ANY(%s)",
            (project, list({e for links in found for pair in links.items() for e in pair})),
        ).fetchall()
    }
    repeats, supersedes = ({new: old for new, old in links.items() if old in ours} for links in found)
    return repeats, supersedes, {e for e, caused in ours.items() if caused}


def _heads(supersedes: dict[int, int]) -> dict[int, int]:
    """대체된 사건 → 지금 따를 사건 (D113 ③). 하나를 여럿이 대체했으면 나중 것이고, 그것이 또 대체됐으면 끝까지 간다."""
    after: dict[int, int] = {}
    for new, old in supersedes.items():
        after[old] = max(new, after.get(old, 0))
    heads: dict[int, int] = {}
    for old in sorted(after, reverse=True):  # 뒤의 사건부터 — 앞의 것이 그 답을 이어받는다
        heads[old] = heads.get(after[old], after[old])
    return heads


def _repeat_links(cur: psycopg.Cursor, project: str) -> tuple[list[int], list[int], list[int]]:
    """`repeat_causes` 가 쓰는 연결 (D113 ④) — 이어진 사건과 그 묶음의 원인을 보일 사건(나란한 두 목록), 그리고 세지 않을 사건."""
    repeats, supersedes, caused = _event_links(cur, project)
    repeated, superseded = set(repeats.values()), set(supersedes.values())
    groups: dict[int, list[int]] = {}
    told: set[int] = set()  # 저나 저가 대체해 온 사건 가운데 난 일로 센 것이 있다
    uncounted: list[int] = []
    for event in sorted({*repeats, *repeated, *supersedes, *superseded}):
        group = groups[event] = [event]
        for old in (repeats.get(event), supersedes.get(event)):
            if old is not None and groups[old] is not group:
                small, group = sorted((group, groups[old]), key=len)
                group += small
                groups.update(dict.fromkeys(small, group))
        # 앞의 사건을 바로잡기만 한 사건은 같은 일을 다시 적은 것이다 — 세면 한 번 난 일이 반복이 된다.
        before = supersedes.get(event) in told
        occurred = event in repeats or ((event in caused or event in repeated) and not before)
        if occurred or before:
            told.add(event)
        if not occurred:
            uncounted.append(event)
    events, shown = [], []
    for group in {id(g): g for g in groups.values()}.values():
        # 대체되지 않은 것 가운데 가장 나중에 적은 원인이다. 다 대체됐으면 그냥 가장 나중 것이다. 없으면(NULL) 저마다 제 자리에 남는다.
        cause = max((e for e in group if e in caused), key=lambda e: (e not in superseded, e), default=None)
        events += group
        shown += [cause] * len(group)
    return events, shown, uncounted


def _event_filters(project: str, module: str | None, since: datetime | None):
    where = ["project = %(project)s"]
    params: dict[str, Any] = {"project": project}
    if module is not None:
        where.append("module = %(module)s")
        params["module"] = module
    if since is not None:
        where.append("occurred_at >= %(since)s")
        params["since"] = since
    return " AND ".join(where), params


def event_stats(
    dsn: str, project: str, module: str | None = None, since: datetime | None = None
) -> dict[str, Any]:
    """D23. 필터 + COUNT/AVG 만 쓴다. 벡터를 쓰지 않는다."""
    project = normalize_project(project)
    # `module` 은 두 얼굴 다 **질의 인자**로 들어온다. 검색 필터와 같은 뜻이다 (D69) —
    # 벗기고, 공백뿐이거나 비면 거르지 않는다. 예전에는 원문 그대로 비교해 `''` 가 0행이었다.
    # NUL·서로게이트도 같은 자리에서 걸린다 (Grok 이 라이브에서 `module=%00` 으로 찾았던 구멍).
    module = _filter_text({"module": module}, "module")
    where, params = _event_filters(project, module, since)

    with connect(dsn) as conn, conn.cursor() as cur:
        # **모든 문장이 한 스냅숏을 본다.** 서버 기본값(READ COMMITTED)이면 문장마다 새 스냅숏이라
        # 그 사이 커밋된 `save_event` 가 `by_kind` 에만 들어가 `total` 과 합이 어긋났다
        # (2026-12-18 감사 실측: 쓰기 넷 아래 879번 중 130번). 읽기만 하므로 READ ONLY 다.
        # 이 트랜잭션은 SELECT 만 하고 행을 잠그지 않으니 RR 에서도 직렬화 실패(40001)가 나지 않는다 —
        # 원장이 덧붙이기만 해서가 아니다(운영 절차는 지운다). 잠그는 문장을 더하면 이 판단을 다시 한다.
        # 첫 문장 전에 정해야 BEGIN 에 실린다.
        conn.isolation_level = psycopg.IsolationLevel.REPEATABLE_READ
        conn.read_only = True
        cur.execute(
            f"""
            SELECT count(*) AS total,
                   ROUND(EXTRACT(EPOCH FROM AVG(resolved_at - occurred_at)))
                     AS avg_resolution_seconds
            FROM kb_events WHERE {where}
            """,
            params,
        )
        head = cur.fetchone()

        buckets: dict[str, dict[str, int]] = {}
        omitted = 0   # module 갈래가 채운다. 초기값을 두어 이름이 루프에 매이지 않게 한다
        for field, key in (("kind", "by_kind"), ("result", "by_result"), ("module", "by_module")):
            # `kind`·`result` 는 닫힌 enum 이라 천장이 필요 없다. `module` 만 열려 있다 (D58).
            # 정렬은 SQL 이 한다 — 파이썬에서 자르면 어느 열둘인지가 로케일에 따라 흔들린다.
            # 정렬만 SQL 이 한다. **LIMIT 을 걸지 않는다** — 걸면 몇 개가 떨어졌는지
            # 셀 수 없고, `by_module_omitted` 가 "천장이 걸렸다" 로만 줄어든다 (실측으로 드러났다).
            # module 수는 운영자가 고르는 값이지 요청이 부풀릴 수 있는 값이 아니다.
            order = (
                f' ORDER BY count(*) DESC, {field} COLLATE "C" ASC' if field == "module" else ""
            )
            cur.execute(
                f"SELECT {field} AS bucket, count(*) AS n FROM kb_events"
                f" WHERE {where} GROUP BY {field}{order}",
                params,
            )
            # module 이 NULL 인 행의 키는 넣지 않는다 — JSON 키는 null 일 수 없고
            # "null" 은 실제 모듈명과 충돌한다. 그 행들은 total 에 그대로 남는다 (D23).
            rows = [r for r in cur.fetchall() if r["bucket"] is not None]
            if field == "module":
                # 떨어진 **키 수**다. 떨어진 키들의 *행 수*는 알 수 없고, 그것까지 알려면
                # 목록 표면이 필요하다 — v1 은 만들지 않는다 (D58).
                omitted = max(0, len(rows) - BY_MODULE_LIMIT)
                rows = rows[:BY_MODULE_LIMIT]
            buckets[key] = {row["bucket"]: row["n"] for row in rows}

        event, shown, uncounted = _repeat_links(cur, project)
        cur.execute(
            f"""
            SELECT s.module, s.root_cause, count(*) AS count
            FROM (SELECT id FROM kb_events WHERE {where}) AS hit
            LEFT JOIN unnest(%(event)s::bigint[], %(shown)s::bigint[]) AS l (event, shown) ON l.event = hit.id
            JOIN kb_events AS s ON s.id = coalesce(l.shown, hit.id)
            WHERE s.root_cause IS NOT NULL AND NOT hit.id = ANY(%(uncounted)s::bigint[])
            GROUP BY s.module, s.root_cause
            HAVING count(*) >= {REPEAT_MIN_COUNT}
            -- COLLATE "C" (D69) — by_module 과 같은 이유다 (D58). LIMIT 이 이 순서로 자른다.
            ORDER BY count DESC, s.root_cause COLLATE "C" ASC, s.module COLLATE "C" ASC NULLS LAST
            LIMIT {REPEAT_LIMIT}
            """,
            {**params, "event": event, "shown": shown, "uncounted": uncounted},
        )
        repeat_causes = [
            {"module": r["module"], "root_cause": r["root_cause"], "count": r["count"]}
            for r in cur.fetchall()
        ]

    avg = head["avg_resolution_seconds"]
    return {
        "total": head["total"],
        **buckets,
        # D58. `0` 이면 `sum(by_module) <= total` 의 차이가 D23 의 뜻 그대로다.
        # `0` 이 아니면 천장이 걸린 것이고, **떨어진 키들의 행 수는 알 수 없다** —
        # 그것까지 알려면 목록 표면이 필요하고 v1 은 만들지 않는다.
        "by_module_omitted": omitted,
        "repeat_causes": repeat_causes,
        # 전부 미해결이면 0 이 아니라 null 이다 (D23).
        "avg_resolution_seconds": int(avg) if avg is not None else None,
    }


@functools.cache
def software() -> dict[str, Any]:
    """이 프로그램의 판 (D104 ④). 패키지의 판은 오르지 않으므로 PC 를 가르는 것은 뒤의 둘이다. 깔린 자리와 DSN 은 싣지 않는다.
    한 번만 읽는다 — 플러그인을 올리면 도는 세션의 폴더가 사라질 수 있다."""
    return {"version": __version__, "rules_version": ingest_rules.RULES_VERSION, "schema_version": migrations.latest_version()}


def kb_status(dsn: str, project: str) -> dict[str, Any]:
    """D23 옆의 새 사실. 모르는 project 도 같은 0 을 돌려준다 — NOT_FOUND 가 아니다."""
    project = normalize_project(project)
    with connect(dsn) as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT
              (SELECT count(*) FROM kb_documents WHERE project = %(p)s) AS documents,
              (SELECT count(*) FROM kb_chunks c JOIN kb_documents d ON d.id = c.document_id
                 WHERE d.project = %(p)s) AS chunks,
              (SELECT count(*) FROM kb_events WHERE project = %(p)s) AS events,
              -- 성공한 run 이 한 번도 없으면 null. 빈 값이 정상이지 스텁이 아니다.
              -- 실패한 run 은 세지 않는다 (D32) — 세면 실패가 마지막 색인으로 보고된다.
              (SELECT max(finished_at) FROM kb_ingest_runs
                 WHERE project = %(p)s AND status = ANY(%(counted)s)) AS last_ingest_at,
              -- D48–D52. 검색 둘이 여기에 쓴다. 이 질의 자신은 쓰지 않는다 (D48).
              -- D83. 최근 창만 센다 — 시계는 `created_at` 을 찍은 DB 의 now() 하나다. 창은 D51 의 (project, created_at DESC)
              -- 인덱스가 범위로 걷는다. 창 밖의 행은 남아 있지만 세지 않는다.
              (SELECT count(*) FROM kb_query_logs
                 WHERE project = %(p)s AND hit_count = 0
                   AND created_at >= now() - make_interval(days => %(window)s)) AS zero_hit_queries
            """,
            {"p": project, "counted": sorted(INGEST_COUNTED_STATUSES), "window": ZERO_HIT_WINDOW_DAYS},
        )
        row = cur.fetchone()
        run = cur.execute(
            "SELECT status, started_at, finished_at, commit_sha, files_failed, failures"
            " FROM kb_ingest_runs WHERE project = %s ORDER BY id DESC LIMIT 1",
            (project,),
        ).fetchone()
        # 가드의 주인(`_index_origin`)이 아니라 지금 본문이 온 곳이다 — 원격을 모르는 run 뒤에는 모른다고 답한다 (D102 ④).
        source = cur.execute(
            "SELECT origin FROM kb_ingest_runs WHERE project = %s AND status = ANY(%s) ORDER BY id DESC LIMIT 1",
            (project, sorted(INGEST_COUNTED_STATUSES)),
        ).fetchone()

    last = row["last_ingest_at"]
    return {
        "documents": row["documents"],
        "chunks": row["chunks"],
        "events": row["events"],
        "last_ingest_at": last.isoformat() if last is not None else None,
        "last_run": _last_run(run),
        "index_origin": source["origin"] if source is not None else None,
        "zero_hit_queries": row["zero_hit_queries"],
        "zero_hit_window_days": ZERO_HIT_WINDOW_DAYS,
        "software": dict(software()),
    }


def _last_run(row: dict[str, Any] | None) -> dict[str, Any] | None:
    """가장 최근 run (상태 불문, D98 ⑥). 색인이 비었거나 낡은 까닭을 모델이 읽는 자리다 — `last_ingest_at` 의 `null` 은
    "돈 적이 없다" 와 "매번 실패한다" 를 가르지 못했다. 사유는 닫힌 코드이고 문구(`error`)는 싣지 않는다 (D32)."""
    if row is None:
        return None
    finished = row["finished_at"]
    return {
        "status": row["status"],
        "started_at": row["started_at"].isoformat(),
        "finished_at": finished.isoformat() if finished is not None else None,
        "commit_sha": row["commit_sha"] or "",
        "files_failed": row["files_failed"] or 0,
        "failures": row["failures"] or [],
    }


# --- 5단계 ingest (D30 · D32 · D86) -----------------------------------------

# 컬럼의 값 집합이다. `partial` 은 싣지 못한 문서가 있는 채 끝까지 간 run 이다 (D98). D86 이전 행의 `partial` 은
# 백필 실패였다 — 어느 쪽이든 텍스트 색인은 끝까지 갔다 (DDL 주석과 같은 집합이다 — test_schema_contract).
INGEST_STATUSES = frozenset({"running", "ok", "partial", "failed"})
# kb_status 의 last_ingest_at 이 세는 것 (D32). 실패한 run 을 세면 실패가
# 마지막 색인으로 보고된다. 아무도 읽지 않는 값 집합은 틀려도 드러나지 않으므로
# 이 둘이 kb_status 의 SQL 과 _finish 의 가드에서 실제로 쓰인다.
# `partial` 은 읽을 수 있는 문서를 다 실은 run 이라 센다 — 무엇이 빠졌는지는 `last_run` 이 말한다 (D98 ⑥).
INGEST_COUNTED_STATUSES = frozenset({"ok", "partial"})
LOCK_NAMESPACE = "sillok:ingest"
# 고정 문구다. project 값을 넣지 않는다 — 고정이어야 검사가 잠글 수 있다 (D32).
LOCKED_MESSAGE = "ingest already running for this project"
INTERRUPTED = "interrupted"
ERROR_MAX = 500
# D98 ③. 문서 하나의 실패(`path` 가 있다)와 run 자체의 실패(`path` 가 null)의 닫힌 코드다. HTTP · MCP 에는 이 코드만 나간다.
FILE_FAILURES = frozenset({"not-utf8", "nul", "name", "blob-missing", "too-large", "error"})
RUN_FAILURES = frozenset({"git", "no-docs", INTERRUPTED, "error"})
# 그 커밋의 내용이 읽히지 않는다 — 어느 PC 에서나 같다. 옛 청크를 두면 지금은 없는 글이 검색에 남는다 (D98 ②).
UNREADABLE = frozenset({"not-utf8", "nul"})
# 행과 `kb_status` 가 싣는 실패의 수. 전체 수는 `files_failed` 가 센다 — 질의당 토큰은 고정이다 (D58).
FAILURES_KEPT = 12
# 청크의 검색 글. tsv 생성식과 **같은 식**이어야 발췌(`ts_headline`)가 키워드가 본 것을 본다.
# 파이썬에서 이어 붙이지 않는다 — 그러면 같은 규칙의 세 번째 사본이 생겨 검사가 물지 않는다.
CHUNK_TEXT_SQL = "coalesce(heading_path, '') || ' ' || content"


class IngestLocked(ContractFailure):
    """같은 project 의 ingest 가 이미 돌고 있다 (D32).

    api 가 이것을 CONFLICT 409 로 접는다. 포괄 예외 핸들러에 걸리면
    락 거절이 500 으로 나간다 — 그래서 전용 예외가 있어야 한다.
    """


class IngestFailed(Exception):
    """run 을 끝까지 가지 못하게 하는 것. 이 예외가 status='failed' 를 만든다. 문서 하나의 실패는 `ingest.FileFailed` 다 (D98)."""

    def __init__(self, message: str, reason: str = "error") -> None:
        super().__init__(message)
        self.reason = reason


# 게이트의 키 모양을 그대로 쓴다 (D56, `scripts/check-layout.mjs` 의 SECRETS 첫 줄).
# 새 모양을 발명하지 않는다 — `sk-proj-`·PEM·`ghp-` 는 이 컬럼으로 오는 길을 재지 않았다.
# 임베딩 제공자가 없어진 뒤에도(D86) 남긴다 — 예외 문구에 비밀이 실려 오는 길은 제공자 하나가 아니다.
_KEY_SHAPE = re.compile(r"(?<![A-Za-z0-9])sk-[A-Za-z0-9_-]{16,}")

# 직렬화가 **시작되는** 자리다 — 여는 중괄호 뒤에 바로 따옴표가 오는 모양.
# dict repr(`{'error': …`)과 JSON(`{"error": …`) 둘 다이고, 그 둘이 제공자가 보내는 것이다.
# **맨 `{` 로 끊지 않는다.** 그러면 중괄호가 든 도메인 요약이 통째로 날아간다 —
# `doc_type "{invented}" is outside the taxonomy` 가 `doc_type "` 만 남는 것을 실측했다.
# 그 값이야말로 이 컬럼이 있는 이유다.
_PAYLOAD_START = re.compile(r"\{\s*[\"']")


def _clip(text: object) -> str:
    """error 는 첫 문서 실패(run 이 따로 멈췄으면 그 까닭)의 첫 줄이고 상한에서 자른다. run 하나가 로그가 되면 안 된다 (D32).

    **D31 이 요구하는 것이 하나 더 있다 — `키·DSN·응답 본문을 싣지 않는다`.**
    D32 의 첫 줄 자르기는 그것을 못 한다: 제공자 예외는 본문을 *같은 줄에* 붙여 온다.
    2026-09-16 실측에서 이 컬럼이 OpenAI 응답 본문을 통째로 들고 있었다.

    그래서 **직렬화가 시작되는 자리에서 끊는다** — 여는 중괄호 뒤에 따옴표가 오는 모양.
    `[` 로는 끊지 않는다 — `[Errno 111]`·`[WinError …]` 가 직렬화가 아니라 실패 요약
    그 자체라서다. 맨 `{` 로도 끊지 않는다 — 중괄호가 든 도메인 요약이 날아간다
    (둘 다 Grok 이 짚었고 둘 다 실측했다). `Error code: 401` 은 본문이 아니라
    남겨야 하는 요약이고, 그 뒤의 dict 가 본문이다.

    이 함수는 DB 컬럼과 서버 로그 **둘 다** 먹인다. 갈라 두지 않는다 —
    표면 하나에만 세정기를 다는 것이 애초에 이 결함을 만든 부류다.
    """
    body = str(text)
    payload = _PAYLOAD_START.search(body)
    if payload:
        body = body[: payload.start()].rstrip()
    body = _KEY_SHAPE.sub("***", migrations.redact_dsn(body))
    lines = body.splitlines()
    return (lines[0] if lines else "")[:ERROR_MAX]


def _run_error(exc: BaseException) -> str:
    """run 행의 `error` — **비지 않는다** (D32 `failed` 에서 반드시 있다).

    `_clip` 은 메시지가 없거나, 직렬화로 시작하거나, 첫 줄이 빈 예외에 빈 문자열을 낸다.
    그때는 예외 클래스 이름이다 — 본문을 싣지 않는 세정(D31)은 그대로다.
    """
    return _clip(exc) or type(exc).__name__


def ingest_run_error(dsn: str, run_id: int) -> str | None:
    """CLI 가 실패 사유를 stderr 에 싣는 문 (D32 · D19). **HTTP 에는 싣지 않는다** (D32).

    사유는 `kb_ingest_runs.error` 에만 있었고 5432 를 열지 않고는 읽을 수 없었다(2026-09-26 감사).
    CLI 는 자기 SQL 을 갖지 않으므로 여기서 읽는다.
    """
    with connect(dsn) as conn, conn.cursor() as cur:
        row = cur.execute("SELECT error FROM kb_ingest_runs WHERE id = %s", (run_id,)).fetchone()
    return row["error"] if row else None


def _write_document(conn: psycopg.Connection, project: str, doc: dict[str, Any]) -> int:
    """문서 하나가 트랜잭션 하나다 (D32).

    kb_documents upsert + 그 문서의 청크 DELETE + INSERT 가 한 트랜잭션에 든다.
    나누면 그 사이에 들어온 검색이 문서를 0건으로 돌려준다 — 오류 없이 조용히.
    """
    with conn.transaction(), conn.cursor() as cur:
        row = cur.execute(
            """
            INSERT INTO kb_documents
              (project, repo, path, doc_type, module, status, title, commit_sha, content_hash, source_mtime,
               rules_version)
            VALUES (%(project)s, '', %(path)s, %(doc_type)s, %(module)s, %(status)s, %(title)s,
                    %(commit_sha)s, %(content_hash)s, %(source_mtime)s, %(rules_version)s)
            ON CONFLICT (project, repo, path) DO UPDATE SET
              doc_type = EXCLUDED.doc_type,
              module = EXCLUDED.module,
              status = EXCLUDED.status,
              title = EXCLUDED.title,
              -- D88. 그 행을 마지막으로 쓴 run 의 커밋이다 — 쓰지 않은 행은 옛 커밋을 그대로 갖는다.
              commit_sha = EXCLUDED.commit_sha,
              content_hash = EXCLUDED.content_hash,
              rules_version = EXCLUDED.rules_version,
              -- `source_mtime` 은 `commit_sha` 의 committer 시각이다 — 둘은 언제나 짝으로 바뀐다 (D88 ④).
              source_mtime = EXCLUDED.source_mtime,
              -- 판만 낡아 다시 만든 행은 내용이 바뀌지 않았다 (D71) — 색인 시각을 그대로 둔다.
              indexed_at = CASE WHEN %(content_changed)s THEN now() ELSE kb_documents.indexed_at END
            RETURNING id
            """,
            {"project": project, **doc},
        ).fetchone()
        document_id = row["id"]
        # 재색인은 문서 행을 유지한 채 청크만 지우고 다시 넣는다.
        # ON DELETE CASCADE 는 문서 행이 지워질 때만 돈다 (D30).
        cur.execute("DELETE FROM kb_chunks WHERE document_id = %s", (document_id,))
        # 청크는 한 번에 보낸다 — psycopg 의 executemany 는 파이프라인으로 왕복을 묶는다.
        # 청크마다 execute 하던 동안 540청크 문서 한 편에 중앙값 149ms, 이렇게 57ms 였다 (2026-12-18 감사 실측).
        # tsv 는 GENERATED ALWAYS 다. 컬럼 목록에 넣으면 오류다.
        cur.executemany(
            "INSERT INTO kb_chunks (document_id, chunk_idx, heading_path, content) VALUES (%s, %s, %s, %s)",
            [(document_id, p.chunk_idx, p.heading_path, p.content) for p in doc["chunks"]],
        )
    return document_id


def ingest(dsn: str, project: object, workspace: str, *, force: bool = False, auto: bool = False) -> dict[str, Any]:
    """5단계. 전체 스캔이 곧 삭제 판정이다 (D30·D32). 임베딩 패스는 없다 (D86).

    원천은 `workspace` 저장소의 원격 기본값 브랜치 커밋이다 (D88). 작업 트리의 파일을 열지 않는다.
    `force`·`auto` 는 순서 가드(D89)와 자동 색인(D90)의 손잡이다.

    연결은 autocommit 으로 연다. 켜지 않으면 블록 밖 문장 하나가 암묵 트랜잭션을 열어
    이후 conn.transaction() 이 전부 세이브포인트가 되고 run 전체가 한 트랜잭션이 된다 —
    그 고장은 실패가 아니라 통과로 나온다.
    """
    project = normalize_project(project)
    root = os.fspath(workspace)

    with connect(dsn, autocommit=True, limit=INGEST_LIMIT) as conn:
        with conn.cursor() as cur:
            got = cur.execute(
                "SELECT pg_try_advisory_lock(hashtext(%s), hashtext(%s)) AS got",
                (LOCK_NAMESPACE, project),
            ).fetchone()["got"]
        if not got:
            raise IngestLocked(LOCKED_MESSAGE)
        try:
            return _run(conn, project, root, force=force, auto=auto)
        finally:
            # run 이 끝나면 명시적으로 푼다. serve 는 장수 프로세스라
            # 연결이 재사용되면 세션 락이 남는다 (D32).
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT pg_advisory_unlock(hashtext(%s), hashtext(%s))",
                    (LOCK_NAMESPACE, project),
                )


def _file_failure(shown: str, exc: Exception) -> ingest_rules.FileFailed | None:
    """문서 하나에서 난 예외가 그 문서의 것인가 (D98 ①). 아니면 None 이고 run 이 멈춘다.

    DB 의 거절은 값(SQLSTATE 22) · 제약(23) · 한도(54)만 문서의 것이다. 연결·디스크·권한의 문제면 다음 문서에서도 같다 —
    이어 가면 남은 문서를 전부 `error` 로 적고 삭제까지 반영한다. DB 밖의 예외는 그 문서의 내용을 다루다 난 것이다.
    """
    if isinstance(exc, ingest_rules.FileFailed):
        return exc
    message = f"{shown}: {_run_error(exc)}"
    if not isinstance(exc, psycopg.Error):
        return ingest_rules.FileFailed(message)
    if (exc.sqlstate or "").startswith("54"):  # 청크가 tsvector 의 한도를 넘었다
        return ingest_rules.FileFailed(message, "too-large")
    if isinstance(exc, (psycopg.DataError, psycopg.IntegrityError)):
        return ingest_rules.FileFailed(message)
    return None


def _finish(
    conn: psycopg.Connection,
    run_id: int,
    status: str,
    error: str | None,
    counters: dict[str, int],
    failures: list[dict[str, str | None]],
) -> None:
    """카운터는 종료 UPDATE 에서 상태와 같은 트랜잭션에 쓴다. 진행 중에는 NULL 이다 (D32).

    값 집합 밖의 상태를 쓰면 여기서 막는다. DDL 에 CHECK 를 넣지 않기로 했으므로(D25)
    그 자리를 지키는 것은 이 가드뿐이다.
    """
    if status not in INGEST_STATUSES:
        raise IngestFailed(f"unknown ingest status: {status!r}")
    for item in failures:
        if item["reason"] not in (RUN_FAILURES if item["path"] is None else FILE_FAILURES):
            raise IngestFailed(f"unknown failure reason: {item['reason']!r}")
    with conn.transaction(), conn.cursor() as cur:
        cur.execute(
            "UPDATE kb_ingest_runs SET status = %(status)s, error = %(error)s, finished_at = now(),"
            " files_seen = %(files_seen)s, files_changed = %(files_changed)s,"
            " files_deleted = %(files_deleted)s, files_failed = %(files_failed)s,"
            " chunks_upserted = %(chunks_upserted)s, failures = %(failures)s"
            " WHERE id = %(id)s",
            {
                "id": run_id,
                "status": status,
                "error": error,
                "failures": psycopg.types.json.Jsonb(failures[:FAILURES_KEPT]),
                **counters,
            },
        )


def _index_file(
    conn: psycopg.Connection,
    project: str,
    item: ingest_rules.Scanned,
    raw: bytes,
    source: tuple[str, datetime],
    known: dict[str, tuple[str, int, str]],
    fresh: set[str],
    counters: dict[str, int],
) -> None:
    """blob 하나를 판정하고, 바뀌었으면 그 문서의 트랜잭션 하나로 쓴다 (D30 · D32 · D88).

    `source` 는 이 run 의 커밋과 그 committer 시각이다 — 쓰는 행에만 실린다 (D88 ④).
    """
    if not item.storable:
        raise ingest_rules.unstorable(item)
    commit, committed_at = source
    text = ingest_rules.normalize(raw, item.path)
    digest = ingest_rules.content_hash(text)
    stored_hash, stored_rules, stored_commit = known.get(item.path, (None, None, None))
    same_body = stored_hash == digest
    if same_body and stored_rules >= ingest_rules.RULES_VERSION:
        if stored_commit not in fresh:
            _restamp(conn, project, item.path, commit, committed_at)
        return
    meta = ingest_rules.derive_meta(item.path, text)
    _, body = ingest_rules.split_front_matter(text)
    pieces, size = ingest_rules.measured_chunks(item.path, body, ingest_rules.MAX_DOCUMENT_BYTES)
    if size > ingest_rules.MAX_DOCUMENT_BYTES:
        raise ingest_rules.FileFailed(
            f"{ingest_rules.printable(item.path)}: 파일은 {len(raw):,} 바이트지만 실리는 크기가 {ingest_rules.MAX_DOCUMENT_BYTES:,} 바이트를 넘는다"
            f" (청크마다 제목 경로와 {ingest_rules.ROW_BYTES} 바이트를 더 센다) — 문서를 나눈다 (D105)", "too-large"
        )
    _write_document(
        conn,
        project,
        {
            "path": item.path,
            "commit_sha": commit,
            "content_hash": digest,
            "source_mtime": committed_at,
            "chunks": pieces,
            "rules_version": ingest_rules.RULES_VERSION,
            # 판만 낡았으면 내용은 바뀌지 않았다 — `indexed_at` 을 건드리지 않고 `files_changed` 에 세지 않는다 (D71).
            # `commit_sha`·`source_mtime` 은 이 run 의 것이다 (D88 ④). 한 일은 `chunks_upserted` 가 센다.
            "content_changed": not same_body,
            **meta,
        },
    )
    if not same_body:
        counters["files_changed"] += 1
    counters["chunks_upserted"] += len(pieces)


def _restamp(conn: psycopg.Connection, project: str, path: str, commit: str, committed_at: datetime) -> None:
    """본문도 판도 그대로인 행의 커밋을 N 으로 옮긴다 (D88 ④). 청크 · `indexed_at` 은 건드리지 않고 `files_changed` 에 세지 않는다."""
    with conn.transaction(), conn.cursor() as cur:
        cur.execute(
            "UPDATE kb_documents SET commit_sha = %s, source_mtime = %s"
            " WHERE project = %s AND repo = '' AND path = %s",
            (commit, committed_at, project, path),
        )


def _index_origin(cur: psycopg.Cursor, project: str) -> str | None:
    """이 라벨의 색인의 주인 (D102 ②). 원격을 모르는 run 은 건너뛴다 — 그 run 뒤에 아무나 색인을 가져가지 않게."""
    row = cur.execute(
        "SELECT origin FROM kb_ingest_runs WHERE project = %s AND status = ANY(%s) AND origin IS NOT NULL"
        " ORDER BY id DESC LIMIT 1",
        (project, sorted(INGEST_COUNTED_STATUSES)),
    ).fetchone()
    return row["origin"] if row is not None else None


def _order_skip(
    conn: psycopg.Connection, project: str, root: str, commit: str, origin: str | None, *, auto: bool
) -> str | None:
    """순서 가드 (D89 ②). 건너뛸 사유, 진행이면 None. D32 의 advisory 락 **안에서** 부른다 — 밖에서 보면
    판정과 run 사이에 다른 run 이 S 를 옮긴다. `force` 는 부르는 쪽이 먼저 본다 (위에서 첫째 줄).

    S 는 같은 project 의 `commit_sha` 가 있는 마지막 `ok`·`partial` run 의 커밋, N 은 `commit` 이다. `partial` 도 색인을 그 커밋으로
    옮겼다 (D98 ④) — 세지 않으면 못 읽는 문서 하나가 있는 저장소의 색인을 옛 커밋이 되돌린다.
    """
    with conn.cursor() as cur:
        newest = cur.execute(
            "SELECT max(rules_version) AS v FROM kb_documents WHERE project = %s", (project,)
        ).fetchone()["v"]
        # 새 판이 쓴 색인을 옛 판이 옛 규칙으로 덮지 않는다 — S 와 무관하게 먼저 본다.
        if newest is not None and newest > ingest_rules.RULES_VERSION:
            return "outdated-software"
        # 커밋보다 먼저 본다 — 포크는 S 를 품고 있어 커밋만 보면 앞으로 간 것이다 (D102 ②).
        known = _index_origin(cur, project)
        if origin is not None and known is not None and not gitsource.same_origin(origin, known):
            return "other-origin"
        # D88 전의 run 은 커밋이 없다 — S 가 아니다.
        base = cur.execute(
            "SELECT commit_sha FROM kb_ingest_runs WHERE project = %s AND status = ANY(%s)"
            " AND commit_sha IS NOT NULL AND commit_sha <> '' ORDER BY id DESC LIMIT 1",
            (project, sorted(INGEST_COUNTED_STATUSES)),
        ).fetchone()
        if base is None:
            return None
        if base["commit_sha"] == commit:
            # 빠른 끝은 자동 색인(D90)만이고, 가장 최근 run(상태 불문)이 N 에서 끝난 ok 이고 행이 전부 이 판일 때뿐이다 —
            # 그 뒤 실패한 run 이 행을 고쳤을 수 있고, 판이 낡은 행은 다시 만들어야 한다. 손으로 부른 ingest 는 run 을 돈다.
            if not auto:
                return None
            last = cur.execute(
                "SELECT status, commit_sha FROM kb_ingest_runs WHERE project = %s ORDER BY id DESC LIMIT 1", (project,)
            ).fetchone()
            stale = cur.execute(
                "SELECT EXISTS (SELECT 1 FROM kb_documents WHERE project = %s AND rules_version <> %s) AS stale",
                (project, ingest_rules.RULES_VERSION),
            ).fetchone()["stale"]
            # 주인을 모르는 색인이면 한 번 돌아 주인을 적는다 — 이 빠른 끝만 되풀이하면 먼저 앞서간 포크가 주인이 된다 (D102 ②).
            unclaimed = origin is not None and known is None
            done = (last["status"], last["commit_sha"]) == ("ok", commit) and not stale and not unclaimed
            return "up-to-date" if done else None
    base_commit = base["commit_sha"]
    if not gitsource.has_commit(root, base_commit):
        return "unknown-base"
    if gitsource.is_ancestor(root, base_commit, commit):
        return None
    if gitsource.is_ancestor(root, commit, base_commit):
        return "behind"
    # 서로 조상이 아니다 — fetch 에 실패한 PC 의 낡은 `origin/main` 이 다시 쓴 기록을 되돌리지 않게 건너뛴다. 의도한 재작성은 `force` 다.
    return "diverged"


def _skipped(project: str, commit: str, reason: str) -> dict[str, Any]:
    """건너뜀의 응답 (D89 ③). run 행을 만들지 않는다 — 상태 집합과 순서 가드의 S(D98 ④)가 그대로다."""
    return {
        "run_id": None,
        "project": project,
        "status": "skipped",
        "skip_reason": reason,
        "commit_sha": commit,
        "files_seen": 0,
        "files_changed": 0,
        "files_deleted": 0,
        "files_failed": 0,
        "chunks_upserted": 0,
        "skipped": [],
        "failed": [],
    }


def _document_bytes(root: str, commit: str) -> tuple[int, bool]:
    """`commit` 을 색인하면 실리는 크기의 합과, 그것을 쟀는지 (D105 ②). 같은 내용이라도 경로마다 행이므로 경로마다 센다. 실을 수 없는 문서는 세지 않는다.
    파일의 크기만 더해도 상한을 넘으면 읽지 않고 그 합을 False 와 같이 낸다 — 실리는 크기는 그 몇 배일 수 있다."""
    files, _ = ingest_rules.scan_tree(gitsource.list_entries(root, commit))
    sizes = gitsource.blob_sizes(root, [f.oid for f in files if f.storable])
    limit = ingest_rules.MAX_DOCUMENT_BYTES
    wanted = [f for f in files if f.storable and sizes.get(f.oid, limit + 1) <= limit]
    plain = sum(sizes[f.oid] for f in wanted)
    if plain > AUTO_TOTAL_BYTES:
        return plain, False
    blobs = gitsource.read_blobs(root, list(dict.fromkeys(f.oid for f in wanted)))
    stored: dict[str, int] = {}
    for f in wanted:
        if f.oid in stored or f.oid not in blobs:
            continue
        try:
            _, body = ingest_rules.split_front_matter(ingest_rules.normalize(blobs[f.oid], f.path))
        except ingest_rules.FileFailed:
            continue
        _, stored[f.oid] = ingest_rules.measured_chunks("", body, limit)
    each = [stored[f.oid] + len(f.path.encode("utf-8")) for f in wanted if f.oid in stored]
    return sum(size for size in each if size <= limit), True


def _run(conn: psycopg.Connection, project: str, root: str, *, force: bool, auto: bool) -> dict[str, Any]:
    # 커밋을 먼저 정한다 — 순서 가드(D89)는 run 행을 만들기 전에 판정한다. 정하지 못한 사유는 run 의 실패로 남긴다 (D88 ⑥).
    commit: str | None = None
    unresolved: gitsource.GitFailed | None = None
    try:
        commit = gitsource.resolve_target(root)
    except gitsource.GitFailed as exc:
        unresolved = exc
    origin = gitsource.repo_origin(root) if commit is not None else None

    if commit is not None and not force:
        reason = _order_skip(conn, project, root, commit, origin, auto=auto)
        if reason is not None:
            # debug 다 — 두 얼굴(CLI · 자동 색인)이 사유를 stderr 한 줄로 이미 쓴다 (D89 ③ · D90 ①). info 면 두 줄이었다.
            log.debug("ingest %s: 커밋 %s 을 건너뛴다 (%s, D89)", project, commit[:12], reason)
            return _skipped(project, commit, reason)
    if commit is not None and auto:
        try:
            total, measured = _document_bytes(root, commit)
        except gitsource.GitFailed:
            total, measured = 0, False  # 트리를 읽지 못하는 사유는 아래의 run 이 남긴다
        if total > AUTO_TOTAL_BYTES:
            return dict(_skipped(project, commit, "too-big"), document_bytes=total, measured=measured)

    with conn.cursor() as cur:
        # 락이 그 행들이 죽었다는 증거다 — 살아 있는 run 이 있었다면 락을 못 얻었다.
        # finished_at 은 NULL 로 둔다. 언제 죽었는지 모르는데 지금 시각을 넣으면 새 거짓말이다.
        cur.execute(
            "UPDATE kb_ingest_runs SET status = 'failed', error = %s, failures = %s"
            " WHERE project = %s AND status = 'running'",
            (INTERRUPTED, psycopg.types.json.Jsonb([{"path": None, "reason": INTERRUPTED}]), project),
        )
        run_id = cur.execute(
            "INSERT INTO kb_ingest_runs (project, status, commit_sha, origin) VALUES (%s, 'running', %s, %s) RETURNING id",
            (project, commit, origin),
        ).fetchone()["id"]

    counters = {"files_seen": 0, "files_changed": 0, "files_deleted": 0, "files_failed": 0, "chunks_upserted": 0}
    status = "ok"
    error: str | None = None
    skipped: list[dict[str, str]] = []
    failed: list[dict[str, str]] = []
    run_failure: list[dict[str, str | None]] = []

    try:
        if unresolved is not None:
            raise unresolved
        assert commit is not None
        files, skips = ingest_rules.scan_tree(gitsource.list_entries(root, commit))
        skipped = [{"path": s.path, "reason": s.reason} for s in skips]
        counters["files_seen"] = len(files)
        # 잘못된 workspace 한 번이 인덱스를 통째로 지우는 것이 이 결정의 유일한 파국이다.
        if not files:
            raise IngestFailed("scan found no .md under the D9 paths", "no-docs")

        with conn.cursor() as cur:
            known = {
                r["path"]: (r["content_hash"], r["rules_version"], r["commit_sha"])
                for r in cur.execute(
                    "SELECT path, content_hash, rules_version, commit_sha FROM kb_documents"
                    " WHERE project = %s AND repo = ''",
                    (project,),
                ).fetchall()
            }
        # 행의 커밋이 N 의 조상인가 (D88 ④). 아니면(빈 값 · 버려진 기록 · force 로 되돌린 기록) 본문이 같아도 다시 찍는다 —
        # 버려진 커밋은 새 클론에 없고 gc 가 지워 그 행을 열 수 없게 된다. 이 저장소에 없는 커밋도 조상이 아니다.
        # N 의 기록을 한 번 읽어 가른다 — 행의 커밋마다 프로세스를 띄우면 문서 수에 비례해 느렸다 (1라운드 리뷰).
        stored = {k[2] for k in known.values() if k[2]}
        fresh = stored & gitsource.ancestors(root, commit) if stored else set()

        # blob 은 한 프로세스로 한 번에 읽는다 (D88). 없는 blob 은 그 문서의 실패다 — 받으러 가지 않는다.
        # 문서의 실패는 그 경로의 차례에서 적고 다음 문서로 간다 (D98 ①).
        # 큰 blob 은 읽지도 않는다 (D105 ①) — 크기를 먼저 묻는다.
        sizes = gitsource.blob_sizes(root, [f.oid for f in files if f.storable])
        blobs = gitsource.read_blobs(root, [oid for oid, size in sizes.items() if size <= ingest_rules.MAX_DOCUMENT_BYTES])
        source = (commit, gitsource.commit_time(root, commit))
        for item in files:
            # 사유·서버 로그에 싣는 경로는 표시형이다 (D32).
            shown = ingest_rules.printable(item.path)
            try:
                if item.storable and sizes.get(item.oid, 0) > ingest_rules.MAX_DOCUMENT_BYTES:
                    raise ingest_rules.FileFailed(
                        f"{shown}: 문서가 {sizes[item.oid]:,} 바이트다 — 하나에 {ingest_rules.MAX_DOCUMENT_BYTES:,} 까지 싣는다 (D105)", "too-large"
                    )
                if item.storable and item.oid not in blobs:
                    raise ingest_rules.FileFailed(
                        f"{shown}: 이 저장소가 그 blob 을 갖지 않았다 — 부분 클론에서는 받으러 가지 않는다 (D88)", "blob-missing"
                    )
                _index_file(conn, project, item, blobs[item.oid] if item.storable else b"", source, known, fresh, counters)
            except Exception as exc:
                if not isinstance(exc, ingest_rules.FileFailed):
                    # 예상 밖 실패에도 **경로를 붙인다** (2026-09-26 리뷰) — 사유에 어느 파일인지가 없으면 고칠 곳을 모른다.
                    # 트레이스백은 서버 로그에 남는다 (D21). 사유 줄은 세정한다 (D31).
                    log.error("ingest run %s failed on %s", run_id, shown, exc_info=exc)
                failure = _file_failure(shown, exc)
                if failure is None:
                    raise IngestFailed(f"{shown}: {_run_error(exc)}") from exc
                # 담을 수 없는 이름은 표시형이다 — JSON 과 jsonb 가 원문을 담지 못한다 (D70 ②).
                failed.append({"path": item.path if item.storable else shown, "reason": failure.reason})
                counters["files_failed"] += 1
                if error is None:
                    error = _run_error(failure)
                elif isinstance(exc, ingest_rules.FileFailed) and exc.reason == "too-large":
                    # `error` 는 첫 실패만 갖는다 — 고칠 길(얼마나 큰가)이 여기 말고는 없다 (D105 ①).
                    log.warning("ingest run %s: %s", run_id, _run_error(exc))

        if len(failed) == len(files):
            # 하나도 읽지 못했으면 0건 스캔과 같다 — 삭제를 반영하지 않는다 (D30 §4 · D98 ①).
            raise IngestFailed(error or "no document could be indexed")
        if failed:
            status = "partial"
        # 제외(skip)는 삭제 후보가 아니다 (D30 §1). 빼면 파일 하나를 심볼릭 링크로
        # 바꾸는 것만으로 그 문서가 인덱스에서 지워진다. **링크 아래**도 같다 — 디렉터리를 링크로
        # 바꾸면 그 아래가 지워졌다. 접두는 `링크 + '/'` 다 — 없으면 `docs/a` 가 `docs/ab.md` 를 살린다.
        # 표시형(`exact=False`)은 키가 아니다 — 글자 그대로 같은 진짜 이름의 행을 살린다 (D70 ②).
        # 싣지 못한 문서의 옛 행도 지우지 않는다 — 지금 내용이 읽히지 않는 것(`UNREADABLE`)만 예외다 (D98 ②).
        unreadable = {f["path"] for f in failed if f["reason"] in UNREADABLE}
        # 담을 수 없는 이름은 행이 없고 드라이버도 넘기지 못한다.
        keep = [f.path for f in files if f.storable and f.path not in unreadable]
        keep += [s.path for s in skips if s.exact]
        # 서브모듈도 링크와 같다 — 그 경로와 그 아래를 지우지 않는다 (D88 ②).
        links = [s.path for s in skips if s.exact and s.reason in ("symlink", "submodule")]
        with conn.transaction(), conn.cursor() as cur:
            gone = cur.execute(
                "DELETE FROM kb_documents WHERE project = %s AND repo = ''"
                " AND NOT (path = ANY(%s))"
                " AND NOT EXISTS (SELECT 1 FROM unnest(%s::text[]) AS link(p)"
                " WHERE starts_with(path, link.p || '/'))"
                " RETURNING id",
                (project, keep, links),
            ).fetchall()
            counters["files_deleted"] = len(gone)
    except Exception as exc:
        # **run 행이 생긴 뒤의 실패는 한 길이다** (D32) — failed 로 적고 정상 반환한다.
        # 예전에는 IngestFailed·DecodeFailed 밖의 예외(파일 읽기 OSError, 문장 수준 DataError)를
        # 적고 다시 올려 HTTP 가 INTERNAL 500 이었고 CLI 는 요약 줄 없이 죽었다 (2026-09-26 감사).
        # 예상한 실패가 아니면 서버 로그에 트레이스백을 남긴다 (D21). 메시지 줄은 세정한다 (D31) —
        # 트레이스백 본문은 D21 이 서버 로그에 두기로 한 원문이다.
        # git 의 거절(저장소가 아니다 · 커밋이 없다 · 트리를 읽지 못한다, D88 ⑥)도 예상한 실패다 — 사유가 전부다.
        if not isinstance(exc, (IngestFailed, gitsource.GitFailed)):
            log.error("ingest run %s failed: %s", run_id, _run_error(exc), exc_info=exc)
        elif isinstance(exc, gitsource.GitFailed) and exc.said:
            # 디스크 경로가 섞인 줄이라 원장에 적지 않는다 (D103 ②).
            log.warning("ingest run %s: %s", run_id, ingest_rules.printable(exc.said))
        status, error = "failed", _run_error(exc)
        if not failed or len(failed) != counters["files_seen"]:
            # 우리 예외의 `reason` 만 읽는다 — `UnicodeError` 에도 같은 이름의 자유 문구가 있다.
            reason = "git" if isinstance(exc, gitsource.GitFailed) else exc.reason if isinstance(exc, IngestFailed) else "error"
            run_failure = [{"path": None, "reason": reason}]

    # **연결이 끊기면** 여기부터 예외가 그대로 올라간다 — 종료 UPDATE 와 `ingest()` 의 락 해제 모두 (D32).
    # 종료 UPDATE 전이면 행은 running 으로 남고 다음 run 이 회수한다.
    # 응답을 만들 수 없는 경우다. 연결을 닫는 자리가 `Unavailable` 로 바꾼다 (D100).
    _finish(conn, run_id, status, error, counters, run_failure + failed)

    return {
        "run_id": run_id,
        "project": project,
        "status": status,
        # 이 run 이 읽은 커밋이다 (D88). 정하지 못했으면 빈 문자열이다.
        "commit_sha": commit or "",
        **counters,
        "skipped": skipped,
        # 사유는 닫힌 코드다 (D98 ③). 문구는 지금처럼 `error` 에만 있다 (D32).
        "failed": failed,
    }


# --- 6단계 검색 (D33 · D34) --------------------------------------------------

# 사전 이름은 상수 하나에서 나온다. 색인과 질의가 다른 구성을 보면 히트가 0 인데 오류가 아니다.
TS_CONFIG = "simple"
# 이벤트 tsv 의 입력식. DDL 의 생성식과 같은 것이어야 한다 (D34 §2).
EVENT_TSV_INPUT_SQL = (
    "coalesce(title, '')      || ' ' || coalesce(summary, '')    || ' ' || "
    "coalesce(root_cause, '') || ' ' || coalesce(resolution, '')"
)
# 조각 둘까지 (D96 ⑤) — 맞힌 낱말이 떨어져 있으면 한 조각은 흔한 쪽만 보인다. 사이는 말줄임표로 잇는다.
HEADLINE_OPTS = 'StartSel="",StopSel="",MaxWords=60,MinWords=25,MaxFragments=2,FragmentDelimiter=" … "'


def _top_k(raw: object) -> int:
    """기본 8, 최대 12. 범위 밖은 거절한다 — 조용히 12 로 접지 않는다 (D33 §6 · D25 선례)."""
    if raw is None:
        return search.TOP_K_DEFAULT
    if isinstance(raw, bool) or not isinstance(raw, int):
        raise ValidationFailed("top_k must be an integer")
    if not 1 <= raw <= search.TOP_K_MAX:
        raise ValidationFailed(f"top_k must be between 1 and {search.TOP_K_MAX}")
    return raw


def _filter_text(body: dict[str, Any], field: str) -> str | None:
    """검색 **필터**의 값을 읽는다. 없거나 null 이거나 공백뿐이면 거르지 않는다 (D33 §1).

    **`_optional_text` 와 이름이 겹치면 안 된다.** 파이썬은 나중 정의로 덮으므로
    이 파일에서 먼저 정의된 쪽을 쓰는 `build_event` 가 조용히 이 함수를 부르게 된다 —
    실제로 그렇게 나 있었고, `module`·`severity` 가 D25 에 없는 트리밍을 받고 있었다.
    같은 경고가 바로 아래 `_event_search_filters` 에 이미 적혀 있었는데 되풀이했다.
    """
    raw = body.get(field)
    if raw is None:
        return None
    if not isinstance(raw, str):
        raise ValidationFailed(f"{field} must be a string")
    # 검색 **필터** 도 `text` 컬럼과 비교되므로 같은 것을 거른다.
    value = require_text(raw, field).strip()
    return value or None


# D69. 닫힌 집합인 필터는 값도 본다 — 오타가 200 빈 결과로 `zero_hit_queries` 를 부풀리지 않게.
# 저장된 값의 집합은 아니다 — ingest 는 taxonomy 밖의 값도 적힌 그대로 싣는다 (D98 ⑤). `module` 은 열린 값이라 여기 없다 (D25 레지스트리 금지).
_DOC_FILTER_ENUMS = {"doc_type": ingest_rules.DOC_TYPES, "status": ingest_rules.STATUSES}


def _enum_filter(value: str | None, field: str, allowed: frozenset[str] | None) -> str | None:
    """벗긴 **뒤에** 본다 — `"  failure  "` 는 통과하고 공백뿐이면 필터가 아니다 (D69)."""
    if value is not None and allowed is not None and value not in allowed:
        raise ValidationFailed(f"{field} must be one of {sorted(allowed)}")
    return value


def _doc_filters(body: dict[str, Any], project: str) -> tuple[str, dict[str, Any]]:
    """필터는 **키워드 팔 안에서** 건다 — 무게를 센 뒤, 후보 60행을 고르기 전이다 (D96 ③④). 병합 뒤에 거르면 걸러질 행이 후보 칸을 먹는다."""
    where = ["d.project = %(project)s"]
    params: dict[str, Any] = {"project": project}
    for field in ("module", "doc_type", "status"):
        value = _enum_filter(_filter_text(body, field), field, _DOC_FILTER_ENUMS.get(field))
        if value is not None:
            where.append(f"d.{field} = %({field})s")
            params[field] = value
    return " AND ".join(where), params


def _query_terms(cur, query: str) -> list[search.Term]:
    """질의의 낱말 (D96 ①②). 렉심은 `plainto_tsquery` 가 읽던 것과 같은 파서·사전의 `to_tsvector` 에서 꺼낸다.

    tsquery 의 글을 다시 파싱하지 않으려고 `to_tsvector` 를 쓴다 — 두 함수의 렉심 집합은 같다
    (2026-12-22 실측, 무작위 입력 3,120 에서 어긋남 0). 순서는 질의에 처음 나온 자리다.
    """
    lexemes = cur.execute(
        f"SELECT coalesce(array_agg(lexeme ORDER BY positions[1], lexeme COLLATE \"C\"), '{{}}') AS l"
        f" FROM unnest(to_tsvector('{TS_CONFIG}', %(query)s))",
        {"query": query},
    ).fetchone()["l"]
    terms = search.query_terms(lexemes)
    if len(terms) > search.TERM_MAX:
        # D96 ②. 넘는 낱말을 조용히 버리면 남은 낱말만 덮은 행이 질의 전체를 덮은 것처럼 읽힌다.
        raise ValidationFailed(f"query has more than {search.TERM_MAX} terms")
    return terms


def _cover_params(terms: list[search.Term]) -> dict[str, Any]:
    """덮음 규칙의 인자 (D96). `any` 는 낱말들을 OR 로 이은 질의다 — 후보와 `ts_rank` 가 같이 쓴다."""
    prefixed = [search.prefix_lexeme(term.text) for term in terms]
    return {
        "terms": prefixed,
        "exact": [search.exact_lexemes(term) for term in terms],
        "any": " | ".join(prefixed),
        "cover": search.COVER_MIN,
        "cover_many": search.COVER_MANY_MIN,
        "many": search.COVER_MANY_TERMS,
        "floor": search.WEIGHT_FLOOR,
    }


# D96 ③④ · D112 ①. 무게와 덮은 무게를 세는 공통 꼴. `{source}` 는 후보 행을 내는 SELECT 이고 `id` · `tsv` · `keep` 을 낸다.
# - 후보는 OR 에 걸리는 행 전부다 — 낱말마다 GIN 을 따로 타면 흔한 낱말이 같은 행을 낱말 수만큼 다시 읽는다.
# - `df` 와 `N` 은 project 전체에서 센다. 필터(`keep`)는 무게를 바꾸지 않는다.
# - `N` 의 바닥(`floor`)은 행이 적은 project 에서 "없는 낱말" 하나가 있는 낱말을 덮어 버리지 않게 한다.
# - 합은 접는다 — 무게 합이 수학적으로 같은 행이 부동소수점 끝자리로 갈리지 않고 `rank()` 에서 동점이다 (D33 §2).
# - `exactly` 는 머리가 아니라 렉심 그대로 맞힌 낱말의 무게 합이다. 히트를 정하지 않고 순서만 정한다.
_COVER_CTE = f"""
    t AS MATERIALIZED (
        SELECT u.i, u.q::tsquery AS q, u.x::tsquery AS x
        FROM unnest(%(terms)s::text[], %(exact)s::text[]) WITH ORDINALITY AS u(q, x, i)),
    cand AS MATERIALIZED ({{source}}),
    m AS MATERIALIZED (SELECT cand.id, t.i, cand.tsv @@ t.x AS exact FROM cand JOIN t ON cand.tsv @@ t.q),
    w AS (
        SELECT t.i, ln((greatest(n.n, %(floor)s) + 1)::float8 / (count(m.id) + 0.5)) AS w
        FROM t CROSS JOIN ({{total}}) AS n(n) LEFT JOIN m ON m.i = t.i
        GROUP BY t.i, n.n),
    covered AS (
        SELECT m.id, count(*) AS matched, round(sum(w.w ORDER BY w.i)::numeric, {search.WEIGHT_DIGITS}) AS covered,
               round(coalesce(sum(w.w ORDER BY w.i) FILTER (WHERE m.exact), 0)::numeric, {search.WEIGHT_DIGITS}) AS exactly
        FROM m JOIN w ON w.i = m.i GROUP BY m.id),
    hit AS (
        SELECT cand.*, covered.covered, covered.exactly, ts_rank(cand.tsv, %(any)s::tsquery, 1) AS tr
        FROM cand JOIN covered ON covered.id = cand.id
        WHERE cand.keep
          -- D112 ①. 낱말 여럿이 한 행에 같이 나오면 문턱이 낮다. `m` 은 낱말마다 한 행이라 count 가 맞힌 낱말 수다.
          AND covered.covered >= round(
              (CASE WHEN covered.matched >= %(many)s THEN %(cover_many)s ELSE %(cover)s END
               * (SELECT sum(w.w ORDER BY w.i) FROM w))::numeric, {search.WEIGHT_DIGITS}))
"""


def _keyword_arm(cur, where: str, params: dict[str, Any], terms: list[search.Term]) -> list[search.Ranked]:
    """정렬이 총순서가 아니면 순위가 실행마다 다르고, 그 순위가 곧 점수다 (D33 §2). 히트와 순서는 D96 이고, 지난 일을 적은 문서의 무게는 D111 이다."""
    if not terms:
        return []
    source = (
        f"SELECT c.id, d.repo, d.path, c.chunk_idx, d.id AS document_id, c.tsv, ({where}) AS keep,"
        # D111. 지난 일을 적은 문서의 무게다. `status` 는 NULL 일 수 없다.
        " CASE WHEN d.path ~* %(record_path)s OR d.status = ANY(%(retired)s)"
        " THEN %(record_weight)s::numeric ELSE 1 END AS standing"
        " FROM kb_chunks c JOIN kb_documents d ON d.id = c.document_id"
        " WHERE d.project = %(project)s AND c.tsv @@ %(any)s::tsquery"
    )
    total = (
        "SELECT count(*) FROM kb_chunks c JOIN kb_documents d ON d.id = c.document_id"
        " WHERE d.project = %(project)s"
    )
    rows = cur.execute(
        "WITH " + _COVER_CTE.format(source=source, total=total) + f"""
        SELECT id, repo, path, chunk_idx, document_id,
               -- rank() 는 점수 식만 본다. 타이브레이크를 여기 넣으면 rank() 가
               -- row_number() 와 같아져 알파벳 순서가 그대로 점수가 된다 (D33 §2).
               rank() OVER (ORDER BY covered * standing DESC, exactly DESC, tr DESC) AS rk
        FROM hit
        -- 풀에 들어갈 60행을 고르는 정렬은 총순서여야 한다.
        ORDER BY covered * standing DESC, exactly DESC, tr DESC, repo COLLATE "C", path COLLATE "C", chunk_idx
        LIMIT {search.CANDIDATE_POOL}
        """,
        {
            **params,
            **_cover_params(terms),
            "record_path": search.RECORD_PATH,
            "retired": sorted(search.RETIRED_STATUSES),
            "record_weight": search.RECORD_WEIGHT,
        },
    ).fetchall()
    return [
        search.Ranked((r["repo"], r["path"], r["chunk_idx"]), r["document_id"], r["rk"], dict(r))
        for r in rows
    ]


def _log_filters(params: dict[str, Any]) -> dict[str, Any]:
    """`filters` 는 **실제로 SQL 에 걸린 것만**이다 (D49).

    두 필터 빌더가 돌려준 `params` 가 곧 그 목록이다 — 값이 없는 필터는 애초에 키가 없다.
    요청의 `null` 도, MCP 얼굴이 채워 넘기는 `None` 도 `_filter_text` 에서 같이 사라지므로
    **같은 질의는 어느 얼굴로 들어와도 같은 `filters` 를 남긴다.**

    `project` 는 자기 컬럼이 있어 빼고, 시각은 `parse_timestamp` 를 통과한 UTC 의 `isoformat()` 이다 —
    `Z` 와 `+00:00` 이 같은 순간인데 문자열이 다르면 원장이 같은 질의를 둘로 센다.
    """
    return {
        key: value.isoformat() if isinstance(value, datetime) else value
        for key, value in params.items()
        if key != "project"
    }


def _log_query(
    dsn: str,
    *,
    client: str,
    tool: str,
    project: str,
    query: str | None,
    params: dict[str, Any],
    results: list[dict[str, Any]],
    with_paths: bool,
    started: float,
) -> None:
    """질의 하나를 원장에 남긴다 (D48–D52).

    **검색 연결과 다른 연결이다.** 같은 연결에 쓰면 INSERT 실패가 검색 트랜잭션을 중단시키고
    psycopg 는 롤백 전까지 그 연결의 모든 문장을 거절한다 — 그러면 실패를 삼킬 수가 없다 (D50).

    **삼키는 범위는 값 만들기까지다.** `filters` 나 `hit_paths` 를 만들다 난 버그가
    500 이 되면 안 된다. 원장이 자기가 기록하는 것을 죽일 수 있으면 안 된다는 것이 규칙이고,
    그 규칙은 쓰기 한 줄이 아니라 이 함수 전체에 걸린다.

    **그래서 만들어진 값이 아니라 재료를 받는다.** 처음에는 `filters=_log_filters(params)` 처럼
    호출자가 만들어 넘겼는데, 키워드 인자는 함수에 들어오기 **전에** 평가되므로 그 계산이
    `try` 밖이었다 — 계약이 삼키라고 한 바로 그 자리가 500 으로 새는 길이었다 (Grok 적대 리뷰).

    경고에 DSN 을 싣지 않는다 (D21·D50). 이 저장소는 예외 경로로 DSN 을 흘린 적이 이미 있다.
    """
    try:
        # 로그 쓰기 자체는 재지 않는다 (D49). 벽시계가 아니라 단조 시계다.
        latency_ms = round((time.perf_counter() - started) * 1000)
        # **값을 여기서 만든다.** 연결을 열기 전이고 `try` 안이라, 값 만들다 난 버그가
        # 연결을 쓰지도 않고 질의를 죽이지도 않는다 (D50 의 `값 만들기까지 감싼다`).
        row = {
            "project": project,
            "client": client,
            "tool": tool,
            "query": query,
            "filters": psycopg.types.json.Jsonb(_log_filters(params)),
            # D49. 문서는 돌려준 행의 path 를 결과 순서대로 중복을 접지 않고,
            # 이벤트는 NULL 이다 — 히트가 경로가 아니라 id 이기 때문이다.
            "hit_paths": [item["path"] for item in results] if with_paths else None,
            "hit_count": len(results),
            "latency_ms": latency_ms,
        }
        with connect(dsn, autocommit=True, counted=False, limit=LOG_LIMIT) as conn, conn.cursor() as cur:
            # D82 ④. 자리를 세지 않는 이 연결이 표 락 뒤에 서면 요청의 스레드를 쥔 채 기다린다 — `kb_query_logs` 를
            # ACCESS EXCLUSIVE 로 쥐자 검색 45 개가 풀을 다 쥐어 무관한 `event_stats` 가 11.1초였다(2026-12-18 실측).
            # 시한을 넘으면 기록 하나가 빠지고 D50 대로 경고 한 줄이다.
            cur.execute(f"SET lock_timeout = {int(LOG_LOCK_TIMEOUT_MS)}")
            cur.execute(
                """
                INSERT INTO kb_query_logs
                    (project, client, tool, query, filters, hit_paths, hit_count, latency_ms)
                VALUES (%(project)s, %(client)s, %(tool)s, %(query)s, %(filters)s,
                        -- 빈 목록은 psycopg 가 타입 없는 `{}` 로 보낸다. 지금 컬럼에는 들어가지만
                        -- 추론에 기대지 않는다 — 0건 질의가 §9 의 완료 조건이 서 있는 행이다.
                        %(hit_paths)s::text[], %(hit_count)s, %(latency_ms)s)
                """,
                row,
            )
    except Exception as exc:  # noqa: BLE001 - 원장이 질의를 죽이면 안 된다 (D50)
        log.warning(
            "질의 로그를 남기지 못했다 (tool=%s): %s", tool, ingest_rules.printable(_clip(getattr(exc, "reason", None) or exc))
        )


def _bounded_query(query: str) -> str:
    """벗긴 질의의 길이를 본다 (D68). SQL·원장 기록보다 앞선다.

    `websearch_to_tsquery` 는 약 2만 낱말에서 `StatementTooComplex` 로 500 이었고(2026-09-26 감사),
    통과한 긴 질의는 `kb_query_logs` 에 영구히 남았다. 넘어진 지점을 상수로 베끼지 않는다 —
    summary 와 같은 수다. `VALIDATION` 이므로 D50 에 따라 원장에 남지 않는다.
    """
    if len(query) > QUERY_MAX:
        raise ValidationFailed(f"query longer than {QUERY_MAX}")
    return query


def search_docs(dsn: str, body: dict[str, Any], *, client: str = "http") -> dict[str, Any]:
    """문서 검색 (D33 · D86). 빈 결과는 오류가 아니다 — 200 에 `{"results": []}` 다 (D21).

    **키워드 팔 하나다 (D86).** 벡터 팔은 없다 — 점수는 한 목록 위의 RRF 라 키 없던 설치의 값 그대로다.
    그 팔은 AND 가 아니라 덮음 규칙이다 (D96) — 빈 결과는 "질의 무게의 문턱(D112)을 넘은 청크가 없다" 이다.

    `client` 는 **키워드 전용**이다 (D49). 값은 `http`·`mcp` 둘뿐이고 검증하지 않는다 —
    클라이언트 입력이 아니라 호출자가 자기를 밝히는 값이다.
    """
    started = time.perf_counter()
    if not isinstance(body, dict):
        raise ValidationFailed("body must be an object")
    reject_unknown(body, SEARCH_DOCS_KEYS)  # D69
    project = normalize_project(body.get("project"))
    # search_docs 에서 query 는 필수다 — 질의 말고 신호가 없어 필터만으로는
    # "관련 문서 전부" 가 되고 그것은 설계 위반이다 (D33 §6).
    raw_query = body.get("query")
    if not isinstance(raw_query, str) or not raw_query.strip():
        raise ValidationFailed("query required")
    query = _bounded_query(require_text(raw_query, "query").strip())
    top_k = _top_k(body.get("top_k"))
    where, params = _doc_filters(body, project)

    with connect(dsn) as conn, conn.cursor() as cur:
        terms = _query_terms(cur, query)
        keyword = _keyword_arm(cur, where, params, terms)
        # 목록 하나 위의 RRF 는 그 순위의 단조 재표기다 (D33 §7 · D86).
        picked = search.order_and_cut(search.rrf(keyword), top_k)
        matched = {r.key for r in keyword}
        results = _decorate(cur, picked, terms, matched)

    data = {"results": results}
    # D50. 쓰는 자리는 하나다 — `with` 가 닫히고 **돌려줄 dict 가 만들어진 뒤**다.
    # 둘 중 하나만 지키면 두 검색 함수 중 하나에서 어긋난다 (search_events 는 모양이 반대다).
    _log_query(
        dsn,
        client=client,
        tool="search_docs",
        project=project,
        query=query,
        # 재료를 넘긴다. 만들어 넘기면 그 계산이 try 밖이 된다 (D50).
        params=params,
        results=results,
        with_paths=True,
        started=started,
    )
    return data


def _decorate(cur, picked: list[dict], terms: list[search.Term], matched: set) -> list[dict[str, Any]]:
    """`excerpt` 는 `LIMIT` 뒤에만 만든다. 후보 풀에 걸면 원문을 그만큼 다시 파싱한다.

    **한 질의로 모아 온다.** 행마다 부르면 최대 열두 번이고, `WHERE c.id = ANY(…)` 는
    순서를 보존하지 않으므로 병합 순서대로 다시 늘어놓는다 (D33 §9).
    """
    if not picked:
        return []

    ids = [row["id"] for row in picked]
    # 키워드로 걸리지 않은 행에는 ts_headline 을 쓰지 않는다 — 매칭이 없으면
    # 출력 길이가 통제되지 않는다 (실측: 2자짜리 발췌). 그 행은 앞머리를 쓴다.
    # 벡터 팔이 없는 지금(D86) 모든 행이 키워드 행이지만, 갈래는 D33 §8 의 규칙이라 남긴다.
    keyword_ids = [
        row["id"] for row in picked if (row["repo"], row["path"], row["chunk_idx"]) in matched
    ]
    rows = cur.execute(
        f"""
        SELECT c.id, c.heading_path, d.commit_sha, d.status,
               CASE WHEN c.id = ANY(%(hit)s)
                    -- 그 행이 맞힌 낱말만 AND 로 이어 자른다 (D96 ⑤). OR 로 자르면 흔한 낱말 하나가 처음 나온 자리가 나오고,
                    -- 맞히지 못한 낱말까지 AND 로 이으면 맞는 자리가 없어 앞머리가 나온다.
                    THEN ts_headline('{TS_CONFIG}', {CHUNK_TEXT_SQL},
                           (SELECT string_agg(u.q, ' & ' ORDER BY u.i)::tsquery
                              FROM unnest(%(terms)s::text[]) WITH ORDINALITY AS u(q, i)
                             WHERE c.tsv @@ u.q::tsquery), %(opts)s)
                    -- 상한보다 한 글자 더 가져온다. 그래야 clip_excerpt 가 잘렸는지 알고
                    -- 말줄임표를 붙인다 — left(…, 800) 이면 절단과 짧은 청크가 같아 보인다.
                    ELSE left(c.content, %(n)s)
               END AS excerpt
        FROM kb_chunks c JOIN kb_documents d ON d.id = c.document_id
        WHERE c.id = ANY(%(ids)s)
        """,
        {
            "ids": ids,
            "hit": keyword_ids,
            "terms": _cover_params(terms)["terms"],
            "opts": HEADLINE_OPTS,
            "n": search.EXCERPT_MAX + 1,
        },
    ).fetchall()
    by_id = {r["id"]: r for r in rows}

    results: list[dict[str, Any]] = []
    for row in picked:
        # **팔 질의와 이 질의는 같은 스냅숏이 아니다.** `connect()` 가 격리 수준을 주지 않아
        # 서버 기본값(READ COMMITTED)이고, 그 사이 커밋된 동시 ingest 가 같은 문서를 다시
        # 색인하면 청크는 DELETE 후 INSERT 라 id 가 사라진다 (D32: 문서 하나가 트랜잭션 하나).
        #
        # 사라진 행은 **조용히 뺀다.** 대괄호로 읽으면 KeyError 가 D21 의 포괄 예외에 걸려
        # INTERNAL 500 이 되는데, 그것은 클라이언트 잘못도 서버 결함도 아니다.
        # 병합과 `score` 는 이 함수에 들어오기 전에 이미 정해졌으므로 남은 행의 순서도
        # 점수도 그대로다 (D33 §5) — 빼는 것이 순위를 바꾸지 않는다.
        extra = by_id.get(row["id"])
        if extra is None:
            continue
        results.append(
            {
                "path": row["path"],
                "heading_path": extra["heading_path"],
                "excerpt": search.clip_excerpt(extra["excerpt"]),
                "commit_sha": extra["commit_sha"],
                "status": extra["status"],
                "score": row["score"],
            }
        )
    return results


def _event_search_filters(body: dict[str, Any], project: str) -> tuple[str, dict[str, Any]]:
    """필터 안의 행만 낸다 (D34 §3). 연산자 없는 질의의 낱말 무게는 필터 밖 행까지 project 전체에서 센다 (D96 ③).

    **4단계의 `_event_filters` 와 이름이 겹치면 안 된다.** 파이썬은 나중 정의로 덮으므로
    `event_stats` 가 조용히 다른 함수를 부르게 된다 — 실제로 한 번 그렇게 났고,
    기존 4단계 검사가 잡았다. 이름을 나누는 것이 이 파일에서 지키는 방식이다.
    """
    where = ["project = %(project)s"]
    params: dict[str, Any] = {"project": project}
    for field in ("kind", "module"):
        value = _enum_filter(_filter_text(body, field), field, KINDS if field == "kind" else None)
        if value is not None:
            where.append(f"{field} = %({field})s")
            params[field] = value
    # [since, until) — since 는 포함, until 은 배제다 (D69).
    for field, op in (("since", ">="), ("until", "<")):
        raw = body.get(field)
        if raw is not None:
            params[field] = parse_timestamp(raw, field)
            where.append(f"occurred_at {op} %({field})s")
    # 순간이 하나도 없는 창은 거절한다. `[t, t)` 를 0건으로 원장에 남기지 않는다 (D69).
    if "since" in params and "until" in params and params["since"] >= params["until"]:
        raise ValidationFailed("since is not before until")
    return " AND ".join(where), params


def _event_query_reads_operators(cur: psycopg.Cursor, query: str) -> bool:
    """질의만 먼저 파싱하고, websearch 가 연산자를 읽었는지 돌려준다 (D76 · D96 ⑥).

    Postgres 가 해석하지 못하는 질의는 입력 오류다 (D76).

    `websearch_to_tsquery` 는 피연산자 없이 이어진 `-` 가 서른셋이면 `tsquery stack too small`(`XX000`)을 던진다
    (2026-12-10 실측, 16.15). 그 예외가 본 질의에서 나면 D21 이 `INTERNAL` 로 접는다 — D33 이 `to_tsquery` 를
    버린 까닭(오타가 서버 장애로 보인다)이 되살아난다. 이 문장은 사용자 표를 읽지 않으므로 여기서 난 **내부 오류**는
    질의의 것으로 본다. 그것만 접는다 — 끊긴 연결 같은 다른 오류와 본 질의의 오류는 그대로 올린다.
    질의와 무관한 서버 내부 오류가 이 문장에서 나도 같이 접힌다 — D76 이 닫지 않는 것이다.

    **판마다 부류가 다르다.** 같은 질의를 17 은 `tsquery is too complex`(`54000`, 프로그램 한도)로 던진다
    (2026-12-22 Windows 네이티브 실측, 17 — Supabase 의 새 프로젝트가 17 이다). 이 문장의 한도 초과도 질의의 것이다 (D91 ⑤).
    `ProgramLimitExceeded` 는 `54000` 하나다 — `54001` 등 형제 부류는 그 하위 클래스가 아니라 섞이지 않는다.
    """
    try:
        parsed = cur.execute(
            f"SELECT websearch_to_tsquery('{TS_CONFIG}', %(query)s)::text AS q", {"query": query}
        ).fetchone()["q"]
    except (psycopg.errors.InternalError_, psycopg.errors.ProgramLimitExceeded):
        raise ValidationFailed("query could not be parsed") from None
    return search.reads_operators(query, parsed)


def _event_cover(
    cur, fields: str, where: str, params: dict[str, Any], terms: list[search.Term], top_k: int
) -> list[dict[str, Any]]:
    """연산자 없는 이벤트 질의 (D96 ⑥). 순서는 덮은 무게 · 그대로 맞힌 무게 · `ts_rank` · `occurred_at DESC` · `id DESC` 다."""
    if not terms:
        return []
    source = (
        f"SELECT {fields}, tsv, ({where}) AS keep FROM kb_events"
        " WHERE project = %(project)s AND tsv @@ %(any)s::tsquery"
    )
    total = "SELECT count(*) FROM kb_events WHERE project = %(project)s"
    return cur.execute(
        "WITH " + _COVER_CTE.format(source=source, total=total) + f"""
        SELECT {fields},
               rank() OVER (ORDER BY covered DESC, exactly DESC, tr DESC, occurred_at DESC, id DESC) AS rk
        FROM hit
        ORDER BY rk
        LIMIT %(top_k)s
        """,
        {**params, **_cover_params(terms), "top_k": top_k},
    ).fetchall()


def search_events(dsn: str, body: dict[str, Any], *, client: str = "http") -> dict[str, Any]:
    """이벤트 검색 (D33 · D34). **v1 은 이벤트를 임베딩하지 않는다** — 키워드만이다.

    질의는 두 길이다 (D96 ⑥). `websearch_to_tsquery` 가 부정·OR 을 읽었거나 질의에 `"` 가 있으면
    D34 의 길 그대로이고, 아니면 문서와 같은 덮음 규칙이다.

    `client` 는 `search_docs` 와 같은 규칙이다 (D49).
    """
    started = time.perf_counter()
    if not isinstance(body, dict):
        raise ValidationFailed("body must be an object")
    reject_unknown(body, SEARCH_EVENTS_KEYS)  # D69
    project = normalize_project(body.get("project"))
    top_k = _top_k(body.get("top_k"))
    # search_events 에서 query 는 선택이다 — 필터만으로도 완결된 요청이 된다 (D33 §6).
    raw_query = body.get("query")
    if raw_query is not None and not isinstance(raw_query, str):
        raise ValidationFailed("query must be a string")
    query = require_text(raw_query or "", "query").strip() or None
    if query is not None:
        _bounded_query(query)
    where, params = _event_search_filters(body, project)

    fields = "id, title, summary, kind, result, module, occurred_at"
    with connect(dsn) as conn, conn.cursor() as cur:
        if query is None:
            rows = cur.execute(
                f"SELECT {fields}, NULL::float8 AS score FROM kb_events"
                f" WHERE {where} ORDER BY occurred_at DESC, id DESC LIMIT %(top_k)s",
                {**params, "top_k": top_k},
            ).fetchall()
        elif not _event_query_reads_operators(cur, query):
            # D96 ⑥. 연산자가 없으면 문서와 같은 덮음 규칙이다. 필터는 히트를 거르고 무게는 바꾸지 않는다.
            terms = _query_terms(cur, query)
            rows = _event_cover(cur, fields, where, params, terms, top_k)
        else:
            rows = cur.execute(
                f"""
                SELECT {fields},
                       rank() OVER (ORDER BY ts_rank(tsv, tq.q, 1) DESC,
                                    occurred_at DESC, id DESC) AS rk
                FROM kb_events, websearch_to_tsquery('{TS_CONFIG}', %(query)s) AS tq(q)
                WHERE {where} AND tsv @@ tq.q
                  -- 빈 tsvector 에도 참인 질의(부정만 있는 `-낱말`)는 0건이다 (D69).
                  -- 그런 질의는 코퍼스 거의 전체를 맞힌다 — D33 이 문서에서 websearch 를 버린 그 고장.
                  AND NOT (''::tsvector @@ tq.q)
                ORDER BY rk
                LIMIT %(top_k)s
                """,
                {**params, "query": query, "top_k": top_k},
            ).fetchall()
        heads = _heads(_event_links(cur, project)[1])

    results = []
    for row in rows:
        item = {k: row[k] for k in fields.split(", ")}
        item["occurred_at"] = item["occurred_at"].isoformat()
        # D58. `excerpt` 와 **같은 함수**를 쓴다 — 두 벌로 만들면 한쪽이 801자가 된다.
        # 원문은 `get_event` 가 그대로 준다 (D39).
        item["summary"] = search.clip_excerpt(item["summary"])
        item["superseded_by"] = heads.get(item["id"])  # D113 ③
        # 목록이 하나뿐이라 RRF 는 그 순위의 단조 재표기다 (D33 §7).
        item["score"] = (
            None if query is None else round(1.0 / (search.RRF_K + row["rk"]), search.SCORE_DIGITS)
        )
        results.append(item)

    data = {"results": results}
    # 여기가 `with` 뒤이면서 dict 가 생긴 뒤다. 이 함수는 `with` 가 닫힌 **뒤에** 행을 변환하므로
    # `with 뒤`만 지키면 아직 결과가 없다 — D50 이 두 조건을 함께 적은 이유다.
    _log_query(
        dsn,
        client=client,
        tool="search_events",
        project=project,
        query=query,
        params=params,
        results=results,
        # D49. 이벤트 히트는 경로가 아니라 id 다. 한 text[] 에 두 종류의 식별자를 섞지 않는다.
        with_paths=False,
        started=started,
    )
    return data


# --- 7단계 단건·제안 (D35–D41) ----------------------------------------------

# D39. 행이 가진 사실을 전부 주되 파생 컬럼(`tsv`)과 채우는 코드가 없는 벡터(`embedding`, D34 · D86)는 뺀다.
EVENT_FIELDS = (
    "id",
    "project",
    "module",
    "kind",
    "title",
    "summary",
    "root_cause",
    "resolution",
    "result",
    "severity",
    "occurred_at",
    "resolved_at",
    "source",
    "related_doc_path",
    "payload",
    "created_at",
    "created_by",
)
_EVENT_TIMESTAMPS = ("occurred_at", "resolved_at", "created_at")

# 없는 것과 남의 것은 같은 답이다 (D35). 무엇이 없는지도 구분해 알려 주지 않는다.
NOT_FOUND_EVENT = "event not found"
NOT_FOUND_FILE = "file not found"
NOT_FOUND_DOC = "document not found"

# D38. D32 의 문구를 쓰지 않는다 — 발신자가 둘이고 원인이 다르다.
BASE_HASH_MESSAGE = "document changed since base_hash"
# D40. 받아들이는 형식은 하나다. 접두사를 관대하게 벗기면 "무엇이 같은 해시인가" 규칙이 생긴다.
# **fullmatch 로 본다.** `$` 는 끝의 개행 **앞**에서도 맞으므로 `^…$` + match 는
# 뒤에 개행이 붙은 값을 통과시키고, 그 개행이 digest 에 남아 영원한 CONFLICT 가 된다 —
# 클라이언트 입력 문제가 VALIDATION 이 아니라 충돌로 보고되는 것이다 (Grok 지적).
_BASE_HASH = re.compile(r"sha256:[0-9a-f]{64}")


class NotFound(ContractFailure):
    """지목한 조회에 답이 없다 (D35). 집합 질의는 빈 결과이지 이 예외가 아니다."""


class BaseHashMismatch(ContractFailure):
    """`save_doc` 의 `base_hash` 가 현재 내용과 다르다. `CONFLICT` 의 둘째 발신자다 (D38)."""


def _require_path(raw: object) -> str:
    """**정규화하지 않는다** (D36). `kb_documents` 의 값과 바이트로 같아야 한다.

    빈 문자열·끝의 슬래시·겹친 슬래시·`./` 는 정규화 대상이 아니라 그냥 행이 없는 것이고 404 다.
    여기서 정규화하면 "무엇이 같은 경로인가" 라는 두 번째 규칙이 생기고,
    그 규칙이 곧 허용 목록을 느슨하게 만드는 손잡이가 된다.
    """
    if not isinstance(raw, str):
        raise ValidationFailed("path must be a string")
    # 담을 수 없는 문자만 예외다. **정규화가 아니라 물어볼 수 없는 질문을 거절하는 것이다.**
    # 실측: `path=docs/plan.md%00.txt` 가 500 을 냈다 (Grok 이 라이브에서 찾았다).
    # 이유 전문과 이 부류의 나머지 자리는 `require_text` 에 있다 — 여기서 되풀이하지 않는다.
    return require_text(raw, "path")


def _require_offset(raw: object) -> int:
    # 생략은 0 이다 (D36 가장자리 표). 기본값이 여기 하나뿐이어야 두 얼굴이 같은 값을 쓴다.
    if raw is None:
        return 0
    # bool 은 int 의 하위 타입이다. `offset=true` 를 0/1 로 받아들이지 않는다.
    if isinstance(raw, bool) or not isinstance(raw, int):
        raise ValidationFailed("offset must be an integer")
    if raw < 0:
        raise ValidationFailed("offset must not be negative")
    return raw


def _require_event_id(raw: object) -> int:
    """HTTP 얼굴에서는 경로 인자라 늘 정수지만, MCP 도구에서는 비울 수 있다 (D42).

    비운 채로 SQL 에 넣으면 `id = NULL` 이 되어 **없는 것과 같은 404** 가 나간다 —
    인자를 안 준 것과 남의 것을 물은 것이 같은 답이 되어 D35 가 지키려던 구분이 사라진다.
    """
    if isinstance(raw, bool) or not isinstance(raw, int):
        raise ValidationFailed("event_id must be an integer")
    return raw


def _require_base_hash(raw: object) -> str | None:
    """D40. `sha256:` + 소문자 16진 64자. 없으면 검사하지 않는다 (D38)."""
    if raw is None:
        return None
    if not isinstance(raw, str) or not _BASE_HASH.fullmatch(raw):
        raise ValidationFailed("base_hash must be sha256: followed by 64 lowercase hex digits")
    return raw.split(":", 1)[1]


def _indexed(dsn: str, project: str, path: str) -> str | None:
    """허용 목록은 `kb_documents` 다 (D36). 있으면 그 행의 커밋을 돌려준다 — 원문은 그 커밋에서 읽는다 (D88 ⑤).

    `repo = ''` 는 ingest 가 넣는 값이다 (D37). `repo` 를 두 번째 뿌리로 쓰면 Q20 이 되살아난다.

    ingest 가 실을 수 없는 경로는 행이 있어도 없는 것이다 (D103 ③) — 공유 DSN 을 든 누구나 행을 넣을 수 있고,
    `src/settings.py` 를 적은 행이 이 PC 의 그 파일을 열었다.
    """
    if not ingest_rules.is_document(path):
        return None
    with connect(dsn) as conn, conn.cursor() as cur:
        row = cur.execute(
            "SELECT commit_sha FROM kb_documents WHERE project = %s AND repo = '' AND path = %s",
            (project, path),
        ).fetchone()
    return row["commit_sha"] if row is not None else None


def get_event(dsn: str, event_id: int, project: object) -> dict[str, Any]:
    """D35·D39. `project` 는 필수이고, 행의 `project` 와 다르면 없는 것과 같은 답이다.

    경계 검사를 SQL 에 둔다. 행을 읽어 와서 파이썬에서 비교하면 그 사이에 "읽었지만 안 준다" 는
    상태가 생기고, 로그·예외 문구 한 줄이 남의 이벤트 존재를 흘린다.
    """
    project = normalize_project(project)
    event_id = _require_event_id(event_id)
    with connect(dsn) as conn, conn.cursor() as cur:
        row = cur.execute(
            f"SELECT {', '.join(EVENT_FIELDS)} FROM kb_events"
            " WHERE id = %(id)s AND project = %(project)s",
            {"id": event_id, "project": project},
        ).fetchone()
        repeats, supersedes, _ = _event_links(cur, project)
    if row is None:
        raise NotFound(NOT_FOUND_EVENT)

    event = dict(row)
    for field in _EVENT_TIMESTAMPS:
        value = event[field]
        event[field] = value.isoformat() if value is not None else None
    for field, links in zip(EVENT_LINKS, (repeats, supersedes)):  # D113 ③
        event[field] = links.get(event_id)
        if event[field] is not None:  # 연결로 읽지 않은 값은 적힌 그대로 `payload` 에 남는다
            del event["payload"][field]
    event["superseded_by"] = _heads(supersedes).get(event_id)
    return event


def _own(project: str, instance_project: str | None) -> bool:
    """인스턴스는 자기 라벨 하나만 연다 (D89 ⑤). 다른 저장소의 같은 커밋·경로에서 남의 바이트를 돌려주지 않는다."""
    return instance_project is not None and project == instance_project


def _blob(workspace: str, commit: str, path: str, what: str, missing: str) -> bytes | None:
    """행의 커밋에서 그 경로의 blob. 이 저장소에 커밋이 없거나 트리에 경로가 없으면 None — 구분은 로그에만 남긴다 (D88 ⑤).

    트리나 blob 을 갖지 않았으면(부분 클론) 부재가 아니라 `NOT_FOUND` 다 — `save_doc` 이 그것을
    부재로 읽으면 있는 문서를 새 파일로 제안한다. 문구는 그 표면의 것(`missing`)이다 — 다르면 "행은 있는데
    blob 이 없다" 가 응답에 드러난다 (5라운드 리뷰).
    """
    try:
        raw = gitsource.read_blob_at(workspace, commit, path)
    except gitsource.BlobUnavailable:
        log.warning("%s: 행의 커밋 %s 의 blob 을 이 저장소가 갖지 않았다: %s", what, ingest_rules.printable(commit[:12]), ingest_rules.printable(path))
        raise NotFound(missing) from None
    if raw is None:
        log.warning("%s: 행의 커밋 %s 에서 읽지 못했다: %s", what, ingest_rules.printable(commit[:12]) or "(없음)", ingest_rules.printable(path))
    return raw


def get_file(
    dsn: str, project: object, path: object, offset: object, workspace: str, instance_project: str | None
) -> dict[str, Any]:
    """D36·D37·D41·D88. 색인된 행만 열고, 원본은 **그 행의 커밋의 blob** 이며, 응답은 파일이 아니라 창이다.

    `text` 는 **원본 바이트를 그대로 푼 것이다.** 정규화하면 `offset` 세 개가 무엇의
    바이트인지 사라진다 — `save_doc` 이 정규화한 텍스트를 보는 것과 일부러 다르다 (D41).
    """
    project = normalize_project(project)
    path = _require_path(path)
    offset = _require_offset(offset)

    if not _own(project, instance_project):
        raise NotFound(NOT_FOUND_FILE)
    commit = _indexed(dsn, project, path)
    if commit is None:
        raise NotFound(NOT_FOUND_FILE)
    raw = _blob(workspace, commit, path, "get_file", NOT_FOUND_FILE)
    if raw is None:
        raise NotFound(NOT_FOUND_FILE)

    try:
        window = workspace_rules.window(raw, offset)
    except workspace_rules.OffsetInvalid as exc:
        raise ValidationFailed(str(exc)) from None
    return {"project": project, "path": path, **window}


def _unified_diff(path: str, current: str | None, proposed: str) -> str:
    """현재 파일과 제안 본문의 unified diff. 같으면 빈 문자열이다 (D38).

    파일이 없으면 `/dev/null` 에서의 추가다 (D41). **새 문서 제안이 아니다** — 행은 있어야 한다.

    **`git apply` 가 받는 꼴이다** (감사 F078). 줄은 LF 로만 끊고, 끝 개행이 없는 마지막 줄 뒤에는
    `\\ No newline at end of file` 를 붙인다 — 둘 다 없으면 git 이 `corrupt patch` 로 거절했다.
    머리의 경로는 git 이 쓰는 대로 쓴다 (`_diff_name`).

    **적용 대상은 D41 이 정규화한 텍스트다.** BOM 이나 CR 이 든 원본에는 들지 않을 수 있다 —
    해시와 diff 가 같은 텍스트를 보게 한 대가이고, 어느 경우인지는 D41 이 적는다.
    """
    lines = difflib.unified_diff(
        _lf_lines(current) if current is not None else [],
        _lf_lines(proposed),
        fromfile=_diff_name("a/", path) if current is not None else "/dev/null",
        tofile=_diff_name("b/", path),
    )
    return "".join(
        line if line.endswith("\n") else f"{line}\n\\ No newline at end of file\n"
        for line in lines
    )


# git 의 `quote.c` 가 글자 이름으로 쓰는 것. 나머지 제어문자는 8진 세 자리다.
_C_ESCAPES = {"\a": "a", "\b": "b", "\t": "t", "\n": "n", "\v": "v", "\f": "f", "\r": "r", '"': '"', "\\": "\\"}


def _diff_name(prefix: str, path: str) -> str:
    """diff 머리(`---`·`+++`)에 쓰는 경로. **`core.quotePath=false` 인 git 이 쓰는 꼴 그대로다** (2026-12-09 리뷰).

    `path` 는 정규화하지 않은 행의 값이라(D36) 리눅스에서는 탭·개행이 든 이름이 색인될 수 있다.
    그대로 쓰면 git 의 옛 diff 해석이 탭에서 이름을 끊는다 — `a/docs/x<탭>y.md` 가 **다른 파일 `docs/x`** 에
    적용됐다(실측, 종료 코드 0). 그래서 git 처럼 한다: ASCII 제어문자(C0·DEL)·`"`·역슬래시가 있으면
    C 인용, 공백이 있으면 이름 끝에 탭. 비ASCII(C1 포함)는 인용하지 않는다 — git 은 날것도 읽는다.
    """
    name = prefix + path
    if any(ch in _C_ESCAPES or ord(ch) < 0x20 or ord(ch) == 0x7F for ch in name):
        body = "".join(
            "\\" + _C_ESCAPES[ch] if ch in _C_ESCAPES
            else f"\\{ord(ch):03o}" if ord(ch) < 0x20 or ord(ch) == 0x7F
            else ch
            for ch in name
        )
        name = f'"{body}"'
    return f"{name}\t" if " " in path else name


def _lf_lines(text: str) -> list[str]:
    """LF 로만 끊은 줄, 끝 개행을 붙인 채로.

    `str.splitlines` 를 쓰지 않는다 — VT·FF·FS·GS·RS·NEL·U+2028·U+2029 에서도 끊어서,
    git 이 한 줄로 읽는 것을 여러 줄로 내보냈다. 그러면 diff 가 적용되지 않는다.
    """
    parts = text.split("\n")
    return [f"{part}\n" for part in parts[:-1]] + ([parts[-1]] if parts[-1] else [])


def save_doc(dsn: str, body: dict[str, Any], workspace: str, instance_project: str | None) -> dict[str, Any]:
    """D38·D40·D41. **Git 에 쓰지 않는다** — 응답이 전부다 (D3).

    `body` 는 문서 전체다. 부분 패치를 받지 않는다 — 서버가 조각을 붙이기 시작하면
    붙이는 규칙이 두 번째 계약이 되고, 그 규칙은 아무 문서에도 없다.
    """
    if not isinstance(body, dict):
        raise ValidationFailed("body must be an object")
    reject_unknown(body, SAVE_DOC_KEYS)  # D69
    project = normalize_project(body.get("project"))
    path = _require_path(body.get("path"))
    proposed_raw = body.get("body")
    if not isinstance(proposed_raw, str):
        raise ValidationFailed("body required: the whole document as a string")
    # 이 자리의 싱크는 SQL 이 아니라 아래의 `.encode("utf-8")` 이다 — 짝 없는 서로게이트가
    # 거기서 UnicodeEncodeError 를 내고 D21 이 INTERNAL 500 으로 접었다 (실측 2026-09-04).
    # NUL 은 저장되지 않으므로 여기서는 무해하지만, **부류를 자리마다 쪼개지 않는다.**
    require_text(proposed_raw, "body")
    base_hash = _require_base_hash(body.get("base_hash"))

    # 경로 판정은 get_file 과 같다 (D38 · D89 ⑤). 색인된 경로만, 이 인스턴스의 라벨만 고칠 수 있다.
    if not _own(project, instance_project):
        raise NotFound(NOT_FOUND_DOC)
    commit = _indexed(dsn, project, path)
    if commit is None:
        raise NotFound(NOT_FOUND_DOC)
    # 현재 내용은 행의 커밋의 blob 이다 — 커밋하지 않은 수정은 보지 않는다 (D88). 이 저장소에 그 커밋이 없으면
    # 행을 열 수 없다 (D88 ⑤). 커밋은 있는데 경로가 없으면 부재다 (D41).
    if not gitsource.has_commit(workspace, commit):
        log.warning("save_doc: 행의 커밋 %s 가 이 저장소에 없다: %s", ingest_rules.printable(commit[:12]) or "(없음)", ingest_rules.printable(path))
        raise NotFound(NOT_FOUND_DOC)
    raw = _blob(workspace, commit, path, "save_doc", NOT_FOUND_DOC)
    # D30 의 정규화를 거친다 (D41). 해시와 diff 가 같은 텍스트를 봐야 응답이 자기모순이 되지 않는다.
    current = ingest_rules.normalize(raw, path) if raw is not None else None
    if base_hash is not None:
        # 파일이 없으면 어떤 해시와도 다르다 — 사라진 것은 바뀐 것의 부분집합이다 (D41).
        digest = ingest_rules.content_hash(current) if current is not None else None
        if digest != base_hash:
            # 현재 해시를 응답에 싣지 않는다 (D38). error 봉투는 값을 나르는 자리가 아니다.
            raise BaseHashMismatch(BASE_HASH_MESSAGE)

    # body 도 같은 정규화를 거친다 (D41). 한쪽만 정규화하면 자기모순이 방향만 바꿔 돌아온다.
    proposed = ingest_rules.normalize(proposed_raw.encode("utf-8"), path)
    return {
        "proposal": {
            "project": project,
            "path": path,
            "exists": current is not None,
            "diff": _unified_diff(path, current, proposed),
            "body": proposed,
        }
    }


# D89 ⑤ · D90 ③. 고정 문구다 — 정본 사본은 docs/service-and-mcp.md 의 VALIDATION 행이다.
LABEL_MISMATCH_MESSAGE = "project is not this instance's label (D89)"
NO_LABEL_MESSAGE = "this instance has no valid label (D90): set a valid SILLOK_PROJECT"
FORCE_MESSAGE = "force must be a boolean (D89)"


def instance_label(configured: str, root: str) -> str | None:
    """인스턴스의 라벨 (D90 ③). `SILLOK_PROJECT`, 없으면 `origin` 이름을 소문자로 접은 것,
    `origin` 이 없으면 최상위 디렉터리 이름을 접은 것. D25·D75 를 지나지 못하면 None — 라벨이 없는 인스턴스다.

    직접 준 값도 `normalize_project` 가 접는다 (D108).
    """
    raw = configured or gitsource.origin_label(root) or Path(gitsource.toplevel(root) or root).resolve().name.lower()
    try:
        return normalize_project(raw)
    except ValidationFailed:
        return None


FORCE_MESSAGE = "force must be a boolean (D89)"


def require_force(raw: object) -> bool:
    """ingest 의 `force` (D89 ④). `null` 은 없는 것이고, 불리언이 아닌 값은 `VALIDATION` 이다 — `1`·`"true"` 를 접지 않는다."""
    if raw is None:
        return False
    if not isinstance(raw, bool):
        raise ValidationFailed(FORCE_MESSAGE)
    return raw


def require_label(project: object, label: str | None) -> str:
    """ingest 의 `project` 는 이 인스턴스의 라벨이어야 한다 (D89 ⑤). 두 얼굴(CLI·HTTP)이 같이 부른다 (D20).

    다른 라벨로 색인해 두면 그 행은 이 인스턴스가 열지 못하고, 그 라벨의 진짜 저장소는 `other-origin` 이나 `unknown-base` 로 막힌다.
    """
    project = normalize_project(project)  # 형식이 라벨보다 먼저다 (D89 ④)
    if label is None:
        raise ValidationFailed(NO_LABEL_MESSAGE)
    if project != label:
        raise ValidationFailed(LABEL_MISMATCH_MESSAGE)
    return project


def resolve_workspace(requested: object, configured: str) -> str:
    """D37. ingest 는 `SILLOK_WORKSPACE` 와 다른 나무를 색인하지 않는다.

    저쪽 나무를 색인해 두면 `get_file` 은 **이 나무**를 저쪽의 `path` 로 연다 —
    같은 경로에 다른 내용이 있으면 조용히 남의 파일을 돌려준다.

    같은지는 **정규화한 절대 경로**로 본다. `.` 과 `/workspace` 가 같은 곳을 가리켜도
    문자열은 다르다. 기본값(`.`)이면 프로세스의 작업 디렉터리를 기준으로 푼다.
    거절 문구에 설정값을 싣지 않는다 — 요청자가 이미 아는 값만 돌려준다.
    """
    if requested is None or requested == "":
        return workspace_root(configured)
    if not isinstance(requested, str):
        raise ValidationFailed("workspace must be a string")
    # `_real` 은 `Path(...).resolve()` 다. NUL·서로게이트가 들어오면 거기서 ValueError 가 나고
    # `api.classify` 에 분기가 없어 INTERNAL 500 이 된다 — 비교보다 **먼저** 거른다.
    require_text(requested, "workspace")
    # D78. 푸는 것(`_real`)보다 먼저다 — Windows 에서 `Path.resolve()` 는 UNC 를 푸는 동안 그 서버에 접속한다.
    if _unc_or_device(requested):
        raise ValidationFailed(UNC_WORKSPACE_MESSAGE)
    # 설정 쪽을 **먼저**, 접지 않고 푼다 — 그쪽 실패는 클라이언트가 고칠 수 없는 서버 결함이다.
    # 요청 쪽 실패를 먼저 보면 설정 쪽이 깨진 서버도 D37 거절로 보고됐다 (2026-12-18 #144 Grok 리뷰).
    # 비교는 git 최상위로 올린 뒤에 한다 (D88 ⑦) — 같은 저장소의 하위 디렉터리는 같은 나무다.
    configured = workspace_root(configured)
    configured_real = _real(configured)
    try:
        # 풀 수 없는 요청 경로는 설정된 나무일 수 없다 — D37 의 거절이다 (2026-12-18 실측, 둘 다 INTERNAL 500 이었다):
        # Windows 호스트의 4만 자 경로는 `ValueError`(path too long), 순환 링크는 `RuntimeError`(Symlink loop) —
        # 관리자 권한 없이 만드는 junction 으로 재현했다. `RecursionError` 는 `RuntimeError` 의 하위라 함께 접힌다.
        requested_real = _real(workspace_root(requested))
    except (ValueError, OSError, RuntimeError):
        requested_real = None
    if requested_real != configured_real:
        # 받은 경로는 시각 값과 같은 규칙으로만 싣는다 — 천장 없이 되읊으면 본문 상한까지가 응답이 된다
        # (2026-12-18 #137 리뷰 실측: 32,000자 경로에 32,079자 문구).
        raise ValidationFailed(
            f"workspace must be the configured SILLOK_WORKSPACE (D37): {requested!r} is a different tree"
            if _nameable(requested)
            else "workspace must be the configured SILLOK_WORKSPACE (D37): a different tree"
        )
    return configured


UNC_WORKSPACE_MESSAGE = "workspace must not be a UNC or device path (D78)"


def workspace_root(path: str) -> str:
    """뿌리는 workspace 를 git 최상위로 올린 것이다 (D88 ⑦). 저장소가 아니면 그대로 둔다 — ingest 가 그 사유로 `failed` 다 (D88 ⑥).

    UNC·장치 경로는 git 을 부르지 않는다 (D78) — 거절은 `resolve_workspace` 가 먼저 한다.
    """
    return repo_root(path) or path


def repo_root(path: str) -> str | None:
    """workspace 를 품은 저장소의 뿌리. 저장소가 아니거나 git 이 없으면 None — 자동 색인이 꺼진다 (D90 ②).

    UNC·장치 경로는 git 을 부르지 않는다 (D78) — 그 서버에 접속한다.
    """
    if _unc_or_device(path):
        return None
    return gitsource.toplevel(path)


def closed_reason(path: str) -> str:
    """`repo_root` 가 None 인 까닭. 이 PC 의 stderr 에만 찍으므로 git 의 줄도 싣는다 (D103 ②). UNC·장치 경로는 여기서도 git 을 부르지 않는다 (D78)."""
    if _unc_or_device(path):
        return UNC_WORKSPACE_MESSAGE
    try:
        closed = gitsource.closed_reason(path, auto=True)
        return f"{closed[0]} ({closed[1]})" if closed else "작업 트리가 없는 저장소다"
    except gitsource.GitFailed as exc:
        return str(exc)
    except OSError as exc:
        return type(exc).__name__


def _unc_or_device(path: str) -> bool:
    """D78. 구분자 둘로 시작하거나(`\\\\서버`·`//서버`·섞어 쓴 것·`\\\\?\\`·`\\\\.\\`) NT 접두사 `\\??\\` 로 시작한다.

    **`ntpath.normpath` 로 접은 글자를 본다** — Windows 의 `Path.resolve()` 가 먼저 하는 접기와 같은 함수다(`.`·`..`·`/`).
    `\\.\\??\\UNC\\…` 는 앞 네 글자가 달라도 접으면 `\\??\\UNC\\…` 이고, CPython 3.12 는 그것을 푸는 동안 그 서버에
    접속했다(2026-12-10 리뷰 실측). 접기는 글자만 다룬다 — 파일시스템에 닿지 않는다.
    플랫폼을 가르지 않는다. 컨테이너(Linux)의 나무는 `/workspace` 라 걸리지 않는다.
    """
    head = ntpath.normpath(path)[:4]
    return head.startswith("\\\\") or head == "\\??\\"


def _real(path: str) -> str:
    # normcase 까지 간다. Windows 에서 대소문자만 다른 두 문자열이 같은 디렉터리다.
    return os.path.normcase(str(Path(path).resolve()))
