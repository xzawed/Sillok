"""CLI 표면 검증. DB 가 필요 없다."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from sillok import cli


@pytest.fixture(autouse=True)
def _one_role(monkeypatch):
    """D80. 이 파일은 역할 하나를 전제한다 — 셸에 러너의 DSN 이 있어도 검사가 그리로 가지 않는다."""
    monkeypatch.delenv("SILLOK_MIGRATION_DATABASE_URL", raising=False)


def test_unreachable_db_fails_fast_with_a_message(capsys, monkeypatch):
    """무한 대기 대신 exit 1 과 읽을 수 있는 메시지.

    D17 이 마이그레이션을 serve 기동 시 bind 전에 돌리므로, 여기서 멈추면
    서비스가 아무 말 없이 안 뜬 것처럼 보인다.
    """
    monkeypatch.setenv("DATABASE_URL", "postgresql://sillok:secret@127.0.0.1:1/sillok")
    assert cli.main(["migrate"]) == 1
    err = capsys.readouterr().err
    assert "DB 에 붙을 수 없다" in err
    assert "secret" not in err


def test_cli_does_not_import_the_driver():
    """D19: CLI 는 인자를 읽고 러너를 부를 뿐이다.

    psycopg 를 CLI 가 직접 알면 다음 명령(ingest)이 같은 자리에 SQL 을 놓기 쉬워진다.
    """
    assert not hasattr(cli, "psycopg")


def test_command_is_required():
    with pytest.raises(SystemExit) as exc:
        cli.main([])
    assert exc.value.code != 0


def test_unknown_command_is_rejected():
    with pytest.raises(SystemExit) as exc:
        cli.main(["reindex"])  # D19 의 인자 목록에 없다. 편의 명령을 발명하지 않는다
    assert exc.value.code != 0


def test_ingest_refuses_a_different_workspace(capsys, monkeypatch, tmp_path):
    """D37: ingest 와 get_file 은 같은 뿌리를 봐야 한다.

    저쪽 나무를 색인해 두면 `get_file` 은 **이 나무**를 저쪽의 path 로 연다 —
    같은 경로에 다른 내용이 있으면 조용히 남의 파일을 돌려준다.
    거절은 CLI 에서 끝난다 (0 이 아닌 종료 코드 + 사람이 읽는 문구). DB 에 닿지 않는다.
    """
    other = tmp_path / "other"
    other.mkdir()
    monkeypatch.setenv("SILLOK_WORKSPACE", str(tmp_path))
    monkeypatch.setenv("DATABASE_URL", "postgresql://sillok:secret@127.0.0.1:1/sillok")

    assert cli.main(["ingest", "--project", "t_cli", "--workspace", str(other)]) == 1
    err = capsys.readouterr().err
    assert "SILLOK_WORKSPACE" in err
    assert "secret" not in err


def test_ingest_accepts_the_same_tree_spelled_differently(capsys, monkeypatch, tmp_path):
    """`.` 과 절대 경로가 같은 곳을 가리키면 통과한다 — 거절은 문자열이 아니라 경로를 본다.

    거절되지 않았다는 것은 **DB 까지 갔다**는 뜻이고, 죽은 DSN 이라 거기서 끝난다 (D100 의 사유 한 줄).
    """
    from sillok import service

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("SILLOK_WORKSPACE", str(tmp_path))
    monkeypatch.setenv("DATABASE_URL", "postgresql://sillok:secret@127.0.0.1:1/sillok")
    monkeypatch.setenv("SILLOK_PROJECT", "t_cli")  # 라벨 (D89 ⑤)

    assert cli.main(["ingest", "--project", "t_cli", "--workspace", "."]) == 1
    err = capsys.readouterr().err
    assert service.UNREACHABLE_MESSAGE in err and "SILLOK_WORKSPACE" not in err


def test_ingest_prints_paths_and_the_reason_in_display_form(capsys, monkeypatch, tmp_path):
    """파일 이름과 사유 줄은 운영자 터미널에 닿는다 (D32). 사유 줄은 DB 에서 오므로
    경로 말고도 무엇이든 실을 수 있다 — CLI 는 받은 것을 믿지 않고 표시형으로 싣는다. DB 없이 돈다."""
    from sillok import service

    monkeypatch.setenv("SILLOK_WORKSPACE", str(tmp_path))
    monkeypatch.setenv("DATABASE_URL", "postgresql://sillok:secret@127.0.0.1:1/sillok")
    monkeypatch.setenv("SILLOK_PROJECT", "t_cli")  # 라벨 (D89 ⑤)
    failed = {
        "run_id": 1, "status": "failed", "files_seen": 1, "files_changed": 0, "files_deleted": 0, "files_failed": 0,
        "chunks_upserted": 0,
        "skipped": [{"path": "docs/\x1b[2Jwipe.json", "reason": "not-md"}],
        "failed": [{"path": "docs/\x1b[2Jbad.md", "reason": "nul"}],
    }
    monkeypatch.setattr(service, "ingest", lambda *a, **k: failed)
    monkeypatch.setattr(service, "ingest_run_error", lambda *a, **k: "docs/a.md: 사유\x1b]0;제목\x07")

    assert cli.main(["ingest", "--project", "t_cli"]) == 1
    err = capsys.readouterr().err
    assert "\x1b" not in err
    assert "\x07" not in err
    assert "docs/\\x1b[2Jwipe.json (not-md)" in err
    assert "docs/\\x1b[2Jbad.md (nul)" in err
    assert "docs/a.md: 사유\\x1b]0;제목\\x07" in err


def test_registered_commands_are_exactly_the_implemented_ones():
    """구현되지 않은 명령을 파서에 미리 만들어 두지 않는다.

    이 검사가 없으면 serve 처럼 새 명령이 생겼을 때 옛 테스트가 실제로
    그 명령을 실행해 버린다 — 실제로 그렇게 매달렸다.
    """
    parser = cli._build_parser()
    actions = [a for a in parser._actions if a.dest == "command"]
    assert sorted(actions[0].choices) == ["ingest", "mcp", "migrate", "serve"]


# --- serve 의 --host·--port (D19, 감사 F017) ------------------------------------


@pytest.mark.parametrize(
    "argv",
    [
        ["serve", "--port", "0"],
        ["serve", "--port", "65536"],
        ["serve", "--port", "-1"],
        ["serve", "--port", "x"],
        ["serve", "--host", ""],
        ["serve", "--host", "  "],
    ],
)
def test_a_flag_refuses_a_value_instead_of_swapping_in_the_default(argv, capsys, monkeypatch):
    """D19 의 기본값은 플래그가 **없을 때**의 것이다. 준 값을 기본값으로 바꾸지 않는다.

    `args.port or cfg.port` 는 `--port 0` 을 조용히 SILLOK_PORT 로, `--host ''` 를 기본 호스트로
    바꿨다. 포트의 범위는 SILLOK_PORT 와 같은 규칙이다 (D16). 거절은 인자 오류(2)이고 DB 에 닿기 전이다 —
    닿았다면 죽은 DSN 에서 1 이 나왔을 것이다.
    """
    monkeypatch.setenv("DATABASE_URL", "postgresql://sillok:secret@127.0.0.1:1/sillok")
    with pytest.raises(SystemExit) as exc:
        cli.main(argv)
    assert exc.value.code == 2
    assert argv[-2] in capsys.readouterr().err  # 어느 플래그인지 말한다


def test_ingest_hands_the_workspace_to_the_rule_the_http_face_uses(monkeypatch):
    """`--workspace` 의 값은 CLI 가 따로 판정하지 않는다 — HTTP 본문의 `workspace` 와 같은 Service 함수다 (D20·D37).

    CLI 만 빈 값을 막았더니 두 얼굴이 갈라졌다 — HTTP 200, CLI 종료 코드 2 (2026-12-09 리뷰 실측).
    빈 값까지 손대지 않고 그대로 넘기는지 본다.
    """
    from sillok import service

    class Reached(Exception):
        pass

    seen = []

    def spy(requested, configured):
        seen.append((requested, configured))
        raise Reached

    monkeypatch.setattr(service, "resolve_workspace", spy)
    monkeypatch.setenv("DATABASE_URL", "postgresql://sillok:secret@127.0.0.1:1/sillok")
    monkeypatch.setenv("SILLOK_WORKSPACE", "/elsewhere")
    for given in ("", "  ", "/elsewhere"):
        with pytest.raises(Reached):
            cli.main(["ingest", "--project", "t_cli", "--workspace", given])
    assert seen == [("", "/elsewhere"), ("  ", "/elsewhere"), ("/elsewhere", "/elsewhere")]


@pytest.mark.parametrize(
    "argv",
    [
        ["serve", "--po", "9000"],
        ["serve", "--ho", "127.0.0.1"],
        ["ingest", "--proj", "t_cli"],
        ["ingest", "--project", "t_cli", "--work", "."],
    ],
)
def test_a_flag_is_spelled_out_as_d19_lists_it(argv, monkeypatch):
    """argparse 는 기본으로 약어를 받는다. 받으면 D19 블록 밖의 철자가 표면이 된다 (2026-12-09 리뷰 실측).

    약어를 받으면 명령이 돌아 죽은 DSN 에서 종료 코드 1 이 난다 — 2 는 인자 단계에서 멈췄다는 뜻이다.
    """
    monkeypatch.setenv("DATABASE_URL", "postgresql://sillok:secret@127.0.0.1:1/sillok")
    with pytest.raises(SystemExit) as exc:
        cli.main(argv)
    assert exc.value.code == 2


def test_serve_binds_what_it_was_given_and_the_default_only_when_absent(monkeypatch):
    import uvicorn

    bound: list[tuple[str, int]] = []
    monkeypatch.setattr(uvicorn, "run", lambda app, host, port, **kwargs: bound.append((host, port)))
    monkeypatch.setattr(cli.migrations, "apply", lambda dsn, **kw: [])
    monkeypatch.setattr(cli.migrations, "service_only", lambda *a: False)
    monkeypatch.setattr(cli.migrations, "stamp", lambda *a, **kw: 0)
    monkeypatch.setenv("SILLOK_HOST", "127.0.0.3")
    monkeypatch.setenv("SILLOK_PORT", "9000")

    assert cli.main(["serve"]) == 0
    assert cli.main(["serve", "--host", "127.0.0.2", "--port", "8081"]) == 0
    assert cli.main(["serve", "--port", "65535"]) == 0
    assert bound == [("127.0.0.3", 9000), ("127.0.0.2", 8081), ("127.0.0.3", 65535)]


# --- D79 호스트에서 루프백 밖을 명시한 serve 는 토큰 없이 뜨지 않는다 -----------------


def _serve_spies(monkeypatch):
    import uvicorn

    bound: list[str] = []
    migrated: list[str] = []
    monkeypatch.setattr(uvicorn, "run", lambda app, host, port, **kwargs: bound.append(host))
    monkeypatch.setattr(cli.migrations, "apply", lambda dsn, **kw: migrated.append(dsn) or [])
    monkeypatch.setattr(cli.migrations, "service_only", lambda *a: False)
    monkeypatch.setattr(cli.migrations, "stamp", lambda *a, **kw: 0)
    monkeypatch.delenv("SILLOK_HOST", raising=False)
    monkeypatch.delenv("SILLOK_BEARER_TOKEN", raising=False)
    return bound, migrated


@pytest.mark.parametrize(
    "host", ["0.0.0.0", "::", "[::]", "192.168.0.10", "my-laptop", "127.0.0.1.example", " 127.0.0.1", "localhost "]
)
def test_serve_refuses_a_non_loopback_host_flag_without_a_token(host, capsys, monkeypatch):
    """bind 도 마이그레이션도 하지 않는다 — 인자 오류(종료 코드 2)이고 DB 에 닿기 전이다 (D19 의 `--host` 거절과 같다)."""
    bound, migrated = _serve_spies(monkeypatch)
    assert cli.main(["serve", "--host", host]) == 2
    assert (bound, migrated) == ([], [])
    err = capsys.readouterr().err
    assert "D79" in err and "SILLOK_BEARER_TOKEN" in err


@pytest.mark.parametrize("host", ["127.0.0.1", "127.0.0.2", "localhost", "LocalHost", "::1", "[::1]"])
def test_serve_binds_a_loopback_host_flag_without_a_token(host, monkeypatch):
    bound, _ = _serve_spies(monkeypatch)
    assert cli.main(["serve", "--host", host]) == 0
    assert bound == [host]


def test_serve_binds_a_non_loopback_host_flag_when_a_token_is_set(monkeypatch):
    """노출 모드다 (D7) — 토큰이 경계다."""
    bound, _ = _serve_spies(monkeypatch)
    monkeypatch.setenv("SILLOK_BEARER_TOKEN", "secret-token")
    assert cli.main(["serve", "--host", "0.0.0.0"]) == 0
    assert bound == ["0.0.0.0"]


# --- D80: 러너는 소유자로 돌고, 역할이 둘이면 Service 의 역할을 넣는다 -------------------------------------

APP = "postgresql://sillok_api:pw@127.0.0.1:1/sillok"
OWNER = "postgresql://sillok:pw@127.0.0.1:1/sillok"


def _runner_spies(monkeypatch):
    import anyio
    import uvicorn

    calls: list[tuple] = []
    monkeypatch.setattr(cli.migrations, "apply", lambda dsn, **kw: calls.append(("apply", dsn, kw)) or [])
    monkeypatch.setattr(cli.migrations, "grant_service", lambda owner, app: calls.append(("grant", owner, app)) or "r")
    monkeypatch.setattr(cli.migrations, "service_only", lambda dsn, *a: calls.append(("service_only?", dsn)) or False)
    monkeypatch.setattr(cli.migrations, "stamp", lambda dsn, v, **kw: calls.append(("stamp", dsn, kw)) or v)
    monkeypatch.setattr(uvicorn, "run", lambda *a, **kw: calls.append(("bind",)))
    monkeypatch.setattr(anyio, "run", lambda *a, **kw: calls.append(("stdio",)))
    monkeypatch.setenv("DATABASE_URL", APP)
    # `mcp` 는 자동 색인 스레드를 띄운다 (D90). 이 저장소의 체크아웃에는 `origin` 이 있어 그 스레드가 진짜 fetch 를 하고,
    # 끝나면 그때 가짜로 바뀌어 있는 다음 검사의 `service.ingest` 를 불렀다 (2026-12-22 macOS 러너 실측). 여기서는 끈다.
    monkeypatch.setenv("SILLOK_AUTO_INGEST", "0")
    return calls


@pytest.mark.parametrize(("command", "opened"), [("migrate", []), ("serve", [("bind",)]), ("mcp", [("stdio",)])])
def test_every_entry_point_migrates_as_the_owner_then_puts_the_service_role(command, opened, monkeypatch):
    calls = _runner_spies(monkeypatch)
    monkeypatch.setenv("SILLOK_MIGRATION_DATABASE_URL", OWNER)
    assert cli.main([command]) == 0
    assert calls == [
        ("apply", OWNER, {"name": "SILLOK_MIGRATION_DATABASE_URL"}),
        ("grant", OWNER, APP),
        ("stamp", OWNER, {"name": "SILLOK_MIGRATION_DATABASE_URL"}),  # D92 ② — 넣고 잰 뒤에 찍는다
        *opened,
    ]


@pytest.mark.parametrize(("command", "opened"), [("migrate", []), ("serve", [("bind",)]), ("mcp", [("stdio",)])])
def test_without_a_runner_dsn_one_role_does_everything(command, opened, monkeypatch):
    """역할 하나(호스트 실행의 기본)는 D80 이전과 같다 — 넣을 역할이 없다."""
    calls = _runner_spies(monkeypatch)
    assert cli.main([command]) == 0
    assert calls == [
        ("service_only?", APP),  # D92 ③ — 주인이면 적용한다
        ("apply", APP, {"name": "DATABASE_URL"}),
        ("stamp", APP, {"name": "DATABASE_URL"}),
        *opened,
    ]


@pytest.mark.parametrize(("command", "opened"), [("serve", [("bind",)]), ("mcp", [("stdio",)])])
def test_a_service_only_pc_checks_and_never_applies(command, opened, capsys, monkeypatch):
    """D92 ④ — 적용도 도장도 넣기도 하지 않고 잰 뒤 연다."""
    calls = _runner_spies(monkeypatch)
    monkeypatch.setattr(cli.migrations, "service_only", lambda dsn, *a: calls.append(("service_only?", dsn)) or True)
    monkeypatch.setattr(cli.migrations, "check_service_only", lambda dsn: calls.append(("check", dsn)) or 8)
    assert cli.main([command]) == 0
    assert calls == [("service_only?", APP), ("check", APP), *opened]
    assert "Service 전용" in capsys.readouterr().err


@pytest.mark.parametrize("command", ["serve", "mcp"])
def test_a_stale_stamp_stops_a_service_only_pc_before_it_opens(command, capsys, monkeypatch):
    calls = _runner_spies(monkeypatch)
    monkeypatch.setattr(cli.migrations, "service_only", lambda dsn, *a: True)

    def stale(dsn):
        raise cli.migrations.SchemaStale("이 DB 의 스키마 도장은 7 이고 이 판은 8 까지 필요하다. " + cli.migrations.MIGRATE_HINT)

    monkeypatch.setattr(cli.migrations, "check_service_only", stale)
    assert cli.main([command]) == 1
    assert calls == []
    assert "sillok migrate" in capsys.readouterr().err


@pytest.mark.parametrize("command", ["migrate", "serve", "mcp"])
@pytest.mark.parametrize("given", [None, "", "  "])
def test_the_owner_dsn_alone_never_makes_the_default_role(command, given, capsys, monkeypatch):
    """D97 ⑧. `DATABASE_URL` 이 없으면 D16 의 기본값(`sillok`/`sillok`)이 Service 의 DSN 이 되고, 러너가 그 로그인 역할을
    주인의 DB 에 커밋한 뒤에야 붙어 봤다 — 실패로 끝나도 역할은 남았다 (PR #170 리뷰 실측)."""
    monkeypatch.setenv("SILLOK_MIGRATION_DATABASE_URL", "postgresql://owner:o@db.example/sillok")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    if given is not None:
        monkeypatch.setenv("DATABASE_URL", given)
    for name in ("apply", "grant_service", "stamp", "service_only", "_connect"):
        monkeypatch.setattr(cli.migrations, name, lambda *a, **k: pytest.fail("DB 에 닿았다"))
    assert cli.main([command]) == 1
    assert "DATABASE_URL 이 없다" in capsys.readouterr().err


def test_migrate_on_a_service_only_pc_refuses_without_trying(capsys, monkeypatch):
    """D92 ⑤ — Service 의 역할로 DDL 을 시도하지 않는다. 할 일을 알린다."""
    calls = _runner_spies(monkeypatch)
    monkeypatch.setattr(cli.migrations, "service_only", lambda dsn, *a: True)
    monkeypatch.setattr(cli.migrations, "check_service_only", lambda dsn: calls.append(("check", dsn)) or 8)
    assert cli.main(["migrate"]) == 1
    assert calls == []
    assert "SILLOK_MIGRATION_DATABASE_URL" in capsys.readouterr().err


@pytest.mark.parametrize("command", ["migrate", "serve", "mcp"])
def test_a_refused_service_role_stops_every_entry_point_before_it_opens(command, capsys, monkeypatch):
    calls = _runner_spies(monkeypatch)
    monkeypatch.setenv("SILLOK_MIGRATION_DATABASE_URL", OWNER)

    def refuse(owner, app):
        raise cli.migrations.RoleRefused("DATABASE_URL 의 역할 'sillok' 이 superuser 다 — 손대지 않는다 (D80)")

    monkeypatch.setattr(cli.migrations, "grant_service", refuse)
    assert cli.main([command]) == 1
    assert ("bind",) not in calls and ("stdio",) not in calls
    assert "D80" in capsys.readouterr().err


@pytest.mark.parametrize("command", ["migrate", "serve", "mcp"])
def test_a_failed_migration_stops_every_entry_point_with_its_file_name(command, capsys, monkeypatch):
    """파일 하나가 실패하면 그 파일 이름과 가린 문구로 종료 코드 1 이다 — 트레이스백이 아니다.
    역할 하나 모드에서 `007` 이 역할을 만들지 못한 것이 이 길이다 (D80 리뷰 실측)."""
    calls = _runner_spies(monkeypatch)

    def fail(dsn, **kwargs):
        raise cli.migrations.MigrationFailed("007_service_role.sql 을 적용하지 못했다: permission denied to create role\n\tIs the server running? \x1b[2J (D17)")

    monkeypatch.setattr(cli.migrations, "apply", fail)
    assert cli.main([command]) == 1
    assert ("bind",) not in calls and ("stdio",) not in calls
    err = capsys.readouterr().err
    assert "007_service_role.sql" in err and "\x1b" not in err and "\n  Is the server" in err  # 서버의 말이 터미널을 움직이지 못한다
    assert len(err.splitlines()) == 2


def test_ingest_refuses_a_unc_workspace_before_it_resolves_or_reaches_the_db(capsys, monkeypatch):
    """D78 의 CLI 얼굴 — HTTP 본문과 같은 함수다 (D20). 종료 코드 1 과 같은 문구이고, 풀지도 DB 에 붙지도 않는다."""
    from sillok import service

    touched = []
    monkeypatch.setattr(service, "_real", lambda path: touched.append(path) or path)
    monkeypatch.setattr(service, "ingest", lambda *a, **k: touched.append(a) or {})
    monkeypatch.setenv("DATABASE_URL", "postgresql://sillok:secret@127.0.0.1:1/sillok")
    assert cli.main(["ingest", "--project", "t_cli", "--workspace", "\\.\\??\\UNC\\nohost\\share"]) == 1
    assert "workspace must not be a UNC or device path (D78)" in capsys.readouterr().err
    assert touched == []


def test_serve_leaves_sillok_host_from_the_environment_alone(monkeypatch):
    """컨테이너의 `api` 는 `SILLOK_HOST=0.0.0.0` 으로 뜨고 게시 주소를 보지 못한다 — D67 의 결론 그대로다."""
    bound, _ = _serve_spies(monkeypatch)
    monkeypatch.setenv("SILLOK_HOST", "0.0.0.0")
    assert cli.main(["serve"]) == 0
    assert bound == ["0.0.0.0"]


# --- stdio (D45). `sillok mcp` 는 지금까지 검사가 하나도 없었다 ----------------


def test_mcp_reports_a_dead_db_on_stderr_and_leaves_stdout_clean(capfd, monkeypatch):
    """**stdout 은 JSON-RPC 채널이다** (D45). 한 글자라도 새면 클라이언트가 파싱에 실패한다.

    닿지 못한 DB 는 세션을 끝내지 않는다 (D104) — 끝내면 망이 돌아와도 그 세션에는 도구가 없다.
    """
    import anyio

    opened = []
    monkeypatch.setattr(anyio, "run", lambda *a, **kw: opened.append(a))
    # 죽은 포트가 거절 대신 붙는 시한을 다 쓰는 PC 가 있다 — 그 시한과 도구를 먼저 여는 시한이 같아 어느 줄이 먼저인지 갈렸다.
    monkeypatch.setattr(cli, "START_LIMIT", 60)
    monkeypatch.setenv("DATABASE_URL", "postgresql://sillok:secret@127.0.0.1:1/sillok")
    assert cli.main(["mcp"]) == 0
    assert len(opened) == 1
    # `capfd` 다 — 파이썬의 print 뿐 아니라 임포트 중 fd 1 로 나가는 것까지 본다 (Grok 재검토).
    captured = capfd.readouterr()
    assert captured.out == ""  # 프로토콜 채널은 비어 있어야 한다
    assert "DB 에 붙을 수 없다" in captured.err
    assert "secret" not in captured.err  # 비밀은 어느 스트림에도 가지 않는다 (D21)


def test_error_logs_reach_stderr_with_the_traceback_and_never_stdout():
    """런북(`docs/operations.md`)은 `처리되지 않은` 예외 줄을 `api` 로그와 `sillok mcp` 의 stderr 에서 찾게 한다 (감사 F002).

    그 줄이 거기 닿는 것은 `main` 의 `logging.basicConfig` 덕이다. 로그 검사들(caplog)은 레코드만 보고
    핸들러는 보지 않아, 수준을 `CRITICAL` 로 올려 그 줄이 어디에도 닿지 않게 바꿔도 호스트 검사 전체가
    초록이었다 (2026-12-10 리뷰 주입). **새 프로세스에서 `main` 을 그대로 지난다** — pytest 가 루트 로거에
    단 핸들러가 `basicConfig` 를 아무 일도 안 하게 만들기 때문이다. 로거는 두 모듈의 것을 그대로 쓴다.
    """
    probe = (
        "import sys\n"
        "from sillok import api, cli, mcp_server, migrations\n"
        "def fake(dsn, **kw):\n"
        "    for mod in (api, mcp_server):\n"
        "        try:\n"
        "            raise RuntimeError('probe-' + mod.__name__)\n"
        "        except RuntimeError:\n"
        "            mod.log.exception('logged-by-' + mod.__name__)\n"
        "    return []\n"
        "migrations.apply = fake\n"
        "migrations.service_only = lambda *a, **k: False\n"
        "migrations.stamp = lambda *a, **k: 0\n"
        "sys.exit(cli.main(['migrate']))\n"
    )
    got = subprocess.run(
        [sys.executable, "-c", probe], capture_output=True, text=True, encoding="utf-8", check=True
    )
    for name in ("sillok.api", "sillok.mcp_server"):
        assert f"logged-by-{name}" in got.stderr, got.stderr
        assert f"RuntimeError: probe-{name}" in got.stderr  # 트레이스백까지 간다
        assert name not in got.stdout  # stdout 은 stdio 의 JSON-RPC 채널이다 (D45)


def test_mcp_does_not_import_the_server_until_it_runs():
    """`mcp` 의 무거운 임포트는 그 분기 안에 있다 (cli.py).

    모듈 최상단으로 올리면 `sillok migrate` 하나가 MCP SDK 전체를 끌고 온다.

    **이름 유무가 아니라 `sys.modules` 를 본다.** `from .mcp_server import build` 처럼
    별칭으로 올리면 속성 검사는 통과한다 (Grok 재검토). 새 프로세스에서 확인해야
    이 파일의 다른 검사가 이미 올려 둔 모듈에 속지 않는다.
    """
    probe = "import sillok.cli, sys; print(int(any(m.endswith('mcp_server') or m == 'anyio' for m in sys.modules)))"
    out = subprocess.run(
        [sys.executable, "-c", probe],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    assert out == "0", f"cli 를 임포트하는 것만으로 MCP 쪽이 올라왔다: {out}"


# --- 순서 가드의 CLI 얼굴 (D89 ③ · ④) ----------------------------------------


def _ingest_env(monkeypatch, tmp_path):
    monkeypatch.setenv("SILLOK_WORKSPACE", str(tmp_path))
    monkeypatch.setenv("DATABASE_URL", "postgresql://sillok:secret@127.0.0.1:1/sillok")
    monkeypatch.setenv("SILLOK_PROJECT", "t_cli")


def test_cli_skipped_exits_zero_with_reason_line(capsys, monkeypatch, tmp_path):
    """건너뜀은 실패가 아니다 — 사유를 stderr 한 줄에 쓰고 0 으로 끝난다. run 이 없으니 사유를 DB 에서 읽지 않는다."""
    from sillok import service

    _ingest_env(monkeypatch, tmp_path)
    skipped = {
        "run_id": None, "project": "t_cli", "status": "skipped", "skip_reason": "behind", "commit_sha": "a" * 40,
        "files_seen": 0, "files_changed": 0, "files_deleted": 0, "files_failed": 0, "chunks_upserted": 0, "skipped": [], "failed": [],
    }
    monkeypatch.setattr(service, "ingest", lambda *a, **k: skipped)
    monkeypatch.setattr(service, "ingest_run_error", lambda *a, **k: pytest.fail("run 이 없는데 사유를 읽었다"))
    assert cli.main(["ingest"]) == 0
    out, err = capsys.readouterr()
    assert out == ""
    assert len(err.splitlines()) == 1 and "behind" in err and "a" * 12 in err


@pytest.mark.parametrize(("argv", "force"), [(["ingest"], False), (["ingest", "--force"], True)])
def test_cli_force_reaches_the_service(monkeypatch, tmp_path, argv, force):
    """`--force` 는 HTTP 의 `force: true` 와 같은 손잡이다 (D89 ④ · D20). 손으로 부른 ingest 는 자동 색인이 아니다."""
    from sillok import service

    _ingest_env(monkeypatch, tmp_path)
    seen = {}

    def fake(*args, **kwargs):
        seen.update(kwargs)
        return {"run_id": 1, "status": "ok", "files_seen": 1, "files_changed": 0, "files_deleted": 0, "files_failed": 0,
                "chunks_upserted": 0, "skipped": [], "failed": []}

    monkeypatch.setattr(service, "ingest", fake)
    assert cli.main(argv) == 0
    assert (seen.get("force"), seen.get("auto", False)) == (force, False)


@pytest.mark.parametrize(
    ("reason", "wanted", "unwanted"),
    [
        ("unknown-base", "git fetch", None),
        ("diverged", "--force", "git fetch"),
        ("behind", None, "--force"),
        ("outdated-software", None, "--force"),
        ("other-origin", "SILLOK_PROJECT", None),
        ("other-origin", "git fetch", None),
    ],
)
def test_cli_skip_hint_never_offers_force_where_it_rolls_the_index_back(capsys, monkeypatch, tmp_path, reason, wanted, unwanted):
    """`unknown-base` 는 대개 fetch 하지 않은 PC 다 — 거기서 `--force` 는 공유 색인을 옛 커밋으로 되돌린다.
    `--force` 는 의도한 재작성(`diverged`)에만 권한다 (PR #163 5라운드 리뷰)."""
    from sillok import service

    _ingest_env(monkeypatch, tmp_path)
    skipped = {
        "run_id": None, "project": "t_cli", "status": "skipped", "skip_reason": reason, "commit_sha": "b" * 40,
        "files_seen": 0, "files_changed": 0, "files_deleted": 0, "files_failed": 0, "chunks_upserted": 0, "skipped": [], "failed": [],
    }
    monkeypatch.setattr(service, "ingest", lambda *a, **k: skipped)
    assert cli.main(["ingest"]) == 0
    err = capsys.readouterr().err
    assert len(err.splitlines()) == 1 and reason in err
    if wanted:
        assert wanted in err
    if unwanted:
        assert unwanted not in err
    if reason == "other-origin":
        assert err.index("origin 을 새 주소로") < err.index("git fetch")
    if "--force" in err and "git fetch" in err:
        # 받아 오지 않은 PC 의 force 는 되돌림이다 — fetch 가 먼저 나온다 (D89 대가).
        assert err.index("git fetch") < err.index("--force")


@pytest.mark.parametrize("error", ["UndefinedTable", "UndefinedColumn"])
def test_ingest_on_an_old_schema_says_what_to_do(capsys, monkeypatch, tmp_path, error):
    """없는 표·컬럼에 걸렸고 도장이 낮으면 마지막 줄이 할 일이다 (D32) — 트레이스백이 아니다."""
    import psycopg

    from sillok import service

    _ingest_env(monkeypatch, tmp_path)

    def broken(*a, **k):
        raise getattr(psycopg.errors, error)("does not exist")

    monkeypatch.setattr(service, "ingest", broken)
    monkeypatch.setattr(cli.migrations, "upgrade_needed", lambda dsn: "도장이 낮다. `sillok migrate`")
    assert cli.main(["ingest"]) == 1
    assert capsys.readouterr().err.splitlines() == ["도장이 낮다. `sillok migrate`"]
    # 도장이 맞거나 읽지 못했으면 우리 결함이다 — 가리지 않는다.
    monkeypatch.setattr(cli.migrations, "upgrade_needed", lambda dsn: None)
    with pytest.raises(getattr(psycopg.errors, error)):
        cli.main(["ingest"])


def test_an_unreadable_stamp_leaves_the_first_error_alone(monkeypatch):
    """도장이나 이 판의 번호를 읽지 못하면 할 말이 없다 — 처음 난 오류를 다른 오류로 바꾸지 않는다."""
    dead = "postgresql://sillok:secret@127.0.0.1:1/sillok"
    assert cli.migrations.upgrade_needed(dead) is None

    def missing(*a, **k):
        raise FileNotFoundError("migrations/ 가 없다")

    monkeypatch.setattr(cli.migrations, "_connect", missing)
    assert cli.migrations.upgrade_needed(dead) is None


# --- 늦게 붙는 DB (D104) ------------------------------------------------------------------------------------


@pytest.mark.parametrize("dsn", ["postgresql+psycopg://sillok:secret@127.0.0.1:1/sillok", "postgresql://u.ref:secret@x.pooler.supabase.com:6543/postgres"])
def test_a_dsn_that_can_never_connect_still_stops_mcp(dsn, capsys, monkeypatch):
    """읽을 수 없는 DSN 과 트랜잭션 모드 포트는 기다려도 되지 않는다."""
    import anyio

    monkeypatch.setattr(anyio, "run", lambda *a, **kw: pytest.fail("열었다"))
    monkeypatch.setenv("DATABASE_URL", dsn)
    assert cli.main(["mcp"]) == 1
    assert "secret" not in capsys.readouterr().err


def test_serve_still_stops_when_the_db_is_dead(monkeypatch):
    """HTTP 는 감독자가 다시 띄운다 — 열어 두면 컨테이너가 건강해 보인다."""
    import uvicorn

    monkeypatch.setattr(uvicorn, "run", lambda *a, **kw: pytest.fail("열었다"))
    monkeypatch.setenv("DATABASE_URL", "postgresql://sillok:secret@127.0.0.1:1/sillok")
    assert cli.main(["serve"]) == 1


def _unreachable():
    raise cli.migrations.Unreachable("DB 에 붙을 수 없다")


def test_ready_asks_again_until_the_db_answers_and_then_never(capsys):
    from sillok import service

    answers = [_unreachable, _unreachable, lambda: None]
    ready = cli._Ready(lambda: answers.pop(0)())
    ready.start()
    with pytest.raises(service.Unavailable, match="nothing was written"):
        ready()
    ready()
    ready()  # 넷째 답은 없다 — 다시 물으면 여기서 IndexError 다
    assert answers == [] and "D104" in capsys.readouterr().err


def test_ready_ends_the_process_when_the_db_refuses_later(capsys, monkeypatch):
    """닿고 나서 거절당하면 시작 때와 같다. `sys.exit` 는 도구가 도는 스레드만 끝내므로 쓰지 않는다."""

    def stale():
        raise cli.migrations.SchemaStale("도장이 낡았다")

    answers = [_unreachable, stale]
    ready = cli._Ready(lambda: answers.pop(0)())
    ready.start()

    class Ended(BaseException):
        pass

    codes = []

    def end(code):
        codes.append(code)
        raise Ended

    monkeypatch.setattr(cli.os, "_exit", end)
    with pytest.raises(Ended):
        ready()
    assert codes == [1] and "도장이 낡았다" in capsys.readouterr().err


def test_calls_that_waited_in_line_share_one_failed_attempt():
    """붙는 시한은 열 초다. 줄 선 호출마다 다시 붙으면 넷째 도구의 답이 마흔 초 뒤에 온다."""
    import threading
    import time

    from sillok import service

    tries, entered = [], threading.Event()

    def slow():
        tries.append(1)
        entered.set()
        time.sleep(0.5)
        _unreachable()

    ready = cli._Ready(slow)
    got = []

    def call():
        try:
            ready()
        except service.Unavailable:
            got.append(1)

    first = threading.Thread(target=call)
    first.start()
    entered.wait(10)
    rest = [threading.Thread(target=call) for _ in range(3)]
    for t in rest:
        t.start()
    for t in [first, *rest]:
        t.join(20)
    assert (len(tries), len(got)) == (1, 4)


def test_a_slow_check_does_not_keep_the_tools_from_opening(capsys, monkeypatch):
    """Claude Code 는 30초 안에 답하지 않는 서버를 그 세션에서 버린다. 부른 도구는 뒤에서 도는 확인의 결과를 쓴다."""
    import threading

    go, tries = threading.Event(), []
    monkeypatch.setattr(cli, "START_LIMIT", 0.2)
    ready = cli._Ready(lambda: tries.append(1) or go.wait(20))
    ready.start()  # 돌아온다 — 확인은 아직 돈다
    assert not go.is_set() and "D104" in capsys.readouterr().err
    done = []
    call = threading.Thread(target=lambda: done.append(ready()))
    call.start()
    call.join(0.3)
    assert done == []  # 확인 전에는 어느 도구도 DB 를 보지 않는다
    go.set()
    call.join(20)
    assert (done, tries) == ([None], [1])


@pytest.mark.parametrize("why", [cli.migrations.SchemaStale("도장이 낡았다"), FileNotFoundError("파일이 없다")])
def test_a_refusal_after_the_tools_opened_ends_the_process(why, capsys, monkeypatch):
    import threading

    go, codes, ended = threading.Event(), [], threading.Event()

    def refuse():
        go.wait(20)
        raise why

    monkeypatch.setattr(cli, "START_LIMIT", 0.1)
    monkeypatch.setattr(cli.os, "_exit", lambda code: codes.append(code) or ended.set())
    ready = cli._Ready(refuse)
    ready.start()
    assert codes == []
    go.set()
    assert ended.wait(20)
    assert codes == [1] and str(why) in capsys.readouterr().err


def test_a_refusal_before_the_tools_open_is_raised_where_it_was():
    ready = cli._Ready(lambda: (_ for _ in ()).throw(cli.migrations.SchemaStale("도장이 낡았다")))
    with pytest.raises(cli.migrations.SchemaStale):
        ready.start()


def test_an_unexpected_failure_before_the_tools_open_is_raised_too():
    """거절만 올리고 나머지를 삼키면 깨진 설치가 도구를 연 채 모든 호출에 `INTERNAL` 을 답한다."""

    def broken():
        raise ValueError("규약 밖 파일 이름")

    with pytest.raises(ValueError):
        cli._Ready(broken).start()


def test_an_unexpected_failure_after_the_tools_opened_is_logged_and_shared(monkeypatch, caplog):
    import threading

    from sillok import service

    go, tries = threading.Event(), []

    def broken():
        tries.append(1)
        go.wait(20)
        raise ValueError("뜻밖의 것")

    monkeypatch.setattr(cli, "START_LIMIT", 0.1)
    monkeypatch.setattr(cli.os, "_exit", lambda code: pytest.fail("끝냈다"))
    ready = cli._Ready(broken)
    ready.start()
    got = []

    def call():
        try:
            ready()
        except service.Unavailable:
            got.append(1)

    waiting = threading.Thread(target=call)
    waiting.start()
    waiting.join(0.3)
    go.set()
    waiting.join(20)
    assert (got, tries) == ([1], [1]) and "뜻밖의 것" in caplog.text


def test_the_tools_open_before_claude_code_gives_up():
    """30초에 서버를 버린다. uv 가 뜨는 시간이 그 안에 같이 든다 (D104 ①)."""
    assert cli.START_LIMIT <= 15


def test_a_closed_stderr_does_not_keep_a_refused_process_alive(monkeypatch):
    codes = []

    class Ended(BaseException):
        pass

    def end(code):
        codes.append(code)
        raise Ended

    def closed(exc):
        raise OSError("stderr 가 닫혔다")

    monkeypatch.setattr(cli.os, "_exit", end)
    monkeypatch.setattr(cli, "_print_failure", closed)
    with pytest.raises(Ended):
        cli._stop(cli.migrations.SchemaStale("도장"))
    assert codes == [1]


def test_a_closed_stderr_does_not_lock_the_tools(monkeypatch, tmp_path):
    """클라이언트가 stderr 를 닫아도 확인은 성공하고 한 번으로 끝나며 자동 색인이 뜬다 (D104 ②)."""
    import io

    import anyio

    from sillok import autoingest, mcp_server, service

    class Closed(io.TextIOBase):
        def write(self, text):
            raise OSError(22, "읽는 끝이 닫혔다")

    tries, asked, started = [], [], []

    def migrate(cfg):
        tries.append(1)
        if len(tries) < 3:
            raise cli.migrations.Unreachable("닿지 못했다")
        return "넷"

    async def stdio():
        pass

    def build(cfg, ready):
        for _ in range(3):
            try:
                ready()
                asked.append("ok")
            except service.Unavailable:
                asked.append("unavailable")
        return type("S", (), {"run_stdio_async": staticmethod(stdio)})

    monkeypatch.setattr(cli, "_migrate", migrate)
    monkeypatch.setattr(mcp_server, "build", build)
    monkeypatch.setattr(autoingest, "start", lambda *a: started.append(1))
    monkeypatch.setattr(anyio, "run", lambda f: None)
    monkeypatch.setenv("DATABASE_URL", "postgresql://u@127.0.0.1/x")
    monkeypatch.setenv("SILLOK_WORKSPACE", str(tmp_path))
    monkeypatch.setattr(cli.sys, "stderr", Closed())
    assert cli.main(["mcp"]) == 0
    assert (asked, len(tries), started) == (["unavailable", "ok", "ok"], 3, [1])


def test_a_missing_stderr_does_not_send_the_line_to_stdout(monkeypatch, capfd):
    """fd 2 가 닫힌 채로 뜨면 `sys.stderr` 가 None 이고 `print(file=None)` 은 프로토콜 채널에 쓴다 (D45)."""
    from sillok import autoingest

    monkeypatch.setattr(autoingest, "run_once", lambda *a: "색인한 줄")
    monkeypatch.setattr(cli.sys, "stderr", None)
    cli.say("사유")
    cli._print_failure(RuntimeError("까닭"))
    autoingest._report(None, "R", "t")
    assert capfd.readouterr().out == ""


def test_autoingest_notices_do_not_fail_on_a_closed_stderr(monkeypatch, tmp_path):
    """켜지지 않은 까닭을 말하는 줄이 확인을 실패로 만들지 않는다."""
    from sillok import autoingest, config

    closed = open(os.devnull, "w")
    closed.close()
    monkeypatch.setenv("DATABASE_URL", "postgresql://u@127.0.0.1/x")
    monkeypatch.setenv("SILLOK_WORKSPACE", str(tmp_path))
    cfg = config.load()
    monkeypatch.setattr(cli.sys, "stderr", closed)
    assert autoingest.start(cfg, None, "t") is None
    assert autoingest.start(cfg, str(tmp_path), None) is None


def test_a_certificate_path_libpq_cannot_open_stops_mcp(monkeypatch, capsys):
    """소켓을 열기 전의 거절이다 — 도구를 열면 사용자는 망을 기다린다 (D95 ④)."""
    import anyio
    import psycopg

    def refuse():
        raise psycopg.OperationalError("동봉한 인증서의 경로에 ASCII 밖 글자가 있다")

    for name in ("PGSSLMODE", "PGSSLROOTCERT"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(cli.migrations, "root_ca_path", refuse)
    monkeypatch.setattr(anyio, "run", lambda *a, **kw: pytest.fail("열었다"))
    monkeypatch.setenv("DATABASE_URL", "postgresql://u.ref:secret@x.pooler.supabase.com:5432/postgres")
    assert cli.main(["mcp"]) == 1
    err = capsys.readouterr().err
    assert "인증서" in err and "secret" not in err


def test_a_missing_bundled_certificate_stops_mcp(monkeypatch, capsys, tmp_path):
    """설치 폴더가 망가진 것이다 — libpq 까지 가면 DB 에 닿지 못한 것으로 보인다 (D104 ①)."""
    import anyio

    for name in ("PGSSLMODE", "PGSSLROOTCERT"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(cli.migrations, "SUPABASE_ROOT_CA", tmp_path / "gone.crt")
    monkeypatch.setattr(cli.migrations.psycopg, "connect", lambda *a, **kw: pytest.fail("붙으려 했다"))
    monkeypatch.setattr(anyio, "run", lambda *a, **kw: pytest.fail("열었다"))
    monkeypatch.setenv("DATABASE_URL", "postgresql://u.ref:secret@x.pooler.supabase.com:5432/postgres")
    assert cli.main(["mcp"]) == 1
    err = capsys.readouterr().err
    assert "gone.crt" in err and "secret" not in err


def test_version_says_what_differs_between_pcs(capsys):
    from sillok import service

    with pytest.raises(SystemExit) as done:
        cli.main(["--version"])
    assert done.value.code == 0
    line = capsys.readouterr().out
    own = service.software()
    assert f"규칙 {own['rules_version']}" in line and f"스키마 {own['schema_version']}" in line
    assert str(Path(cli.__file__).resolve().parent) in line
