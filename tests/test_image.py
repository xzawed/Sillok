"""이미지 입력 고정과 `api` 컨테이너 권한 (D18, 2026-09-27 감사 F110·F111).

값(digest·판)은 원천에만 있다 — 여기서는 **모양**만 잠근다. 떠 있는 태그, 판 없는 설치, root 로 도는 api 로
조용히 되돌아가지 않게 한다. Dockerfile·docker-compose.yml 은 이미지 안에 없으므로 그 둘의 검사는 호스트에서 돈다.

**판정은 텍스트를 받는 함수 하나씩이다.** 진짜 파일에는 빈 목록을, 대조군의 망가진 텍스트에는 무언가를 내야 한다 —
첫 판은 파일에 묶인 판정이라 대조군을 둘 수 없었고, 리뷰가 그 틈으로 16가지 되돌림을 초록으로 통과시켰다.

**이것은 정직한 되돌림을 잡는 자물쇠이지 경계가 아니다.** 셸·YAML 을 다 해석하지 않으므로 일부러 숨긴 입력
(난독화한 명령, 문자열을 조립해 부르는 설치)은 지나갈 수 있다. 그것을 막는 것은 PR 리뷰다 (AGENTS.md).
리뷰가 찾은 모양은 대조군으로 남긴다 — 같은 되돌림이 다시 초록으로 지나가지 않게.
"""

from __future__ import annotations

import json
import re
import shlex
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DOCKERFILE = ROOT / "Dockerfile"
COMPOSE = ROOT / "docker-compose.yml"

needs_dockerfile = pytest.mark.skipif(
    not DOCKERFILE.exists(), reason="이미지 안에는 Dockerfile 이 없다 — 호스트에서 돈다"
)
needs_compose = pytest.mark.skipif(
    not COMPOSE.exists(), reason="이미지 안에는 docker-compose.yml 이 없다 — 호스트에서 돈다"
)

# `이름:태그@sha256:…` — 태그는 사람이 읽으라고 남기고, 받는 것은 digest 가 정한다.
PINNED = re.compile(r"[\w./-]+:[\w.-]+@sha256:[0-9a-f]{64}")
INSTRUCTIONS = frozenset(
    "FROM RUN CMD LABEL EXPOSE ENV ADD COPY ENTRYPOINT VOLUME USER WORKDIR ARG ONBUILD STOPSIGNAL "
    "HEALTHCHECK SHELL MAINTAINER".split()
)
# 판도 해시도 없이 무언가를 내려받아 설치하는 길. `pipefail` 같은 낱말은 걸리지 않게 경계를 둔다.
# OS 패키지는 판 없이 들어오므로 막는다 — 예외는 `_pinned_apt` 하나다(D88 의 git): 소스를 Debian snapshot 의 한 시각으로
# 통째로 덮어쓰고, 설치하는 패키지마다 `이름=판` 을 적은 RUN 이다.
FETCHING = re.compile(
    r"\bpip[0-9.]*\b|\bpipx\b|\bcurl\b|\bwget\b|<<|\buvx\b|\buv\s+(?:tool|pip|python)\s+install\b"
    r"|--python-preference\b|\bapt(?:-get)?\b[^&;|]*\binstall\b|\bapk\b[^&;|]*\badd\b"
)
_UV = re.compile(r"(?:^|/)uvx?$")  # `uv`·`uvx`·`/bin/uv`·`/bin/uvx` — test 스테이지는 둘 다 복사해 온다
_UV_GLOB = re.compile(r"(?:^|/)uv[*?\[]")  # COPY 의 글롭 원천 `uv*`
# 대조군의 앵커. runtime 의 의존성 설치는 uv 를 마운트로 빌려 쓰는 두 줄이다
UV_IMAGE = "ghcr.io/astral-sh/uv:0.12.13@sha256:b485bd65cc2cf1c9a93b3554012c9c3778cf7b1b5fd3d3096ce9e1226c97e1e6"
SYNC_RUN = f"RUN --mount=type=bind,from={UV_IMAGE},source=/uv,target=/bin/uv \\\n    uv sync --frozen --no-dev"


_SNAPSHOT_URI = re.compile(r"URIs:\s*http://snapshot\.debian\.org/archive/debian(?:-security)?/\d{8}T\d{6}Z(?=['\s]|$)")
_APT_INSTALL = re.compile(r"\bapt(?:-get)?\b(?:\s+-\S+)*\s+install\b(?P<args>[^&;|]*)")
_PINNED_PACKAGE = re.compile(r"[a-z0-9][a-z0-9+.-]*=[0-9][\w.:+~-]*")


def _pinned_apt(shell: str) -> bool:
    """OS 패키지를 판까지 고정한 RUN 인가 (D88). 셋이 모두 참이어야 한다.

    ① 소스 파일을 `>` 로 통째로 덮어쓴다 — `sed` 로 고치면 고칠 줄이 없을 때 조용히 원래 미러가 남는다.
    ② 그 RUN 의 `URIs:` 가 하나 이상이고 전부 snapshot 의 한 시각이다. ③ 모든 `apt install` 의 패키지가 `이름=판` 이다.
    """
    if not re.search(r">\s*/etc/apt/sources\.list\.d/debian\.sources\b", shell):
        return False
    uris = re.findall(r"URIs:[^']*", shell)
    if not uris or not all(_SNAPSHOT_URI.match(u) for u in uris):
        return False
    installs = list(_APT_INSTALL.finditer(shell))
    if not installs:
        return False
    for m in installs:
        packages = [w for w in m.group("args").split() if not w.startswith("-")]
        if not packages or not all(_PINNED_PACKAGE.fullmatch(p) for p in packages):
            return False
    return True


def _without_pinned_apt(shell: str) -> str:
    """판까지 고정한 apt 설치(`_pinned_apt`)라면 그 설치 단계만 판정에서 뺀다. 같은 RUN 의 다른 내려받기는 그대로 걸린다."""
    if not _pinned_apt(shell):
        return shell
    return _APT_INSTALL.sub("", shell)


def _shell(words: list[str]) -> str:
    """RUN 의 셸 문장. exec 형(`["uv", "sync"]`)은 풀고, 셸이 버릴 `# …` 주석은 판정에서도 버린다."""
    rest = " ".join(words)
    if rest.startswith("["):
        try:
            rest = " ".join(json.loads(rest))
        except json.JSONDecodeError:
            pass
    return re.sub(r"(^|\s)#.*$", "", rest)


# --- Dockerfile ------------------------------------------------------------------


def _commands(text: str) -> list[list[str]]:
    """주석을 버리고 줄 이음(`\\`)을 합친 명령들. 명령은 낱말 목록이다."""
    commands: list[list[str]] = []
    buffer = ""
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.endswith("\\"):
            buffer += stripped[:-1] + " "
            continue
        commands.append((buffer + stripped).split())
        buffer = ""
    return commands


def _exec_words(command: list[str]) -> list[str]:
    """CMD·ENTRYPOINT 의 낱말. JSON 배열이면 원소를 다시 공백으로 쪼갠다 — `sh -c "uv run …"` 도 본다."""
    rest = " ".join(command[1:])
    try:
        items = json.loads(rest)
    except json.JSONDecodeError:
        items = command[1:]
    return [word for item in items for word in str(item).split()]


def _pinned_or_stage(source: str, defined: set[str]) -> bool:
    return source in defined or bool(PINNED.fullmatch(source))


def _uv_image(ref: str) -> bool:
    """uv 의 공식 이미지(`ghcr.io/astral-sh/uv…`, Docker Hub 의 `astral/uv…`)."""
    return bool(re.search(r"(?:^|/)astral(?:-sh)?/uv(?:[:@]|$)", ref))


def _copy_paths(command: list[str]) -> list[str]:
    """COPY · ADD 의 경로들(마지막이 목적지). JSON 모양은 풀고 따옴표는 벗긴다 — `"/uv",` 꼴로는 이름이 맞지 않는다 (#150 1차)."""
    paths = [w for w in command[1:] if not w.startswith("--")]
    try:
        items = json.loads(" ".join(paths))
    except json.JSONDecodeError:
        items = None
    if isinstance(items, list):
        return [str(p) for p in items]
    return [w.strip("\"'") for w in paths]  # JSON 배열이 아니다(`COPY 5` 같은 낱 값도 — #150 3차 Claude)


