"""구운 이미지가 조용히 낡지 않는가 (D28이 예고한 자리). DB가 필요 없다.

`--profile test` 는 소스만 마운트하고 `.venv` 는 **이미지에 구워져 있다.**
의존성을 바꾸고 다시 굽지 않으면 검사는 옛 라이브러리로 돈다.

D28 이 만든 부분 완화는 **새 임포트가 생겼을 때만** 문다 — `ImportError` 로 시끄럽게 죽는다.
**버전 상향·전이 의존성·제거는 조용했다.** 그 셋을 여기서 막는다.

**방향은 설치 → 잠금이다.** 직접 선언한 것만 보면 `uv lock --upgrade` 가 전이 의존성만
올렸을 때 초록이고, `psycopg[binary]` 의 실체인 `psycopg-binary` 도 보이지 않는다
(Grok 적대 리뷰가 그 자리를 찍었다). 반대 방향(잠금 → 설치)은 검사하지 않는다 —
`pywin32`·`colorama` 처럼 이 플랫폼에 안 깔리는 것이 정상이기 때문이다.

**이 검사가 증명하지 못하는 것 하나.** 이것은 *지금 보이는 잠금 파일*과 *지금 깔린 것*이 같다는
말이다. 컨테이너에서 그 잠금 파일이 **작업 트리의 것**인 이유는 compose 가 마운트하기 때문이고,
그 마운트를 지우면 이미지 안의 잠금과 이미지 안의 venv 를 비교하게 되어 언제나 통과한다.
안에서는 그것을 알 수 없다 — 그래서 마운트는 `docker-compose.yml` 에 주석으로 묶어 두었다.
"""

from __future__ import annotations

import re
import tomllib
from importlib.metadata import distributions
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
LOCK = ROOT / "uv.lock"


def _canon(name: str) -> str:
    return name.lower().replace("_", "-").replace(".", "-")


def _locked() -> dict[str, set[str]]:
    """이름 → 버전 **집합**. uv 는 플랫폼마다 다른 버전을 잠글 수 있어 하나로 접지 않는다."""
    data = tomllib.loads(LOCK.read_text(encoding="utf-8"))
    out: dict[str, set[str]] = {}
    for package in data.get("package", []):
        out.setdefault(_canon(package["name"]), set()).add(package["version"])
    return out


def _installed() -> dict[str, str]:
    return {
        _canon(dist.metadata["Name"]): dist.version
        for dist in distributions()
        if dist.metadata["Name"]
    }


def test_the_lock_is_here_at_all():
    """**없으면 실패다. 건너뛰지 않는다.**

    건너뛰면 D28 이 만든 바로 그 실패 모드가 된다 — 아무것도 지키지 않으면서 초록이다.
    """
    assert LOCK.exists(), f"{LOCK} 이 없다 — compose 의 test 서비스 마운트를 확인한다 (D28)"


def test_the_two_sets_are_not_trivially_small():
    """대조군. 둘 중 하나가 비면 아래 검사는 언제나 통과한다."""
    assert len(_locked()) >= 20
    assert len(_installed()) >= 20


def test_everything_installed_is_locked_at_the_same_version():
    """설치된 것은 전부 잠금 파일에 있고 버전이 같아야 한다.

    **여기서 갈라지면 지금 돌고 있는 환경이 낡은 것이다.** 컨테이너면 다시 굽고,
    호스트면 `uv sync` 다. 갈라진 채로 통과하면 검사가 옛 라이브러리를 증명한다.

    잠금에서 빠진 채 설치돼 있는 것은 **지운 의존성이 이미지에 남아 있다**는 뜻이다.
    """
    locked = _locked()
    drift = []
    for name, installed in sorted(_installed().items()):
        if name not in locked:
            drift.append(f"{name} {installed}: 잠금 파일에 없다 (지운 의존성이 남아 있다)")
        elif installed not in locked[name]:
            drift.append(f"{name}: 설치 {installed} vs 잠금 {sorted(locked[name])}")
    assert not drift, (
        "의존성이 잠금 파일과 갈라졌다 — 이 환경은 낡았다 (D28). "
        "컨테이너면 `docker compose build test`, 호스트면 `uv sync`: " + ", ".join(drift)
    )


