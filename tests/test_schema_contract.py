"""정본 DDL · 마이그레이션 · 카탈로그 · 코드가 같은 스키마를 말하는가 (감사 F063).

`docs/data-model.md` 는 "마이그레이션 파일은 이 문서의 SQL을 실행할 뿐 두 번째 스키마 정의가
아니다" 라고 적는다. 그 문장을 지키는 검사가 없었다 — 지금 일치하는 것은 손으로 맞춘 결과다.

세 쌍을 맞춘다. 둘이 이어져 정본과 실물이 맞물린다.

1. 정본 DDL == 마이그레이션을 차례로 적용한 결과 — **컬럼 정의를 글자까지** (공백만 접는다).
   `test` 이미지에는 `docs/` 가 없으므로(D22) 호스트에서 돈다
2. 마이그레이션 == 살아 있는 카탈로그 — 타입·NOT NULL·기본값·생성 컬럼. 1 의 파서가
   두 쪽에서 똑같이 틀려도(컬럼 하나를 양쪽에서 같이 놓쳐도) 여기서 갈린다. 컨테이너에서 돈다
3. enum 주석(`-- a | b | c`) == 코드의 집합. CHECK 가 없으므로(D25) 집합의 주인은 코드다 —
   주석은 그 사본이고, 사본은 검사가 없으면 조용히 낡는다

역할과 권한(D80)도 같은 두 쌍을 탄다 — 정본 == 마이그레이션, 마이그레이션 == 카탈로그의 ACL.

파서는 그 자체가 새 결함 표면이다(`test_migrations.py` 의 인덱스 파서와 같은 이유).
**모르는 문장은 건너뛰지 않고 멈춘다** — `DROP COLUMN` 을 못 읽고 지나가면 1 이 거짓 초록이 된다.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import NamedTuple

import psycopg
import pytest

from sillok import ingest as ingest_rules
from sillok import migrations, service

from dbcheck import DSN, needs_db

REPO = Path(__file__).resolve().parents[1]
DATA_MODEL = REPO / "docs" / "data-model.md"
MIGRATIONS = REPO / "migrations"
SRC = REPO / "src" / "sillok"

needs_repo_docs = pytest.mark.skipif(
    not DATA_MODEL.exists(),
    reason=f"{DATA_MODEL} 가 없다 — test 이미지에는 docs/ 가 없다 (D22). 호스트에서 돈다.",
)

# --- 파서 ----------------------------------------------------------------------

# enum 주석의 꼴. 값은 낱말·숫자·`_`·`-`·`.` 다 — 소문자만 받으면 `p1 | p2` 같은 새 주석이 산문으로 버려진다.
# `|` 가 있는데 이 꼴로 읽히지 않는 주석은 버리지 않고 멈춘다 (아래 parse_schema).
_ENUM = re.compile(r"\s*([A-Za-z0-9_.-]+(?:\s*\|\s*[A-Za-z0-9_.-]+)+)")
_CREATE_TABLE = re.compile(r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?([a-z_][a-z0-9_]*)\s*\(", re.I)
_ADD_COLUMN = re.compile(
    r"ALTER\s+TABLE\s+([a-z_][a-z0-9_]*)\s+ADD\s+COLUMN\s+(?:IF\s+NOT\s+EXISTS\s+)?(.*)", re.I | re.S
)
# 이 꼴에 안 맞는 `CREATE EXTENSION` (`WITH SCHEMA` 등) 은 모르는 문장으로 멈춘다.
_EXTENSION = re.compile(r"CREATE\s+EXTENSION\s+(?:IF\s+NOT\s+EXISTS\s+)?([a-z_][a-z0-9_]*)\s*$", re.I)
# enum 주석 뒤에 올 수 있는 것은 괄호 하나짜리 덧말뿐이다. 다른 꼬리는 값이 조용히 버려지는 자리라 멈춘다.
_ENUM_TAIL = re.compile(r"\s+\([^|]*\)\s*")
# CONCURRENTLY·따옴표 이름은 v1 에 없다 — 이 꼴에 안 맞는 `CREATE INDEX` 는 모르는 문장으로 멈춘다.
_INDEX = re.compile(
    r"CREATE\s+(UNIQUE\s+)?INDEX\s+(?:IF\s+NOT\s+EXISTS\s+)?([a-z_][a-z0-9_]*)\s+ON\s+(.*)", re.I | re.S
)
_CONSTRAINT_HEADS = {"UNIQUE", "PRIMARY", "CHECK", "FOREIGN", "CONSTRAINT", "EXCLUDE"}
# D80. 역할을 만드는 꼴은 이것 하나다 — 이름이 있으면 건너뛰는 DO 블록. 다른 DO 본문은 모르는 문장으로 멈춘다.
_ROLE = re.compile(
    r"DO\s+\$\$\s*BEGIN\s+IF\s+NOT\s+EXISTS\s*\(\s*SELECT\s+FROM\s+pg_roles\s+WHERE\s+rolname\s*=\s*"
    r"'([a-z_][a-z0-9_]*)'\s*\)\s*THEN\s+CREATE\s+ROLE\s+([a-z_][a-z0-9_]*)\s+NOLOGIN\s*;\s*END\s+IF\s*;\s*END\s*\$\$",
    re.I,
)
# `ALL`·`ALL TABLES IN SCHEMA`·`WITH GRANT OPTION` 은 이 꼴에 안 맞아 모르는 문장으로 멈춘다 — 무엇을 줬는지 글자로 읽히게 쓴다.
_GRANT = re.compile(
    r"GRANT\s+([A-Za-z]+(?:\s*,\s*[A-Za-z]+)*)\s+ON\s+(?:TABLE\s+|(SEQUENCE)\s+)?"
    r"([a-z_][a-z0-9_]*(?:\s*,\s*[a-z_][a-z0-9_]*)*)\s+TO\s+([a-z_][a-z0-9_]*)",
    re.I,
)
# D81. 인덱스와 컬럼을 더하는 문장은 마이그레이션에서 이 두 꼴의 DO 블록 안에만 있다 — `IF NOT EXISTS` 만으로는 이미 있어도
# 표 락을 청해(인덱스는 SHARE, 컬럼은 ACCESS EXCLUSIVE) 열린 트랜잭션 뒤에 서고, 그 뒤에 그 표의 질의가 줄을 섰다(2026-12-18 실측).
# 찾는 이름과 만드는 이름이 다르면 멈춘다 — 다르면 이미 있는 것을 찾아 영영 건너뛰거나 다시 락을 청한다.
_GUARD_INDEX = re.compile(
    r"DO\s+\$\$\s*BEGIN\s+IF\s+to_regclass\s*\(\s*'public\.([a-z_][a-z0-9_]*)'\s*\)\s+IS\s+NULL\s+THEN\s+"
    r"(CREATE\s+(?:UNIQUE\s+)?INDEX\s[^;]*);\s*END\s+IF\s*;\s*END\s*\$\$",
    re.I | re.S,
)
_GUARD_COLUMN = re.compile(
    r"DO\s+\$\$\s*BEGIN\s+IF\s+NOT\s+EXISTS\s*\(\s*SELECT\s+FROM\s+pg_attribute\s+WHERE\s+attrelid\s*=\s*"
    r"'public\.([a-z_][a-z0-9_]*)'::regclass\s+AND\s+attname\s*=\s*'([a-z_][a-z0-9_]*)'\s+AND\s+NOT\s+attisdropped\s*\)\s+THEN\s+"
    r"(ALTER\s+TABLE\s[^;]*);\s*END\s+IF\s*;\s*END\s*\$\$",
    re.I | re.S,
)
_PRIVILEGES = {
    "TABLE": {"SELECT", "INSERT", "UPDATE", "DELETE", "TRUNCATE", "REFERENCES", "TRIGGER"},
    "SEQUENCE": {"USAGE", "SELECT", "UPDATE"},
}
_IDENT = re.compile(r"[a-z_][a-z0-9_]*")


def scan(sql: str) -> tuple[str, list[tuple[int, str]]]:
    """주석을 떼어 낸다. 돌려주는 것은 (코드, [(코드 안의 자리, 주석 본문)]).

    따옴표 안의 `--`·`;` 는 주석·문장 끝이 아니다. 따옴표 식별자는 v1 에 없으므로 추측하지 않고 멈춘다.
    **달러 인용은 태그 없는 `$$…$$` 만 받는다** (D80 의 역할 만들기) — 본문을 통째로 코드로 넘기고,
    그 문장이 무엇인지는 parse_schema 가 글자 꼴로 알아본다. 모르는 본문은 거기서 멈춘다.
    """
    if re.search(r"\$[A-Za-z_][A-Za-z0-9_]*\$", sql):
        raise AssertionError("태그 달린 달러 인용은 v1 DDL 에 없다")
    code: list[str] = []
    comments: list[tuple[int, str]] = []
    i, n, quoted = 0, len(sql), False
    while i < n:
        ch = sql[i]
        if quoted:
            code.append(ch)
            quoted = ch != "'"
            i += 1
            continue
        if ch == "'":
            quoted = True
            code.append(ch)
            i += 1
        elif ch == '"':
            raise AssertionError("따옴표 식별자는 v1 DDL 에 없다")
        elif sql.startswith("$$", i):
            end = sql.find("$$", i + 2)
            if end == -1:
                raise AssertionError("닫히지 않은 달러 인용")
            code.extend(sql[i : end + 2])  # 글자 하나가 자리 하나다 — 주석의 자리를 세는 기준이다
            i = end + 2
        elif sql.startswith("--", i):
            end = sql.find("\n", i)
            end = n if end == -1 else end
            comments.append((len(code), sql[i + 2 : end]))
            i = end
        elif sql.startswith("/*", i):
            end = sql.find("*/", i + 2)
            if end == -1:
                raise AssertionError("닫히지 않은 블록 주석")
            comments.append((len(code), sql[i + 2 : end]))
            code.append(" ")
            i = end + 2
        else:
            code.append(ch)
            i += 1
    if quoted:
        raise AssertionError("닫히지 않은 따옴표")
    return "".join(code), comments


def _statements(code: str) -> list[tuple[int, int, str]]:
    """`;` 로 자른다 — (시작, 끝, 본문). 따옴표 안의 `;` 는 자르지 않는다.

    끝은 `;` 가 있는 **줄의 끝**이다 — `ADD COLUMN … ;  -- a | b` 처럼 `;` 뒤에 단 주석도 그 문장의 것이다.
    """
    out, start, quoted, dollar, i = [], 0, False, False, 0
    while i < len(code):
        ch = code[i]
        if not quoted and code.startswith("$$", i):
            dollar = not dollar  # 달러 본문 안의 `;`·`'` 는 그 본문의 것이다
            i += 2
            continue
        if dollar:
            pass
        elif ch == "'":
            quoted = not quoted  # `''` 는 두 번 뒤집혀 제자리다
        elif ch == ";" and not quoted:
            eol = code.find("\n", i)
            out.append((start, len(code) if eol == -1 else eol, code[start:i]))
            start = i + 1
        i += 1
    if code[start:].strip():
        raise AssertionError(f"`;` 로 끝나지 않은 문장: {code[start:].strip()[:60]}")
    return [s for s in out if s[2].strip()]


def _top_level(body: str, base: int) -> list[tuple[int, str]]:
    """괄호 깊이 0 의 쉼표로 자른다 — (첫 글자의 자리, 본문)."""
    pieces, depth, start, quoted = [], 0, 0, False
    for i, ch in enumerate(body):
        if ch == "'":
            quoted = not quoted
        elif quoted:
            continue
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        elif ch == "," and depth == 0:
            pieces.append((start, body[start:i]))
            start = i + 1
    pieces.append((start, body[start:]))
    out = []
    for s, text in pieces:
        if not text.strip():
            raise AssertionError("빈 항목 — 쉼표가 남는다")
        out.append((base + s + len(text) - len(text.lstrip()), text.strip()))
    return out


def norm(text: str) -> str:
    """공백만 접는다 — **따옴표 밖에서만.** 괄호·쉼표 양옆의 공백은 뜻이 없으므로 지운다
    (`coalesce(a, '')` == `coalesce(a,'')`). 리터럴 안의 공백과 쉼표는 값이다 —
    `DEFAULT 'a, b'` 와 `DEFAULT 'a,b'` 는 다른 기본값이라 접으면 그 차이가 대조 밖으로 샌다.
    """
    parts = text.split("'")
    # 짝수 조각이 따옴표 밖이다. 리터럴 안의 `''` 는 빈 바깥 조각을 낳아 제자리다.
    # 조각마다 따옴표가 짝이 맞는 것은 호출자가 보장한다 (`scan` 이 짝을 보고 `_top_level` 이 따옴표 밖에서만 자른다).
    for i in range(0, len(parts), 2):
        parts[i] = re.sub(r" ?([(),]) ?", r"\1", re.sub(r"\s+", " ", parts[i]))
    return "'".join(parts).strip()


def _column(text: str) -> tuple[str, str]:
    name, _, rest = text.partition(" ")
    if not _IDENT.fullmatch(name):
        raise AssertionError(f"컬럼 이름으로 읽을 수 없다: {text[:40]}")
    if not rest.strip():
        raise AssertionError(f"타입이 없는 컬럼: {name}")
    return name, norm(rest)


class Schema(NamedTuple):
    tables: dict[str, dict]
    enums: dict[tuple[str, str], frozenset[str]]
    indexes: dict[str, str]  # 이름 → `[UNIQUE ]ON …` 정의
    extensions: frozenset[str]
    roles: frozenset[str]  # D80
    grants: frozenset[tuple[str, str, str, str]]  # (TABLE|SEQUENCE, 객체, 역할, 권한)


def _unguard(stmt: str) -> str:
    """D81 의 DO 블록이면 그 안의 DDL 을, 아니면 그대로 돌려준다. 찾는 이름이 만드는 이름과 다르면 멈춘다."""
    if m := _GUARD_INDEX.fullmatch(stmt):
        inner = m.group(2).strip()
        made = _INDEX.match(inner)
        if not made or made.group(2) != m.group(1):
            raise AssertionError(f"찾는 인덱스와 만드는 인덱스가 다르다: {m.group(1)} / {inner[:60]}")
        return inner
    if m := _GUARD_COLUMN.fullmatch(stmt):
        inner = m.group(3).strip()
        made = _ADD_COLUMN.match(inner)
        if not made or (made.group(1), _column(made.group(2).strip())[0]) != (m.group(1), m.group(2)):
            raise AssertionError(f"찾는 컬럼과 더하는 컬럼이 다르다: {m.group(1)}.{m.group(2)} / {inner[:60]}")
        return inner
    return stmt


def unguarded_ddl(sql: str) -> list[str]:
    """D81. DO 블록 밖에 있는 `CREATE INDEX`·`ADD COLUMN` — 마이그레이션에서는 없어야 한다."""
    code, _ = scan(sql)
    return [t.strip()[:60] for _, _, t in _statements(code) if _INDEX.match(t.strip()) or _ADD_COLUMN.match(t.strip())]


def parse_schema(sql: str) -> Schema:
    """SQL 을 차례로 적용한 스키마와, 컬럼에 붙은 enum 주석과, 인덱스와, 확장.

    스키마는 `{표: {"columns": {이름: 정의}, "constraints": {정의}}}` 다. 컬럼 순서는 보지 않는다 —
    `ADD COLUMN` 은 끝에 붙으므로 정본의 자리와 다를 수 있다 (003 의 `files_deleted`).
    """
    code, comments = scan(sql)
    tables: dict[str, dict] = {}
    indexes: dict[str, str] = {}
    extensions: set[str] = set()
    roles: set[str] = set()
    grants: set[tuple[str, str, str, str]] = set()
    anchors: list[tuple[int, int, int, str, str | None]] = []  # (문장 시작, 끝, 자리, 표, 컬럼)
    for s, e, text in _statements(code):
        stripped = text.strip()
        head = s + len(text) - len(text.lstrip())
        stripped = _unguard(stripped)
        if m := _EXTENSION.match(stripped):
            extensions.add(m.group(1))
            anchors.append((s, e, head, "", None))
            continue
        if m := _INDEX.match(stripped):
            name = m.group(2)
            if name in indexes:
                raise AssertionError(f"같은 인덱스가 두 번: {name}")
            indexes[name] = norm(f"{'UNIQUE ' if m.group(1) else ''}ON {m.group(3)}")
            anchors.append((s, e, head, "", None))
            continue
        if m := _CREATE_TABLE.match(stripped):
            name = m.group(1)
            if name in tables:
                raise AssertionError(f"같은 표를 두 번 만든다: {name}")
            depth, close = 0, None
            for i in range(m.end() - 1, len(stripped)):
                depth += {"(": 1, ")": -1}.get(stripped[i], 0)
                if depth == 0:
                    close = i
                    break
            if close is None or stripped[close + 1 :].strip():
                raise AssertionError(f"표 본문 뒤에 모르는 것이 있다: {name}")
            table = tables[name] = {"columns": {}, "constraints": set()}
            for pos, item in _top_level(stripped[m.end() : close], head + m.end()):
                if item.split(" ", 1)[0].upper() in _CONSTRAINT_HEADS:
                    table["constraints"].add(norm(item))
                    anchors.append((s, e, pos, name, None))
                    continue
                col, definition = _column(item)
                if col in table["columns"]:
                    raise AssertionError(f"같은 컬럼이 두 번: {name}.{col}")
                table["columns"][col] = definition
                anchors.append((s, e, pos, name, col))
            continue
        if m := _ADD_COLUMN.match(stripped):
            name = m.group(1)
            if name not in tables:
                raise AssertionError(f"없는 표에 컬럼을 더한다: {name}")
            col, definition = _column(m.group(2).strip())
            if col in tables[name]["columns"]:
                raise AssertionError(f"이미 있는 컬럼을 더한다: {name}.{col}")
            tables[name]["columns"][col] = definition
            anchors.append((s, e, head, name, col))
            continue
        if m := _ROLE.fullmatch(stripped):
            if m.group(1) != m.group(2):
                raise AssertionError(f"찾는 역할과 만드는 역할이 다르다: {m.group(1)} / {m.group(2)}")
            if m.group(1) in roles:
                raise AssertionError(f"같은 역할을 두 번 만든다: {m.group(1)}")
            roles.add(m.group(1))
            anchors.append((s, e, head, "", None))
            continue
        if m := _GRANT.fullmatch(stripped):
            kind = "SEQUENCE" if m.group(2) else "TABLE"
            role = m.group(4)
            if role not in roles:
                raise AssertionError(f"만들지 않은 역할에 준다: {role}")
            serials = {
                f"{t}_{c}_seq"
                for t, spec in tables.items()
                for c, d in spec["columns"].items()
                if d.split(" ", 1)[0] in ("bigserial", "serial")
            }
            for target in (o.strip() for o in m.group(3).split(",")):
                if target not in (serials if kind == "SEQUENCE" else tables):
                    raise AssertionError(f"없는 {kind} 에 준다: {target}")
                for privilege in (p.strip().upper() for p in m.group(1).split(",")):
                    if privilege not in _PRIVILEGES[kind]:
                        raise AssertionError(f"{kind} 에 줄 수 없는 권한이다: {privilege}")
                    key = (kind, target, role, privilege)
                    if key in grants:
                        raise AssertionError(f"같은 권한을 두 번 준다: {key}")
                    grants.add(key)
            anchors.append((s, e, head, "", None))
            continue
        raise AssertionError(f"모르는 문장이다 — 건너뛰지 않는다: {stripped[:60]}")

    enums: dict[tuple[str, str], frozenset[str]] = {}
    for at, body in comments:
        m = _ENUM.match(body)
        if not m:
            if "|" in body:
                raise AssertionError(f"`|` 가 있는데 enum 꼴로 읽히지 않는 주석: {body.strip()[:60]}")
            continue
        tail = body[m.end() :]
        if tail.strip() and not _ENUM_TAIL.fullmatch(tail):
            raise AssertionError(f"enum 주석 뒤에 모르는 꼬리가 있다: {body.strip()[:60]}")
        owners = [a for a in anchors if a[0] <= at <= a[1] and a[2] < at]
        if not owners or owners[-1][4] is None:
            raise AssertionError(f"컬럼에 붙지 않은 enum 주석: {body.strip()[:60]}")
        key = (owners[-1][3], owners[-1][4])
        if key in enums:
            raise AssertionError(f"한 컬럼에 enum 주석이 둘: {key}")
        enums[key] = frozenset(v.strip() for v in m.group(1).split("|"))
    return Schema(tables, enums, indexes, frozenset(extensions), frozenset(roles), frozenset(grants))


def sql_blocks(markdown: str) -> str:
    """```sql 펜스 안쪽만 잇는다. 산문의 `CREATE TABLE` 은 선언이 아니다."""
    return "\n".join(re.findall(r"^```sql[ \t]*\n(.*?)^```", markdown, re.S | re.M))


def migration_sql() -> str:
    return "\n".join(m.path.read_text(encoding="utf-8") for m in migrations.discover(MIGRATIONS))


def canonical_sql() -> str:
    return sql_blocks(DATA_MODEL.read_text(encoding="utf-8"))


# --- 파서 검사 — 아래 대조보다 먼저 온다 -------------------------------------------


SAMPLE = """
CREATE EXTENSION IF NOT EXISTS vector;
CREATE TABLE IF NOT EXISTS t (
  id    bigserial PRIMARY KEY,
  kind  text NOT NULL DEFAULT 'a;--b',
  -- x | y
  v     vector(1536),  -- 산문, foo text,
  g     tsvector GENERATED ALWAYS AS
          (to_tsvector('simple', coalesce(a,'') || ' ' || b)) STORED,
  UNIQUE (id, kind)
);
CREATE INDEX IF NOT EXISTS t_g ON t USING gin (g);
ALTER TABLE t ADD COLUMN IF NOT EXISTS n int NOT NULL DEFAULT 0;  -- p | q
"""


ROLE_R = "DO $$\nBEGIN\n  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'r') THEN\n    CREATE ROLE r NOLOGIN;\n  END IF;\nEND\n$$;\n"


def test_parser_reads_roles_and_grants():
    """D80. DO 본문 안의 `;`·`'` 는 문장을 자르지 않는다. 한 GRANT 의 권한·표는 낱낱으로 펼친다."""
    schema = parse_schema(
        "CREATE TABLE t (id bigserial, a int);\nCREATE TABLE u (id int);\n" + ROLE_R
        + "GRANT SELECT, insert ON t, u TO r;\nGRANT USAGE ON SEQUENCE t_id_seq TO r;\n"
    )
    assert schema.roles == {"r"}
    assert schema.grants == {
        ("TABLE", "t", "r", "SELECT"), ("TABLE", "t", "r", "INSERT"),
        ("TABLE", "u", "r", "SELECT"), ("TABLE", "u", "r", "INSERT"),
        ("SEQUENCE", "t_id_seq", "r", "USAGE"),
    }


