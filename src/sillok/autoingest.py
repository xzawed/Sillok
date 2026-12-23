"""세션 시작 자동 색인 (D90 ① ②).

`sillok mcp` 가 뜨면 stdio 를 먼저 섬기고, 뒤의 데몬 스레드에서 한 번 돈다 —
`origin` 이 있으면 fetch(시한 20초, 실패해도 계속) → 대상 커밋(D88) → 가드(D89) → ingest.
결과는 **stderr 한 줄**이다. stdout 은 JSON-RPC 채널이라 한 글자도 쓰지 않는다 (D45).
여기서는 예외가 올라가지 않는다 — 자동 색인이 무엇으로 실패하든 도구는 응답한다.
"""

from __future__ import annotations

import logging
import sys
import threading

from . import gitsource, service
from .config import Config
from .ingest import printable

log = logging.getLogger(__name__)

_TAG = "자동 색인 (D90)"

# 건너뜀의 다음 걸음 (D89). `unknown-base` 는 대개 fetch 하지 않은 PC 다 — 거기서 `--force` 는 공유 색인을
# 그 PC 의 옛 커밋으로 되돌린다 — fetch 를 먼저 권하고 `--force` 는 그 뒤의 갈림길로만 적는다 (D89 대가, PR #163 리뷰).
_SKIP_HINTS = {
    "unknown-base": (
        " · 먼저 git fetch(얕으면 --unshallow) 뒤에 다시 — 그래도 같으면 라벨이 겹친 다른 저장소(SILLOK_PROJECT 로 가른다)인지"
        " 다시 쓴 기록(--force)인지 사람이 가린다"
    ),
    "diverged": " · 의도한 기록 재작성이면 --force",
    "other-origin": (
        " · 이 라벨의 색인은 다른 저장소의 것이다(kb_status 의 index_origin) — SILLOK_PROJECT 로 라벨을 가른다."
        " 저장소가 옮겨 간 것이면 origin 을 새 주소로 고치고 git fetch 한 뒤에 한 번 --force"
    ),
}
# 얕은 클론은 앞으로 간 커밋도 `diverged` 다 (D88 대가). 그대로 두면 세션마다 같은 줄이 나온다.
_SHALLOW_DIVERGED = " · 얕은 클론이다 — git fetch --unshallow origin 뒤에 다시. 그래도 같으면 의도한 기록 재작성일 때만 --force"


def skip_hint(reason: str, root: str) -> str:
    """건너뛴 사유의 다음 걸음 한 토막. 두 얼굴(`sillok ingest` · 자동 색인)이 같이 쓴다."""
    if reason == "diverged" and gitsource.is_shallow(root):
        return _SHALLOW_DIVERGED
    return _SKIP_HINTS.get(reason, "")


def _one_line(text: str) -> str:
    return " ".join(printable(text).split())


def run_once(cfg: Config, root: str | None, project: str | None) -> str:
    """한 번 돈다. stderr 에 쓸 한 줄을 돌려준다. 예외를 올리지 않는다."""
    try:
        fetched = ""
        if gitsource.has_origin(root):
            try:
                if not gitsource.fetch(root):
                    fetched = " · fetch 실패 — 있는 커밋으로 했다"
            except gitsource.FetchRefused as exc:
                fetched = f" · fetch 하지 않았다: {_one_line(str(exc))} — 있는 커밋으로 했다. 손으로 git fetch 를 돌리면 받아 온다"
        run = service.ingest(cfg.database_url, project, root, auto=True)
        if run["status"] == "skipped":
            reason = run["skip_reason"]
            if reason == "too-big":
                size = (f"색인에 실리는 크기가 {run['document_bytes']:,} 바이트다" if run["measured"] else
                        f"문서 파일만 {run['document_bytes']:,} 바이트다(실리는 크기는 재지 않았다 — 몇 배일 수 있다)")
                return (f"{_TAG}: 건너뜀 (too-big) — {size}. 자동으로는 실리는 크기 {service.AUTO_TOTAL_BYTES:,} 바이트까지 색인한다"
                        f" · 공유 DB 의 남은 용량을 보고 손으로 sillok ingest 를 돌린다 (D105){fetched}")
            return (f"{_TAG}: 건너뜀 ({reason}) — 커밋 {run['commit_sha'][:12]} 은 색인하지 않았다"
                    f"{skip_hint(reason, root)}{fetched}")
        line = (f"{_TAG}: run {run['run_id']} {run['status']} · 본 {run['files_seen']} · 바뀐 {run['files_changed']}"
                f" · 지운 {run['files_deleted']} · 못 실은 {run['files_failed']}")
        if run["status"] != "ok":
            try:
                reason = service.ingest_run_error(cfg.database_url, run["run_id"])
            except Exception:  # noqa: BLE001 - 덧붙임이다. 판정은 이미 줄에 있다
                reason = None
            if reason:
                line += f" — {_one_line(reason)}"
        return line + fetched
    except service.IngestLocked:
        return f"{_TAG}: 건너뜀 (locked) — 같은 라벨의 다른 색인이 돌고 있다"
    except service.ContractFailure as exc:
        return f"{_TAG}: 실패 — {_one_line(str(exc))}"
    except Exception as exc:  # noqa: BLE001 - 자동 색인은 세션을 죽이지 않는다
        # 예외 문구를 싣지 않는다 — psycopg 의 연결 오류는 DSN 을 실을 수 있다 (D21 의 INTERNAL 과 같은 이유).
        log.debug("자동 색인 실패", exc_info=True)
        return f"{_TAG}: 실패 — {type(exc).__name__}. 손으로 sillok ingest 를 돌리면 사유가 보인다"


def _report(cfg: Config, root: str, project: str) -> None:
    print(run_once(cfg, root, project), file=sys.stderr, flush=True)


def start(cfg: Config, root: str | None, project: str | None) -> threading.Thread | None:
    """켜졌으면 데몬 스레드로 `run_once` 를 한 번 돌린다. 꺼졌으면 None 이다.

    꺼지는 셋 — `SILLOK_AUTO_INGEST=0`(말없이) · Git 저장소가 아님(D90 ②) · 라벨이 없음(D90 ③).
    뒤의 둘은 사용자가 모르고 있을 수 있으니 stderr 에 한 줄로 알린다.
    """
    if not cfg.auto_ingest:
        return None
    if not root:
        reason = _one_line(service.closed_reason(cfg.workspace))
        print(f"{_TAG}: 꺼짐 — workspace 를 Git 저장소로 열 수 없다: {reason}", file=sys.stderr, flush=True)
        return None
    if not project:
        print(f"{_TAG}: 꺼짐 — 라벨이 없다. 올바른 SILLOK_PROJECT 를 둔다", file=sys.stderr, flush=True)
        return None
    thread = threading.Thread(target=_report, args=(cfg, root, project), name="sillok-autoingest", daemon=True)
    thread.start()
    return thread
