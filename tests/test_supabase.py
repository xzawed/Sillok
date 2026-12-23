"""D93 · D95 — 공유 DB(Supabase)의 역할 이름과 인증서 검증. DB 없이 돈다.

DB 에 닿는 D94 는 `test_foreign_grants_db.py` 다. Supabase 에 실제로 붙는 실측은 PR 증거에 남긴다 — CI 에는 그 DB 가 없다.
"""

from __future__ import annotations

import base64
import contextlib
import hashlib
import os
import ssl

import psycopg
import pytest

from sillok import migrations, service

# Supabase Root 2021 CA 의 DER SHA-256. 연결이 보여 준 루트와 Supabase 가 배포하는 `prod-ca-2021.crt` 의 지문이 같았다
# (2026-12-21 실측, openssl s_client). 바꾸려면 D95 를 먼저 본다 — 지문이 바뀌었다는 것은 루트를 바꿨다는 뜻이다.
SUPABASE_ROOT_SHA256 = "807025ad50d4ed219d2c9c7d299c004f824eb00cf7f65afef607d07b72e6cafa"


def _der(pem: str) -> bytes:
    body = pem.split("-----BEGIN CERTIFICATE-----", 1)[1].split("-----END CERTIFICATE-----", 1)[0]
    return base64.b64decode("".join(body.split()))


def test_bundled_root_is_the_pinned_supabase_root():
    pem = migrations.SUPABASE_ROOT_CA.read_text(encoding="ascii")
    assert pem.count("-----BEGIN CERTIFICATE-----") == 1  # 묶음이 아니라 루트 하나다
    assert hashlib.sha256(_der(pem)).hexdigest() == SUPABASE_ROOT_SHA256


def test_bundled_root_loads_as_a_trust_anchor():
    ctx = ssl.create_default_context(cafile=str(migrations.SUPABASE_ROOT_CA))
    [cert] = ctx.get_ca_certs()
    assert dict(x[0] for x in cert["subject"])["commonName"] == "Supabase Root 2021 CA"


VERIFY = {"sslmode": "verify-full", "sslrootcert": str(migrations.SUPABASE_ROOT_CA)}


@pytest.mark.parametrize(
    "dsn",
    [
        "postgresql://sillok_api.abcdefghijklmnopqrst:pw@aws-1-ap-northeast-2.pooler.supabase.com:5432/postgres",
        "postgresql://postgres:pw@db.abcdefghijklmnopqrst.supabase.co:5432/postgres",
        "host=DB.ABCDEFGHIJKLMNOPQRST.SUPABASE.CO user=postgres dbname=postgres",
        "postgresql://u@a.pooler.supabase.com,b.pooler.supabase.com/postgres",
        "host=x.pooler.supabase.com. user=u.ref",  # 끝의 점(FQDN) 으로 비켜 가지 않는다 (PR #167 리뷰)
    ],
)
def test_supabase_hosts_get_full_verification(dsn):
    assert migrations.tls_params(dsn, env={}) == VERIFY


@pytest.mark.parametrize(
    "dsn",
    [
        "postgresql://sillok:sillok@127.0.0.1:5432/sillok",
        "postgresql://sillok:sillok@db:5432/sillok",
        "postgresql://u@evilsupabase.com/x",  # 점 경계가 없다
        "postgresql://u@x.supabase.com.evil.example/x",  # 끝이 아니다
        "postgresql://u@a.pooler.supabase.com,db.local/postgres",  # 하나라도 밖이면 손대지 않는다
        "dbname=sillok",  # 호스트 없음
        "postgresql://u@x.supabase.co/postgres?sslmode=require",  # DSN 이 정했다
        "postgresql://u@x.supabase.co/postgres?sslrootcert=/etc/ca.pem",
        "host=x.supabase.co sslmode=disable",
        "host=x.supabase.co sslmode=",  # 빈 값도 정한 것이다 (D95 ②)
        "postgresql://u@[unclosed",  # 읽지 못하는 DSN
    ],
)
def test_other_hosts_and_explicit_settings_are_left_alone(dsn):
    assert migrations.tls_params(dsn, env={}) == {}


@pytest.mark.parametrize("name", ["PGSSLMODE", "PGSSLROOTCERT"])
def test_environment_setting_wins(name):
    dsn = "postgresql://u@x.supabase.co/postgres"
    assert migrations.tls_params(dsn, env={name: "require"}) == {}
    assert migrations.tls_params(dsn, env={name: ""}) == {}  # 빈 값도 있는 것이다 (D95 ②, PR #167 리뷰)
    assert migrations.tls_params(dsn, env={"PGHOST": "x"}) == VERIFY


