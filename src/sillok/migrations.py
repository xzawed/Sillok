"""D17 마이그레이션 러너.

**이 모듈은 Service 쪽에 있고 CLI 쪽에 있지 않다.** D19 가 금지하는 것은
CLI 가 자기 SQL 계층을 갖는 것이다. 러너는 하나이고 진입점이 셋이다 —
`sillok migrate`, `sillok serve` 기동 시 bind 전, `sillok mcp`(stdio) 기동 시.

DDL 정본은 docs/data-model.md 다. 여기서 SQL 을 만들지 않고 migrations/*.sql 을 읽어 실행한다.

**역할이 둘일 수 있다 (D80).** `apply` 는 소유자의 DSN 으로 돈다 — `SILLOK_MIGRATION_DATABASE_URL`, 비면 `DATABASE_URL`.
그 변수가 있으면 `grant_service` 가 `DATABASE_URL` 의 역할을 `007` 의 권한 묶음에 넣고, 그 역할이
원장을 고칠 수 없는지 커밋 전에 잰 뒤에야 기동이 이어진다. 역할 이름과 암호는 DSN 에서 오므로 이 SQL 만은 여기서 만든다.

버전 추적 테이블은 두지 않는다. D17 이 멱등(IF NOT EXISTS)을 재기동 안전의
수단으로 정했기 때문이다. 되돌릴 수 없는 변경이 필요해지면 그때 결정하고 ADR 에 기록한다.

**남의 권한을 걷는다 (D94).** 파일마다 그 트랜잭션 안에서 `public` 의 `kb_` 표·시퀀스에 표의 주인과 `sillok_service`
밖의 권한이 있으면 걷는다 — Supabase 는 새 표에 기본 권한으로 `anon` 등에게 전부를 준다. 걷고도 남으면 멈춘다.
**연결 (D93 · D95).** Supabase 호스트는 동봉한 루트로 `verify-full` 이고(`tls_params`), 풀러의 트랜잭션 모드에는 붙지 않는다.

**그 방식의 천장:** `IF NOT EXISTS` 는 같은 이름의 객체가 *다른 모양*으로 이미 있으면
고치지 않고 그냥 넘어간다. 예를 들어 `kb_chunks_tsv` 가 btree 로 이미 있으면 GIN 으로
바꿔 주지 않는다. 이 러너는 그때도 성공을 보고한다. 컬럼·인덱스 정의를 바꾸는 변경이
필요해지면 멱등만으로는 부족하므로 먼저 결정하고 ADR 에 기록한다. 추측으로 고치지 않는다.
"""

from __future__ import annotations

import logging
import os
import re
import time
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import unquote

import psycopg
import psycopg.conninfo
from psycopg import sql

from . import config

log = logging.getLogger(__name__)

# migrations/ 는 저장소 루트에 있다. src/sillok/migrations.py 기준 두 단계 위.
DEFAULT_MIGRATIONS_DIR = Path(__file__).resolve().parents[2] / "migrations"

# 붙을 수 없을 때 무한히 기다리지 않는다.
# D17 이 마이그레이션을 serve 기동 시 bind 전에 돌리므로, 타임아웃이 없으면
# DB 가 없을 때 서비스가 아무 메시지 없이 멈춘 것처럼 보인다 (실측으로 확인).
CONNECT_TIMEOUT_SECONDS = 10
# D104 ②. 시작 확인의 왕복 하나를 기다리는 최대 시간(초). 요청의 것(`service.REQUEST_LIMIT`)과 같은 까닭이다 (D100).
CHECK_LIMIT = 30.0

# D81. 마이그레이션 문장이 표 락을 기다리는 시한. 강한 락을 기다리는 DDL 뒤에는 그 표의 다른 질의가 전부 줄을 선다 —
# 열린 읽기 트랜잭션 하나 뒤에서 재기동 러너가 무관한 `search_events` 를 19.9초 세웠다(2026-12-18 감사 실측).
# 이미 적용된 DB 에서는 파일마다 카탈로그를 보고 건너뛰어 락을 잡지 않는다 — 이 시한은 **처음 적용**이 붐비는 DB 를
# 만났을 때 오래 세우지 않고 파일 이름과 함께 멈추게 한다. 러너끼리 줄 서는 advisory 락(D80)에는 걸지 않는다.
LOCK_TIMEOUT_MS = 3000

# 001_extensions.sql 처럼 숫자로 시작하는 것만 마이그레이션으로 본다.
# `fullmatch` 로 쓴다 — `$` 는 끝의 개행 하나 앞에서도 맞아 `002_b.sql<LF>` 를 받았다 (2026-12-09 리뷰).
# 숫자는 ASCII 만이다 — `\d` 는 `００３_x.sql` 을 받고 `int` 가 3 으로 읽었다 (2026-12-09 리뷰).
_NAME = re.compile(r"([0-9]+)_[A-Za-z0-9_.-]+\.sql")

# libpq 는 URI 말고도 "host=... password=..." 키워드 문자열과 ?password= 질의를 받는다.
# D16 의 정식 DSN 만 가리면 나머지 형태에서 암호가 오류 메시지로 샌다. `sslpassword` 도 비밀이다.
# 인용은 libpq 의 작은따옴표 규칙이다 — 닫히지 않았으면 끝까지 가린다. 큰따옴표는 libpq 의 인용이 아니다 —
# 닫히고 뒤가 공백·끝일 때만 한 덩어리로 보고, 아니면(`"ab"SeCrEt`) 인용 없는 값으로 통째로 가린다.
# 인용 없는 값의 `\ ` 는 libpq 가 공백으로 읽는다 (2026-09-27 감사 F061 · 리뷰 실측).
_KEYWORD_PASSWORD = re.compile(
    r"""(?i)((?<![?&])\b(?:ssl)?password\s*=\s*)"""
    r"""(?:'(?:[^'\\]|\\.)*(?:'|$)|"(?:[^"\\]|\\.)*"(?=\s|$)|(?:\\.|\S)+)"""
)
# 질의의 키는 퍼센트 인코딩될 수 있다(`%70assword`). 값은 `&`·공백까지다 — libpq 는 `#` 를 조각으로 보지 않는다.
_QUERY_PARAM = re.compile(r"([?&])([^=&\s]*)=([^&\s]*)")
_SECRET_KEYS = frozenset({"password", "sslpassword"})
# URI 의 시작은 아무 scheme 이나 본다 — `postgresql+psycopg://` 도 DSN 모양이다.
# 암호 안의 `sec://`·`postgres://` 는 경계가 되지 않는다: 한 URI 는 공백까지 한 덩어리이고 이미 삼킨 자리는 건너뛴다.
_URI_START = re.compile(r"(?i)\b[a-z][a-z0-9+.-]*://")
# 드라이버 문구에서 지울 조각의 최소 길이. 더 짧은 조각을 문구 전체에서 지우면 낱말이 망가진다.
_PIECE_MIN = 3


# `007` 이 만드는 권한 묶음 (D80). 이름은 그 파일과 docs/data-model.md 의 것과 같아야 한다.
SERVICE_ROLE = "sillok_service"
# Service 의 역할이 이 두 표에 가지면 안 되는 권한 (D51·D59·D80) — 표 권한 중 읽기와 더하기 말고 전부다(PG16).
APPEND_ONLY = ("kb_events", "kb_query_logs")
LEDGER_WRITES = ("UPDATE", "DELETE", "TRUNCATE", "TRIGGER", "REFERENCES")
# 러너 둘이 동시에 뜨면 같은 카탈로그 행(GRANT 의 ACL·역할)을 함께 고치다 `tuple concurrently updated` 로 죽었다
# (2026-12-10 리뷰 실측 — 4 프로세스 × 25 회에 16 번). 적용과 넣기를 주인의 연결에서 세션 advisory 락 하나로 줄 세운다.
# 키 하나(bigint)의 공간은 ingest 의 키 둘(int4 둘, D32)의 공간과 겹치지 않는다. 값은 "SILLOK" 의 ASCII 다.
MIGRATION_LOCK_KEY = 0x53494C4C4F4B

