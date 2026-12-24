"""저장소 규약이 코드에서 지켜지는가. DB 가 필요 없다.

산문으로만 둔 규약은 다음 사람이 모르고 어긴다. 여기 있는 것은 **문서가 약속한 것**이고,
어기면 조용히 사고가 나는 부류다.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from sillok import service

TESTS = Path(__file__).resolve().parent

# D55. 검사는 제품과 같은 DB·같은 볼륨을 쓴다. 격리는 이름으로 한다.
TEST_PROJECT_PREFIX = "t_"

# `project` 값이 나타나는 모양. 하나만 보면 나머지로 새는 길이 남는다 —
# 처음에는 `PROJECT` 상수만 봤고, `_wipe(db, "t_step4")` 는 그 그물 밖이었다 (Grok 적대 리뷰).
# 질의 문자열(`?project=…`)·키워드 인자와 SQL 비교(`project="…"`, `project = '…'`)·CLI 인자(`"--project", "…"`)는
# 2026-12-08 에 더했다 — HTTP·CLI 얼굴로 때리는 검사가 `sillok` 을 그물 밖에서 쓰고 있었다 (감사 F115·리뷰).
# 상수는 들여쓰기·타입 주석이 붙어도 보고, 키워드 인자는 타입 주석 붙은 기본값(`project: str = "…"`)도 본다.
# 따옴표 앞의 `r`·`f` 접두사는 어느 모양에서나 받는다. f-string 은 `{` 가 없을 때만 값이다 — 계산한 값은 이 그물이 볼 수 없다.
# **이 목록이 정본이다.** ADR D55 와 런북은 수를 세지 않고 여기를 가리킨다. 무엇이 새는지는 ADR D55 `닫지 않는 것`.
# 쌍(`("project", "x")`)은 보지 않는다 — 필드 이름 목록(`["project", "kind", …]`)과 글자가 같아 거짓 양성이 났다(실측).
# 모양마다 무는 꼴은 아래 `CAUGHT`·`NOT_CAUGHT` 가 잠근다.
_Q = r'[rRfF]?["\']'  # 따옴표 여는 자리 — 접두사 하나까지
PROJECT_SHAPES = (
    re.compile(r'^[ \t]*PROJECT\s*(?::[^=\n]*)?=\s*' + _Q + r'([^"\'{]+)["\']', re.M),
    re.compile(r'["\']project["\']\s*:\s*' + _Q + r'([^"\'{]+)["\']'),
    re.compile(r'_wipe\([^,)]+,\s*' + _Q + r'([^"\'{]+)["\']'),
    re.compile(r"VALUES\s*\(\s*'([^']+)'", re.I),
    re.compile(r'[?&]project=([^&"\'\s#{}]+)'),
    re.compile(r'\bproject\s*(?::[^=\n,)]*)?=\s*' + _Q + r'([^"\'{]+)["\']'),
    re.compile(r'["\']--project["\']\s*,\s*' + _Q + r'([^"\'{]+)["\']'),
    re.compile(r'--project=([^"\'\s{]+)'),
)

# 실제 검사 파일에 아직 없는 꼴만 지키는 모양 — 아래 `test_every_shape_finds_something` 이 실제 파일에서 찾지 않는다.
# argv 한 토큰 `--project=x` 는 argparse 가 받는 꼴이라(재검토) 먼저 막아 둔다.
GUARD_ONLY = frozenset({PROJECT_SHAPES[-1]})

# 모양마다 그것이 무는 꼴. 실제 검사 파일에 그 꼴이 없으면 넓힌 정규식을 되돌려도 그물 검사는 초록이었다
# (재검토 실측) — 그래서 합성 문자열로 따로 잠근다. 값은 늘 `x` 다.
CAUGHT = (
    'PROJECT = "x"',
    '    PROJECT = "x"',
    'PROJECT: str = "x"',
    'PROJECT = f"x"',
    '{"project": "x"}',
    '{"project": f"x"}',
    '_wipe(db, "x")',
    "VALUES ('x', %s)",
    '"/v1/status?project=x"',
    'f(project="x")',
    'f(project=f"x")',
    'f(project=r"x")',
    'def f(db, project: str = "x"):',
    '["ingest", "--project", "x"]',
    '["ingest", "--project=x"]',
)
# 걸리면 안 되는 꼴 — 이름 목록, 값 없는 기본값, 계산한 값(그물 밖, D55).
NOT_CAUGHT = (
    '["project", "kind", "title"]',
    'def f(project: str | None = None):',
    '{"project": f"{P}"}',
)


def _net() -> list[Path]:
    """그물이 보는 검사 파일 — **전부다.**

    예전에는 `dbcheck` 를 임포트하는 파일만 봤다. "DB 에 닿으려면 그 임포트가 있어야 한다" 는 전제였는데
    거짓이었다 (감사 F115) — HTTP 얼굴을 때리는 검사의 기본 DSN 은 `127.0.0.1:5432` 이고, 5432 를 게시한
    호스트(`compose.override.example.yml`)에서는 그것이 진짜 DB 다. 어느 파일이 닿는지 가리는 대신
    **모든 검사의 project 를 `t_` 로 둔다** — D55 의 문장 그대로이고, 범위를 정하는 전제가 남지 않는다.
    """
    return [
        p
        for p in sorted(TESTS.glob("test_*.py"))
        # 자기 자신은 뺀다. 넣으면 이 파일의 **주석 속 예시**가 아래 대조군을 살려 두어,
        # 진짜 호출부가 사라져도 "그 모양이 걸린다" 가 참이 된다 (Grok 재검토).
        if p != Path(__file__).resolve()
    ]


def test_db_tests_only_touch_their_own_project():
    """검사의 `project` 는 전부 `t_` 로 시작한다 (D55).

    같은 볼륨을 쓰므로 이 접두사가 유일한 격리다. 산문으로만 두면 다음 검사가
    `sillok` 을 쓰고, 그 순간 검사가 제품 데이터를 지운다.
    """
    offenders = []
    for path in _net():
        body = path.read_text(encoding="utf-8")
        for shape in PROJECT_SHAPES:
            for m in shape.finditer(body):
                value = m.group(1)
                # D25 가 거절하는 값은 DB 에 닿을 수 없다 — 거절을 확인하는 검사의 재료다.
                # 받는 값은 **정규화된 뒤의 것**이 DB 에 간다 — `" t_x "` 는 `t_x` 다. 날 글자로 보면
                # 정규화를 시험하는 검사의 앞뒤 공백이 접두사를 가린다.
                # 규칙을 여기 베끼지 않고 **그 판정을 그대로 부른다.**
                try:
                    stored = service.normalize_project(value)
                except service.ValidationFailed:
                    continue
                if stored.startswith(TEST_PROJECT_PREFIX):
                    continue
                offenders.append(f"{path.name}: {value!r}")
    assert not offenders, (
        "검사가 t_ 밖의 project 를 쓴다 — 같은 볼륨이라 제품 데이터를 건드린다 (D55): "
        + ", ".join(sorted(set(offenders)))
    )


def test_the_net_actually_covers_the_db_tests():
    """대조군 하나. 범위가 비면 위 검사는 언제나 통과한다. **DB 검사 파일이 전부 그물 안에 있어야 한다.**"""
    files = set(_net())
    db_files = {p for p in TESTS.glob("test_*.py") if "dbcheck" in p.read_text(encoding="utf-8")}
    db_files.discard(Path(__file__).resolve())
    assert len(db_files) >= 5, f"DB 검사 파일을 {len(db_files)}개만 찾았다 — 범위가 낡았다"
    assert db_files <= files, sorted(p.name for p in db_files - files)


@pytest.mark.parametrize("line", CAUGHT)
def test_each_form_is_caught(line):
    found = {m for shape in PROJECT_SHAPES for m in shape.findall(line)}
    assert "x" in found, f"이 꼴이 그물에 걸리지 않는다: {line!r}"


@pytest.mark.parametrize("line", NOT_CAUGHT)
def test_these_forms_are_not_project_values(line):
    found = [m for shape in PROJECT_SHAPES for m in shape.findall(line)]
    assert not found, f"project 값이 아닌 꼴을 문다: {line!r} -> {found}"


def test_every_shape_finds_something():
    """대조군 둘. **모양 하나가 아무것도 못 찾으면 그 갈래는 죽은 그물이다.**

    정규식이 낡아도 검사는 초록이므로, 각 모양이 실제로 걸리는지 따로 본다.
    """
    bodies = [p.read_text(encoding="utf-8") for p in _net()]
    for shape in PROJECT_SHAPES:
        if shape in GUARD_ONLY:
            continue
        hits = sum(len(shape.findall(b)) for b in bodies)
        assert hits > 0, f"이 모양이 하나도 걸리지 않는다 — 그물이 낡았다: {shape.pattern}"


def test_every_shape_catches_a_form():
    """모양마다 `CAUGHT` 에서 무는 꼴이 하나는 있다. `GUARD_ONLY` 처럼 실제 파일에 없는 모양도 죽지 않았음을 본다."""
    for shape in PROJECT_SHAPES:
        assert any("x" in shape.findall(line) for line in CAUGHT), f"이 모양이 무는 꼴이 CAUGHT 에 없다: {shape.pattern}"


# --- 복원 절차의 가드가 실제로 무는가 (D54) ---------------------------------

REPO = TESTS.parent
OPERATIONS = REPO / "docs" / "operations.md"

# `test` 이미지에는 `docs/` 가 없다 — compose 가 `./src` 와 `./tests` 만 마운트하고
# Dockerfile 도 문서를 굽지 않는다 (D22 가 그렇게 정했다). 그래서 이 파일을 읽는 검사는
# 컨테이너에서 skip 되고 **호스트 `uv run pytest -q` 에서 돈다.** 증거(`scripts/evidence.mjs`)가 둘 다 돌리므로
# 이 부류가 어디에서도 안 도는 일은 없다.
needs_repo_docs = pytest.mark.skipif(
    not OPERATIONS.exists(),
    reason=f"{OPERATIONS} 가 없다 — test 이미지에는 docs/ 가 없다 (D22). 호스트에서 돈다.",
)


def _bash_blocks(markdown: str) -> list[str]:
    """```bash 펜스 안쪽만 돌려준다. 산문의 예시 문장을 명령으로 오해하지 않으려고."""
    return re.findall(r"```bash\r?\n(.*?)```", markdown, re.S)


# 행이 하나라도 있는 덤프인가. `COPY` 의 행은 `id` 로 시작하는 한 줄이다. `test -s` 는 머리만 있는 빈 원장의 덤프를 통과시켰다.
_GUARD = "grep -q '^[0-9]' "
_WHOLE = "grep -q '^-- PostgreSQL database dump complete' "  # 잘린 덤프에는 이 줄이 없다 (2026-12-23 리뷰 실측)


# 원장을 뜨고 붓는 블록 넷(백업 · 복원, 저마다 Compose · 공유 DB)의 문장 전부다 (D54). **판정이 문장을 통째로 들고 있다** —
# 빠지면 안 되는 조각을 하나씩 적던 검사는 적지 않은 조각(`ON_ERROR_STOP` · `-f -` · `< "$DUMP"` · `stop api` · `verify-full`)이
# 빠져도 초록이었다 (2026-12-24 실측). 되돌릴 수 없는 명령이라 문서를 고치면 여기도 손으로 고친다. 까닭은 운영 문서의 그 절들이 갖는다.
_PLACE = 'DUMP="$HOME/sillok-backup/${COMPOSE_PROJECT_NAME:-$(basename "$PWD")}/kb_events.sql"'
_MAKE_PLACE = 'mkdir -p "$(dirname "$DUMP")"'
_KEEP = (
    f' > "$DUMP.new" && {_GUARD}"$DUMP.new" && {_WHOLE}"$DUMP.new"'
    ' && { test ! -e "$DUMP" || mv "$DUMP" "$DUMP.$(date +%Y%m%d-%H%M%S)"; } && mv "$DUMP.new" "$DUMP"'
    " && grep -cH '^[0-9]' \"$DUMP\"*"
)
_OWNER_DSN = (
    'export CA="$(cat src/sillok/certs/supabase-root-2021.crt)" PGSSLMODE=verify-full PGSSLROOTCERT=ca.crt OWNER',
    "printf '주인의 DSN: '; read -rs OWNER; echo",
)
_IN_DB = "docker compose exec -T db "
_IN_17 = "-e CA -e PGSSLMODE -e PGSSLROOTCERT -e OWNER postgres:17-alpine sh -c 'echo \"$CA\" > ca.crt && "
_LEDGER_BLOCKS = [
    [_PLACE, _MAKE_PLACE, f"{_IN_DB}pg_dump -U sillok -d sillok --data-only --table=kb_events{_KEEP}"],
    [
        "(", "COMPOSE_PROJECT_NAME=shared", _PLACE, _MAKE_PLACE, *_OWNER_DSN,
        f"docker run --rm {_IN_17}pg_dump \"$OWNER\" --data-only --table=public.kb_events'{_KEEP}",
        ")",
    ],
    [
        "PROJECT=sillok", _PLACE, "docker compose up -d --wait", "docker compose stop api",
        f'{_GUARD}"$DUMP" && {_WHOLE}"$DUMP"'
        f' && {_IN_DB}psql -U sillok -d sillok -v ON_ERROR_STOP=1 -c "TRUNCATE kb_events;"'
        f' && {_IN_DB}psql -U sillok -d sillok -v ON_ERROR_STOP=1 < "$DUMP"'
        f' && {_IN_DB}psql -U sillok -d sillok -c "SELECT count(*) FROM kb_events;"',
        "docker compose start api", 'docker compose exec -T api sillok ingest --project "$PROJECT"',
    ],
    [
        "(", "COMPOSE_PROJECT_NAME=shared", _PLACE, *_OWNER_DSN,
        f'{_GUARD}"$DUMP" && {_WHOLE}"$DUMP" && docker run --rm -i {_IN_17}'
        'psql "$OWNER" -v ON_ERROR_STOP=1 --single-transaction -c "TRUNCATE public.kb_events" -f - -c "SELECT count(*) FROM public.kb_events"\''
        ' < "$DUMP"',
        ")",
    ],
]


def _ledger_problems(markdown: str) -> list[str]:
    """덤프를 뜨거나 붓거나 원장을 비우는 블록이 정한 넷과 글자까지 같은가. 줄 이음 · 주석 · 빈칸의 수는 보지 않는다."""
    blocks = [[re.sub(r"[ \t]+", " ", code) for code in _statements(block)] for block in _bash_blocks(markdown)]
    found = [b for b in blocks if any(re.search(r"\bTRUNCATE\b|\bpg_dump\b|\bpsql\b.*\bDUMP\b", code, re.I) for code in b)]
    if found == _LEDGER_BLOCKS:
        return []
    pinned = {code for block in _LEDGER_BLOCKS for code in block}
    return [f"정한 문장이 아니다: {code}" for b in found for code in b if code not in pinned] or [f"정한 블록 넷이 아니다: {found}"]


@needs_repo_docs
@pytest.mark.parametrize(
    "old, new",
    [
        (_WHOLE + '"$DUMP" \\\n    && docker run', _WHOLE + '"$DUMP"\n  docker run'),
        (_WHOLE + '"$DUMP" \\\n    && docker run', _WHOLE + '"$DUMP" \\\n    || docker run'),
        (_WHOLE + '"$DUMP" \\\n  && docker compose', _WHOLE + '"$DUMP"; docker compose'),
        (_WHOLE + '"$DUMP" \\\n    && docker run', _WHOLE + '"$DUMP" \\\n    && true & docker run'),
        (_GUARD + '"$DUMP" \\\n  && grep', 'test -s "$DUMP" \\\n  && grep'),
        (_GUARD + '"$DUMP" \\\n    && grep', "grep -q '' \"$DUMP\" \\\n    && grep"),
        ("  && " + _WHOLE + '"$DUMP" \\\n  && docker compose', "  && docker compose"),
        ("    && " + _WHOLE + '"$DUMP" \\\n    && docker run', "    && docker run"),
        ('> ca.crt \\\n    && psql', '> ca.crt \\\n    ; psql'),
        (" --single-transaction", ""),
        ("docker run --rm -i -e", "docker run --rm -e"),
        ('  && docker compose exec -T db psql -U sillok -d sillok -v ON_ERROR_STOP=1 -c "TRUNCATE kb_events;" \\\n', ""),
        # 아래는 2026-12-24 까지 초록이었다.
        (' -v ON_ERROR_STOP=1 < "$DUMP"', ' < "$DUMP"'),  # 붓다 난 오류를 지나쳐 0 으로 끝난다
        (' -v ON_ERROR_STOP=1 -c "TRUNCATE', ' -c "TRUNCATE'),
        (" -f - -c", " -c"),  # 비우기만 커밋한다
        ("' < \"$DUMP\"", "'"),  # 같다 — 부을 것이 오지 않는다
        ('public.kb_events" -f', 'public.kb_query_logs" -f'),
        # `\\` 뒤에 빈칸이나 주석이 있으면 셸은 거기서 문장을 끝낸다 — 비우기만 돌고 붓기는 구문 오류다 (PR #183 리뷰 실측).
        ('kb_events;" \\\n', 'kb_events;" \\ \n'),
        ('kb_events;" \\\n', 'kb_events;" \\   # 비운다\n'),
        ('kb_events;" \\\n', 'kb_events;" \\\n  # 비운다\n'),
        ("--table=kb_events \\\n", "--table=kb_events \\  # 원장만\n"),
        ("--table=kb_events \\\n", "--table=kb_query_logs \\\n"),  # 원장이 아닌 것을 뜬다
        ("--table=public.kb_events'", "--table=public.kb_query_logs'"),
        ("docker compose stop api ", "docker compose start api "),
        ("docker compose stop api ", "docker compose down -v "),
        ("docker compose stop api ", "docker compose stop\u00a0api "),  # 셸은 낱말로 가르지 않는다
        ('1 < "$DUMP"', '1 <\u3000"$DUMP"'),
        ("docker compose stop api                       #", "docker compose stop api\\\n#"),  # 다음 줄의 `#` 이 `api` 에 붙는다
        ("PGSSLMODE=verify-full", "PGSSLMODE=disable"),
        ("read -rs OWNER", "read -r OWNER"),
    ],
)
def test_the_restore_check_bites(old, new):
    text = OPERATIONS.read_text(encoding="utf-8")
    assert old in text, f"대조군의 앵커가 사라졌다: {old!r}"
    assert _ledger_problems(text) == []
    assert _ledger_problems(text.replace(old, new, 1))


