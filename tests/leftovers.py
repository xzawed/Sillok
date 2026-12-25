"""도중에 강제로 죽은 DB 검사가 남긴 역할 · DB · 스키마 · 표 · 권한을 지운다.

역할과 스키마를 만드는 검사는 끝에서 스스로 지운다. 프로세스가 죽으면 그 정리가 돌지 않아 볼륨에 남는다 —
`public` 밖의 `kb_events` 하나가 남으면 세션을 시작하는 `migrations.apply` 가 거절해 손으로 지울 때까지 모든 DB 검사가 ERROR 이고,
`kb_events` 의 주인이 시험 역할로 바뀐 채 죽으면 다음 실행의 `DROP OWNED BY` 가 그 볼륨의 원장을 지웠다 (둘 다 2026-12-25 실측).
그래서 `conftest.py` 가 적용보다 먼저 이것을 부른다.

**아는 이름만 지운다.** 같은 볼륨에 사람의 로컬 원장이 있을 수 있다. 역할이나 `public` 의 객체를 만드는 검사를 더하면 여기에도 더한다.
"""

from __future__ import annotations

import contextlib

import psycopg
from psycopg import errors, sql

from sillok.migrations import MIGRATION_LOCK_KEY

ROLES = (
    "sillok_test_api", "sillok_test_other", "Sillok-Test-Api",  # test_service_role_db
    "sillok_test_stamp", "sillok_test_stamp_other",  # test_schema_stamp_db
    "sillok_test_foreign_relay", "sillok_test_foreign_anon", "sillok_test_foreign_column", "PUBLIC",  # test_foreign_grants_db
    "t_d104_last",  # test_db_unavailable
)
DATABASES = r"^(t_d80_other|sillok_test_old_[0-9a-f]{8})$"
OBJECTS = (
    "SCHEMA sillok_test_stamp_stray",
    'TABLE public."kb_Upper"',
    "TABLE public.kb_zz_newer",
    "TABLE public.kb_zz_d94_probe",
    "TABLE public.t_mig_survivor",
    "TABLE public.t_d80_owned",
    "FUNCTION public.t_d80_owned()",
    "SEQUENCE public.t_d80_probe",
)
# 검사가 묶음에 잠깐 더 주는 권한. `kb_` 표에 남은 남의 권한은 러너가 걷는다 (D94).
GRANTS = (
    "DELETE ON public.kb_ingest_runs FROM sillok_service",
    "GRANT OPTION FOR INSERT ON public.kb_ingest_runs FROM sillok_service CASCADE",
    "UPDATE ON public.kb_schema FROM sillok_service",
    "UPDATE (version) ON public.kb_schema FROM sillok_service",
    "UPDATE ON SEQUENCE public.kb_events_id_seq FROM sillok_service",
    "GRANT OPTION FOR SELECT ON public.kb_events FROM sillok_service CASCADE",
    "GRANT OPTION FOR SELECT ON public.kb_documents FROM sillok_service CASCADE",
)
GRANTS_PG17 = ("MAINTAIN ON public.kb_events FROM sillok_service",)

# 지우지 못하는 것은 두고 간다 — 주인이 superuser 가 아니거나, 그 역할이 같은 클러스터의 다른 DB 에도 남았다.
# 여기서 멈추면 그 역할과 무관한 검사까지 전부 ERROR 다. 두고 가면 그 역할을 쓰는 검사가 스스로 말한다.
KEPT = (errors.InsufficientPrivilege, errors.DependentObjectsStillExist)
MISSING = (errors.UndefinedTable, errors.UndefinedObject)  # 새 DB 이거나 표를 잃은 DB — 곧 러너가 만든다


def sweep(dsn: str) -> None:
    with psycopg.connect(dsn, autocommit=True) as conn:
        # 기동하는 러너와 같은 권한을 고친다 — 나란히 고치면 `tuple concurrently updated` 로 죽는다 (D80).
        conn.execute("SELECT pg_advisory_lock(%s)", (MIGRATION_LOCK_KEY,))
        conn.execute("SET lock_timeout = '10s'")

        def names(query: str, param: object) -> list[sql.Identifier]:
            return [sql.Identifier(name) for (name,) in conn.execute(query, (param,)).fetchall()]

        def attempt(statement: str | sql.Composable, forgiven: tuple[type[psycopg.Error], ...] = KEPT) -> None:
            with contextlib.suppress(*forgiven):
                conn.execute(statement)

        for name in names("SELECT datname FROM pg_database WHERE datname ~ %s AND datname <> current_database()", DATABASES):
            attempt(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(name))
        # 원장부터 돌려받는다 — 아래의 `DROP OWNED BY` 는 그 역할의 것이면 진짜 원장도 지운다. 돌려받지 못하면 여기서 멈춘다.
        for name in names(
            "SELECT relname FROM pg_class WHERE relnamespace = 'public'::regnamespace AND relkind IN ('r', 'p')"
            " AND relname ~ '^kb_' AND pg_get_userbyid(relowner) = ANY(%s)", list(ROLES),
        ):
            conn.execute(sql.SQL("ALTER TABLE public.{} OWNER TO CURRENT_USER").format(name))
        for thing in OBJECTS:
            attempt(f"DROP {thing.replace(' ', ' IF EXISTS ', 1)} CASCADE")
        # 역할보다 먼저다 — 묶음이 시험 역할에게 준 권한은 `DROP OWNED BY` 가 걷지 못해 `DROP ROLE` 이 거절된다.
        for grant in GRANTS + (GRANTS_PG17 if conn.info.server_version >= 170000 else ()):
            attempt(f"REVOKE {grant}", MISSING)
        # 전부 걷은 뒤에 지운다 — 시험 역할끼리 준 권한(RELAY → ANON)은 준 쪽의 것을 걷어야 풀린다.
        roles = names("SELECT rolname FROM pg_roles WHERE rolname = ANY(%s)", list(ROLES))
        for name in roles:
            attempt(sql.SQL("DROP OWNED BY {} CASCADE").format(name))
        for name in roles:
            attempt(sql.SQL("DROP ROLE {}").format(name))
        # `public_create` 가 주는 것이다. 누가 줬는지는 남지 않지만, 있으면 D80 이 Service 의 역할을 거절한다.
        attempt("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