# D95. Supabase 의 서버 인증서는 Supabase 자체 루트로 서명돼 있다 — 시스템 루트로는 검증이 실패했다(2026-12-21 실측).
# Supabase 가 배포하는 `prod-ca-2021.crt` 를 그대로 둔다. 지문은 `tests/test_supabase.py` 가 고정한다.
SUPABASE_ROOT_CA = Path(__file__).resolve().parent / "certs" / "supabase-root-2021.crt"
_SUPABASE_HOSTS = (".supabase.com", ".supabase.co")
# D93. Supavisor 의 사용자 이름은 `<역할>.<프로젝트 ref>` 다. 이 호스트일 때만 뗀다.
_SUPABASE_POOLER = ".pooler.supabase.com"


def tls_params(dsn: str, env: Mapping[str, str] | None = None) -> dict[str, str]:
    """D95. 호스트가 모두 Supabase 이고 TLS 를 정한 곳(DSN 의 `sslmode`·`sslrootcert`, 환경의 `PGSSLMODE`·`PGSSLROOTCERT`)이
    하나도 없으면 동봉한 루트로 끝까지 검증하는 연결 인자를 돌려준다. 아니면 빈 dict — 정한 것이 이긴다.

    psycopg 는 키워드 인자가 DSN 의 같은 키를 덮으므로 DSN 에 그 키가 있으면 아무것도 더하지 않는다.
    """
    if config.libpq_tls_set(env):
        return {}
    try:
        params = psycopg.conninfo.conninfo_to_dict(dsn)
    except psycopg.ProgrammingError:
        return {}  # 읽지 못하는 DSN 은 붙는 쪽이 고정 문구로 거절한다
    if "sslmode" in params or "sslrootcert" in params:
        return {}
    hosts = _hosts(params)
    if not all(h.endswith(_SUPABASE_HOSTS) for h in hosts):
        return {}  # 빈 호스트("")도 여기서 걸린다
    return {"sslmode": "verify-full", "sslrootcert": root_ca_path()}


_IS_WINDOWS = os.name == "nt"


def _short_path(path: str) -> str | None:
    """Windows 의 8.3 짧은 경로. 실패하면 None. 한국어 Windows(OEM 949)에서 한글 이름은 그 자체로 8.3 에 맞아 짧은 이름이
    따로 생기지 않거나 한글이 남는다(2026-12-22 실측, PR #167 4차 리뷰) — 그때는 ASCII 가 아니라 거절로 간다.
    이 단계가 돕는 것은 OEM 에 없는 글자(라틴 악센트 등)의 이름이다."""
    import ctypes  # Windows 에서만 부른다

    buf = ctypes.create_unicode_buffer(32768)
    n = ctypes.windll.kernel32.GetShortPathNameW(path, buf, len(buf))  # type: ignore[attr-defined]
    return buf.value if 0 < n < len(buf) else None


def root_ca_path(*, windows: bool | None = None) -> str:
    """D95 ④. libpq 에 넘길 동봉 루트의 경로. Windows 의 libpq 는 ASCII 밖 경로의 파일을 열지 못한다(2026-12-22 실측 —
    psycopg 는 UTF-8 로 넘기고 libpq 는 ANSI 로 연다. 한글 폴더의 같은 파일로 'root certificate file does not exist').
    그때는 8.3 짧은 경로가 ASCII 이면 그것을 준다 — 복사가 없고 그 파일의 ACL 그대로다. 아니면 붙지 않고 할 일을 알린다.
    사본을 공유 폴더(`ProgramData`)에 두던 판은 다른 로컬 사용자가 그 폴더를 먼저 차지하거나 파일을 바꿔치울 수 있었고
    처음 복사가 동시 호출에 깨졌다(PR #167 2차 리뷰). 안내도 남이 쓸 수 있는 곳(`C:\\` 바로 아래는 모든 로그인 사용자에게
    수정이 상속된다)을 예로 들지 않는다(3차 리뷰)."""
    own = str(SUPABASE_ROOT_CA)
    try:
        SUPABASE_ROOT_CA.open("rb").close()
    except OSError as exc:  # libpq 에 맡기면 같은 고장이 닿지 못한 DB 로 보인다 (D104 ①)
        raise psycopg.OperationalError(
            f"동봉한 Supabase 루트 인증서를 열 수 없다({type(exc).__name__}) — 플러그인을 다시 깐다: {own} (D95)"
        ) from None
    if own.isascii() or not (_IS_WINDOWS if windows is None else windows):
        return own
    short = _short_path(own)
    if short and short.isascii():
        return short
    raise psycopg.OperationalError(
        "동봉한 Supabase 루트 인증서의 경로에 ASCII 밖 글자가 있어 Windows 의 libpq 가 열지 못한다 — "
        "새 ASCII 경로의 폴더를 만들어 본인만 쓰게 잠근 뒤(남이 쓸 수 있는 폴더면 그 파일을 바꿔 검증을 속인다 — cmd 에서 "
        "icacls <폴더> /inheritance:r /grant:r %USERNAME%:(OI)(CI)F, PowerShell 에서는 괄호를 식으로 읽으니 "
        '마지막 인자를 "${env:USERNAME}:(OI)(CI)F" 로) '
        f"{own} 을 그 폴더에 복사하고 환경변수 PGSSLROOTCERT 에 그 파일을, PGSSLMODE 에 verify-full 을 둔다 (D95 ④)"
    )


def _hosts(params: Mapping[str, object]) -> list[str]:
    """DSN 의 호스트들 — 소문자, 끝의 `.`(FQDN 꼴) 없이. 끝에 점을 붙여 Supabase 판정을 비켜 가지 못하게 한다 (PR #167 리뷰)."""
    return [h.strip().lower().rstrip(".") for h in str(params.get("host") or "").split(",")]


_PORT = re.compile(r"\s*([+-]?[0-9]+)\s*")


def _port_number(raw: str) -> int | None:
    """libpq(`parse_int_param` — strtol 에 앞뒤 공백만 허용)처럼 읽는다 — `+6543` · `06543` · ` 6543` 은 6543 이고,
    `6_543` 처럼 Python 의 `int` 만 받는 꼴은 읽지 않는다. 읽지 못하면 None (PR #167 2·3차 리뷰)."""
    m = _PORT.fullmatch(raw)
    return int(m.group(1)) if m else None


def transaction_pooler(dsn: str) -> str | None:
    """D93 ④. Supabase 호스트의 트랜잭션 모드 포트(`6543` — Supavisor 와 전용 풀러)이면 거절 문구, 아니면 None.

    그 모드는 트랜잭션마다 다른 백엔드를 준다 — 한 연결이 잡은 세션 advisory 락을 그 연결이 풀지 못해 락이 남았다
    (2026-12-22 실측). 러너의 줄(D80)과 ingest 의 락(D32)·순서 가드(D89)와 세션의 `SET`(D80·D81)이 다 세션에 기댄다.
    호스트와 포트는 libpq 처럼 짝짓는다 — 포트가 하나면 모든 호스트의 것이고, 없으면 5432 다. 포트는 수로 비교한다(`06543`).
    문구에 호스트를 싣지 않는다 — 암호에 `@` 가 날것으로 들면 libpq 는 그 뒤를 호스트로 읽는다 (PR #167 리뷰).
    """
    try:
        params = psycopg.conninfo.conninfo_to_dict(dsn)
    except psycopg.ProgrammingError:
        return None
    hosts = _hosts(params)
    ports = [p.strip() or "5432" for p in str(params.get("port") or "").split(",")]
    if len(ports) == 1:
        ports = ports * len(hosts)
    for host, port in zip(hosts, ports):
        if host.endswith(_SUPABASE_HOSTS) and _port_number(port) == 6543:
            return (
                "Supabase 의 트랜잭션 모드 포트(6543)로는 붙지 않는다 — 세션 advisory 락과 SET 이 "
                "백엔드 사이에서 갈라진다. 같은 호스트의 세션 모드 포트 5432 를 쓴다 (D93)"
            )
    return None


def service_role_name(params: Mapping[str, object]) -> str:
    """D93. Service 의 DSN 이 붙을 역할 이름. 호스트가 Supabase 풀러 하나이면 사용자의 마지막 `.` 앞, 아니면 사용자 그대로다."""
    user = str(params.get("user") or "")
    hosts = _hosts(params)
    if len(hosts) == 1 and hosts[0].endswith(_SUPABASE_POOLER) and "." in user:
        return user.rsplit(".", 1)[0]
    return user


class ConnectionFailed(RuntimeError):
    """DB 에 붙지 못했다. 메시지에는 암호가 없다.

    CLI 가 psycopg 를 몰라도 되도록 러너가 드라이버 예외를 여기서 감싼다 (D19).
    """


