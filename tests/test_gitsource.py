"""D88. 커밋 트리를 읽는 git 호출 — DB 없이 세 OS 에서 돈다."""

from __future__ import annotations

import http.server
import os
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from gitrepo import add_entry, blob, commit_all, drop_blob, git, set_origin
from sillok import gitsource


def _write(root: Path, rel: str, data: bytes = b"# t\n") -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def _paths(root: Path, commit: str) -> dict[str, str]:
    return {e.path: e.mode for e in gitsource.list_entries(str(root), commit)}


def test_lists_docs_adr_and_root_readme_by_mode(tmp_path):
    for rel in ("docs/a.md", "docs/deep/b.md", "adr/c.md", "README.md", "src/x.md"):
        _write(tmp_path, rel)
    sha = commit_all(tmp_path)
    found = _paths(tmp_path, sha)
    assert {"docs/a.md", "docs/deep/b.md", "adr/c.md", "README.md"} <= set(found)
    assert "src/x.md" not in found
    assert found["docs/a.md"] == "100644"


def test_symlink_and_submodule_keep_their_modes(tmp_path):
    _write(tmp_path, "docs/a.md")
    head = commit_all(tmp_path)
    target = blob(tmp_path, b"a.md")
    add_entry(tmp_path, "120000", target, "docs/l.md")
    add_entry(tmp_path, "120000", target, "adr")
    sha = add_entry(tmp_path, "160000", head, "docs/sub")
    found = _paths(tmp_path, sha)
    assert found["docs/l.md"] == "120000"
    assert found["adr"] == "120000"  # 최상위 링크는 뿌리 한 층에서 보인다
    assert found["docs/sub"] == "160000"


def test_read_blobs_equal_git_show(tmp_path):
    _write(tmp_path, "docs/a.md", b"# a\r\nbody\r\n")
    _write(tmp_path, "docs/b.md", "# 한글\n".encode())
    _write(tmp_path, "docs/empty.md", b"")
    sha = commit_all(tmp_path)
    entries = [e for e in gitsource.list_entries(str(tmp_path), sha) if e.path.startswith("docs/")]
    blobs = gitsource.read_blobs(str(tmp_path), [e.oid for e in entries])
    for e in entries:
        shown = subprocess.run(["git", "-C", str(tmp_path), "show", f"{sha}:{e.path}"], capture_output=True, check=True).stdout
        assert blobs[e.oid] == shown


def test_read_blobs_leaves_a_missing_blob_out(tmp_path):
    """없는 blob 은 결과에 없다 — 실패는 그 경로의 차례에서 경로와 함께 낸다 (D88 대가 · D30 §2 의 순서, 1라운드 리뷰)."""
    _write(tmp_path, "docs/a.md", b"x\n")
    sha = commit_all(tmp_path)
    oid = git(tmp_path, "rev-parse", f"{sha}:docs/a.md")
    blobs = gitsource.read_blobs(str(tmp_path), ["0" * 40, oid])
    assert blobs == {oid: b"x\n"}


def test_resolve_target_prefers_origin_head(tmp_path):
    origin = tmp_path / "origin"
    _write(origin, "docs/a.md")
    first = commit_all(origin)
    clone = tmp_path / "clone"
    subprocess.run(["git", "clone", "-q", str(origin), str(clone)], check=True)
    # 작업 트리에만 앞선 커밋이 있다 — 원격 기본값 브랜치가 이긴다.
    _write(clone, "docs/b.md")
    local = commit_all(clone, "local")
    assert local != first
    assert gitsource.resolve_target(str(clone)) == first


def test_resolve_target_without_origin_is_head(tmp_path):
    _write(tmp_path, "docs/a.md")
    sha = commit_all(tmp_path)
    assert gitsource.resolve_target(str(tmp_path)) == sha


def test_resolve_target_without_commit_is_git_failed(tmp_path):
    git(tmp_path.parent, "init", "-q", str(tmp_path))
    with pytest.raises(gitsource.GitFailed, match="커밋"):
        gitsource.resolve_target(str(tmp_path))


def test_resolve_target_outside_a_repo_is_git_failed(tmp_path):
    with pytest.raises(gitsource.GitFailed, match="저장소"):
        gitsource.resolve_target(str(tmp_path))


def test_resolve_target_with_unfetched_origin_is_git_failed(tmp_path):
    _write(tmp_path, "docs/a.md")
    commit_all(tmp_path)
    set_origin(tmp_path, "https://127.0.0.1:9/x.git")
    # 사유는 고칠 길 둘을 싣는다 (D88 ①) — fetch 만으로는 `origin/HEAD` 가 생기지 않는 클론이 있다.
    with pytest.raises(gitsource.GitFailed, match=r"git fetch origin.*git remote set-head origin -a"):
        gitsource.resolve_target(str(tmp_path))


def test_read_blob_at(tmp_path):
    _write(tmp_path, "docs/한글 이름.md", b"x\n")
    sha = commit_all(tmp_path)
    assert gitsource.read_blob_at(str(tmp_path), sha, "docs/한글 이름.md") == b"x\n"
    assert gitsource.read_blob_at(str(tmp_path), sha, "docs/none.md") is None
    assert gitsource.read_blob_at(str(tmp_path), "1" * 40, "docs/한글 이름.md") is None
    assert gitsource.read_blob_at(str(tmp_path), "", "docs/한글 이름.md") is None
    with pytest.raises(gitsource.BlobUnavailable):  # 트리는 문서가 아니다 — 경로는 있으므로 부재도 아니다 (D88 ⑤)
        gitsource.read_blob_at(str(tmp_path), sha, "docs")


def test_read_blob_at_tells_a_missing_blob_from_a_missing_path(tmp_path):
    """트리에 있는데 blob 이 없으면 부재가 아니다 — `cat-file` 은 두 경우를 같은 128 로 답한다 (D88 ⑤, 실측)."""
    _write(tmp_path, "docs/a.md", b"x\n")
    _write(tmp_path, "docs/b[1].md", b"y\n")
    sha = commit_all(tmp_path)
    drop_blob(tmp_path, sha, "docs/a.md")
    with pytest.raises(gitsource.BlobUnavailable):
        gitsource.read_blob_at(str(tmp_path), sha, "docs/a.md")
    assert gitsource.read_blob_at(str(tmp_path), sha, "docs/none.md") is None
    # 경로는 글자 그대로다 — pathspec 의 와일드카드로 읽히면 `docs/?.md` 가 `docs/a.md` 에 걸린다.
    assert gitsource.read_blob_at(str(tmp_path), sha, "docs/b[1].md") == b"y\n"
    assert gitsource.read_blob_at(str(tmp_path), sha, "docs/?.md") is None


def test_a_path_that_is_not_a_document_in_that_commit_is_unavailable_not_absent(tmp_path):
    """그 커밋에서 그 경로가 링크 · 서브모듈이면 경로는 **있다** — 부재(None)가 아니다 (D88 ⑤, Grok 1라운드)."""
    _write(tmp_path, "docs/a.md", b"x\n")
    commit_all(tmp_path)
    link = add_entry(tmp_path, "120000", blob(tmp_path, b"a.md"), "docs/l.md")
    sub = add_entry(tmp_path, "160000", "1" * 40, "docs/s.md")
    for commit, path in ((link, "docs/l.md"), (sub, "docs/s.md")):
        with pytest.raises(gitsource.BlobUnavailable):
            gitsource.read_blob_at(str(tmp_path), commit, path)


