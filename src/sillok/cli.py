"""sillok CLI.

`migrate`(D17) · `serve`(D8·3단계) · `ingest`(D8·5단계) · `mcp`(D45·8단계) 넷이다.
Q6·Q7·Q10 이 D30–D32 로 닫히기 전까지 `ingest` 는 만들지 않았다 —
동작하지 않는 명령이 있으면 계약이 구현된 것처럼 보인다.

**CLI 는 SQL 을 갖지 않는다 (D19).** 여기서 하는 일은 인자를 읽고
sillok.migrations 의 러너나 sillok.service 의 함수를 부르는 것뿐이다.
"""

from __future__ import annotations

import argparse
import ipaddress
import logging
import os
import sys
import threading
from collections.abc import Callable
from pathlib import Path

from . import __version__, config, migrations
from .stderr import say


def _print_failure(exc: Exception) -> None:
    """러너의 실패를 stderr 에. 서버의 말이 섞이므로 줄마다 제어 문자를 이스케이프한다 — 터미널에 그대로 닿지 않게."""
    from .ingest import printable

    say("\n".join(printable(line.expandtabs(2)) for line in str(exc).splitlines()))


def _port(raw: str) -> int:
    """`--port`. 규칙은 SILLOK_PORT 와 하나다 (D16) — 틀리면 argparse 의 인자 오류(종료 코드 2)."""
    try:
        return config.parse_port(raw, "--port")
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from None


def _loopback_bind(host: str) -> bool:
    """D79. `localhost` 이거나 루프백 IP 리터럴(`127.0.0.0/8`·`::1`, 대괄호는 벗긴다)이면 참이다.

    그 밖의 이름은 무엇으로 풀릴지 모른다 — 루프백으로 치지 않는다.
    """
    name = host
    if name.startswith("[") and name.endswith("]"):
        name = name[1:-1]
    if name.lower() == "localhost":
        return True
    try:
        return ipaddress.ip_address(name).is_loopback
    except ValueError:
        return False


def _given(flag: str):
    """빈 값을 받지 않는 플래그. 빈 값을 기본값으로 바꾸지 않는다 — 준 값을 조용히 다른 값으로 바꾸던 것이 결함이었다.

    `ingest --workspace` 에는 쓰지 않는다. 그 값의 판정은 Service(`resolve_workspace`)가 하고
    HTTP 본문의 `workspace` 와 한 규칙이어야 한다 (D20) — 여기서 따로 막으면 두 얼굴이 갈라진다(리뷰 실측).
    """

    def check(raw: str) -> str:
        if not raw.strip():
            raise argparse.ArgumentTypeError(f"{flag} 가 비어 있다: {raw!r}")
        return raw

    return check


class _Version(argparse.Action):
    """`sillok --version` (D104 ④). 패키지의 판은 오르지 않는다 — PC 마다 다른 것은 규칙의 판, 필요한 스키마, 깔린 자리다."""

    def __init__(self, option_strings, dest, **kwargs):
        super().__init__(option_strings, dest, nargs=0, **kwargs)

    def __call__(self, parser, namespace, values, option_string=None):
        from .service import software

        own = software()
        print(f"sillok {own['version']} · 규칙 {own['rules_version']} · 스키마 {own['schema_version']} · {Path(__file__).resolve().parent}")
        parser.exit(0)