class Unreachable(ConnectionFailed):
    """서버가 답하지 않거나 붙기를 거절했거나, 붙은 연결이 끊겼다 — 나중에 될 수 있다. `sillok mcp` 는 이때만 도구를 열어 둔다 (D104).
    형식을 읽을 수 없는 DSN 과 트랜잭션 모드 포트는 여기 들지 않는다 — 기다려도 되지 않는다. 형식은 맞는데 값이 틀린 것(포트 `abc` ·
    모르는 `sslmode` · 암호)은 든다 — 드라이버가 붙다 난 실패와 가르는 값을 주지 않는다."""


class _TimedOut(psycopg.OperationalError):
    """왕복 하나가 시한을 넘겼다. 이 예외가 나면 연결은 이미 닫혀 있다."""


def _within(gen: Any, limit: float) -> Any:
    """드라이버의 기다림을 시한 안에 둔다. psycopg 는 기다리는 동안 0.1초마다 이 제너레이터로 돌아온다(3.3.4 의 C · 파이썬 구현 실측)."""
    deadline = time.monotonic() + limit
    try:
        ready = next(gen)
        while True:
            got = yield ready
            if time.monotonic() > deadline:
                raise _TimedOut(f"no answer from the database within {limit:g}s")
            ready = gen.send(got)
    except StopIteration as done:
        return done.value


def _is_lost(exc: psycopg.Error, closed: bool) -> bool:
    """연결이 끊긴 오류인가. 서버가 끊을 때의 말(`57P0x` · `08xxx` · `25P03`)은 소켓이 닫히기 전에 온다 — 닫힘만 보면 놓친다."""
    state = exc.sqlstate or ""
    return closed or state.startswith(("08", "57P0")) or state == "25P03"


class _Timed(psycopg.Connection):
    """왕복마다 시한이 있고 끊겼는지를 적어 두는 연결 (D104 ②). 도구 호출 안에서 도는 확인이 멈춘 망을 끝없이 기다리면
    그 뒤의 모든 도구가 줄을 선다. 적용(`apply`)은 쓰지 않는다 — 락을 오래 기다리는 것이 정상이다."""

    lost = False

    def wait(self, gen: Any, *args: Any, **kwargs: Any) -> Any:
        try:
            return super().wait(_within(gen, CHECK_LIMIT), *args, **kwargs)
        except _TimedOut:
            self.lost = True
            self.close()
            raise
        except psycopg.Error as exc:
            self.lost = self.lost or _is_lost(exc, self.closed)
            raise


def _failed(text: str, conn: _Timed | None) -> ConnectionFailed:
    """붙은 뒤의 실패. 연결이 끊긴 것만 `Unreachable` 이다."""
    return (Unreachable if conn is not None and conn.lost else ConnectionFailed)(text)


def redact_dsn(dsn: str) -> str:
    """오류 메시지에 암호를 흘리지 않는다. DSN 이 아니라 산문을 받아도 된다 — `service._clip` 이 그렇게 쓴다.

    URI 를 먼저 가리고 질의·키워드를 가린다 — 반대로 하면 질의 규칙이 암호 뒤의 `@` 를 삼켜 URI 규칙이
    userinfo 를 찾지 못했다(암호 안에 `?password=` 가 든 URI, 리뷰 실측).
    가리는 쪽으로 틀리는 것은 받아들인다 — `?user=a@b` 처럼 뒤에 `@` 가 더 있으면 host 까지 가려진다.
    """
    text = _mask_userinfo(dsn)
    text = _QUERY_PARAM.sub(_mask_query, text)
    return _KEYWORD_PASSWORD.sub(r"\1***", text)


def _mask_query(m: re.Match[str]) -> str:
    if unquote(m.group(2)).lower() in _SECRET_KEYS:
        return f"{m.group(1)}{m.group(2)}=***"
    return m.group(0)


def _userinfo_spans(text: str):
    """`(시작, 끝, userinfo)` — URI 마다 공백 전까지의 **마지막 `@`** 앞이 userinfo 다.

    libpq 는 첫 `@` 에서 끊지만 가리기는 넓게 한다 — 첫 '/' 나 첫 '@' 로 끊으면 암호에 날것으로 든
    '/'·'@' 뒤가 그대로 나갔다 (2026-09-27 감사 F061).
    """
    consumed = 0
    for m in _URI_START.finditer(text):
        if m.start() < consumed:
            continue
        end = m.end()
        while end < len(text) and not text[end].isspace():
            end += 1
        consumed = end
        userinfo, at, _ = text[m.end() : end].rpartition("@")
        if at:
            yield m.end(), m.end() + len(userinfo), userinfo


def _mask_userinfo(text: str) -> str:
    out, pos = [], 0
    for start, stop, userinfo in _userinfo_spans(text):
        user, has_password, _ = userinfo.partition(":")
        out.append(text[pos:start])
        out.append(f"{user}{':***' if has_password else ''}")
        pos = stop
    out.append(text[pos:])
    return "".join(out)


def _password_pieces(dsn: str) -> list[str]:
    """DSN 에서 암호로 읽힐 수 있는 조각들 — 긴 것부터.

    libpq 는 userinfo 를 **첫 `@`** 에서 끊고 나머지를 host 로 읽는다. 그래서 `P@SeCrEt` 의 `SeCrEt` 이
    `failed to resolve host 'SeCrEt@db'` 로 드라이버 문구에 나온다 (2026-09-27 리뷰 실측). 문구는 DSN 모양이 아니라
    redact_dsn 이 못 찾으므로 조각을 직접 지운다. 사용자 이름과 같은 조각은 지우지 않는다 — D16 의 기본값처럼
    공개된 값이 모든 낱말을 지우게 된다.
    """
    pieces: set[str] = set()
    users: set[str] = set()
    for _, _, userinfo in _userinfo_spans(dsn):
        user, has_password, password = userinfo.partition(":")
        users.add(user)
        if has_password:
            pieces.add(password)
            for sep in "@/:":
                pieces.update(password.split(sep))
    for m in _KEYWORD_PASSWORD.finditer(dsn):
        pieces.add(m.group(0)[len(m.group(1)) :].strip("'\""))
    for m in _QUERY_PARAM.finditer(dsn):
        if unquote(m.group(2)).lower() in _SECRET_KEYS:
            pieces.add(unquote(m.group(3)))
    try:
        params = psycopg.conninfo.conninfo_to_dict(dsn)
    except Exception:  # noqa: BLE001 - 읽지 못하는 DSN 이면 위의 조각으로 충분하다
        params = {}
    users.add(str(params.get("user") or ""))
    for key in _SECRET_KEYS:
        if params.get(key):
            pieces.add(str(params[key]))
    return sorted((p for p in pieces if len(p) >= _PIECE_MIN and p not in users), key=len, reverse=True)


def scrub_driver_text(text: str, dsn: str) -> str:
    """드라이버 문구에서 이 DSN 의 암호 조각과 DSN 모양의 비밀을 지운다. 문구는 서버 로그·stderr 로 간다 (D21)."""
    for piece in _password_pieces(dsn):
        text = text.replace(piece, "***")
    return redact_dsn(text)


class RoleRefused(RuntimeError):
    """D80. `DATABASE_URL` 의 역할을 Service 의 역할로 쓰지 않는다. 메시지에는 암호가 없다."""


class MigrationFailed(RuntimeError):
    """마이그레이션 파일 하나가 실패했다 — 그 파일은 롤백됐다. 메시지는 파일 이름과 가린 드라이버 문구다."""


@dataclass(frozen=True)
class Migration:
    version: int
    path: Path

    @property
    def name(self) -> str:
        return self.path.name


