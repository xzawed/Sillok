"""`get_file` 의 창 (D36 · D41 · D88).

**여기에는 DB 도 파일시스템도 없다.** *무엇을 열어도 되는가*는 `service` 가 `kb_documents` 로 판정하고
(색인이 곧 허용 목록이다, D36), 원본 바이트는 `gitsource` 가 그 행의 커밋에서 읽는다 (D88).
이 모듈은 받은 바이트에서 4000자 창 하나를 자른다.

옛 D36 의 걸음(뿌리 서술자에서 링크를 따르지 않고 한 성분씩)은 D88 이 걷어냈다 — 작업 트리의 파일을 열지 않으니
링크·FIFO·경합을 막을 자리가 없고, 그 걸음이 POSIX 전용이라 Windows 에서 `get_file` 과 ingest 가 돌지 않았다.
"""

from __future__ import annotations

import codecs

# D36. D30 의 청크 하드 상한과 같은 값이다 — 응답은 파일이 아니라 창이다.
WINDOW_CHARS = 4000
# UTF-8 은 글자당 최대 4바이트. +3 은 창 끝에서 잘린 시퀀스를 알아보기 위한 여유다 (D36).
WINDOW_BYTES = WINDOW_CHARS * 4 + 3


class OffsetInvalid(Exception):
    """`offset` 이 음수·파일 밖·문자 경계가 아니다. `VALIDATION` 으로 나간다 (D36)."""


def _check_offset(offset: int, total_bytes: int) -> None:
    if offset < 0:
        raise OffsetInvalid(f"offset must not be negative: {offset}")
    if offset > total_bytes:
        # 같은 값은 오류가 아니라 끝이다 (D36 가장자리 표).
        raise OffsetInvalid(f"offset {offset} is past the end of the file")


def decode_window(chunk: bytes, offset: int, total_bytes: int) -> dict[str, object]:
    """창 하나를 만든다. **순수 함수다** — 파일이 없어도 검사할 수 있다.

    디코드는 strict 다. 관대한 디코더는 경계가 아닌 바이트들을 조용히 먹어
    `next_offset` 이 영영 그것들을 지나치게 만든다 (D36).
    """
    _check_offset(offset, total_bytes)

    decoder = codecs.getincrementaldecoder("utf-8")("strict")
    try:
        # final=False. 끝의 불완전한 시퀀스는 버린다 — 그 글자는 **다음 창**이다.
        text = decoder.decode(chunk, False)
    except UnicodeDecodeError as exc:
        if exc.start == 0 and offset > 0:
            raise OffsetInvalid("offset is not a character boundary") from None
        # offset 0 은 언제나 문자 경계다. 여기서 터졌으면 파일이 UTF-8 이 아니다 —
        # 색인 뒤에 바뀐 것이고, 계약에 답이 없으므로 D21 의 포괄 예외에 맡긴다 (INTERNAL).
        raise

    text = text[:WINDOW_CHARS]
    # 잘라 낸 글자는 건너뛴 것이 아니라 다음 창이다. 그래서 실제로 실은 글자만 센다.
    next_offset = offset + len(text.encode("utf-8"))
    return {
        "text": text,
        "offset": offset,
        "next_offset": next_offset,
        # truncated 는 별도로 판단하지 않는다 — 이 부등식과 같은 뜻이다 (D36).
        "total_bytes": total_bytes,
        "truncated": next_offset < total_bytes,
    }


def window(raw: bytes, offset: int) -> dict[str, object]:
    """blob 전체에서 창 하나. 크기 상한은 두지 않는다 — 큰 파일도 창으로 잘린다 (D36).

    `offset`·`next_offset`·`total_bytes` 는 **blob 의 바이트**다 (D88) — 작업 트리의 줄끝과 무관하게
    어느 PC 에서나 같은 자리를 가리킨다.
    """
    total_bytes = len(raw)
    _check_offset(offset, total_bytes)
    return decode_window(raw[offset : offset + WINDOW_BYTES], offset, total_bytes)