def _build_parser() -> argparse.ArgumentParser:
    # 약어(`--proj`·`--po`)를 받지 않는다 — 받으면 D19 블록 밖의 철자가 표면이 된다(리뷰 실측).
    # 하위 파서는 이 값을 물려받지 않으므로 add_parser 마다 준다.
    parser = argparse.ArgumentParser(
        prog="sillok",
        description="Sillok — 저장 위치를 강제하는 지식 원장",
        allow_abbrev=False,
    )
    parser.add_argument("--version", action=_Version, help="이 프로그램의 판을 찍고 끝낸다 (D104)")
    sub = parser.add_subparsers(dest="command", required=True)

    # 명령과 플래그는 D19 의 블록이 전부다 (tests/test_documented_surface.py 가 대조한다).
    # migrate 의 `--migrations-dir` 은 그 블록 밖의 발명이라 뺐다 (감사 F015).
    sub.add_parser("migrate", help="마이그레이션을 적용하고 끝낸다 (D17)", allow_abbrev=False)

    serve = sub.add_parser("serve", help="FastAPI 를 띄운다 (D6·D16)", allow_abbrev=False)
    # D19 가 정한 인자만 둔다. 편의 플래그를 발명하지 않는다 —
    # --skip-migrate 는 D17("bind 전에 적용")을 끄는 스위치라 계약 밖이었다.
    # 기본값은 플래그가 **없을 때**만이다. 준 값은 검사하고, 틀리면 기본값으로 바꾸지 않고 거절한다 (감사 F017).
    serve.add_argument("--host", type=_given("--host"), default=None, help="기본값: SILLOK_HOST")
    serve.add_argument("--port", type=_port, default=None, help="기본값: SILLOK_PORT")

    ingest = sub.add_parser("ingest", help="D9 경로를 색인한다 (D8·D30–D32)", allow_abbrev=False)
    # D19 가 정한 인자만 둔다. --paths·--since·--commit-sha 를 만들지 않는다 —
    # 부분 목록에서는 삭제 판정이 성립하지 않는다 (D30).
    # 빼면 인스턴스의 라벨이다 (D90 ⑤). 주면 라벨과 같아야 한다 (D89 ⑤).
    ingest.add_argument("--project", default=None, help="기본값: 이 저장소의 라벨 — SILLOK_PROJECT, 없으면 origin 이름 (D90)")
    # SILLOK_WORKSPACE 와 **같은 나무**여야 한다 (D37). 다르면 거절한다 —
    # 저쪽을 색인해 두면 get_file 이 이 나무를 저쪽의 path 로 연다.
    # 값의 판정(빈 값 포함)은 Service 의 것이다 — HTTP 본문의 `workspace` 와 같은 함수를 탄다 (D20).
    ingest.add_argument("--workspace", default=None, help="기본값: SILLOK_WORKSPACE (달라선 안 된다)")
    # D89 ④. HTTP 본문의 `force: true` 와 같은 손잡이다 (D20) — 복구용이다.
    ingest.add_argument("--force", action="store_true", help="순서 가드(D89)를 건너뛴다 — 갈라진 기록·모르는 커밋을 사람이 보고 풀 때")

    # D45. 편의 플래그가 아니라 D6 이 요구한 두 전송 중 하나다.
    # serve 에 --stdio 를 붙이지 않는다 — 한 명령이 stdout 의 의미를 바꾸게 된다.
    sub.add_parser("mcp", help="MCP 도구를 stdio 로 연다 (D6·D45)", allow_abbrev=False)
    return parser


def _force_utf8_output() -> None:
    """출력 인코딩을 호스트 로케일에 맡기지 않는다.

    이 도구의 메시지는 한국어다. Windows 콘솔·파이프에서 sys.stdout.encoding 이
    cp949 로 잡히면 로그가 깨져 읽을 수 없다(실측으로 확인). 컨테이너 안은 UTF-8 이므로
    같은 명령이 환경에 따라 다르게 보이는 것을 막는다.
    """
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(encoding="utf-8", errors="replace")