def test_parser_reads_columns_constraints_and_comments():
    tables, enums, indexes, extensions, roles, grants = parse_schema(SAMPLE)
    assert (roles, grants) == (frozenset(), frozenset())
    assert tables == {
        "t": {
            "columns": {
                "id": "bigserial PRIMARY KEY",
                "kind": "text NOT NULL DEFAULT 'a;--b'",
                "v": "vector(1536)",
                "g": "tsvector GENERATED ALWAYS AS(to_tsvector('simple',coalesce(a,'')|| ' ' || b))STORED",
                "n": "int NOT NULL DEFAULT 0",
            },
            "constraints": {"UNIQUE(id,kind)"},
        }
    }
    # 다음 줄의 주석은 위 컬럼에, 같은 줄의 주석은 그 줄의 컬럼에 붙는다.
    assert enums == {("t", "kind"): {"x", "y"}, ("t", "n"): {"p", "q"}}
    assert indexes == {"t_g": "ON t USING gin(g)"}
    assert extensions == {"vector"}


def test_spacing_does_not_matter_but_a_token_does():
    tight = "CREATE TABLE t (g tsvector GENERATED ALWAYS AS (f(a, '')) STORED);"
    loose = "CREATE TABLE t (\n  g  tsvector GENERATED ALWAYS AS\n ( f( a ,'' ) )  STORED\n);"
    changed = "CREATE TABLE t (g tsvector GENERATED ALWAYS AS (f(b, '')) STORED);"
    assert parse_schema(tight)[0] == parse_schema(loose)[0]
    assert parse_schema(tight)[0] != parse_schema(changed)[0]
    # 리터럴 안은 값이다 — 접으면 다른 기본값이 같게 보인다.
    for a, b in (("'a, b'", "'a,b'"), ("'a  b'", "'a b'"), ("'( x )'", "'(x)'")):
        assert parse_schema(f"CREATE TABLE t (c text DEFAULT {a});")[0] != parse_schema(
            f"CREATE TABLE t (c text DEFAULT {b});"
        )[0], (a, b)


