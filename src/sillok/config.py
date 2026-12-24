"""D16 환경변수 계약.

정본: adr/0001-v1-stack-decisions.md §D16. 사본: .env.example.
이름이나 기본값을 여기서 바꾸지 않는다 — 정본을 먼저 고친다.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass

DEFAULT_DATABASE_URL = "postgresql://sillok:sillok@127.0.0.1:5432/sillok"
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8080
DEFAULT_WORKSPACE = "."


@dataclass(frozen=True)
class Config:
    database_url: str
    host: str
    port: int
    workspace: str
    bearer_token: str
    # D80. 비면 러너가 `DATABASE_URL` 로 돈다(역할 하나). 값이 있으면 러너만 이것으로 붙고 `DATABASE_URL` 은 Service 의 역할이다.
    # 그 갈래는 `cli._migrate` 한 곳에 있다.
    migration_database_url: str = ""
    # D90. 인스턴스의 라벨. 비면 `origin` 이름을 소문자로 접은 것, 원격이 없으면 최상위 디렉터리 이름을 접은 것이다.
    # 유도는 `service.instance_label` 한 곳에 있다 — 여기는 받은 값을 그대로 들고, 접는 것도 거기다 (D108).
    project: str = ""
    # D90. `SILLOK_AUTO_INGEST=0` 이면 `sillok mcp` 의 자동 색인을 끈다. 그 밖의 값(빈 값 포함)은 켠다.
    auto_ingest: bool = True
    # D97 ⑧. `DATABASE_URL` 을 받았는가. 러너의 DSN 을 따로 준 자리에서 D16 의 기본값을 Service 의 역할로 만들지 않으려고 본다.
    database_url_given: bool = True

    @property
    def auth_required(self) -> bool:
        """D7: 빈 값이면 로컬 무인증. 값이 있으면 Bearer 를 요구한다."""
        return bool(self.bearer_token)


def parse_port(raw: str, source: str = "SILLOK_PORT") -> int:
    """bind 포트 하나의 규칙. 환경변수와 `sillok serve --port` 가 같이 쓴다 (D16·D19).

    0 을 받지 않는다 — OS 가 고른 포트로 뜨면 D16 의 주소가 거짓이 된다.
    """
    try:
        port = int(raw)
    except ValueError:
        raise ValueError(f"{source} 가 정수가 아니다: {raw!r}") from None
    if not 1 <= port <= 65535:
        raise ValueError(f"{source} 가 범위 밖이다: {port}")
    return port


def load(env: dict[str, str] | None = None) -> Config:
    src = os.environ if env is None else env
    given = (src.get("DATABASE_URL") or "").strip()  # 공백뿐인 값은 받지 않은 것이다 — libpq 는 빈 DSN 으로 읽어 셸의 PG* 로 붙는다
    return Config(
        database_url=given or DEFAULT_DATABASE_URL,
        host=src.get("SILLOK_HOST") or DEFAULT_HOST,
        port=parse_port(src.get("SILLOK_PORT") or str(DEFAULT_PORT)),
        workspace=src.get("SILLOK_WORKSPACE") or DEFAULT_WORKSPACE,
        # 빈 문자열이 의미를 갖는 값들이다. or 로 기본값을 덮지 않는다.
        bearer_token=src.get("SILLOK_BEARER_TOKEN", ""),
        migration_database_url=(src.get("SILLOK_MIGRATION_DATABASE_URL") or "").strip(),
        project=src.get("SILLOK_PROJECT", ""),
        auto_ingest=src.get("SILLOK_AUTO_INGEST", "") != "0",
        database_url_given=bool(given),
    )


# D95 ②. libpq 가 스스로 읽는 TLS 환경 둘. Sillok 의 설정이 아니라 D16 표에 없다 — 있는지만 본다(빈 값도 있는 것).
# 있으면 운영자가 TLS 를 정한 것이라 Supabase 호스트에도 아무것도 더하지 않는다. 환경을 읽는 곳은 이 모듈 하나다.
LIBPQ_TLS_ENV = ("PGSSLMODE", "PGSSLROOTCERT")


def libpq_tls_set(env: Mapping[str, str] | None = None) -> bool:
    src = os.environ if env is None else env
    return any(name in src for name in LIBPQ_TLS_ENV)

