"""D17 마이그레이션 러너 검증.

DB 가 필요 없는 검사(discover)와 필요한 검사(apply/스키마)를 나눈다.
DB 가 없으면 skip 하되 이유를 남긴다 — 조용한 skip 은 "통과했다" 는 착각을 만든다.
"""

from __future__ import annotations

import os
import re
import threading
import time

import psycopg
import pytest

from sillok import migrations

from dbcheck import DSN, needs_db


def _migration_text(name: str) -> str:
    """러너가 실제로 먹는 파일을 읽는다. 사본을 만들지 않는다."""
    return (migrations.DEFAULT_MIGRATIONS_DIR / name).read_text(encoding="utf-8")


TABLES = [
    "kb_documents",
    "kb_chunks",
    "kb_events",
    "kb_ingest_runs",
    "kb_query_logs",
]


# --- DB 없이 --------------------------------------------------------------


def test_discover_orders_by_version():
    found = migrations.discover()
    assert [m.version for m in found] == sorted(m.version for m in found)
    assert [m.name for m in found] == [
        "001_extensions.sql",
        "002_schema.sql",
        "003_ingest_counters.sql",
        "004_event_tsv.sql",
        "005_query_log_index.sql",
        "006_rules_version.sql",
        "007_service_role.sql",
        "008_schema_stamp.sql",
        "009_ingest_failures.sql",
        "010_ingest_origin.sql",
    ]


def test_extensions_run_before_schema():
    """vector 확장 없이 vector(1536) 컬럼을 만들 수 없다. 순서가 계약이다."""
    names = [m.name for m in migrations.discover()]
    assert names.index("001_extensions.sql") < names.index("002_schema.sql")


def test_missing_directory_is_an_error(tmp_path):
    with pytest.raises(FileNotFoundError):
        migrations.discover(tmp_path / "없음")


def test_empty_directory_is_an_error(tmp_path):
    with pytest.raises(FileNotFoundError):
        migrations.discover(tmp_path)


def test_bad_filename_is_not_skipped_silently(tmp_path):
    (tmp_path / "001_ok.sql").write_text("SELECT 1;", encoding="utf-8", newline="\n")
    (tmp_path / "schema.sql").write_text("SELECT 1;", encoding="utf-8", newline="\n")
    with pytest.raises(ValueError, match="규약"):
        migrations.discover(tmp_path)


@pytest.mark.parametrize("stray", ["002_b.SQL", "002_b.psql", "002_b.sql.bak", "README.md", "002_b"])
def test_a_file_with_another_suffix_is_not_skipped_silently(tmp_path, stray):
    """감사 F064 — 접미사가 `.sql` 이 아니면 규약 검사에 닿기도 전에 건너뛰었다.

    `002_b.SQL` 을 넣은 사람은 그것이 적용됐다고 믿는다. 러너는 성공을 보고하고 아무것도 하지 않았다.
    """
    (tmp_path / "001_ok.sql").write_text("SELECT 1;", encoding="utf-8", newline="\n")
    (tmp_path / stray).write_text("SELECT 1;", encoding="utf-8", newline="\n")
    with pytest.raises(ValueError, match="규약"):
        migrations.discover(tmp_path)


def test_hidden_files_and_directories_are_not_migrations(tmp_path):
    """숨은 파일(`.DS_Store` 같은 운영체제 부산물)과 디렉터리는 마이그레이션 이름을 가질 수 없다 — 이름으로 뺀다."""
    (tmp_path / "001_ok.sql").write_text("SELECT 1;", encoding="utf-8", newline="\n")
    (tmp_path / ".DS_Store").write_bytes(b"\x00")
    (tmp_path / "002_dir.sql").mkdir()
    assert [m.name for m in migrations.discover(tmp_path)] == ["001_ok.sql"]


@pytest.mark.skipif(os.name == "nt", reason="윈도는 개행이 든 파일 이름을 못 만든다")
def test_a_name_with_a_trailing_newline_is_not_a_migration(tmp_path):
    """`$` 는 끝의 개행 하나 앞에서도 맞아 `002_b.sql<LF>` 가 2번으로 적용됐다 (2026-12-09 리뷰)."""
    (tmp_path / "001_ok.sql").write_text("SELECT 1;", encoding="utf-8", newline="\n")
    (tmp_path / "002_b.sql\n").write_text("SELECT 1;", encoding="utf-8", newline="\n")
    with pytest.raises(ValueError, match="규약"):
        migrations.discover(tmp_path)


def test_a_version_in_non_ascii_digits_is_not_a_migration(tmp_path):
    """전각 숫자도 `\\d` 에는 숫자다 — 규약 밖 이름이 3번으로 적용됐다 (2026-12-09 리뷰)."""
    (tmp_path / "001_ok.sql").write_text("SELECT 1;", encoding="utf-8", newline="\n")
    (tmp_path / "\uff10\uff10\uff13_x.sql").write_text("SELECT 1;", encoding="utf-8", newline="\n")
    with pytest.raises(ValueError, match="규약"):
        migrations.discover(tmp_path)


def test_windows_byproducts_stop_the_runner(tmp_path):
    """`desktop.ini`·`Thumbs.db` 는 점으로 시작하지 않는다 — 이름 목록으로 숨기지 않고 멈춘다 (docstring 이 그렇게 적는다)."""
    (tmp_path / "001_ok.sql").write_text("SELECT 1;", encoding="utf-8", newline="\n")
    (tmp_path / "desktop.ini").write_text("[x]", encoding="utf-8", newline="\n")
    with pytest.raises(ValueError, match="desktop.ini"):
        migrations.discover(tmp_path)


def test_duplicate_version_is_an_error(tmp_path):
    (tmp_path / "001_a.sql").write_text("SELECT 1;", encoding="utf-8", newline="\n")
    (tmp_path / "001_b.sql").write_text("SELECT 1;", encoding="utf-8", newline="\n")
    with pytest.raises(ValueError, match="겹친다"):
        migrations.discover(tmp_path)