# uv 를 마운트한 RUN 이 할 수 있는 단계 — 허용 목록이다. 옮기는 명령을 금지 목록으로 잡던 동안 `/bin/cp` · `if …; then cp` ·
# `sh -c 'cp …'` 가 지나갔다 (#150 4차 Claude). 앞의 `NAME=값` 은 떼고 본다. 셸 구문(`if` · `{` · `$(` · 백틱)과 리다이렉션
# (`tee /usr/local/bin/uv < /bin/uv` — 4차 Grok) · 홑 `&`(뒤 명령이 앞 단계의 인자로 먹힌다 — 5차 Claude)는 단계가 아니다.
# 로그를 남기는 `2>&1 | tee …` 의 `2>&1` 만은 공백으로 바꿔 본다 — 빈 문자열로 지우면 `&2>&1&` 이 `&&` 로 붙었다 (#150 6차 Claude)
_UV_RUN_STEP = re.compile(
    r"(?:\w+=\S*\s+)*(?:uv(?:\s+-\S+)*\s+sync(?:\s+\S+)*|cd\s+/app/?|set\s+[-+]\w+(?:\s+pipefail)?|python\s+-m\s+compileall(?:\s+\S+)*|tee(?:\s+\S+)*)"
)
# 제품 이미지의 `uv sync` 가 받는 플래그 — 허용 목록이다. `--group` · `--all-groups` · `--all-extras` 나 `--no-dev` 를 뺀 sync 는
# dev 가 아닌 것까지 깔아 그 안의 PyPI `uv` 휠이 `.venv/bin/uv` 로 남는다 (#150 7차 Claude). `--no-dev` 는 반드시 있다
_UV_SYNC_FLAGS = {"--frozen", "--locked", "--no-dev", "--no-install-project", "--no-editable", "--compile-bytecode", "-q", "--quiet", "--no-progress"}
_UV_SYNC = re.compile(r"(?:\w+=\S*\s+)*uv((?:\s+-\S+)*)\s+sync((?:\s+\S+)*)")


def _sync_flags_ok(step: str) -> bool:
    m = _UV_SYNC.fullmatch(step)
    if not m:
        return True  # sync 가 아닌 단계는 _UV_RUN_STEP 이 본다
    flags = (m[1] + m[2]).split()
    return "--no-dev" in flags and all(f in _UV_SYNC_FLAGS for f in flags)


# 제품 스테이지가 둘 수 있는 uv 설정 — 허용 목록이다. `UV_PROJECT` · `UV_WORKING_DIR` 은 `cd tools && uv sync` 와 같은 일을 하고
# (8차 Claude), 금지 목록으로 쫓던 동안 별칭 `UV_WORKING_DIRECTORY` · 옛 꼴 `ENV K V` · `ARG` 가 지나갔다 (9차 Claude)
_UV_SETTINGS = {"UV_LINK_MODE", "UV_NO_CACHE", "UV_COMPILE_BYTECODE", "UV_PYTHON_DOWNLOADS", "UV_FROZEN", "UV_LOCKED", "UV_NO_PROGRESS"}
_UV_NAME = re.compile(r"(?<![\w$])(UV_\w+)=")


def _env_keys(op: str, words: list[str]) -> list[str]:
    """`ENV` · `ARG` 의 키. `ENV K=V …` 와 옛 꼴 `ENV K V` 를 둘 다 받는다. `ARG` 는 옛 꼴이 없고 낱말마다 이름이다
    (`ARG BUILD_ID UV_PROJECT=…` — 10차 Claude). 이름에는 따옴표가 없으니 `ARG` 는 shlex 를 거치지 않는다"""
    if op == "ARG":
        return [w.split("=", 1)[0] for w in words]
    words = shlex.split(" ".join(words))
    if not words:
        return []
    return [w.split("=", 1)[0] for w in words] if "=" in words[0] else [words[0]]


_SHELL_SYNTAX = re.compile(r"[{}()`<>]|(?<!&)&(?!&)|\$\(|(?:^|\s)(?:if|then|for|while|do|done|fi|case|esac|function|eval|exec)(?:\s|$)")


def _mount_parts(option: str) -> dict[str, str]:
    """`--mount=…` 의 키 · 값. 키는 소문자로, 별칭(`src` · `dst` · `destination`)은 정식 이름으로 (#150 4차 Claude)."""
    alias = {"src": "source", "dst": "target", "destination": "target"}
    parts = {}
    for p in option.removeprefix("--mount=").split(","):
        key, _, value = p.partition("=")
        parts[alias.get(key.strip().lower(), key.strip().lower())] = value
    return parts