@needs_repo_docs
def test_restore_runbook_chains_its_guard_to_the_truncate():
    """`TRUNCATE` 는 **빈 덤프 가드에 이어져 있어야** 한다 (D54).

    가드를 따로 한 줄에 두면 그 종료 코드를 아무도 소비하지 않는다. 그러면 가드가
    있는 것처럼 보이는데 아무 일도 하지 않고, 0바이트 덤프에 `TRUNCATE` 가 그대로 돈다 —
    **`kb_events` 는 Git 에 원본이 없는 유일한 데이터다** (D54).

    2026-09-05 실측: 옛 블록을 0바이트 덤프에 대고 그대로 돌리니 `test -s` 가 `1` 을 냈는데도
    이벤트 셋이 0 이 됐다. **가드가 `1` 을 냈는데 아무도 그것을 보지 않았다** — 뒤의 둘
    (`TRUNCATE`·붓기)이 `0` 으로 끝나 전체가 성공처럼 보였다. 산문으로만 두면 다음 사람이 되돌린다.
    """
    assert _ledger_problems(OPERATIONS.read_text(encoding="utf-8")) == []


# `DUMP=` 을 여는 모든 모양 — `export`·`readonly`·한 줄의 둘째 문장까지. 값은 `_word` 가 읽는다.
_DUMP_ASSIGN = re.compile(r"(?:^|[\s;&|(])(?:(?:export|readonly|local|declare(?:\s+-\w+)*)\s+)?DUMP\+?=")
_DUMP_FILE = re.compile(r"\S*\.sql\b")
_REDIRECT = re.compile(r"(?<![0-9])[<>]{1,2}\s*(\S+)")  # `&>` 도 리다이렉트다. `2>&1` 은 아니다
# "$DUMP" 가 설 수 있는 자리 — 리다이렉트, 빈 덤프 가드, 디렉터리 만들기, 지우기. 그 밖에 넘기면 옮겨 쓰는 길이 된다.
_DUMP_ALLOWED = re.compile(r'(?:[<>]{1,2}\s*|\bgrep\s+-q\s+\'\^(?:\[0-9\]|-- PostgreSQL database dump complete)\'\s+|\brm\s+-f\s+)"\$DUMP"|"\$\(dirname "\$DUMP"\)"')
# 덤프 자리는 이 한 줄이다. **판정이 값을 들고 있다** — "저장소 밖" 을 경로 모양으로 짐작하면 `$HOME/src/Sillok/…` 처럼
# 저장소가 거기 있을 때만 안인 자리를 못 가른다(리뷰 실측). 저장소 디렉터리가 될 수 없는 이름 아래, 스택마다 한 자리다.
# 새 파일에 뜨고, 성공했고 행과 끝맺음 줄이 있을 때만 지난 것을 밀어내고 제자리로 옮기는 꼴 하나 (2026-12-23 리뷰 · 감사). 같은 자리라 `> "$DUMP"` 로 읽는다.
_SWAP_STEPS = (
    '> "$DUMP.new"',
    "&& grep -q '^[0-9]' \"$DUMP.new\"",
    f'&& {_WHOLE}"$DUMP.new"',
    '&& { test ! -e "$DUMP" || mv "$DUMP" "$DUMP.$(date +%Y%m%d-%H%M%S)"; }',
    '&& mv "$DUMP.new" "$DUMP"',
    "&& grep -cH '^[0-9]' \"$DUMP\"*",
)
_DUMP_SWAP = re.compile(r"\s+".join(r"\s+".join(map(re.escape, step.split())) for step in _SWAP_STEPS) + r"(?=\s*$)")
DUMP_PLACE = '"$HOME/sillok-backup/${COMPOSE_PROJECT_NAME:-$(basename "$PWD")}/kb_events.sql"'


