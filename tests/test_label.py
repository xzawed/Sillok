"""인스턴스의 라벨과 뿌리 (D88 ⑦ · D89 ⑤ · D90 ③). DB 가 필요 없다 — 세 OS 의 호스트에서 돈다."""

from __future__ import annotations

from pathlib import Path

import pytest

from sillok import service

import gitrepo


def test_sillok_project_wins_and_is_not_folded(tmp_path):
    gitrepo.init(tmp_path)
    gitrepo.set_origin(tmp_path, "https://example.invalid/Owner/Other.git")
    assert service.instance_label("MyProj", str(tmp_path)) == "MyProj"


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
        service.require_label("other", "sillok")
    assert str(caught.value) == service.LABEL_MISMATCH_MESSAGE
    with pytest.raises(service.ValidationFailed) as caught:
        service.require_label(None, None)
    assert str(caught.value) == service.NO_LABEL_MESSAGE
    with pytest.raises(service.ValidationFailed) as caught:
        service.require_label("sillok", None)
    assert str(caught.value) == service.NO_LABEL_MESSAGE
    assert service.require_label("sillok", "sillok") == "sillok"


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
