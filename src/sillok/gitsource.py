"""Git 커밋 트리에서 문서를 읽는다 (D88).

**git 프로세스를 부르는 자리는 이 모듈 하나다.** 색인 · `get_file` · `save_doc` 은 작업 트리의 파일을
열지 않고 커밋의 blob 을 읽는다 — blob 은 OS 와 체크아웃 설정(`core.autocrlf`)에 매이지 않고,
같은 SHA 는 어느 PC 에서나 같은 바이트다. 파일을 열지 않으니 OS 별 방어 코드(옛 D36 걸음)가 필요 없다.

git 은 **인자 배열로만** 부른다 — 셸을 거치지 않는다.

- 자격 증명을 묻는 원격에서 멈추지 않는다 — `GIT_TERMINAL_PROMPT=0` · `GCM_INTERACTIVE=never` · 빈 `GIT_ASKPASS` ·
  `SSH_ASKPASS_REQUIRE=never`, 표준입력은 닫는다. 저장된 자격 증명 helper 는 그대로 쓴다
- 부분 클론에서 없는 blob 을 네트워크로 받으러 가지 않는다 — `GIT_NO_LAZY_FETCH=1`
- 저장소 설정의 fsmonitor 훅을 돌리지 않는다 — `-c core.fsmonitor=false`
- 경로 인자는 글자 그대로다 — `GIT_LITERAL_PATHSPECS=1` (`:(glob)` 같은 마법을 읽지 않는다)
- 그 PC 에만 있는 `git replace` · grafts 를 따르지 않는다 — `GIT_NO_REPLACE_OBJECTS=1` · `GIT_GRAFT_FILE` 은 빈 파일,
  그 폐기 안내는 `-c advice.graftFileDeprecated=false` 로 끈다
- git 은 PATH 의 절대 경로로 부르고, 원격에 닿는 것은 함수 `fetch` 하나다 — 그 앞에서 저장소 설정을 가린다 (D99)

`safe.directory` 는 걸지 않는다 — 남의 소유인 저장소를 믿을지는 운영자의 판단이다.
Docker 이미지만 시스템 gitconfig 로 `/workspace` 를 건다 (D88).

실패는 `GitFailed` 하나이고 사유는 사람이 읽는 한 줄이다. DSN 은 여기 오지 않는다.
"""

from __future__ import annotations

import os
import re
import signal
import subprocess
import sys
import tempfile
import time
import urllib.parse
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import IO

# 대상 커밋의 차례 (D88). 이름이 아니라 SHA 를 기록한다. 다른 ref 를 고르는 손잡이는 두지 않는다 —
# 머지 안 된 브랜치가 앞선 커밋으로 순서 가드(D89)를 지나 공유 색인에 실리는 길이 된다.
_TARGETS = ("refs/remotes/origin/HEAD", "refs/remotes/origin/main", "refs/remotes/origin/master")
# 색인 경로(D9) 가운데 디렉터리 둘. 뿌리 한 층은 따로 읽는다 — 루트 `README*` 와 최상위 `docs`·`adr` 링크.
_INDEX_DIRS = ("docs", "adr")
# 세션 시작의 fetch 시한 (D90). 실패해도 색인은 이미 있는 커밋으로 계속한다.
FETCH_TIMEOUT = 20.0
# 공유 DB 에 싣는 `origin` 의 천장 (D102). 넘으면 모르는 것으로 둔다.
ORIGIN_MAX = 300
_ENV = {
    "GIT_TERMINAL_PROMPT": "0",
    "GCM_INTERACTIVE": "never",
    "GIT_NO_LAZY_FETCH": "1",
    # `GIT_TERMINAL_PROMPT=0` 은 터미널만 끈다 — askpass 프로그램(`GIT_ASKPASS` · `core.askPass`)은 그대로 불렸고,
    # 셸에 VS Code 의 `GIT_ASKPASS` 가 걸려 있으면 비공개 원격에서 세션마다 자격 증명 창이 떴다 (PR #164 1라운드 리뷰 실측).
    # 빈 `GIT_ASKPASS` 는 git 이 `core.askPass` 보다 앞서 보고, 비어 있으니 아무것도 부르지 않는다.
    "GIT_ASKPASS": "",
    # 제어 터미널이 없는 ssh 는 askpass 창으로 묻는다 — 그것도 끈다 (OpenSSH 8.4+). 옛 ssh 는 `SSH_ASKPASS` 를 떼어 막는다.
    "SSH_ASKPASS_REQUIRE": "never",
    # 같은 SHA 는 어느 PC 에서나 같은 바이트다 (D88) — 로컬에만 있는 `git replace` 를 따르지 않는다 (2라운드 리뷰).
    "GIT_NO_REPLACE_OBJECTS": "1",
    # 옛 grafts(`.git/info/grafts` · `GIT_GRAFT_FILE`)도 같은 까닭으로 끈다 — 버려진 커밋을 조상으로 보이게 했다 (3라운드 리뷰).
    "GIT_GRAFT_FILE": os.devnull,
    "GIT_LITERAL_PATHSPECS": "1",
}
# 모든 git 호출의 앞머리. `GIT_GRAFT_FILE` 을 두면 git 은 grafts 를 읽는 명령마다 stderr 에 폐기 안내(`hint:`)를
# 찍어 실패의 사유를 덮었다 (4라운드 리뷰) — 그 안내를 끈다.
# 저장소의 훅도 부르지 않는다 — fetch 는 ref 를 옮길 때 `reference-transaction` 훅을 돌린다 (D99, 실측).
_GIT_FLAGS = ("-c", "core.fsmonitor=false", "-c", "core.hooksPath=/dev/null", "-c", "advice.graftFileDeprecated=false")
# 자동으로 도는 자리(`toplevel` · `fetch`)의 앞머리. 커밋된 디렉터리가 bare 저장소 꼴이면 git 은 그 안의 설정을 읽는다 —
# 받아 온 저장소가 실어 나를 수 있는 유일한 설정이다 (D99 ④). 사람이 bare 클론을 지목하는 `sillok ingest` 에는 걸지 않는다.
_NO_BARE = ("-c", "safe.bareRepository=explicit")
# fetch 가 쓰는 전송 (D99 ②). 사용자가 `GIT_ALLOW_PROTOCOL` 을 두었으면 그것을 따른다.
_FETCH_PROTOCOLS = "https:ssh:file"
# 다른 모든 호출의 것. 전송의 이름이 될 수 없는 글자다 — 빈 값은 "없음" 이 아니라 이름이 빈 전송(`::주소`)을 허락한다 (PR #172 리뷰).
_NO_PROTOCOL = "/"
_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
# Windows 에서 콘솔 창을 띄우지 않는다 — `sillok mcp` 는 AI 클라이언트의 자식이라 창이 없는 프로세스다.
_CREATION_FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0


