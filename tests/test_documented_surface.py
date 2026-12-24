"""문서에 없는 표면이 코드에 생기지 않게 한다 — CLI 플래그 · 봉투 예시 문구 · `SILLOK_*` 이름.

2026-09-26 감사가 셋을 찾았다. `sillok migrate --migrations-dir` 는 D19 어디에도 없는 플래그였고(F015),
`scripts/smoke.mjs` 는 문서에 없는 `SILLOK_BASE` 를 읽었고(F016), service-and-mcp.md 의 봉투 예시
`"result required"` 는 그 문구를 내는 코드가 없었다(F059).

**손으로 쓴 기대 목록을 두지 않는다.** 기대는 정본 문서에서 읽고 실제는 코드에서 읽는다 —
한쪽만 고치면 붉어진다. 문서를 읽으므로 호스트에서만 돈다 (D22: test 이미지에는 `adr/`·`docs/`·`scripts/` 가 없다).
읽는 규칙(파서)은 문서 없이도 도는 합성 꼴로 따로 잠근다.
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import subprocess
from pathlib import Path

import pytest

from sillok import cli

REPO = Path(__file__).resolve().parents[1]
ADR = REPO / "adr" / "0001-v1-stack-decisions.md"
SRC = REPO / "src" / "sillok"

needs_repo_docs = pytest.mark.skipif(
    not ADR.exists(),
    reason=f"{ADR} 가 없다 — test 이미지에는 adr/ 가 없다 (D22). 호스트에서 돈다.",
)


# --- CLI 플래그 ↔ D19 (F015) ---------------------------------------------------

D19_HEADING = "### D19 CLI 계약"


def d19_block(adr_text: str) -> str:
    """D19 절의 첫 `text` 펜스. 절이나 펜스가 없으면 멈춘다 — 빈 기대는 공허한 통과다."""
    if D19_HEADING not in adr_text:
        raise ValueError("D19 절이 없다")
    section = adr_text.split(D19_HEADING, 1)[1].split("\n### ", 1)[0]
    match = re.search(r"^```text\n(.*?)^```", section, re.M | re.S)
    if match is None:
        raise ValueError("D19 에 CLI 블록이 없다")
    return match.group(1)


def documented_flags(block: str) -> dict[str, set[str]]:
    """`sillok <명령> …` 로 **줄을 시작하는** 줄마다 그 명령의 `--플래그` 집합.

    들여 쓴 설명 줄(`    --project    필수`)은 명령 줄이 아니다. 같은 명령이 두 줄이면 멈춘다 —
    어느 줄이 정본인지 이 검사가 고를 수 없다.
    """
    flags: dict[str, set[str]] = {}
    for line in block.splitlines():
        # 명령 없이 `sillok --플래그` 로 시작하는 줄은 최상위 파서의 몫(`""`)이다 (D104 ④).
        match = re.match(r"sillok (?:([a-z]+)\b)?(.*)$", line)
        if match is None or not (match[1] or match[2].startswith("--")):
            continue
        command, rest = match[1] or "", match[2]
        if command in flags:
            raise ValueError(f"D19 에 `sillok {command}` 줄이 둘이다")
        flags[command] = set(re.findall(r"--[a-z][a-z-]*", rest))
    if not flags:
        raise ValueError("D19 블록에 명령 줄이 없다")
    return flags


def _arguments(parser: argparse.ArgumentParser) -> set[str]:
    """한 파서가 받는 인자 전부. 옵션은 옵션 문자열로, 위치 인자는 `<dest>` 로 센다.

    `-h/--help` 와 하위 명령 묶음만 뺀다 — 앞은 argparse 가 붙이는 것이고 뒤는 명령 자체다.
    위치 인자를 세지 않으면 `migrate DIRECTORY` 처럼 플래그가 아닌 모양으로 같은 표면이 되살아난다(리뷰 실측).
    """
    found: set[str] = set()
    for action in parser._actions:
        if isinstance(action, (argparse._HelpAction, argparse._SubParsersAction)):
            continue
        found |= set(action.option_strings) if action.option_strings else {f"<{action.dest}>"}
    return found


def implemented_flags(parser: argparse.ArgumentParser) -> dict[str, set[str]]:
    """명령마다 받는 인자. 최상위 파서는 빈 이름 `""` 의 몫이다 — `sillok --x migrate` 도 표면이다."""
    subparsers = [a for a in parser._actions if isinstance(a, argparse._SubParsersAction)]
    assert len(subparsers) == 1, "하위 명령 묶음이 하나가 아니다"
    found = {name: _arguments(sub) for name, sub in subparsers[0].choices.items()}
    found[""] = _arguments(parser)
    return found


SAMPLE_D19 = """\
### D19 CLI 계약