def discover(directory: Path | None = None) -> list[Migration]:
    """버전 오름차순으로 마이그레이션을 찾는다.

    파일명이 규약에 안 맞으면 조용히 건너뛰지 않고 실패한다 — 조용한 누락은
    "적용됐다" 는 잘못된 확신을 만든다. **접미사도 규약이다** — `.SQL`·`.psql` 을 먼저 걸러
    건너뛰던 때는 그 파일이 규약 검사에 닿지도 않았다 (감사 F064).
    이름으로 빼는 것은 둘뿐이다: 디렉터리와 점으로 시작하는 숨은 파일(`.DS_Store`·`._x` 같은 부산물).
    **윈도의 부산물(`desktop.ini`·`Thumbs.db`)은 점으로 시작하지 않아 빼지 않는다** — 규약 위반으로 멈춘다.
    지우면 된다. 이름 목록을 더 두면 그것이 곧 조용히 건너뛰는 두 번째 규칙이 된다.
    """
    directory = directory or DEFAULT_MIGRATIONS_DIR
    if not directory.is_dir():
        raise FileNotFoundError(f"마이그레이션 디렉토리가 없다: {directory}")

    found: dict[int, Migration] = {}
    for path in sorted(directory.iterdir()):
        if path.is_dir() or path.name.startswith("."):
            continue
        match = _NAME.fullmatch(path.name)
        if match is None:
            raise ValueError(
                f"마이그레이션 파일명이 규약에 맞지 않는다: {path.name} "
                "(NNN_이름.sql 이어야 한다)"
            )
        version = int(match.group(1))
        if version in found:
            raise ValueError(
                f"마이그레이션 번호가 겹친다: {version} "
                f"({found[version].name}, {path.name})"
            )
        found[version] = Migration(version=version, path=path)

    if not found:
        raise FileNotFoundError(f"마이그레이션 파일이 하나도 없다: {directory}")
    return [found[v] for v in sorted(found)]


def _connect(dsn: str, name: str, timed: bool = False) -> psycopg.Connection:
    """붙는다. 실패는 `ConnectionFailed` 이고 문구에 암호가 없다. `name` 은 그 DSN 을 준 환경변수다."""
    refused = transaction_pooler(dsn)
    if refused:
        raise ConnectionFailed(f"DB 에 붙지 않는다: {name} — {refused}")
    tls: dict[str, str] | None = None
    try:
        tls = tls_params(dsn)
        return (_Timed.connect if timed else psycopg.connect)(dsn, connect_timeout=CONNECT_TIMEOUT_SECONDS, **tls)
    except psycopg.ProgrammingError:
        # 형식이 틀린 DSN 의 구문 오류 문구는 DSN 조각(때로 URI 전체)을 따옴표로 되읊는다 — 싣지 않는다.
        # `from None` 으로 사슬도 끊는다 — 트레이스백을 찍는 로거가 원인을 다시 내보낸다 (2026-09-27 감사 F061).
        # DSN 도 싣지 않는다 — 형식이 틀린 입력이 바로 가리기가 libpq 와 갈라지는 자리다(닫히지 않은 따옴표,
        # `postgresql+psycopg://`, 리뷰 실측). 고정 문구가 전부다.
        raise ConnectionFailed(f"DB 에 붙을 수 없다: {name} 형식을 읽을 수 없다") from None
    except psycopg.OperationalError as exc:
        # 소켓을 열기 전에 우리가 거절한 것(인증서의 경로를 libpq 가 열지 못한다, D95)은 기다려도 풀리지 않는다 (D104 ①).
        raise (ConnectionFailed if tls is None else Unreachable)(
            f"DB 에 붙을 수 없다 ({redact_dsn(dsn)}): {scrub_driver_text(str(exc).strip(), dsn)}"
        ) from None  # 원래 문구는 암호 조각을 되읊을 수 있다 — 사슬로도 남기지 않는다


def _lock(conn: psycopg.Connection) -> None:
    """D80. 러너 하나씩 — 세션 advisory 락이다. 트랜잭션을 열어 둔 채면 파일마다의 트랜잭션이 저장점이 되므로 커밋한다.
    시한은 없다 — 기다려야 하면 그렇다고 한 줄 남긴다. 아무 말 없이 멈추지 않는다."""
    if not conn.execute("SELECT pg_catalog.pg_try_advisory_lock(%s)", (MIGRATION_LOCK_KEY,)).fetchone()[0]:
        log.info("다른 러너가 끝나기를 기다린다 (D80)")
        conn.execute("SELECT pg_catalog.pg_advisory_lock(%s)", (MIGRATION_LOCK_KEY,))
    conn.commit()


def _scrub(exc: psycopg.Error, *dsns: str) -> str:
    text = str(exc).strip()
    for dsn in dsns:
        text = scrub_driver_text(text, dsn)
    return text


def apply(dsn: str, directory: Path | None = None, name: str = "DATABASE_URL") -> list[Migration]:
    """모든 마이그레이션을 순서대로 적용하고 적용한 목록을 돌려준다.

    파일 하나가 트랜잭션 하나다. 중간에 실패하면 그 파일만 롤백되고 `MigrationFailed` 가 오른다 — 파일 이름과
    가린 드라이버 문구다(예전에는 드라이버 예외가 트레이스백째 올라갔다). 락을 기다리다 끊겨도 같은 예외다.
    `dsn` 은 소유자의 것이다 (D80). `name` 은 그 DSN 을 준 환경변수로, 읽지 못하는 DSN 의 문구에만 쓴다.
    """
    migrations = discover(directory)
    with _connect(dsn, name) as conn:
        try:
            conn.execute(_PINNED_PATH)
            stray = [row[0] for row in conn.execute(_STRAY_TABLES).fetchall()]
            if not stray:
                conn.execute(_MIGRATION_PATH)  # `_lock` 의 commit 으로 두 SET 이 세션에 남는다
                _lock(conn)
                # 줄을 선 **뒤에** 건다 — 앞에 걸면 다른 러너를 기다리는 advisory 락이 이 시한에 끊긴다 (D80·D81).
                conn.execute(f"SET lock_timeout = {int(LOCK_TIMEOUT_MS)}")
                conn.commit()
        except psycopg.Error as exc:  # 기다리다 statement_timeout 등으로 끊겼다
            raise MigrationFailed(f"러너의 락을 잡지 못했다: {_scrub(exc, dsn)} (D17)") from None
        if stray:
            raise MigrationFailed(
                f"public 밖에 원장 표가 있다: {', '.join(stray)} — 마이그레이션은 public 에서만 돈다. "
                "옮기거나 지운 뒤에 띄운다 (D80)"
            )
        for migration in migrations:
            text = migration.path.read_text(encoding="utf-8")
            log.info("실행 %s", migration.name)
            try:
                with conn.transaction():
                    conn.execute(text)
                    _revoke_foreign(conn)  # D94 — 같은 트랜잭션이다. 새 표가 남의 권한을 가진 채 커밋되지 않는다
            except psycopg.Error as exc:
                raise MigrationFailed(f"{migration.name} 을 적용하지 못했다: {_scrub(exc, dsn)} (D17)") from None
        try:
            left = _foreign_grants(conn)
            conn.commit()
        except psycopg.Error as exc:
            raise MigrationFailed(f"원장 표의 권한을 재지 못했다: {_scrub(exc, dsn)} (D94)") from None
        if left:
            raise MigrationFailed(
                "원장 표에 주인과 sillok_service 밖의 권한이 남았다: "
                + ", ".join(f"{rel} → {_grantee_names(grantees)}" for rel, _, grantees in left)
                + " — 그 권한을 준 쪽(grantor)이 표의 주인이 아니면 러너가 걷지 못한다 (D94)"
            )
    return migrations


# D94. `public` 의 `kb_` 표·시퀀스에서 표의 주인과 `sillok_service` 말고 권한을 가진 이(`PUBLIC` 은 grantee 0, 컬럼 권한 포함).
# Supabase 는 `postgres` 가 만드는 표에 기본 권한으로 `anon`·`authenticated`·`service_role` 에게 전부를 준다(2026-12-21 실측).
# 함수는 `pg_catalog.` 로 적는다 — 러너는 `search_path = public` 으로 돈다(D80).
_FOREIGN_GRANTS = r"""
    SELECT c.relname, c.relkind, g.grantee, r.rolname
    FROM pg_catalog.pg_class c
    JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
    CROSS JOIN LATERAL (
        SELECT (pg_catalog.aclexplode(c.relacl)).grantee
        UNION
        SELECT (pg_catalog.aclexplode(a.attacl)).grantee
        FROM pg_catalog.pg_attribute a WHERE a.attrelid = c.oid AND a.attacl IS NOT NULL AND NOT a.attisdropped
    ) g
    LEFT JOIN pg_catalog.pg_roles r ON r.oid = g.grantee
    WHERE n.nspname = 'public' AND c.relname LIKE 'kb\_%' AND c.relkind IN ('r', 'p', 'S')
      AND g.grantee <> c.relowner
      AND (g.grantee = 0 OR r.rolname IS DISTINCT FROM 'sillok_service')
    ORDER BY c.relname, r.rolname NULLS FIRST
"""