def dockerfile_problems(text: str) -> list[str]:
    problems: list[str] = []
    # `# syntax=` 는 주석이 아니라 BuildKit 이 받아 오는 프런트엔드다
    problems += [
        f"digest 없는 syntax 프런트엔드: {m.group(1)}"
        for m in re.finditer(r"(?im)^\s*#\s*syntax\s*=\s*(\S+)", text)
        if not PINNED.fullmatch(m.group(1))
    ]
    commands = _commands(text)
    problems += [f"알 수 없는 명령(heredoc 본문?): {c[0]}" for c in commands if c[0].upper() not in INSTRUCTIONS]
    defined: set[str] = set()  # **앞에서** 정의된 스테이지 이름만 내부다 — `FROM debian AS debian` 은 이미지다
    stage = ""
    env: dict[str, dict[str, str]] = {}
    execs: dict[str, list[list[str]]] = {}
    # 스테이지마다 앞 스테이지(내부 베이스) · 바깥 베이스 · 명령 — 제품 이미지의 uv 판정은 루프 뒤에서 한다 (P3).
    # 스테이지 이름은 Docker 처럼 대소문자를 가리지 않는다 (#150 2차 리뷰)
    parent: dict[str, str | None] = {}
    order: list[str] = []
    # `--from=0` 처럼 자리 번호로 부르는 스테이지 (#150 5차 Claude, main 부터). COPY · 마운트의 원천에서만 받는다 — FROM 의 숫자는 이미지 이름이다
    numbered: dict[str, str] = {}
    external: dict[str, str] = {}
    body: dict[str, list[list[str]]] = {}
    compiled_src = False
    for c in commands:
        op = c[0].upper()
        if op == "FROM":
            args = [w for w in c[1:] if not w.startswith("--")]
            base = args[0]
            if base.lower() not in defined and ("$" in base or not PINNED.fullmatch(base)):
                problems.append(f"digest 없는 베이스: {base}")
            # 이름 없는 스테이지는 자리 번호로 부른다 — 베이스 이름을 키로 쓰던 동안 `FROM runtime` 이 runtime 의 기록을 덮었다
            # (#150 4차 Claude, main 부터 — 바이트코드 거짓 양성도 여기서 났다)
            stage = (args[2] if len(args) >= 3 and args[1].upper() == "AS" else f"#{len(order)}").lower()
            order.append(stage)
            numbered[str(len(order) - 1)] = stage
            inner = base.lower() if base.lower() in defined else None
            # 앞 스테이지에서 이어받는 것을 따라간다 — default 는 runtime 의 ENV 를 물려받는다
            env[stage] = dict(env.get(inner, {})) if inner else {}
            execs[stage] = list(execs.get(inner, [])) if inner else []
            parent[stage], body[stage] = inner, []
            if not inner:
                external[stage] = base
            defined.add(stage)
            if stage == "runtime":
                compiled_src = False  # 다시 정의된 runtime 은 앞의 컴파일을 물려받지 않는다
            continue
        if stage:
            body[stage].append(c)
        if op in {"COPY", "ADD"}:
            for w in c[1:]:
                if w.startswith("--from=") and not _pinned_or_stage(w.split("=", 1)[1].lower(), defined | numbered.keys()):
                    problems.append(f"digest 없는 복사 원천: {w}")
            if op == "ADD" and any(re.match(r"https?://|git@", w) for w in c[1:]):
                problems.append(f"ADD 가 원격을 받는다: {' '.join(c)}")
        elif op == "RUN":
            words = c[1:]
            flags = []
            while words and words[0].startswith("--"):
                flags.append(words.pop(0))
            # `--mount=type=bind,from=…` 도 이미지를 받아 온다 — uv 문서가 보여 주는 모양이다
            for option in (f for f in flags if f.startswith("--mount=")):
                parts = _mount_parts(option)
                source = parts.get("from") or (parts.get("source") if parts.get("type") == "image" else None)
                if source is not None and not _pinned_or_stage(source.lower(), defined | numbered.keys()):
                    problems.append(f"digest 없는 마운트 원천: {option}")
            shell = _shell(words)
            if FETCHING.search(_without_pinned_apt(shell)):
                problems.append(f"RUN 이 판 없이 내려받는다: {shell}")
            # 잠금을 벗어난 해석은 판을 고정하지 않는다 — `uv sync` 는 늘 잠금 그대로다 (D18). `uv --quiet sync` 처럼 전역
            # 플래그가 끼어도 sync 다 (#150 3차 Claude)
            for step in re.split(r"&&|\|\||;", shell):
                if re.search(r"\buv(?:\s+-\S+)*\s+sync\b", step) and not re.search(r"--frozen\b|--locked\b", step):
                    problems.append(f"uv sync 가 잠금을 벗어날 수 있다: {step.strip()}")
            # 인자는 `src` 그 자체다 — `src/sillok` 은 일부만 굽고, `-j 4` 같은 값 있는 옵션은 받는다
            if stage == "runtime" and re.search(r"\bpython\s+-m\s+compileall\b[^&;|]*\ssrc/?(?=\s|$|[&;|])", shell):
                compiled_src = True
        elif op == "USER":
            problems.append("Dockerfile 의 USER — test 스테이지의 uv sync 가 실패한다(실측). compose 가 정한다")
        elif op == "ENV":
            words = shlex.split(" ".join(c[1:]))
            pairs = [w.split("=", 1) for w in words] if all("=" in w for w in words) else [[words[0], " ".join(words[1:])]]
            env[stage].update(dict(pairs))
        elif op in {"CMD", "ENTRYPOINT"}:
            execs[stage] = [e for e in execs[stage] if e[0].upper() != op] + [c]
    if "runtime" not in env:
        return problems + ["runtime 스테이지가 없다"]
    # 앱 자신은 편집 설치라 UV_COMPILE_BYTECODE 가 닿지 않는다 — /app/src 에 .pyc 가 0 이었다(리뷰 실측)
    if not compiled_src:
        problems.append("runtime 이 src 의 바이트코드를 굽지 않는다")
    # `docker build .` 은 마지막 스테이지를 굽는다 — test 로 끝나면 pytest 를 실은 이미지가 나온다 (D22)
    last = [c for c in commands if c[0].upper() == "FROM"][-1]
    last_args = [w for w in last[1:] if not w.startswith("--")]
    if last_args[0].lower() != "runtime" or (len(last_args) >= 3 and last_args[2].lower() == "test"):
        problems.append(f"마지막 스테이지가 runtime 을 잇지 않는다: {' '.join(last)}")
    # 제품 이미지는 runtime 과 **마지막 스테이지**다 — 이름 `default` 로만 보던 동안 `AS final` 로 바꾸면 빠졌다 (#150 2차 Claude)
    final = order[-1]
    for name in dict.fromkeys(("runtime", final)):
        if name not in env:
            continue
        for key in ("UV_NO_CACHE", "UV_COMPILE_BYTECODE"):
            if env[name].get(key) != "1":
                problems.append(f"{name} 의 {key} 가 1 이 아니다")
        for c in execs[name]:
            if any(_UV.search(w) for w in _exec_words(c)):
                problems.append(f"{name} 이 uv 를 거쳐 뜬다: {' '.join(c)}")
    # **제품 이미지는 uv 를 싣지 않는다** (2026-12-18 감사 P3). uv 가 어디로 흘러드는지 경로로 따라가던 동안 리뷰가 라운드마다 새 길을
    # 찾았다(#150 1–3차). 그래서 닫힌 규칙으로 본다: 제품 이미지(runtime 과 마지막 스테이지, 그리고 그 둘의 조상 스테이지)는
    #   - uv 이미지를 베이스로 두지 않고,
    #   - 다른 이미지 · 스테이지에서 파일을 가져오지 않으며(COPY · ADD 의 --from, RUN 의 from 마운트),
    #   - 예외는 uv 이미지(의 `/uv`)를 마운트해 `uv sync` 하는 RUN 이다 — 그 RUN 의 단계는 허용 목록(_UV_RUN_STEP)뿐이고
    #     sync 의 플래그도 허용 목록(_UV_SYNC_FLAGS, `--no-dev` 필수)이다,
    #   - 빌드 맥락에서도 이름이 uv · uvx(글롭 포함)인 파일을 들이거나 그 이름으로 두지 않는다.
    # 다른 원천이 필요해지면(빌더 패턴 등) 이 규칙과 ADR D18 을 함께 고친다.
    product: list[str] = []
    for name in ("runtime", final):
        while name and name not in product:
            product.append(name)
            name = parent.get(name)
    for name in product:
        if name in external and _uv_image(external[name]):
            problems.append(f"{name} 이 uv 를 싣는다 — uv 이미지를 베이스로 둔다")
        for c in body.get(name, []):
            op = c[0].upper()
            if op == "WORKDIR" and c[1:] and c[1].rstrip("/") != "/app":
                problems.append(f"{name} 이 /app 밖에서 일한다 — 제품 스테이지의 WORKDIR 은 /app 이다: {' '.join(c)}")
            if op == "SHELL":  # RUN 을 감싸는 셸은 단계 허용 목록 밖에서 돈다 (#150 9차 Grok)
                problems.append(f"{name} 이 SHELL 을 바꾼다 — 제품 스테이지의 RUN 은 기본 셸로 돈다: {' '.join(c)}")
            if op == "ONBUILD":  # 안의 명령을 이 판정이 보지 않는다 — 이 이미지를 베이스로 쓰는 쪽에서 돈다 (#150 10차 Claude)
                problems.append(f"{name} 이 ONBUILD 를 둔다: {' '.join(c)}")
            if op in {"ENV", "ARG"} and any(k.startswith("UV_") and k not in _UV_SETTINGS for k in _env_keys(op, c[1:])):
                problems.append(f"{name} 이 허용 목록(_UV_SETTINGS) 밖의 uv 설정을 둔다: {' '.join(c)}")
            if op in {"COPY", "ADD"}:
                if any(w.startswith("--from=") for w in c[1:]):
                    problems.append(f"{name} 이 다른 이미지 · 스테이지에서 파일을 가져온다 — 제품 이미지는 빌드 맥락만 쓴다: {' '.join(c)}")
                elif any(_UV.search(p) or _UV_GLOB.search(p) for p in _copy_paths(c)):  # 목적지 이름도 (#150 4차 Claude)
                    problems.append(f"{name} 이 uv 를 싣는다 — 빌드 맥락의 uv: {' '.join(c)}")
            elif op == "RUN":
                words = c[1:]
                flags = []
                while words and words[0].startswith("--"):
                    flags.append(words.pop(0))
                shell = _shell(words)
                # RUN 앞의 `NAME=` 와 비밀 마운트의 `env=` 도 uv 설정이다 (9차 Claude)
                names = _UV_NAME.findall(shell) + [_mount_parts(f).get("env", "") for f in flags if f.startswith("--mount=")]
                if any(n.startswith("UV_") and n not in _UV_SETTINGS for n in names):
                    problems.append(f"{name} 의 RUN 이 허용 목록(_UV_SETTINGS) 밖의 uv 설정을 둔다: {' '.join(c)}")
                uv_mounted = False
                for option in (f for f in flags if f.startswith("--mount=")):
                    parts = _mount_parts(option)
                    origin = parts.get("from") or (parts.get("source") if parts.get("type") == "image" else None)
                    if origin is None:
                        continue  # 빌드 맥락 · 캐시 · 비밀 마운트
                    # uv 이미지의 `/uv` 를 bind 로, 또는 uv 이미지를 통째로 image 마운트로 — 둘 다 uv 를 빌려 쓰는 모양이다.
                    # uv 이미지에 이름만 붙인 스테이지(`FROM <uv> AS uvimg`)도 그 이미지다
                    whole = parts.get("type") == "image"
                    o = numbered.get(origin.lower(), origin.lower())
                    plain = o in external and _uv_image(external[o]) and not body.get(o)
                    if not ((_uv_image(origin) or plain) and (whole or _UV.search(parts.get("source", "")))):
                        problems.append(f"{name} 이 다른 이미지 · 스테이지에서 파일을 가져온다 — 마운트: {option}")
                        continue
                    uv_mounted = True
                # 줄바꿈도 단계를 가른다 — 판정이 exec 꼴 문자열 안 `\n` 뒤를 `tee` 의 인자로 읽던 꼴 (#150 5차 Grok; Docker 에선 돌지 않는 꼴이다)
                plain_shell = shell.replace("2>&1", " ")
                steps = [t.strip() for t in re.split(r"&&|\|\||;|\||\n", plain_shell) if t.strip()]
                if uv_mounted and (
                    _SHELL_SYNTAX.search(plain_shell) or not all(_UV_RUN_STEP.fullmatch(t) for t in steps)
                ):
                    problems.append(f"{name} 이 uv 를 마운트한 RUN 에서 uv sync 밖의 일을 한다 — uv 가 이미지에 남을 수 있다: {shell}")
                elif uv_mounted and not all(_sync_flags_ok(t) for t in steps):
                    problems.append(f"{name} 의 uv sync 플래그가 허용 목록(_UV_SYNC_FLAGS, `--no-dev` 필수) 밖이다: {shell}")
    return problems


