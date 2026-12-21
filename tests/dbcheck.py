"""DB 가 필요한 검사의 공통 장치.

skip 사유가 거짓이면 안 된다 — `docker compose up -d --wait` 는 5432 를 게시하지 않으므로
호스트에서 다시 돌려도 똑같이 skip 된다 (D16). 두 경로를 정확히 안내한다.
"""

from __future__ import annotations

import os

import psycopg
import pytest

from sillok.migrations import redact_dsn

DSN = os.environ.get("DATABASE_URL", "postgresql://sillok:sillok@127.0.0.1:5432/sillok")


def skip_reason(dsn: str) -> str:
    """`pytest -rs` 가 검사마다 찍는 사유다. DSN 은 가려서 싣는다 — 예전에는 암호째 실었다 (2026-09-27 감사 F023).
    접두 `Postgres 에 붙을 수 없다` 는 scripts/evidence-lib.mjs 가 찾는 판정 문자열이다(evidence.test.mjs 가 맞춘다) — 글자를 바꾸지 않는다.
    `.github/workflows/native.yml` 은 그 접두와 `compose.override.example.yml` 둘 중 하나를 찾는다 (D91 ①) — 그것도 바꾸지 않는다."""
    return (
        f"Postgres 에 붙을 수 없다: {redact_dsn(dsn)}. 호스트에서 돌리려면 5432 게시가 필요한데"
        " D16 이 그것을 막는다 — DB 검사까지 돌리려면"
        " `docker compose --profile test run --rm test` (D22)."
        " 호스트에서 그대로 돌리려면 compose.override.example.yml 을 복사한다."
    )


SKIP_REASON = skip_reason(DSN)


def db_available() -> bool:
    try:
        with psycopg.connect(DSN, connect_timeout=3):
            return True
    except Exception:
        return False


# 한 번만 잰다. `conftest.py` 가 같은 판정으로 스키마를 세운다 — 두 번 재면 둘이 갈라질 수 있다.
AVAILABLE = db_available()
needs_db = pytest.mark.skipif(not AVAILABLE, reason=SKIP_REASON)
