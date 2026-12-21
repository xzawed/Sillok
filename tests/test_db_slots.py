"""D82. 요청의 DB 연결 자리 — 자리가 없으면 기다리지 않고 `BUSY` 503 이다.

DB 없이 도는 검사가 먼저다(자리를 잡는 순서·놓는 자리·두 얼굴의 봉투). DB 검사는 닫힐 때 자리를 놓는지와
원장 기록이 자리를 세지 않는지를 실제 연결로 본다.
"""

from __future__ import annotations

import logging
import threading
import time

import anyio
import anyio.to_thread
import psycopg
import pytest
from fastapi.testclient import TestClient

from sillok import api, service
from sillok.config import Config

from dbcheck import DSN, needs_db

DEAD_DSN = "postgresql://sillok:x@127.0.0.1:1/sillok"


def _slots(monkeypatch, free: int) -> threading.BoundedSemaphore:
    """자리 `free` 개짜리 문으로 바꾼다. 놓은 자리는 그 수를 넘지 못한다(BoundedSemaphore)."""
    slots = threading.BoundedSemaphore(max(free, 1))
    if free == 0:
        slots.acquire()
    monkeypatch.setattr(service, "_SLOTS", slots)
    return slots


def _free(slots: threading.BoundedSemaphore) -> int:
    """지금 비어 있는 자리 수. 잡았다 그대로 놓는다."""
    taken = 0
    while slots.acquire(blocking=False):
        taken += 1
    for _ in range(taken):
        slots.release()
    return taken


def test_the_slots_are_fewer_than_the_threads_that_serve_both_faces():
    """자리가 스레드 풀보다 작아야 다 찼을 때 거절을 돌릴 스레드가 남는다 (D82).

    두 얼굴의 동기 함수(Starlette 의 `def` 라우트·MCP SDK 의 동기 도구)는 anyio 의 기본 스레드 풀에서 돈다.
    """

    async def tokens() -> float:
        return anyio.to_thread.current_default_thread_limiter().total_tokens

    assert service.DB_SLOTS < anyio.run(tokens)
    assert service._SLOTS._initial_value == service.DB_SLOTS  # 문은 그 수로 만든다


def test_no_slot_means_busy_without_touching_the_database(monkeypatch):
    _slots(monkeypatch, 0)

    def boom(*_a, **_k):
        raise AssertionError("자리가 없는데 붙으려 했다")

    monkeypatch.setattr(service, "_open", boom)
    with pytest.raises(service.Busy) as caught:
        service.connect(DEAD_DSN)
    assert str(caught.value) == service.BUSY_MESSAGE


def test_a_failed_connection_gives_its_slot_back(monkeypatch):
    """붙지 못하면 자리를 놓는다 — 놓지 않으면 DB 가 죽어 있던 동안의 실패가 자리를 하나씩 먹어 결국 다 BUSY 다."""
    slots = _slots(monkeypatch, 1)
    for _ in range(3):
        with pytest.raises(psycopg.OperationalError):
            service.connect(DEAD_DSN)
    assert _free(slots) == 1


def test_the_query_log_connection_does_not_count(monkeypatch):
    """D50 의 기록 연결은 자리를 청하지 않는다 — 자리가 없어도 Busy 가 아니라 실제로 붙으러 간다."""
    _slots(monkeypatch, 0)
    with pytest.raises(psycopg.OperationalError):
        service.connect(DEAD_DSN, counted=False)


def test_the_query_log_asks_for_an_uncounted_connection(monkeypatch):
    seen = {}

    def fake(dsn, **kwargs):
        seen.update(kwargs)
        raise RuntimeError("여기서 멈춘다")

    monkeypatch.setattr(service, "connect", fake)
    service._log_query(
        DEAD_DSN, client="http", tool="search_events", project="t_slots", query=None,
        params={}, results=[], with_paths=False, started=time.perf_counter(),
    )
    assert seen.get("counted") is False


def _app(tmp_path) -> TestClient:
    cfg = Config(
        database_url=DEAD_DSN, host="127.0.0.1", port=8080, workspace=str(tmp_path),
        bearer_token="", project="t_slots",  # 라벨이 맞아야 get_file·save_doc·ingest 가 자리를 청한다 (D89 ⑤)
    )
    return TestClient(api.create_app(cfg), base_url="http://127.0.0.1:8080", raise_server_exceptions=False)


# 업무 라우트 아홉. 인자는 전부 검증을 지나는 것이다 — 검증에서 걸리면 자리를 청하지 않는다.
ROUTES = [
    ("POST", "/v1/events", {"project": "t_slots", "kind": "decision", "title": "t", "summary": "s",
                            "occurred_at": "2026-12-18T00:00:00Z", "result": "success"}),
    ("GET", "/v1/stats/events?project=t_slots", None),
    ("GET", "/v1/status?project=t_slots", None),
    ("POST", "/v1/ingest", {"project": "t_slots"}),
    ("POST", "/v1/search/docs", {"project": "t_slots", "query": "가나다"}),
    ("POST", "/v1/search/events", {"project": "t_slots"}),
    ("GET", "/v1/events/1?project=t_slots", None),
    ("GET", "/v1/files?project=t_slots&path=docs/a.md", None),
    ("POST", "/v1/docs/proposals", {"project": "t_slots", "path": "docs/a.md", "body": "x"}),
]


@pytest.mark.parametrize(("method", "path", "payload"), ROUTES, ids=[r[1].split("?")[0] for r in ROUTES])
def test_every_business_route_answers_busy_when_no_slot_is_free(monkeypatch, tmp_path, method, path, payload):
    """자리가 없으면 아홉 라우트가 다 503 과 같은 봉투다 — DSN 이 죽어 있어도 붙으러 가지 않는다."""
    _slots(monkeypatch, 0)
    r = _app(tmp_path).request(method, path, json=payload)
    assert r.status_code == 503, r.text
    assert r.json() == {"ok": False, "error": {"code": "BUSY", "message": "server busy"}}


