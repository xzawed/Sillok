"""Claude Code 플러그인 매니페스트 (D97).

매니페스트로 서버가 실제로 뜨는지는 `scripts/native_smoke.py` 가 세 OS 에서 본다. 여기는 그 스모크가 보지 못하는 것을 본다 —
무엇을 싣지 않는가, 판을 적지 않는가, 프로그램이 매니페스트의 변수 이름을 읽지 않는가, README 의 설치 명령이 같은 이름을 쓰는가.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
PLUGIN = REPO / ".claude-plugin" / "plugin.json"
MARKETPLACE = REPO / ".claude-plugin" / "marketplace.json"

pytestmark = pytest.mark.skipif(
    not PLUGIN.exists(), reason="test 이미지에는 .claude-plugin/ 이 없다 (D22) — 호스트에서 돈다"
)


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def test_the_repository_root_is_the_only_plugin():
    (entry,) = _load(MARKETPLACE)["plugins"]
    assert (entry["name"], entry["source"]) == (_load(PLUGIN)["name"], "./")


def test_no_version_is_written():
    """적으면 그 수를 올리지 않은 머지가 PC 에 가지 않는다 — 비우면 커밋 SHA 가 판이다 (D97 ④)."""
    (entry,) = _load(MARKETPLACE)["plugins"]
    assert "version" not in entry and "version" not in _load(PLUGIN)


def test_the_plugin_carries_one_server_and_the_skills_only():
    """훅 · 명령 · 에이전트는 싣지 않는다 (D97 ①). 뿌리의 기본 이름 폴더는 매니페스트에 없어도 실린다."""
    manifest = _load(PLUGIN)
    assert not {"hooks", "commands", "agents", "lspServers", "userConfig"} & set(manifest)
    assert set(manifest["mcpServers"]) == {"sillok"}
    for name in ("hooks", "commands", "agents", "skills", ".mcp.json", ".lsp.json"):
        assert not (REPO / name).exists(), f"뿌리의 {name} 은 플러그인에 저절로 실린다"
    assert (REPO / manifest["skills"] / "sillok-storage" / "SKILL.md").is_file()


def test_the_server_uses_the_lock_and_its_own_variable():
    server = _load(PLUGIN)["mcpServers"]["sillok"]
    # `cwd` 가 없어야 작업 폴더가 세션의 프로젝트다 — 라벨과 뿌리가 거기서 나온다 (D97 ②).
    assert set(server) == {"command", "args", "env"}
    assert [server["command"], *server["args"]] == [
        "uv", "run", "--quiet", "--frozen", "--no-dev", "--project", "${CLAUDE_PLUGIN_ROOT}", "sillok", "mcp",
    ]
    # `:-` 기본값이 없어야 한다 — 두면 변수를 잊은 PC 가 127.0.0.1:5432 에 조용히 붙는다 (D97 ③).
    assert server["env"] == {"DATABASE_URL": "${SILLOK_DATABASE_URL}"}


def test_the_program_does_not_read_the_manifest_variable():
    for path in (REPO / "src").rglob("*.py"):
        assert "SILLOK_DATABASE_URL" not in path.read_text(encoding="utf-8"), path


@pytest.mark.parametrize("readme", ["README.md", "README.ko.md"])
def test_the_readme_installs_what_the_manifests_name(readme):
    text = (REPO / readme).read_text(encoding="utf-8")
    plugin, market = _load(PLUGIN)["name"], _load(MARKETPLACE)["name"]
    assert f"claude plugin install {plugin} --marketplace xzawed/Sillok\n" in text
    assert f"claude plugin update {plugin}@{market}\n" in text
    assert f"claude plugin disable {plugin}@{market} --scope local\n" in text
