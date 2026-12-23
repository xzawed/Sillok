"""stderr 에 한 줄. 듣는 쪽이 없어도 하던 일은 끝낸다."""

from __future__ import annotations

import sys


def say(text: str) -> None:
    """`sillok mcp` 의 stderr 는 클라이언트가 쥔 파이프다. 그쪽이 닫혔다고 확인이나 도구 호출이 죽지 않는다 (D104 ②)."""
    if sys.stderr is None:  # 닫힌 채로 떴다. `print(file=None)` 은 stdout 에 쓴다 — 그것은 JSON-RPC 채널이다 (D45)
        return
    try:
        print(text, file=sys.stderr, flush=True)
    except (OSError, ValueError):  # 읽는 끝이 닫혔다 · 스트림이 닫혔다
        pass
