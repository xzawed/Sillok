"""세션 시작 자동 색인 (D90 ① ②). DB 없이 도는 검사다 — DB 를 거치는 것은 `test_autoingest_db.py`.

**stdio 를 먼저 섬긴다**가 이 기능의 계약이다. 그래서 `sillok mcp` 를 실제 자식 프로세스로 띄워
`initialize`·`tools/list` 가 자동 색인과 무관하게 답하는지 본다 (마이그레이션만 갈아 끼운다 — DB 가 없다).
"""

from __future__ import annotations

import json
import os
import queue
import shutil
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from sillok import autoingest, config, gitsource, service

import gitrepo

DEAD_DSN = "postgresql://sillok:secret-pw@127.0.0.1:1/sillok"


def _cfg(**env: str) -> config.Config:
    return config.load({"DATABASE_URL": DEAD_DSN, **env})


def _run(**over):
    base = {"run_id": 7, "project": "t_auto", "status": "ok", "commit_sha": "c" * 40,
            "files_seen": 3, "files_changed": 1, "files_deleted": 0, "files_failed": 0, "chunks_upserted": 2, "skipped": [], "failed": []}
    return {**base, **over}


# --- 켜지는 조건 (D90 ② ③ ④) -------------------------------------------------------------


def test_autoingest_off_outside_repo():
    assert autoingest.start(_cfg(), None, "t_auto") is None


def test_autoingest_off_without_label(tmp_path):
    assert autoingest.start(_cfg(), str(tmp_path), None) is None


@pytest.mark.parametrize("value", ["0"])
def test_autoingest_off_by_env(tmp_path, monkeypatch, value):
    called = []
    monkeypatch.setattr(autoingest, "run_once", lambda *a: called.append(a) or "x")
    assert autoingest.start(_cfg(SILLOK_AUTO_INGEST=value), str(tmp_path), "t_auto") is None
    assert called == []