def _foreign_grants(conn: psycopg.Connection) -> list[tuple[str, str, list[tuple[int, str]]]]:
    """`(표, relkind, [(받은 이의 oid, 이름)])` — oid 0 이 `PUBLIC` 이다. 이름으로 가르지 않는다 — `"PUBLIC"` 이라는
    역할이 있으면 키워드 `PUBLIC` 으로 걷어 그 역할의 권한이 영영 남았다 (PR #167 리뷰)."""
    found: dict[str, tuple[str, list[tuple[int, str]]]] = {}
    for relname, relkind, grantee, rolname in conn.execute(_FOREIGN_GRANTS).fetchall():
        found.setdefault(relname, (relkind, []))[1].append((grantee, "PUBLIC" if grantee == 0 else rolname))
    return [(rel, kind, grantees) for rel, (kind, grantees) in found.items()]


def _grantee_names(grantees: list[tuple[int, str]]) -> str:
    """사람이 읽는 받은 이 목록 — 역할은 식별자로 인용한다(`"PUBLIC"` 역할과 `PUBLIC` 이 갈린다)."""
    return ", ".join("PUBLIC" if oid == 0 else sql.Identifier(name).as_string() for oid, name in grantees)


def _revoke_foreign(conn: psycopg.Connection) -> None:
    """D94. 남의 권한을 한 문장으로 걷는다 — 표 단위 `REVOKE ALL` 은 컬럼 권한도 걷고, 받은 이가 다시 준 권한의 사슬은
    `CASCADE` 가 걷는다(PG17 실측). 걷을 것이 없으면 문장을 내지 않는다 (D81)."""
    for rel, kind, grantees in _foreign_grants(conn):
        who = sql.SQL(", ").join(sql.SQL("PUBLIC") if oid == 0 else sql.Identifier(name) for oid, name in grantees)
        conn.execute(
            sql.SQL("REVOKE ALL ON {} {} FROM {} CASCADE").format(
                sql.SQL("SEQUENCE" if kind == "S" else "TABLE"), sql.Identifier("public", rel), who
            )
        )
        log.info("권한을 걷었다 %s: %s (D94)", rel, _grantee_names(grantees))


# 확인은 superuser 일 수 있는 주인의 세션에서 돈다. 이름 공간을 묶지 않으면 형이 정해지지 않은 인자를 받는 내장 함수
# (`pg_has_role` 등)를 `public` 의 같은 이름 함수가 이긴다 — 그 역할이 심은 함수를 러너가 주인으로 부른다
# (2026-12-10 리뷰 2판 실측, CVE-2018-1058 류). 확인은 표를 이름으로 풀지 않는다 — 카탈로그에서 다 찾는다.
_PINNED_PATH = "SET search_path = pg_catalog, pg_temp"
# 마이그레이션은 이름을 붙이지 않은 표를 `public` 에 만든다(정본 DDL 그대로). 주인의 search_path(`"$user"`,
# `ALTER ROLE … SET search_path`)는 쓰지 않는다 — DB 에 CREATE 가 있는 역할이 주인의 이름으로 스키마를 만들어 미끼 표를
# 두자, 마이그레이션이 그 표를 고치며 심은 함수를 주인으로 불렀다(리뷰 3판 실측).
_MIGRATION_PATH = "SET search_path = public"
# 그런데 묶기만 하면 원장을 `"$user"` 스키마에 둔 채 운영하던 DB 에서 원장이 둘로 갈라졌다(리뷰 4판 실측 — Service 는 옛 표,
# 새 이벤트는 public). 그래서 public 밖에 `kb_` 표가 있으면 적용 전에 멈춘다 — 미끼든 옛 배치든 시끄럽게.
# 임시 표는 세지 않는다 — 다른 세션의 것이고, 세면 그 이름으로 기동을 막을 수 있다.
_STRAY_TABLES = r"""
    SELECT n.nspname || '.' || c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
    WHERE c.relname LIKE 'kb\_%' AND c.relkind IN ('r', 'p') AND c.relpersistence <> 't' AND n.nspname <> 'public'
    ORDER BY 1
"""


def grant_service(owner_dsn: str, service_dsn: str) -> str:
    """D80. `service_dsn`(`DATABASE_URL`)의 역할을 로그인하는 `sillok_service` 구성원으로 만들고 그 이름을 돌려준다.

    순서가 계약이다. 2–5 는 주인의 연결이고, 넣고 재는 4–5 는 **한 트랜잭션**이다 — 거절하면 로그인도 암호도
    구성원 자격도 남지 않는다. 주인의 연결에서 난 드라이버 오류는 다 `RoleRefused` 다(가린 문구).
    1. 러너와 같은 advisory 락을 잡는다 — 동시에 뜬 둘이 같은 역할 행을 함께 고치다 죽었다(리뷰 실측)
    2. 세션의 `search_path` 를 `pg_catalog` 로 묶는다 — 그 뒤의 질의는 그 역할이 심은 함수·연산자·표를 부르지 않는다
    3. 그 역할이 러너의 역할과 같거나 superuser 면 **손대지 않고** 멈춘다 — 주인의 암호를 바꾸거나
       superuser 를 묶음에 넣어 봐야 아무것도 막지 못한다
    4. 없으면 만들고 있으면 고친다 — 로그인과 DSN 의 암호. 암호는 서버에 맞춰 이쪽에서 해시해 보낸다
       (`PQencryptPasswordConn`) — 문장이 서버 로그에 남아도 평문이 없다. 묶음에는 `INHERIT TRUE` 로 넣는다 —
       NOINHERIT 역할이면 묶음의 권한이 닿지 않아 Service 가 permission denied 로 죽었다(리뷰 실측)
    5. 커밋 전에 그 역할을 잰다(`_service_role_problems`) — 하나라도 걸리면 되돌리고 멈춘다
    6. 커밋한 뒤 그 DSN 으로 붙어 본다 — DSN 의 암호가 걸렸는지, 붙은 역할이 넣은 역할인지(D93), 러너와 같은 DB 인지다.
       서버가 같은지는 보지 않는다

    역할 이름은 DSN 의 사용자다 — Supabase 풀러 호스트이면 `.<ref>` 를 뗀 것이다 (D93, `service_role_name`).
    """
    try:
        params = psycopg.conninfo.conninfo_to_dict(service_dsn)
    except psycopg.ProgrammingError:
        raise ConnectionFailed("DB 에 붙을 수 없다: DATABASE_URL 형식을 읽을 수 없다") from None
    # D93. Supabase 풀러의 사용자는 `<역할>.<ref>` 다 — 역할은 뗀 이름이고, 아래의 거절·만들기·확인이 다 그 이름으로 한다.
    user = service_role_name(params)
    if not user:
        raise RoleRefused(
            "DATABASE_URL 에 사용자가 없다 — SILLOK_MIGRATION_DATABASE_URL 을 두면 DATABASE_URL 이 Service 의 역할을 "
            "이름으로 준다 (D80)"
        )
    password = params.get("password")
    try:
        with _connect(owner_dsn, "SILLOK_MIGRATION_DATABASE_URL") as conn:
            _lock(conn)
            conn.execute(_PINNED_PATH)
            owner, database = conn.execute("SELECT current_user, current_database()").fetchone()
            if user == owner:
                raise RoleRefused(
                    f"DATABASE_URL 의 역할 {user!r} 이 마이그레이션의 역할과 같다 — 원장을 고칠 수 있는 역할이다. "
                    "Service 의 역할을 따로 둔다 (D80)"
                )
            row = conn.execute("SELECT rolsuper FROM pg_roles WHERE rolname = %s", (user,)).fetchone()
            if row is not None and row[0]:
                raise RoleRefused(f"DATABASE_URL 의 역할 {user!r} 이 superuser 다 — 손대지 않는다 (D80)")
            statement = sql.SQL("{} ROLE {} LOGIN").format(
                sql.SQL("ALTER" if row is not None else "CREATE"), sql.Identifier(user)
            )
            if password:
                verifier = conn.pgconn.encrypt_password(password.encode(), user.encode()).decode()
                statement += sql.SQL(" PASSWORD {}").format(sql.Literal(verifier))
            with conn.transaction():
                conn.execute(statement)
                conn.execute(
                    sql.SQL("GRANT {} TO {} WITH INHERIT TRUE").format(
                        sql.Identifier(SERVICE_ROLE), sql.Identifier(user)
                    )
                )
                problem = _service_role_problems(conn, user)
                if problem:
                    raise RoleRefused(f"DATABASE_URL 의 역할 {user!r} {problem}")  # 트랜잭션째 되돌린다
    except psycopg.Error as exc:
        raise RoleRefused(f"Service 의 역할 {user!r} 을 넣지 못했다: {_scrub(exc, owner_dsn, service_dsn)} (D80)") from None
    log.info("Service 역할 %s", user)
    conn = None
    try:
        with _connect(service_dsn, "DATABASE_URL", timed=True) as conn:
            whom, seen = conn.execute("SELECT current_user, current_database()").fetchone()
    except psycopg.Error as exc:
        raise _failed(f"DATABASE_URL 로 붙어 역할을 재지 못했다: {_scrub(exc, owner_dsn, service_dsn)} (D80)", conn) from None
    if whom != user:
        # D93. 떼는 규칙이 틀렸거나(다른 풀러의 다른 꼴) 풀러가 다른 역할로 붙였다 — 넣은 역할이 요청을 처리하지 않는다.
        raise RoleRefused(
            f"DATABASE_URL 로 붙은 역할 {whom!r} 이 러너가 넣은 역할 {user!r} 과 다르다 (D93)"
        )
    if seen != database:
        raise RoleRefused(
            f"DATABASE_URL 의 DB {seen!r} 가 러너의 DB {database!r} 와 다르다 — 원장이 있는 DB 에 붙지 않는다 (D80)"
        )
    return user


