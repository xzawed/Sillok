"""검사용 Git 저장소 (D88).

ingest 의 원천은 커밋 트리다 — 나무를 파일로 쓰고 나서 **커밋해야** 색인된다.
작성자·서명 설정은 `-c` 로만 준다. 사용자의 전역 설정(서명 강제·훅)에 기대지 않는다.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

_IDENTITY = [
    "-c", "user.name=sillok-test", "-c", "user.email=test@example.invalid",
    "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null", "-c", "core.autocrlf=false",
]


def git(root: Path, *args: str, input: bytes | None = None, env: dict[str, str] | None = None) -> str:
    done = subprocess.run(
        ["git", *_IDENTITY, "-C", str(root), *args],
        input=input, capture_output=True, check=True, env={**os.environ, **env} if env else None,
    )
    return done.stdout.decode("utf-8", "replace").strip()


def init(root: Path) -> None:
    if not (root / ".git").exists():
        root.mkdir(parents=True, exist_ok=True)
        git(root, "init", "-q", "-b", "main")


def commit_all(root: Path, message: str = "t", at: int | None = None) -> str:
    """작업 트리 전부를 커밋하고 SHA 를 돌려준다. 저장소가 아니면 만든다. `at` 은 committer 시각(유닉스 초)이다."""
    init(root)
    git(root, "add", "-A")
    stamp = {"GIT_COMMITTER_DATE": f"@{at} +0000", "GIT_AUTHOR_DATE": f"@{at} +0000"} if at is not None else None
    git(root, "commit", "-q", "--allow-empty", "--no-verify", "-m", message, env=stamp)
    return git(root, "rev-parse", "HEAD")


def set_origin(root: Path, url: str) -> None:
    init(root)
    try:
        git(root, "remote", "remove", "origin")
    except subprocess.CalledProcessError:
        pass
    git(root, "remote", "add", "origin", url)


def add_entry(root: Path, mode: str, oid: str, path: str, message: str = "entry") -> str:
    """작업 트리 없이 인덱스에 항목을 넣고 커밋한다 — 링크(120000)·서브모듈(160000)을 Windows 에서도 만든다."""
    init(root)
    # Windows 의 git 은 NTFS 가 못 만드는 이름(줄바꿈 · 제어 문자)을 인덱스에 넣지 않는다 — 파일을 만들지 않는 길이라 끈다.
    git(root, "-c", "core.protectNTFS=false", "update-index", "--add", "--cacheinfo", f"{mode},{oid},{path}")
    git(root, "commit", "-q", "--no-verify", "-m", message)
    return git(root, "rev-parse", "HEAD")


def blob(root: Path, data: bytes) -> str:
    init(root)
    return git(root, "hash-object", "-w", "--stdin", input=data)


def drop_blob(root: Path, commit: str, path: str) -> str:
    """그 커밋의 그 경로의 blob 객체 파일을 지운다 — 트리는 남고 blob 만 없다(부분 클론과 같다, D88 ⑤).
    느슨한 객체여야 한다 — `commit_all` 직후의 저장소가 그렇다."""
    oid = git(root, "rev-parse", f"{commit}:{path}")
    loose = root / ".git" / "objects" / oid[:2] / oid[2:]
    loose.chmod(0o644)
    loose.unlink()
    return oid


def ingest(dsn: str, project: str, root: Path, **kwargs):
    """나무를 커밋하고 색인한다 (D88). 옛 검사의 `service.ingest(DSN, PROJECT, str(tmp_path))` 자리다."""
    from sillok import service

    commit_all(Path(root))
    return service.ingest(dsn, project, str(root), **kwargs)