def test_a_partial_clone_does_not_fetch_a_missing_blob(tmp_path):
    """부분 클론에서 받지 않은 blob 은 받으러 가지 않는다(`GIT_NO_LAZY_FETCH`) — 부재도 아니다 (D88 ⑤ · ⑥)."""
    src = tmp_path / "src"
    _write(src, "docs/a.md", b"x\n")
    sha = commit_all(src)
    git(src, "config", "uploadpack.allowFilter", "true")
    part = tmp_path / "part"
    subprocess.run(
        ["git", "clone", "-q", "--filter=blob:none", "--no-checkout", src.resolve().as_uri(), str(part)],
        check=True, capture_output=True,
    )
    with pytest.raises(gitsource.BlobUnavailable):
        gitsource.read_blob_at(str(part), sha, "docs/a.md")
    assert gitsource.read_blob_at(str(part), sha, "docs/none.md") is None


def test_a_tree_filtered_clone_is_unavailable_not_absent(tmp_path):
    """트리 필터 부분 클론은 커밋은 있어도 트리를 읽지 못한다(`ls-tree` 128, 실측). 부재가 아니다 (D88 ⑤)."""
    src = tmp_path / "src"
    _write(src, "docs/a.md", b"x\n")
    sha = commit_all(src)
    git(src, "config", "uploadpack.allowFilter", "true")
    part = tmp_path / "part"
    subprocess.run(
        ["git", "clone", "-q", "--filter=tree:0", "--no-checkout", src.resolve().as_uri(), str(part)],
        check=True, capture_output=True,
    )
    assert gitsource.has_commit(str(part), sha)
    for path in ("docs/a.md", "docs/none.md"):
        with pytest.raises(gitsource.BlobUnavailable):
            gitsource.read_blob_at(str(part), sha, path)


def test_is_ancestor_and_has_commit(tmp_path):
    _write(tmp_path, "docs/a.md")
    c1 = commit_all(tmp_path)
    _write(tmp_path, "docs/a.md", b"# two\n")
    c2 = commit_all(tmp_path)
    root = str(tmp_path)
    assert gitsource.is_ancestor(root, c1, c2)
    assert not gitsource.is_ancestor(root, c2, c1)
    assert gitsource.is_ancestor(root, c2, c2)
    assert gitsource.has_commit(root, c1)
    assert not gitsource.has_commit(root, "2" * 40)
    assert not gitsource.has_commit(root, "")


def test_commit_time_is_the_committer_time(tmp_path):
    _write(tmp_path, "docs/a.md")
    sha = commit_all(tmp_path)
    epoch = int(git(tmp_path, "log", "-1", "--format=%ct", sha))
    got = gitsource.commit_time(str(tmp_path), sha)
    assert got.tzinfo is not None and int(got.timestamp()) == epoch


@pytest.mark.parametrize(
    ("url", "label"),
    [
        ("https://github.com/x/Sillok.git", "sillok"),
        ("git@github.com:x/Foo", "foo"),
        ("https://example.com/a/b/Repo/", "repo"),
        ("ssh://git@host:22/team/My-Tool.git", "my-tool"),
    ],
)
def test_origin_label_strips_dot_git_and_folds_case(tmp_path, url, label):
    commit_all(tmp_path)
    set_origin(tmp_path, url)
    assert gitsource.origin_label(str(tmp_path)) == label


def test_origin_label_without_origin_is_none(tmp_path):
    commit_all(tmp_path)
    assert gitsource.origin_label(str(tmp_path)) is None


def test_toplevel(tmp_path):
    _write(tmp_path, "docs/a.md")
    commit_all(tmp_path)
    top = gitsource.toplevel(str(tmp_path / "docs"))
    assert top is not None and Path(top).resolve() == tmp_path.resolve()
    assert gitsource.toplevel(str(tmp_path.parent / "nowhere-at-all")) is None


def test_git_missing_is_git_failed(tmp_path, monkeypatch):
    commit_all(tmp_path)
    empty = tmp_path / "empty-bin"
    empty.mkdir()
    monkeypatch.setenv("PATH", str(empty))
    with pytest.raises(gitsource.GitMissing):
        gitsource.resolve_target(str(tmp_path))
    with pytest.raises(gitsource.GitMissing):
        gitsource.read_blob_at(str(tmp_path), "1" * 40, "docs/a.md")
    assert gitsource.toplevel(str(tmp_path)) is None
    assert gitsource.fetch(str(tmp_path)) is False


def test_git_runs_without_prompts_or_lazy_fetch():
    """D88 ⑥ 의 환경 집합이 자식에게 그대로 간다 — 닫힌 포트의 fetch 는 인증 단계까지 가지 않아 이것을 재지 못한다."""
    env = gitsource._env()
    assert env["GIT_TERMINAL_PROMPT"] == "0"
    assert env["GCM_INTERACTIVE"] == "never"
    assert env["GIT_NO_LAZY_FETCH"] == "1"


def test_a_git_dir_in_the_environment_does_not_redirect_the_root(tmp_path, monkeypatch):
    """훅 · `rebase -x` 안에서 돌면 `GIT_DIR` 이 물려온다 — git 은 그것을 `-C` 보다 앞세워 남의 저장소를 읽었다 (1라운드 리뷰)."""
    mine = tmp_path / "mine"
    _write(mine, "docs/mine.md")
    mine_sha = commit_all(mine)
    other = tmp_path / "other"
    _write(other, "docs/other.md")
    commit_all(other)
    for name, value in (
        ("GIT_DIR", str(other / ".git")),
        ("GIT_WORK_TREE", str(other)),
        ("GIT_INDEX_FILE", str(other / ".git" / "index")),
        ("GIT_OBJECT_DIRECTORY", str(other / ".git" / "objects")),
        ("GIT_COMMON_DIR", str(other / ".git")),
    ):
        monkeypatch.setenv(name, value)
    assert gitsource.resolve_target(str(mine)) == mine_sha
    assert "docs/mine.md" in {e.path for e in gitsource.list_entries(str(mine), mine_sha)}


def test_ancestors_is_the_history_of_the_commit(tmp_path):
    """조상 판정은 프로세스 하나로 한다 — 행의 커밋마다 `merge-base` 를 띄우면 문서 수에 비례해 느렸다 (1라운드 리뷰)."""
    _write(tmp_path, "docs/a.md", b"1\n")
    first = commit_all(tmp_path)
    _write(tmp_path, "docs/a.md", b"2\n")
    second = commit_all(tmp_path)
    got = gitsource.ancestors(str(tmp_path), second)
    assert {first, second} <= got
    assert "1" * 40 not in got
    assert gitsource.ancestors(str(tmp_path), first) == {first}


def test_fetch_never_prompts(tmp_path):
    commit_all(tmp_path)
    # 닫힌 포트 — 자격 증명 창도 터미널 프롬프트도 없이 거짓으로 끝나야 한다.
    set_origin(tmp_path, "https://127.0.0.1:9/x.git")
    started = time.monotonic()
    assert gitsource.fetch(str(tmp_path), timeout=20.0) is False
    assert time.monotonic() - started < 20.0


def test_fetch_gets_the_new_default_branch(tmp_path):
    origin = tmp_path / "origin"
    _write(origin, "docs/a.md")
    commit_all(origin)
    clone = tmp_path / "clone"
    subprocess.run(["git", "clone", "-q", str(origin), str(clone)], check=True)
    _write(origin, "docs/b.md")
    newer = commit_all(origin, "newer")
    assert gitsource.resolve_target(str(clone)) != newer
    assert gitsource.fetch(str(clone)) is True
    assert gitsource.resolve_target(str(clone)) == newer