def test_start_runs_once_on_a_daemon_thread_and_writes_one_stderr_line(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(autoingest, "run_once", lambda cfg, root, project: f"한 줄 {project}")
    thread = autoingest.start(_cfg(), str(tmp_path), "t_auto")
    assert thread is not None and thread.daemon
    thread.join(10)
    captured = capsys.readouterr()
    assert captured.out == ""  # stdout 은 JSON-RPC 채널이다 (D45)
    assert captured.err == "한 줄 t_auto\n"


# --- run_once: 한 줄을 돌려주고 예외를 올리지 않는다 (D90 ①) ------------------------------------


@pytest.fixture
def no_git(monkeypatch):
    """fetch·origin 판정을 갈아 끼운다. 부른 것을 적는다."""
    calls = []
    monkeypatch.setattr(gitsource, "has_origin", lambda root: True)
    monkeypatch.setattr(gitsource, "is_shallow", lambda root: False)
    monkeypatch.setattr(gitsource, "fetch", lambda root, timeout=gitsource.FETCH_TIMEOUT: calls.append(root) or True)
    return calls


def test_run_once_fetches_then_ingests_with_auto(no_git, monkeypatch):
    seen = {}

    def ingest(dsn, project, workspace, *, force=False, auto=False):
        seen.update(dsn=dsn, project=project, workspace=workspace, force=force, auto=auto, fetched=list(no_git))
        return _run()

    monkeypatch.setattr(service, "ingest", ingest)
    line = autoingest.run_once(_cfg(), "R", "t_auto")
    assert seen == {"dsn": DEAD_DSN, "project": "t_auto", "workspace": "R", "force": False, "auto": True,
                    "fetched": ["R"]}
    assert "\n" not in line and "run 7 ok" in line and "D90" in line


def test_run_once_does_not_fetch_without_origin(no_git, monkeypatch):
    monkeypatch.setattr(gitsource, "has_origin", lambda root: False)
    monkeypatch.setattr(service, "ingest", lambda *a, **k: _run())
    line = autoingest.run_once(_cfg(), "R", "t_auto")
    assert no_git == [] and "fetch" not in line


def test_run_once_goes_on_after_a_failed_fetch(no_git, monkeypatch):
    monkeypatch.setattr(gitsource, "fetch", lambda root, timeout=gitsource.FETCH_TIMEOUT: False)
    monkeypatch.setattr(service, "ingest", lambda *a, **k: _run())
    line = autoingest.run_once(_cfg(), "R", "t_auto")
    assert "run 7 ok" in line and "fetch" in line


def test_run_once_names_the_setting_that_stopped_the_fetch(no_git, monkeypatch):
    def refuse(root):
        raise gitsource.FetchRefused("저장소 설정 core.sshcommand (D99)")

    monkeypatch.setattr(gitsource, "fetch", refuse)
    monkeypatch.setattr(service, "ingest", lambda *a, **k: _run())
    line = autoingest.run_once(_cfg(), "R", "t_auto")
    assert "run 7 ok" in line and "core.sshcommand" in line and "git fetch" in line and "\n" not in line


def test_run_once_swallows_ingest_locked(no_git, monkeypatch):
    def locked(*a, **k):
        raise service.IngestLocked(service.LOCKED_MESSAGE)

    monkeypatch.setattr(service, "ingest", locked)
    line = autoingest.run_once(_cfg(), "R", "t_auto")
    assert "locked" in line and "\n" not in line


@pytest.mark.parametrize("reason", ["behind", "up-to-date", "diverged", "unknown-base", "outdated-software", "other-origin"])
def test_run_once_reports_skip_reason(no_git, monkeypatch, reason):
    monkeypatch.setattr(service, "ingest", lambda *a, **k: _run(
        run_id=None, status="skipped", skip_reason=reason, files_seen=0, files_changed=0, chunks_upserted=0))
    line = autoingest.run_once(_cfg(), "R", "t_auto")
    assert f"({reason})" in line and ("c" * 12) in line and "\n" not in line


def test_run_once_reports_a_failed_run_with_its_reason(no_git, monkeypatch):
    monkeypatch.setattr(service, "ingest", lambda *a, **k: _run(status="failed"))
    monkeypatch.setattr(service, "ingest_run_error", lambda dsn, run_id: "docs/x.md: 사유\x1b[31m")
    line = autoingest.run_once(_cfg(), "R", "t_auto")
    assert "run 7 failed" in line and "사유" in line and "\x1b" not in line and "\n" not in line


def test_run_once_never_raises_and_never_prints_the_dsn(no_git, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError(f"connection to {DEAD_DSN} failed\nsecond line")

    monkeypatch.setattr(service, "ingest", boom)
    line = autoingest.run_once(_cfg(), "R", "t_auto")
    assert "secret-pw" not in line and "\n" not in line and "RuntimeError" in line


def test_shallow_diverged_points_at_unshallow(no_git, monkeypatch):
    """얕은 클론은 앞으로 간 커밋도 `diverged` 다 (D88 대가) — 세션마다 같은 줄이 나오지 않게 길을 적는다."""
    monkeypatch.setattr(gitsource, "is_shallow", lambda root: True)
    monkeypatch.setattr(service, "ingest", lambda *a, **k: _run(run_id=None, status="skipped", skip_reason="diverged"))
    line = autoingest.run_once(_cfg(), "R", "t_auto")
    assert "--unshallow" in line
    assert line.index("--unshallow") < line.index("--force")


def test_a_big_tree_says_how_big_and_what_to_do(no_git, monkeypatch):
    monkeypatch.setattr(service, "ingest", lambda *a, **k: _run(run_id=None, status="skipped", skip_reason="too-big", document_bytes=20_000_001, measured=True))
    line = autoingest.run_once(_cfg(), "R", "t_auto")
    assert "(too-big)" in line and "실리는 크기가 20,000,001" in line and "20,000,000" in line and "sillok ingest" in line and "--force" not in line


def test_a_total_of_file_sizes_is_not_called_the_stored_size(no_git, monkeypatch):
    monkeypatch.setattr(service, "ingest", lambda *a, **k: _run(run_id=None, status="skipped", skip_reason="too-big", document_bytes=21_000_000, measured=False))
    line = autoingest.run_once(_cfg(), "R", "t_auto")
    assert "문서 파일만 21,000,000" in line and "재지 않았다" in line and "실리는 크기가" not in line


def test_unknown_base_never_offers_force_before_fetch(no_git, monkeypatch):
    monkeypatch.setattr(service, "ingest", lambda *a, **k: _run(run_id=None, status="skipped", skip_reason="unknown-base"))
    line = autoingest.run_once(_cfg(), "R", "t_auto")
    assert line.index("git fetch") < line.index("--force")


# --- fetch 는 터미널을 잡지 않는다 (D88 ⑥) -------------------------------------------------------


def test_fetch_never_reaches_the_terminal(monkeypatch):
    """ssh 는 표준 입력이 닫혀도 `/dev/tty` 를 직접 열어 암호를 묻는다 — 사용자의 터미널에 프롬프트가 뜨고
    키 입력을 가로챈다. POSIX 에서는 새 세션으로 띄워 제어 터미널을 떼고, Windows 에서는 콘솔을 만들지 않는다."""
    seen = {}

    class Spy:
        def __init__(self, args, **kwargs):
            seen.update(kwargs)
            self.pid = 0

        def wait(self, timeout=None):
            return 0

    monkeypatch.setattr(gitsource, "_check_fetch", lambda root, timeout: None)
    monkeypatch.setattr(gitsource, "_follow_head", lambda root, timeout: None)
    monkeypatch.setattr(gitsource.subprocess, "Popen", Spy)
    assert gitsource.fetch("R") is True
    assert seen["stdin"] is subprocess.DEVNULL
    if sys.platform == "win32":
        assert seen["creationflags"] & subprocess.CREATE_NO_WINDOW
    else:
        assert seen["start_new_session"] is True


def test_is_shallow_reads_the_repository(tmp_path):
    src = tmp_path / "src"
    gitrepo.commit_all(src, "a")
    gitrepo.commit_all(src, "b")
    assert gitsource.is_shallow(str(src)) is False
    clone = tmp_path / "clone"
    subprocess.run(["git", "clone", "-q", "--depth", "1", src.as_uri(), str(clone)], check=True, capture_output=True)
    assert gitsource.is_shallow(str(clone)) is True
    assert gitsource.is_shallow(str(tmp_path / "nowhere")) is False


def test_has_origin(tmp_path):
    gitrepo.commit_all(tmp_path)
    assert gitsource.has_origin(str(tmp_path)) is False
    gitrepo.set_origin(tmp_path, "https://example.invalid/x.git")
    assert gitsource.has_origin(str(tmp_path)) is True


# --- 실제 `sillok mcp` (D90 ①: 도구는 자동 색인과 무관하게 응답한다) ----------------------------------

_CHILD = (
    "import sys\n"
    "from sillok import cli, migrations\n"
    "migrations.apply = lambda *a, **k: []\n"
    "migrations.service_only = lambda *a, **k: False\n"
    "migrations.stamp = lambda *a, **k: 0\n"
    "sys.exit(cli.main(['mcp']))\n"
)

_INIT = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
    "protocolVersion": "2025-11-25", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}}