def _word(text: str, start: int) -> int:
    """셸 낱말 하나의 끝. `$( … )`·`${ … }` 안의 따옴표는 바깥 낱말을 끝내지 않는다 — 덤프 자리가 그 모양이다."""
    depth, quote, i = 0, "", start
    while i < len(text):
        ch = text[i]
        if depth == 0 and quote and ch == quote:
            quote = ""
        elif depth == 0 and not quote and ch in "\"'":
            quote = ch
        elif text.startswith(("$(", "${"), i) and quote != "'":
            depth, i = depth + 1, i + 1
        elif depth and ch in ")}":
            depth -= 1
        elif depth == 0 and not quote and ch in " \t;&|":
            break
        i += 1
    return i


def _assignments(code: str) -> tuple[list[str], str]:
    """(DUMP 에 넣는 값들, 그것을 뺀 나머지)."""
    values, rest, last = [], [], 0
    for m in _DUMP_ASSIGN.finditer(code):
        end = _word(code, m.end())
        values.append(code[m.end() : end])
        rest.append(code[last : m.start()])
        last = end
    return values, " ".join(rest + [code[last:]])


def _outside_quotes(code: str) -> str:
    """`"$DUMP"` 는 표시로 남기고 나머지 따옴표 안은 지운다 — `-c "… '<name>'"` 의 `<` 는 리다이렉트가 아니다."""
    code = code.replace('"$DUMP"', "@DUMP@")
    return re.sub(r"\"[^\"]*\"|'[^']*'", "''", code)