@pytest.mark.parametrize(
    ("dsn", "password"),
    [
        ("postgresql://sillok:secret@127.0.0.1:5432/sillok", "secret"),
        # 암호에 @ 나 : 가 들어간 경우. 검사 문자열도 그 암호여야 한다 —
        # 'secret' 을 찾으면 실제로 샜을 때도 통과한다.
        ("postgresql://sillok:p@ss@127.0.0.1:5432/sillok", "p@ss"),
        ("postgresql://sillok:pa:ss@127.0.0.1:5432/sillok", "pa:ss"),
        ("postgresql://sillok:secret@[::1]:5432/sillok", "secret"),
        ("postgresql://sillok:secret@127.0.0.1:5432/sillok?sslmode=require", "secret"),
        # libpq 는 URI 말고 아래 형태도 받는다. 여기서 새면 오류 로그에 암호가 남는다.
        ("postgresql://sillok@127.0.0.1:5432/sillok?password=secret", "secret"),
        ("postgresql://localhost/sillok?user=sillok&password=secret", "secret"),
        ("postgresql://h/db?password=one&password=two", "two"),
        ("postgresql://h/db?Password=MixedCase", "MixedCase"),
        ("host=127.0.0.1 port=5432 user=sillok password=secret dbname=sillok", "secret"),
        ("host=127.0.0.1 user=sillok password='se cret' dbname=sillok", "se cret"),
        # 2026-09-27 감사 F061 이 잰 모양들. 첫 '/' 로 authority 를 끊으면 암호의 날것 '/' 뒤가 나갔다.
        ("postgresql://sillok:pa/SeCrEt@127.0.0.1:5432/sillok", "SeCrEt"),
        # 값 안의 '://' 가 URI 규칙을 속였다 — 키워드 규칙이 아예 돌지 않았다.
        ("postgresql://u:sec://SeCrEt@h/db", "SeCrEt"),
        ("host=h user=u password=sec://SeCrEt dbname=db", "SeCrEt"),
        ("host=h password=http://SeCrEt@evil dbname=db", "SeCrEt"),
        # sslpassword 도 비밀이다.
        ("postgresql://u@h/db?sslpassword=SeCrEt", "SeCrEt"),
        ("host=h sslpassword=SeCrEt", "SeCrEt"),
        # 큰따옴표는 libpq 의 인용이 아니지만 사람이 그렇게 쓰면 뒷조각이 샜다.
        ('host=h password="Se CrEt" dbname=db', "CrEt"),
        # _clip 이 산문을 넘긴다 — 두 번째 URL·두 번째 DSN 도 가린다.
        ("failed https://api.openai.com/v1 then postgresql://u:SeCrEt@h/db", "SeCrEt"),
        ("a postgresql://u:SeCrEt@h/db b postgresql://v:OtHeR@h2/db", "OtHeR"),
        # 리뷰가 잰 모양들 (2026-09-27). 암호 안의 `postgres://` 가 새 URI 로 읽혀 암호가 사용자 이름이 됐다.
        ("postgresql://u:postgres://SeCrEt@h/db", "SeCrEt"),
        ("postgresql://u:xpostgresql://SeCrEt@h/db", "SeCrEt"),
        # 질의 규칙이 먼저 돌면 암호 뒤의 `@` 를 삼켜 URI 규칙이 userinfo 를 못 찾았다.
        ("postgresql://u:SeCrEt?password=x@h/db", "SeCrEt"),
        ("postgresql://u:SeCrEt&password=1@h/db", "SeCrEt"),
        # 닫히지 않은 작은따옴표는 끝까지다. 큰따옴표는 libpq 의 인용이 아니다 — `"ab"SeCrEt` 는 한 값이다.
        ("host=h password='Se CrEt dbname=db", "CrEt"),
        ('host=h password="ab"SeCrEt dbname=x', "SeCrEt"),
        ('host=h password=""SeCrEt', "SeCrEt"),
        # 인용 없는 값의 `\ ` 는 공백이다. 질의 값의 `#` 은 조각이 아니다. 질의 키는 퍼센트 인코딩될 수 있다.
        ("host=h password=ab\\ SeCrEt", "SeCrEt"),
        ("postgresql://u@h/db?password=ab#SeCrEt", "SeCrEt"),
        ("postgresql://u@h/db?%70assword=SeCrEt", "SeCrEt"),
        # libpq 가 모르는 scheme 도 DSN 모양이다 (SQLAlchemy 형식).
        ("postgresql+psycopg://u:SeCrEt@127.0.0.1:1/db", "SeCrEt"),
    ],
)
def test_redact_never_leaks_the_password(dsn, password):
    assert password in dsn, "테스트 입력이 그 암호를 실제로 담고 있어야 한다"
    assert password not in migrations.redact_dsn(dsn)


def test_redaction_does_not_swallow_the_prose_after_a_dsn():
    """userinfo 는 공백에서 끝난다 — 예전에는 뒤의 산문 속 `@` 까지 지워 진단 문장이 사라졌다 (리뷰)."""
    text = "connection to postgresql://u:SeCrEt@h/db failed: mail admin@example.com"
    assert migrations.redact_dsn(text) == "connection to postgresql://u:***@h/db failed: mail admin@example.com"
    assert migrations.redact_dsn("postgresql://h:5432/db error: contact foo@bar") == (
        "postgresql://h:5432/db error: contact foo@bar"
    )


# 파싱에서 실패하는 DSN — 네트워크 없이 곧바로 드라이버가 구문 오류를 낸다.
# 그 문구는 DSN 조각(때로 URI 전체)을 따옴표로 되읊는다 (2026-09-27 감사 F061). (DSN, 새면 안 되는 조각)
MALFORMED = [
    ("postgresql://u:SeCrEt@[::1", "SeCrEt"),
    ("postgresql://u:SeCrEt@127.0.0.1:1/db?bogus=1", "SeCrEt"),
    ("postgresql://u:Se%ZZCrEt@127.0.0.1:1/db", "Se%ZZCrEt"),
    ("host=127.0.0.1 port=1 password=SeCrEt bogus", "SeCrEt"),
    # 닫히지 않은 따옴표 — 가리기가 libpq 와 갈라지는 자리라 DSN 자체를 싣지 않는다 (리뷰 실측).
    ("host=127.0.0.1 user=u password='correct horse SeCrEt dbname=db", "SeCrEt"),
    ("postgresql+psycopg://u:SeCrEt@127.0.0.1:1/db", "SeCrEt"),
]


@pytest.mark.parametrize(("dsn", "needle"), MALFORMED)
def test_a_malformed_dsn_fails_as_connection_failed_without_the_password(dsn, needle):
    """예전에는 `OperationalError` 만 잡아 구문 오류가 트레이스백째 올라가 암호를 실었다. 이제 DSN 도 싣지 않는다."""
    import traceback

    with pytest.raises(migrations.ConnectionFailed) as caught:
        migrations.apply(dsn)
    assert str(caught.value) == "DB 에 붙을 수 없다: DATABASE_URL 형식을 읽을 수 없다"
    assert needle not in "".join(traceback.format_exception(caught.value))