def _service_role_problems(conn: psycopg.Connection, user: str) -> str | None:
    """D80. 주인의 연결에서(이름 공간을 `pg_catalog` 로 묶은 채) 그 역할을 잰다 — 결과(권한)와 길을 둘 다 본다.

    리뷰가 세 판에 걸쳐 지나간 길이 이 목록이다 — 1판: 컬럼 권한, NOINHERIT 구성원(`SET ROLE` 뒤 주인),
    `pg_execute_server_program`. 2판: 원장의 스키마에 CREATE(심은 함수를 주인이 부른다)와 그 스키마의 주인(`DROP TABLE`).
    3판: 주인의 이름으로 만든 스키마(`"$user"`)의 미끼 표(이름으로 푼 확인이 미끼를 쟀다), 권한을 스스로 거둔 표의 주인.
    4판: 역할을 식별자로 풀어(`to_regrole`) 대문자·`-` 든 이름에서 소유 검사가 꺼졌고, 무엇이든 가지면 거절하자
    CREATE 없이 만드는 것(큰 객체·기본 권한·임시 표)으로 Service 의 DSN 이 다음 기동을 막을 수 있었다.
    그래서 Service 의 역할은
    - 묶음 말고 **어떤 역할의 구성원도 아니다** — 상속하든 않든 `SET ROLE` 로 그 권한을 쓴다
      묶음을 남에게 줄 권리(`ADMIN OPTION`)도 없다 — 있으면 그 DSN 이 원장을 다른 역할에 연다 (D92)
    - **아무것의 주인도 아니다** — 이 DB 의 것도, 클러스터의 것(DB·테이블스페이스)도. 주인은 권한을 스스로 거두어도
      지우고 다시 줄 수 있다. 빼는 것은 CREATE 없이 만드는 셋뿐이다 — 큰 객체, 제 기본 권한, 임시 스키마의 객체.
      세면 Service 의 DSN 이 그것 하나로 다음 기동을 막는다. 표·스키마만 세던 판은 함수·타입·클러스터 소유를 놓쳤다
      (자동 보안 검토). 역할은 이름 그대로 찾는다(`rolname =`)
    - 이 DB 에 **CREATE 가 없다** — DB(스키마 만들기)에도 어느 스키마에도. `PUBLIC` 에 준 것도 같다.
      러너 세션의 임시 스키마는 세지 않는다 — 그 세션에서는 TEMP 가 있는 누구나 CREATE 로 잰다
    - 원장 둘에 읽기·더하기 밖의 권한이 없다 — **어느 스키마든 같은 이름의 표를 다** 잰다(이름으로 풀지 않는다).
      컬럼에도 줄 수 있는 둘(`UPDATE`·`REFERENCES`)은 컬럼까지. 임시 표는 빼고 — 그 역할의 세션이 `kb_events` 라는
      임시 표를 열어 두면 제 표라 권한이 다 있어 다음 기동을 막았다(검사 실측)
    """
    others = [
        r[0]
        for r in conn.execute(
            "SELECT rolname FROM pg_roles WHERE rolname <> ALL(%s) AND pg_has_role(%s, oid, 'MEMBER') ORDER BY rolname",
            ([user, SERVICE_ROLE], user),
        ).fetchall()
    ]
    if others:
        return (
            f"이 {', '.join(others)} 의 구성원이다 — Service 의 역할은 {SERVICE_ROLE} 말고 어떤 역할에도 들지 않는다 "
            "(SET ROLE 로 그 권한을 쓴다, D80)"
        )
    # 묶음을 남에게 줄 권리 — 위 목록은 묶음을 빼므로 따로 본다. 두 DSN 의 러너도 Service 전용 기동도 이 함수를 지난다
    # (PR #168 1·2차 리뷰)
    if conn.execute("SELECT pg_has_role(%s, %s, 'MEMBER WITH ADMIN OPTION')", (user, SERVICE_ROLE)).fetchone()[0]:
        return (
            f"이 {SERVICE_ROLE} 를 남에게 줄 권리(ADMIN OPTION)를 가진다 — 그 DSN 이 원장을 다른 역할에 연다. "
            f"주인이 REVOKE ADMIN OPTION FOR {SERVICE_ROLE} FROM … 로 거둔다 (D92)"
        )
    owned = [
        r[0]
        for r in conn.execute(
            """
            SELECT pg_describe_object(d.classid, d.objid, d.objsubid) FROM pg_shdepend d
            WHERE d.refclassid = 'pg_authid'::regclass AND d.deptype = 'o'
              AND d.refobjid = (SELECT oid FROM pg_roles WHERE rolname = %s)
              AND d.dbid IN (0, (SELECT oid FROM pg_database WHERE datname = current_database()))
              AND d.classid NOT IN ('pg_largeobject'::regclass, 'pg_default_acl'::regclass)
              AND coalesce((pg_identify_object(d.classid, d.objid, d.objsubid)).schema, '') !~ '^pg_(toast_)?temp_'
            ORDER BY 1
            """,
            (user,),
        ).fetchall()
    ]
    if owned:
        return (
            f"이 {', '.join(owned)} 의 주인이다 — Service 의 역할은 아무것도 가지지 않는다. 주인은 권한을 스스로 거두어도 "
            "지우고 다시 줄 수 있다 — 주인을 마이그레이션의 역할로 옮긴다(ALTER … OWNER TO, D80)"
        )
    creatable = [
        r[0]
        for r in conn.execute(
            """
            SELECT 'DB ' || datname FROM pg_database
            WHERE datname = current_database() AND has_database_privilege(%(user)s, oid, 'CREATE')
            UNION ALL
            (SELECT '스키마 ' || nspname FROM pg_namespace
             WHERE oid <> pg_my_temp_schema() AND NOT pg_is_other_temp_schema(oid)
               AND has_schema_privilege(%(user)s, oid, 'CREATE') ORDER BY nspname)
            """,
            {"user": user},
        ).fetchall()
    ]
    if creatable:
        return (
            f"이 {', '.join(creatable)} 에 CREATE 를 가진다 — Service 의 역할은 이 DB 에 스키마도 표도 함수도 만들지 않는다. "
            "만들 수 있으면 미끼 표나 심은 함수를 주인이 부르게 된다 (D80). PUBLIC 에 준 것이면 "
            "REVOKE CREATE ON SCHEMA … FROM PUBLIC · REVOKE CREATE ON DATABASE … FROM PUBLIC"
        )
    writes = [
        r[0]
        for r in conn.execute(
            """
            SELECT n.nspname || '.' || c.relname || ' ' || p
            FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace CROSS JOIN unnest(%(privs)s::text[]) AS p
            WHERE c.relname = ANY(%(tables)s::text[]) AND c.relkind IN ('r', 'p') AND c.relpersistence <> 't'
              AND CASE WHEN p IN ('UPDATE', 'REFERENCES') THEN has_any_column_privilege(%(user)s, c.oid, p)
                       ELSE has_table_privilege(%(user)s, c.oid, p) END
            ORDER BY 1
            """,
            {"tables": list(APPEND_ONLY), "privs": list(LEDGER_WRITES), "user": user},
        ).fetchall()
    ]
    if writes:
        return (
            f"이 {', '.join(writes)} 를 가진다 — 원장은 읽고 더하기만 한다 (D51·D59·D80). "
            "따로 준 권한(컬럼 권한 포함)이 없는지 본다"
        )
    return None