@pytest.mark.parametrize(
    "sql",
    [
        "CREATE TABLE t (a int);\nALTER TABLE t DROP COLUMN a;",
        "CREATE TABLE t (a int);\nALTER TABLE t RENAME COLUMN a TO b;",
        "CREATE TABLE t (a int);\nALTER TABLE t ALTER COLUMN a TYPE bigint;",
        "CREATE TABLE t (a int);\nDROP TABLE t;",
        "CREATE TABLE t (a int) PARTITION BY RANGE (a);",
        "CREATE TABLE t (a int)",
        "CREATE TABLE t (a int);\nCREATE INDEX CONCURRENTLY i ON t (a);",
        "CREATE EXTENSION vector WITH SCHEMA public;",
        # D80 — 역할·권한은 아래 ROLES 의 꼴만 읽는다
        "CREATE ROLE r NOLOGIN;",
        "DO $$ BEGIN DROP TABLE t; END $$;",
        "DO $x$ BEGIN NULL; END $x$;",
        "DO $$ BEGIN NULL; END;",
        "CREATE TABLE t (id bigserial);\n" + ROLE_R + "GRANT ALL ON t TO r;",
        "CREATE TABLE t (id bigserial);\n" + ROLE_R + "GRANT SELECT ON ALL TABLES IN SCHEMA public TO r;",
        "CREATE TABLE t (id bigserial);\n" + ROLE_R + "GRANT SELECT ON t TO r WITH GRANT OPTION;",
        "CREATE TABLE t (id bigserial);\n" + ROLE_R + "GRANT UPDATE (id) ON t TO r;",  # 컬럼 권한
        "CREATE TABLE t (id bigserial);\n" + ROLE_R + "GRANT USAGE ON t TO r;",
        "CREATE TABLE t (id bigserial);\n" + ROLE_R + "GRANT SELECT ON nope TO r;",
        "CREATE TABLE t (id bigserial);\n" + ROLE_R + "GRANT USAGE ON SEQUENCE nope_id_seq TO r;",
        "CREATE TABLE t (id bigserial);\n" + ROLE_R + "GRANT SELECT ON t TO other;",
        "CREATE TABLE t (id bigserial);\n" + ROLE_R + "GRANT SELECT ON t TO r;\nGRANT SELECT ON t TO r;",
        "CREATE TABLE t (id bigserial);\n" + ROLE_R + "REVOKE SELECT ON t FROM r;",
        ROLE_R + ROLE_R,
        ROLE_R.replace("CREATE ROLE r", "CREATE ROLE q"),
    ],
)
def test_an_unknown_statement_stops_the_parser(sql):
    """읽지 못하는 문장을 건너뛰면 그 문장이 바꾼 스키마를 두 쪽이 다 모른 채 초록이다."""
    with pytest.raises(AssertionError):
        parse_schema(sql)