@pytest.mark.parametrize(("dsn", "needle"), MALFORMED)
def test_the_service_connection_does_not_echo_a_malformed_dsn(dsn, needle):
    """`sillok ingest` 는 러너를 거치지 않고 Service 로 붙는다. 형은 그대로 두고(D21 이 INTERNAL 로 접는다) 문구만 버린다."""
    import traceback

    import psycopg

    from sillok import service

    with pytest.raises(psycopg.ProgrammingError) as caught:
        service.connect(dsn)
    assert str(caught.value) == "DATABASE_URL 형식을 읽을 수 없다"
    assert needle not in "".join(traceback.format_exception(caught.value))


# libpq 는 userinfo 를 **첫 `@`** 에서 끊는다. 암호 `pa@SeCrEt` 의 나머지가 host 로 읽혀 드라이버 문구가
# `failed to resolve host 'SeCrEt@db'` 로 되읊었다 (리뷰 실측, 이미지 안에서). 문구는 DSN 모양이 아니다.
AT_DSN = "postgresql://sillok:pa@SeCrEt@db:5432/sillok"
AT_TEXT = "failed to resolve host 'SeCrEt@db': [Errno -2] Name or service not known"


def test_the_runner_scrubs_password_pieces_from_the_driver_text(monkeypatch):
    import traceback

    import psycopg

    def refuse(*a, **k):
        raise psycopg.OperationalError(AT_TEXT)

    monkeypatch.setattr(psycopg, "connect", refuse)
    with pytest.raises(migrations.ConnectionFailed) as caught:
        migrations.apply(AT_DSN)
    assert "SeCrEt" not in "".join(traceback.format_exception(caught.value))
    assert "failed to resolve host '***@db'" in str(caught.value)


def test_the_service_connection_scrubs_password_pieces_from_the_driver_text(monkeypatch):
    import traceback

    import psycopg

    from sillok import service

    def refuse(*a, **k):
        raise psycopg.OperationalError(AT_TEXT)

    monkeypatch.setattr(psycopg, "connect", refuse)
    # Service 는 자리를 놓는 연결 클래스로 붙는다 (D82) — 그 생성자도 가짜로 바꿔야 실제 이름 풀이에 닿지 않는다
    monkeypatch.setattr(service._Counted, "connect", staticmethod(refuse))
    with pytest.raises(service.Unavailable) as caught:
        service.connect(AT_DSN)
    assert "SeCrEt" not in "".join(traceback.format_exception(caught.value))
    assert caught.value.reason and "SeCrEt" not in caught.value.reason  # CLI 가 싣는 사유다 (D100)


def test_scrubbing_keeps_the_public_default_password():
    """D16 의 기본값 `sillok` 은 비밀이 아니다 — 사용자 이름과 같은 조각을 지우면 모든 낱말이 사라진다."""
    text = 'password authentication failed for user "sillok"'
    assert migrations.scrub_driver_text(text, "postgresql://sillok:sillok@db:5432/sillok") == text


def test_the_db_skip_reason_carries_no_password():
    """skip 사유는 `pytest -rs` 가 검사마다 찍는다. 예전에는 DSN 을 암호째 실었다 (감사 F023).
    접두 `Postgres 에 붙을 수 없다` 는 scripts/evidence-lib.mjs 가 찾는 판정 문자열이라 글자 그대로 둔다."""
    import dbcheck

    reason = dbcheck.skip_reason("postgresql://u:pa/SeCrEt@127.0.0.1:5432/db")
    assert "SeCrEt" not in reason
    assert reason.startswith("Postgres 에 붙을 수 없다: postgresql://u:***@127.0.0.1:5432/db")
    # 실제로 skipif 에 넘어가는 것은 상수다 — 함수만 보면 상수가 날것으로 돌아가도 초록이었다 (리뷰).
    assert dbcheck.SKIP_REASON == dbcheck.skip_reason(dbcheck.DSN)


@pytest.mark.parametrize(("dsn", "needle"), MALFORMED)
def test_a_malformed_migration_dsn_names_its_own_variable(dsn, needle):
    """D80. 러너의 DSN 이 `SILLOK_MIGRATION_DATABASE_URL` 에서 왔으면 문구가 그 이름을 댄다 — 엉뚱한 변수를 고치게 하지 않는다."""
    with pytest.raises(migrations.ConnectionFailed) as caught:
        migrations.apply(dsn, name="SILLOK_MIGRATION_DATABASE_URL")
    assert str(caught.value) == "DB 에 붙을 수 없다: SILLOK_MIGRATION_DATABASE_URL 형식을 읽을 수 없다"
    assert needle not in str(caught.value)


@pytest.mark.parametrize(("dsn", "needle"), MALFORMED)
def test_a_malformed_service_dsn_stops_before_the_owner_is_touched(dsn, needle):
    with pytest.raises(migrations.ConnectionFailed) as caught:
        migrations.grant_service("postgresql://owner:OwNeR@127.0.0.1:1/db", dsn)
    assert str(caught.value) == "DB 에 붙을 수 없다: DATABASE_URL 형식을 읽을 수 없다"
    assert needle not in str(caught.value)


@pytest.mark.parametrize("dsn", ["postgresql://127.0.0.1:1/db", "host=127.0.0.1 port=1 dbname=db password=SeCrEt"])
def test_a_service_dsn_without_a_user_is_refused_before_connecting(dsn):
    """사용자가 없으면 libpq 가 OS 사용자로 붙는다 — 어느 역할을 넣을지 모른다. 소유자에게 붙기 전에 멈춘다
    (닿을 수 없는 소유자 DSN 인데 `ConnectionFailed` 가 아니라 이 거절이다)."""
    with pytest.raises(migrations.RoleRefused, match="사용자가 없다") as caught:
        migrations.grant_service("postgresql://owner:OwNeR@127.0.0.1:1/db", dsn)
    assert "SeCrEt" not in str(caught.value) and "OwNeR" not in str(caught.value)


def test_redact_keeps_what_is_useful():
    out = migrations.redact_dsn("postgresql://sillok:secret@127.0.0.1:5432/sillok")
    assert out == "postgresql://sillok:***@127.0.0.1:5432/sillok"