# --- D92. 스키마 도장과 Service 전용 ---------------------------------------------------------

STAMP_TABLE = "kb_schema"


class SchemaStale(RuntimeError):
    """D92. Service 전용 PC 가 볼 때 이 DB 의 도장이 제 번호보다 낮거나 없다 — 주인이 `sillok migrate` 를 돌려야 한다."""


MIGRATE_HINT = (
    "주인의 DSN 을 SILLOK_MIGRATION_DATABASE_URL 에, Service 의 DSN 을 DATABASE_URL 에 두고 `sillok migrate` 를 한 번 돌린다 — "
    "이 PC 의 DATABASE_URL 은 Service 의 역할이라 스키마를 고치지 않는다 (D92)"
)
UPGRADE_HINT = (
    "`sillok migrate` 를 한 번 돌린다 — 공유 DB 면 주인의 DSN 을 SILLOK_MIGRATION_DATABASE_URL 에, Service 의 DSN 을 DATABASE_URL 에 둔다 (D92)"
)
NO_SERVICE_DSN = (
    "SILLOK_MIGRATION_DATABASE_URL 이 있는데 DATABASE_URL 이 없다 — Service 의 DSN 을 DATABASE_URL 에 둔다. "
    "기본값의 역할을 이 DB 에 만들지 않는다 (D97)"
)

# D92 ③. 묶음을 **상속**하는지 본다 — 구성원 자격(MEMBER)이 아니다. Supabase 의 `postgres`(표의 주인)는 묶음의 직접
# 구성원이되 상속하지 않는다(2026-12-22 실측). 묶음이 없으면 `pg_has_role` 이 오류라 CASE 로 먼저 거른다.
# 로그인 역할(`session_user`)로 가른다 — 역할 설정 `role` 이 세션을 주인으로 바꾸면 `current_user` 는 주인이다(3차 리뷰).
# 주인 조건은 **주인 그 자체**다 — 주인을 상속하는 것(`USAGE`)으로 두면 Service 의 역할이 실수로 주인을 상속하게 됐을 때
# 적용으로 빠져 검사 없이 뜬다(PR #166 2차 리뷰). `kb_events` 가 없으면 주인 조건은 참이다(1차 리뷰).
_SERVICE_ONLY = r"""
    SELECT NOT r.rolsuper
       AND CASE WHEN EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'sillok_service')
                THEN pg_catalog.pg_has_role(session_user, 'sillok_service', 'USAGE') ELSE false END
       AND NOT coalesce((SELECT c.relowner = r.oid
                         FROM pg_catalog.pg_class c JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                         WHERE n.nspname = 'public' AND c.relname = 'kb_events' AND c.relkind IN ('r', 'p')), false)
    FROM pg_catalog.pg_roles r WHERE r.rolname = session_user
"""
_TABLE_PRIVS = ("SELECT", "INSERT", "UPDATE", "DELETE", "TRUNCATE", "REFERENCES", "TRIGGER")
_MAINTAIN_FROM = 170000  # PG17 의 `MAINTAIN` — PG16 의 `has_table_privilege` 는 그 이름을 모른다
# 판 사이에 묶음 권한이 바뀌지 않는 것(D92 ⑦) — 도장과 상관없이 늘 대조한다 (PR #166 5차 리뷰)
_ALWAYS_COMPARED = frozenset({"kb_events", "kb_query_logs", "kb_events_id_seq", "kb_query_logs_id_seq", STAMP_TABLE})
_COLUMN_PRIVS = ("SELECT", "INSERT", "UPDATE", "REFERENCES")  # 컬럼에도 줄 수 있는 것 — 컬럼까지 잰다
_SEQUENCE_PRIVS = ("USAGE", "SELECT", "UPDATE")
_DECLARED = re.compile(
    r"^(GRANT|REVOKE)\s+([A-Z, ]+?)\s+ON\s+(?:SEQUENCE\s+)?([a-z_][a-z0-9_]*)\s+(?:TO|FROM)\s+" + SERVICE_ROLE + r"\s*;",
    re.M,
)
_KB_RELATIONS = r"""
    SELECT c.relname, c.relkind = 'S', c.oid FROM pg_catalog.pg_class c JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
    WHERE n.nspname = 'public' AND c.relname LIKE 'kb\_%' AND c.relkind IN ('r', 'p', 'S') ORDER BY 1
"""


def declared_grants(directory: Path | None = None) -> dict[str, frozenset[str]]:
    """마이그레이션 파일이 묶음에 준 권한 — 표·시퀀스 이름에서 권한 이름들로. D92 ④ 가 이것과 대조한다.
    파일 순서·글 순서로 `GRANT` 는 더하고 `REVOKE` 는 뺀다 — 나중에 거둔 권한이 선언에 남지 않는다 (PR #168 1차 리뷰)."""
    found: dict[str, set[str]] = {}
    for m in discover(directory):
        for verb, privs, rel in _DECLARED.findall(m.path.read_text(encoding="utf-8")):
            names = {p.strip() for p in privs.split(",")}
            if verb == "GRANT":
                found.setdefault(rel, set()).update(names)
            else:
                found.setdefault(rel, set()).difference_update(names)
    return {rel: frozenset(p) for rel, p in found.items()}


def latest_version(directory: Path | None = None) -> int:
    return max(m.version for m in discover(directory))


def _stamp_problem(conn: psycopg.Connection, mine: int) -> tuple[int | None, str | None]:
    """찍힌 도장과, 그것이 이 판보다 낮거나 없을 때의 문구. 할 일은 부르는 쪽이 붙인다."""
    present = conn.execute("SELECT to_regclass('public.kb_schema') IS NOT NULL").fetchone()[0]
    row = conn.execute("SELECT version FROM public.kb_schema WHERE id").fetchone() if present else None
    if row is None:
        return None, f"이 DB 에 스키마 도장이 없다 — 이 판은 {mine} 까지 필요하다."
    if row[0] < mine:
        return row[0], f"이 DB 의 스키마 도장은 {row[0]} 이고 이 판은 {mine} 까지 필요하다."
    return row[0], None


def upgrade_needed(dsn: str) -> str | None:
    """`sillok ingest` 가 없는 표나 컬럼에 걸린 **뒤에** 부른다 — 도장이 이 판보다 낮거나 없으면 할 일을 말하는 한 줄, 아니면 None.
    도장을 읽지 못해도 None 이다 — 처음 난 오류를 덮지 않는다."""
    try:
        with _connect(dsn, "DATABASE_URL", timed=True) as conn:
            conn.execute(_PINNED_PATH)
            problem = _stamp_problem(conn, latest_version())[1]
    except Exception:  # noqa: BLE001 - 덧붙이는 말이다. 부르는 쪽이 처음 난 오류를 그대로 올린다
        return None
    return f"{problem} {UPGRADE_HINT}" if problem else None


def service_only(dsn: str, name: str = "DATABASE_URL") -> bool:
    """D92 ③. `SILLOK_MIGRATION_DATABASE_URL` 이 빈 실행에서 이 DSN 이 Service 전용인가. 호출자가 그 변수를 먼저 본다."""
    conn = None
    try:
        with _connect(dsn, name, timed=True) as conn:
            conn.execute(_PINNED_PATH)
            row = conn.execute(_SERVICE_ONLY).fetchone()
    except psycopg.Error as exc:
        raise _failed(f"DB 에 붙어 역할을 재지 못했다: {_scrub(exc, dsn)} (D92)", conn) from None
    return bool(row and row[0])