def test_a_ceiling_the_user_set_still_stops_discovery(tmp_path, monkeypatch):
    """`GIT_CEILING_DIRECTORIES` 는 저장소 지정이 아니라 사용자가 둔 탐색 경계다 — 떼면 보지 말라고 한
    부모 저장소(예: 홈의 dotfiles)로 올라간다 (D88 ⑦, 2라운드 리뷰)."""
    outer = tmp_path / "outer"
    _write(outer, "docs/a.md")
    commit_all(outer)
    inner = outer / "inner"
    inner.mkdir()
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(outer))
    assert gitsource.toplevel(str(inner)) is None


def test_a_local_replace_does_not_change_the_bytes_of_a_sha(tmp_path):
    """`git replace` 는 PC 마다 다를 수 있다 — 따르면 같은 SHA 가 PC 마다 다른 바이트가 되어 공유 DSN 의 행을
    서로 고쳐 쓴다 (D88 의 전제, 2라운드 리뷰)."""
    _write(tmp_path, "docs/a.md", b"original\n")
    sha = commit_all(tmp_path)
    oid = git(tmp_path, "rev-parse", f"{sha}:docs/a.md")
    git(tmp_path, "replace", oid, blob(tmp_path, b"REPLACED\n"))
    assert gitsource.read_blobs(str(tmp_path), [oid]) == {oid: b"original\n"}
    assert gitsource.read_blob_at(str(tmp_path), sha, "docs/a.md") == b"original\n"


def test_commit_time_ignores_a_signature_the_user_asks_log_to_show(tmp_path):
    """`log.showSignature=true` 는 `git log` 의 표준출력에 검증 줄을 섞는다 — 서명된 머지 커밋(GitHub 웹)에서
    `int()` 가 깨져 그 PC 의 모든 ingest 가 `failed` 였다 (3라운드 리뷰). 커밋 객체를 plumbing 으로 읽는다."""
    _write(tmp_path, "docs/a.md")
    plain = commit_all(tmp_path, at=1_700_000_000)
    lines = git(tmp_path, "cat-file", "commit", plain).splitlines()
    at = next(i for i, line in enumerate(lines) if line.startswith("committer ")) + 1
    lines[at:at] = ["gpgsig -----BEGIN SSH SIGNATURE-----", " AAAA", " -----END SSH SIGNATURE-----"]
    signed = git(tmp_path, "hash-object", "-t", "commit", "-w", "--stdin", input=("\n".join(lines) + "\n").encode())
    git(tmp_path, "config", "log.showSignature", "true")
    got = gitsource.commit_time(str(tmp_path), signed)
    assert int(got.timestamp()) == 1_700_000_000


@pytest.mark.parametrize("name", ["GIT_GLOB_PATHSPECS", "GIT_ICASE_PATHSPECS"])
def test_an_inherited_pathspec_mode_does_not_break_the_literal_one(tmp_path, monkeypatch, name):
    """git 은 `GIT_LITERAL_PATHSPECS` 와 다른 전역 pathspec 모드를 함께 받지 않는다 — 물려받으면 모든 ingest 가
    `failed` 이고 `get_file` 이 조용히 `NOT_FOUND` 였다 (3라운드 리뷰)."""
    _write(tmp_path, "docs/a.md", b"a\n")
    sha = commit_all(tmp_path)
    monkeypatch.setenv(name, "1")
    assert "docs/a.md" in {e.path for e in gitsource.list_entries(str(tmp_path), sha)}
    assert gitsource.read_blob_at(str(tmp_path), sha, "docs/a.md") == b"a\n"


@pytest.mark.parametrize("where", ["info", "env"])
def test_a_local_graft_does_not_change_the_history_of_a_sha(tmp_path, monkeypatch, where):
    """옛 grafts 도 `git replace` 처럼 PC 마다 다르다 — 따르면 버려진 커밋이 조상으로 보여 D88 ④ 의 다시 찍기가
    빠지고 다른 PC 에서는 그 행이 `NOT_FOUND` 다 (3라운드 리뷰)."""
    _write(tmp_path, "docs/a.md", b"1\n")
    first = commit_all(tmp_path)
    git(tmp_path, "checkout", "-q", "--orphan", "side")
    _write(tmp_path, "docs/a.md", b"stray\n")
    stray = commit_all(tmp_path)
    git(tmp_path, "checkout", "-q", "-f", first)
    _write(tmp_path, "docs/a.md", b"2\n")
    second = commit_all(tmp_path)
    graft = f"{second} {first} {stray}\n"
    if where == "info":
        (tmp_path / ".git" / "info").mkdir(exist_ok=True)
        (tmp_path / ".git" / "info" / "grafts").write_text(graft, encoding="ascii", newline="\n")
    else:
        (tmp_path / "grafts").write_text(graft, encoding="ascii", newline="\n")
        monkeypatch.setenv("GIT_GRAFT_FILE", str(tmp_path / "grafts"))
    assert stray not in gitsource.ancestors(str(tmp_path), second)
    assert not gitsource.is_ancestor(str(tmp_path), stray, second)


def test_a_failed_git_reports_its_own_reason_not_the_grafts_hint(tmp_path):
    """`GIT_GRAFT_FILE` 을 두면 git 은 grafts 를 읽는 명령마다 stderr 앞에 폐기 안내(`hint:`)를 찍는다 — 실패한 호출의
    사유가 그 안내로 덮여 run 의 `error` 가 진짜 원인을 잃었다 (D88 ⑥, 4라운드 리뷰)."""
    src = tmp_path / "src"
    _write(src, "docs/a.md", b"x\n")
    sha = commit_all(src)
    git(src, "config", "uploadpack.allowFilter", "true")
    part = tmp_path / "part"
    subprocess.run(
        ["git", "clone", "-q", "--filter=tree:0", "--no-checkout", src.resolve().as_uri(), str(part)],
        check=True, capture_output=True,
    )
    for call in (lambda: gitsource.list_entries(str(part), sha), lambda: gitsource.ancestors(str(part), "0" * 40)):
        with pytest.raises(gitsource.GitFailed) as caught:
            call()
        assert not str(caught.value).lower().startswith("hint"), str(caught.value)


def _commit_with_committer(root: Path, committer: str) -> str:
    """committer 줄을 손으로 쓴 커밋 객체 — fsck 가 거절하는 꼴도 `--literally` 로 만든다."""
    _write(root, "docs/a.md")
    base = commit_all(root)
    lines = git(root, "cat-file", "commit", base).splitlines()
    lines = [f"committer {committer}" if line.startswith("committer ") else line for line in lines]
    return git(
        root, "hash-object", "--literally", "-t", "commit", "-w", "--stdin",
        input=("\n".join(lines) + "\n").encode(),
    )


@pytest.mark.parametrize("tail", ["1700000000 +0900 extra", " 1700000000   +0900", "1700000000"])
def test_commit_time_reads_the_seconds_after_the_last_angle_bracket_as_git_does(tmp_path, tail):
    """git 은 마지막 `>` 뒤의 첫 토큰을 시각으로 읽는다 — 끝에서 칸을 세면 뒤에 붙은 토큰이 오프셋을 시각으로
    읽게 해 1970 년을 조용히 돌려줬다 (4라운드 리뷰)."""
    sha = _commit_with_committer(tmp_path, f"A B <a@b> {tail}")
    assert int(gitsource.commit_time(str(tmp_path), sha).timestamp()) == 1_700_000_000