class GitFailed(Exception):
    """git 이 거절했다. 문구는 공유 DB 의 run 사유가 되므로 디스크 경로가 없다. git 이 찍은 줄은 `said` 에 두고
    이 PC 의 로그에만 찍는다 (D103 ②)."""

    def __init__(self, message: str, said: str = "") -> None:
        super().__init__(message)
        self.said = said


class GitMissing(GitFailed):
    """PATH 에 git 이 없다. "그런 커밋이 없다" 와 섞지 않는다."""


# 문서로 읽는 모드 — `ingest._MODE_KINDS` 의 "file" 과 같다 (D88 ②).
_DOC_MODES = frozenset({"100644", "100755"})


class BlobUnavailable(GitFailed):
    """커밋에 그 경로가 있는데 문서로 읽을 수 없다 — 트리나 blob 을 이 저장소가 갖지 않았거나(부분 클론),
    그 커밋에서 링크 · 서브모듈이다. 부재가 아니다 (D88 ⑤)."""


class FetchRefused(GitFailed):
    """저장소 설정 때문에 자동 fetch 를 하지 않았다 (D99). 사유는 설정의 이름이나 전송의 이름뿐이다 — 값은 싣지 않는다."""


# fetch 가 읽는 구역에서 저장소 설정에 있어도 되는 키 (D99 ①). **여기에도 `_IDLE_SECTIONS` 에도 없으면 fetch 하지 않는다** —
# 명령을 실행하거나(`core.sshCommand` · `credential.helper` · `remote.*.uploadpack`), 다른 곳으로 보내거나(`http.proxy` ·
# `fetch.bundleURI`), 검증을 끄는(`http.sslVerify`) 키를 하나씩 막는 목록은 git 이 키를 더할 때마다 샌다.
_FETCH_KEYS = {
    "core": frozenset("""
        repositoryformatversion filemode bare logallrefupdates symlinks ignorecase precomposeunicode longpaths fscache
        hidedotfiles protecthfs protectntfs autocrlf eol safecrlf whitespace quotepath abbrev excludesfile attributesfile
        editor pager commentchar commentstring untrackedcache preloadindex trustctime checkstat splitindex sparsecheckout
        sparsecheckoutcone worktree sharedrepository compression loosecompression bigfilethreshold packedgitlimit
        packedgitwindowsize deltabasecachelimit commitgraph multipackindex fsync fsyncmethod fsyncobjectfiles
        filesreflocktimeout packedrefstimeout maxtreedepth notesref warnambiguousrefs usereplacerefs
        askpass fsmonitor hookspath
    """.split()),  # 끝의 셋은 명령을 가리키지만 위에서 이미 덮는다 (`GIT_ASKPASS` · `_GIT_FLAGS`)
    "remote": frozenset("""
        url pushurl fetch push mirror prune prunetags tagopt skipdefaultupdate skipfetchall promisor partialclonefilter
        receivepack pushdefault followremotehead
        gh-resolved glab-resolved puttykeyfile lfsurl lfspushurl lfsdefault lfspushdefault
    """.split()),
    "remotes": frozenset(),  # `git fetch origin` 의 origin 이 원격 묶음의 이름이 된다
    "url": frozenset({"insteadof", "pushinsteadof"}),  # 바뀐 주소를 본다 (`_is_share`)
    "fetch": frozenset("""
        prune prunetags parallel output all showforcedupdates negotiationalgorithm unpacklimit writecommitgraph
        recursesubmodules fsckobjects
    """.split()),
    "transfer": frozenset("fsckobjects unpacklimit hiderefs credentialsinurl advertisesid advertiseobjectinfo".split()),
    "credential": frozenset({"username", "usehttppath", "validate"}),
    "http": frozenset("postbuffer lowspeedlimit lowspeedtime maxrequests minsessions noepsv version sslbackend".split()),
    "protocol": frozenset({"version", "allow"}),  # 전송은 `GIT_ALLOW_PROTOCOL` 이 정한다 — git 은 그것을 앞세운다
    "ssh": frozenset({"variant"}),
}
# 이 fetch 가 명령을 찾지 않는 구역. **모르는 구역도 막는다** — git 이 더한 `hook` 구역은 `core.hooksPath` 를 비워도 돌았다
# (2.55 실측, PR #172 리뷰). 거의 모든 저장소가 적는 `branch` · `user` 와 흔한 도구의 것을 적었다.
# `alias` 는 넣지 않는다 — git 은 도우미 프로그램(`remote-<전송>` · `credential-<이름>`)이 없으면 같은 이름의 alias 를 돌린다.
_IDLE_SECTIONS = frozenset("""
    advice am apply attr author blame branch browser bugtraq checkout clean clone color column commit commitgraph
    committer diff difftool extensions feature filter format gc gitflow gitreview gpg grep gui guitool help i18n include
    includeif index init
    interactive lfs log mailinfo mailmap maintenance man merge mergetool notes pack pager pull push rebase receive rerere
    reset revert sendemail sequence sequencer showbranch splitindex stash status submodule svn svn-remote tag tgit trace2 trailer
    uploadarchive uploadpack user versionsort web worktree
""".split())


