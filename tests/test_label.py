"""인스턴스의 라벨과 뿌리 (D88 ⑦ · D89 ⑤ · D90 ③). DB 가 필요 없다 — 세 OS 의 호스트에서 돈다."""

from __future__ import annotations

from pathlib import Path

import pytest

from sillok import gitsource, service

import gitrepo


def test_sillok_project_wins_and_is_folded(tmp_path):
    """D108 — 직접 준 라벨도 유도한 라벨처럼 접는다."""
    gitrepo.init(tmp_path)
    gitrepo.set_origin(tmp_path, "https://example.invalid/Owner/Other.git")
    assert service.instance_label("MyProj", str(tmp_path)) == "myproj"


@pytest.mark.parametrize(
    ("url", "label"),
    [
        ("https://github.com/xzawed/Sillok.git", "sillok"),
        ("git@github.com:xzawed/Sillok.git", "sillok"),
        ("https://example.invalid/a/Repo/", "repo"),
        ("C:\\src\\Local.Repo", "local.repo"),
    ],
)
def test_the_origin_name_is_folded(tmp_path, url, label):
    """`origin` 의 마지막 성분에서 `.git` 을 떼고 소문자로 접는다 (D90 ③)."""
    gitrepo.init(tmp_path)
    gitrepo.set_origin(tmp_path, url)
    assert service.instance_label("", str(tmp_path)) == label


@pytest.mark.parametrize(
    ("url", "origin"),
    [
        ("https://github.com/xzawed/Sillok.git", "github.com/xzawed/sillok"),
        ("git@github.com:xzawed/Sillok.git", "github.com/xzawed/sillok"),
        ("ssh://git@ssh.github.com:443/xzawed/Sillok", "github.com/xzawed/sillok"),
        ("https://user:to@ken@GitHub.com:8443//xzawed/Sillok.git/?token=x#y", "github.com/xzawed/sillok"),
        ("https://github.com/xzawed/Sillok#token", "github.com/xzawed/sillok"),
        ("github-work:xzawed/sillok", "github-work/xzawed/sillok"),
        ("https://[::1]:3000/a/b", "[::1]/a/b"),
        # PC 의 경로는 비교할 수 없고, 실으면 사용자 이름이 공유 DB 로 간다
        ("C:\\Users\\me\\sillok", None),
        ("C:/Users/me/sillok", None),
        ("/home/me/sillok.git", None),
        ("../sillok", None),
        ("file:///home/me/sillok", None),
        ("\\\\server\\share\\sillok", None),
        ("\\\\?\\C:\\Users\\me\\sillok", None),
        ("ext::ssh -i /home/me/key host/x", None),
        ("git+ssh://git@www.example.com/a/b", "example.com/a/b"),
        ("ssh://git@altssh.bitbucket.org:443/a/b.git", "bitbucket.org/a/b"),
        ("https://user:12/ken@github.com/me/app", None),   # 토큰에 `/` 가 있으면 조각이 경로에 남는다
        ("https://host.example/a:b/c", None),
        ("https://host.example/a b/c", None),
        ("https://host.example/a\x7f/c", None),
        ("https://ssh.example.com/a/b", "ssh.example.com/a/b"),  # 아는 호스트만 접는다
        ("ssh://git@altssh.gitlab.com:443/a/b.git", "gitlab.com/a/b"),
        ("https://github.com/", None),
        ("https://github.com/.git", None),
        ("https://github.com/" + "a" * 400, None),
    ],
)
def test_the_origin_is_the_same_for_every_way_to_clone_and_carries_no_secret(tmp_path, url, origin):
    """D102 ①. 호스트와 경로만이다 — 사용자 · 토큰 · 포트 · 질의는 버린다."""
    gitrepo.init(tmp_path)
    gitrepo.set_origin(tmp_path, url)
    assert gitsource.repo_origin(str(tmp_path)) == origin


def test_the_first_url_is_the_one_fetch_uses(tmp_path):
    gitrepo.init(tmp_path)
    gitrepo.set_origin(tmp_path, "https://github.com/up/x.git")
    gitrepo.git(tmp_path, "config", "--add", "remote.origin.url", "https://gitlab.com/mirror/x.git")
    assert gitsource.repo_origin(str(tmp_path)) == "github.com/up/x"