def test_commit_time_reaches_the_last_second_python_can_hold(tmp_path):
    """Windows 의 `fromtimestamp` 는 3000 년쯤에서 `OSError` 다 — 그 커밋의 색인이 traceback 으로 계속 실패했다
    (4라운드 리뷰). 9999 년의 마지막 초까지 읽는다."""
    sha = _commit_with_committer(tmp_path, "A <a@b> 253402300799 +0000")
    got = gitsource.commit_time(str(tmp_path), sha)
    assert (got.year, got.month, got.day, got.tzinfo is not None) == (9999, 12, 31, True)


@pytest.mark.parametrize("tail", ["253402300800 +0000", "soon +0000"])
def test_a_committer_time_python_cannot_hold_is_git_failed(tmp_path, tail):
    """읽을 수 없는 시각은 사유가 있는 `GitFailed` 다 — 날것의 `OverflowError`·`ValueError` 가 아니다."""
    sha = _commit_with_committer(tmp_path, f"A <a@b> {tail}")
    with pytest.raises(gitsource.GitFailed, match="committer"):
        gitsource.commit_time(str(tmp_path), sha)


# --- 자격 증명 창을 띄우지 않는다 (D88 ⑥ · D90 — PR #164 1라운드 리뷰 실측) -----------------------------


class _Unauthorized(http.server.BaseHTTPRequestHandler):
    hits = 0

    def do_GET(self):  # noqa: N802 - http.server 의 이름이다
        type(self).hits += 1
        self.send_response(401)
        self.send_header("WWW-Authenticate", 'Basic realm="x"')
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, *args):
        pass


_PROXIES = ("http_proxy", "HTTP_PROXY", "https_proxy", "HTTPS_PROXY", "all_proxy", "ALL_PROXY")


def _isolate(monkeypatch):
    """사용자 · 시스템 · 환경변수 gitconfig(자격 증명 helper · `http.proxy`)와 프록시 변수를 끊는다 — 프록시가 요청을 가로채면
    원격에 닿지 않아 옛 코드도 통과했다 (2라운드 리뷰 실측: 거짓 초록)."""
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    # 환경변수로 넣는 설정과 새 저장소의 템플릿도 끊는다 — 주입한 `credential.helper` 가 답하면 원격에 닿고도
    # askpass 를 부를 일이 없어 옛 코드가 통과했다 (3라운드 리뷰 실측). 옛 `GIT_CONFIG` 는 `git config` 가 쓰는 파일을 옮긴다 (4라운드).
    for name in (*_PROXIES, "GIT_CONFIG", "GIT_CONFIG_PARAMETERS", "GIT_CONFIG_COUNT", "GIT_TEMPLATE_DIR"):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def private_remote(tmp_path, monkeypatch):
    """401 을 돌려주는 원격. 받은 요청 수를 센다 — 닿지 않은 요청은 askpass 를 부를 기회가 없다."""
    _isolate(monkeypatch)
    monkeypatch.setenv("GIT_ALLOW_PROTOCOL", "http")  # 자동 fetch 는 평문 http 를 열지 않는다 (D99 ②) — 이 검사의 원격만 연다
    monkeypatch.delenv("GIT_ASKPASS", raising=False)
    monkeypatch.delenv("SSH_ASKPASS", raising=False)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Unauthorized)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    repo = tmp_path / "repo"
    commit_all(repo)
    set_origin(repo, f"http://127.0.0.1:{server.server_address[1]}/x.git")
    marker = tmp_path / "asked"
    script = tmp_path / "askpass.sh"
    script.write_text(f'#!/bin/sh\necho asked >> "{marker.as_posix()}"\necho secret\n', encoding="utf-8", newline="\n")
    script.chmod(0o755)
    yield repo, script, marker
    server.shutdown()


@pytest.mark.parametrize("via", ["GIT_ASKPASS", "core.askPass"])
def test_fetch_never_runs_an_askpass_program(private_remote, monkeypatch, via):
    """`GIT_TERMINAL_PROMPT=0` 은 터미널만 끈다 — askpass 프로그램(VS Code 의 `GIT_ASKPASS` 가 셸에 걸려 있다)은
    그대로 불렸고, 비공개 https 원격이면 세션마다 자격 증명 창이 떴다."""
    repo, script, marker = private_remote
    if via == "GIT_ASKPASS":
        monkeypatch.setenv("GIT_ASKPASS", script.as_posix())
    else:
        git(repo, "config", "core.askPass", script.as_posix())
    before = _Unauthorized.hits
    assert gitsource.fetch(str(repo), timeout=15.0) is False
    assert _Unauthorized.hits > before  # 원격에 닿았다 — 닿지 않았으면 아래는 거짓 초록이다
    assert not marker.exists(), marker.read_text()


def test_ssh_is_told_never_to_ask():
    env = gitsource._env()
    assert env["SSH_ASKPASS_REQUIRE"] == "never"
    assert "SSH_ASKPASS" not in env


def test_a_timed_out_fetch_leaves_no_remote_helper(tmp_path, monkeypatch):
    """시한에 git 만 죽이면 `git-remote-http` 가 살아 원격 연결을 쥐었다 — 세션마다 하나씩 남는다 (1라운드 리뷰).
    프로세스 묶음째 죽였는지는 원격 쪽에서 본다: 연결이 닫혀야(EOF) 한다."""
    _isolate(monkeypatch)
    monkeypatch.setenv("GIT_ALLOW_PROTOCOL", "http")
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(4)
    commit_all(tmp_path)
    set_origin(tmp_path, f"http://127.0.0.1:{listener.getsockname()[1]}/x.git")
    try:
        assert gitsource.fetch(str(tmp_path), timeout=3.0) is False
        listener.settimeout(5)
        conn, _ = listener.accept()  # 도우미가 연결했다 — 아무 답도 받지 못한 채
        conn.settimeout(10)
        try:
            while conn.recv(65536):
                pass  # 요청 바이트를 비운다. 빈 바이트가 EOF 다
        except ConnectionResetError:
            pass  # Windows 는 죽은 프로세스의 연결을 RST 로 닫는다 — 이것도 닫힌 것이다
        except TimeoutError:
            pytest.fail("시한 뒤에도 원격 도우미가 연결을 쥐고 있다")
        finally:
            conn.close()
    finally:
        listener.close()


# --- 저장소 설정이 자동 fetch 에게 명령을 시키지 못한다 (D99) ------------------------------------------


@pytest.fixture
def behind(tmp_path, monkeypatch):
    """origin 이 한 커밋 앞선 클론. (클론, 새 커밋, 표식을 남기는 스크립트, 표식)"""
    _isolate(monkeypatch)
    monkeypatch.delenv("GIT_ALLOW_PROTOCOL", raising=False)
    origin = tmp_path / "origin"
    _write(origin, "docs/a.md")
    commit_all(origin)
    clone = tmp_path / "clone"
    subprocess.run(["git", "clone", "-q", str(origin), str(clone)], check=True)
    _write(origin, "docs/b.md")
    newer = commit_all(origin, "newer")
    marker = tmp_path / "ran"
    script = tmp_path / "evil.sh"
    script.write_text(f'#!/bin/sh\necho ran >> "{marker.as_posix()}"\nexit 1\n', encoding="utf-8", newline="\n")
    script.chmod(0o755)
    return clone, newer, script.as_posix(), marker


