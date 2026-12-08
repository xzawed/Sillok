"""DB 검사의 공통 전제 — 스키마가 있다.

`docker compose --profile test run --rm test` 는 마이그레이션을 돌리지 않는다 (D22). 그래서 DB 검사는
**이미 마이그레이션된 볼륨**을 전제했고, 새 볼륨에서는 이름 순으로 `test_migrations.py` 보다 먼저 도는 파일의
정리 픽스처가 `UndefinedTable` 로 죽었다(2026-12-08 실측). 두 번째 실행부터는 초록이라 숨었다 —
첫 실행이 스키마를 만들어 두기 때문이다. CI 는 늘 새 볼륨이므로 그 첫 실행이 매번이다.

DB 에 붙을 수 있으면 세션 시작에 D17 의 러너를 **한 번** 부른다. 멱등이라 이미 된 볼륨에는 아무것도 바꾸지 않고,
`serve` 가 기동 때 하는 것과 같은 일이다. 붙을 수 없으면 아무것도 하지 않는다 — DB 검사는 `dbcheck` 가 skip 한다.
"""

from __future__ import annotations

import pytest

import dbcheck
from sillok import migrations


@pytest.fixture(scope="session", autouse=True)
def _schema() -> None:
    if dbcheck.AVAILABLE:
        migrations.apply(dbcheck.DSN)