def _capture(monkeypatch, target, attr):
    seen = {}

    def fake(dsn, **kwargs):
        seen.update(kwargs)
        raise psycopg.OperationalError("stop")

    monkeypatch.setattr(target, attr, fake)
    return seen


def test_runner_and_service_connections_carry_the_params(monkeypatch):
    """D95 ② — 러너와 Service 의 연결 둘 다. 하나만 고치면 다른 쪽이 검증 없이 돈다."""
    monkeypatch.delenv("PGSSLMODE", raising=False)
    monkeypatch.delenv("PGSSLROOTCERT", raising=False)
    dsn = "postgresql://u:pw@x.pooler.supabase.com/postgres"

    seen = _capture(monkeypatch, migrations.psycopg, "connect")
    with pytest.raises(migrations.ConnectionFailed):
        migrations._connect(dsn, "DATABASE_URL")
    assert {k: seen[k] for k in VERIFY} == VERIFY

    seen = _capture(monkeypatch, service._Counted, "connect")
    with pytest.raises(service.Unavailable):
        service._open(dsn, False)
    assert {k: seen[k] for k in VERIFY} == VERIFY


@pytest.mark.parametrize(
    ("dsn", "role"),
    [
        ("postgresql://sillok_api.abcdefghijklmnopqrst:pw@aws-1-ap-northeast-2.pooler.supabase.com/postgres", "sillok_api"),
        ("postgresql://postgres.abcdefghijklmnopqrst:pw@aws-0-us-east-1.POOLER.supabase.com/postgres", "postgres"),
        ("postgresql://a.b.ref@x.pooler.supabase.com/postgres", "a.b"),  # 마지막 점 앞
        # 직접 주소 · 전용 풀러 · 로컬은 사용자 그대로다 — 점이 든 역할 이름도 그대로다
        ("postgresql://sillok_api.abcdefghijklmnopqrst@db.abcdefghijklmnopqrst.supabase.co:6543/postgres", "sillok_api.abcdefghijklmnopqrst"),
        ("postgresql://my.role@127.0.0.1/sillok", "my.role"),
        ("postgresql://sillok_api@x.pooler.supabase.com/postgres", "sillok_api"),  # 점이 없으면 그대로
        ("postgresql://a.ref@x.pooler.supabase.com,y.pooler.supabase.com/postgres", "a.ref"),  # 호스트 둘이면 떼지 않는다
        ("postgresql://.ref@x.pooler.supabase.com/postgres", ""),  # 떼면 비는 이름 — grant_service 가 거절한다
    ],
)
def test_service_role_name(dsn, role):
    assert migrations.service_role_name(psycopg.conninfo.conninfo_to_dict(dsn)) == role


def test_pooler_owner_shaped_service_dsn_is_refused_as_the_owner(monkeypatch):
    """D93 ② — `postgres.<ref>` 는 떼면 주인이다. 비교는 뗀 이름으로 한다 — 떼기 전 이름으로 비교하면 주인의 암호를 바꾼다."""

    class Conn:
        pgconn = None

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def execute(self, query, params=None):
            class Cur:
                def fetchone(_self):
                    return ("postgres", "postgres") if "current_user" in str(query) else (True,)

            return Cur()

        def commit(self):
            pass

    monkeypatch.setattr(migrations, "_connect", lambda dsn, name, timed=False: Conn())
    with pytest.raises(migrations.RoleRefused, match="마이그레이션의 역할과 같다"):
        migrations.grant_service(
            "postgresql://postgres.ref:pw@db.ref.supabase.co/postgres",
            "postgresql://postgres.ref:pw@aws-1-ap-northeast-2.pooler.supabase.com/postgres",
        )


