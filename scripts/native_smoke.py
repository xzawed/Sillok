"""네이티브 스모크 — Docker 없이 이 OS 에서 한 바퀴 돈다 (D88–D90).

임시 Git 저장소(한글 경로의 문서 하나)를 만들어 커밋하고, `sillok ingest` 로 색인한 뒤
`sillok mcp` 를 stdio 로 띄워 `initialize` · `search_docs` · `get_file` 을 부른다.
세션 시작 자동 색인(D90)이 같은 커밋을 `up-to-date` 로 건너뛰는지도 본다.
그다음 추적 파일만 옮긴 사본에서 플러그인 매니페스트의 명령과 환경으로 서버를 띄워 같은 것을 다시 본다 (D97 ⑥).
실패하면 무엇이 틀렸는지 한 줄을 쓰고 1 로 끝난다.

`DATABASE_URL` 이 마이그레이션을 마친 DB 를 가리켜야 한다 (CI 의 `native` 작업이 `sillok migrate` 뒤에 부른다).
라벨은 `t_native_` 로 시작하는 새 값이고, 끝나면 그 라벨의 행을 지운다 — 남의 라벨은 건드리지 않는다.
"""

from __future__ import annotations

import json
import os
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
REL = "docs/한글 문서.md"
FM = "---\ntitle: 네이티브 스모크\ndoc_type: other\nstatus: current\nmodule: null\n---\n\n"
_IDENTITY = [
    "-c", "user.name=sillok-smoke", "-c", "user.email=smoke@example.invalid",
    "-c", "commit.gpgsign=false", "-c", "core.autocrlf=false",
]
TIMEOUT = 120


class SmokeFailed(Exception):
    pass


def _git(root: Path, *args: str) -> None:
    subprocess.run(["git", *_IDENTITY, "-C", str(root), *args], check=True, capture_output=True)


def _sillok(*args: str) -> list[str]:
    return [sys.executable, "-m", "sillok.cli", *args]


def _repo(base: Path, token: str) -> Path:
    root = base / "저장소"
    (root / "docs").mkdir(parents=True)
    (root / REL).write_text(FM + f"# 한글 제목\n\n{token} 본문이다.\n", encoding="utf-8", newline="\n")
    _git(root, "init", "-q", "-b", "main")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "--no-verify", "-m", "smoke")
    return root


def _ingest(env: dict[str, str], root: Path) -> None:
    done = subprocess.run(
        _sillok("ingest"), env=env, cwd=str(root), capture_output=True, text=True, encoding="utf-8", timeout=TIMEOUT
    )
    if done.returncode != 0 or " ok:" not in done.stdout:
        raise SmokeFailed(f"sillok ingest 실패 (종료 {done.returncode}): {done.stdout.strip()} {done.stderr.strip()}")


def _plugin_copy(base: Path) -> Path:
    """설치 폴더의 대역 — Claude Code 는 저장소를 통째로 옮긴다. 추적 파일만 옮겨, 로컬에만 있는 파일에 기대면 여기서 드러난다."""
    dest = base / "plugin root"  # 공백 든 경로 — 홈 폴더에 공백이 있는 PC 가 있다
    listed = subprocess.run(["git", "-C", str(REPO), "ls-files", "-z"], check=True, capture_output=True).stdout
    for name in filter(None, listed.decode("utf-8").split("\0")):
        target = dest / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(REPO / name, target)
    return dest