def _reach(packages: dict[str, list[dict]], start: list[dict]) -> set[str]:
    """잠금 파일에서 `start` 가 끌어오는 배포 이름 전부. extra(`psycopg[binary]`)도 따라간다.
    마커는 무시한다 — 어느 플랫폼에서든 끌려오면 든다고 본다(런타임 쪽이 넓어지므로 dev 전용 판정이 좁아지는 쪽이다)."""
    seen: set[tuple[str, tuple[str, ...]]] = set()
    todo = list(start)
    while todo:
        dep = todo.pop()
        key = (_canon(dep["name"]), tuple(dep.get("extra", ())))
        if key in seen:
            continue
        seen.add(key)
        for package in packages.get(key[0], []):
            todo += package.get("dependencies", [])
            for extra in key[1]:
                todo += package.get("optional-dependencies", {}).get(extra, [])
    return {name for name, _ in seen}


def _dev_only_modules() -> set[str]:
    """dev 그룹을 통해서**만** 설치되는 배포의 최상위 모듈. 이름 규칙으로 짐작하지 않고 설치된 메타데이터로 읽는다."""
    from importlib.metadata import packages_distributions

    data = tomllib.loads(LOCK.read_text(encoding="utf-8"))
    packages: dict[str, list[dict]] = {}
    for package in data["package"]:
        packages.setdefault(_canon(package["name"]), []).append(package)
    (root,) = packages["sillok"]
    runtime = _reach(packages, root.get("dependencies", []))
    dev_only = _reach(packages, root["dev-dependencies"]["dev"]) - runtime
    return {
        module
        for module, dists in packages_distributions().items()
        if dists and all(_canon(d) in dev_only for d in dists)
    }


def test_the_lock_has_no_uv_package():
    """런타임 이미지에는 uv 가 없다 (D18, 2026-12-18 감사 P3). Dockerfile 판정(`tests/test_image.py`)은 이미지를 굽는 줄만 본다 —
    잠금 파일이 PyPI 의 `uv` 휠을 담으면 어느 길로든(런타임 의존성 · 기본 그룹 · 워크스페이스 멤버) `uv sync` 가 `.venv/bin/uv` 를
    싣는다. 닫힘을 루트에서 따라가던 판은 멤버 · 그룹을 놓쳤다 (#150 6–8차 Claude). test 스테이지는 uv 를 이미지에서 복사해 오므로
    휠이 필요 없다 — 그래서 잠금 파일에 아예 없다."""
    names = {_canon(p["name"]) for p in tomllib.loads(LOCK.read_text(encoding="utf-8"))["package"]}
    assert {"fastapi", "psycopg", "mcp"} <= names, sorted(names)  # 대조군 — 읽기가 비면 아래는 언제나 통과한다
    assert "uv" not in names


def test_the_lock_has_no_embedding_client():
    """D86. 임베딩 제공자를 부르지 않는다 — 그 SDK 가 잠금 파일에 다시 들어오면 누군가 길을 되살린 것이다."""
    names = {_canon(p["name"]) for p in tomllib.loads(LOCK.read_text(encoding="utf-8"))["package"]}
    assert {"fastapi", "psycopg", "mcp"} <= names, sorted(names)  # 대조군
    assert "openai" not in names