def stamp(owner_dsn: str, version: int, name: str = "DATABASE_URL") -> int:
    """D92 ②. 문장 하나로 도장을 올린다 — 없으면 넣고 있으면 큰 쪽(`GREATEST`)이다. 러너 둘이 겹쳐도 낮아지지 않는다.
    찍힌 값을 돌려준다."""
    try:
        with _connect(owner_dsn, name) as conn:
            conn.execute(_PINNED_PATH)
            value = conn.execute(
                "INSERT INTO public.kb_schema AS s (id, version) VALUES (true, %s) "
                "ON CONFLICT (id) DO UPDATE SET version = GREATEST(s.version, EXCLUDED.version) RETURNING s.version",
                (version,),
            ).fetchone()[0]
            conn.commit()
    except psycopg.Error as exc:
        raise MigrationFailed(f"스키마 도장을 찍지 못했다: {_scrub(exc, owner_dsn)} (D92)") from None
    return value


def check_service_only(dsn: str, directory: Path | None = None) -> int:
    """D92 ④. 적용하지 않고, 이름 공간을 `pg_catalog` 로 묶은 채 제 연결에서 잰다. 도장 값을 돌려준다.

    - 제 역할 — D80 의 확인(`_service_role_problems`). 묶음 말고 어떤 역할의 구성원이어도 걸린다 — 주인을 상속하게 된
      Service 의 역할이 여기서 멈춘다
    - 세션이 제 이름으로 도는가(`current_user` = `session_user`)
    - `public` 의 `kb_` 표·시퀀스마다 제 역할이 가진 권한(묶음에서 온 것과 직접 받은 것, 컬럼 포함)이 이 판의 파일이
      묶음에 준 것(`declared_grants`) 안인가 — 원장 둘 밖의 표에 더 준 것도 걸린다 (Grok 2차). 도장이 이 판보다 크면
      도장 표만 대조한다 — 새 판의 권한을 이 판은 모른다 (3차 리뷰)
    - 그 표·시퀀스에 주인과 묶음 밖의 권한(D94 가 걷는 것)이 남았는가
    - `public` 밖의 `kb_` 표(D80 의 러너가 적용 전에 보는 것)
    걸리면 `RoleRefused`, 도장이 없거나 낮으면 `SchemaStale` 이다. 크면 로그 한 줄을 남기고 돌려준다.
    """
    mine = latest_version(directory)
    declared = declared_grants(directory)
    conn = None
    try:
        with _connect(dsn, "DATABASE_URL", timed=True) as conn:
            conn.execute(_PINNED_PATH)
            user, current = conn.execute("SELECT session_user, current_user").fetchone()
            if current != user:
                raise RoleRefused(
                    f"DATABASE_URL 의 역할 {user!r} 의 세션이 {current!r} 로 돈다(역할 설정 role) — Service 의 역할은 "
                    "제 이름으로만 돈다. ALTER ROLE … RESET role (D92)"
                )
            problem = _service_role_problems(conn, user)
            if problem:
                raise RoleRefused(f"DATABASE_URL 의 역할 {user!r} {problem}")
            stored, behind = _stamp_problem(conn, mine)
            # 도장이 없거나 낮으면 선언 대조 전에 멈춘다 — 새 판의 선언과 옛 도장의 권한이 다른 것은 업그레이드로 풀린다.
            # 권한 문구로 먼저 멈추면 운영자는 할 일(`sillok migrate`)을 모른다 (6차 리뷰).
            if behind:
                raise SchemaStale(f"{behind} {MIGRATE_HINT}")
            # 원장 둘 · 그 시퀀스 · 도장 표는 늘, 나머지는 도장이 이 판과 같을 때만 선언과 대조한다. 더 크면 새 판이
            # 새 표에 준 권한을 이 판은 모른다 — 늘 대조하면 한 PC 의 업그레이드가 나머지를 모두 세운다(3차 리뷰).
            same = stored == mine
            table_privs = _TABLE_PRIVS
            if int(conn.execute("SHOW server_version_num").fetchone()[0]) >= _MAINTAIN_FROM:
                table_privs += ("MAINTAIN",)
            extra: list[str] = []
            pending: set[str] = set()
            for rel, is_seq, oid in conn.execute(_KB_RELATIONS).fetchall():
                if not same and rel not in _ALWAYS_COMPARED:
                    continue
                allowed = declared.get(rel, frozenset())
                for p in _SEQUENCE_PRIVS if is_seq else table_privs:
                    if is_seq:
                        sql = "SELECT has_sequence_privilege(%s, %s, %s)"
                    elif p in _COLUMN_PRIVS:
                        sql = "SELECT has_any_column_privilege(%s, %s, %s)"
                    else:
                        sql = "SELECT has_table_privilege(%s, %s, %s)"
                    # 남에게 줄 권리는 마이그레이션이 주지 않는다 — 가지면 Service 의 DSN 이 원장을 남에게 연다 (6차 리뷰)
                    for asked in ((f"{p} WITH GRANT OPTION",) if p in allowed else (p, f"{p} WITH GRANT OPTION")):
                        # oid 로 넘긴다 — 이름 글자는 식별자로 다시 풀려 `"kb_Foo"` 가 소문자로 접혔다 (PR #168 1차 리뷰)
                        if conn.execute(sql, (user, oid, asked)).fetchone()[0]:
                            extra.append(f"{rel} {asked}")
                            # 줄 권리는 어느 판도 주지 않는다 — 적용 중이라는 안내가 맞지 않는다 (PR #168 3차 리뷰)
                            if rel not in _ALWAYS_COMPARED and "GRANT OPTION" not in asked:
                                pending.add(rel)
                            break
            if extra:
                # 원장 밖의 표에 더 준 권한은 새 판의 적용이 도는 중일 수 있다 — 도장은 적용 뒤에 오르고, ⑦ 은 새 파일이
                # 그 표들에 권한을 더하는 것을 막지 않는다(새 표든 이 판이 아는 표든). 그때 "거둔다" 를 따르면 새 판에 필요한
                # 권한을 걷는다 (PR #168 1·2차 리뷰). 원장 둘·그 시퀀스·도장 표는 ⑦ 이 미루므로 안내하지 않는다
                # 안내가 "거둔다" 보다 먼저 온다 — 뒤에 두면 해로운 지시를 먼저 읽는다 (PR #168 2차 리뷰, Grok)
                todo = " — 그 권한을 거둔다."
                if pending:
                    todo = (
                        f" — 원장 밖의 표({', '.join(sorted(pending))})에 더 준 권한은 주인이 새 판을 적용하는 중일 수 있다. "
                        "그렇다면 그것은 거두지 말고 적용이 끝난 뒤(도장이 오른 뒤) 다시 띄운다. 적용이 도장 전에 멈췄으면 "
                        "주인이 `sillok migrate` 를 다시 돌린다. 그 밖의 권한은(적용 중이 아니면 전부) 거둔다."
                    )
                raise RoleRefused(
                    f"DATABASE_URL 의 역할 {user!r} 이 마이그레이션이 {SERVICE_ROLE} 에 준 것 밖의 권한을 가진다: "
                    + ", ".join(extra)
                    + todo
                    + " 도장 표에 쓰면 모든 PC 를 세울 수 있고 원장에 쓰면 고칠 수 있다 (D92)"
                )
            left = _foreign_grants(conn)
            if left:
                raise RoleRefused(
                    "원장 표에 주인과 sillok_service 밖의 권한이 있다: "
                    + ", ".join(f"{rel} → {_grantee_names(grantees)}" for rel, _, grantees in left)
                    + " — 주인이 걷어야 한다 (D94). " + MIGRATE_HINT
                )
            stray = [row[0] for row in conn.execute(_STRAY_TABLES).fetchall()]
            if stray:
                raise RoleRefused(
                    f"public 밖에 kb_ 표가 있다: {', '.join(stray)} — 이름이 그쪽으로 풀리면 원장이 갈라진다. "
                    "주인이 지우거나 옮긴다 (D80 · D92)"
                )
    except psycopg.Error as exc:
        raise _failed(f"DB 에 붙어 스키마를 재지 못했다: {_scrub(exc, dsn)} (D92)", conn) from None
    if stored > mine:
        log.info("이 DB 의 스키마 도장 %s 가 이 판(%s)보다 높다 — 그대로 뜬다. 이 PC 를 업그레이드한다 (D92)", stored, mine)
    return stored