def test_redact_leaves_passwordless_dsn_alone():
    dsn = "postgresql://db:5432/sillok"
    assert migrations.redact_dsn(dsn) == dsn


# --- 선언된 인덱스 파서 ----------------------------------------------------
#
# 왜 파서인가: 손으로 쓴 기대 목록은 **범위 밖이 조용히 썩는다.** 004 가
# kb_events_tsv 를 더했을 때 이 파일의 목록은 그대로였고, 그래서 그 인덱스가
# 사라져도 아무도 몰랐다. 기대 집합을 마이그레이션에서 유도하면 그 구멍이 닫힌다.
#
# 파싱하는 쪽은 **마이그레이션이지 docs/data-model.md 가 아니다.** 정본 DDL 은
# v1 이 만들지 않는 HNSW 를 CREATE INDEX 로 적어 두므로(D33), 그쪽을 기대 집합에
# 넣으면 test_hnsw_is_absent_in_v1 과 정면으로 부딪힌다. 이 검사가 묻는 것은
# "러너가 적용하는 파일이 선언한 인덱스가 살아 있는가" 하나다.
#
# 파서는 그 자체가 새 결함 표면이다 — 이 저장소는 검사 0개로 나간 게이트 파서에서
# 결함을 3건 냈다. 그래서 아래 파서 검사가 DB 검사보다 **먼저** 온다.

_COMMENT_BLOCK = re.compile(r"/\*.*?\*/", re.DOTALL)
_DOLLAR_BODY = re.compile(r"\$\$(.*?)\$\$", re.DOTALL)
_COMMENT_LINE = re.compile(r"--[^\n]*")
# D81. 카탈로그를 보고 없을 때만 만드는 DO 블록 — 이 꼴 하나만 선언으로 읽는다. 찾는 이름과 만드는 이름이 같아야 한다.
_GUARDED_INDEX = re.compile(
    r"DO\s+\$\$\s*BEGIN\s+IF\s+to_regclass\s*\(\s*'public\.(?P<guard>[a-z_][a-z0-9_]*)'\s*\)\s+IS\s+NULL\s+THEN\s+"
    r"(?P<stmt>CREATE\s+(?:UNIQUE\s+)?INDEX\s[^;$]*);\s*END\s+IF\s*;\s*END\s*\$\$",
    re.IGNORECASE,
)

# CREATE [UNIQUE] INDEX [CONCURRENTLY] [IF NOT EXISTS] <이름> ON <표> [USING <방법>]
_CREATE_INDEX = re.compile(
    r"CREATE\s+(?:UNIQUE\s+)?INDEX\s+"
    r"(?:CONCURRENTLY\s+)?(?:IF\s+NOT\s+EXISTS\s+)?"
    r"(?P<name>[^\s(;]+)\s+ON\s+(?P<rest>[^;]*)",
    re.IGNORECASE,
)


def strip_sql_comments(sql: str) -> str:
    """`--` 줄 주석과 `/* */` 블록 주석을 지운다.

    이 단계가 없으면 산문이 인덱스가 된다. 004 는 본문에
    `CREATE INDEX CONCURRENTLY 를 쓸 수 없다` 를 주석으로 적어 두었다.
    """
    return _COMMENT_LINE.sub("", _COMMENT_BLOCK.sub("", sql))


def indexes_in_stripped_sql(sql: str) -> dict[str, str]:
    """주석이 **이미 벗겨진** SQL 에서 인덱스 이름 -> 접근 방법을 뽑는다.

    벗기는 단계를 분리해 두는 것은 그 단계가 실제로 일하는지 검사가 보기 위해서다.
    """
    def unguard(m: re.Match) -> str:
        inner = _CREATE_INDEX.search(m.group("stmt"))
        if not inner or inner.group("name").rpartition(".")[2] != m.group("guard"):
            raise AssertionError(f"찾는 인덱스와 만드는 인덱스가 다르다: {m.group('guard')}")
        return m.group("stmt") + ";"

    sql = _GUARDED_INDEX.sub(unguard, sql)
    for body in _DOLLAR_BODY.findall(sql):
        if re.search(r"\bINDEX\b", body, re.IGNORECASE):
            # 달러 인용 안의 CREATE INDEX 는 선언이 아니다. 이 파서는 SQL 을 모르므로
            # 오탐한다. 조용히 틀리느니 여기서 멈춘다.
            raise AssertionError("달러 인용 안에 인덱스 문장이 있다 — 선언으로 읽지 않는다")
    sql = _DOLLAR_BODY.sub(" ", sql)
    if "$" in sql:
        # 닫히지 않았거나 태그가 붙은 달러 인용이다. D80 의 역할 만들기(`007`) 말고는 v1 에 없다.
        raise AssertionError("닫히지 않았거나 태그가 붙은 달러 인용이다")
    found: dict[str, str] = {}
    for m in _CREATE_INDEX.finditer(sql):
        name = m.group("name")
        rest = m.group("rest")
        if name.startswith('"') or rest.lstrip().startswith('"'):
            raise AssertionError(f"따옴표 식별자는 v1 에 없다: {name}")
        # `public.kb_x` 로 선언해도 카탈로그의 relname 은 `kb_x` 다.
        # 떼지 않으면 다음 마이그레이션이 스키마를 붙이는 순간 **거짓 붉은불**이 난다.
        name = name.rpartition(".")[2]
        if re.search(r"\bWHERE\b", rest, re.IGNORECASE):
            raise AssertionError(f"부분 인덱스는 v1 에 없다: {name}")
        using = re.search(r"\bUSING\s+(?P<am>\w+)", rest, re.IGNORECASE)
        method = using.group("am").lower() if using else "btree"
        if name in found:
            raise AssertionError(f"같은 인덱스 이름이 두 번 선언됐다: {name}")
        found[name] = method
    return found


def declared_indexes(sql: str) -> dict[str, str]:
    return indexes_in_stripped_sql(strip_sql_comments(sql))


def declared_indexes_in_dir(directory=None) -> dict[str, str]:
    """러너가 적용하는 파일 전체가 선언한 인덱스.

    discover() 를 쓰는 것은 러너가 실제로 먹는 목록과 갈라지지 않기 위해서다 —
    디렉터리를 따로 훑으면 그 순간 두 번째 목록이 생긴다.
    """
    merged: dict[str, str] = {}
    for m in migrations.discover(directory):
        for name, method in declared_indexes(m.path.read_text(encoding="utf-8")).items():
            if name in merged:
                raise AssertionError(f"같은 인덱스 이름이 두 파일에 있다: {name}")
            merged[name] = method
    return merged