def test_the_app_imports_nothing_that_only_the_dev_group_installs():
    """런타임 이미지는 `--no-dev` 로 굽는다. dev 그룹으로만 설치되는 것을 `src/` 가 import 하면 호스트 검사는 초록이고
    이미지에서만 죽는다 — 임베딩 클라이언트가 `httpx.Timeout` 을 쓴 첫 판이 그랬다 (2026-09-27 리뷰. 그 클라이언트는 D86 이 지웠다).
    dev 그룹의 **전이** 의존성(`packaging`·`certifi`·`httpcore` …)도 이미지에 없다 — 그래서 목록은 잠금 파일의 두 닫힘의 차다.
    """
    import ast

    dev_only = _dev_only_modules()
    # 대조군 — 닫힘 계산이나 메타데이터 읽기가 비면 아래는 언제나 통과한다
    assert dev_only >= {"pytest", "httpx", "packaging", "certifi", "httpcore"}, sorted(dev_only)
    assert not dev_only & {"fastapi", "psycopg", "mcp", "httpx2", "uvicorn"}, sorted(dev_only)
    found = []
    for path in sorted((ROOT / "src").rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                names = [node.module]
            elif (  # `importlib.import_module("httpx")`·`__import__("httpx")` — 문자열 상수만 읽는다
                isinstance(node, ast.Call)
                and getattr(node.func, "attr", getattr(node.func, "id", None)) in {"import_module", "__import__"}
                and node.args
                and isinstance(node.args[0], ast.Constant)
                and isinstance(node.args[0].value, str)
            ):
                names = [node.args[0].value]
            else:
                continue
            found += [f"{path.relative_to(ROOT)}:{node.lineno} {n}" for n in names if n.split(".")[0] in dev_only]
    assert not found, found


# --- 플러그인이 도는 플랫폼 (D107) -------------------------------------------------------------------------------

# 이름 → (PEP 508 의 sys_platform, os_name, platform_machine, 휠의 플랫폼 태그)
PLATFORMS = {
    "Windows x64": ("win32", "nt", "AMD64", r"win_amd64"),
    "macOS Apple Silicon": ("darwin", "posix", "arm64", r"macosx_\d+_\d+_(arm64|universal2)"),
    "Linux x64": ("linux", "posix", "x86_64", r"manylinux\w*_x86_64"),
    "Linux arm64": ("linux", "posix", "aarch64", r"manylinux\w*_aarch64"),
}
UNSUPPORTED = {
    "Windows ARM64": ("win32", "nt", "ARM64", r"win_arm64"),
    "macOS Intel": ("darwin", "posix", "x86_64", r"macosx_\d+_\d+_(x86_64|universal2)"),
}


def _without_wheel(platform: tuple[str, str, str, str], lock: str | None = None) -> set[str]:
    """그 플랫폼에 깔리는 런타임 의존성(전이 포함) 가운데 CPython 3.12 의 휠이 없는 것.
    패치 판을 가르는 표식이 있을 수 있어 3.12 의 첫 판과 끝 판을 둘 다 걷는다."""
    return _walk(platform, lock, "3.12.0") | _walk(platform, lock, "3.12.99")


def _walk(platform: tuple[str, str, str, str], lock: str | None, patch: str) -> set[str]:
    from packaging.markers import Marker
    from packaging.tags import compatible_tags, cpython_tags
    from packaging.utils import parse_wheel_filename

    sys_platform, os_name, machine, tag = platform
    # 파이썬과 ABI 의 짝은 설치기가 쓰는 목록 그대로다. 플랫폼만 우리 표로 본다 — 목록의 플랫폼은 이 PC 의 것이다.
    pairs = {(t.interpreter, t.abi) for t in (
        *cpython_tags((3, 12), ["cp312"], ["here"]), *compatible_tags((3, 12), "cp312", ["here"]))}
    env = {
        "sys_platform": sys_platform, "os_name": os_name, "platform_machine": machine,
        "platform_system": {"win32": "Windows", "darwin": "Darwin", "linux": "Linux"}[sys_platform],
        "implementation_name": "cpython", "platform_python_implementation": "CPython",
        "python_version": "3.12", "python_full_version": patch, "extra": "",
    }
    packages: dict[str, list[dict]] = {}
    for package in tomllib.loads(lock or LOCK.read_text(encoding="utf-8"))["package"]:
        packages.setdefault(package["name"], []).append(package)

    def fits(wheel: dict) -> bool:
        for t in parse_wheel_filename(wheel["url"].rsplit("/", 1)[1])[3]:
            if (t.interpreter, t.abi) in pairs and (t.platform == "any" or re.fullmatch(tag, t.platform)):
                return True
        return False

    seen: set[tuple[str, str | None, str]] = set()
    missing: set[str] = set()
    todo: list[tuple[str, str | None, str]] = [("sillok", None, "")]
    while todo:
        name, version, extra = todo.pop()
        if (name, version, extra) in seen:
            continue
        seen.add((name, version, extra))
        # 플랫폼마다 판을 가른 잠금에서는 판마다 휠이 다르다
        chosen = [p for p in packages[name] if version in (None, p.get("version"))]
        assert chosen, f"잠금에 {name} {version} 이 없다"
        for package in chosen:
            if name != "sillok" and not any(fits(w) for w in package.get("wheels", [])):
                missing.add(name)
            wanted = package.get("optional-dependencies", {}).get(extra, []) if extra else package.get("dependencies", [])
            for dep in wanted:
                if "marker" in dep and not Marker(dep["marker"]).evaluate(env):
                    continue
                todo += [(dep["name"], dep.get("version"), e) for e in ("", *dep.get("extra", []))]
    assert lock or "psycopg-binary" in {name for name, *_ in seen}, "걸음이 의존성에 닿지 않았다"
    return missing


@pytest.mark.parametrize("name", PLATFORMS)
def test_every_runtime_dependency_has_a_wheel_on_a_supported_platform(name):
    """휠이 없으면 플러그인이 소스 빌드로 넘어가 컴파일러 없는 PC 에서 연결 실패로만 보인다 (D107 ③)."""
    assert _without_wheel(PLATFORMS[name]) == set()


@pytest.mark.parametrize("name", UNSUPPORTED)
def test_the_unsupported_platforms_are_still_unsupported(name):
    """모든 의존성에 휠이 생기면 운다 — README 가 안 된다고 말하는 곳이 되기 시작했으니 D107 을 고친다. 위 검사의 대조군이기도 하다.
    어느 의존성인지는 보지 않는다 — 하나가 휠을 내기 시작해도 다른 하나가 남으면 여전히 안 된다."""
    assert _without_wheel(UNSUPPORTED[name]) != set()


def _lock(*wheels: str, marker: str = "") -> str:
    """의존성 하나짜리 잠금. `wheels` 는 `판/휠의 꼬리` 다. 판이 둘이면 uv 처럼 의존성 줄에 판과 표식을 적는다."""
    versions = sorted({w.split("/")[0] for w in wheels})
    deps = [
        f'{{ name = "x", version = "{v}", marker = "{marker if i == 0 else marker.replace("==", "!=")}" }}' if len(versions) > 1
        else f'{{ name = "x"{f", marker = {marker!r}" if marker else ""} }}'
        for i, v in enumerate(versions)
    ]
    rows = [f'[[package]]\nname = "sillok"\nversion = "1"\ndependencies = [{", ".join(deps)}]\n']
    for v in versions:
        urls = ", ".join(f'{{ url = "https://e/x-{v}-{w.split("/")[1]}.whl" }}' for w in wheels if w.startswith(v + "/"))
        rows.append(f'[[package]]\nname = "x"\nversion = "{v}"\nwheels = [{urls}]\n')
    return "\n".join(rows)


@pytest.mark.parametrize(
    ("platform", "wheel", "ok"),
    [
        ("Windows x64", "py3-none-any", True), ("Windows x64", "py2.py3-none-any", True),
        ("Windows x64", "py39-none-any", True), ("Windows x64", "py312-none-any", True),
        ("Windows x64", "py2-none-any", False), ("Windows x64", "py313-none-any", False),
        ("Windows x64", "cp312-cp312-win_amd64", True), ("Windows x64", "cp39-abi3-win_amd64", True),
        ("Windows x64", "py3-none-win_amd64", True), ("Windows x64", "cp313-cp313-win_amd64", False),
        ("Windows x64", "cp313-abi3-win_amd64", False), ("Windows x64", "cp311-cp311-win_amd64", False),
        ("Windows x64", "cp39-none-win_amd64", False), ("Windows x64", "cp31-abi3-win_amd64", False),
        ("Windows x64", "cp312-cp312-win_arm64", False), ("Windows x64", "cp312-cp312-win32", False),
        ("macOS Apple Silicon", "cp312-cp312-macosx_11_0_arm64", True),
        ("macOS Apple Silicon", "cp312-cp312-macosx_10_13_universal2", True),
        ("macOS Apple Silicon", "cp312-cp312-macosx_10_13_x86_64", False),
        ("macOS Intel", "cp312-cp312-macosx_10_13_x86_64", True),
        ("macOS Intel", "cp312-cp312-macosx_10_13_universal2", True),
        ("macOS Intel", "cp312-cp312-macosx_11_0_arm64", False),
        ("Linux x64", "cp312-cp312-manylinux_2_28_x86_64", True),
        ("Linux x64", "cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64", True),
        ("Linux x64", "cp312-cp312-musllinux_1_2_x86_64", False),
        ("Linux x64", "cp312-cp312-manylinux_2_28_aarch64", False),
        ("Linux arm64", "cp312-cp312-manylinux_2_28_aarch64", True),
        ("Linux arm64", "cp312-cp312-musllinux_1_2_aarch64", False),
        ("Linux arm64", "cp312-cp312-manylinux_2_28_x86_64", False),
        ("Windows ARM64", "cp312-cp312-win_arm64", True), ("Windows ARM64", "cp312-cp312-win_amd64", False),
    ],
)
def test_the_walk_reads_wheel_tags(platform, wheel, ok):
    found = _without_wheel((PLATFORMS | UNSUPPORTED)[platform], _lock(f"1/{wheel}"))
    assert found == (set() if ok else {"x"})


def test_a_package_without_any_wheel_is_missing():
    lock = _lock("1/py3-none-any")
    bare = re.sub(r"(?m)^wheels = .*$", "", lock)
    assert bare != lock and _without_wheel(PLATFORMS["Linux x64"], bare) == {"x"}


@pytest.mark.parametrize("marker", ["sys_platform == 'win32'", "platform_system == 'Windows'", "os_name == 'nt'"])
def test_the_walk_follows_only_what_the_platform_installs(marker):
    lock = _lock("1/cp312-cp312-win_arm64", marker=marker)
    assert _without_wheel(PLATFORMS["Windows x64"], lock) == {"x"}
    assert _without_wheel(PLATFORMS["Linux x64"], lock) == set()


def test_the_walk_looks_at_the_version_that_platform_installs():
    """한 플랫폼만 옛 판에 묶은 잠금이다 — 판을 안 가리면 휠이 있는 두 곳이 거짓으로 운다."""
    lock = _lock("1/cp312-cp312-win_amd64", "2/cp312-cp312-manylinux_2_28_x86_64", marker="sys_platform == 'win32'")
    assert _without_wheel(PLATFORMS["Windows x64"], lock) == set()
    assert _without_wheel(PLATFORMS["Linux x64"], lock) == set()
    assert _without_wheel(PLATFORMS["Linux arm64"], lock) == {"x"}


# 환경의 값은 PEP 508 이 그 플랫폼에서 주는 것이다 — `platform.machine()` 은 Windows 에서 대문자다.
MACHINES = {
    "Windows x64": ("Windows", "AMD64"), "Windows ARM64": ("Windows", "ARM64"),
    "macOS Apple Silicon": ("Darwin", "arm64"), "macOS Intel": ("Darwin", "x86_64"),
    "Linux x64": ("Linux", "x86_64"), "Linux arm64": ("Linux", "aarch64"),
}


@pytest.mark.parametrize("name", MACHINES)
def test_the_walk_evaluates_markers_as_each_platform(name):
    system, machine = MACHINES[name]
    lock = _lock("1/py2-none-any", marker=f"platform_system == '{system}' and platform_machine == '{machine}'")
    found = {other for other, platform in (PLATFORMS | UNSUPPORTED).items() if _without_wheel(platform, lock)}
    assert found == {name}


@pytest.mark.parametrize("marker", ["python_full_version < '3.12.4'", "python_full_version >= '3.12.4'"])
def test_a_marker_on_the_patch_release_does_not_hide_a_dependency(marker):
    assert _without_wheel(PLATFORMS["Linux x64"], _lock("1/py2-none-any", marker=marker)) == {"x"}


def test_the_walk_follows_the_extra_and_the_package_itself():
    lock = """
[[package]]
name = "sillok"
version = "1"
dependencies = [{ name = "x", extra = ["fast"] }]

[[package]]
name = "x"
version = "1"
wheels = [{ url = "https://e/x-1-py3-none-any.whl" }]
dependencies = [{ name = "plain" }]

[package.optional-dependencies]
fast = [{ name = "extra" }]
slow = [{ name = "unused" }]

[[package]]
name = "plain"
version = "1"

[[package]]
name = "extra"
version = "1"

[[package]]
name = "unused"
version = "1"
"""
    assert _without_wheel(PLATFORMS["Linux x64"], lock) == {"plain", "extra"}


def test_a_dependency_on_a_version_the_lock_does_not_have_is_an_error():
    lock = _lock("1/py3-none-any").replace('{ name = "x" }', '{ name = "x", version = "9" }')
    with pytest.raises(AssertionError, match="잠금에 x 9"):
        _without_wheel(PLATFORMS["Linux x64"], lock)