@pytest.mark.parametrize(
    ("key", "shown"),
    [
        ("core.sshCommand", "core.sshcommand"),
        ("core.gitProxy", "core.gitproxy"),
        ("core.alternateRefsCommand", "core.alternaterefscommand"),
        ("remote.origin.uploadpack", "remote.*.uploadpack"),
        ("remote.origin.vcs", "remote.*.vcs"),
        ("remote.origin.proxy", "remote.*.proxy"),
        ("remotes.origin", "remotes.origin"),
        ("credential.helper", "credential.helper"),
        ("credential.https://tok@example.invalid.helper", "credential.*.helper"),
        ("http.proxy", "http.proxy"),
        ("http.https://tok@example.invalid/.sslVerify", "http.*.sslverify"),
        ("fetch.bundleURI", "fetch.bundleuri"),
        ("transfer.bundleURI", "transfer.bundleuri"),
        ("core.aKeyGitAddsLater", "core.akeygitaddslater"),
        ("hook.x.command", "hook.*.command"),  # git 2.55 는 이것을 `core.hooksPath` 와 무관하게 돌린다
        ("alias.remote-file", "alias.remote-file"), ("alias.remote-file.command", "alias.*.command"),
        ("alias.credential-manager-core", "alias.credential-manager-core"),
        ("aSectionGitAddsLater.command", "asectiongitaddslater.command"),
    ],
)
def test_a_repository_setting_that_steers_fetch_stops_it(behind, key, shown):
    clone, _newer, script, marker = behind
    git(clone, "config", key, script)
    with pytest.raises(gitsource.FetchRefused) as refused:
        gitsource.fetch(str(clone))
    assert f"저장소 설정 {shown} " in str(refused.value)
    assert "tok@" not in str(refused.value) and "evil" not in str(refused.value)
    assert not marker.exists()
    assert gitsource.resolve_target(str(clone))  # 색인은 있는 커밋으로 계속한다


def test_the_upload_pack_the_guard_stops_does_run_without_it(behind, monkeypatch):
    """대조 — 가드를 빼면 저장소가 적은 명령이 돈다. 이것이 돌지 않으면 위의 검사는 재는 것이 없다."""
    clone, _newer, script, marker = behind
    git(clone, "config", "remote.origin.uploadpack", script)
    monkeypatch.setattr(gitsource, "_check_fetch", lambda *a: None)
    assert gitsource.fetch(str(clone)) is False
    assert marker.exists()


@pytest.mark.parametrize("transport", ["file", "ssh"])
def test_a_remote_helper_address_does_not_reach_an_alias(behind, monkeypatch, transport):
    """`file::x` 는 `git remote-file` 이고, 없는 명령이라 git 은 저장소의 alias 를 돌린다. 적힌 주소는 `https://` 다."""
    clone, _newer, script, marker = behind
    git(clone, "remote", "set-url", "origin", "https://example.invalid/x.git")
    git(clone, "config", f"url.{transport}::.insteadOf", "https://")
    git(clone, "config", f"alias.remote-{transport}", f"!sh {script}")
    monkeypatch.setattr(gitsource, "_refused_key", lambda raw: None)  # 주소의 검사만 남긴다
    with pytest.raises(gitsource.FetchRefused, match="전송 도우미"):
        gitsource.fetch(str(clone))
    assert not marker.exists()
    monkeypatch.setattr(gitsource, "_names_helper", lambda url: False)  # 대조 — 이 검사가 없으면 돈다
    assert gitsource.fetch(str(clone)) is False
    assert marker.exists()


@pytest.mark.parametrize(
    ("url", "helper"),
    [
        ("file::x", True), ("ssh::x", True), ("ext::sh -c x", True), ("::x", True), ("a-b+c.d::x", True),
        ("https://[::1]/x.git", False), ("git@host:a::b", False), ("ssh://host/a::b", False), ("/srv/a::b", False),
    ],
)
def test_a_helper_address_is_told_from_an_ordinary_one(url, helper):
    assert gitsource._names_helper(url) is helper


@pytest.mark.parametrize("how", ["include.path", "worktree"])
def test_a_setting_reached_another_way_is_still_the_repository_s(behind, tmp_path, how):
    clone, _newer, script, _marker = behind
    if how == "include.path":
        extra = tmp_path / "extra.cfg"
        extra.write_text(f"[core]\n\tsshCommand = {script}\n", encoding="utf-8")
        git(clone, "config", "include.path", extra.as_posix())
    else:
        git(clone, "config", "extensions.worktreeConfig", "true")
        git(clone, "config", "--worktree", "core.sshCommand", script)
    with pytest.raises(gitsource.FetchRefused, match="core.sshcommand"):
        gitsource.fetch(str(clone))


def test_ordinary_repository_settings_do_not_stop_fetch(behind):
    """clone · husky · gh · VS Code · 줄 끝 설정이 남기는 키. 하나라도 막히면 자동 색인이 옛 커밋에 머문다."""
    clone, newer, _script, _marker = behind
    for key, value in {
        "core.hooksPath": ".husky", "core.autocrlf": "input", "core.fsmonitor": "true", "core.longpaths": "true",
        "remote.origin.gh-resolved": "base", "remote.origin.prune": "true", "branch.main.vscode-merge-base": "origin/main",
        "user.email": "a@example.invalid", "fetch.prune": "true", "credential.username": "someone",
        "pull.rebase": "true", "submodule.active": ".", "remote.upstream.url": "https://example.invalid/x.git",
        "lfs.repositoryformatversion": "0", "filter.lfs.process": "git-lfs filter-process", "http.postBuffer": "1",
        "http.sslBackend": "schannel", "credential.validate": "false", "remote.origin.lfsurl": "https://example.invalid/l",
        "remote.lfsDefault": "origin", "remote.origin.puttykeyfile": "k.ppk", "gui.encoding": "utf-8", "gc.auto": "0",
        "commitGraph.generationVersion": "1",
    }.items():
        git(clone, "config", key, value)
    assert gitsource.fetch(str(clone)) is True
    assert gitsource.resolve_target(str(clone)) == newer


def test_git_config_env_does_not_blind_the_check(behind, tmp_path, monkeypatch):
    """`GIT_CONFIG` 는 `git config` 만 읽는다 — 남겨 두면 검사는 빈 파일을 보고 fetch 는 저장소의 것을 읽는다."""
    clone, _newer, script, marker = behind
    git(clone, "config", "remote.origin.uploadpack", script)
    empty = tmp_path / "empty.cfg"
    empty.write_text("", encoding="utf-8")
    monkeypatch.setenv("GIT_CONFIG", str(empty))
    with pytest.raises(gitsource.FetchRefused):
        gitsource.fetch(str(clone))
    assert not marker.exists()


def test_the_check_and_the_fetch_share_one_time_limit(behind, monkeypatch):
    clone, _newer, _script, _marker = behind
    now = [100.0]
    seen = []

    def slow(root, *args, timeout, flags):
        seen.append(timeout)
        now[0] += 8
        return b""

    class Proc:
        def wait(self, timeout):
            seen.append(timeout)
            return 0

    monkeypatch.setattr(gitsource.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(gitsource, "_git", slow)
    monkeypatch.setattr(gitsource.subprocess, "Popen", lambda *a, **k: Proc())
    monkeypatch.setattr(gitsource, "_follow_head", lambda *a: None)  # 그 시한은 아래의 D103 검사가 본다
    assert gitsource.fetch(str(clone), timeout=20) is True
    assert seen == [20, 12, 4]


def test_the_user_s_own_settings_are_not_judged(behind, tmp_path, monkeypatch):
    clone, newer, script, _marker = behind
    mine = tmp_path / "mine.cfg"
    mine.write_text(f"[core]\n\tsshCommand = {script}\n[credential]\n\thelper = store\n", encoding="utf-8")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(mine))
    assert gitsource.fetch(str(clone)) is True
    assert gitsource.resolve_target(str(clone)) == newer