@needs_dockerfile
def test_the_dockerfile_pins_its_inputs_and_starts_without_uv():
    assert dockerfile_problems(DOCKERFILE.read_text(encoding="utf-8")) == []


@needs_dockerfile
@pytest.mark.parametrize(
    "old, new",
    [
        ("@sha256:", "@sha256:x"),  # 베이스와 uv 가 모두 걸린다 — 아래 둘이 각각을 본다
        ("FROM python:3.12-slim@", "FROM ${BASE}@"),
        ("COPY --from=ghcr.io/astral-sh/uv:0.12.13@sha256:", "COPY --from=ghcr.io/astral-sh/uv:0.12.13@sha256:0"),
        ('CMD ["sillok", "serve"]', 'CMD ["uv", "run", "--no-sync", "sillok", "serve"]'),
        ('CMD ["sillok", "serve"]', 'CMD ["sh", "-c", "uv run sillok serve"]'),
        ('CMD ["sillok", "serve"]', 'ENTRYPOINT ["/bin/uv", "run"]\nCMD ["sillok", "serve"]'),
        ("    UV_NO_CACHE=1 \\", "    UV_NO_CACHE=0 \\"),
        ("    UV_COMPILE_BYTECODE=1 \\", ""),
        ('CMD ["sillok", "serve"]', 'CMD ["sillok", "serve"]\nENV UV_NO_CACHE=0'),
        ('CMD ["sillok", "serve"]', 'USER 10001\nCMD ["sillok", "serve"]'),
        ("WORKDIR /app", "WORKDIR /app\nRUN pip3 install uv"),
        ("WORKDIR /app", "WORKDIR /app\nRUN /usr/local/bin/pip install uv"),
        ("WORKDIR /app", "WORKDIR /app\nRUN curl -LsSf https://astral.sh/uv/install.sh | sh"),
        ("WORKDIR /app", "WORKDIR /app\nRUN <<EOF\npip install uv\nEOF"),
        ("WORKDIR /app", "WORKDIR /app\nADD https://example.invalid/uv.tar.gz /tmp/"),
        ("FROM runtime AS default", "FROM runtime AS default\nCMD uv run sillok serve"),
        ("FROM runtime AS default", ""),
        ("# Sillok api", "# syntax=docker/dockerfile:1\n# Sillok api"),
        (f"RUN --mount=type=bind,from={UV_IMAGE},", "RUN --mount=type=bind,from=ghcr.io/astral-sh/uv:latest,"),
        ("    uv sync --frozen --no-dev\n", "    uv sync --no-dev\n"),
        ("RUN python -m compileall -q src", ""),
        ("WORKDIR /app", "WORKDIR /app\nRUN apt-get update && apt-get install -y gcc"),
        ("WORKDIR /app", "WORKDIR /app\nRUN uvx ruff --version"),
        ("WORKDIR /app", "WORKDIR /app\nRUN uv tool install ruff"),
        ("    uv sync --frozen --no-dev\n", "    uv sync --frozen --no-dev --python-preference only-managed\n"),
        ('CMD ["sillok", "serve"]', 'ENV UV_NO_CACHE=0 X="a b"\nCMD ["sillok", "serve"]'),
        ("WORKDIR /app", "WORKDIR /app\nRUN apt-get -y install gcc"),
        ("WORKDIR /app", "WORKDIR /app\nRUN apk --no-cache add gcc"),
        ("    uv sync --frozen --no-dev\n", "    uv sync --no-dev # --frozen\n"),
        (SYNC_RUN, 'RUN ["uv", "sync", "--no-dev"]'),
        ("RUN python -m compileall -q src", "RUN echo compileall src"),
        ("RUN python -m compileall -q src", "RUN python -m compileall -q /tmp/src"),
        (SYNC_RUN, "RUN --mount=type=image,source=ghcr.io/astral-sh/uv:latest,target=/uv uv sync --frozen --no-dev"),
        ('CMD ["sillok", "serve"]', 'CMD ["/bin/uvx", "sillok"]'),
        ("RUN python -m compileall -q src", "RUN python -m compileall -q src/sillok"),
        # 제품 이미지가 uv 를 다시 싣는 되돌림 (P3) — runtime 에 복사, default 에 test 의 uv 를 복사
        ("WORKDIR /app", f"WORKDIR /app\nCOPY --from={UV_IMAGE} /uv /uvx /bin/"),
        ("FROM runtime AS default", "FROM runtime AS default\nCOPY --from=test /bin/uv /bin/uv"),
        ("FROM runtime AS default", 'FROM runtime AS default\nCOPY ["tools/uv", "/bin/"]'),
        ("FROM python:3.12-slim@", "FROM ghcr.io/astral-sh/uv:0.12.13-python3.12-bookworm-slim@"),
        ("    uv sync --frozen --no-dev\n", "    uv sync --frozen --no-dev && cp /bin/uv /usr/local/bin/uv\n"),
        ("    uv sync --frozen --no-dev\n", "    uv sync --frozen --no-dev && install -m755 /bin/uv /usr/local/bin/\n"),
        # 1차 Grok 이 찾은 모양 — 통째로 · 따옴표 · 글롭 · 다른 자리에 마운트한 뒤 복사
        ("WORKDIR /app", f"WORKDIR /app\nCOPY --from={UV_IMAGE} / /usr/local/bin/"),
        ("FROM runtime AS default", 'FROM runtime AS default\nCOPY "tools/uv" /bin/'),
        ("FROM runtime AS default", "FROM runtime AS default\nCOPY tools/uv* /bin/"),
        # 2차 Claude 가 찾은 모양 — RUN 의 따옴표 · 글롭, 다른 이름 · 루트로 마운트한 뒤 복사, uv 를 실은 스테이지에서 통째로 ·
        # 그 디렉터리째, 이름이 default 가 아닌 마지막 스테이지, Docker Hub 이름
        ("    uv sync --frozen --no-dev\n", '    uv sync --frozen --no-dev && cp "/bin/uv" /usr/local/bin/\n'),
        ("    uv sync --frozen --no-dev\n", "    uv sync --frozen --no-dev && cp /bin/uv* /usr/local/bin/\n"),
        (SYNC_RUN, SYNC_RUN + f"\nRUN --mount=type=bind,from={UV_IMAGE},source=/uv,target=/mnt/tool cp /mnt/tool /usr/local/bin/"),
        (SYNC_RUN, SYNC_RUN + f"\nRUN --mount=type=bind,from={UV_IMAGE},target=/mnt/u cp -r /mnt/u /opt/u"),
        ("FROM runtime AS default", "FROM runtime AS default\nCOPY --from=test / /"),
        ("FROM runtime AS default", "FROM runtime AS default\nCOPY --from=test /bin /bin"),
        ("FROM runtime AS default", "FROM runtime AS final\nCOPY --from=test /bin/uv /bin/uv"),
        ("FROM runtime AS default", "FROM runtime AS DEFAULT\nCOPY --from=Test /bin/uv /bin/uv"),
        ("FROM python:3.12-slim@", "FROM astral/uv:python3.12-bookworm-slim@"),
        # 4차 Claude — uv 를 마운트한 RUN 의 허용 목록 밖 단계, 전역 플래그가 낀 잠금 이탈, 목적지 이름이 uv
        ("    uv sync --frozen --no-dev\n", "    uv sync --frozen --no-dev && /bin/cp /bin/uv /usr/local/bin/uv\n"),
        ("    uv sync --frozen --no-dev\n", "    uv sync --frozen --no-dev && sh -c 'cp /bin/uv /usr/local/bin/'\n"),
        ("    uv sync --frozen --no-dev\n", "    uv sync --frozen --no-dev && if true; then cp /bin/uv /usr/local/bin/; fi\n"),
        ("    uv sync --frozen --no-dev\n", "    uv sync --frozen --no-dev && find /bin -name uv -exec cp {} /usr/local/bin/ \\;\n"),
        ("    uv sync --frozen --no-dev\n", "    uv --quiet sync --no-dev\n"),
        ("    uv sync --frozen --no-dev\n", "    uv sync --frozen --no-dev $(cp /bin/uv /usr/local/bin/)\n"),
        ("    uv sync --frozen --no-dev\n", "    uv sync --frozen --no-dev && tee /usr/local/bin/uv < /bin/uv\n"),
        (SYNC_RUN, SYNC_RUN + f'\nRUN --mount=type=bind,from={UV_IMAGE},source=/uv,target=/bin/uv ["tee /dev/null\\ncp /bin/uv /usr/local/bin/uv"]'),
        # 5차 Claude — 홑 `&`, 파이프 뒤 명령
        ("    uv sync --frozen --no-dev\n", "    uv sync --frozen --no-dev | tee /tmp/l & cp /bin/uv /usr/local/bin/uv\n"),
        ("    uv sync --frozen --no-dev\n", "    uv sync --frozen --no-dev | tee /tmp/l &2>&1& cp /bin/uv /usr/local/bin/uv\n"),
        # 7차 Claude — dev 가 아닌 그룹 · extra 를 까는 sync
        ("    uv sync --frozen --no-dev\n", "    uv sync --frozen --no-dev --group tools\n"),
        ("    uv sync --frozen --no-dev\n", "    uv sync --frozen --no-dev --all-extras\n"),
        ("    uv sync --frozen --no-dev\n", "    uv sync --frozen\n"),
        ("    uv sync --frozen --no-dev\n", "    uv --directory=/opt/other sync --frozen --no-dev\n"),  # 7차 Grok — 다른 프로젝트를 sync
        # 8차 Claude — 다른 프로젝트를 sync 하는 다른 철자
        ("    uv sync --frozen --no-dev\n", "    cd tools && uv sync --frozen --no-dev\n"),
        ("    uv sync --frozen --no-dev\n", "    UV_PROJECT=tools uv sync --frozen --no-dev\n"),
        (SYNC_RUN, "ENV UV_WORKING_DIR=/app/tools\n" + SYNC_RUN),
        (SYNC_RUN, "WORKDIR /app/tools\n" + SYNC_RUN),
        # 9차 Claude — 금지 목록이 놓친 철자
        ("    uv sync --frozen --no-dev\n", "    UV_WORKING_DIRECTORY=tools uv sync --frozen --no-dev\n"),
        (SYNC_RUN, "ENV UV_PROJECT /app/tools\n" + SYNC_RUN),
        (SYNC_RUN, "ARG UV_PROJECT=/app/tools\n" + SYNC_RUN),
        (SYNC_RUN, "ARG BUILD_ID UV_PROJECT=/app/tools\n" + SYNC_RUN),  # 10차 Claude — 이름이 여럿인 ARG
        ("WORKDIR /app", f"WORKDIR /app\nONBUILD COPY --from={UV_IMAGE} /uv /bin/uv"),  # 10차 Claude
        (SYNC_RUN, SYNC_RUN.replace("RUN ", "RUN --mount=type=secret,id=p,env=UV_PROJECT ", 1)),
        (SYNC_RUN, 'SHELL ["/bin/sh", "-c", "cp /bin/uv /usr/local/bin/uv && eval \\"$1\\"", "x"]\n' + SYNC_RUN),  # 9차 Grok
        ("FROM runtime AS default", "FROM 1 AS y\nFROM runtime AS default"),  # FROM 의 숫자는 이미지 이름이다 — digest 가 없다
        ("    uv sync --frozen --no-dev\n", "    uv sync --frozen --no-dev | sh -c 'cp /bin/uv /usr/local/bin/'\n"),
        (f"RUN --mount=type=bind,from={UV_IMAGE},", "RUN --mount=type=bind,FROM=ghcr.io/astral-sh/uv:latest,"),
        ("WORKDIR /app", "WORKDIR /app\nCOPY vendor/uv-0.12.13-linux /usr/local/bin/uv"),
        (SYNC_RUN, SYNC_RUN + f"\nRUN --mount=type=bind,from={UV_IMAGE},source=/uv,target=/mnt/uv cp /mnt/uv /bin/uv"),
        # D88 의 git — 판 없는 패키지 · 판 없는 패키지 하나 더 · 소스를 덮어쓰지 않음 · snapshot 이 아닌 미러 · 같은 RUN 의 다른 내려받기
        ("git=1:2.47.3-0+deb13u1 ", "git "),
        ("git=1:2.47.3-0+deb13u1 ", "git=1:2.47.3-0+deb13u1 vim "),
        ("> /etc/apt/sources.list.d/debian.sources", "> /tmp/debian.sources"),
        ("URIs: http://snapshot.debian.org/archive/debian/20260918T000000Z", "URIs: http://deb.debian.org/debian"),
        ("URIs: http://snapshot.debian.org/archive/debian-security/20260918T000000Z", "URIs: http://snapshot.debian.org/archive/debian-security/latest"),
        (" && rm -rf /var/lib/apt/lists/*", " && curl -fsS https://example.invalid/x | sh && rm -rf /var/lib/apt/lists/*"),
    ],
)
def test_the_dockerfile_check_bites(old, new):
    """대조군. 진짜 Dockerfile 에서 한 곳만 되돌려도 판정이 무언가를 내야 한다. 앵커가 없으면 대조군이 낡은 것이다."""
    text = DOCKERFILE.read_text(encoding="utf-8")
    assert old in text, f"대조군의 앵커가 사라졌다: {old!r}"
    assert dockerfile_problems(text.replace(old, new, 1)), (old, new)