_MISSING = "git 을 찾을 수 없다 — PATH 에 git 이 있어야 한다 (D88)"


@dataclass(frozen=True)
class Entry:
    """`ls-tree` 의 항목 하나. `path` 는 `-z` 의 바이트를 UTF-8 로 푼 것이다 —
    풀리지 않는 바이트는 `surrogateescape` 로 남고 그 이름은 담을 수 없다 (D70 ②)."""

    path: str
    mode: str
    oid: str


# 저장소를 가리키는 변수는 물려받지 않는다 — git 은 이것을 `-C root` 보다 앞세운다. 훅 · `rebase -x` 안에서 돌면
# 물려온 `GIT_DIR` 이 남의 저장소의 커밋을 색인하게 했다 (1라운드 리뷰).
_REPO_ENV = frozenset({
    "GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY", "GIT_INDEX_FILE",
    "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_NAMESPACE",
    # `git config` 만 이 파일을 읽고 fetch 는 읽지 않는다 — 두면 D99 의 검사가 다른 파일을 본다 (PR #172 리뷰).
    "GIT_CONFIG",
    # 전역 pathspec 모드는 `GIT_LITERAL_PATHSPECS` 와 함께 받지 않는다 — git 이 거절해 모든 호출이 실패했다 (3라운드 리뷰).
    "GIT_GLOB_PATHSPECS", "GIT_ICASE_PATHSPECS",
    "SSH_ASKPASS",
})
# 탐색 경계(`GIT_CEILING_DIRECTORIES` · `GIT_DISCOVERY_ACROSS_FILESYSTEM`)는 사용자의 것이라 그대로 둔다 — 떼면
# 보지 말라고 한 부모 저장소로 올라갔다 (2라운드 리뷰).


def _env(protocols: str = _NO_PROTOCOL) -> dict[str, str]:
    """git 의 환경. `protocols` 를 주지 않으면 어떤 전송도 열리지 않는다 — 함수 `fetch` 말고는 원격에 닿을 일이 없다 (D99 ②)."""
    kept = {k: v for k, v in os.environ.items() if k not in _REPO_ENV}
    return {**kept, **_ENV, "GIT_ALLOW_PROTOCOL": protocols}


def _git_exe() -> str:
    """git 의 절대 경로 (D99 ③). 이름만 주면 Windows 의 `CreateProcess` 는 PATH 보다 현재 디렉터리를 먼저 본다 —
    색인할 저장소의 뿌리에 든 `git.exe` 가 돌았다. PATH 의 상대 경로 항목도 현재 디렉터리라 건너뛴다."""
    windows = sys.platform == "win32"
    for entry in os.get_exec_path():
        entry = entry.strip('"') if windows else entry
        if not os.path.isabs(entry) or (windows and not os.path.splitdrive(entry)[0]):
            continue
        exe = os.path.join(entry, "git.exe" if windows else "git")
        if os.path.isfile(exe) and os.access(exe, os.X_OK):
            return exe
    raise GitMissing(_MISSING)