@pytest.mark.parametrize(
    ("dsn", "refused"),
    [
        ("postgresql://u.ref@aws-1-ap-northeast-2.pooler.supabase.com:6543/postgres", True),
        ("postgresql://u.ref@AWS-1-AP-NORTHEAST-2.POOLER.SUPABASE.COM:6543/postgres", True),
        ("host=x.pooler.supabase.com port=6543 user=u.ref", True),
        ("postgresql://u.ref@x.pooler.supabase.com:5432,y.pooler.supabase.com:6543/postgres", True),  # 짝지은 둘째
        ("postgresql://u.ref@aws-1-ap-northeast-2.pooler.supabase.com:5432/postgres", False),
        ("postgresql://u.ref@aws-1-ap-northeast-2.pooler.supabase.com/postgres", False),  # 기본 5432
        ("postgresql://postgres@db.ref.supabase.co:6543/postgres", True),  # 전용 풀러도 트랜잭션 모드다
        ("postgresql://postgres@db.ref.supabase.co:5432/postgres", False),  # 직접 주소
        ("postgresql://sillok@127.0.0.1:6543/sillok", False),
        ("postgresql://u@[unclosed", False),
        ("host=127.0.0.1,db.ref.supabase.co port=6543", True),  # 포트 하나는 모든 호스트의 것 (PR #167 리뷰)
        ("postgresql://u.ref@x.pooler.supabase.com:06543/postgres", True),  # 수로 비교한다
        ("host=x.pooler.supabase.com port=+6543 user=u.ref", True),  # libpq 의 strtol 처럼 (2차 리뷰)
        ("host=x.pooler.supabase.com port=' 6543 ' user=u.ref", True),  # 앞뒤 공백 (3차 리뷰)
        ("host=x.pooler.supabase.com port=6_543 user=u.ref", False),  # Python 의 int 만 받는 꼴 — libpq 가 거절한다
        ("host=x.pooler.supabase.com. port=6543 user=u.ref", True),  # 끝의 점
    ],
)
def test_transaction_mode_pooler_is_refused(dsn, refused):
    """D93 ④ — 세션에 기대는 것(advisory 락 · SET)이 백엔드 사이에서 갈라진다(2026-12-22 실측)."""
    assert (migrations.transaction_pooler(dsn) is not None) is refused


def test_both_connection_paths_refuse_the_transaction_pooler(monkeypatch):
    def never(*a, **k):
        raise AssertionError("붙기 전에 거절해야 한다")

    dsn = "postgresql://u.ref:pw@x.pooler.supabase.com:6543/postgres"
    monkeypatch.setattr(migrations.psycopg, "connect", never)
    with pytest.raises(migrations.ConnectionFailed, match=r"6543.*\(D93\)"):
        migrations._connect(dsn, "DATABASE_URL")
    monkeypatch.setattr(service._Counted, "connect", never)
    with pytest.raises(service.Unavailable) as info:
        service._open(dsn, False)
    assert "6543" in info.value.reason and "(D93)" in info.value.reason  # 사유는 로그와 CLI 로 간다 (D100)
    assert "pw" not in info.value.reason + str(info.value)


def test_the_transaction_pooler_refusal_never_carries_the_host():
    """PR #167 리뷰 — 암호에 `@` 가 날것으로 들면 libpq 는 그 뒤를 호스트로 읽는다. 문구가 호스트를 실으면 암호 조각이
    (소문자로 바뀌어 가리기도 비켜) 나갔다."""
    message = migrations.transaction_pooler("postgresql://u.ref:Pa@SeCrEt9@x.pooler.supabase.com:6543/postgres")
    assert message is not None
    assert "secret9" not in message.lower() and "pooler" not in message


def test_a_service_dsn_that_lands_on_another_role_is_refused(monkeypatch):
    """D93 ③ — 넣은 뒤 그 DSN 으로 붙은 `current_user` 가 뗀 이름이 아니면 거절한다. 풀러가 다른 역할로 데려가면
    Service 가 그 역할로 돈다. 가짜 연결이 주인 쪽에는 주인을, Service 쪽에는 다른 이름을 돌려준다."""

    class PG:
        def encrypt_password(self, password, user):
            return b"md5x"

    class Conn:
        pgconn = PG()

        def __init__(self, who):
            self.who = who

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def execute(self, query, params=None):
            who = self.who

            class Cur:
                def fetchone(_self):
                    return (who, "postgres") if "current_user" in str(query) else (False,)

                def fetchall(_self):
                    return []

            return Cur()

        def commit(self):
            pass

        def transaction(self):
            return contextlib.nullcontext()

    owner = "postgresql://postgres.ref:pw@aws-1-ap-northeast-2.pooler.supabase.com/postgres"
    svc = "postgresql://sillok_api.ref:pw@aws-1-ap-northeast-2.pooler.supabase.com/postgres"
    monkeypatch.setattr(migrations, "_service_role_problems", lambda conn, user: None)
    monkeypatch.setattr(migrations, "_connect", lambda dsn, name, timed=False: Conn("postgres" if dsn == owner else "sillok_api_x"))
    with pytest.raises(migrations.RoleRefused, match=r"sillok_api_x.*\(D93\)"):
        migrations.grant_service(owner, svc)
    monkeypatch.setattr(migrations, "_connect", lambda dsn, name, timed=False: Conn("postgres" if dsn == owner else "sillok_api"))
    assert migrations.grant_service(owner, svc) == "sillok_api"