_INITIALIZED = {"jsonrpc": "2.0", "method": "notifications/initialized"}
_LIST = {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}


class _Child:
    def __init__(self, workspace: Path, env: dict[str, str], code: str = _CHILD):
        full = {k: v for k, v in os.environ.items() if not k.startswith(("SILLOK_", "GIT_"))}
        full.update({"DATABASE_URL": DEAD_DSN, "SILLOK_WORKSPACE": str(workspace), "PYTHONIOENCODING": "utf-8"}, **env)
        self.proc = subprocess.Popen(
            [sys.executable, "-c", code], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            env=full, cwd=str(workspace),
        )
        self.out: queue.Queue[bytes] = queue.Queue()
        self.err: list[str] = []
        threading.Thread(target=lambda: [self.out.put(x) for x in self.proc.stdout], daemon=True).start()
        threading.Thread(
            target=lambda: [self.err.append(x.decode("utf-8", "replace")) for x in self.proc.stderr], daemon=True
        ).start()

    def send(self, msg: dict) -> None:
        self.proc.stdin.write((json.dumps(msg) + "\n").encode())
        self.proc.stdin.flush()

    def reply(self, timeout: float) -> dict:
        return json.loads(self.out.get(timeout=timeout))  # JSON 이 아닌 줄은 D45 위반이다

    def auto_lines(self) -> list[str]:
        return [x for x in self.err if "자동 색인" in x]

    def wait_auto_line(self, timeout: float) -> str:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self.auto_lines():
                return self.auto_lines()[0]
            time.sleep(0.05)
        raise AssertionError(f"자동 색인 줄이 오지 않았다: {''.join(self.err)}")

    def close(self) -> None:
        try:
            self.proc.stdin.close()
            self.proc.wait(timeout=60)
        finally:
            if self.proc.poll() is None:
                self.proc.kill()


def _handshake(child: _Child, timeout: float) -> list[str]:
    child.send(_INIT)
    assert child.reply(timeout)["result"]["serverInfo"]["name"]
    child.send(_INITIALIZED)
    child.send(_LIST)
    return [t["name"] for t in child.reply(timeout)["result"]["tools"]]