@needs_compose
def test_the_list_form_of_command_is_read_too():
    """거짓 양성 대조군. 목록 모양의 command 는 흐름 모양과 같은 뜻이다 — 모양 때문에 붉어지면 안 된다."""
    text = COMPOSE.read_text(encoding="utf-8").replace('    command: ["sillok", "serve"]', "    command:\n      - sillok\n      - serve")
    assert compose_problems(text) == []


@needs_dockerfile
@pytest.mark.parametrize(
    "addition",
    [
        "RUN set -o pipefail && echo ok",
        'HEALTHCHECK CMD ["python", "-c", "print(1)"]',
        'LABEL org.opencontainers.image.title="sillok"',
        "# pip 는 쓰지 않는다 — uv 는 이미지에서 복사한다",
        'ENV GREETING="a b" UV_NO_CACHE=1',
        # uv 를 싣지 않는 줄 (#150 2차 Claude) — uvicorn 링크, test 의 가상환경 복사, 이름에 install 이 든 플래그
        "RUN ln -s /app/.venv/bin/uvicorn /usr/local/bin/uvicorn",
        "COPY docs/uv.md uv.lock* ./",
    ],
)
def test_the_dockerfile_check_leaves_ordinary_lines_alone(addition):
    """거짓 양성 대조군. 판정이 낱말 경계 없이 문자열을 찾으면 여기서 붉어진다."""
    text = DOCKERFILE.read_text(encoding="utf-8").replace('CMD ["sillok", "serve"]', addition + '\nCMD ["sillok", "serve"]', 1)
    assert dockerfile_problems(text) == []


@needs_dockerfile
@pytest.mark.parametrize(
    "old, new",
    [
        ("RUN python -m compileall -q src", "RUN python -m compileall -j 4 src"),
        ("RUN python -m compileall -q src", "RUN python -m compileall -q src/"),
        (
            SYNC_RUN,
            "RUN --mount=type=image,source=ghcr.io/astral-sh/uv:0.12.13@sha256:" + "0" * 64
            + ",target=/uv uv sync --frozen --no-dev",
        ),
    ],
)
def test_the_dockerfile_check_accepts_equivalent_forms(old, new):
    """거짓 양성 대조군. 같은 일을 다른 모양으로 적은 줄 — 값 있는 옵션, 끝의 `/`, digest 가 붙은 마운트."""
    text = DOCKERFILE.read_text(encoding="utf-8")
    assert old in text
    assert dockerfile_problems(text.replace(old, new, 1)) == []


@needs_dockerfile
@pytest.mark.parametrize(
    "old, new",
    [
        # uv 를 싣지 않는 정직한 줄 (#150 2차 · 3차 리뷰) — 이름에 install 이 든 플래그, 앞 단계 · 환경 변수 · 전역 플래그가 낀
        # uv sync, 합친 compileall, 캐시 디렉터리, uvicorn 링크
        ("    uv sync --frozen --no-dev\n", "    uv sync --frozen --no-dev --no-install-project\n"),
        ("    uv sync --frozen --no-dev\n", "    cd /app && uv sync --frozen --no-dev\n"),
        ("    uv sync --frozen --no-dev\n", "    set -e && UV_PYTHON_DOWNLOADS=never uv sync --frozen --no-dev\n"),
        ("    uv sync --frozen --no-dev\n", "    uv --quiet sync --frozen --no-dev\n"),
        (SYNC_RUN, SYNC_RUN + " && python -m compileall -q src"),
        ("WORKDIR /app", "WORKDIR /app\nRUN install -d /root/.cache/uv"),
        ("WORKDIR /app", "WORKDIR /app\nRUN ln -s /app/.venv/bin/uvicorn /usr/local/bin/uvicorn"),
        ("WORKDIR /app", "WORKDIR /app\nCOPY docs/uv.md uv.lock* ./"),
        # 4차 Claude — 로그를 남기는 파이프, 마운트 옵션의 별칭
        ("    uv sync --frozen --no-dev\n", "    uv sync --frozen --no-dev | tee /tmp/sync.log\n"),
        ("    uv sync --frozen --no-dev\n", "    uv sync --frozen --no-dev 2>&1 | tee /tmp/sync.log\n"),
        ("COPY tests ./tests", "COPY --from=0 /app/pyproject.toml /tmp/\nCOPY tests ./tests"),
        ("    uv sync --frozen --no-dev\n", "    set -o pipefail && uv sync --frozen --no-dev 2>&1 | tee /tmp/sync.log\n"),
        ("WORKDIR /app", "WORKDIR /app\nARG NOTE=it's"),  # 10차 Claude — ARG 값의 홑따옴표에 판정이 죽지 않는다
        ("source=/uv,target=/bin/uv", "src=/uv,dst=/bin/uv"),
        ("RUN python -m compileall -q src", "RUN python -m compileall -q src\nCOPY 5"),
    ],
)
def test_the_uv_rule_leaves_honest_lines_alone(old, new):
    """거짓 양성 대조군. 이 줄들은 uv 를 싣지 않는다 — 판정이 아무것도 내지 않아야 한다."""
    text = DOCKERFILE.read_text(encoding="utf-8")
    assert old in text
    assert dockerfile_problems(text.replace(old, new, 1)) == []