@pytest.mark.parametrize(
    "sql",
    [
        "ALTER TABLE t ADD COLUMN a int;",  # 없는 표
        "CREATE TABLE t (a int);\nALTER TABLE t ADD COLUMN a int;",  # 이미 있는 컬럼
        "CREATE TABLE t (a int);\nCREATE TABLE t (b int);",
        "CREATE TABLE t (a int, a text);",
        'CREATE TABLE t (a int DEFAULT "x");',  # 이름 검사가 아니라 따옴표 규칙이 물게 한다
        "CREATE TABLE t (a int DEFAULT $$x$$);",
        "CREATE TABLE t (a int,);",
        "CREATE TABLE t (a int);\nCREATE INDEX i ON t (a);\nCREATE INDEX i ON t (a);",
    ],
)
def test_an_impossible_schema_stops_the_parser(sql):
    with pytest.raises(AssertionError):
        parse_schema(sql)


@pytest.mark.parametrize(
    "sql",
    [
        "-- a | b\nCREATE TABLE t (x int);",  # 표 앞
        "CREATE TABLE t (x int, UNIQUE (x)\n  -- a | b\n);",  # 제약 뒤
        "CREATE INDEX i ON t (x); -- a | b",
        "CREATE TABLE t (x int -- a | b\n  -- c | d\n);",  # 한 컬럼에 둘
    ],
)
def test_an_enum_comment_must_belong_to_one_column(sql):
    """어디에도 안 붙는 enum 주석을 조용히 버리면, 그 집합이 대조 밖에서 낡는다."""
    sql = sql if "CREATE TABLE t" in sql else "CREATE TABLE t (x int);\n" + sql
    with pytest.raises(AssertionError):
        parse_schema(sql)