def _path_without_git() -> str:
    keep = [os.path.dirname(sys.executable)]
    if sys.platform == "win32":
        keep.append(os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32"))
    else:
        keep += ["/usr/bin/env-not-here"]
    path = os.pathsep.join(keep)
    assert shutil.which("git", path=path) is None, path
    return path


def test_mcp_serves_tools_when_autoingest_fails(tmp_path):
    gitrepo.commit_all(tmp_path)
    child = _Child(tmp_path, {"PATH": _path_without_git(), "SILLOK_PROJECT": "t_auto"})
    try:
        assert "search_docs" in _handshake(child, 120)
        line = child.wait_auto_line(30)
    finally:
        child.close()
    assert "꺼짐" in line and "D90" in line
    assert "PATH 에 git 이 있어야 한다" in line  # 저장소가 아니라는 말과 섞지 않는다 (D103 ②)
    assert len(child.auto_lines()) == 1


def test_mcp_startup_not_blocked_by_fetch(tmp_path):
    """원격이 답하지 않아도 `initialize` 가 fetch 를 기다리지 않는다 (D90 ①).

    벽시계 상한 대신 **순서**로 잰다 — 답이 왔을 때 자동 색인 줄은 아직 없어야 하고(fetch 가 매달려 있다),
    원격을 끊으면 그 줄이 와야 한다. 앞의 것만 보면 자동 색인이 아예 없는 코드도 통과한다.
    """
    hang = socket.socket()
    hang.bind(("127.0.0.1", 0))
    hang.listen(8)  # 연결은 받되 아무 말도 하지 않는다 — git 의 HTTP 요청이 매달린다
    gitrepo.commit_all(tmp_path)
    gitrepo.set_origin(tmp_path, f"http://127.0.0.1:{hang.getsockname()[1]}/x.git")
    # 평문 http 는 D99 ② 가 닫았다 — 열어 두지 않으면 fetch 가 바로 끝나 아무것도 매달리지 않는다
    child = _Child(tmp_path, {"SILLOK_PROJECT": "t_auto", "GIT_ALLOW_PROTOCOL": "http"})
    try:
        started = time.monotonic()
        assert "search_docs" in _handshake(child, 120)
        assert child.auto_lines() == [], child.err
        assert time.monotonic() - started < gitsource.FETCH_TIMEOUT
        hang.settimeout(gitsource.FETCH_TIMEOUT)
        hang.accept()[0].close()  # 전제 — fetch 가 정말 이 원격까지 왔다
        hang.close()  # 원격을 끊는다 — fetch 가 끝나고 색인이 (DB 가 없어) 실패한다
        line = child.wait_auto_line(gitsource.FETCH_TIMEOUT + 30)
    finally:
        hang.close()
        child.close()
    assert "D90" in line and "secret-pw" not in "".join(child.err)


@pytest.mark.parametrize("path", ["//server/share", "\\\\server\\share", "\\\\?\\C:\\x"])
def test_the_reason_never_hands_a_network_path_to_git(monkeypatch, path):
    """까닭을 묻는 자리도 공유 폴더를 git 에 넘기지 않는다 (D78 · D103 ②)."""
    monkeypatch.setattr(gitsource, "closed_reason", lambda *a, **kw: pytest.fail("git 을 불렀다"))
    assert service.closed_reason(path) == service.UNC_WORKSPACE_MESSAGE


def test_the_closed_line_says_why_and_shows_git_s_own_words(tmp_path, monkeypatch, capsys):
    """이 PC 의 stderr 에는 git 의 줄도 찍는다 — 경로가 있어야 어느 폴더인지 안다 (D103 ②)."""
    gitrepo.commit_all(tmp_path)
    (tmp_path / ".git" / "config").write_text("[broken\n", encoding="utf-8")
    assert autoingest.start(_cfg(SILLOK_WORKSPACE=str(tmp_path)), None, None) is None
    line = capsys.readouterr().err
    assert "꺼짐" in line and "git status" in line and "bad config" in line


def test_the_closed_line_is_about_how_the_background_opens_it(tmp_path):
    """자동으로 도는 자리는 bare 저장소를 저절로 열지 않는다 (D99 ④). 까닭도 그 앞머리로 물어야 나온다."""
    subprocess.run(["git", "init", "-q", "--bare", str(tmp_path / "b")], check=True)
    assert gitsource.closed_reason(str(tmp_path / "b")) is None
    assert "bare" in service.closed_reason(str(tmp_path / "b"))


_REFUSED_LATER = (
    "import sys\n"
    "from sillok import cli, migrations\n"
    "answers = [migrations.Unreachable('아직 없다'), migrations.SchemaStale('도장이 낡았다')]\n"
    "def service_only(*a, **k):\n"
    "    raise answers.pop(0)\n"
    "migrations.service_only = service_only\n"
    "sys.exit(cli.main(['mcp']))\n"
)


def test_a_late_refusal_ends_the_real_process(tmp_path):
    """도구는 스레드에서 돈다 — 거기서 `sys.exit` 를 부르면 프로세스가 남아 답 없는 도구를 계속 연다 (D104 ③)."""
    gitrepo.commit_all(tmp_path)
    child = _Child(tmp_path, {"SILLOK_PROJECT": "t_auto"}, code=_REFUSED_LATER)
    try:
        assert "kb_status" in _handshake(child, 120)
        child.send({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "kb_status", "arguments": {"project": "t_auto"}}})
        assert child.proc.wait(timeout=60) == 1
    finally:
        child.close()
    assert child.out.empty() and child.auto_lines() == []
    assert any("도장이 낡았다" in line for line in child.err)