def _ingest(args: argparse.Namespace) -> int:
    """`sillok ingest`. 판정은 Service 가 하고 여기는 종료 코드와 stderr 문구다 (D19·D32)."""
    from . import service
    from .autoingest import skip_hint
    from .ingest import printable

    cfg = config.load()
    try:
        # D37: SILLOK_WORKSPACE 와 다른 나무는 거절한다. 거절은 CLI 에서 끝난다 —
        # VALIDATION 은 HTTP 표면의 코드이고(D21), 여기서는 종료 코드와 문구다.
        workspace = service.resolve_workspace(args.workspace, cfg.workspace)
        label = service.instance_label(cfg.project, cfg.workspace)
        # D89 ⑤ · D90 ⑤. 라벨이 아닌 project 는 색인하지 않는다 — HTTP 얼굴과 같은 함수다 (D20).
        # 빼면 라벨이다. 라벨이 없는 인스턴스는 그 사실을 말한다 (D90 ③).
        if args.project is None and label is None:
            raise service.ValidationFailed(service.NO_LABEL_MESSAGE)  # 뺄 라벨이 없다 — "project required" 보다 정확하다
        project = service.require_label(args.project if args.project is not None else label, label)
        run = service.ingest(cfg.database_url, project, workspace, force=args.force)
    except service.IngestLocked as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except service.ValidationFailed as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except service.Unavailable as exc:  # D100 — 마지막 줄이 문구와 사유다
        print(printable(f"{exc}: {exc.reason}"), file=sys.stderr)
        return 1
    except service.SCHEMA_ERRORS:
        # `serve`·`mcp` 와 달리 여기는 뜰 때 도장을 보지 않는다 (D92). 도장이 낮으면 할 일을 말하고, 아니면 우리 결함이라 트레이스백 그대로다.
        todo = migrations.upgrade_needed(cfg.database_url)
        if todo is None:
            raise
        print(todo, file=sys.stderr)
        return 1

    if run["status"] == "skipped":
        # 건너뜀은 실패가 아니다 — run 이 없으니 요약 줄도 사유 행도 없다. 사유 한 줄과 0 이다 (D89 ③).
        hint = skip_hint(run["skip_reason"], workspace)
        print(f"건너뜀 ({run['skip_reason']}): 커밋 {run['commit_sha'][:12]} 은 색인하지 않았다 (D89){hint}", file=sys.stderr)
        return 0

    # 러너와 같은 어투다 — 아는 것보다 더 주장하지 않는다.
    print(
        f"run {run['run_id']} {run['status']}: "
        f"본 {run['files_seen']} · 바뀐 {run['files_changed']} · 지운 {run['files_deleted']} · 못 실은 {run['files_failed']} · "
        f"청크 {run['chunks_upserted']}"
    )
    # 파일 이름은 운영자 터미널에 닿는다 — 표시형으로 싣는다 (D32). ESC 가 그대로 닿았다.
    for item in run["skipped"]:
        print(f"  건너뜀 {printable(item['path'])} ({item['reason']})", file=sys.stderr)
    for item in run["failed"]:
        print(f"  못 실음 {printable(item['path'])} ({item['reason']})", file=sys.stderr)
    if run["status"] != "ok":
        # 사유는 `kb_ingest_runs.error` 에만 있다 — `service.ingest` 의 dict 에는 없다(D32: HTTP 에
        # 싣지 않는다). Service 함수로 그 행을 읽어 stderr 에 싣는다 (D19: CLI 는 SQL 을 갖지 않는다).
        # 사유 읽기는 덧붙임이다. 그 사이 DB 가 사라졌으면 상태 단어로 물러선다 —
        # 판정(상태 줄과 종료 코드 1)은 이미 나갔고, 여기서 트레이스백으로 죽으면 그것을 덮는다.
        try:
            reason = service.ingest_run_error(cfg.database_url, run["run_id"])
        except Exception:  # noqa: BLE001 - 운영자에게 보이는 문구 하나를 위한 자리다
            reason = None
        print(printable(reason) if reason else run["status"], file=sys.stderr)
    # ok(와 위의 건너뜀)에만 0 이다. partial(D98)·failed·락 거절은 1 이고, 그 구분은
    # 종료 코드가 아니라 stderr 문구와 run 행이 한다 (D32).
    return 0 if run["status"] == "ok" else 1


def _migrate(cfg: config.Config, *, apply_only: bool = False) -> str:
    """D17 의 러너 하나를 세 진입점이 같이 쓴다. 보고 한 줄을 돌려준다.

    D80 — 소유자로 적용하고, 역할이 둘이면 Service 의 역할을 넣는다. D92 ② — 그다음 도장을 찍는다.
    D92 ③④ — `SILLOK_MIGRATION_DATABASE_URL` 이 비고 `DATABASE_URL` 의 역할이 Service 전용이면 적용하지 않고 잰다.
    `apply_only`(`sillok migrate`)이면 그때 적용을 시도하지 않고 멈춘다 (⑤).
    """
    if not cfg.migration_database_url and migrations.service_only(cfg.database_url):
        if apply_only:
            raise migrations.SchemaStale(migrations.MIGRATE_HINT)
        version = migrations.check_service_only(cfg.database_url)
        return f"Service 전용 — 적용하지 않는다. 스키마 도장 {version} (D92)"
    if cfg.migration_database_url and not cfg.database_url_given:
        # 기본값의 역할과 암호(`sillok`)를 주인의 DB 에 만들고 커밋하던 길이다 — 붙어 보는 확인은 그 뒤라 되돌리지 못했다 (PR #170 리뷰).
        raise migrations.RoleRefused(migrations.NO_SERVICE_DSN)
    owner = cfg.migration_database_url or cfg.database_url
    name = "SILLOK_MIGRATION_DATABASE_URL" if cfg.migration_database_url else "DATABASE_URL"
    applied = migrations.apply(owner, name=name)
    if cfg.migration_database_url:
        migrations.grant_service(cfg.migration_database_url, cfg.database_url)
    version = migrations.stamp(owner, migrations.latest_version(), name=name)
    return f"실행 {len(applied)}건: " + ", ".join(m.name for m in applied) + f" · 스키마 도장 {version}"