def test_enum_values_are_wider_than_lowercase_words():
    """새 enum 주석이 숫자나 `-` 를 품어도 enum 으로 읽혀야 대조 안에 선다."""
    _, enums, *_ = parse_schema("CREATE TABLE t (\n  a int,  -- p1 | p2\n  b int  -- low-ish | High.x\n);")
    assert enums == {("t", "a"): {"p1", "p2"}, ("t", "b"): {"low-ish", "High.x"}}
    # 괄호 하나짜리 덧말은 꼬리로 받는다 — 정본의 `-- http | mcp  (D49. …)` 꼴이다
    _, enums, *_ = parse_schema("CREATE TABLE t (\n  a int  -- x | y  (D1. 덧말 — 끝)\n);")
    assert enums == {("t", "a"): {"x", "y"}}


@pytest.mark.parametrize(
    "comment",
    [
        "-- 가 | 나",
        "-- a |",
        "-- | a",
        "-- a, b | c",
        # 앞머리만 맞고 뒤에 값이 더 붙은 꼴 — 읽은 데까지만 대조하면 뒤의 값이 조용히 버려진다
        "-- a | b, c | d",
        "-- a | b, c",
        "-- a | b (또는 c | d)",
        "-- a | b (덧말) 그리고 c",
    ],
)
def test_a_pipe_comment_that_is_not_an_enum_stops_the_parser(comment):
    """`|` 가 있으면 enum 의 사본일 가능성이 크다. 꼴이 안 맞는다고 산문으로 버리면 대조 밖에서 낡는다."""
    with pytest.raises(AssertionError):
        parse_schema(f"CREATE TABLE t (\n  a int  {comment}\n);")


def test_prose_comments_are_not_enums():
    tables, enums, *_ = parse_schema(
        "CREATE TABLE t (\n  e vector(3),  -- text-embedding-3-small\n  f int  -- D49. 돌려준 행 수\n);"
    )
    assert set(tables["t"]["columns"]) == {"e", "f"} and enums == {}


