"""D93 · D95 — 공유 DB(Supabase)의 역할 이름과 인증서 검증. DB 없이 돈다.

DB 에 닿는 D94 는 `test_foreign_grants_db.py` 다. Supabase 에 실제로 붙는 실측은 PR 증거에 남긴다 — CI 에는 그 DB 가 없다.
"""

from __future__ import annotations

import base64
import hashlib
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
    ],
)
def test_supabase_hosts_get_full_verification(dsn):
    assert migrations.tls_params(dsn, environ={}) == VERIFY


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
        "postgresql://u@[unclosed",  # 읽지 못하는 DSN
    ],
)
def test_other_hosts_and_explicit_settings_are_left_alone(dsn):
    assert migrations.tls_params(dsn, environ={}) == {}


@pytest.mark.parametrize("name", ["PGSSLMODE", "PGSSLROOTCERT"])
def test_environment_setting_wins(name):
    dsn = "postgresql://u@x.supabase.co/postgres"
    assert migrations.tls_params(dsn, environ={name: "require"}) == {}
    assert migrations.tls_params(dsn, environ={"PGHOST": "x"}) == VERIFY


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
    with pytest.raises(psycopg.OperationalError):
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

    monkeypatch.setattr(migrations, "_connect", lambda dsn, name: Conn())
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
    with pytest.raises(psycopg.OperationalError, match=r"6543.*\(D93\)") as info:
        service._open(dsn, False)
    assert "pw" not in str(info.value)