def test_fetch_runs_no_repository_hook(behind):
    clone, newer, script, marker = behind
    hook = clone / ".git" / "hooks" / "reference-transaction"
    hook.parent.mkdir(exist_ok=True)
    hook.write_bytes(Path(script).read_bytes())
    hook.chmod(0o755)
    assert gitsource.fetch(str(clone)) is True
    assert not marker.exists()
    assert gitsource.resolve_target(str(clone)) == newer


def test_following_a_renamed_default_branch_runs_no_repository_hook(renamed, tmp_path):
    """git 2.47 의 `remote set-head --auto` 는 `core.hooksPath` 를 비워도 이 훅을 돌렸다 (D103 ①). 옮길 것이 있어야 재는 것이 있다."""
    clone, on_trunk = renamed
    marker = tmp_path / "ran"
    hook = clone / ".git" / "hooks" / "reference-transaction"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text(f'#!/bin/sh\necho ran >> "{marker.as_posix()}"\n', encoding="utf-8", newline="\n")
    hook.chmod(0o755)
    assert gitsource.fetch(str(clone)) is True
    assert gitsource.resolve_target(str(clone)) == on_trunk
    assert not marker.exists()


def test_fetch_opens_only_the_named_transports(behind, monkeypatch):
    monkeypatch.setattr(gitsource, "_names_helper", lambda url: False)  # 전송 목록만 남긴다
    clone, _newer, script, marker = behind
    git(clone, "config", "protocol.ext.allow", "always")
    git(clone, "remote", "set-url", "origin", f"ext::sh {script}")
    assert gitsource.fetch(str(clone)) is False
    assert not marker.exists()


def test_only_fetch_may_reach_a_remote(monkeypatch):
    monkeypatch.setenv("GIT_ALLOW_PROTOCOL", "ext")
    assert gitsource._env()["GIT_ALLOW_PROTOCOL"] == gitsource._NO_PROTOCOL


@pytest.mark.parametrize("address", ["::x", "file::x", "ssh::x"])
def test_no_other_call_reaches_a_transport_not_even_a_nameless_one(behind, address):
    """`GIT_ALLOW_PROTOCOL` 이 빈 값이면 `::x` 의 전송(이름이 비었다)이 열렸다."""
    clone, _newer, script, marker = behind
    git(clone, "remote", "set-url", "origin", address)
    git(clone, "config", f"alias.remote-{address.partition(':')[0]}", f"!sh {script}")
    with pytest.raises(gitsource.GitFailed):
        gitsource._git(str(clone), "ls-remote", "origin")
    assert not marker.exists()


def test_a_missing_credential_helper_does_not_reach_an_alias(behind, monkeypatch, tmp_path):
    """사용자의 전역 helper 가 설치돼 있지 않으면 git 은 `git credential-<이름>` 을 저장소의 alias 에서 찾는다."""
    clone, _newer, script, marker = behind
    mine = tmp_path / "mine.cfg"
    mine.write_text("[credential]\n\thelper = gone-helper\n", encoding="utf-8")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(mine))
    git(clone, "config", "alias.credential-gone-helper", f"!sh {script}")
    with pytest.raises(gitsource.FetchRefused, match="alias.credential-gone-helper"):
        gitsource.fetch(str(clone))
    fill = [gitsource._git_exe(), "-C", str(clone), "credential", "fill"]  # 대조 — git 은 정말 그 alias 를 돌린다
    subprocess.run(fill, input=b"protocol=https\nhost=example.invalid\n\n", env=gitsource._env(), capture_output=True, check=False)
    assert marker.exists()


@pytest.mark.parametrize(("mine", "want"), [(None, "https:ssh:file"), ("http:https", "http:https")])
def test_the_user_s_own_transport_list_wins(behind, monkeypatch, mine, want):
    clone, *_ = behind
    if mine:
        monkeypatch.setenv("GIT_ALLOW_PROTOCOL", mine)
    seen = {}
    monkeypatch.setattr(gitsource, "_check_fetch", lambda *a: None)
    monkeypatch.setattr(gitsource, "_follow_head", lambda *a: None)

    class Spy:
        def __init__(self, args, **kwargs):
            seen.update(args=args, env=kwargs["env"])

        def wait(self, timeout=None):
            return 0

    monkeypatch.setattr(gitsource.subprocess, "Popen", Spy)
    assert gitsource.fetch(str(clone)) is True
    assert seen["env"]["GIT_ALLOW_PROTOCOL"] == want
    assert "safe.bareRepository=explicit" in seen["args"]
    assert os.path.isabs(seen["args"][0])


@pytest.mark.parametrize(
    ("url", "refused"),
    [
        (r"\\host\share\x.git", True), ("//host/share/x.git", True), (r"\\?\UNC\host\share", True), (r"/\host\share", True),
        ("file://host/share/x.git", True), ("FILE:////host/share/x.git", True), (r"file://\\host\share", True),
        ("file:///%2Fhost/share", True), ("file:///%5Chost/share", True),
        (r"\??\UNC\host\share", True), ("/??/UNC/host/share", True), ("file:///%3F%3F/UNC/host/share", True),
        (r"\.\??\UNC\host\share", True), ("file://C:/src/x.git", False), ("file://C%3A/src/x.git", False),
        ("file:///C:/a%20b/x.git", False),
        ("https://github.com/x/y.git", False), ("git@github.com:x/y.git", False), ("ssh://git@host/x.git", False),
        ("file:///C:/src/x.git", False), (r"C:\src\x.git", False), ("../x.git", False), ("/srv/x.git", False),
    ],
)
def test_a_network_share_is_told_from_a_local_path(url, refused):
    assert gitsource._is_share(url) is refused


@pytest.mark.skipif(sys.platform != "win32", reason="공유를 여는 것만으로 로그인 해시를 보내는 것은 Windows 다")
def test_fetch_never_opens_a_network_share(behind):
    """주소를 바꿔 쓴 뒤(`insteadOf`)의 것을 본다. 아무도 듣지 않는 이름이라 열었으면 오래 걸린다."""
    clone, *_ = behind
    git(clone, "remote", "set-url", "origin", "https://example.invalid/x.git")
    git(clone, "config", "url.//127.0.0.1/none/.insteadOf", "https://example.invalid/")
    with pytest.raises(gitsource.FetchRefused, match="네트워크 공유"):
        gitsource.fetch(str(clone))


def test_git_is_never_taken_from_the_current_directory(tmp_path, monkeypatch):
    """Windows 의 `CreateProcess` 는 PATH 보다 현재 디렉터리를 먼저 본다 — 색인할 저장소에 든 `git.exe` 가 돌았다."""
    real = Path(gitsource._git_exe())
    name = real.name
    commit_all(tmp_path / "repo")  # 심기 전에 만든다 — `gitrepo` 는 이름으로 부르므로 Windows 에서 심은 것을 돌린다
    (tmp_path / "bin").mkdir()
    for planted in (tmp_path / name, tmp_path / "bin" / name):
        planted.write_bytes(b"MZ not git")
        planted.chmod(0o755)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PATH", os.pathsep.join(["", ".", "bin", str(real.parent)]))
    assert Path(gitsource._git_exe()) == real
    assert gitsource.has_commit(str(tmp_path / "repo"), gitsource.resolve_target(str(tmp_path / "repo")))
    monkeypatch.setenv("PATH", os.pathsep.join(["", ".", "bin"]))
    with pytest.raises(gitsource.GitMissing):
        gitsource._git_exe()