def test_the_migrations_parse_to_the_six_tables():
    """공허하지 않음을 먼저 본다 — 두 쪽이 다 `{}` 면 아래 대조가 초록이다.

    `ADD COLUMN` 세 개가 실제로 자기 표에 붙었는지도 본다 (003·004·006). 여섯째는 D92 의 도장이다 (008).
    """
    tables, *_ = parse_schema(migration_sql())
    assert set(tables) == {"kb_documents", "kb_chunks", "kb_events", "kb_ingest_runs", "kb_query_logs", "kb_schema"}
    assert "files_deleted" in tables["kb_ingest_runs"]["columns"]
    assert tables["kb_events"]["columns"]["tsv"].startswith("tsvector GENERATED ALWAYS AS")
    assert tables["kb_documents"]["columns"]["rules_version"] == "int NOT NULL DEFAULT 0"


# --- 1. 정본 DDL == 마이그레이션 -------------------------------------------------------


@needs_repo_docs
def test_the_canonical_ddl_is_what_the_migrations_build():
    """data-model.md 의 표·컬럼 정의·표 제약이 마이그레이션을 차례로 적용한 것과 같다."""
    canonical = parse_schema(canonical_sql()).tables
    built = parse_schema(migration_sql()).tables
    assert set(canonical) == set(built)
    for name in canonical:
        assert canonical[name] == built[name], name


@needs_repo_docs
def test_column_order_diverges_only_where_the_migrations_say_it_does():
    """위 대조는 순서를 보지 않는다. 순서에 대한 사실은 주석이 적는다 — `003` 은 갈라진다고(`files_deleted`),
    `004` 는 `kb_events` 가 갈라지지 않는다고 (감사 F065). 그 둘을 여기서 잰다 — 처음 판의 `004` 주석은
    `003` 을 베껴 거꾸로 적었는데 잡는 검사가 없었다 (2026-12-09 리뷰 실측)."""
    canonical = parse_schema(canonical_sql()).tables
    built = parse_schema(migration_sql()).tables
    diverged = {name for name in canonical if list(canonical[name]["columns"]) != list(built[name]["columns"])}
    assert diverged == {"kb_ingest_runs"}


@needs_repo_docs
def test_the_canonical_extensions_are_what_the_migrations_build():
    """정본의 `CREATE EXTENSION` == 마이그레이션의 것. 확장 하나가 빠지면 연산자·타입이 통째로 없다."""
    canonical = parse_schema(canonical_sql()).extensions
    assert canonical, "정본에서 확장을 하나도 못 읽었다 — 대조가 공허하다"
    assert canonical == parse_schema(migration_sql()).extensions


@needs_repo_docs
def test_the_canonical_indexes_are_what_the_migrations_build():
    """정본의 인덱스 == 마이그레이션의 인덱스. **HNSW 만 예외다** — v1 은 만들지 않는다 (D33·D34).

    예외는 이름 목록이 아니라 규칙으로 가른다. 정본에서 `USING hnsw` 인 것은 마이그레이션에
    **없어야** 하고, 나머지는 글자까지 같아야 한다. 살아 있는 인덱스 == 마이그레이션은
    `test_migrations.py` 가 소유한다 — 둘이 이어져 정본의 인덱스와 실물이 맞물린다.
    """
    canonical = parse_schema(canonical_sql()).indexes
    built = parse_schema(migration_sql()).indexes
    hnsw = {name for name, definition in canonical.items() if "USING hnsw" in definition}
    # 정본이 HNSW 를 적어 두는 것은 D33 의 결정이다. 없어지면 이 예외가 무엇을 가르는지 다시 본다.
    assert hnsw, "정본에 HNSW 가 없다 — 예외 규칙이 공허해졌다"
    assert not [name for name, definition in built.items() if "hnsw" in definition.lower()]
    assert {name: d for name, d in canonical.items() if name not in hnsw} == built


@needs_repo_docs
def test_the_canonical_roles_and_grants_are_what_the_migrations_build():
    """D80. 정본의 역할·권한 == 마이그레이션의 것. 권한 하나가 갈라지면 `api` 가 그 표에서 죽거나 원장을 고친다."""
    canonical = parse_schema(canonical_sql())
    built = parse_schema(migration_sql())
    assert canonical.grants, "정본에서 권한을 하나도 못 읽었다 — 대조가 공허하다"
    assert (canonical.roles, canonical.grants) == (built.roles, built.grants)


def test_the_service_role_covers_every_table_and_never_changes_the_ledger():
    """D80. 권한 묶음은 러너가 넣는 그 이름 하나이고, 표와 시리얼마다 권한이 있다 — 표를 더하고 권한을 빠뜨리면
    여기서 운다. 원장(`kb_events`)과 질의 원장(`kb_query_logs`)은 읽기와 더하기뿐이다 (D59·D51)."""
    schema = parse_schema(migration_sql())
    assert schema.roles == {migrations.SERVICE_ROLE}
    serials = {
        f"{t}_{c}_seq" for t, spec in schema.tables.items() for c, d in spec["columns"].items() if d.startswith("bigserial")
    }
    assert {o for k, o, _, _ in schema.grants if k == "TABLE"} == set(schema.tables)
    assert {o for k, o, _, _ in schema.grants if k == "SEQUENCE"} == serials
    for table in ("kb_events", "kb_query_logs"):
        assert {p for _, o, _, p in schema.grants if o == table} == {"SELECT", "INSERT"}, table
    # 러너가 재는 것(`LEDGER_WRITES`)은 표 권한 중 읽기·더하기 말고 전부다 — 하나가 빠지면 그 권한은 재지 않는다
    assert set(migrations.LEDGER_WRITES) == _PRIVILEGES["TABLE"] - {"SELECT", "INSERT"}
    assert set(migrations.APPEND_ONLY) == {"kb_events", "kb_query_logs"}


def test_the_startup_check_reads_the_same_grants_as_this_parser():
    """D92 ④ — Service 전용 기동이 대조하는 선언(`declared_grants`)은 이 파서와 따로 GRANT 를 읽는다. 둘의 꼴이 갈라지면
    (`ON TABLE` · 소문자 · 여러 표) 계약 검사는 지나도 기동은 제 판이 준 권한을 선언 밖으로 읽는다 (PR #168 2차 리뷰)."""
    parsed: dict[str, set[str]] = {}
    for _, target, grantee, privilege in parse_schema(migration_sql()).grants:
        if grantee == migrations.SERVICE_ROLE:
            parsed.setdefault(target, set()).add(privilege)
    assert parsed, "묶음에 준 권한을 하나도 못 읽었다 — 대조가 공허하다"
    assert migrations.declared_grants() == {t: frozenset(p) for t, p in parsed.items()}