def test_no_origin_is_unknown(tmp_path):
    gitrepo.init(tmp_path)
    assert gitsource.repo_origin(str(tmp_path)) is None
    assert gitsource.repo_origin(str(tmp_path / "없음")) is None


@pytest.mark.parametrize(
    ("one", "two", "same"),
    [
        ("github.com/a/x", "github.com/a/x", True),
        ("github.com/a/x", "github.com/b/x", False),       # 포크
        ("github.com/a/x", "gitlab.com/a/x", False),
        ("github-work/a/x", "github.com/a/x", True),       # `~/.ssh/config` 의 별칭
        ("github-work/b/x", "github.com/a/x", False),
        ("github.com-work/a/x", "github.com/a/x", True),   # 계정이 둘일 때 흔한 꼴
        ("github.com-work/b/x", "github.com/a/x", False),
        ("git.xn--p1ai/a/x", "github.com/a/x", False),     # 실제 최상위 도메인이다
        ("my-git.corp.com/a/x", "github.com/a/x", False),
    ],
)
def test_a_host_that_cannot_be_a_domain_is_an_ssh_alias(one, two, same):
    assert gitsource.same_origin(one, two) is same and gitsource.same_origin(two, one) is same


def test_without_origin_the_toplevel_name_is_folded(tmp_path):
    root = tmp_path / "My Repo"
    (root / "docs").mkdir(parents=True)
    gitrepo.init(root)
    # 하위 디렉터리에서 떠도 최상위 이름이다 (D88 ⑦).
    assert service.instance_label("", str(root / "docs")) is None  # 공백은 D25 가 거절한다 — 라벨이 없는 인스턴스다
    plain = tmp_path / "Plain"
    (plain / "docs").mkdir(parents=True)
    gitrepo.init(plain)
    assert service.instance_label("", str(plain / "docs")) == "plain"


def test_a_directory_that_is_not_a_repository_still_has_a_label(tmp_path):
    """저장소가 아니어도 라벨은 있다 — ingest 는 D88 ⑥ 의 `failed` 로 끝난다 (D90 ③)."""
    lone = tmp_path / "Lone"
    lone.mkdir()
    assert service.instance_label("", str(lone)) == "lone"


def test_an_invalid_configured_label_means_no_label(tmp_path):
    assert service.instance_label("has space", str(tmp_path)) is None


def test_require_label_order_and_messages():
    """형식이 먼저, 그다음 라벨이다 (D89 ④). 라벨이 없으면 그 사실을 말한다."""
    with pytest.raises(service.ValidationFailed, match="project required"):
        service.require_label("", "sillok")
    with pytest.raises(service.ValidationFailed) as caught:
        service.require_label("t_other", "sillok")
    assert str(caught.value) == service.LABEL_MISMATCH_MESSAGE
    # 형식이 라벨보다 먼저다 (D89 ④) — 라벨이 없는 인스턴스에 project 없이 와도 형식의 문구다 (1라운드 리뷰).
    with pytest.raises(service.ValidationFailed, match="^project must be a string$"):
        service.require_label(None, None)
    with pytest.raises(service.ValidationFailed) as caught:
        service.require_label("sillok", None)
    assert str(caught.value) == service.NO_LABEL_MESSAGE
    assert service.require_label("sillok", "sillok") == "sillok"
    assert service.require_label("Sillok", "sillok") == "sillok"  # D108 — CLI 의 `--project` 와 HTTP 가 같이 지난다


CONTRACT = Path(__file__).resolve().parents[1] / "docs" / "service-and-mcp.md"


@pytest.mark.skipif(not CONTRACT.exists(), reason="test 이미지에는 docs/ 가 없다 — 호스트에서 돈다")
def test_the_fixed_messages_match_the_contract_copy():
    """고정 문구의 사본은 docs/service-and-mcp.md 의 VALIDATION 행이다 — 갈라지면 사본이 틀린 것이다."""
    doc = CONTRACT.read_text(encoding="utf-8")
    for message in (service.LABEL_MISMATCH_MESSAGE, service.NO_LABEL_MESSAGE, service.FORCE_MESSAGE):
        assert f"`{message}`" in doc, message