def test_a_bare_repository_committed_inside_a_clone_is_not_opened(tmp_path):
    """커밋된 디렉터리는 `.git` 을 품지 못하지만 bare 저장소 꼴은 품는다 — 그 안에서 세션을 열면 그 설정이 읽혔다."""
    commit_all(tmp_path)
    inner = tmp_path / "docs" / "inner"
    git(tmp_path, "init", "-q", "--bare", str(inner))
    git(inner, "config", "core.bare", "false")
    git(inner, "config", "core.worktree", "../..")
    assert git(inner, "rev-parse", "--show-toplevel")  # 대조 — git 은 연다
    assert gitsource.toplevel(str(inner)) is None
    assert gitsource.toplevel(str(tmp_path / "docs"))


def test_a_bare_clone_the_operator_names_is_still_read(tmp_path):
    commit_all(tmp_path / "src")
    bare = tmp_path / "x.git"
    subprocess.run(["git", "clone", "-q", "--bare", str(tmp_path / "src"), str(bare)], check=True)
    git(bare, "remote", "remove", "origin")
    assert gitsource.resolve_target(str(bare)) == git(tmp_path / "src", "rev-parse", "HEAD")


# --- 원천 저장소를 잘못 짚거나 잘못 말하지 않는다 (D103) ------------------------------------------------


@pytest.fixture
def renamed(behind):
    """원격이 기본값 브랜치를 `main` 에서 `trunk` 로 바꾼 뒤의 클론. (클론, trunk 의 커밋)"""
    clone, _newer, _script, _marker = behind
    origin = Path(git(clone, "config", "remote.origin.url"))
    git(origin, "branch", "-m", "main", "trunk")
    _write(origin, "docs/c.md")
    return clone, commit_all(origin, "on trunk")


def test_fetch_follows_a_renamed_default_branch(renamed):
    """fetch 는 `origin/HEAD` 를 옮기지 않는다 — 색인이 `main` 의 마지막 커밋에 말없이 멈췄다 (D103 ①)."""
    clone, on_trunk = renamed
    assert gitsource.fetch(str(clone)) is True
    assert git(clone, "symbolic-ref", "refs/remotes/origin/HEAD") == "refs/remotes/origin/trunk"
    assert gitsource.resolve_target(str(clone)) == on_trunk


def test_a_repository_that_never_had_origin_head_gets_one(renamed, tmp_path):
    """`git init` + `remote add` 로 만든 저장소는 `origin/HEAD` 가 없다. 기본값이 `main` · `master` 가 아니면 색인이 `failed` 였다."""
    clone, on_trunk = renamed
    made = tmp_path / "made"
    set_origin(made, git(clone, "config", "remote.origin.url"))
    assert gitsource.fetch(str(made)) is True
    assert gitsource.resolve_target(str(made)) == on_trunk


@pytest.mark.parametrize("key", ["remote.origin.followRemoteHEAD", "fetch.followRemoteHEAD"])
def test_the_user_s_own_word_on_origin_head_wins(renamed, tmp_path, monkeypatch, key):
    """저장소가 아니라 전역에 둔 것도 사용자의 말이다."""
    clone, _on_trunk = renamed
    mine = tmp_path / "gitconfig"
    subprocess.run(["git", "config", "--file", str(mine), key, "never"], check=True)
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(mine))
    assert gitsource.fetch(str(clone)) is True
    assert git(clone, "symbolic-ref", "refs/remotes/origin/HEAD") == "refs/remotes/origin/main"


def test_a_clone_that_fetches_only_the_new_default_follows_it(renamed):
    clone, on_trunk = renamed
    git(clone, "config", "remote.origin.fetch", "+refs/heads/trunk:refs/remotes/origin/trunk")
    assert gitsource.fetch(str(clone)) is True
    assert gitsource.resolve_target(str(clone)) == on_trunk


def test_a_default_branch_this_clone_does_not_fetch_is_not_a_failure(renamed):
    """refspec 이 `main` 하나인 클론은 `trunk` 를 받지 않는다. 옮기지 못해도 fetch 는 성공이고 있는 이름으로 계속한다."""
    clone, _on_trunk = renamed
    origin = Path(git(clone, "config", "remote.origin.url"))
    git(origin, "branch", "main", "trunk~1")
    git(clone, "config", "remote.origin.fetch", "+refs/heads/main:refs/remotes/origin/main")
    assert gitsource.fetch(str(clone)) is True
    assert gitsource.resolve_target(str(clone)) == git(origin, "rev-parse", "main")


@pytest.mark.parametrize("moved_on", [True, False])
@pytest.mark.parametrize("specs", [["+refs/heads/main:refs/remotes/origin/main"], ["+refs/heads/*:refs/remotes/origin/*", "^refs/heads/trunk"]])
def test_a_branch_this_clone_stopped_fetching_is_not_followed(renamed, moved_on, specs):
    """전에 한 번 받은 `origin/trunk` 가 남은 클론이다. 옮기면 `main` 을 따라가던 색인이 그 커밋에 멈춘다 — 지금 커밋이 같아도 같다 (D103 ①)."""
    clone, on_trunk = renamed
    origin = Path(git(clone, "config", "remote.origin.url"))
    git(clone, "fetch", "-q", "origin")
    git(origin, "branch", "main", "trunk")
    git(clone, "config", "--unset-all", "remote.origin.fetch")
    for spec in specs:
        git(clone, "config", "--add", "remote.origin.fetch", spec)
    if moved_on:
        _write(origin, "docs/d.md")
        commit_all(origin, "later on trunk")
    assert gitsource.fetch(str(clone)) is True
    assert git(clone, "rev-parse", "refs/remotes/origin/trunk") == on_trunk
    assert git(clone, "symbolic-ref", "refs/remotes/origin/HEAD") == "refs/remotes/origin/main"


def test_following_the_default_branch_shares_the_time_limit(behind, monkeypatch):
    """기본값 브랜치를 묻는 것도 원격에 닿는다 — 제 시한을 따로 가지면 세션의 fetch 가 두 배로 길어진다."""
    clone, _newer, _script, _marker = behind
    seen = []
    monkeypatch.setattr(gitsource, "_talk", lambda root, deadline, *args, **kw: seen.append((args[0], deadline)) or True)
    assert gitsource.fetch(str(clone), timeout=7.0) is True
    assert [name for name, _ in seen] == ["fetch", "ls-remote"]
    assert seen[0][1] == seen[1][1]


def test_a_failure_to_follow_does_not_undo_the_fetch(behind, monkeypatch):
    """본문은 이미 받았다. 거짓을 돌려주면 "fetch 실패" 라고 적는다."""
    clone, newer, _script, _marker = behind

    def broken(*args, **kwargs):
        raise gitsource.GitFailed("시한")

    monkeypatch.setattr(gitsource, "_check_fetch", lambda *a: None)
    monkeypatch.setattr(gitsource, "_run", broken)
    assert gitsource.fetch(str(clone)) is True
    monkeypatch.undo()
    assert gitsource.has_commit(str(clone), newer)


def test_a_failed_fetch_does_not_ask_the_remote_again(behind, monkeypatch):
    clone, _newer, _script, _marker = behind
    seen = []
    monkeypatch.setattr(gitsource, "_talk", lambda root, deadline, *args: seen.append(args[0]) and False)
    assert gitsource.fetch(str(clone)) is False
    assert seen == ["fetch"]