```text
sillok serve [--host HOST] [--port PORT]
    기본값은 SILLOK_HOST / SILLOK_PORT

sillok ingest --project PROJECT [--workspace PATH]
    --project    필수 (D5). 기본값 없음
    --migrations-dir    설명 줄의 플래그는 세지 않는다

sillok mcp

sillok --about
```

```text
sillok later --not-this-block
```

### D20 다음 절
sillok outside --not-this-section
"""


def test_documented_flags_reads_only_command_lines_of_the_first_block():
    assert documented_flags(d19_block(SAMPLE_D19)) == {
        "serve": {"--host", "--port"},
        # 순서가 뒤인 것은 t_ 그물(D55) 때문이다 — --project 바로 뒤의 문자열은 argv 의 값으로 읽힌다.
        "ingest": {"--workspace", "--project"},
        "mcp": set(),
        "": {"--about"},
    }


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("### D18 실행 환경\n", "D19 절이 없다"),
        ("### D19 CLI 계약\n\n산문뿐이다\n\n### D20\n```text\nsillok x\n```\n", "CLI 블록이 없다"),
        ("### D19 CLI 계약\n```text\n  sillok serve\n```\n", "명령 줄이 없다"),
        ("### D19 CLI 계약\n```text\nsillok serve\nsillok serve --port P\n```\n", "줄이 둘이다"),
    ],
)
def test_the_d19_reader_stops_instead_of_reading_nothing(text, message):
    with pytest.raises(ValueError, match=message):
        documented_flags(d19_block(text))


def test_implemented_flags_reads_the_parser():
    parser = argparse.ArgumentParser(prog="p")
    parser.add_argument("--verbose")
    sub = parser.add_subparsers(dest="command")
    one = sub.add_parser("one")
    one.add_argument("--alpha")
    one.add_argument("-b", "--beta")
    one.add_argument("directory")
    sub.add_parser("two")
    assert implemented_flags(parser) == {
        "one": {"--alpha", "-b", "--beta", "<directory>"},
        "two": set(),
        "": {"--verbose"},
    }


@needs_repo_docs
def test_each_command_takes_exactly_the_flags_d19_lists():
    """명령도 인자도 D19 의 블록이 정본이다. 편의 플래그를 발명하지 않는다 (cli.py 의 주석이 그렇게 말한다).

    최상위의 플래그는 블록의 `sillok --…` 줄이다 (D104 ④). 줄이 없으면 기대는 빈 집합이다.
    """
    documented = {"": set(), **documented_flags(d19_block(ADR.read_text(encoding="utf-8")))}
    parser = cli._build_parser()
    assert implemented_flags(parser) == documented
    # 약어를 받으면 `--proj` 도 표면이다 — 하위 파서는 이 값을 물려받지 않으므로 하나하나 본다 (리뷰 실측).
    subparsers = next(a for a in parser._actions if isinstance(a, argparse._SubParsersAction))
    assert {name: sub.allow_abbrev for name, sub in {"": parser, **subparsers.choices}.items()} == {
        name: False for name in ["", *subparsers.choices]
    }


# --- 봉투 예시의 문구 ↔ 코드 (F059) ----------------------------------------------

_JSON_FENCE = re.compile(r"^```json\n(.*?)^```", re.M | re.S)
_MESSAGE = re.compile(r'"message"\s*:\s*("(?:[^"\\]|\\.)*")')


def example_messages(text: str) -> list[str]:
    """`json` 펜스 안의 `"message": "…"` 값. 산문 속 실측 기록은 보지 않는다 — 예시가 아니다."""
    return [json.loads(raw) for block in _JSON_FENCE.findall(text) for raw in _MESSAGE.findall(block)]


def _pieces(node: ast.expr) -> list[ast.expr]:
    """`a + b + c` 를 `[a, b, c]` 로 편다. f-문자열은 제 조각으로 편다. 나머지는 한 조각이다."""
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return _pieces(node.left) + _pieces(node.right)
    if isinstance(node, ast.JoinedStr):
        return list(node.values)
    return [node]


def code_messages(sources: list[str]) -> tuple[set[str], list[re.Pattern[str]]]:
    """코드가 문구로 쓸 수 있는 글자: 문자열 상수, 그리고 조립한 문구의 꼴.

    조립은 f-문자열과 `+` 다 (`"missing required field: " + ", ".join(...)`). 상수 조각은 글자 그대로,
    나머지 조각은 `.+` 다. **꼴은 글자 조각으로 시작해야 센다** — `f"{a}{b}"` 는 `.+.+` 가 되어
    무엇이든 맞으므로 이 검사를 공허하게 만든다(처음 판에서 실제로 그랬다).

    **이 검사가 막는 것은 코드에 없는 글자를 예시로 드는 것까지다.** 채우는 자리의 값은 보지 않는다 —
    `missing required field: banana` 도 꼴에 맞는다(리뷰 실측). 상수 풀은 src 의 모든 문자열이라
    그 글자가 실제로 봉투에 실리는지도 보지 않는다. 그 둘은 응답을 재는 검사의 몫이다.
    """
    constants: set[str] = set()
    patterns: list[re.Pattern[str]] = []
    for source in sources:
        for node in ast.walk(ast.parse(source)):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                constants.add(node.value)
                continue
            if not isinstance(node, (ast.JoinedStr, ast.BinOp)):
                continue
            pieces = _pieces(node)
            if len(pieces) < 2:
                continue
            literal = [isinstance(p, ast.Constant) and isinstance(p.value, str) for p in pieces]
            if not literal[0] or not pieces[0].value:
                continue
            parts = [re.escape(p.value) if lit else ".+" for p, lit in zip(pieces, literal)]
            patterns.append(re.compile("".join(parts) + r"\Z", re.S))
    return constants, patterns


def stray_messages(examples: list[str], sources: list[str]) -> list[str]:
    constants, patterns = code_messages(sources)
    return [m for m in examples if m not in constants and not any(p.match(m) for p in patterns)]


def test_the_example_reader_and_matcher():
    doc = (
        'prose "message": "산문은 보지 않는다"\n'
        "```json\n"
        '{ "ok": false, "error": { "code": "VALIDATION", "message": "project required" } }\n'
        '{ "ok": false, "error": { "code": "VALIDATION", "message":"payload longer than 2000" } }\n'
        '{ "ok": false, "error": { "code": "VALIDATION", "message": "result required" } }\n'
        "```\n"
    )
    examples = example_messages(doc)
    assert examples == ["project required", "payload longer than 2000", "result required"]
    code = 'A = "project required"\ndef f(n):\n    return f"payload longer than {n}"\n'
    assert stray_messages(examples, [code]) == ["result required"]
    # 꼴은 통째로 맞아야 한다 — 앞머리만 같으면 남는다.
    assert stray_messages(["payload longer than"], [code]) == ["payload longer than"]
    # `+` 로 이어 붙인 문구도 꼴이 된다.
    joined = 'def g(m):\n    raise E("missing required field: " + ", ".join(m))\n'
    assert stray_messages(["missing required field: kind, result"], [joined]) == []
    # 글자 조각으로 시작하지 않는 꼴은 세지 않는다 — `.+.+` 는 무엇이든 맞는다.
    vacuous = 'def h(a, b):\n    return f"{a}{b}" + a\n'
    assert stray_messages(["result required"], [vacuous]) == ["result required"]


def _documents() -> list[Path]:
    return sorted({*REPO.glob("*.md"), *REPO.glob("docs/**/*.md"), *REPO.glob("adr/**/*.md")})


@needs_repo_docs
def test_envelope_examples_quote_what_the_code_says():
    """예시가 코드에 없는 문구를 들면 모델과 사람이 그 글자를 기다린다 (감사 F059: `result required`)."""
    examples = [m for path in _documents() for m in example_messages(path.read_text(encoding="utf-8"))]
    assert examples, "봉투 예시를 하나도 못 찾았다 — 펜스나 키 모양이 바뀌었으면 이 검사가 공허하다"
    sources = [path.read_text(encoding="utf-8") for path in sorted(SRC.glob("*.py"))]
    assert stray_messages(examples, sources) == []


# --- 환경변수 이름 ↔ ADR (F016) ------------------------------------------------
# 감사가 찾은 것은 `SILLOK_BASE` 였지만 부류는 "문서에 없는 환경변수" 다. 그래서 셋을 본다.
#   1. 운영 파일에 나오는 `SILLOK_*` 이름 — D16 이 앱 변수에 준 접두라, 새 이름이 D16 의 일부처럼 보인다.
#   2. 스크립트(`.mjs`)가 읽는 환경변수 — 접두와 무관하게. `SMOKE_BASE` 로 이름만 바꾸면 1 은 못 본다(리뷰 실측).
#   3. `src/` 의 파이썬은 `config.py` 만 환경을 읽는다 — 다른 모듈의 `os.getenv` 는 D16 표를 비켜 간다(리뷰 실측).
#
# "문서에 있다" 는 ADR 의 **환경변수 표**(머리가 `| 이름 | 기본값 |`)의 첫 칸이거나, 표 행 안의 `이름=값` 꼴이다.
# 어디든 나오기만 하면 세던 처음 판은 산문의 이력 문장(`SILLOK_BASE 는 뺐다`), 버린 안의 표(D67 의
# `SILLOK_ALLOWED_HOSTS`), 에러 코드 표(`NOT_FOUND`)를 다 문서로 셌다 (리뷰 1·2차 실측).
# 남은 한계: 표 행의 `이름=값` 꼴은 어느 표든 센다 — `SILLOK_EVIDENCE_STRICT=1` 이 D74 결정 행에만 있어서다.

_NAME = re.compile(r"\bSILLOK_[A-Z0-9_]*[A-Z0-9]\b")
_ENV_NAME = re.compile(r"[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+")
_ENV_TABLE_HEAD = re.compile(r"\|\s*이름\s*\|\s*기본값\s*\|")


def documented_env_names(adr_text: str) -> set[str]:
    """ADR 이 환경변수로 적은 이름 — 환경변수 표의 첫 칸, 그리고 표 행 안의 `` `이름=값` ``."""
    names: set[str] = set()
    in_env_table = False
    for line in adr_text.splitlines():
        row = line.strip()
        if not row.startswith("|"):
            in_env_table = False
            continue
        if _ENV_TABLE_HEAD.match(row):
            in_env_table = True
            continue
        first = re.match(r"\|\s*`([^`]+)`\s*\|", row)
        if in_env_table and first and _ENV_NAME.fullmatch(first.group(1)):
            names.add(first.group(1))
        names |= {n for n in re.findall(r"`([A-Z][A-Z0-9_]*)=", row) if _ENV_NAME.fullmatch(n)}
    return names


def script_env_reads(text: str) -> set[str]:
    """`.mjs` 가 읽는 환경변수 이름. **`process` 가 나오는 모든 자리**를 본다.

    아는 꼴: `process.<env 아닌 속성>`(환경이 아니다) · `process.env.NAME` · `process.env['NAME']` ·
    `process.env[상수]`(같은 파일의 `const 상수 = 'NAME'`) · `...process.env`(자식에게 통째로 넘김 — 뒤에 `.`·`[` 가
    오면 펼침이 아니라 읽기다). 그 밖은 멈춘다 — `process['env']`·`process?.env`·`process .env`·
    `const { env } = process`·`import('node:process')`·`globalThis['process']`·구조 분해는 이름을 감춘다(리뷰 2차 실측).
    산문 주석의 `process` 도 멈춘다 — 지금 스크립트에는 하나도 없고, 생기면 그 자리에서 고쳐 쓴다.
    """
    constants = dict(re.findall(r"\bconst\s+([A-Za-z_$][\w$]*)\s*=\s*['\"]([A-Z][A-Z0-9_]*)['\"]", text))
    names: set[str] = set()
    for match in re.finditer(r"(?<![\w$])process\b", text):
        after = text[match.end() :]
        if not after.startswith(".env"):
            if re.match(r"\.(?!env\b)[A-Za-z_$][\w$]*", after):
                continue  # process.exit·argv·platform … — 환경이 아니다
            raise ValueError(f"process 를 모르는 꼴로 쓴다: {text[match.start() : match.end() + 20]!r}")
        if re.match(r"\.env[\w$]", after):
            raise ValueError(f"process 를 모르는 꼴로 쓴다: {text[match.start() : match.end() + 20]!r}")
        rest = after[len(".env") :]
        if found := re.match(r"\.([A-Za-z_$][\w$]*)", rest):
            names.add(found.group(1))
        elif found := re.match(r"\[\s*['\"]([^'\"]+)['\"]\s*\]", rest):
            names.add(found.group(1))
        elif (found := re.match(r"\[\s*([A-Za-z_$][\w$]*)\s*\]", rest)) and found.group(1) in constants:
            names.add(constants[found.group(1)])
        elif text[max(0, match.start() - 3) : match.start()] == "..." and not re.match(r"\s*[.\[?]", rest):
            continue  # 펼침 — 이름을 읽지 않는다
        else:
            raise ValueError(f"process.env 를 모르는 꼴로 읽는다: {text[match.start() : match.end() + 30]!r}")
    return names


_PY_ENV = {"environ", "environb", "getenv", "getenvb"}


def python_env_uses(source: str) -> list[int]:
    """파이썬 소스가 환경을 읽는 자리(줄 번호). 주석·문자열은 보지 않는다 — 구문 나무로 센다."""
    lines: list[int] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Attribute) and node.attr in _PY_ENV:
            lines.append(node.lineno)
        elif isinstance(node, ast.Name) and node.id in _PY_ENV:
            lines.append(node.lineno)
        elif isinstance(node, ast.ImportFrom) and any(a.name in _PY_ENV for a in node.names):
            lines.append(node.lineno)
    return sorted(set(lines))


def operational_files(tracked: list[str]) -> list[str]:
    """돌아가는 코드와 설정만. 문서(`*.md`·`docs/`·`adr/`)는 이름을 **적는** 쪽이고,
    `tests/` 와 `*.test.mjs` 는 일부러 가짜 이름을 주입한다(`SILLOK_RENAMED_STRICT`)."""
    return [
        p
        for p in tracked
        if not p.endswith(".md")
        and not p.startswith(("docs/", "adr/", "tests/"))
        and not p.endswith(".test.mjs")
    ]


def test_operational_files_leave_out_docs_and_tests():
    tracked = [
        "README.md", "docs/a.md", "adr/b.md", "tests/test_x.py", "scripts/evidence.test.mjs",
        "scripts/smoke.mjs", "src/sillok/config.py", "docker-compose.yml", ".env.example",
    ]
    assert operational_files(tracked) == [
        "scripts/smoke.mjs", "src/sillok/config.py", "docker-compose.yml", ".env.example",
    ]
    assert _NAME.findall("SILLOK_EVIDENCE_' + 'STRICT · SILLOK_BASE || x") == ["SILLOK_BASE"]


SAMPLE_ADR = """\
| 이름 | 기본값 | 역할 |
|---|---|---|
| `SILLOK_PORT` | `8080` | bind 포트. `OTHER_NAME` 은 칸 안이라 세지 않는다 |

