"""도중에 강제로 죽은 DB 검사가 남긴 역할 · DB · 스키마 · 표 · 권한을 지운다.

역할과 스키마를 만드는 검사는 끝에서 스스로 지운다. 프로세스가 죽으면 그 정리가 돌지 않아 볼륨에 남는다 —
`public` 밖의 `kb_events` 하나가 남으면 세션을 시작하는 `migrations.apply` 가 거절해 손으로 지울 때까지 모든 DB 검사가 ERROR 이고,
`kb_events` 의 주인이 시험 역할로 바뀐 채 죽으면 다음 실행의 `DROP OWNED BY` 가 그 볼륨의 원장을 지웠다 (둘 다 2026-12-25 실측).
그래서 `conftest.py` 가 적용보다 먼저 이것을 부른다.

**아는 이름만 지운다.** 같은 볼륨에 사람의 로컬 원장이 있을 수 있다. 역할이나 `public` 의 객체를 만드는 검사를 더하면 여기에도 더한다.
"""

from __future__ import annotations

import psycopg
from psycopg import sql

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
# 검사가 묶음과 `PUBLIC` 에 잠깐 더 주는 권한. `kb_` 표에 남은 남의 권한은 러너가 걷는다 (D94).
GRANTS = (
    "DELETE ON public.kb_ingest_runs FROM sillok_service",
    "GRANT OPTION FOR INSERT ON public.kb_ingest_runs FROM sillok_service CASCADE",
    "UPDATE ON public.kb_schema FROM sillok_service",
    "UPDATE (version) ON public.kb_schema FROM sillok_service",
    "UPDATE ON SEQUENCE public.kb_events_id_seq FROM sillok_service",
    "GRANT OPTION FOR SELECT ON public.kb_events FROM sillok_service CASCADE",
    "GRANT OPTION FOR SELECT ON public.kb_documents FROM sillok_service CASCADE",
)


def sweep(dsn: str) -> None:
    with psycopg.connect(dsn, autocommit=True) as conn:
        conn.execute("SET lock_timeout = '10s'")

        def names(query: str, *params: object) -> list[sql.Identifier]:
            return [sql.Identifier(name) for (name,) in conn.execute(query, params).fetchall()]

        for name in names("SELECT datname FROM pg_database WHERE datname ~ %s", DATABASES):
            conn.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(name))
        # 원장부터 돌려받는다 — 아래의 `DROP OWNED BY` 는 그 역할의 것이면 진짜 원장도 지운다.
        for name in names(
            "SELECT relname FROM pg_class WHERE relnamespace = 'public'::regnamespace AND relkind = 'r'"
            " AND relname ~ '^kb_' AND pg_get_userbyid(relowner) = ANY(%s)", list(ROLES),
        ):
            conn.execute(sql.SQL("ALTER TABLE public.{} OWNER TO CURRENT_USER").format(name))
        for thing in OBJECTS:
            conn.execute(f"DROP {thing.replace(' ', ' IF EXISTS ', 1)} CASCADE")
        # 역할보다 먼저다 — 묶음이 시험 역할에게 준 권한은 `DROP OWNED BY` 가 걷지 못해 `DROP ROLE` 이 거절된다.
        if conn.execute("SELECT to_regclass('public.kb_schema') IS NOT NULL AND to_regrole('sillok_service') IS NOT NULL").fetchone()[0]:
            for grant in GRANTS:
                conn.execute(f"REVOKE {grant}")
        for name in names("SELECT rolname FROM pg_roles WHERE rolname = ANY(%s)", list(ROLES)):
            conn.execute(sql.SQL("DROP OWNED BY {} CASCADE").format(name))
            conn.execute(sql.SQL("DROP ROLE {}").format(name))
        conn.execute("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