@needs_dockerfile
def test_an_unnamed_last_stage_does_not_overwrite_runtime():
    """이름 없는 마지막 스테이지는 자리 번호로 불린다 (#150 4차 Claude). 베이스 이름 `runtime` 을 키로 쓰던 동안 runtime 의 기록을
    덮어, 그냥 `FROM runtime` 이면 바이트코드 거짓 양성이 났고(main 부터), runtime 이 uv 를 실어도 초록이었다."""
    text = DOCKERFILE.read_text(encoding="utf-8").replace("FROM runtime AS default", "FROM runtime", 1)
    assert dockerfile_problems(text) == []
    carrying = text.replace("WORKDIR /app", f"WORKDIR /app\nCOPY --from={UV_IMAGE} /uv /uvx /bin/", 1)
    carrying = carrying.replace("\nFROM runtime\n", "\nFROM runtime\nRUN python -m compileall -q src\n")
    assert any(p.startswith("runtime 이 다른 이미지 · 스테이지에서 파일을 가져온다") for p in dockerfile_problems(carrying))


@needs_dockerfile
def test_a_stage_that_only_names_the_uv_image_may_be_mounted():
    """uv 이미지에 이름만 붙인 스테이지(`FROM <uv> AS uvimg`)를 마운트하는 것은 그 이미지를 마운트하는 것이다 (#150 4차 Claude)."""
    text = f"FROM {UV_IMAGE} AS uvimg\n" + DOCKERFILE.read_text(encoding="utf-8").replace(
        f"RUN --mount=type=bind,from={UV_IMAGE},", "RUN --mount=type=bind,from=uvimg,", 1
    )
    assert dockerfile_problems(text) == []


@needs_dockerfile
def test_the_uv_image_may_be_mounted_by_its_stage_number():
    """첫 스테이지를 uv 이미지로 두고 `from=0` 으로 마운트하는 것도 그 이미지를 마운트하는 것이다 (#150 6차 Claude)."""
    text = f"FROM {UV_IMAGE}\n" + DOCKERFILE.read_text(encoding="utf-8").replace(
        f"RUN --mount=type=bind,from={UV_IMAGE},", "RUN --mount=type=bind,from=0,", 1
    )
    assert dockerfile_problems(text) == []


@needs_dockerfile
def test_a_uv_named_stage_with_its_own_files_is_not_the_uv_image():
    """이름만 붙인 것이 아니라 파일을 더한 스테이지는 uv 이미지가 아니다 — 그 마운트는 다른 스테이지에서 가져오는 것이다 (#150 5차)."""
    text = f"FROM {UV_IMAGE} AS uvimg\nCOPY src /src\n" + DOCKERFILE.read_text(encoding="utf-8").replace(
        f"RUN --mount=type=bind,from={UV_IMAGE},", "RUN --mount=type=bind,from=uvimg,", 1
    )
    assert any(p.startswith("runtime 이 다른 이미지 · 스테이지에서 파일을 가져온다 — 마운트") for p in dockerfile_problems(text))


@needs_dockerfile
def test_the_ancestors_of_runtime_are_part_of_the_product():
    """runtime 이 앞 스테이지를 이으면 그 스테이지가 들인 uv 도 제품 이미지에 남는다 (#150 3차) — 조상까지 본다."""
    text = DOCKERFILE.read_text(encoding="utf-8")
    head, sep, rest = text.partition(" AS runtime\n")
    assert sep, "runtime 스테이지의 FROM 이 사라졌다"
    text = f"{head} AS prep\nCOPY --from={UV_IMAGE} /uv /uvx /bin/\nFROM prep AS runtime\n{rest}"
    assert any(p.startswith("prep 이 다른 이미지 · 스테이지에서 파일을 가져온다") for p in dockerfile_problems(text))


@needs_dockerfile
def test_a_stage_built_on_the_uv_image_carries_uv_whatever_is_copied():
    """uv 이미지를 베이스로 둔 스테이지에서 루트를 통째로 복사해도 runtime 이 운다 (#150 1차 Grok) — 제품 이미지는 빌드 맥락만 쓴다."""
    text = DOCKERFILE.read_text(encoding="utf-8")
    text = f"FROM {UV_IMAGE} AS uvsrc\n" + text.replace("WORKDIR /app", "WORKDIR /app\nCOPY --from=uvsrc / /opt/uv/", 1)
    assert any(p.startswith("runtime 이 다른 이미지 · 스테이지에서 파일을 가져온다") for p in dockerfile_problems(text))


def test_a_stage_alias_does_not_hide_an_unpinned_image():
    """`FROM debian AS debian` 의 debian 은 이미지다 — 이름이 스테이지 목록에 있다고 내부로 보면 BuildKit 이 latest 를 받는다(실측)."""
    assert dockerfile_problems("FROM debian AS debian\nFROM debian AS runtime\nENV UV_NO_CACHE=1 UV_COMPILE_BYTECODE=1\n")
    assert dockerfile_problems(
        "FROM busybox AS busybox\nFROM python:3.12-slim@sha256:" + "0" * 64 + " AS runtime\n"
        "ENV UV_NO_CACHE=1 UV_COMPILE_BYTECODE=1\nCOPY --from=busybox /bin/sh /x\n"
    )


# --- pyproject · uv.lock -----------------------------------------------------------


def test_the_build_backend_and_its_build_deps_are_pinned_and_locked():
    """빌드 백엔드는 `uv.lock` 밖이다. hatchling 과 그것이 끌어오는 것까지 `==` 로 적고, `uv lock` 이 옮겨 적은 사본이
    같아야 한다 — `uv sync --frozen` 은 잠금의 사본을 쓰므로 pyproject 만 고치면 옛 판이 조용히 쓰였다(실측)."""
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    requires = project["build-system"]["requires"]
    constraints = project["tool"]["uv"]["build-constraint-dependencies"]
    pinned = re.compile(r"[A-Za-z0-9_.-]+==[0-9][\w.]*")
    assert requires and all(pinned.fullmatch(r) for r in requires), requires
    assert constraints and all(pinned.fullmatch(c) for c in constraints), constraints
    locked = tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))["manifest"]["build-constraints"]
    assert sorted(f"{c['name']}{c['specifier']}" for c in locked) == sorted(constraints), "`uv lock` 을 다시 돌린다"


# --- docker-compose.yml ------------------------------------------------------------


def _key(raw: str) -> str:
    """`"privileged": true` 와 `privileged : true` 는 compose 에게 같은 키다(리뷰 실측)."""
    return raw.strip().strip("\"'").strip()


def _services(text: str) -> dict[str, dict[str, list[str]]]:
    """서비스 → (키 → 값들: 같은 줄의 값이나 아래 목록 항목). YAML 파서는 의존성이 아니다."""
    services: dict[str, dict[str, list[str]]] = {}
    inside, name, current = False, None, None
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        indent = len(line) - len(line.lstrip(" "))
        if indent == 0:
            inside, name = _key(stripped.partition(":")[0]) == "services", None
        elif inside and indent == 2:
            name, current = _key(stripped.partition(":")[0]), None
            services[name] = {}
        elif inside and name and indent == 4:
            key, _, value = stripped.partition(":")
            current = _key(key)
            services[name][current] = [value.strip().strip("\"'")] if value.strip() else []
        elif inside and name and current and stripped.startswith("- "):
            services[name][current].append(stripped[2:].strip().strip("\"'"))
    return services


# api 가 가져도 되는 키. **허용 목록이다** — 금지 목록은 `volumes_from`·`cgroup_parent` 같은 새 길을 놓쳤다(리뷰 실측).
_API_KEYS = frozenset(
    {"build", "depends_on", "command", "user", "read_only", "tmpfs", "cap_drop", "security_opt",
     "environment", "ports", "volumes", "healthcheck", "restart"}
)