def _statements(block: str) -> list[str]:
    """주석을 버리고 줄 이음(`\\`)을 합친 문장들 — 리다이렉트를 다음 줄로 넘겨도 한 문장으로 본다.
    셸처럼 읽는다 — `\\` 가 줄의 맨 끝일 때만 이음이고, 이은 줄은 빈칸 없이 붙으며, 낱말을 가르는 것은 스페이스와 탭뿐이다."""
    statements, buffer = [], ""
    for line in block.split("\n"):
        whole = buffer + line
        code = re.sub(r"(^|[ \t])#.*$", "", whole)
        if code == whole and line.endswith("\\"):
            buffer = whole[:-1]
            continue
        if code.strip(" \t"):
            statements.append(code.strip(" \t"))
        buffer = ""
    return statements


def _broken_chain(code: str) -> bool:
    """앞의 실패를 삼키는 이음(`||` · `;` · 홑 `&` · 홑 `|`)이 바깥이나 `sh -c '…'` 안에 있는가 — 그 뒤의 것이 실패해도 돈다."""
    inner = re.findall(r"\bsh\s+-c\s+'([^']*)'", code)
    return any(re.search(r"\||;|(?<![&>])&(?![&>])", _outside_quotes(part)) for part in (code, *inner))


def dump_problems(blocks: list[str]) -> list[str]:
    """덤프를 쓰고 읽는 자리가 **저장소 밖, 스택마다, 모든 절에서 같은 한 줄**인가 (D37, 2026-09-27).

    `api` 는 저장소 전체를 `/workspace` 로 읽고, 덤프에는 원장에서 이미 지운 행이 남을 수 있다.
    복원 절은 백업 절이 둔 자리를 같은 줄로 다시 정한다 — 둘이 갈라지면 가드가 `1` 을 내고 멈추거나, 남의 덤프를 붓는다.
    D66 의 복제 스택이 한 자리를 나눠 쓰면 한 스택의 백업이 다른 스택의 것을 덮는다.
    """
    problems: list[str] = []
    values: list[str] = []
    for block in blocks:
        for code in _statements(block):
            found, rest = _assignments(code)
            if re.search(r"\bpg_dump\b", rest):
                if not _DUMP_SWAP.search(rest) or _broken_chain(_DUMP_SWAP.split(rest)[0]):
                    problems.append(f"덤프를 새 파일에 뜨고 성공했을 때만 옮기는 꼴이 아니다: {code}")
            rest = _DUMP_SWAP.sub('> "$DUMP"', rest)
            values += found
            if _DUMP_FILE.search(rest):
                problems.append(f"덤프 파일 이름을 변수 밖에서 쓴다: {code}")
            touches = re.search(r"\$\{?DUMP\b|\bpg_dump\b|\bpsql\b|\bgrep\s+-q\b", rest)
            if re.search(r"\$\{?DUMP\b", _DUMP_ALLOWED.sub(" ", rest)):
                problems.append(f"덤프를 다른 명령에 넘긴다: {code}")
            rest = _outside_quotes(rest)
            if not touches:
                continue
            if re.search(r"(?<!\|)\|(?!\|)|\btee\b", rest):
                problems.append(f"덤프를 파이프로 나른다: {code}")
            if re.search(r"\b(?:cp|mv|rsync|scp)\b|\bpg_dump\b[^|;&]*\s(?:-f|--file)\b", rest):
                problems.append(f"덤프를 다른 자리로 옮기거나 쓴다: {code}")
            targets = _REDIRECT.findall(rest) + re.findall(r"\bgrep\s+-q\s+\S+\s+(\S+)", rest)
            problems += [
                f"`\"$DUMP\"` 밖을 읽거나 쓴다: {code}"
                for t in targets
                if t not in {"@DUMP@", "/dev/null"} and not t.startswith("&")
            ]
        problems += [f"`postgres:17-alpine` 이 아니다: {c}" for c in map(str.strip, _statements(block)) if "docker run" in c and "$DUMP" in c and " postgres:17-alpine " not in c]
        # 공유 DB 의 덤프는 제 자리가 있다 — 이름이 빠지면 Compose 스택의 덤프를 덮는다.
        codes = [c.strip() for c in _statements(block)]
        place = next((k for k, c in enumerate(codes) if _DUMP_ASSIGN.search(c)), 0)
        if any("docker run" in c and "$DUMP" in c for c in codes) and "COMPOSE_PROJECT_NAME=shared" not in codes[:place]:
            problems.append(f"공유 DB 의 덤프가 `shared` 자리가 아니다: {block}")
        # 블록마다 제 줄로 정한다 — 앞 절이 남긴 셸 변수에 기대면 다른 셸에서 빈 이름이 된다.
        if re.search(r"\$\{?DUMP\b", block) and not _DUMP_ASSIGN.search(block):
            problems.append(f"`DUMP=` 없이 덤프 자리를 쓴다: {block}")
    if len(values) < 5:
        problems.append(f"백업·복원(Compose · 공유 DB)과 새 머신 절이 모두 `DUMP=` 로 자리를 정하지 않는다: {values}")
    problems += [f"덤프 자리가 정한 한 줄이 아니다: {v}" for v in sorted(set(values)) if v != DUMP_PLACE]
    return problems