# --- 2. 마이그레이션 == 카탈로그 ---------------------------------------------------------

_ALIASES = {"bigserial": "bigint", "serial": "integer", "int": "integer", "timestamptz": "timestamp with time zone"}
_STOP = {"NOT", "NULL", "DEFAULT", "PRIMARY", "REFERENCES", "GENERATED", "UNIQUE", "CHECK", "COLLATE"}


def shape(definition: str) -> tuple[str, bool, bool, bool]:
    """정의 글자에서 (타입, NOT NULL, 기본값 있음, 생성 컬럼) 을 읽는다 — 카탈로그가 같은 넷을 준다."""
    tokens = definition.split(" ")
    words = []
    for token in tokens:
        if token.upper() in _STOP or token.upper().startswith("AS("):
            break
        words.append(token)
    typ = " ".join(words)
    generated = "GENERATED ALWAYS AS" in definition
    not_null = "NOT NULL" in definition or "PRIMARY KEY" in definition
    # 시리얼의 시퀀스 기본값과 생성식도 카탈로그에서는 기본값 자리(`pg_attrdef`)에 든다.
    has_default = "DEFAULT" in tokens or typ in ("bigserial", "serial") or generated
    return _ALIASES.get(typ, typ), not_null, has_default, generated


def test_shape_reads_what_the_catalog_reports():
    assert shape("bigserial PRIMARY KEY") == ("bigint", True, True, False)
    assert shape("timestamptz NOT NULL DEFAULT now()") == ("timestamp with time zone", True, True, False)
    assert shape("vector(1536)") == ("vector(1536)", False, False, False)
    assert shape("text[]") == ("text[]", False, False, False)
    assert shape("tsvector GENERATED ALWAYS AS(f(a))STORED") == ("tsvector", False, True, True)


@needs_db
def test_the_live_catalog_is_what_the_migrations_declare():
    """마이그레이션을 실제로 적용한 Postgres 가 파서가 읽은 것과 같은 컬럼을 갖는다.

    파서를 **파서 밖에서** 검증하는 자리다. 정본과 마이그레이션을 같은 파서가 읽으므로
    파서가 한 컬럼을 양쪽에서 같이 놓치면 1 은 초록이다 — 카탈로그는 놓치지 않는다.
    """
    migrations.apply(DSN)
    with psycopg.connect(DSN) as conn:
        rows = conn.execute(
            """
            SELECT c.relname, a.attname, format_type(a.atttypid, a.atttypmod),
                   a.attnotnull, a.atthasdef, a.attgenerated <> ''
            FROM pg_attribute a
            JOIN pg_class c ON c.oid = a.attrelid
            JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname = current_schema() AND c.relkind = 'r'
              AND a.attnum > 0 AND NOT a.attisdropped
            """
        ).fetchall()
    live: dict[str, dict[str, tuple]] = {}
    for table, column, typ, not_null, has_default, generated in rows:
        live.setdefault(table, {})[column] = (typ, not_null, has_default, generated)
    tables, *_ = parse_schema(migration_sql())
    declared = {t: {c: shape(d) for c, d in spec["columns"].items()} for t, spec in tables.items()}
    assert live == declared


@needs_db
def test_the_live_extensions_are_what_the_migrations_declare():
    """`plpgsql` 은 Postgres 가 늘 깐다 — 마이그레이션이 만든 것이 아니다."""
    migrations.apply(DSN)
    with psycopg.connect(DSN) as conn:
        live = {row[0] for row in conn.execute("SELECT extname FROM pg_extension").fetchall()}
    assert live - {"plpgsql"} == parse_schema(migration_sql()).extensions


@needs_db
def test_the_live_grants_are_what_the_migrations_declare():
    """D80. 카탈로그의 ACL 을 펼친 것 == 마이그레이션이 준 것. 우리 표에 PUBLIC 의 권한은 없다."""
    migrations.apply(DSN)
    with psycopg.connect(DSN) as conn:
        rows = conn.execute(
            """
            SELECT CASE c.relkind WHEN 'S' THEN 'SEQUENCE' ELSE 'TABLE' END, c.relname,
                   coalesce(r.rolname, 'PUBLIC'), a.privilege_type
            FROM pg_class c
            JOIN pg_namespace n ON n.oid = c.relnamespace
            CROSS JOIN LATERAL aclexplode(c.relacl) a
            LEFT JOIN pg_roles r ON r.oid = a.grantee
            WHERE n.nspname = current_schema() AND c.relname LIKE 'kb\\_%' AND a.grantee <> c.relowner
            """
        ).fetchall()
        columns = conn.execute(
            """
            SELECT c.relname, t.attname, coalesce(r.rolname, 'PUBLIC'), a.privilege_type
            FROM pg_class c
            JOIN pg_namespace n ON n.oid = c.relnamespace
            JOIN pg_attribute t ON t.attrelid = c.oid
            CROSS JOIN LATERAL aclexplode(t.attacl) a
            LEFT JOIN pg_roles r ON r.oid = a.grantee
            WHERE n.nspname = current_schema() AND c.relname LIKE 'kb\\_%'
            """
        ).fetchall()
    assert set(rows) == parse_schema(migration_sql()).grants
    assert columns == []  # 마이그레이션은 컬럼 권한을 주지 않는다 — 파서도 그 꼴에서 멈춘다. 표 ACL 만 펼치면 못 본다


# --- 3. enum 주석 == 코드 --------------------------------------------------------------


def _literals(pattern: str) -> frozenset[str]:
    """`client`·`tool` 은 집합 상수가 없다 — 호출자가 자기를 밝히는 값이다 (D49).

    그래서 소스에 박힌 글자를 모은다. 상수로 옮기면 이 그물이 빈 집합을 내고 시끄럽게 죽는다.
    """
    found = {
        m.group(1)
        for path in SRC.glob("*.py")
        for m in re.finditer(pattern, path.read_text(encoding="utf-8"))
    }
    return frozenset(found)