def test_parser_reads_002():
    got = declared_indexes(_migration_text("002_schema.sql"))
    assert got == {
        "kb_events_project_time": "btree",
        "kb_events_filter": "btree",
        "kb_chunks_tsv": "gin",
        "kb_docs_lookup": "btree",
    }


def test_parser_reads_004():
    """004 는 본문 주석에 `CREATE INDEX CONCURRENTLY` 라는 산문을 갖는다."""
    assert declared_indexes(_migration_text("004_event_tsv.sql")) == {
        "kb_events_tsv": "gin"
    }


def test_parser_reads_005():
    assert declared_indexes(_migration_text("005_query_log_index.sql")) == {
        "kb_query_logs_project_time": "btree"
    }


@pytest.mark.parametrize(
    "sql",
    [
        "-- CREATE INDEX CONCURRENTLY 를 쓸 수 없다 — 러너는 한 트랜잭션이다 (D32).",
        "-- CREATE INDEX IF NOT EXISTS ghost ON t (c);",
        "/* CREATE INDEX ghost ON t (c); */",
    ],
)
def test_commented_out_index_is_not_declared(sql):
    assert declared_indexes(sql) == {}


def test_if_not_exists_is_not_part_of_the_name():
    assert declared_indexes("CREATE INDEX IF NOT EXISTS x ON t (c);") == {"x": "btree"}


def test_concurrently_is_not_part_of_the_name():
    assert declared_indexes("CREATE INDEX CONCURRENTLY x ON t (c);") == {"x": "btree"}


def test_the_comment_step_is_what_keeps_prose_out():
    """주입: 주석을 벗기는 단계를 끄면 주석 속 산문이 인덱스가 된다.

    이 케이스가 없으면 strip_sql_comments 를 지워도 위 검사들이 초록일 수 있다 —
    그 단계가 실제로 일하고 있음을 여기서만 볼 수 있다.
    """
    commented = "-- CREATE INDEX IF NOT EXISTS ghost ON t (c);"
    assert declared_indexes(commented) == {}
    assert indexes_in_stripped_sql(commented) == {"ghost": "btree"}


def test_partial_index_is_rejected_not_skipped():
    with pytest.raises(AssertionError, match="부분 인덱스"):
        declared_indexes("CREATE INDEX x ON t (c) WHERE c IS NOT NULL;")


def test_quoted_identifier_is_rejected_not_skipped():
    with pytest.raises(AssertionError, match="따옴표 식별자"):
        declared_indexes('CREATE INDEX "X" ON t (c);')


def test_schema_qualified_name_matches_the_catalog():
    """`public.kb_x` 로 선언해도 pg_class.relname 은 `kb_x` 다.

    떼지 않으면 닫힌 집합 대조가 **무관한 이유로** 붉어진다 — 인덱스는 살아 있는데
    이름이 달라서 양쪽이 안 맞는 것이고, 그 붉은불은 진짜 결함을 가린다.
    """
    assert declared_indexes("CREATE INDEX public.kb_x ON public.kb_t (c);") == {
        "kb_x": "btree"
    }


def test_dollar_quoting_is_rejected_not_guessed():
    """이 파서는 SQL 을 모른다. D81 의 가드 꼴 밖의 달러 인용 안 CREATE INDEX 는 선언이 아니다."""
    with pytest.raises(AssertionError, match="달러 인용"):
        declared_indexes("DO $$ BEGIN CREATE INDEX ghost ON t (c); END $$;")
    # 가드 꼴인데 조건이 다르면(없을 때가 아니라 있을 때 만든다) 가드가 아니다
    with pytest.raises(AssertionError, match="달러 인용"):
        declared_indexes("DO $$ BEGIN IF to_regclass('public.x') IS NOT NULL THEN CREATE INDEX x ON t (c); END IF; END $$;")


def test_a_guarded_index_is_declared_and_its_guard_must_name_it():
    """D81. 카탈로그를 보고 없을 때만 만드는 꼴은 선언이다. 찾는 이름이 다르면 영영 건너뛰거나 매번 락을 청한다 — 멈춘다."""
    guarded = "DO $$\nBEGIN\n  IF to_regclass('public.x') IS NULL THEN\n    CREATE INDEX IF NOT EXISTS x ON t USING gin (c);\n  END IF;\nEND\n$$;"
    assert declared_indexes(guarded) == {"x": "gin"}
    with pytest.raises(AssertionError, match="다르다"):
        declared_indexes(guarded.replace("'public.x'", "'public.y'"))


def test_a_dollar_body_without_an_index_is_not_a_declaration():
    """D80 의 `007` 은 DO 블록으로 역할을 만든다. 인덱스 문장이 없는 본문은 지나가고, 닫히지 않은 인용은 멈춘다."""
    assert declared_indexes(_migration_text("007_service_role.sql")) == {}
    assert declared_indexes("DO $$ BEGIN NULL; END $$;\nCREATE INDEX x ON t (c);") == {"x": "btree"}
    for broken in ("DO $$ BEGIN NULL; END;", "DO $x$ BEGIN NULL; END $x$;"):
        with pytest.raises(AssertionError, match="달러 인용"):
            declared_indexes(broken)


def test_duplicate_index_name_is_rejected():
    with pytest.raises(AssertionError, match="두 번 선언"):
        declared_indexes("CREATE INDEX x ON t (a); CREATE INDEX x ON t (b);")


def test_directory_walk_finds_every_declared_index():
    """러너가 먹는 파일 전체에서 여섯이 나온다. 하나라도 빠지면 대조가 공허해진다."""
    assert set(declared_indexes_in_dir()) == {
        "kb_events_project_time",
        "kb_events_filter",
        "kb_chunks_tsv",
        "kb_docs_lookup",
        "kb_events_tsv",
        "kb_query_logs_project_time",
    }


# --- DB 필요 --------------------------------------------------------------


# skip 장치는 tests/dbcheck.py 가 소유한다. 두 곳에 두면 사유 문구가 갈라진다.


@pytest.fixture(scope="module")
def applied():
    return migrations.apply(DSN)


@pytest.fixture
def conn():
    """데이터 단언용. 커밋하지 않고 롤백한다.

    psycopg 의 connect() 컨텍스트는 정상 종료 시 commit 한다. 그래서 rollback 이
    반드시 먼저 돌아야 한다 — 테스트가 실패해도 돌도록 finally 에 둔다.
    테스트가 스스로 commit 하면 이 장치는 막지 못한다. 테스트에서 commit 하지 않는다.
    """
    with psycopg.connect(DSN) as c:
        try:
            yield c
        finally:
            c.rollback()