def plugin_server(plugin_root: Path, shell: dict[str, str]) -> tuple[list[str], dict[str, str]]:
    """매니페스트의 서버 명령과 환경. Claude Code 처럼 `${이름}` 을 셸의 값으로 바꾼다 — 없는 이름은 글자 그대로 남는다 (D97 ③)."""
    manifest = json.loads((plugin_root / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    server = manifest["mcpServers"]["sillok"]
    values = {**shell, "CLAUDE_PLUGIN_ROOT": str(plugin_root)}

    def expand(text: str) -> str:
        return re.sub(r"\$\{(\w+)\}", lambda m: values.get(m[1], m[0]), text)

    command = [expand(x) for x in (server["command"], *server["args"])]
    return command, {**shell, **{k: expand(v) for k, v in server["env"].items()}}


class _Stdio:
    def __init__(self, command: list[str], env: dict[str, str], root: Path):
        self.proc = subprocess.Popen(
            command, env=env, cwd=str(root), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE
        )
        self.lines: queue.Queue[bytes] = queue.Queue()
        self.err: list[str] = []
        threading.Thread(target=lambda: [self.lines.put(x) for x in self.proc.stdout], daemon=True).start()
        threading.Thread(
            target=lambda: [self.err.append(x.decode("utf-8", "replace")) for x in self.proc.stderr], daemon=True
        ).start()

    def ask(self, request_id: int, method: str, params: dict) -> dict:
        self.send({"jsonrpc": "2.0", "id": request_id, "method": method, "params": params})
        deadline = time.monotonic() + TIMEOUT
        while True:
            dead = self.proc.poll() is not None  # 큐를 보기 전에 잰다 — 죽기 직전에 낸 줄을 놓치지 않는다
            try:
                line = self.lines.get(timeout=0.5)
            except queue.Empty:
                if not dead and time.monotonic() < deadline:
                    continue
                raise SmokeFailed(f"{method} 이 답하지 않았다. stderr: {''.join(self.err)[-500:]}") from None
            try:
                reply = json.loads(line)  # stdout 은 프로토콜 채널이다 — JSON 이 아닌 줄은 D45 위반이다
            except ValueError:
                raise SmokeFailed(f"stdout 에 JSON 이 아닌 줄: {line[:200]!r}") from None
            if reply.get("id") == request_id:
                if "error" in reply:
                    raise SmokeFailed(f"{method} 오류: {reply['error']}")
                return reply["result"]

    def send(self, message: dict) -> None:
        self.proc.stdin.write((json.dumps(message, ensure_ascii=False) + "\n").encode("utf-8"))
        self.proc.stdin.flush()

    def tool(self, request_id: int, name: str, arguments: dict) -> dict:
        result = self.ask(request_id, "tools/call", {"name": name, "arguments": arguments})
        envelope = json.loads(result["content"][0]["text"])
        if not envelope.get("ok"):
            raise SmokeFailed(f"{name} 이 실패로 답했다: {envelope}")
        return envelope["data"]

    def close(self) -> None:
        try:
            self.proc.stdin.close()
            self.proc.wait(timeout=TIMEOUT)
        finally:
            if self.proc.poll() is None:
                self.proc.kill()


def _session(command: list[str], env: dict[str, str], root: Path, label: str, token: str) -> None:
    stdio = _Stdio(command, env, root)
    try:
        init = stdio.ask(1, "initialize", {
            "protocolVersion": "2025-11-25", "capabilities": {}, "clientInfo": {"name": "native-smoke", "version": "1"},
        })
        if not init.get("serverInfo", {}).get("name"):
            raise SmokeFailed(f"initialize 에 서버 신원이 없다: {init}")
        stdio.send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        found = stdio.tool(2, "search_docs", {"project": label, "query": token})
        if REL not in [r.get("path") for r in found.get("results", [])]:
            raise SmokeFailed(f"search_docs 가 {REL} 을 찾지 못했다: {found}")
        window = stdio.tool(3, "get_file", {"project": label, "path": REL})
        if token not in json.dumps(window, ensure_ascii=False):
            raise SmokeFailed(f"get_file 이 본문을 돌려주지 않았다: {window}")
        # 자동 색인은 뒤의 스레드다 — 세션을 닫으면 그 줄을 쓰기 전에 끝난다. 줄이 올 때까지 기다린다.
        deadline = time.monotonic() + TIMEOUT
        while not any("자동 색인 (D90)" in x for x in stdio.err) and time.monotonic() < deadline:
            time.sleep(0.1)
    finally:
        stdio.close()
    auto = [x for x in stdio.err if "자동 색인 (D90)" in x]
    if len(auto) != 1 or "(up-to-date)" not in auto[0]:
        raise SmokeFailed(f"자동 색인 줄이 `up-to-date` 한 줄이 아니다: {auto}")


def _cleanup(dsn: str, label: str) -> None:
    import psycopg

    with psycopg.connect(dsn, autocommit=True) as conn:
        for table in ("kb_query_logs", "kb_ingest_runs", "kb_documents"):
            conn.execute(f"DELETE FROM {table} WHERE project = %s", (label,))


def main() -> int:
    dsn = os.environ.get("DATABASE_URL", "")
    if not dsn:
        print("native smoke: DATABASE_URL 이 없다", file=sys.stderr)
        return 1
    label = f"t_native_{uuid.uuid4().hex[:8]}"
    token = f"nativesmoke{uuid.uuid4().hex[:8]}"
    env = {k: v for k, v in os.environ.items() if not k.startswith("SILLOK_")}
    env.update({"SILLOK_PROJECT": label, "PYTHONIOENCODING": "utf-8"})
    try:
        with tempfile.TemporaryDirectory(prefix="sillok-smoke-", ignore_cleanup_errors=True) as tmp:
            root = _repo(Path(tmp), token)
            env["SILLOK_WORKSPACE"] = str(root)
            _ingest(env, root)
            _session(_sillok("mcp"), env, root, label, token)
            # 남의 프로젝트에서 뜨는 꼴이다 — 뿌리는 작업 폴더가 정하고, 그 셸의 DATABASE_URL 은 그 프로젝트의 것이다.
            # 다른 `sillok` 을 물려주지 않는다 — 매니페스트가 뿌리를 잘못 짚어도 바깥 `uv run` 의 것이 대신 떴다 (PR #170 리뷰).
            shell = {k: v for k, v in env.items() if k not in ("SILLOK_WORKSPACE", "VIRTUAL_ENV")}
            shell["PATH"] = os.pathsep.join(
                p for p in env.get("PATH", "").split(os.pathsep) if not shutil.which("sillok", path=p or os.curdir)
            )
            shell.update({"DATABASE_URL": "postgresql://other@127.0.0.1:1/other", "SILLOK_DATABASE_URL": dsn})
            command, plugin_env = plugin_server(_plugin_copy(Path(tmp)), shell)
            _session(command, plugin_env, root, label, token)
    except (SmokeFailed, subprocess.SubprocessError, OSError) as exc:
        print(f"native smoke: FAIL — {exc}", file=sys.stderr)
        return 1
    finally:
        _cleanup(dsn, label)
    print(f"native smoke: PASS ({sys.platform}, {label})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