# 러너가 거절을 알리는 꼴. 다 사람이 읽는 문구이고 암호가 없다.
_MIGRATE_FAILED = (
    migrations.ConnectionFailed,
    migrations.RoleRefused,
    migrations.MigrationFailed,
    migrations.SchemaStale,
)
# 늦은 확인에서 기다려도 풀리지 않는 것. 플러그인을 올리면 도는 세션의 폴더가 사라질 수 있다 — 마이그레이션 파일이 없으면 다시 재지 못한다.
_REFUSED = (*_MIGRATE_FAILED, FileNotFoundError)


# D104 ①. 뜰 때 확인을 기다리는 최대 시간(초). 넘으면 도구부터 연다 — 풀러의 이름은 주소가 여럿이라 붙는 시한이 주소마다 들고,
# Claude Code 는 서버가 30초 안에 답하지 않으면 그 세션에서 버린다.
START_LIMIT = 10.0


class _Ready:
    """`sillok mcp` 의 시작 확인 (D104). DB 에 닿지 못하면 끝내지 않고, 도구 호출마다 닿을 때까지 다시 한다.

    `prepare` 는 러너와 자동 색인이다. 한 번 되면 다시 하지 않는다. 닿고 나서 거절당하면 시작 때와 같이 끝낸다 —
    낡은 스키마나 지나친 권한으로 도구를 열어 두지 않는다. 도구는 스레드에서 돈다 — `sys.exit` 는 그 스레드만 끝낸다.
    """

    def __init__(self, prepare: Callable[[], None]) -> None:
        self._prepare = prepare
        self._lock = threading.Lock()
        self._done = False
        self._failures = 0  # 시각으로 가르지 않는다 — Windows 의 단조 시계는 16ms 눈금이라 이어 부른 호출이 같은 때로 보인다
        self._gate = threading.Lock()  # 아래 둘을 한 번에 본다 — 도구를 여는 순간의 거절을 놓치지 않는다
        self._opened = False
        self._refused: Exception | None = None

    def start(self) -> None:
        """뜰 때의 한 번. `START_LIMIT` 까지 기다린다 — 그 안에 난 거절은 그대로 올리고, 끝나지 않았으면 뒤에서 이어 돈다."""
        first = threading.Thread(target=self._first, name="sillok-ready", daemon=True)
        first.start()
        first.join(START_LIMIT)
        with self._gate:
            if self._refused is not None:
                raise self._refused
            self._opened = True
        if not self._done:
            say("DB 를 확인하지 못한 채 도구를 연다 — 도구 호출이 그 확인부터 한다 (D104)")

    def _first(self) -> None:
        with self._lock:
            try:
                self._attempt()
            except migrations.Unreachable:
                pass
            except Exception as exc:  # noqa: BLE001 - 아직 열지 않았으면 `start` 가 올린다
                with self._gate:
                    if not self._opened:
                        self._refused = exc
                        return
                self._failures += 1
                if isinstance(exc, _REFUSED):
                    _stop(exc)
                else:
                    logging.getLogger(__name__).error("시작 확인이 실패했다", exc_info=exc)

    def _attempt(self) -> None:
        """락을 쥔 채 한 번."""
        try:
            self._prepare()
        except migrations.Unreachable as exc:
            self._failures += 1
            _print_failure(exc)
            raise
        self._done = True

    def __call__(self) -> None:
        if self._done:
            return
        from . import service

        seen = self._failures
        with self._lock:
            if self._done:
                return
            # 줄 서 있는 동안 앞의 호출이 닿지 못했으면 그 답을 쓴다 — 부른 수만큼 붙는 시한이 쌓이지 않는다.
            if self._failures != seen:
                raise service.Unavailable(service.UNREACHABLE_MESSAGE)
            try:
                self._attempt()
            except migrations.Unreachable:
                raise service.Unavailable(service.UNREACHABLE_MESSAGE) from None
            except _REFUSED as exc:
                _stop(exc)