@needs_db
def test_apply_returns_what_it_applied(applied):
    assert [m.name for m in applied] == [
        "001_extensions.sql",
        "002_schema.sql",
        "003_ingest_counters.sql",
        "004_event_tsv.sql",
        "005_query_log_index.sql",
        "006_rules_version.sql",
        "007_service_role.sql",
        "008_schema_stamp.sql",
        "009_ingest_failures.sql",
        "010_ingest_origin.sql",
    ]


@needs_db
def test_apply_is_idempotent(applied):
    """D17: 재기동이 안전해야 한다. 두 번째 적용이 실패하면 안 된다."""
    again = migrations.apply(DSN)
    assert [m.name for m in again] == [m.name for m in applied]


@needs_db
def test_extensions_installed(applied, conn):
    rows = conn.execute(
        "SELECT extname FROM pg_extension WHERE extname = ANY(%s)",
        (["vector", "pg_trgm"],),
    ).fetchall()
    assert sorted(r[0] for r in rows) == ["pg_trgm", "vector"]


@needs_db
@pytest.mark.parametrize("table", TABLES)
def test_table_exists(applied, conn, table):
    row = conn.execute("SELECT to_regclass(%s)", (table,)).fetchone()
    assert row[0] is not None, f"{table} 이 없다"


@needs_db
def test_embedding_is_vector_1536(applied, conn):
    """D2 의 차원이 DDL 에 박혀 있다. 모델을 바꾸면 스키마가 따라온다."""
    for table in ("kb_chunks", "kb_events"):
        row = conn.execute(
            """
            SELECT format_type(a.atttypid, a.atttypmod)
            FROM pg_attribute a
            WHERE a.attrelid = %s::regclass AND a.attname = 'embedding'
            """,
            (table,),
        ).fetchone()
        assert row[0] == "vector(1536)", f"{table}.embedding = {row[0]}"


@needs_db
def test_tsv_is_generated_and_populated(applied, conn):
    """키가 없어도 키워드 검색이 되려면 tsv 가 실제로 채워져야 한다 (D2)."""
    doc_id = conn.execute(
        """
        INSERT INTO kb_documents (project, path, content_hash)
        VALUES ('t_smoke', 'docs/plan.md', 'h1') RETURNING id
        """
    ).fetchone()[0]
    row = conn.execute(
        """
        INSERT INTO kb_chunks (document_id, chunk_idx, heading_path, content)
        VALUES (%s, 0, '작업 순서', 'Compose 로 Postgres 를 띄운다')
        RETURNING tsv::text, length(tsv::text)
        """,
        (doc_id,),
    ).fetchone()
    assert row[1] > 0, "tsv 가 비어 있다"
    tsv = row[0].lower()
    # D14: 구성은 simple. 영어는 소문자화만 되고 어간 추출은 없다.
    assert "compose" in tsv
    # simple 은 한국어를 형태소로 쪼개지 않으므로 어절이 그대로 남는다.
    # english 구성이었다면 'postgres' 로 어간이 잘려 아래가 깨진다.
    assert "postgres" in tsv
    assert "를" in tsv
    # heading_path 도 tsv 에 들어가야 한다 — 생성식에 coalesce(heading_path,'') 가 있다.
    assert "작업" in tsv


@needs_db
def test_chunks_cascade_with_document(applied, conn):
    """문서를 지우면 청크가 따라 지워진다 (FK ON DELETE CASCADE).

    재색인이 (project, repo, path) 단위로 도는 전제가 이 제약이다.
    """
    doc_id = conn.execute(
        """
        INSERT INTO kb_documents (project, path, content_hash)
        VALUES ('t_smoke', 'docs/spec.md', 'h2') RETURNING id
        """
    ).fetchone()[0]
    conn.execute(
        "INSERT INTO kb_chunks (document_id, chunk_idx, content) VALUES (%s, 0, 'x')",
        (doc_id,),
    )
    conn.execute("DELETE FROM kb_documents WHERE id = %s", (doc_id,))
    left = conn.execute(
        "SELECT count(*) FROM kb_chunks WHERE document_id = %s", (doc_id,)
    ).fetchone()[0]
    assert left == 0


# UNIQUE 제약이 만드는 인덱스. 재색인 upsert 와 청크 교체가 이것에 기댄다.
# CREATE INDEX 가 아니라 CREATE TABLE 이 만들므로 파서가 유도하지 못한다 —
# 여기만 손으로 둔다. CREATE TABLE 까지 파싱하면 이번 구멍과 무관한 표면이 열린다.
# PRIMARY KEY 의 `_pkey` 는 넣지 않는다. 표가 있는 한 항상 있다.
CONSTRAINT_INDEXES = {
    "kb_documents_project_repo_path_key",
    "kb_chunks_document_id_chunk_idx_key",
}


@needs_db
def test_live_indexes_are_exactly_what_migrations_declare(applied, conn):
    """산 DB 와 마이그레이션이 **양쪽 다** 같은 집합인지 본다.

    존재만 보면 두 방향으로 썩는다.
      - 파일에만 있고 DB 에 없다 = 마이그레이션이 안 돌았다
      - DB 에만 있고 파일에 없다 = 손으로 만든 인덱스가 공유 볼륨(D55)에 남았다.
        이쪽은 CREATE INDEX 줄을 지워도 조용히 통과하게 만든다.

    접근 방법까지 보는 것은 test_hnsw_is_absent_in_v1 과 같은 이유다 — 이름만 보면
    gin 이어야 할 kb_events_tsv 가 btree 로 살아 있어도 초록이다.
    """
    declared = declared_indexes_in_dir()
    rows = conn.execute(
        """
        SELECT c.relname, am.amname
        FROM pg_class c
        JOIN pg_am am ON am.oid = c.relam
        JOIN pg_namespace n ON n.oid = c.relnamespace
        JOIN pg_index i ON i.indexrelid = c.oid
        JOIN pg_class t ON t.oid = i.indrelid
        WHERE c.relkind = 'i'
          AND n.nspname = 'public'
          AND t.relname ~ '^kb_'
          AND c.relname !~ '_pkey$'
        """
    ).fetchall()
    live = {name: method for name, method in rows}

    assert set(live) == set(declared) | CONSTRAINT_INDEXES
    # 제약이 만드는 둘은 접근 방법을 단언하지 않는다. Postgres 가 정한다.
    assert {n: live[n] for n in declared} == declared