def _run(
    root: str, *args: str, input: bytes | None = None, timeout: float | None = None, flags: tuple[str, ...] = (),
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[bytes]:
    """git 하나를 돌린다. 종료 코드는 부르는 쪽이 읽는다."""
    try:
        return subprocess.run(
            [_git_exe(), *_GIT_FLAGS, *flags, "-C", root, *args],
            input=input if input is not None else b"",
            capture_output=True,
            timeout=timeout,
            env=_env() if env is None else env,
            creationflags=_CREATION_FLAGS,
            check=False,
        )
    except FileNotFoundError:
        raise GitMissing(_MISSING) from None
    except subprocess.TimeoutExpired:
        raise GitFailed(f"git {args[0]} 이 시한 안에 끝나지 않았다") from None


def _git(
    root: str, *args: str, input: bytes | None = None, timeout: float | None = None, flags: tuple[str, ...] = ()
) -> bytes:
    """git 하나를 돌려 표준출력을 돌려준다. 0 이 아닌 종료는 `GitFailed` 다."""
    done = _run(root, *args, input=input, timeout=timeout, flags=flags)
    if done.returncode != 0:
        raise GitFailed(f"git {args[0]} 이 {done.returncode} 로 끝났다", _first_line(done.stderr))
    return done.stdout


def _ok(root: str, *args: str) -> bool:
    """종료 코드만 본다. git 이 없으면 `GitFailed` 다 — "아니다" 와 "모른다" 를 섞지 않는다."""
    return _run(root, *args).returncode == 0


def _first_line(raw: bytes) -> str:
    """사유 줄 — git 의 안내(`hint:`)는 사유가 아니다."""
    for line in raw.decode("utf-8", "replace").splitlines():
        if line.strip() and not line.startswith("hint:"):
            return line.strip()
    return ""


def toplevel(path: str) -> str | None:
    """`path` 를 품은 저장소의 뿌리. 저장소가 아니거나 git 이 없으면 None 이다 (D90 — 자동 색인만 꺼진다)."""
    try:
        out = _git(path, "rev-parse", "--show-toplevel", flags=_NO_BARE)
    except (GitFailed, OSError):
        return None
    top = out.decode("utf-8", "surrogateescape").strip()
    return top or None


def closed_reason(path: str, *, auto: bool = False) -> tuple[str, str] | None:
    """git 이 `path` 를 저장소로 열지 못하는 까닭 — (우리 문장, git 의 첫 줄). 열리면 None (D103 ②). git 이 없으면 `GitMissing` 이다.

    "저장소가 아니다" 로 뭉뚱그리지 않는다 — git 이 주인 때문에 거절한 것과 설정 파일이 깨진 것은 고칠 길이 다르다.
    공유 DB 의 `error` 에는 우리 문장만 싣는다. git 의 줄에는 이 PC 의 디스크 경로가 있다. 가르는 글은 번역되지 않게
    `LC_ALL=C` 로 받는다. `auto` 는 자동으로 도는 자리의 앞머리다 (D99 ④).
    """
    done = _run(path, "rev-parse", "--git-dir", flags=_NO_BARE if auto else (), env={**_env(), "LC_ALL": "C"})
    if done.returncode == 0:
        return None
    said = _first_line(done.stderr) or f"git rev-parse 가 {done.returncode} 로 끝났다"
    if b"--add safe.directory" in done.stderr:
        return "저장소의 주인이 이 계정인지 git 이 확인하지 못했다 — 믿는 저장소면 git config --global --add safe.directory <뿌리> 뒤에 다시", said
    if b"not a git repository (or any" in done.stderr:
        return "Git 저장소가 아니다", said
    return "git 이 저장소를 열지 못했다 — 그 폴더에서 git status 가 까닭을 말한다", said


def has_origin(root: str) -> bool:
    """`origin` 이 있는가. 없는 저장소는 fetch 하지 않는다 — 대상은 `HEAD` 다 (D88 ①)."""
    return _ok(root, "config", "--get", "remote.origin.url")


def is_shallow(root: str) -> bool:
    """얕은 클론인가. 그 기록은 앞으로 간 커밋도 `diverged` 로 보인다 (D88 대가) — 안내가 길을 가른다."""
    try:
        out = _git(root, "rev-parse", "--is-shallow-repository")
    except (GitFailed, OSError):
        return False
    return out.strip() == b"true"


def _rev(root: str, ref: str) -> str | None:
    try:
        out = _git(root, "rev-parse", "--verify", "--quiet", "--end-of-options", f"{ref}^{{commit}}")
    except GitFailed:
        return None
    sha = out.decode("ascii", "replace").strip()
    return sha or None


def _check_tip(root: str, *refs: str) -> None:
    """이름은 있는데 그 커밋을 읽지 못하면 그렇게 말한다 — 기준 클론을 잃은 `--shared` 클론에 fetch 를 권하거나
    커밋이 없다고 하지 않는다 (D103 ②)."""
    for ref in refs:
        if _ok(root, "rev-parse", "--verify", "--quiet", ref):
            done = _run(root, "cat-file", "-e", f"{ref}^{{commit}}")
            if done.returncode:
                raise GitFailed(f"git 이 {ref} 의 커밋을 읽지 못했다 — 그 폴더에서 git fsck 가 까닭을 말한다 (D88)", _first_line(done.stderr))


def resolve_target(root: str) -> str:
    """색인할 커밋의 SHA (D88) — `origin/HEAD` → `origin/main` → `origin/master` → (원격 없음) `HEAD`."""
    closed = closed_reason(root)
    if closed is not None:
        raise GitFailed(f"{closed[0]} (D88)", closed[1])
    if has_origin(root):
        for ref in _TARGETS:
            sha = _rev(root, ref)
            if sha:
                return sha
        _check_tip(root, *_TARGETS)
        raise GitFailed("origin 의 기본값 브랜치를 찾을 수 없다 — git fetch origin 을 돌리고, 그래도 같으면 git remote set-head origin -a 뒤에 다시 돌린다 (D88)")
    sha = _rev(root, "HEAD")
    if not sha:
        _check_tip(root, "HEAD")
        raise GitFailed("커밋이 없는 저장소다 — 원천은 커밋 트리다 (D88)")
    return sha


def _ls_tree(root: str, *args: str) -> list[Entry]:
    return _parse_ls_tree(_git(root, "ls-tree", "-z", "--full-tree", *args))


def _parse_ls_tree(out: bytes) -> list[Entry]:
    entries = []
    for record in out.split(b"\0"):
        if not record:
            continue
        head, _, raw_path = record.partition(b"\t")
        mode, _type, oid = head.decode("ascii").split(" ")
        entries.append(Entry(raw_path.decode("utf-8", "surrogateescape"), mode, oid))
    return entries


def list_entries(root: str, commit: str) -> list[Entry]:
    """`docs`·`adr` 아래 전부와 뿌리 한 층의 항목. 판정은 `ingest.scan_tree` 가 한다.

    뿌리 한 층을 따로 읽는 것은 루트 `README*` 와, 최상위 `docs`·`adr` 가 링크인 경우 때문이다 —
    그 링크는 `docs/`·`adr/` 접두에 걸리지 않는다 (2026-12-21 실측).
    """
    found: dict[str, Entry] = {}
    for entry in _ls_tree(root, commit):
        found[entry.path] = entry
    for entry in _ls_tree(root, "-r", commit, "--", *_INDEX_DIRS):
        found[entry.path] = entry
    return list(found.values())


def blob_sizes(root: str, oids: list[str]) -> dict[str, int]:
    """blob 의 크기(바이트). 내용을 읽지 않는다 (D105). 없는 blob 은 결과에 없다."""
    if not oids:
        return {}
    wanted = "".join(f"{o}\n" for o in dict.fromkeys(oids)).encode("ascii")
    sizes: dict[str, int] = {}
    for line in _git(root, "cat-file", "--batch-check", input=wanted).decode("ascii", "replace").splitlines():
        parts = line.split(" ")
        if len(parts) == 3 and parts[1] == "blob":
            sizes[parts[0]] = int(parts[2])
    return sizes


def read_blobs(root: str, oids: list[str]) -> dict[str, bytes]:
    """blob 바이트. `cat-file --batch` 프로세스 하나로 읽는다. 없는 blob 은 결과에 없다 — 부분 클론에서 받으러 가지 않고,
    실패는 호출자가 그 경로의 차례에서 경로와 함께 낸다 (D88 대가 · D30 §2 의 순서)."""
    if not oids:
        return {}
    wanted = list(dict.fromkeys(oids))
    out = _git(root, "cat-file", "--batch", input="".join(f"{o}\n" for o in wanted).encode("ascii"))
    blobs: dict[str, bytes] = {}
    pos = 0
    for oid in wanted:
        end = out.index(b"\n", pos)
        header = out[pos:end].decode("ascii", "replace").split(" ")
        pos = end + 1
        if len(header) == 2 and header[1] == "missing":
            continue
        if len(header) != 3 or header[1] != "blob":
            raise GitFailed(f"blob 을 읽을 수 없다: {oid}", " ".join(header))
        size = int(header[2])
        blobs[oid] = out[pos : pos + size]
        pos += size + 1  # 내용 뒤 개행 하나
    return blobs


def read_blob_at(root: str, commit: str, path: str) -> bytes | None:
    """그 커밋의 그 경로의 blob. 커밋이 없거나 트리에 그 경로가 없으면 None 이다.

    트리를 읽지 못하거나 트리에는 있는데 blob 을 읽지 못하면 `BlobUnavailable` 이다 — `cat-file` 은 그것과 "경로가 없다" 를
    같은 실패로 답하므로(실측) 경로는 트리로 먼저 가른다 (D88 ⑤). 경로는 인자로 주고 글자 그대로 읽는다 —
    배치 입력은 줄 단위라 개행이 든 이름을 담지 못하고, pathspec 의 와일드카드는 다른 경로에 걸린다.
    """
    if not commit or not has_commit(root, commit):
        return None
    try:
        out = _git(root, "--literal-pathspecs", "ls-tree", "-z", "--full-tree", commit, "--", path)
    except GitMissing:
        raise
    except GitFailed as exc:
        # 커밋은 있는데 트리를 읽지 못했다(트리 필터 부분 클론). 경로가 없다고 말할 수 없다 (D88 ⑤).
        raise BlobUnavailable(f"트리를 읽을 수 없다: {commit}") from exc
    entry = next((e for e in _parse_ls_tree(out) if e.path == path), None)
    if entry is None:
        return None
    if entry.mode not in _DOC_MODES:
        # 경로는 있다 — 그 커밋에서 링크 · 서브모듈일 뿐이다. 부재로 답하면 `save_doc` 이 그 자리에 새 파일을 제안한다.
        raise BlobUnavailable(f"문서가 아니다: {entry.mode}")
    try:
        return _git(root, "cat-file", "blob", entry.oid)
    except GitMissing:
        raise
    except GitFailed as exc:
        raise BlobUnavailable(f"blob 을 읽을 수 없다: {entry.oid}") from exc


def commit_time(root: str, commit: str) -> datetime:
    """committer 시각 (D88 — `source_mtime`).

    커밋 객체를 plumbing 으로 읽는다 — `git log` 는 사용자 설정(`log.showSignature`)에 따라 표준출력에 서명 검증
    줄을 섞는다 (3라운드 리뷰). 머리의 `committer <이름> <메일> <초> <오프셋>` 에서 git 처럼 마지막 `>` 뒤의
    첫 토큰을 초로 읽는다 — 끝에서 칸을 세면 덧붙은 토큰이 오프셋을 초로 읽게 했다 (4라운드 리뷰).
    `fromtimestamp` 를 쓰지 않는다 — Windows 에서 3000 년쯤 `OSError` 다. 읽을 수 없는 시각은 `GitFailed` 다.
    """
    out = _git(root, "cat-file", "commit", commit)
    for line in out.split(b"\n"):
        if not line:
            break
        if line.startswith(b"committer "):
            fields = line[line.rfind(b">") + 1:].split()
            try:
                return _EPOCH + timedelta(seconds=int(fields[0]))
            except (IndexError, ValueError, OverflowError):
                raise GitFailed(f"커밋 {commit} 의 committer 시각을 읽지 못했다") from None
    raise GitFailed(f"커밋 {commit} 에 committer 줄이 없다")


# ingest 가 적는 커밋의 꼴 — SHA-1 이나 SHA-256 전체다.
_SHA = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")


def has_commit(root: str, sha: str) -> bool:
    """그 커밋이 이 저장소에 있는가 (D89 `unknown-base` · D88 ⑤).

    값은 공유 DB 의 행에서 온다. SHA 전체가 아니면 git 에 넘기지 않는다 — `HEAD` 나 `refs/heads/…` 를 적은 행이
    푸시하지 않은 브랜치의 파일을 열었다 (D103 ③).
    """
    if not _SHA.fullmatch(sha or ""):
        return False
    return _ok(root, "cat-file", "-e", f"{sha}^{{commit}}")


def ancestors(root: str, commit: str) -> set[str]:
    """그 커밋과 그 조상 전부의 SHA (D88 ④). 행의 커밋이 새 커밋의 조상인지를 프로세스 하나로 가른다 —
    없는 커밋은 집합에 없으므로 조상이 아닌 것이다."""
    out = _git(root, "rev-list", commit, "--")
    return set(out.decode("ascii").split())


def is_ancestor(root: str, older: str, newer: str) -> bool:
    """`older` 가 `newer` 의 조상인가(같으면 참). 둘 다 이 저장소에 있어야 한다."""
    return _ok(root, "merge-base", "--is-ancestor", older, newer)


def _refused_key(raw: bytes) -> str | None:
    """`git config --show-scope --includes --list -z --name-only` 의 출력에서 fetch 를 막는 키의 이름 (D99 ①).

    저장소의 설정(`local` · `worktree`)만 본다 — 전역 · 시스템 · 환경변수의 설정은 사용자의 것이다.
    가운데 이름(원격 이름 · 주소)은 떼고 돌려준다 — 주소에 토큰이 들어 있을 수 있다.
    """
    fields = raw.decode("utf-8", "replace").split("\0")
    for scope, key in zip(fields[::2], fields[1::2]):
        if scope not in ("local", "worktree"):
            continue
        section, _, rest = key.partition(".")
        if section.lower() in _IDLE_SECTIONS:
            continue
        name = rest.rpartition(".")[2]
        if name.lower() not in _FETCH_KEYS.get(section.lower(), ()):
            return f"{section}.*.{name}" if "." in rest else key
    return None


def _names_helper(url: str) -> bool:
    """`<이름>::<주소>` 꼴인가 (D99 ②). git 은 `git remote-<이름>` 을 부르고, `file` · `ssh` 처럼 그런 프로그램이 없는
    이름이면 저장소의 alias 를 돌린다. 전송의 이름은 `file` 이라 `GIT_ALLOW_PROTOCOL` 도 지나간다."""
    return re.match(r"[A-Za-z0-9+.-]*::", url) is not None


def _is_share(url: str) -> bool:
    """네트워크 공유를 여는 주소인가 (D99 ②). Windows 는 `\\\\host\\share` 를 여는 것만으로 로그인 해시를 그 호스트에 보낸다."""
    named = url.lower().startswith("file://")
    # git 은 `%2F` 를 푼 뒤에 연다 — 풀기 전의 글자를 보면 `file:///%2Fhost/share` 가 지나간다.
    path = (urllib.parse.unquote(url[len("file://"):]) if named else url).replace("\\", "/")
    if path.startswith("//") or "/??/" in path:  # `\??\UNC\host\share` 도 공유다 (D78 의 꼴)
        return True
    return named and not path.startswith("/") and re.match(r"[A-Za-z]:/", path) is None  # `file://host/…`. `file://C:/…` 는 드라이브다


def _left(deadline: float) -> float:
    return max(deadline - time.monotonic(), 0.01)


def _check_fetch(root: str, deadline: float) -> None:
    """저장소 설정이 fetch 에게 시키는 것을 본다 (D99). 하지 않을 것이면 `FetchRefused` 다.

    받아 온 클론의 `.git/config` 는 사용자가 쓴 것이지만, 통째로 건네받은 폴더(압축 파일 · 공유 폴더)의 것은 아니다.
    사람이 `git fetch` 를 치는 것과 달리 자동 fetch 는 그 폴더에서 AI 세션을 여는 것만으로 돈다.
    """
    listed = _git(root, "config", "--show-scope", "--includes", "--list", "-z", "--name-only", timeout=_left(deadline), flags=_NO_BARE)
    key = _refused_key(listed)
    if key:
        raise FetchRefused(f"저장소 설정 {key} (D99)")
    # `insteadOf` 를 거친 주소다. 적힌 주소만 보면 평범한 `https://` 다.
    url = _git(root, "ls-remote", "--get-url", "origin", timeout=_left(deadline), flags=_NO_BARE).decode("utf-8", "replace").strip()
    if _names_helper(url):
        raise FetchRefused("origin 의 주소가 전송 도우미를 지목한다 (D99)")
    if sys.platform == "win32" and _is_share(url):
        raise FetchRefused("origin 이 네트워크 공유다 (D99)")


def fetch(root: str, timeout: float = FETCH_TIMEOUT) -> bool:
    """`origin` 을 가져온다 (D90). 실패·시한 초과는 거짓이다 — 호출자는 있는 커밋으로 계속한다.
    저장소 설정 때문에 하지 않으면 `FetchRefused` 다 (D99) — 이때 원격에도, 설정이 가리키는 명령에도 닿지 않는다.

    출력을 파이프로 받지 않는다 — 시한에 git 을 죽여도 자식(`git-remote-https`·`ssh`)이 파이프를 쥐면
    그것을 기다린다. 자동 유지보수(gc)도 돌리지 않는다.

    **터미널을 잡지 않는다.** ssh 는 표준 입력이 닫혀도 `/dev/tty` 를 직접 열어 암호를 묻는다 — AI 세션의
    터미널에 프롬프트가 뜨고 사용자의 키 입력을 가로챈다. POSIX 는 새 세션으로 띄워 제어 터미널을 떼고
    (사용자의 `core.sshCommand` 를 덮지 않는다), Windows 는 콘솔을 만들지 않는다 (D88 ⑥).

    **시한이 지나면 프로세스 묶음째 죽인다.** git 만 죽이면 `git-remote-http` 가 살아 원격 연결을 쥐고 남았다 —
    세션마다 하나씩 (PR #164 1라운드 리뷰 실측).
    """
    deadline = time.monotonic() + timeout  # 앞의 검사와 뒤의 `origin/HEAD` 까지 한 시한이다
    try:
        _check_fetch(root, deadline)
        if not _talk(root, deadline, "fetch", "--quiet", "--no-tags", "--no-recurse-submodules", "origin"):
            return False
        _follow_head(root, deadline)
    except FetchRefused:
        raise
    except (GitFailed, OSError):
        return False
    return True


def _follow_head(root: str, deadline: float) -> None:
    """`origin/HEAD` 를 원격의 지금 기본값 브랜치로 옮긴다 (D103 ①).

    fetch 는 이 이름을 옮기지 않는다 — 원격이 `main` 을 `trunk` 로 바꾸면 색인은 `main` 의 마지막 커밋에 말없이 멈췄다.
    못 옮겨도 실패가 아니다 — 있는 이름으로 계속한다. 사용자가 `followRemoteHEAD` 를 두었으면 git 에 맡긴다.

    `git remote set-head --auto` 를 쓰지 않는다 — git 2.47 의 그 명령은 `core.hooksPath` 를 비워도 저장소의
    `reference-transaction` 훅을 돌렸다 (실측). 묻는 것(`ls-remote`)과 옮기는 것(`symbolic-ref`)은 돌리지 않는다.
    """
    try:
        if _run(root, "config", "--get-regexp", _FOLLOW_KEYS, timeout=_left(deadline), flags=_NO_BARE).returncode == 0:
            return
        # 파이프가 아니라 파일로 받는다 — 시한에 git 을 죽여도 자식이 파이프를 쥐면 그것을 기다린다 (`fetch` 와 같은 까닭).
        with tempfile.TemporaryFile() as out:
            if not _talk(root, deadline, "ls-remote", "--symref", "origin", "HEAD", stdout=out):
                return
            out.seek(0)
            found = _SYMREF.match(out.read(_SYMREF_BYTES))
        # 원격의 HEAD 가 브랜치가 아니거나, 이름을 말하지 않는 전송이다. `HEAD` 라는 브랜치는 자기를 가리키게 만든다 —
        # 대소문자를 가리지 않는 파일 시스템에서는 `head` 도 같다.
        if found is None or found[1].upper() == b"HEAD":
            return
        # 이 클론이 받는 브랜치일 때만 옮긴다 — refspec 을 좁힌 클론에 남은 옛 `origin/trunk` 로 옮기면 색인이 거기 멈춘다.
        # 커밋이 지금 같은지로는 가를 수 없다 — 다음 fetch 부터 받지 않는다. 모르는 꼴의 refspec 이면 옮기지 않는다.
        name = found[1]
        specs = _git(root, "config", "-z", "--get-all", "remote.origin.fetch", timeout=_left(deadline), flags=_NO_BARE).split(b"\0")
        known = {b"refs/heads/*:refs/remotes/origin/*", b"refs/heads/" + name + b":refs/remotes/origin/" + name}
        if any(s.startswith(b"^") for s in specs) or not any(s.removeprefix(b"+") in known for s in specs):
            return
        ref = f"refs/remotes/origin/{name.decode('utf-8', 'surrogateescape')}"
        # 이름은 원격의 말이라 글자 그대로 있는 ref 만 본다 (`--verify`).
        if _run(root, "show-ref", "--verify", "--quiet", ref, timeout=_left(deadline), flags=_NO_BARE).returncode == 0:
            _git(root, "symbolic-ref", _TARGETS[0], ref, timeout=_left(deadline), flags=_NO_BARE)
    except (GitFailed, OSError, ValueError):
        pass  # 받아 온 것은 그대로다


# 사용자가 `origin/HEAD` 를 어떻게 다룰지 정한 키. `fetch.` 쪽은 git 2.55 뒤의 판이 읽는다.
_FOLLOW_KEYS = r"^(remote\.origin|fetch)\.followremotehead$"
# `ls-remote --symref origin HEAD` 의 첫 줄.
_SYMREF = re.compile(rb"ref: refs/heads/([^\t\n\0]+)\tHEAD\n")
_SYMREF_BYTES = 8192


def _talk(root: str, deadline: float, *args: str, stdout: int | IO[bytes] = subprocess.DEVNULL) -> bool:
    """원격에 닿는 git 하나. 앞에서 `_check_fetch` 를 지난 자리에서만 부른다 (D99). 시한이 지나면 묶음째 죽이고 거짓이다."""
    proc = subprocess.Popen(
        [_git_exe(), *_GIT_FLAGS, *_NO_BARE, "-c", "gc.auto=0", "-c", "maintenance.auto=false", "-C", root, *args],
        stdin=subprocess.DEVNULL,
        stdout=stdout,
        stderr=subprocess.DEVNULL,
        env=_env(os.environ.get("GIT_ALLOW_PROTOCOL", _FETCH_PROTOCOLS)),
        creationflags=_CREATION_FLAGS,
        start_new_session=sys.platform != "win32",
    )
    try:
        return proc.wait(timeout=_left(deadline)) == 0
    except subprocess.TimeoutExpired:
        _kill_tree(proc)
        return False


def _kill_tree(proc: subprocess.Popen) -> None:
    """그 프로세스와 자식 전부. POSIX 는 새 세션이라 묶음이 따로 있다. Windows 는 `taskkill /T` 다."""
    if sys.platform == "win32":
        try:
            subprocess.run(
                [os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "taskkill.exe"), "/T", "/F", "/PID", str(proc.pid)],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                creationflags=_CREATION_FLAGS, timeout=10, check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            pass
    else:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except OSError:
            pass
    proc.kill()  # taskkill 이 없거나 실패했어도 git 자신은 끝낸다
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        pass


# `호스트:경로` (scp 꼴). 앞의 사용자는 버린다. 한 글자 호스트는 Windows 의 드라이브다.
_SCP_URL = re.compile(r"(?:[^/@]*@)?([^/:@]{2,}):(?!//)(.+)")
_WEB_URL = re.compile(r"(?:https?|ssh|git)(?:\+ssh)?://(?:[^/]*@)?([^/:@]+|\[[^\]/]*\])(?::\d*)?/(.+)", re.IGNORECASE)


# 443 포트로 ssh 를 받는 호스트는 이름이 다르다. 아는 셋만 접는다 — 남의 `ssh.회사.com` 은 다른 서버일 수 있다.
_SSH_443_HOSTS = {"ssh.github.com": "github.com", "altssh.gitlab.com": "gitlab.com", "altssh.bitbucket.org": "bitbucket.org"}


def repo_origin(root: str) -> str | None:
    """`remote.origin.url` 이 가리키는 저장소 — `호스트/경로` 꼴이다 (D102 ①). 모르면 None.

    `https` 와 `ssh` 로 받은 두 PC 가 같은 값을 낸다. 사용자 이름 · 토큰 · 포트 · 질의는 버린다 — 이 값은 공유 DB 와
    `kb_status` 에 실린다. 디스크 경로와 공유 폴더는 PC 의 것이라 비교할 수 없고, 실으면 사용자 이름이 샌다.
    """
    try:
        out = _git(root, "config", "--get-all", "remote.origin.url")
    except (GitFailed, OSError):
        return None
    lines = out.decode("utf-8", "replace").splitlines()  # 주소가 여럿이면 fetch 는 첫 줄에서 받는다
    return _normal_origin(lines[0].strip()) if lines else None


def _normal_origin(url: str) -> str | None:
    found = _WEB_URL.fullmatch(url) or (None if "://" in url else _SCP_URL.fullmatch(url))
    if found is None:
        return None
    host, path = found[1].lower().removeprefix("www."), found[2].partition("?")[0].partition("#")[0]
    host = _SSH_443_HOSTS.get(host, host)
    parts = [part for part in path.lower().split("/") if part]
    if not parts or re.search(r"[\\@:\s]", path):  # 디스크 경로나 명령이 섞인 주소다 (`\\?\C:\…` · `ext::ssh -i …`)
        return None
    parts[-1] = parts[-1].removesuffix(".git")
    text = "/".join([host, *parts])
    return text if parts[-1] and text.isprintable() and len(text) <= ORIGIN_MAX else None


def same_origin(one: str, two: str) -> bool:
    """같은 저장소의 두 이름인가 (D102 ②). 한쪽 호스트가 `~/.ssh/config` 의 별칭이면 경로만 본다."""
    (host1, _, path1), (host2, _, path2) = one.partition("/"), two.partition("/")
    return path1 == path2 and (host1 == host2 or _is_ssh_alias(host1) or _is_ssh_alias(host2))


def _is_ssh_alias(host: str) -> bool:
    """인터넷의 이름일 수 없는 호스트인가 — 점이 없거나, 끝 마디에 `-` 가 있다 (`github.com-work`). 최상위 도메인의 `-` 는 `xn--` 뿐이다."""
    last = host.rpartition(".")[2]
    return "." not in host or ("-" in last and not last.startswith("xn--"))


def origin_label(root: str) -> str | None:
    """`remote.origin.url` 의 마지막 성분에서 `.git` 을 떼고 소문자로 접은 것 (D90).

    `https://github.com/x/Sillok.git` · `git@github.com:x/Sillok` 모두 `sillok` 이다.
    """
    try:
        out = _git(root, "config", "--get", "remote.origin.url")
    except (GitFailed, OSError):
        return None
    url = out.decode("utf-8", "replace").strip().rstrip("/")
    last = url.replace("\\", "/").rsplit("/", 1)[-1].rsplit(":", 1)[-1]
    if last.lower().endswith(".git"):
        last = last[:-4]
    return last.lower() or None