def _operations_bash() -> list[str]:
    return _bash_blocks(OPERATIONS.read_text(encoding="utf-8"))


@needs_repo_docs
def test_the_event_dump_lives_outside_the_repository():
    assert dump_problems(_operations_bash()) == []
    # 복제 스택은 이름과 파일 목록을 함께 내보낸다 — 이름만이면 복원 절의 `up` 이 커밋된 설정으로
    # 그 스택을 다시 만들어 8080 이 겹쳤다(리뷰 실측). 산문의 안내라 있는지만 본다.
    text = OPERATIONS.read_text(encoding="utf-8")
    backup = text[text.index("## 이벤트 백업") : text.index("## 복원")]
    assert "`COMPOSE_PROJECT_NAME`" in backup and "`COMPOSE_FILE`" in backup


_BASENAME = '$(basename "$PWD")'
_DUMP_LINE = "DUMP=" + DUMP_PLACE
_SWAP = " \\\n  ".join(_SWAP_STEPS)  # Compose 절의 글자 그대로다


@needs_repo_docs
@pytest.mark.parametrize(
    "old, new, count",
    [
        (_SWAP, "> kb_events.sql", 1),
        (" \\\n    && grep -cH '^[0-9]' \"$DUMP\"*", "", 1),  # 공유 DB 절의 증거 줄
        (_WHOLE + '"$DUMP.new"', _GUARD + '"$DUMP.new"', 1),
        ("postgres:17-alpine sh -c", "postgres:17 sh -c", 1),
        ("postgres:17-alpine \\\n", "postgres:17 \\\n", 1),
        (_GUARD + '"$DUMP" ', _GUARD + "kb_events.sql ", 1),
        ('< "$DUMP"', '<"$HOME/other.sql"', 1),
        ('< "$DUMP"', "\\\n  < ./backup.sql", 1),  # 리다이렉트를 다음 줄로 넘긴다
        ('< "$DUMP"', '< "$DUMP" \\\n  && cat kb_events.sql | psql', 1),
        (_SWAP, '| tee "$DUMP"', 1),
        (_SWAP, "-f /tmp/e " + _SWAP, 1),
        # 읽는 쪽에 둔다 — 뜨는 쪽은 교체 꼴 규칙이 먼저 물어, 아래 셋의 규칙이 죽어도 붉다.
        ('< "$DUMP" \\', '< "$DUMP" &>./backup \\', 1),
        ('< "$DUMP" \\', '< "$DUMP" | tee ./backup \\', 1),
        ('< "$DUMP" \\', '< "$DUMP" && cat kb_events.sql \\', 1),
        ('mkdir -p "$(dirname "$DUMP")"', 'mkdir -p "$(dirname "$DUMP")" && cp "$DUMP" ./backup', 1),
        ('mkdir -p "$(dirname "$DUMP")"', 'mkdir -p "$(dirname "$DUMP")"; export DUMP=kb_events.sql', 1),
        ('mkdir -p "$(dirname "$DUMP")"', "readonly DUMP=kb_events.sql", 1),
        ("${COMPOSE_PROJECT_NAME:-" + _BASENAME + "}", "Sillok", 1),  # 절끼리 갈라진다
        ('"$HOME/sillok-backup/', '"$HOME/', -1),  # 모두 같지만 저장소가 `~/Sillok` 이면 그 뿌리다
        ("sillok-backup", "src/Sillok", -1),
        (_BASENAME, "default", -1),  # 모두 같지만 스택끼리 한 자리다
        ('"$HOME/sillok-backup/', '"$HOME/../Sillok/', -1),
        ('mkdir -p "$(dirname "$DUMP")"', 'mkdir -p "$(dirname "$DUMP")"; DUMP+="/../../in-repo"', 1),
        ('mkdir -p "$(dirname "$DUMP")"', 'mkdir -p "$(dirname "$DUMP")" && dd if="$DUMP" of=./backup', 1),
        (_SWAP, _SWAP + " &>./backup", 1),
        (_SWAP, '> "$DUMP"', 1),  # 실패한 덤프가 지난 덤프를 비운다 (PR #170 리뷰)
        (_SWAP, "|| true " + _SWAP, 1),
        (_SWAP, "& " + _SWAP, 1),
        ("--table=public.kb_events'", "--table=public.kb_events || true'", 1),  # 안쪽 셸이 실패를 삼킨다
        ("--table=public.kb_events'", "--table=public.kb_events; true'", 1),
        ("  COMPOSE_PROJECT_NAME=shared\n", "", 1),  # Compose 스택의 덤프를 덮는다
        ("  COMPOSE_PROJECT_NAME=shared\n", "  # COMPOSE_PROJECT_NAME=shared\n", 1),
        ("  COMPOSE_PROJECT_NAME=shared\n  " + _DUMP_LINE, "  " + _DUMP_LINE + "\n  COMPOSE_PROJECT_NAME=shared", 1),
        (_DUMP_LINE + "   # 위 백업 절이 둔 곳", "# 위 백업 절이 둔 곳", 1),
        (_DUMP_LINE + "   # 가져온 덤프를", "# 가져온 덤프를", 1),
        ('&& mv "$DUMP.new" "$DUMP"', '; mv "$DUMP.new" "$DUMP"', 1),  # 실패해도 옮긴다
        ('mv "$DUMP.new" "$DUMP"', 'mv "$DUMP.new" ./kb_events', 1),
        ("  && grep -q '^[0-9]' \"$DUMP.new\" \\\n", "", 1),  # 빈 원장의 덤프가 지난 덤프를 밀어낸다
        ("  && { test ! -e \"$DUMP\" || mv \"$DUMP\" \"$DUMP.$(date +%Y%m%d-%H%M%S)\"; } \\\n", "", 1),  # 지난 세대를 덮는다
        (_SWAP, '> "$DUMP.new"', 1),  # 옮기지 않아 지난 덤프가 새것처럼 남는다
    ],
)
def test_the_dump_check_bites(old, new, count):
    """대조군. 리뷰가 초록으로 통과시킨 모양들이다. `count` 1 은 앞의 절만, -1 은 모든 절을 바꾼다."""
    text = OPERATIONS.read_text(encoding="utf-8")
    assert old in text, f"대조군의 앵커가 사라졌다: {old!r}"
    assert dump_problems(_bash_blocks(text.replace(old, new, count))), (old, new)


