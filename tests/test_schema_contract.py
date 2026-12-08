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

파서는 그 자체가 새 결함 표면이다(`test_migrations.py` 의 인덱스 파서와 같은 이유).
**모르는 문장은 건너뛰지 않고 멈춘다** — `DROP COLUMN` 을 못 읽고 지나가면 1 이 거짓 초록이 된다.
"""

from __future__ import annotations

import re
from pathlib import Path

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

_ENUM = re.compile(r"\s*([a-z_]+(?:\s*\|\s*[a-z_]+)+)")
_CREATE_TABLE = re.compile(r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?([a-z_][a-z0-9_]*)\s*\(", re.I)
_ADD_COLUMN = re.compile(
    r"ALTER\s+TABLE\s+([a-z_][a-z0-9_]*)\s+ADD\s+COLUMN\s+(?:IF\s+NOT\s+EXISTS\s+)?(.*)", re.I | re.S
)
_IGNORED = re.compile(r"CREATE\s+(?:EXTENSION|(?:UNIQUE\s+)?INDEX)\b", re.I)
_CONSTRAINT_HEADS = {"UNIQUE", "PRIMARY", "CHECK", "FOREIGN", "CONSTRAINT", "EXCLUDE"}
_IDENT = re.compile(r"[a-z_][a-z0-9_]*")


def scan(sql: str) -> tuple[str, list[tuple[int, str]]]:
    """주석을 떼어 낸다. 돌려주는 것은 (코드, [(코드 안의 자리, 주석 본문)]).

    따옴표 안의 `--`·`;` 는 주석·문장 끝이 아니다. 달러 인용과 따옴표 식별자는 v1 에 없으므로
    추측하지 않고 멈춘다.
    """
    if "$$" in sql:
        raise AssertionError("달러 인용은 v1 DDL 에 없다")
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
    out, start, quoted = [], 0, False
    for i, ch in enumerate(code):
        if ch == "'":
            quoted = not quoted  # `''` 는 두 번 뒤집혀 제자리다
        elif ch == ";" and not quoted:
            eol = code.find("\n", i)
            out.append((start, len(code) if eol == -1 else eol, code[start:i]))
            start = i + 1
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
    """공백만 접는다. 괄호·쉼표 양옆의 공백은 뜻이 없으므로 지운다 — `coalesce(a, '')` == `coalesce(a,'')`."""
    text = re.sub(r"\s+", " ", text).strip()
    return re.sub(r" ?([(),]) ?", r"\1", text)


def _column(text: str) -> tuple[str, str]:
    name, _, rest = text.partition(" ")
    if not _IDENT.fullmatch(name):
        raise AssertionError(f"컬럼 이름으로 읽을 수 없다: {text[:40]}")
    if not rest.strip():
        raise AssertionError(f"타입이 없는 컬럼: {name}")
    return name, norm(rest)


def parse_schema(sql: str) -> tuple[dict[str, dict], dict[tuple[str, str], frozenset[str]]]:
    """SQL 을 차례로 적용한 스키마와, 컬럼에 붙은 enum 주석.

    스키마는 `{표: {"columns": {이름: 정의}, "constraints": {정의}}}` 다. 컬럼 순서는 보지 않는다 —
    `ADD COLUMN` 은 끝에 붙으므로 정본의 자리와 다를 수 있다 (003 의 `files_deleted`).
    """
    code, comments = scan(sql)
    tables: dict[str, dict] = {}
    anchors: list[tuple[int, int, int, str, str | None]] = []  # (문장 시작, 끝, 자리, 표, 컬럼)
    for s, e, text in _statements(code):
        stripped = text.strip()
        head = s + len(text) - len(text.lstrip())
        if _IGNORED.match(stripped):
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
        raise AssertionError(f"모르는 문장이다 — 건너뛰지 않는다: {stripped[:60]}")

    enums: dict[tuple[str, str], frozenset[str]] = {}
    for at, body in comments:
        m = _ENUM.match(body)
        if not m:
            continue
        owners = [a for a in anchors if a[0] <= at <= a[1] and a[2] < at]
        if not owners or owners[-1][4] is None:
            raise AssertionError(f"컬럼에 붙지 않은 enum 주석: {body.strip()[:60]}")
        key = (owners[-1][3], owners[-1][4])
        if key in enums:
            raise AssertionError(f"한 컬럼에 enum 주석이 둘: {key}")
        enums[key] = frozenset(v.strip() for v in m.group(1).split("|"))
    return tables, enums


def sql_blocks(markdown: str) -> str:
    """```sql 펜스 안쪽만 잇는다. 산문의 `CREATE TABLE` 은 선언이 아니다."""
    return "\n".join(re.findall(r"^```sql[ \t]*\n(.*?)^```", markdown, re.S | re.M))


def migration_sql() -> str:
    return "\n".join(m.path.read_text(encoding="utf-8") for m in migrations.discover(MIGRATIONS))


def canonical_sql() -> str:
    return sql_blocks(DATA_MODEL.read_text(encoding="utf-8"))


# --- 파서 검사 — 아래 대조보다 먼저 온다 -------------------------------------------


SAMPLE = """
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


def test_parser_reads_columns_constraints_and_comments():
    tables, enums = parse_schema(SAMPLE)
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


def test_spacing_does_not_matter_but_a_token_does():
    tight = "CREATE TABLE t (g tsvector GENERATED ALWAYS AS (f(a, '')) STORED);"
    loose = "CREATE TABLE t (\n  g  tsvector GENERATED ALWAYS AS\n ( f( a ,'' ) )  STORED\n);"
    changed = "CREATE TABLE t (g tsvector GENERATED ALWAYS AS (f(b, '')) STORED);"
    assert parse_schema(tight)[0] == parse_schema(loose)[0]
    assert parse_schema(tight)[0] != parse_schema(changed)[0]


@pytest.mark.parametrize(
    "sql",
    [
        "CREATE TABLE t (a int);\nALTER TABLE t DROP COLUMN a;",
        "CREATE TABLE t (a int);\nALTER TABLE t RENAME COLUMN a TO b;",
        "CREATE TABLE t (a int);\nALTER TABLE t ALTER COLUMN a TYPE bigint;",
        "CREATE TABLE t (a int);\nDROP TABLE t;",
        "CREATE TABLE t (a int) PARTITION BY RANGE (a);",
        "CREATE TABLE t (a int)",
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


def test_prose_comments_are_not_enums():
    tables, enums = parse_schema(
        "CREATE TABLE t (\n  e vector(3),  -- text-embedding-3-small\n  f int  -- D49. 돌려준 행 수\n);"
    )
    assert set(tables["t"]["columns"]) == {"e", "f"} and enums == {}


def test_the_migrations_parse_to_the_five_tables():
    """공허하지 않음을 먼저 본다 — 두 쪽이 다 `{}` 면 아래 대조가 초록이다.

    `ADD COLUMN` 세 개가 실제로 자기 표에 붙었는지도 본다 (003·004·006).
    """
    tables, _ = parse_schema(migration_sql())
    assert set(tables) == {"kb_documents", "kb_chunks", "kb_events", "kb_ingest_runs", "kb_query_logs"}
    assert "files_deleted" in tables["kb_ingest_runs"]["columns"]
    assert tables["kb_events"]["columns"]["tsv"].startswith("tsvector GENERATED ALWAYS AS")
    assert tables["kb_documents"]["columns"]["rules_version"] == "int NOT NULL DEFAULT 0"


# --- 1. 정본 DDL == 마이그레이션 -------------------------------------------------------


@needs_repo_docs
def test_the_canonical_ddl_is_what_the_migrations_build():
    """data-model.md 의 표·컬럼 정의·표 제약이 마이그레이션을 차례로 적용한 것과 같다.

    인덱스는 여기서 보지 않는다 — 정본은 v1 이 만들지 않는 HNSW 를 적어 두고(D33),
    살아 있는 인덱스와 마이그레이션의 대조는 `test_migrations.py` 가 소유한다.
    """
    canonical, _ = parse_schema(canonical_sql())
    built, _ = parse_schema(migration_sql())
    assert set(canonical) == set(built)
    for name in canonical:
        assert canonical[name] == built[name], name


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
    tables, _ = parse_schema(migration_sql())
    declared = {t: {c: shape(d) for c, d in spec["columns"].items()} for t, spec in tables.items()}
    assert live == declared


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
    _, enums = parse_schema(canonical_sql())
    assert set(enums) == set(CODE_SETS), "enum 주석과 코드 집합의 자리가 다르다"
    for key, values in enums.items():
        assert values == CODE_SETS[key], key


def test_the_migration_enum_comments_are_the_code_sets():
    """마이그레이션에 남은 같은 주석도 사본이다. 있는 자리는 전부 코드와 같아야 한다."""
    _, enums = parse_schema(migration_sql())
    assert enums, "마이그레이션에서 enum 주석을 하나도 못 읽었다"
    for key, values in enums.items():
        assert key in CODE_SETS, key
        assert values == CODE_SETS[key], key