| 코드 | HTTP |
|---|---|
| `NOT_FOUND` | 404 |

| A | B | 버린 이유 |
|---|---|---|
| 새 변수 `SILLOK_ALLOWED_HOSTS` | 토큰 | 늘 켜진 목록 |
| D74 | A | CI 는 `SILLOK_EVIDENCE_STRICT=1` 을 준다 |

산문의 `SILLOK_BASE` 는 뺐다. `PROSE_NAME=1` 도 표 밖이다.
"""


def test_documented_env_names_are_the_env_table_and_assignments_in_rows():
    assert documented_env_names(SAMPLE_ADR) == {"SILLOK_PORT", "SILLOK_EVIDENCE_STRICT"}


def test_script_env_reads_knows_its_shapes():
    text = (
        "const STRICT = 'SILLOK_EVIDENCE_STRICT'\n"
        "const a = process.env.SILLOK_BEARER_TOKEN\n"
        "const b = process.env['SMOKE_BASE']\n"
        "const c = process.env[STRICT] === '1'\n"
        "spawn(x, { env: { ...process.env, LC_ALL: 'C' } })\n"
        "const d = [...process.env.SPREAD_READ]\n"
        "if (process.platform === 'win32') process.exit(1)\n"
    )
    assert script_env_reads(text) == {"SILLOK_BEARER_TOKEN", "SMOKE_BASE", "SILLOK_EVIDENCE_STRICT", "SPREAD_READ"}


@pytest.mark.parametrize(
    "text",
    [
        "const e = process['env'].X",
        "import { env } from 'process'",
        "import process from 'node:process'",
        "const p = require('process')",
        "const { SMOKE_BASE } = process.env",
        "const name = pick()\nconst v = process.env[name]",
        "const { env } = process",
        "const { env: e } = process",
        "const v = process?.env?.X",
        "const m = await import('node:process')",
        "const v = globalThis['process'].env.X",
        "const v = process .env.X",
        "const v = process.environment",
        "const v = [...process.env?.X]",  # 펼침 뒤의 `?.` 는 펼침이 아니라 감춘 읽기다 (주입 S15 가 초록이었다)
    ],
)
def test_script_env_reads_stops_on_a_shape_it_cannot_name(text):
    with pytest.raises(ValueError, match="모르는 꼴"):
        script_env_reads(text)


def test_python_env_uses_reads_the_syntax_tree_not_the_text():
    source = (
        "import os\n"
        "# os.environ 은 주석이다\n"
        "x = 'os.getenv'\n"
        "a = os.environ.get('A')\n"
        "b = os.getenv('B')\n"
        "from os import environ\n"
    )
    assert python_env_uses(source) == [4, 5, 6]


def _operational_texts() -> dict[str, str]:
    # 아직 커밋하지 않은 새 파일도 본다 — `ls-files` 만 쓰면 손 증거가 새 스크립트를 건너뛴다(주입 R17b 가 그렇게 초록이었다).
    listed = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=REPO, capture_output=True, check=True,
    ).stdout.decode("utf-8").split("\0")
    texts: dict[str, str] = {}
    for rel in operational_files([p for p in listed if p]):
        path = REPO / rel
        if not path.is_file():
            continue
        try:
            texts[rel] = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue  # 바이너리다
    return texts


@needs_repo_docs
def test_every_environment_name_the_code_uses_is_documented_in_the_adr():
    texts = _operational_texts()
    documented = documented_env_names(ADR.read_text(encoding="utf-8"))
    assert "SILLOK_PORT" in documented, "D16 표도 못 읽었다 — 표 머리가 바뀌었으면 이 검사가 공허하다"

    sillok = {name: rel for rel, text in texts.items() for name in _NAME.findall(text)}
    assert "SILLOK_PORT" in sillok, "D16 의 이름도 못 찾았다 — 목록이 비었으면 이 검사가 공허하다"
    assert {n: r for n, r in sillok.items() if n not in documented} == {}, "ADR 에 없는 SILLOK_* 이름"

    reads = {name: rel for rel, text in texts.items() if rel.endswith(".mjs") for name in script_env_reads(text)}
    assert "SILLOK_BEARER_TOKEN" in reads, "스모크가 읽는 토큰도 못 찾았다 — 이 검사가 공허하다"
    assert {n: r for n, r in reads.items() if n not in documented} == {}, "ADR 에 없는 환경변수를 스크립트가 읽는다"


def test_only_config_reads_the_environment_in_src():
    """D16 표의 이름은 `config.load` 하나가 읽는다(tests/test_config.py 가 그 이름들을 잠근다). 다른 모듈이 환경을 읽으면
    그 이름은 표를 비켜 간다 — `search.py` 에 `os.getenv` 를 넣어도 초록이던 길이다 (2026-12-09 리뷰 실측)."""
    uses = {
        path.name: python_env_uses(path.read_text(encoding="utf-8"))
        for path in sorted(SRC.glob("*.py"))
    }
    assert uses.get("config.py"), "config.py 가 환경을 읽는 자리도 못 찾았다 — 이 검사가 공허하다"
    # git 자식에게 환경을 **통째로 넘기는** 줄과 git · Windows 의 이름 둘을 읽는 줄만 예외다 (D88 ⑥ · D99 ②③) — Sillok 의 손잡이가 아니다.
    # 줄의 글자까지 못 박는다 — 같은 파일에 `os.environ.get("SILLOK_…")` 를 더하면 여기서 붉다.
    git_lines = (SRC / "gitsource.py").read_text(encoding="utf-8").splitlines()
    assert [git_lines[n - 1].strip() for n in uses.get("gitsource.py", [])] == [
        "kept = {k: v for k, v in os.environ.items() if k not in _REPO_ENV}",
        'env=_env(os.environ.get("GIT_ALLOW_PROTOCOL", _FETCH_PROTOCOLS)),',
        r'[os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "taskkill.exe"), "/T", "/F", "/PID", str(proc.pid)],',
    ]
    others = {name: lines for name, lines in uses.items() if lines and name not in ("config.py", "gitsource.py")}
    assert others == {}


# --- 상태 응답 예시의 창 ↔ ZERO_HIT_WINDOW_DAYS (D83) -----------------------------

def _no_duplicate_keys(pairs: list) -> dict:
    keys = [k for k, _ in pairs]
    assert len(keys) == len(set(keys)), f"같은 키가 두 번 든 예시 — {keys}"
    return dict(pairs)


def _json_values(fence: str) -> list:
    """펜스 안의 JSON 값을 차례로 읽는다. 한 줄에 하나든 여러 줄에 걸친 하나든 같다. JSON 이 아니면 실패한다.

    같은 키가 한 객체에 두 번 들면 거절한다 — `json` 은 마지막 값만 남겨 앞의 틀린 값을 가린다.
    """
    decoder, values, i = json.JSONDecoder(object_pairs_hook=_no_duplicate_keys), [], 0
    while True:
        while i < len(fence) and fence[i].isspace():
            i += 1
        if i == len(fence):
            return values
        value, i = decoder.raw_decode(fence, i)
        values.append(value)


def _objects_with(value, key: str) -> list[dict]:
    """값 안에서 `key` 를 가진 객체를 모두 찾는다 — 봉투(`data`) 안에 든 것까지."""
    found = []
    if isinstance(value, dict):
        if key in value:
            found.append(value)
        for inner in value.values():
            found.extend(_objects_with(inner, key))
    elif isinstance(value, list):
        for inner in value:
            found.extend(_objects_with(inner, key))
    return found


STATUS_EXAMPLES = ("README.md", "README.ko.md", "docs/service-and-mcp.md")


@needs_repo_docs
@pytest.mark.parametrize("name", STATUS_EXAMPLES)
def test_status_examples_carry_the_window_the_code_returns(name):
    """응답 예시는 수를 베낀 사본이다 — 상수가 바뀌면 예시가 거짓이 된다 (D83).

    `zero_hit_queries` 를 싣는 JSON 예시마다 `zero_hit_window_days` 가 있고, 그 값이 상수와 같아야 한다.
    예시가 하나도 없으면 실패한다 — 예시를 지우거나 키를 바꾸면 이 검사가 조용히 비는 길을 막는다.
    """
    from sillok import service

    text = (REPO / name).read_text(encoding="utf-8")
    # 예시는 ```json 펜스 안의 JSON 값이다. 펜스의 값을 하나씩 실제로 읽어 객체마다 짝을 본다 — 개수로 맞추면
    # 한 예시의 창이 다른 예시의 빈자리를 가리고, 줄로 자르면 여러 줄 객체를 잘못 읽는다(리뷰 지적).
    fences = [f for f in _JSON_FENCE.findall(text) if '"zero_hit_queries"' in f]
    statuses = [obj for fence in fences for value in _json_values(fence) for obj in _objects_with(value, "zero_hit_queries")]
    assert statuses, f"{name} 에 상태 응답 예시가 없다"
    for obj in statuses:
        assert obj.get("zero_hit_window_days") == service.ZERO_HIT_WINDOW_DAYS, f"{name}: 창이 틀리거나 빠진 예시 {obj}"
        assert obj.get("software") == service.software(), f"{name}: 판이 틀리거나 빠진 예시 {obj} (D104)"
    # 위 펜스 밖(```JSON·~~~·인라인 코드)으로 옮긴 예시는 짝 맞추기를 비켜 간다 — 파일 전체의 수와 맞춰 그 길을 닫는다
    everywhere = len(re.findall(r'"zero_hit_queries"\s*:', text))
    assert len(statuses) == everywhere, f"{name}: 응답 예시 {everywhere} 곳 중 ```json 펜스 안에서 읽은 것 {len(statuses)}"


# --- 싣지 못한 문서의 사유 코드 (D98 ③) -------------------------------------------


@needs_repo_docs
def test_the_documented_failure_reasons_are_the_code_sets():
    """모델과 운영자는 코드의 뜻을 문서의 표에서 읽는다 — 한쪽에만 있는 사유는 뜻이 없다."""
    from sillok import service

    text = (REPO / "docs" / "service-and-mcp.md").read_text(encoding="utf-8")
    table = text.split("| `failed[].reason` |", 1)[1].split("\n\n", 1)[0]
    cells = [line.split("|")[1] for line in table.splitlines()[2:]]
    assert {code for cell in cells for code in re.findall(r"`([a-z0-9-]+)`", cell)} == service.FILE_FAILURES
    run_reasons = text.split("run 자체의 실패는 `path` 가 `null` 이고 사유가", 1)[1].split(") 중 하나다", 1)[0]
    assert set(re.findall(r"`([a-z0-9-]+)`", run_reasons)) == service.RUN_FAILURES
    assert "`failures` 는 앞의 열둘까지" in text and service.FAILURES_KEPT == 12


@needs_repo_docs
def test_the_label_purge_in_the_guide_is_the_one_the_db_test_runs():
    """D105 ④. 지우는 SQL 이 문서에서만 바뀌면 이웃 라벨이나 사건을 지우는 문장을 아무도 돌려 보지 않는다."""
    from dbcheck import LABEL_PURGE, LABEL_SIZES

    text = (REPO / "docs/operations.md").read_text(encoding="utf-8")
    section = text.split("## 라벨 하나의 색인을 지울 때", 1)[1].split("\n## ", 1)[0]
    assert re.findall(r"```sql\n(.*?)```", section, re.S) == [LABEL_SIZES, LABEL_PURGE]


@needs_repo_docs
def test_the_label_case_move_in_the_guide_is_the_one_the_db_test_runs():
    """D108. 첫 판의 SQL 은 대문자 라벨을 한꺼번에 옮겼다 — 문서만 고쳐도 여기서 멈춘다 (PR #182 리뷰)."""
    from dbcheck import LABEL_CASE_FIND, LABEL_CASE_MOVE, LABEL_CASE_OWNERS, LABEL_CASE_WIDE

    text = (REPO / "docs/operations.md").read_text(encoding="utf-8")
    section = text.split("## 대문자 라벨의 행을 옮길 때\n", 1)[1].split("\n## ", 1)[0]
    assert re.findall(r"```sql\n(.*?)```", section, re.S) == [
        LABEL_CASE_FIND, LABEL_CASE_OWNERS, LABEL_CASE_MOVE, LABEL_CASE_WIDE]


@needs_repo_docs
def test_every_document_of_this_repository_still_has_front_matter():
    """D106 ③. 게이트의 판정은 더 넓다 — 게이트가 통과시킨 문서를 ingest 가 본문으로 읽으면 메타가 말없이 기본값이 된다."""
    from sillok import ingest

    seen = 0
    for path in [*(REPO / "docs").rglob("*.md"), *(REPO / "adr").rglob("*.md")]:
        meta, _ = ingest.split_front_matter(path.read_text(encoding="utf-8"))
        assert {"title", "doc_type", "status", "module"} <= set(meta), path
        seen += 1
    assert seen > 5