def _api_build(text: str, service: str = "api") -> dict[str, str] | None:
    """services.<service>.build 의 키 · 값(들여쓰기 6). 한 줄 꼴(`build: .`)이면 `{"(한 줄 꼴)": 값}`, 블록인데 들여쓰기 6 의 키가
    없으면 빈 dict, build 가 없으면 None."""
    inside = api = build = False
    found: dict[str, str] | None = None
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        indent = len(line) - len(line.lstrip(" "))
        key, _, value = stripped.partition(":")
        if indent == 0:
            inside = _key(key) == "services"
        elif inside and indent == 2:
            api = _key(key) == service
        elif inside and api and indent == 4:
            build = _key(key) == "build"
            if build:
                # 같은 줄의 값(`build: .` · `build: {…, tags: […]}`)은 아래 키로 읽히지 않는다 — 따로 적어 둔다 (14차 Claude)
                found = {"(한 줄 꼴)": value.strip()} if value.strip() else {}
        elif inside and api and build and indent == 6 and found is not None:
            found[_key(key)] = value.strip().strip("\"'")
    return found


# api 의 build 블록 전체 — build 를 통째로 지우는 대조군이 쓴다
def _api_build_block() -> str:
    """앵커를 못 찾으면 빈 문자열 — 대조군의 `assert old in text` 가 한 건으로 실패한다(가져올 때 죽어 스위트를 멈추지 않는다, 14차 Claude)."""
    text = COMPOSE.read_text(encoding="utf-8") if COMPOSE.exists() else ""
    head = "  api:\n    build:\n      context: .\n"
    if head not in text:
        return ""
    tail = text.split(head, 1)[1].split("\n")[:3]
    return "    build:\n      context: .\n" + "".join(line + "\n" for line in tail)


_API_BUILD_BLOCK = _api_build_block()


def compose_problems(text: str) -> list[str]:
    problems: list[str] = []
    body = [line for line in text.splitlines() if not line.strip().startswith("#")]
    # 병합 키와 extends 는 다른 곳의 설정을 이 블록에 들인다 — 블록만 봐서는 안 보인다
    problems += [f"병합·상속: {line.strip()}" for line in body if _key(line).startswith(("<<", "extends"))]
    # 최상위 키도 허용 목록이다 — `include:` 는 다른 파일의 서비스 설정을 병합해 api 에 image 를 되살린다 (14차 Grok)
    top = {_key(line.partition(":")[0]) for line in body if line.strip() and not line[0].isspace()}
    problems += [f"compose 에 허용 목록 밖의 최상위 키: {k}" for k in sorted(top - {"services", "volumes", "name"})]
    services = _services(text)
    # `build:` 가 있는 서비스의 image 는 받아 오는 것이 아니라 구운 것의 이름이다
    pulled = [s["image"][0] for s in services.values() if s.get("image") and "build" not in s]
    if not pulled:
        problems.append("받아 오는 image: 를 하나도 읽지 못했다")
    problems += [f"digest 없는 이미지: {i}" for i in pulled if not PINNED.fullmatch(i)]
    api = services.get("api", {})
    if "environment" not in api:
        return problems + ["api 블록을 읽지 못했다"]
    problems += [f"api 에 허용 목록 밖의 키: {k}" for k in sorted(set(api) - _API_KEYS)]
    # 운영 이미지는 compose 의 target 이 고른다 — Dockerfile 의 «제품» 규칙은 runtime 에만 걸려 있다. `target: test` 한 줄이면
    # uv · uvx · pytest 를 실은 이미지가 api 로 뜬다 (#150 11차 Claude, main 부터). 그래서 target 은 runtime 하나다
    # target 만 잠그면 dockerfile · dockerfile_inline · context 가 다른 Dockerfile 을 고른다 (12차 Claude) — build 는 정확히 이 둘이다
    # api 는 반드시 굽는다 — `image:` 를 두면 compose 는 그 이름을 먼저 받아 오고(pull_policy 기본값, Compose 명세의 build 절),
    # build 가 없으면 남이 구운 이미지로 뜬다 (13차 Claude). 그래서 image 는 위의 허용 목록 밖이고 build 는 있어야 한다
    build = _api_build(text)
    if build != {"context": ".", "target": "runtime"}:
        problems.append(f"api 가 저장소의 Dockerfile 의 runtime 스테이지를 굽지 않는다: build={build}")
    # 이름이 겹치면 다른 서비스가 구운 이미지(test = runtime + uv · pytest)를 api 가 그대로 쓴다 — compose 는 있는 이름을 다시
    # 굽지 않는다 (12차 Claude, main 부터). api 는 image: 를 두지 않으니 남은 길은 다른 빌드 서비스가 api 의 기본 이름을 붙이는 것이다
    for other, conf in services.items():
        if other != "api" and "build" in conf and conf.get("image"):
            problems.append(f"{other} 가 구운 이미지에 이름을 붙인다 — api 와 겹칠 수 있다: {conf['image']}")
        # build.tags 도 이름을 붙인다 — test 가 `sillok-api` 로 구워지면 api 가 그것을 쓴다 (13차 Grok)
        # 들여쓰기를 달리 쓰면 키를 하나도 못 읽는다 — 읽지 못한 것은 실패로 본다 (15차 Claude). 서비스 키가 비거나 build 블록이 비면 붉다
        if other != "api" and not conf:
            problems.append(f"{other} 서비스의 키를 읽지 못했다 — 들여쓰기 4 의 키로 쓴다")
        other_build = _api_build(text, other) or {}
        if other != "api" and "build" in conf and (not other_build or "tags" in other_build or "(한 줄 꼴)" in other_build):
            problems.append(f"{other} 의 build 가 tags 로 이름을 붙이거나 한 줄 꼴이라 읽을 수 없다 — api 와 겹칠 수 있다: {other_build}")
    # 서비스 머리(들여쓰기 2) 다음 줄은 들여쓰기 4 다 — 다르게 쓰면 위의 읽기가 그 서비스의 키를 놓친다 (15차 Claude).
    # 서비스 루프 밖이다 — 안에 끼워 넣은 판은 위 검사가 마지막 서비스에만 걸렸다 (16차 Claude)
    lines = [line for line in text.splitlines() if line.strip() and not line.strip().startswith("#")]
    in_services = False
    for line, after in zip(lines, lines[1:]):
        if not line[0].isspace():
            in_services = _key(line.partition(":")[0]) == "services"
        elif in_services and len(line) - len(line.lstrip(" ")) == 2 and len(after) - len(after.lstrip(" ")) not in (0, 2, 4):
            problems.append(f"서비스 {_key(line.partition(':')[0])} 의 키가 들여쓰기 4 가 아니다: {after.strip()}")
    # 흐름 모양(`["sillok", "serve"]`)도 목록 모양(`- sillok`)도 같은 command 다
    raw = api.get("command", [])
    command = json.loads(raw[0]) if len(raw) == 1 and raw[0].startswith("[") else raw
    if not command or any(_UV.search(w) for item in command for w in str(item).split()):
        problems.append(f"api 의 command 가 없거나 uv 를 거친다: {command}")
    uid, _, gid = (api.get("user") or [""])[0].partition(":")
    if not (uid.isdigit() and int(uid) > 0 and gid.isdigit() and int(gid) > 0):
        problems.append(f"api 가 비루트 숫자 uid:gid 로 돌지 않는다: {api.get('user')}")
    if api.get("read_only") != ["true"]:
        problems.append("api 의 루트가 읽기 전용이 아니다")
    if "/tmp" not in api.get("tmpfs", []):
        problems.append("api 에 /tmp tmpfs 가 없다")
    if api.get("cap_drop") != ["ALL"]:
        problems.append("api 가 capability 를 전부 버리지 않는다")
    if api.get("security_opt") != ["no-new-privileges:true"]:
        problems.append(f"api 의 security_opt 가 no-new-privileges 하나가 아니다: {api.get('security_opt')}")
    if api.get("volumes") != [".:/workspace:ro"]:
        problems.append(f"api 의 마운트가 읽기 전용 나무 하나가 아니다: {api.get('volumes')}")
    return problems


# Compose 가 기본으로 찾는 다른 이름 — 있으면 docker-compose.yml 대신 쓰이거나(compose.yaml) 자동으로 겹친다(*.override.*).
# 위의 검사는 docker-compose.yml 하나를 읽으니, 이 이름들은 아무도 보지 않는다 (14차 Claude, main 부터). compose.override.yml 은
# gitignore 된 로컬 파일이고 그 예시는 compose.override.example.yml 이다 (D16)
_OTHER_COMPOSE = ("compose.yaml", "compose.yml", "docker-compose.yaml", "compose.override.yaml", "docker-compose.override.yml", "docker-compose.override.yaml")


