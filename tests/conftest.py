"""DB 검사의 공통 전제 — 스키마가 있다.

`docker compose --profile test run --rm test` 는 마이그레이션을 돌리지 않는다 (D22). 그래서 DB 검사는
**이미 마이그레이션된 볼륨**을 전제했고, 새 볼륨에서는 이름 순으로 `test_migrations.py` 보다 먼저 도는 파일의
정리 픽스처가 `UndefinedTable` 로 죽었다(2026-12-08 실측). 두 번째 실행부터는 초록이라 숨었다 —
첫 실행이 스키마를 만들어 두기 때문이다. 볼륨을 지운 뒤나 다른 이름의 compose 프로젝트로 띄운 스택에서는
그 첫 실행이 매번이다.

DB 에 붙을 수 있으면 세션 시작에 D17 의 러너를 **한 번** 부른다. 멱등이라 이미 된 볼륨에는 아무것도 바꾸지 않고,
`serve` 가 기동 때 하는 것과 같은 일이다. 그보다 먼저 `leftovers.sweep` 이 도중에 죽은 지난 실행의 것을 지운다. 붙을 수 없으면 아무것도 하지 않는다 — DB 검사는 `dbcheck` 가 skip 한다.

**붙었는데 그 정리나 적용이 실패하면 세션의 모든 검사가 ERROR 다** — DB 가 필요 없는 검사까지. 일부러 그렇게 둔다:
그 DB 에서는 DB 검사가 어차피 다 깨지고, 시끄러운 쪽이 조용히 일부만 도는 쪽보다 낫다.
5432 를 게시한 호스트(D16 오버라이드)에서는 어느 검사 파일 하나만 돌려도 그 DB 에 둘 다 돈다 — 정리는 검사가 만드는 이름만 지우고, 러너는 멱등이다.
"""

from __future__ import annotations

import threading

import psycopg
import pytest
from psycopg.rows import dict_row

import dbcheck
import leftovers
from sillok import migrations


@pytest.fixture(scope="session", autouse=True)
def _schema() -> None:
    if dbcheck.AVAILABLE:
        leftovers.sweep(dbcheck.DSN)
        migrations.apply(dbcheck.DSN)


@pytest.fixture
def db():
    """DB 검사의 단언·정리용 연결 — autocommit, 행은 dict. 여섯 파일에 같은 세 줄로 복사돼 있었다 (감사 F028).

    `tests/test_service.py` 는 다른 모양의 연결(튜플 행, autocommit 아님)을 쓰고 자기 `db` 로 이것을 덮는다.
    """
    with psycopg.connect(dbcheck.DSN, row_factory=dict_row) as conn:
        conn.autocommit = True
        yield conn


@pytest.fixture(autouse=True)
def _no_autoingest_thread_outlives_its_test():
    """자동 색인 스레드(D90)가 검사 밖으로 새면 다음 검사가 가짜로 바꿔 둔 `service.ingest` 를 부른다 —
    macOS 러너에서 남의 검사가 `auto=True` 를 봤다 (2026-12-22 실측). 띄운 검사가 끝까지 기다리거나 끄게 한다."""
    yield
    left = [t for t in threading.enumerate() if t.name == "sillok-autoingest"]
    for t in left:
        t.join(timeout=30)
    alive = [t for t in left if t.is_alive()]
    assert not left, f"자동 색인 스레드가 검사 뒤까지 남았다 ({len(alive)} 개는 30초 뒤에도 돈다) — SILLOK_AUTO_INGEST=0 이나 join 을 쓴다"