@needs_db
def test_closing_the_connection_gives_the_slot_back(monkeypatch):
    slots = _slots(monkeypatch, 2)
    with service.connect(DSN) as conn:
        conn.execute("SELECT 1")
        assert _free(slots) == 1
    assert _free(slots) == 2
    conn.close()  # 두 번 닫아도 두 번 놓지 않는다 — BoundedSemaphore 가 넘치면 ValueError 다
    assert _free(slots) == 2


@needs_db
def test_a_connection_the_server_dropped_still_gives_its_slot_back(monkeypatch):
    """끊긴 연결은 psycopg 에서 `closed` 라 그 `__exit__` 가 닫기 전에 돌아온다 — 그래도 자리는 돌아와야 한다.

    운영자가 락 뒤에 선 요청들의 백엔드를 끊는 것이 D82 가 다루는 바로 그 장면이다.
    """
    slots = _slots(monkeypatch, 1)
    seen = {}
    with pytest.raises(psycopg.OperationalError):
        with service.connect(DSN) as conn:
            try:
                conn.execute("SELECT pg_terminate_backend(pg_backend_pid())")
            finally:
                # 전제를 `__exit__` 에 들어가기 **전에** 잰다 — psycopg 의 `__exit__` 가 닫기 전에 돌아오는 그 경로인지
                seen["closed"] = conn.closed
    assert seen["closed"]
    assert _free(slots) == 1


@needs_db
def test_a_failed_commit_still_gives_its_slot_back(monkeypatch):
    """`commit()` 이 실패하면 psycopg 의 `__exit__` 는 `close()` 에 닿지 않는다 — 그래도 자리는 돌아와야 한다."""
    slots = _slots(monkeypatch, 1)
    with pytest.raises(psycopg.errors.UniqueViolation):
        with service.connect(DSN) as conn:
            # 미룬 제약은 COMMIT 에서야 검사한다 — 몸은 성공하고 `__exit__` 의 commit 이 실패한다
            conn.execute("CREATE TEMP TABLE t_slots (id int PRIMARY KEY DEFERRABLE INITIALLY DEFERRED)")
            conn.execute("INSERT INTO t_slots VALUES (1), (1)")
    assert _free(slots) == 1


@needs_db
def test_a_full_house_turns_the_next_request_away_and_a_freed_slot_serves_it(monkeypatch):
    """자리를 다 쥔 동안 다음 요청은 바로 Busy 이고, 하나가 닫히면 같은 요청이 돈다."""
    _slots(monkeypatch, 2)
    first = service.connect(DSN)
    second = service.connect(DSN)
    try:
        started = time.perf_counter()
        with pytest.raises(service.Busy):
            service.kb_status(DSN, "t_slots")
        assert time.perf_counter() - started < 1  # 기다리지 않는다
        first.close()
        assert service.kb_status(DSN, "t_slots")["documents"] == 0
    finally:
        first.close()
        second.close()


@needs_db
def test_the_query_log_gives_up_quickly_behind_a_table_lock(caplog):
    """D82 ④. 기록 연결은 자리를 세지 않으니 표 락 뒤에서 오래 서면 요청의 스레드를 쥔다 — 시한 안에 포기한다.

    잡는 쪽은 5초 뒤 놓는다. 시한이 없으면 기록은 그 5초를 다 기다리고, 있으면 그 전에 경고 한 줄로 끝난다.
    """
    marker = f"slots-lock-{time.time_ns()}"
    with psycopg.connect(DSN) as holder:
        holder.execute("LOCK TABLE kb_query_logs IN ACCESS EXCLUSIVE MODE")
        release = threading.Timer(5, holder.rollback)
        release.start()
        try:
            started = time.perf_counter()
            with caplog.at_level(logging.WARNING, logger=service.log.name):
                service._log_query(
                    DSN, client="http", tool="search_events", project="t_slots", query=marker,
                    params={}, results=[], with_paths=False, started=time.perf_counter(),
                )
            waited = time.perf_counter() - started
        finally:
            release.join()
    assert waited < 2, f"기록이 표 락 뒤에서 {waited:.1f}초 섰다"
    # 다른 까닭(INSERT 오류·연결 실패)으로 빨리 빠져도 시간·행 수 단언은 참이다 — 빠진 까닭이 락 시한인지 본다.
    # 이 로거의 기록만 본다 — `caplog.text` 는 루트로 올라온 다른 출처의 기록도 담는다
    assert any(
        r.name == service.log.name and "lock timeout" in r.getMessage() for r in caplog.records
    ), caplog.text
    with psycopg.connect(DSN) as conn:
        assert conn.execute("SELECT count(*) FROM kb_query_logs WHERE query = %s", (marker,)).fetchone() == (0,)


@needs_db
def test_the_query_log_is_written_when_every_slot_is_taken(monkeypatch):
    """원장 기록은 자리가 없어도 남는다 (D82 ③) — 0건 질의가 붐빌 때 사라지지 않게."""
    _slots(monkeypatch, 0)
    marker = f"slots-{time.time_ns()}"
    service._log_query(
        DSN, client="http", tool="search_events", project="t_slots", query=marker,
        params={}, results=[], with_paths=False, started=time.perf_counter(),
    )
    with psycopg.connect(DSN) as conn:
        try:
            got = conn.execute("SELECT hit_count FROM kb_query_logs WHERE query = %s", (marker,)).fetchall()
            assert got == [(0,)]
        finally:
            conn.rollback()
            conn.execute("DELETE FROM kb_query_logs WHERE query = %s", (marker,))
            conn.commit()