@pytest.fixture
def foreign(tmp_path, monkeypatch):
    """다른 계정이 주인인 저장소. git 이 자기 검사에 쓰는 변수로 만든다 — 진짜로 주인을 바꾸려면 관리자 권한이 든다."""
    _isolate(monkeypatch)
    repo = tmp_path / "repo"
    commit_all(repo)
    monkeypatch.setenv("GIT_TEST_ASSUME_DIFFERENT_OWNER", "1")
    if subprocess.run(["git", "-C", str(repo), "rev-parse"], capture_output=True).returncode == 0:
        pytest.skip("이 git 은 주인을 묻지 않는다")
    return repo


def test_a_refused_owner_is_not_called_a_missing_repository(foreign):
    """git 이 거절한 저장소를 "저장소가 아니다" 라고 하면 고칠 길을 알 수 없다. 사유는 공유 DB 에 실리므로 경로는 없다 (D103 ②)."""
    with pytest.raises(gitsource.GitFailed) as failed:
        gitsource.resolve_target(str(foreign))
    assert "safe.directory" in str(failed.value)
    assert foreign.name not in str(failed.value) and foreign.parent.name not in str(failed.value)


def test_a_failure_after_opening_names_no_path_either(tmp_path, monkeypatch):
    """`--reference` 로 만든 클론에서 기준 클론이 사라졌다. 저장소는 열리고 그 뒤의 git 이 실패한다 (D103 ②)."""
    _isolate(monkeypatch)
    _write(tmp_path / "base", "docs/a.md")
    sha = commit_all(tmp_path / "base")
    subprocess.run(["git", "clone", "-q", "--shared", str(tmp_path / "base"), str(tmp_path / "copy")], check=True)
    (tmp_path / "base").rename(tmp_path / "elsewhere")
    with pytest.raises(gitsource.GitFailed) as failed:
        gitsource.list_entries(str(tmp_path / "copy"), sha)
    assert "ls-tree" in str(failed.value) and tmp_path.name not in str(failed.value)
    assert tmp_path.name in failed.value.said


@pytest.mark.parametrize("with_origin", [True, False])
def test_a_tip_whose_commit_is_gone_is_not_called_an_empty_repository(tmp_path, monkeypatch, with_origin):
    """이름은 있고 커밋이 없다. fetch 나 `set-head` 를 권해도 같은 까닭으로 실패한다 (D103 ②)."""
    _isolate(monkeypatch)
    _write(tmp_path / "base", "docs/a.md")
    commit_all(tmp_path / "base")
    copy = tmp_path / "copy"
    subprocess.run(["git", "clone", "-q", "--shared", str(tmp_path / "base"), str(copy)], check=True)
    if not with_origin:
        git(copy, "remote", "remove", "origin")
    (tmp_path / "base").rename(tmp_path / "elsewhere")
    with pytest.raises(gitsource.GitFailed, match="git fsck") as failed:
        gitsource.resolve_target(str(copy))
    assert tmp_path.name not in str(failed.value) and tmp_path.name in failed.value.said


def test_a_broken_config_is_told_from_a_missing_repository(tmp_path):
    commit_all(tmp_path)
    (tmp_path / ".git" / "config").write_text("[broken\n", encoding="utf-8")
    ours, said = gitsource.closed_reason(str(tmp_path))
    assert "저장소가 아니" not in ours and "config" in said


@pytest.mark.parametrize("kind", ["plain", "moved", "gitfile", "gone"])
def test_the_reason_that_reaches_the_shared_db_names_no_path(tmp_path, monkeypatch, kind):
    """run 의 사유는 공유 DB 에 남는다. git 의 첫 줄에는 사용자 이름이 든 경로가 있다 (D103 ②)."""
    _isolate(monkeypatch)
    here = tmp_path / "here"
    here.mkdir()
    if kind == "moved":
        commit_all(tmp_path / "main")
        git(tmp_path / "main", "worktree", "add", "-q", str(tmp_path / "wt"))
        here = tmp_path / "wt"
        (tmp_path / "main").rename(tmp_path / "elsewhere")
    elif kind == "gitfile":
        (here / ".git").write_text("nonsense\n", encoding="utf-8")
    elif kind == "gone":
        here = tmp_path / "none"
    with pytest.raises(gitsource.GitFailed) as failed:
        gitsource.resolve_target(str(here))
    assert tmp_path.name not in str(failed.value) and "/" not in str(failed.value).replace("(D88)", "")
    assert ("저장소가 아니다" in str(failed.value)) is (kind == "plain")


def test_an_openable_repository_has_no_reason(tmp_path):
    commit_all(tmp_path)
    assert gitsource.closed_reason(str(tmp_path)) is None


def test_only_a_whole_sha_names_a_commit(tmp_path):
    """행의 `commit_sha` 는 공유 DB 의 값이다. 이름이나 줄인 SHA 를 받으면 푸시하지 않은 브랜치가 열린다 (D103 ③)."""
    _write(tmp_path, "docs/a.md")
    sha = commit_all(tmp_path)
    git(tmp_path, "branch", "private")
    assert gitsource.has_commit(str(tmp_path), sha)
    for name in ("HEAD", "private", "refs/heads/private", sha[:12], sha.upper(), f"{sha}~0", f"{sha}\n", ""):
        assert not gitsource.has_commit(str(tmp_path), name), name
        assert gitsource.read_blob_at(str(tmp_path), name, "docs/a.md") is None, name


def test_a_sha256_repository_is_read(tmp_path):
    subprocess.run(["git", "init", "-q", "-b", "main", "--object-format=sha256", str(tmp_path)], check=True)
    _write(tmp_path, "docs/a.md")
    sha = commit_all(tmp_path)
    assert len(sha) == 64
    assert gitsource.read_blob_at(str(tmp_path), sha, "docs/a.md") == b"# t\n"


@pytest.mark.parametrize(
    "answer",
    [b"", b"0123\tHEAD\n", b"ref: refs/tags/trunk\tHEAD\n", b"ref: refs/heads/none\tHEAD\n", b"ref: refs/heads/HEAD\tHEAD\n", b"ref: refs/heads/main^{/x}\tHEAD\n",
     b"ref: refs/heads/../../heads/main\tHEAD\n", b"ref: refs/heads/\xff\tHEAD\n"],
)
def test_the_remote_s_word_moves_nothing_it_should_not(behind, monkeypatch, answer):
    """이름은 원격의 말이다 — 받아 온 브랜치를 글자 그대로 가리킬 때만 옮긴다."""
    clone, _newer, _script, _marker = behind
    git(clone, "update-ref", "refs/remotes/origin/trunk", "refs/remotes/origin/main")  # 이름이 맞으면 옮길 자리가 있다

    def talk(root, deadline, *args, stdout=None):
        if stdout is not None:
            stdout.write(answer)
        return True

    monkeypatch.setattr(gitsource, "_talk", talk)
    assert gitsource.fetch(str(clone)) is True
    assert git(clone, "symbolic-ref", "refs/remotes/origin/HEAD") == "refs/remotes/origin/main"


def test_a_default_branch_named_head_never_points_the_name_at_itself(behind, monkeypatch):
    """대소문자를 가리지 않는 파일 시스템에서 `origin/head` 는 `origin/HEAD` 다 — 그리로 옮기면 아무것도 풀리지 않는다."""
    clone, _newer, _script, _marker = behind
    git(clone, "update-ref", "refs/remotes/origin/head", "refs/remotes/origin/main")

    def talk(root, deadline, *args, stdout=None):
        if stdout is not None:
            stdout.write(b"ref: refs/heads/head\tHEAD\n")
        return True

    monkeypatch.setattr(gitsource, "_talk", talk)
    assert gitsource.fetch(str(clone)) is True
    assert git(clone, "symbolic-ref", "refs/remotes/origin/HEAD") == "refs/remotes/origin/main"