def test_the_root_is_the_git_toplevel(tmp_path):
    """뿌리는 workspace 를 git 최상위로 올린 것이다 (D88 ⑦). 저장소가 아니면 그대로다."""
    (tmp_path / "docs").mkdir()
    gitrepo.init(tmp_path)
    assert Path(service.workspace_root(str(tmp_path / "docs"))).resolve() == tmp_path.resolve()
    lone = tmp_path.parent / f"{tmp_path.name}-lone"
    lone.mkdir()
    assert service.workspace_root(str(lone)) == str(lone)


def test_a_subdirectory_of_the_same_repository_is_the_same_tree(tmp_path):
    """D37 의 같은 나무 판정은 올린 뒤에 한다 (D88 ⑦)."""
    (tmp_path / "docs").mkdir()
    gitrepo.init(tmp_path)
    got = service.resolve_workspace(str(tmp_path / "docs"), str(tmp_path))
    assert Path(got).resolve() == tmp_path.resolve()


def _ingest_spy(monkeypatch):
    """색인에 닿은 project 를 적는다 — DB 에 붙지 않는다."""
    seen: list[str] = []
    run = {"run_id": 1, "status": "ok", "files_seen": 0, "files_changed": 0, "files_deleted": 0, "files_failed": 0,
           "chunks_upserted": 0, "skipped": [], "failed": []}
    monkeypatch.setattr(service, "ingest", lambda dsn, project, workspace, **kw: seen.append(project) or run)
    return seen


def test_the_http_face_refuses_a_project_that_is_not_the_label(tmp_path, monkeypatch):
    """`api.py` 의 `require_label` 줄을 빼면 이 문으로 남의 라벨이 색인된다 (D89 ⑤, 1라운드 리뷰)."""
    from fastapi.testclient import TestClient

    from sillok import api
    from sillok.config import Config

    gitrepo.init(tmp_path)
    seen = _ingest_spy(monkeypatch)

    def client(project: str) -> TestClient:
        cfg = Config(database_url="postgresql://u:p@127.0.0.1:1/x", host="127.0.0.1", port=8080,
                     workspace=str(tmp_path), bearer_token="", project=project)
        return TestClient(api.create_app(cfg), base_url="http://127.0.0.1:8080")

    r = client("t_label").post("/v1/ingest", json={"project": "t_other"})
    assert r.status_code == 422 and r.json()["error"]["message"] == service.LABEL_MISMATCH_MESSAGE
    r = client("bad label").post("/v1/ingest", json={})
    assert r.status_code == 422 and r.json()["error"]["message"] == "project must be a string"
    r = client("bad label").post("/v1/ingest", json={"project": "t_label"})
    assert r.status_code == 422 and r.json()["error"]["message"] == service.NO_LABEL_MESSAGE
    assert seen == []
    client("t_label").post("/v1/ingest", json={"project": "t_label"})
    assert seen == ["t_label"]


def test_the_cli_face_refuses_another_label_and_defaults_to_the_label(tmp_path, monkeypatch, capsys):
    """CLI 도 같은 함수로 거절하고(종료 1), `--project` 를 빼면 라벨이다 (D89 ⑤ · D90 ⑤, 1라운드 리뷰)."""
    from sillok import cli

    gitrepo.init(tmp_path)
    seen = _ingest_spy(monkeypatch)
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@127.0.0.1:1/x")
    monkeypatch.setenv("SILLOK_WORKSPACE", str(tmp_path))

    monkeypatch.setenv("SILLOK_PROJECT", "t_label")
    assert cli.main(["ingest", "--project", "t_other"]) == 1
    assert service.LABEL_MISMATCH_MESSAGE in capsys.readouterr().err
    assert seen == []
    assert cli.main(["ingest"]) == 0
    assert seen == ["t_label"]

    monkeypatch.setenv("SILLOK_PROJECT", "bad label")
    assert cli.main(["ingest"]) == 1
    assert service.NO_LABEL_MESSAGE in capsys.readouterr().err