@needs_db
def test_a_failing_migration_names_its_file_and_rolls_back_only_that_file(tmp_path):
    """파일 하나가 트랜잭션 하나다 (D17) — 실패한 파일만 롤백되고 앞 파일은 남는다. 예외는 `MigrationFailed` 이고
    파일 이름과 드라이버 문구이며 DSN 의 암호는 없다. 락을 잡은 트랜잭션을 커밋하지 않으면 파일마다의 트랜잭션이
    저장점이 되어 앞 파일까지 사라졌다(리뷰 2판 변이) — 그래서 앞 파일이 표를 만든다."""
    (tmp_path / "001_ok.sql").write_text("CREATE TABLE t_mig_survivor (id int);", encoding="utf-8", newline="\n")
    (tmp_path / "002_bad.sql").write_text("SELEC 1;", encoding="utf-8", newline="\n")
    try:
        with pytest.raises(migrations.MigrationFailed) as caught:
            migrations.apply(DSN, tmp_path)
        with psycopg.connect(DSN) as conn:
            assert conn.execute("SELECT to_regclass('t_mig_survivor') IS NOT NULL").fetchone()[0]
    finally:
        with psycopg.connect(DSN, autocommit=True) as conn:
            conn.execute("DROP TABLE IF EXISTS t_mig_survivor")
    message = str(caught.value)
    assert "002_bad.sql" in message and "syntax error" in message
    password = psycopg.conninfo.conninfo_to_dict(DSN).get("password")
    assert not password or password not in message


@needs_db
def test_document_identity_is_project_repo_path(applied, conn):
    """재색인 단위가 (project, repo, path) 라는 계약을 DB 가 강제하는지 본다."""
    conn.execute(
        """
        INSERT INTO kb_documents (project, path, content_hash)
        VALUES ('t_smoke', 'docs/dup.md', 'h1')
        """
    )
    with pytest.raises(psycopg.errors.UniqueViolation):
        conn.execute(
            """
            INSERT INTO kb_documents (project, path, content_hash)
            VALUES ('t_smoke', 'docs/dup.md', 'h2')
            """
        )


@needs_db
def test_hnsw_is_absent_in_v1(applied, conn):
    """data-model.md 와 plan.md §6 이 v1 에서 생략을 명시적으로 허용한다.

    이름이 아니라 접근 방법(pg_am)으로 본다. 이름으로만 보면
    kb_chunks_embedding_idx 같은 이름의 HNSW 인덱스를 놓친다.
    """
    rows = conn.execute(
        """
        SELECT c.relname
        FROM pg_class c
        JOIN pg_am am ON am.oid = c.relam
        WHERE c.relkind = 'i' AND am.amname = 'hnsw'
        """
    ).fetchall()
    assert rows == []


@needs_db
def test_ingest_run_counters_are_separate(applied, conn):
    """D30. 삭제를 files_changed 에 접으면 가장 파괴적인 동작이 원장에서 사라진다.

    003 이 더한 컬럼이다. 이 검사가 무는 것은 "003 이 돌았는데 컬럼이 없다" 하나다 —
    이미지가 낡아 003 을 못 본 것은 위의 discover·apply 이름 목록이 잡는다.
    공유 db_data 에 컬럼이 이미 있으면 이 단언만으로는 조용히 통과한다.
    """
    rows = conn.execute(
        """
        SELECT column_name FROM information_schema.columns
        WHERE table_name = 'kb_ingest_runs'
          AND column_name IN ('files_seen', 'files_changed', 'files_deleted')
        """
    ).fetchall()
    assert sorted(r[0] for r in rows) == ["files_changed", "files_deleted", "files_seen"]


@needs_db
def test_rules_version_is_not_null_with_default_zero(applied, conn):
    """D71. 006 이 더한 컬럼이다. 기본값 0 이 옛 행을 한 번 다시 만들게 한다."""
    row = conn.execute(
        """
        SELECT is_nullable, column_default, data_type FROM information_schema.columns
        WHERE table_name = 'kb_documents' AND column_name = 'rules_version'
        """
    ).fetchone()
    assert row == ("NO", "0", "integer")


def test_the_rules_migration_never_resets_the_version():
    """러너는 매 기동 모든 .sql 을 다시 돌린다 (D17). `UPDATE` 가 있으면 `serve` 마다 판이 0 으로 돌아가
    전량 재색인이 된다 — 006 은 `ADD COLUMN IF NOT EXISTS` 하나여야 한다."""
    sql = _migration_text("006_rules_version.sql")
    # D81 의 가드 안에 문장 하나다 — 가드 밖에도 안에도 `UPDATE` 가 없다.
    body = re.sub(r"\s+", " ", strip_sql_comments(sql)).strip()
    assert body == (
        "DO $$ BEGIN IF NOT EXISTS (SELECT FROM pg_attribute WHERE attrelid = 'public.kb_documents'::regclass "
        "AND attname = 'rules_version' AND NOT attisdropped) THEN "
        "ALTER TABLE kb_documents ADD COLUMN IF NOT EXISTS rules_version int NOT NULL DEFAULT 0; END IF; END $$;"
    )


@needs_db
def test_event_tsv_is_generated_from_four_fields(applied, conn):
    """D34. 네 필드를 전부 coalesce 로 감싼다 — 하나가 NULL 이면 tsv 가 통째로 NULL 이 된다.

    그러면 그 행은 어떤 질의에도 걸리지 않고 오류는 어디에도 없다.
    **이 검사는 감싸기만 본다** — 구분자·순서·더 붙은 필드는 못 본다. 식 전체를 글자로 맞추는 것은
    `tests/test_search_db.py` 의 `test_the_event_tsv_expression_matches_the_module_constant` 다 (감사 F073).
    """
    expr = conn.execute(
        """
        SELECT pg_get_expr(d.adbin, d.adrelid) AS e
        FROM pg_attrdef d JOIN pg_attribute a
          ON a.attrelid = d.adrelid AND a.attnum = d.adnum
        WHERE d.adrelid = 'kb_events'::regclass AND a.attname = 'tsv'
        """
    ).fetchone()[0]
    for field in ("title", "summary", "root_cause", "resolution"):
        assert f"COALESCE({field}" in expr, f"{field} 가 coalesce 로 감싸이지 않았다"
    assert "'simple'" in expr


