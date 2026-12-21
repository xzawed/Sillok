"""D36 의 창 — 원본은 커밋의 blob 바이트다 (D88). 순수 함수라 세 OS 에서 돈다."""

from __future__ import annotations

import pytest

from sillok import workspace


# --- 창 (순수) --------------------------------------------------------------


def test_empty_file_is_the_end_not_an_error():
    got = workspace.decode_window(b"", 0, 0)
    assert got == {
        "text": "",
        "offset": 0,
        "next_offset": 0,
        "total_bytes": 0,
        "truncated": False,
    }


def test_offset_at_the_end_is_the_end_not_an_error():
    """D36 가장자리 표: `offset == total_bytes` 는 끝이다."""
    got = workspace.decode_window(b"", 9, 9)
    assert got["text"] == ""
    assert got["next_offset"] == 9
    assert got["truncated"] is False


def test_offset_past_the_end_is_validation():
    with pytest.raises(workspace.OffsetInvalid):
        workspace.decode_window(b"", 10, 9)


def test_negative_offset_is_validation():
    with pytest.raises(workspace.OffsetInvalid):
        workspace.decode_window(b"", -1, 9)


def test_offset_off_a_character_boundary_is_validation():
    """관대한 디코더는 그 바이트들을 조용히 먹어 `next_offset` 이 영영 지나치게 만든다 (D36)."""
    raw = "가나다".encode("utf-8")
    with pytest.raises(workspace.OffsetInvalid):
        workspace.decode_window(raw[1:], 1, len(raw))


def test_broken_utf8_at_offset_zero_is_not_an_offset_problem():
    """offset 0 은 언제나 문자 경계다. 여기서 터지면 파일이 UTF-8 이 아니다 —
    계약에 답이 없으므로 D21 의 포괄 예외(INTERNAL)로 간다."""
    with pytest.raises(UnicodeDecodeError):
        workspace.decode_window(b"\xff\xfe", 0, 2)


def test_incomplete_tail_sequence_is_dropped():
    """끝의 불완전한 시퀀스는 버린다 — 그 글자는 **다음 창**이지 건너뛴 것이 아니다."""
    raw = ("가" * 10).encode("utf-8")
    got = workspace.decode_window(raw[:29], 0, len(raw))
    assert got["text"] == "가" * 9
    assert got["next_offset"] == 27
    assert got["truncated"] is True


def test_window_cuts_at_the_character_limit():
    raw = ("가" * (workspace.WINDOW_CHARS + 100)).encode("utf-8")
    got = workspace.decode_window(raw[: workspace.WINDOW_BYTES], 0, len(raw))
    assert len(got["text"]) == workspace.WINDOW_CHARS
    # next_offset 은 **실제로 실은 글자**의 바이트 수다. 잘라 낸 글자는 다음 창이다.
    assert got["next_offset"] == len(got["text"].encode("utf-8"))
    assert got["truncated"] is True


def test_truncated_is_exactly_the_inequality():
    """`truncated` 를 따로 판단하지 않는다 — `next_offset < total_bytes` 와 같은 뜻이다 (D36)."""
    raw = "abc".encode("utf-8")
    for offset in (0, 1, 2, 3):
        got = workspace.decode_window(raw[offset:], offset, len(raw))
        assert got["truncated"] == (got["next_offset"] < got["total_bytes"])


def test_window_bytes_leaves_room_for_a_split_sequence():
    """`4000*4 + 3` 은 D36 이 못 박은 값이다.

    창 크기도 **숫자로** 못 박는다. 상수끼리만 비교하면 4000 을 8000 으로 바꿔도
    검사가 전부 초록이다 — 큰 파일은 여전히 쪼개지므로 타일링 검사도 통과한다 (Grok 지적).
    """
    assert workspace.WINDOW_CHARS == 4000
    assert workspace.WINDOW_BYTES == workspace.WINDOW_CHARS * 4 + 3


# --- 창 (blob 바이트, D88) --------------------------------------------------


def test_window_walks_the_whole_blob_in_order():
    """창을 이어 붙이면 blob 전체다 — `next_offset` 이 건너뛰지 않는다는 증거다."""
    raw = "".join(f"{i}번째 줄 가나다\n" for i in range(900)).encode("utf-8")
    offset, parts = 0, []
    while True:
        got = workspace.window(raw, offset)
        parts.append(got["text"])
        assert got["total_bytes"] == len(raw)
        if not got["truncated"]:
            break
        assert got["next_offset"] > offset, "창이 전진하지 않는다"
        offset = got["next_offset"]
    assert "".join(parts).encode("utf-8") == raw
    assert len(parts) > 1, "한 창에 다 들어가면 이 검사가 아무것도 보지 않는다"


def test_window_keeps_the_blobs_bytes():
    """`text` 는 원본 바이트를 그대로 푼 것이다 — CR 을 접지 않는다 (D41). 세 숫자는 blob 의 바이트다 (D88)."""
    got = workspace.window(b"a\r\nb", 0)
    assert got["text"] == "a\r\nb" and got["total_bytes"] == 4 and got["next_offset"] == 4


def test_window_offset_rules_are_the_same():
    with pytest.raises(workspace.OffsetInvalid):
        workspace.window(b"abc", 4)
    with pytest.raises(workspace.OffsetInvalid):
        workspace.window(b"abc", -1)
    with pytest.raises(workspace.OffsetInvalid):
        workspace.window("가".encode(), 1)
    assert workspace.window(b"abc", 3)["text"] == ""


def test_the_filesystem_walk_is_gone():
    """D88 — 작업 트리의 파일을 여는 길이 남지 않는다."""
    for name in ("open_regular", "require_flags", "flags_supported", "PlatformUnsupported", "read_window", "read_all"):
        assert not hasattr(workspace, name), name