def _stop(exc: Exception) -> None:
    """사유를 적고 프로세스를 끝낸다. 클라이언트가 stderr 를 닫았어도 끝낸다."""
    try:
        _print_failure(exc)
    finally:
        os._exit(1)


def main(argv: list[str] | None = None) -> int:
    _force_utf8_output()
    # stream 을 못 박는다. 기본값도 stderr 이지만, `mcp` 의 stdout 은 프로토콜 채널이라
    # 로그가 한 줄이라도 그리로 가면 클라이언트가 JSON-RPC 를 못 읽는다 (D45).
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stderr)
    args = _build_parser().parse_args(argv)

    if args.command == "migrate":
        cfg = config.load()
        try:
            report = _migrate(cfg, apply_only=True)
        except _MIGRATE_FAILED as exc:
            # 스택 트레이스 대신 무엇을 어디로 시도했는지 보여준다.
            # 메시지는 러너가 이미 암호를 가려서 만든 것이다.
            _print_failure(exc)
            return 1
        # "적용" 이 아니라 "실행" 이다. IF NOT EXISTS 라 대부분은 no-op 이고,
        # 러너는 무엇이 실제로 바뀌었는지 모른다. 아는 것보다 더 주장하지 않는다.
        print(report)
        return 0

    if args.command == "serve":
        import uvicorn  # 기동 경로에서만 필요하다. migrate 를 무겁게 만들지 않는다.

        from .api import create_app

        cfg = config.load()
        # D79. 호스트에서 `--host` 로 루프백 밖을 **명시**했는데 토큰이 비면 뜨지 않는다 — 그때 프로세스는
        # bind 주소를 안다. `SILLOK_HOST` 는 보지 않는다 — 컨테이너의 `api` 가 `0.0.0.0` 으로 뜨는 길이고
        # 게시 주소를 보지 못한다(D67). 거절은 인자 오류(종료 코드 2)이고 DB 에 닿기 전이다 (D19).
        if args.host is not None and not cfg.auth_required and not _loopback_bind(args.host):
            print(
                f"--host {args.host!r} 는 루프백이 아니다 — SILLOK_BEARER_TOKEN 없이 루프백 밖에 열지 않는다 (D79). "
                "토큰을 두거나 --host 를 루프백으로 준다",
                file=sys.stderr,
            )
            return 2
        host = cfg.host if args.host is None else args.host
        port = cfg.port if args.port is None else args.port

        # D17: bind 전에 마이그레이션을 적용한다. 여기서 실패하면 뜨지 않는 것이 맞다 —
        # 스키마가 없는 채로 포트를 열면 첫 요청까지 결함이 숨는다.
        try:
            report = _migrate(cfg)
        except _MIGRATE_FAILED as exc:
            _print_failure(exc)
            return 1
        print(f"마이그레이션 — {report}", file=sys.stderr)

        uvicorn.run(create_app(cfg), host=host, port=port, log_level="info")
        return 0

    if args.command == "ingest":
        return _ingest(args)

    if args.command == "mcp":
        import anyio

        from . import autoingest, mcp_server, service

        cfg = config.load()

        def prepare() -> None:
            # D17 과 같은 이유로 먼저 적용한다 — 스키마 없이 도구를 여는 것은 같은 상태다.
            # **보고는 stderr 로만 간다.** stdout 은 JSON-RPC 채널이다 (D45).
            say(f"마이그레이션 — {_migrate(cfg)}")
            # D90 ①. 자동 색인은 뒤의 스레드다 — fetch 나 색인이 세션 시작을 막지 않는다.
            autoingest.start(cfg, service.repo_root(cfg.workspace), service.instance_label(cfg.project, cfg.workspace))

        ready = _Ready(prepare)
        try:
            ready.start()
        except _MIGRATE_FAILED as exc:
            _print_failure(exc)
            return 1
        server = mcp_server.build(cfg, ready)
        anyio.run(server.run_stdio_async)
        return 0

    raise AssertionError(f"처리되지 않은 명령: {args.command}")


if __name__ == "__main__":
    sys.exit(main())