@needs_db
def test_event_tsv_survives_a_null_field(applied, conn):
    """root_cause 가 NULL 인 이벤트도 title 의 낱말로 찾힌다."""
    conn.execute(
        "INSERT INTO kb_events (project, kind, title, summary, result, occurred_at)"
        " VALUES ('t_mig_tsv', 'failure', '락 경쟁', '요약', 'failure', now())"
    )
    got = conn.execute(
        "SELECT count(*) FROM kb_events"
        " WHERE project = 't_mig_tsv' AND tsv @@ websearch_to_tsquery('simple', '락')"
    ).fetchone()[0]
    assert got == 1


@needs_db
def test_no_trgm_index_exists(applied, conn):
    """D34. pg_trgm 은 v1 미사용이다. 확장 설치만 보는 검사의 짝이다."""
    rows = conn.execute(
        """
        SELECT c.relname FROM pg_index i
        JOIN pg_class c ON c.oid = i.indexrelid
        JOIN pg_opclass o ON o.oid = ANY(i.indclass)
        WHERE o.opcname IN ('gin_trgm_ops', 'gist_trgm_ops')
        """
    ).fetchall()
    assert rows == []


# --- D81 재실행은 표 락을 잡지 않고, 처음 적용은 오래 세우지 않는다 ---------------------------


@needs_db
@pytest.mark.parametrize("mode", ["ACCESS SHARE", "ROW EXCLUSIVE"])
def test_a_rerun_takes_no_table_lock_behind_open_transactions(applied, mode):
    """D81. 이미 적용된 DB 에서 러너를 다시 돌리는 동안 원장 표마다 열린 읽기(ACCESS SHARE)·쓰기(ROW EXCLUSIVE)가 있어도
    기다리지 않는다 — 가드가 빠진 문장은 락을 청해 시한(`LOCK_TIMEOUT_MS`)에 `MigrationFailed` 로 운다.
    가드 전에는 `ADD COLUMN IF NOT EXISTS` 가 읽기 뒤에, `CREATE INDEX IF NOT EXISTS` 가 쓰기 뒤에 섰다 (2026-12-18 실측).
    두 모드는 DML 과 겹치지 않아 검사 DB(제품과 같다, D55)의 `api` 를 세우지 않는다 — 가드가 빠진 회귀 때만 시한만큼 선다."""
    with psycopg.connect(DSN) as holder:
        holder.execute(f"LOCK {', '.join(TABLES)} IN {mode} MODE")
        try:
            started = time.monotonic()
            migrations.apply(DSN)
            assert time.monotonic() - started < migrations.LOCK_TIMEOUT_MS / 1000
        finally:
            holder.rollback()


@needs_db
def test_a_first_apply_behind_an_open_transaction_stops_at_the_lock_timeout(applied, tmp_path, monkeypatch):
    """D81. 락이 필요한 처음 적용은 열린 트랜잭션 뒤에서 시한만큼만 기다리고 파일 이름과 함께 멈춘다 — 그 뒤에
    그 표의 질의가 줄을 서는 시간이 그 시한을 넘지 않는다. 시한이 없으면 아래 holder 가 놓을 때까지 기다렸다 통과한다.

    원장 표를 강한 락으로 잠그지 않는다 — 검사 DB 는 제품과 같은 DB 라(D55) 그러면 살아 있는 `api` 가 함께 선다.
    트랜잭션 advisory 락도 `lock_timeout` 에 걸리므로 표 락 대신 그것으로 잰다 (D80 의 키와 다른 키)."""
    monkeypatch.setattr(migrations, "LOCK_TIMEOUT_MS", 300)
    key = migrations.MIGRATION_LOCK_KEY + 1
    (tmp_path / "001_needs_a_lock.sql").write_text(f"SELECT pg_advisory_xact_lock({key});\n", encoding="utf-8", newline="\n")
    with psycopg.connect(DSN) as holder:
        holder.execute("SELECT pg_advisory_xact_lock(%s)", (key,))  # 쥔 채 트랜잭션을 열어 둔다
        release = threading.Timer(10, holder.rollback)  # 시한이 없으면 여기서 풀린다 — 무한히 매달리지 않게
        release.start()
        try:
            started = time.monotonic()
            with pytest.raises(migrations.MigrationFailed) as caught:
                migrations.apply(DSN, tmp_path)
            assert time.monotonic() - started < 5
        finally:
            release.cancel()
            holder.rollback()
    assert "001_needs_a_lock.sql" in str(caught.value)
    assert "lock timeout" in str(caught.value)


@needs_db
def test_the_lock_timeout_does_not_cut_the_wait_for_another_runner(applied, monkeypatch):
    """D80 그대로 — 러너끼리 줄 서는 advisory 락은 시한 없이 기다린다. 시한을 그 앞에 걸면 두 번째 러너가 끊긴다."""
    monkeypatch.setattr(migrations, "LOCK_TIMEOUT_MS", 200)
    with psycopg.connect(DSN, autocommit=True) as other:
        other.execute("SELECT pg_advisory_lock(%s)", (migrations.MIGRATION_LOCK_KEY,))
        unlock = threading.Timer(1.0, lambda: other.execute("SELECT pg_advisory_unlock(%s)", (migrations.MIGRATION_LOCK_KEY,)))
        unlock.start()
        try:
            started = time.monotonic()
            migrations.apply(DSN)
            assert time.monotonic() - started >= 0.9
        finally:
            unlock.join()  # 실패해도 락을 놓고 나서 연결을 닫는다 — 다음 검사의 러너가 매달리지 않게


def test_declared_grants_follow_grant_and_revoke_in_order(tmp_path):
    """D92 ④ — 나중 파일이 거둔 권한은 선언에서 빠진다. 더하기만 하던 판은 거둔 권한을 선언 안으로 보았다 (PR #168 1차 리뷰)."""
    (tmp_path / "001_a.sql").write_text(
        "GRANT SELECT, INSERT, DELETE ON kb_x TO sillok_service;\nGRANT USAGE ON SEQUENCE kb_x_id_seq TO sillok_service;\n",
        encoding="utf-8",
    )
    (tmp_path / "002_b.sql").write_text("REVOKE DELETE ON kb_x FROM sillok_service;\n", encoding="utf-8")
    assert migrations.declared_grants(tmp_path) == {
        "kb_x": frozenset({"SELECT", "INSERT"}),
        "kb_x_id_seq": frozenset({"USAGE"}),
    }
