"""D88. 커밋 트리를 읽는 git 호출 — DB 없이 세 OS 에서 돈다."""

from __future__ import annotations

import subprocess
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


def test_read_blobs_missing_is_git_failed(tmp_path):
    commit_all(tmp_path)
    with pytest.raises(gitsource.GitFailed):
        gitsource.read_blobs(str(tmp_path), ["0" * 40])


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
    with pytest.raises(gitsource.GitFailed, match="fetch"):
        gitsource.resolve_target(str(tmp_path))


def test_read_blob_at(tmp_path):
    _write(tmp_path, "docs/한글 이름.md", b"x\n")
    sha = commit_all(tmp_path)
    assert gitsource.read_blob_at(str(tmp_path), sha, "docs/한글 이름.md") == b"x\n"
    assert gitsource.read_blob_at(str(tmp_path), sha, "docs/none.md") is None
    assert gitsource.read_blob_at(str(tmp_path), "1" * 40, "docs/한글 이름.md") is None
    assert gitsource.read_blob_at(str(tmp_path), "", "docs/한글 이름.md") is None
    assert gitsource.read_blob_at(str(tmp_path), sha, "docs") is None  # 트리는 blob 이 아니다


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