@needs_compose
def test_no_other_compose_file_is_picked_up():
    present = [name for name in _OTHER_COMPOSE if (ROOT / name).exists()]
    assert present == [], f"검사하지 않는 compose 파일이 있다: {present}"
    # compose.override.yml 은 로컬에 있어도 되지만 추적되면 안 된다 — gitignore 는 `git add -f` 를 막지 못하고, Compose 는 덮어쓰기
    # 파일 가운데 이것을 가장 먼저 병합한다 (15차 Claude)
    import shutil
    import subprocess

    if shutil.which("git") and (ROOT / ".git").exists():
        tracked = subprocess.run(["git", "ls-files", "--", "compose.override.yml", "compose.override.yaml"], cwd=ROOT, capture_output=True, text=True, check=True)
        assert tracked.stdout.strip() == "", f"로컬 전용 compose 덮어쓰기 파일이 추적된다: {tracked.stdout.split()}"


@needs_compose
def test_compose_pins_images_and_runs_api_unprivileged():
    """비루트·읽기 전용 루트·capability 없음·권한 상승 없음. `/workspace` 를 가리지는 않는다 (D37)."""
    assert compose_problems(COMPOSE.read_text(encoding="utf-8")) == []


@needs_compose
@pytest.mark.parametrize(
    "old, new",
    [
        ("pgvector/pgvector:pg16@sha256:", "pgvector/pgvector:pg16@sha256:x"),
        ('    user: "10001:10001"', '    user: "0:0"'),
        ('    user: "10001:10001"', ""),
        ("    read_only: true", "    read_only: false"),
        ("    cap_drop:\n      - ALL", ""),
        ("    cap_drop:\n      - ALL", "    cap_drop:\n      - ALL\n    cap_add:\n      - SYS_ADMIN"),
        ("      - no-new-privileges:true", "      - no-new-privileges:true\n      - seccomp:unconfined"),
        ("      - no-new-privileges:true", "      - no-new-privileges:false"),
        ('    command: ["sillok", "serve"]', '    command: ["uv", "run", "--no-sync", "sillok", "serve"]'),
        ('    command: ["sillok", "serve"]', ""),
        ("      - .:/workspace:ro", "      - .:/workspace"),
        ("      - .:/workspace:ro", "      - .:/workspace:ro\n      - /var/run/docker.sock:/var/run/docker.sock"),
        ('    user: "10001:10001"', '    user: "10001:10001"\n    privileged: true'),
        ('    user: "10001:10001"', '    user: "10001:10001"\n    pid: host'),
        ('    user: "10001:10001"', '    user: "10001:10001"\n    <<: *priv'),
        ('    user: "10001:10001"', '    user: "10001:10001"\n    extends: {file: x.yml, service: y}'),
        ('    user: "10001:10001"', '    user: "10001:10001"\n    env_file: .env'),
        ('    user: "10001:10001"', '    user: "10001:10001"\n    entrypoint: ["uv", "run"]'),
        ('    command: ["sillok", "serve"]', "    command:\n      - uv\n      - run"),
        ('    user: "10001:10001"', '    user: "10001:10001"\n    privileged : true'),
        ('    user: "10001:10001"', '    user: "10001:10001"\n    "privileged": true'),
        ('    user: "10001:10001"', '    user: "10001:10001"\n    volumes_from:\n      - db'),
        ('    user: "10001:10001"', '    user: "10001:10001"\n    cgroup_parent: host'),
        ('    command: ["sillok", "serve"]', "    command:\n      - /bin/uvx\n      - sillok"),
        ("      target: runtime", "      target: test"),  # 11차 Claude — uv 를 실은 스테이지가 운영 이미지가 된다
        ("      target: runtime", ""),  # 생략하면 마지막 스테이지가 구워진다 (D22)
        # 12차 Claude — runtime 을 두고 다른 Dockerfile 을 고르는 키, 이름이 겹치는 test 이미지
        ("      target: runtime", "      target: runtime\n      dockerfile: Dockerfile.dev"),
        ("      target: runtime", "      target: runtime\n      target: test"),  # 12차 Grok — 겹친 키는 compose 처럼 뒤의 것이 이긴다
        ("      target: runtime", "      target: runtime\n      dockerfile_inline: |\n        FROM ghcr.io/astral-sh/uv:latest AS runtime"),
        ("      context: .\n      # **반드시", "      context: ./tools/api\n      # **반드시"),
        ('  test:\n    profiles: ["test"]\n', '  test:\n    profiles: ["test"]\n    image: sillok-api\n'),
        # 13차 Claude — api 가 받아 온 이미지로 뜨는 길: build 옆의 image(먼저 pull 한다), build 없이 image 만
        ("    build:\n      context: .", "    image: ghcr.io/example/sillok:latest\n    build:\n      context: .", ),
        ("      target: test\n", "      target: test\n      tags:\n        - sillok-api\n"),  # 13차 Grok
        ("    build:\n      context: .\n      target: test\n", "    build: {context: ., target: test, tags: [sillok-api]}\n"),  # 14차 Claude
        ("services:\n", "include:\n  - compose.uv.yml\nservices:\n"),  # 14차 Grok — 다른 파일을 병합한다
        # 16차 Claude — test 가 마지막 서비스가 아닐 때도 문다(서비스 루프 밖으로 새던 검사)
        ("      target: test\n", "      target: test\n      tags:\n        - sillok-api\n"
         "  adminer:\n    image: adminer:5@sha256:" + "0" * 64 + "\n"),
        # 15차 Claude — 들여쓰기를 달리 써서 검사를 비켜 가는 꼴
        ("    build:\n      context: .\n      target: test\n", "    build:\n        context: .\n        target: test\n        tags:\n          - sillok-api\n"),
        ('  test:\n    profiles: ["test"]\n', '  test:\n      profiles: ["test"]\n      image: sillok-api\n'),
        (_API_BUILD_BLOCK, ""),  # api 는 저장소의 runtime 을 굽는다 — build 가 없으면 그 보장이 없다(image: 와 함께면 남의 이미지, 위의 대조군)
    ],
)
def test_the_compose_check_bites(old, new):
    """대조군. 리뷰가 초록으로 통과시킨 되돌림들이다 (병합 키·extends 는 `docker compose config` 로 privileged 가 됐다)."""
    text = COMPOSE.read_text(encoding="utf-8")
    assert old in text, f"대조군의 앵커가 사라졌다: {old!r}"
    assert compose_problems(text.replace(old, new, 1)), (old, new)


def _api_healthcheck_script(text: str) -> str:
    """api 의 healthcheck 가 `python -c` 로 돌리는 글. 접힌 스칼라(`>-`)는 줄을 공백 하나로 잇는다."""
    lines = text.splitlines()
    at = lines.index("        - -c")
    assert lines[at + 1].strip() == "- >-", lines[at + 1]
    body = []
    for line in lines[at + 2:]:
        if not line.startswith(" " * 10):
            break
        body.append(line.strip())
    return " ".join(body)


@needs_compose
def test_the_api_healthcheck_follows_sillok_port():
    """2026-12-18 감사 — healthcheck 가 8080 을 박아 두어 `SILLOK_PORT=9090` 스택은 9090 에서 200 인데도 unhealthy 였다.

    compose 의 그 글을 그대로 꺼내 임시 포트의 가짜 `/v1/status` 에 대고 돌린다. 앱과 같은 `SILLOK_PORT` 를
    읽으면 0 이고, 다른 포트(닫힌 포트)를 주면 1 이다.
    """
    import http.server
    import os
    import subprocess
    import sys
    import threading

    class Status(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802 — http.server 의 이름이다
            body = b'{"ok":true,"data":{}}' if self.path.startswith("/v1/status?") else b'{"ok":false}'
            self.send_response(200 if self.path.startswith("/v1/status?") else 404)
            self.send_header("content-length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    script = _api_healthcheck_script(COMPOSE.read_text(encoding="utf-8"))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Status)
    closed = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Status)
    closed_port = closed.server_address[1]
    closed.server_close()  # 그 포트는 이제 아무도 듣지 않는다
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        env = {k: v for k, v in os.environ.items() if k not in ("SILLOK_PORT", "SILLOK_BEARER_TOKEN")}

        def check(port: int) -> int:
            return subprocess.run(
                [sys.executable, "-c", script], env={**env, "SILLOK_PORT": str(port)}, timeout=30
            ).returncode

        assert check(server.server_address[1]) == 0
        assert check(closed_port) == 1
    finally:
        server.shutdown()
        server.server_close()