# 집합의 주인은 코드다 (CHECK 없음, D25). 키가 정본의 enum 주석과 같아야 한다 — 새 주석이 대조 밖에 서지 못한다.
CODE_SETS = {
    ("kb_documents", "doc_type"): ingest_rules.DOC_TYPES,
    ("kb_documents", "status"): ingest_rules.STATUSES,
    ("kb_events", "kind"): service.KINDS,
    ("kb_events", "result"): service.RESULTS,
    ("kb_events", "severity"): service.SEVERITIES,
    ("kb_events", "source"): service.SOURCES,
    ("kb_ingest_runs", "status"): service.INGEST_STATUSES,
    ("kb_query_logs", "client"): _literals(r'\bclient(?::\s*str)?\s*=\s*"(\w+)"'),
    ("kb_query_logs", "tool"): _literals(r'\btool="(\w+)"'),
}


def test_the_source_literals_are_found():
    """그물이 비면 아래 대조가 `빈 집합 == 빈 집합` 이 될 수 있다 — 먼저 본다."""
    assert CODE_SETS[("kb_query_logs", "client")] == {"http", "mcp"}
    assert CODE_SETS[("kb_query_logs", "tool")] == {"search_docs", "search_events"}


@needs_repo_docs
def test_the_canonical_enum_comments_are_the_code_sets():
    _, enums, *_ = parse_schema(canonical_sql())
    assert set(enums) == set(CODE_SETS), "enum 주석과 코드 집합의 자리가 다르다"
    for key, values in enums.items():
        assert values == CODE_SETS[key], key


def test_the_migration_enum_comments_are_the_code_sets():
    """마이그레이션에 남은 같은 주석도 사본이다. 있는 자리는 전부 코드와 같아야 한다."""
    _, enums, *_ = parse_schema(migration_sql())
    assert enums, "마이그레이션에서 enum 주석을 하나도 못 읽었다"
    for key, values in enums.items():
        assert key in CODE_SETS, key
        assert values == CODE_SETS[key], key


# --- D81 가드 ------------------------------------------------------------------


def test_every_index_and_column_the_migrations_add_is_guarded():
    """D81. 마이그레이션의 `CREATE INDEX`·`ADD COLUMN` 은 카탈로그를 보는 DO 블록 안에만 있다.

    `IF NOT EXISTS` 만 단 문장은 이미 있어도 표 락을 청한다 — 열린 읽기 트랜잭션 뒤에서 재기동 러너가
    무관한 `search_events` 를 19.9초 세웠다(2026-12-18 감사 실측). 새 파일이 맨 문장을 쓰면 여기서 운다.
    """
    assert unguarded_ddl(migration_sql()) == []


def test_a_guard_parses_to_the_same_schema_as_the_bare_statement():
    bare = "CREATE TABLE t (a int);\nCREATE INDEX IF NOT EXISTS t_a ON t (a);\nALTER TABLE t ADD COLUMN IF NOT EXISTS b int;\n"
    guarded = (
        "CREATE TABLE t (a int);\n"
        "DO $$\nBEGIN\n  IF to_regclass('public.t_a') IS NULL THEN\n    CREATE INDEX IF NOT EXISTS t_a ON t (a);\n"
        "  END IF;\nEND\n$$;\n"
        "DO $$\nBEGIN\n  IF NOT EXISTS (SELECT FROM pg_attribute WHERE attrelid = 'public.t'::regclass\n"
        "                 AND attname = 'b' AND NOT attisdropped) THEN\n"
        "    ALTER TABLE t ADD COLUMN IF NOT EXISTS b int;\n  END IF;\nEND\n$$;\n"
    )
    assert parse_schema(guarded) == parse_schema(bare)
    assert unguarded_ddl(bare) == ["CREATE INDEX IF NOT EXISTS t_a ON t (a)", "ALTER TABLE t ADD COLUMN IF NOT EXISTS b int"]
    assert unguarded_ddl(guarded) == []


@pytest.mark.parametrize(
    "guard",
    [
        # 찾는 인덱스가 다르다 — 그 이름이 없으면 매번 락을 청하고, 있으면 이 인덱스를 영영 만들지 않는다
        "DO $$ BEGIN IF to_regclass('public.t_b') IS NULL THEN CREATE INDEX t_a ON t (a); END IF; END $$;",
        # 찾는 컬럼이 다르다
        "DO $$ BEGIN IF NOT EXISTS (SELECT FROM pg_attribute WHERE attrelid = 'public.t'::regclass "
        "AND attname = 'c' AND NOT attisdropped) THEN ALTER TABLE t ADD COLUMN b int; END IF; END $$;",
        # 찾는 표가 다르다
        "DO $$ BEGIN IF NOT EXISTS (SELECT FROM pg_attribute WHERE attrelid = 'public.u'::regclass "
        "AND attname = 'b' AND NOT attisdropped) THEN ALTER TABLE t ADD COLUMN b int; END IF; END $$;",
    ],
)
def test_a_guard_that_names_something_else_stops_the_parser(guard):
    with pytest.raises(AssertionError, match="다르다"):
        parse_schema("CREATE TABLE t (a int);\nCREATE TABLE u (a int);\n" + guard)


@pytest.mark.parametrize(
    "body",
    [
        # 없을 때가 아니라 있을 때 만든다
        "DO $$ BEGIN IF to_regclass('public.t_a') IS NOT NULL THEN CREATE INDEX t_a ON t (a); END IF; END $$;",
        # `NOT attisdropped` 가 빠진 꼴 — 꼴을 하나로 묶는다. 지운 컬럼은 이름이 `........pg.dropped.N........` 로 바뀌어
        # 이 조건만으로도 겹치지 않지만(PG16 실측), 꼴이 둘이면 파서가 읽는 범위가 넓어진다
        "DO $$ BEGIN IF NOT EXISTS (SELECT FROM pg_attribute WHERE attrelid = 'public.t'::regclass "
        "AND attname = 'b') THEN ALTER TABLE t ADD COLUMN b int; END IF; END $$;",
        # 가드 안에 문장이 둘
        "DO $$ BEGIN IF to_regclass('public.t_a') IS NULL THEN CREATE INDEX t_a ON t (a); CREATE INDEX t_b ON t (a); "
        "END IF; END $$;",
    ],
)
def test_a_body_that_is_not_the_guard_is_an_unknown_statement(body):
    with pytest.raises(AssertionError):
        parse_schema("CREATE TABLE t (a int);\n" + body)