def test_an_ascii_root_path_is_used_as_is(tmp_path, monkeypatch):
    ascii_copy = tmp_path / "ca" / "supabase-root-2021.crt"
    ascii_copy.parent.mkdir()
    ascii_copy.write_bytes(migrations.SUPABASE_ROOT_CA.read_bytes())
    monkeypatch.setattr(migrations, "SUPABASE_ROOT_CA", ascii_copy)
    if not str(ascii_copy).isascii():
        pytest.skip("이 머신의 임시 경로가 ASCII 가 아니다")
    assert migrations.root_ca_path(windows=True) == str(ascii_copy)


def test_a_non_ascii_root_path_on_windows_is_refused_with_the_fix(tmp_path, monkeypatch):
    """D95 ④ — Windows 의 libpq 는 ASCII 밖 경로의 루트를 열지 못한다(2026-12-22 실측). 붙지 않고 할 일을 알린다.
    공유 폴더에 사본을 두지 않는다 — 다른 로컬 사용자가 차지하거나 바꿔치울 수 있다(PR #167 2차 리뷰)."""
    korean = tmp_path / "한글" / "supabase-root-2021.crt"
    korean.parent.mkdir()
    korean.write_bytes(migrations.SUPABASE_ROOT_CA.read_bytes())
    monkeypatch.setattr(migrations, "SUPABASE_ROOT_CA", korean)
    monkeypatch.setattr(migrations, "_short_path", lambda path: path)  # 한글 이름은 짧은 이름이 따로 없다(OEM 949)
    with pytest.raises(psycopg.OperationalError, match="PGSSLROOTCERT.*verify-full.*D95") as info:
        migrations.root_ca_path(windows=True)
    assert str(korean) in str(info.value)  # 어느 파일을 복사할지 알린다
    assert "본인만" in str(info.value) and "C:\\sillok" not in str(info.value)  # 남이 쓸 수 있는 곳을 예로 들지 않는다
    text = str(info.value)
    assert "/inheritance:r" in text and "(OI)(CI)F" in text  # 상속을 끊고 새 파일까지 본인 것으로 (4차 리뷰)
    assert text.index("잠근 뒤") < text.index("복사하고")  # 복사 뒤에 잠그면 파일의 ACL 이 비어 본인도 못 읽는다
    assert '"${env:USERNAME}:(OI)(CI)F"' in text  # PowerShell 은 따옴표 없는 (OI) 를 식으로 읽는다 (5차 리뷰, 실측)
    monkeypatch.setattr(migrations, "_short_path", lambda path: "C:\\Users\\HONGGI~1\\SUPABA~1.CRT")
    assert migrations.root_ca_path(windows=True) == "C:\\Users\\HONGGI~1\\SUPABA~1.CRT"  # 짧은 경로가 ASCII 면 그것
    assert migrations.root_ca_path(windows=False) == str(korean)  # Windows 밖의 libpq 는 그대로 연다
    monkeypatch.setattr(migrations, "_short_path", lambda path: path)
    monkeypatch.setattr(migrations, "_IS_WINDOWS", True)  # 기본값은 이 머신이 Windows 인지다 (3차 리뷰)
    with pytest.raises(psycopg.OperationalError):
        migrations.root_ca_path()
    monkeypatch.setattr(migrations, "_IS_WINDOWS", False)
    assert migrations.root_ca_path() == str(korean)


def test_tls_params_hands_libpq_the_root_ca_path(monkeypatch):
    """연결 인자가 `root_ca_path` 를 지난다 — 경로를 그대로 넘기면 ④ 가 꺼진다 (PR #167 2차 리뷰)."""
    monkeypatch.setattr(migrations, "root_ca_path", lambda **kw: "SENTINEL")
    assert migrations.tls_params("postgresql://u@x.supabase.co/postgres", env={})["sslrootcert"] == "SENTINEL"


@pytest.mark.skipif(os.name != "nt", reason="GetShortPathNameW 는 Windows 의 것이다")
def test_short_path_asks_windows_for_real(tmp_path):
    """4차 리뷰 — 다른 검사는 `_short_path` 를 바꿔 끼운다. 진짜 호출이 있는 파일에 경로를, 없는 파일에 None 을 준다."""
    real = tmp_path / "ca.crt"
    real.write_bytes(b"x")
    got = migrations._short_path(str(real))
    assert got is not None and os.path.samefile(got, real)
    assert migrations._short_path(str(tmp_path / "missing.crt")) is None