@needs_repo_docs
@pytest.mark.parametrize(
    "old, new",
    [
        (_SWAP, " ".join(_SWAP_STEPS)),
        (_GUARD + '"$DUMP" ', _GUARD + '"$DUMP" || echo "empty dump" >&2 '),
    ],
)
def test_the_dump_check_leaves_ordinary_shell_alone(old, new):
    """거짓 양성 대조군. `||` 는 파이프가 아니고 `>&2` 는 덤프 자리가 아니다."""
    text = OPERATIONS.read_text(encoding="utf-8")
    assert old in text
    assert dump_problems(_bash_blocks(text.replace(old, new, 1))) == []


@needs_repo_docs
@pytest.mark.skipif(sys.platform == "win32", reason="PATH 의 bash 가 WSL 의 것일 수 있다")
def test_the_backup_block_keeps_generations_and_refuses_an_empty_ledger(tmp_path):
    """문서의 블록을 그대로 돌린다. `docker` 만 가짜다 — 덤프 한 장을 찍고 정한 종료 코드로 끝난다."""
    block = next(b for b in _operations_bash() if "docker compose exec -T db pg_dump" in b)
    home, stack, bin_ = tmp_path / "home", tmp_path / "stack", tmp_path / "bin"
    for d in (home, stack, bin_):
        d.mkdir()
    fake = bin_ / "docker"
    fake.write_text('#!/bin/sh\ncat "$DUMP_TEXT"\nexit "$DUMP_CODE"\n', encoding="utf-8")
    fake.chmod(0o755)
    place = home / "sillok-backup" / "stack"

    def backup(rows: int, code: int = 0, end: str = "-- PostgreSQL database dump complete\n") -> tuple[int, list[str]]:
        text = tmp_path / "text"
        body = "".join(f"{i}\tsillok\n" for i in range(1, rows + 1))
        text.write_text(f"-- PostgreSQL database dump\nCOPY public.kb_events (id, project) FROM stdin;\n{body}\\.\n{end}", encoding="utf-8")
        env = {k: v for k, v in os.environ.items() if k != "COMPOSE_PROJECT_NAME"}
        env |= {"HOME": str(home), "PATH": f"{bin_}{os.pathsep}{os.environ['PATH']}", "DUMP_TEXT": str(text), "DUMP_CODE": str(code)}
        done = subprocess.run(["bash", "-c", block], cwd=stack, env=env, capture_output=True, text=True, check=False)
        return done.returncode, [line.rpartition(":")[2] for line in done.stdout.splitlines()]

    def rows() -> list[int]:
        """맨 앞이 지금 것, 그 뒤가 지난 세대다."""
        old = sorted(p for p in place.iterdir() if p.name != "kb_events.sql" and not p.name.endswith(".new"))
        return [sum(line[:1].isdigit() for line in p.read_text(encoding="utf-8").splitlines()) for p in [place / "kb_events.sql", *old]]

    code, shown = backup(2, code=1)  # 첫 백업이 도중에 끊겼다 — 성공처럼 보이는 줄이 나오면 안 된다
    assert code != 0 and shown == [] and not (place / "kb_events.sql").exists()
    assert backup(2) == (0, ["2"]) and rows() == [2]
    assert backup(3) == (0, ["3", "2"]) and rows() == [3, 2]
    for bad in ({"rows": 0}, {"rows": 1, "code": 1}, {"rows": 1, "end": ""}):  # 빈 원장 · 끊긴 덤프 · 잘린 덤프
        code, shown = backup(**bad)
        assert code != 0 and shown == [] and rows() == [3, 2]
