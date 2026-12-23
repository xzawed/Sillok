"""5단계 ingest 의 순수 로직 (D30).

DB 가 필요 없다. 그래서 이 파일은 호스트에서도 전부 돈다 —
D22 가 남긴 숙제(`test` 이미지에 `docs/`·`adr/` 가 없다)를 `tmp_path` 로 우회한다.
작업 트리를 마운트하지 않는 이유는 그러면 검사가 저장소의 지금 내용에 묶여
문서를 고칠 때마다 깨지기 때문이다.
"""

from __future__ import annotations

import hashlib
import os
import sys

import pytest

from sillok import gitsource, ingest

FM = "---\ntitle: T\ndoc_type: other\nstatus: current\nmodule: null\n---\n\n"


def write(root, rel, text, encoding="utf-8"):
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode(encoding) if isinstance(text, str) else text)
    return path


# --- 정규화와 해시 (D30 §2) -------------------------------------------------


def test_line_endings_do_not_change_the_hash():
    """같은 커밋을 두 OS 에서 색인하면 전량 재색인이 되던 것을 막는 규칙이다.

    마크다운은 인덱스가 LF 이고, `core.autocrlf=true` 로 꺼낸 Windows 작업 트리에서는 CRLF 다 (D30).
    """
    lf = ingest.normalize(b"# T\n\n\xea\xb0\x80\n")
    crlf = ingest.normalize(b"# T\r\n\r\n\xea\xb0\x80\r\n")
    cr = ingest.normalize(b"# T\r\r\xea\xb0\x80\r")
    assert lf == crlf == cr
    assert ingest.content_hash(lf) == ingest.content_hash(crlf)


def test_leading_bom_is_stripped():
    """게이트의 front matter 정규식이 선행 BOM 을 허용한다 (D29).

    벗기지 않으면 같은 문서를 게이트는 읽고 ingest 는 못 읽는다.
    """
    assert ingest.normalize("﻿# T\n".encode()) == "# T\n"


def test_hash_is_a_function_of_the_body_only():
    """path·project 를 섞으면 체크아웃 한 번이 전 문서를 변경으로 만든다.

    알려진 값을 못 박는다. 같은 입력이 같은 값을 낸다는 것만 보면
    해시를 상수로 바꿔도 이 검사가 초록으로 남는다.
    """
    known = "0b46e6c5da8bebfeae63a03e8ff0b3f1d0f8cf7d2ef1e37f9f8a6a3d2f0a5b09"
    assert ingest.content_hash("가나다\n") == hashlib.sha256("가나다\n".encode()).hexdigest()
    assert len(ingest.content_hash("x")) == 64
    assert ingest.content_hash("x").islower()
    # 본문이 다르면 값이 다르다.
    assert ingest.content_hash("a") != ingest.content_hash("b")
    assert known != ingest.content_hash("a")  # 상수가 아니다


def test_nothing_else_is_normalized():
    """후행 공백을 다듬지 않고 마지막 개행을 더하지도 빼지도 않는다."""
    assert ingest.normalize(b"a  \n\nb") == "a  \n\nb"


def test_undecodable_bytes_fail_the_run():
    """그 파일만 건너뛰지 않는다 — 조용히 빠진 문서는 검색 0건과 구분되지 않는다."""
    with pytest.raises(ingest.DecodeFailed):
        ingest.normalize(b"\xff\xfe\x00binary", "docs/x.md")


# --- 스캔 (D30 §1 · D88) ----------------------------------------------------
# 원천은 커밋 트리다 (D88). 항목은 `ls-tree` 의 것이고 판정은 순수 함수라 git 없이 잰다.
# 커밋에서 실제로 읽는 길은 tests/test_gitsource.py 와 DB 검사가 잰다.

E = gitsource.Entry
BLOB = "100644"


def entries(*specs) -> list[gitsource.Entry]:
    """`경로` 만 주면 문서 blob, `(경로, 모드)` 면 그 모드. oid 는 경로에서 만든 가짜 값이다."""
    out = []
    for spec in specs:
        path, mode = (spec, BLOB) if isinstance(spec, str) else spec
        out.append(E(path, mode, hashlib.sha1(path.encode("utf-8", "surrogateescape")).hexdigest()))
    return out


def test_scan_takes_only_md_inside_the_d9_paths():
    files, skipped = ingest.scan_tree(entries(
        ("docs", "040000"), ("adr", "040000"), ("src", "040000"),  # 뿌리 한 층의 디렉터리는 판정하지 않는다
        "docs/a.md", "adr/b.md", "README.md", "README.ko.md", "docs/skills/example.json",
        "src/x.md",       # D9 경로 밖
        "notes.md",       # 루트지만 README 가 아니다
        "docs/UPPER.MD",  # 대소문자를 접지 않는다
    ))
    assert [f.path for f in files] == ["README.ko.md", "README.md", "adr/b.md", "docs/a.md"]
    # 제외한 것은 조용히 사라지지 않는다. D9 경로 밖은 애초에 대상이 아니라 보고하지 않는다.
    assert skipped == [
        ingest.Skipped("docs/UPPER.MD", "not-md"),
        ingest.Skipped("docs/skills/example.json", "not-md"),
    ]


def test_scan_carries_the_blob_and_takes_the_exec_bit():
    """읽을 blob 은 항목의 oid 다 (D88). 실행 비트(`100755`)도 문서다."""
    given = entries("docs/a.md", ("docs/run.md", "100755"))
    files, _ = ingest.scan_tree(given)
    assert {f.path: f.oid for f in files} == {e.path: e.oid for e in given}


def test_scan_order_is_utf8_byte_ascending():
    """git 이 주는 순서에 기대지 않는다 — 부분 run 이 재현돼야 한다 (D23 선례)."""
    files, _ = ingest.scan_tree(entries("docs/z.md", "docs/a.md", "docs/가.md", "docs/M.md"))
    paths = [f.path for f in files]
    assert paths == sorted(paths, key=lambda p: p.encode("utf-8"))
    assert paths == ["docs/M.md", "docs/a.md", "docs/z.md", "docs/가.md"]


def test_scan_skips_dot_git_and_node_modules():
    """D47 의 이름이 경로의 어느 성분이든 보지 않는다. 주입은 **D9 경로 안**이어야 이 규칙을 문다."""
    files, skipped = ingest.scan_tree(entries(
        "docs/a.md", "docs/.git/x.md", "docs/node_modules/x.md", "docs/sub/.venv/y.md", "adr/__pycache__/z.json",
    ))
    assert [f.path for f in files] == ["docs/a.md"]
    assert skipped == []


def test_symlinks_are_reported_not_followed():
    """링크 blob 의 내용은 대상 경로다 — 문서가 아니다 (D30 §1)."""
    files, skipped = ingest.scan_tree(entries("docs/real.md", ("docs/link.md", "120000")))
    assert [f.path for f in files] == ["docs/real.md"]
    assert skipped == [ingest.Skipped("docs/link.md", "symlink")]


def test_a_linked_top_level_docs_is_reported_not_dropped():
    """`docs` 자체가 링크면 `docs/` 접두 판정에 걸리지 않아 **조용히 사라졌다** (2026-09-26 감사, 2026-12-21 커밋 트리에서 다시 잼).
    그 아래 행이 전부 삭제 후보가 됐다 — D30 §1 의 `조용히 사라지지 않는다` 가 한 층 위에서 깨진 것이다."""
    files, skipped = ingest.scan_tree(entries("adr/b.md", ("docs", "120000")))
    assert [f.path for f in files] == ["adr/b.md"]
    assert skipped == [ingest.Skipped("docs", "symlink")]


def test_a_top_level_link_outside_the_d9_paths_is_not_reported():
    """대조군. `docsx` 는 D9 경로가 아니다 — 판정은 `이름 + '/'` 가 D9 인가이지 접두 문자열이 아니다."""
    _, skipped = ingest.scan_tree(entries("docs/a.md", ("docsx", "120000"), ("srcmod", "160000")))
    assert skipped == []


def test_a_submodule_is_reported_as_submodule():
    """서브모듈은 다른 저장소의 커밋을 가리킬 뿐 이 트리에 내용이 없다 (D88)."""
    files, skipped = ingest.scan_tree(entries("docs/a.md", ("docs/sub", "160000"), ("adr", "160000")))
    assert [f.path for f in files] == ["docs/a.md"]
    assert skipped == [ingest.Skipped("adr", "submodule"), ingest.Skipped("docs/sub", "submodule")]


def test_an_unknown_mode_is_not_read():
    """커밋 트리에는 FIFO 가 없다. 모르는 모드가 오면 읽지 않고 사유를 남긴다 (D70 ①) — `.md` 가 아니면 `not-md` 다."""
    files, skipped = ingest.scan_tree(entries("docs/a.md", ("docs/x.md", "100664"), ("docs/y.json", "100664")))
    assert [f.path for f in files] == ["docs/a.md"]
    assert skipped == [ingest.Skipped("docs/x.md", "not-regular"), ingest.Skipped("docs/y.json", "not-md")]


def test_an_undecodable_non_md_name_is_skipped_with_a_display_path():
    """`ls-tree -z` 의 비-UTF-8 바이트는 `surrogateescape` 로 온다. 정렬이 터지면 **이미지 하나로 매 run 이 사유 없이**
    `failed` 였다 (D70 ②). 표시형은 삭제 키가 아니다 — `exact` 가 그것을 싣는다."""
    files, skipped = ingest.scan_tree(entries("docs/a.md", "docs/\udcff.json"))
    assert [f.path for f in files] == ["docs/a.md"]
    assert skipped == [ingest.Skipped("docs/\\udcff.json", "not-md", exact=False)]


def test_an_undecodable_md_name_is_a_document_that_cannot_be_stored():
    """건너뛰면 옛 청크가 `ok` 인 채 남는다 — NUL 을 skip 으로 두지 않은 이유와 같다 (D30 §2 · D70 ②).
    스캔은 터뜨리지 않고 표시만 한다 — 실패는 정렬 순서의 제자리에서 service 가 낸다."""
    files, skipped = ingest.scan_tree(entries("docs/a.md", "docs/\udcff.md"))
    assert [(f.path, f.storable) for f in files] == [("docs/a.md", True), ("docs/\udcff.md", False)]
    assert skipped == []
    assert "docs/\\udcff.md" in str(ingest.unstorable(files[1]))


def test_the_old_walk_is_gone():
    """D88 — 작업 트리를 걷는 길이 남지 않는다. 남으면 OS 별 방어 코드가 되살아난다."""
    assert not hasattr(ingest, "scan")
    assert not hasattr(ingest, "_walk")


# --- 진단 문자열의 표시형 (D32) ----------------------------------------------


def test_printable_escapes_what_can_forge_or_cut_a_line():
    """제어·줄 구분·양방향 서식·짝 없는 서로게이트. 경로의 줄바꿈이 첫 줄 규칙으로 사유를 잘랐고
    ESC 가 운영자 터미널에 그대로 닿았다 (2026-09-26 감사)."""
    raw = "docs/a\nb\x1b[1m\x7f\x85 ‮⁦\udcff.md"
    assert ingest.printable(raw) == (
        "docs/a\\x0ab\\x1b[1m\\x7f\\x85\\u2028\\u202e\\u2066\\udcff.md"
    )


def test_printable_leaves_ordinary_names_alone_and_is_idempotent():
    plain = "docs/한글 이름 (초안) — v2.md"
    assert ingest.printable(plain) == plain
    once = ingest.printable("docs/a\tb.md")
    assert ingest.printable(once) == once


# --- front matter 와 메타 (D30 §7 · D29) ------------------------------------


def test_front_matter_null_becomes_none():
    """색인 대상 문서가 전부 module: null 이다. 없으면 문자열 "null" 이 들어간다."""
    meta = ingest.derive_meta("docs/a.md", FM + "본문\n")
    assert meta == {"title": "T", "doc_type": "other", "status": "current", "module": None}


@pytest.mark.parametrize(
    ("raw", "want"),
    [('"current"', "current"), ("'draft'", "draft"), ('"Accepted"', "Accepted"), ('" current "', "current"), ('"', '"'), ("'x\"", "'x\"")],
)
def test_the_quotes_around_a_foreign_status_are_yaml(raw, want):
    """`status: "current"` 가 따옴표째 실리면 `status=current` 필터에서 표시 없이 빠진다 (D98 ⑤, #171 1차 리뷰)."""
    meta = ingest.derive_meta("docs/a.md", f"---\ntitle: T\ndoc_type: {raw}\nstatus: {raw}\nmodule: null\n---\n\nx\n")
    assert (meta["doc_type"], meta["status"]) == (want, want)


@pytest.mark.parametrize("raw", ["", "null", '""', "''", '" "'])
def test_an_empty_taxonomy_value_falls_back_however_it_is_quoted(raw):
    meta = ingest.derive_meta("docs/a.md", f"---\ntitle: T\ndoc_type: {raw}\nstatus: {raw}\nmodule: null\n---\n\nx\n")
    assert (meta["doc_type"], meta["status"]) == ("other", "current")


def test_front_matter_value_comment_is_stripped():
    text = "---\ntitle: T  # 주석\ndoc_type: api\nstatus: draft\nmodule: auth\n---\n\n본문\n"
    meta = ingest.derive_meta("docs/a.md", text)
    assert meta["title"] == "T"
    assert meta["module"] == "auth"


def test_missing_front_matter_falls_back_to_ddl_defaults():
    """D5 가 말하는 다른 project 에서는 front matter 가 없는 것이 정상이다."""
    meta = ingest.derive_meta("docs/a.md", "# 제목\n\n본문\n")
    assert meta["doc_type"] == "other"
    assert meta["status"] == "current"
    assert meta["module"] is None


def test_root_readme_meta_is_derived_from_the_path_and_first_h1():
    """D29. 루트 README* 는 front matter 를 갖지 않는다."""
    text = '<div align="center">\n\n# Sillok · 실록\n\n본문\n'
    assert ingest.derive_meta("README.md", text) == {
        "title": "Sillok · 실록",
        "doc_type": "readme",
        "status": "current",
        "module": None,
    }
    # 두 README 의 H1 이 같아 title 이 겹친다. 받아들인 대가다 — 구분은 path 가 한다.
    assert ingest.derive_meta("README.ko.md", text)["title"] == "Sillok · 실록"


def test_h1_inside_a_code_fence_is_not_a_title():
    assert ingest.first_h1("```\n# 가짜\n```\n\n# 진짜\n") == "진짜"


def test_h1_strips_inline_markup():
    assert ingest.first_h1("# **굵은** `코드` [링크](http://x)\n") == "굵은 코드 링크"


# --- 인라인 마크업 (D29 — 2026-09-26 감사 F099) ---------------------------------

# 표는 두 번 쓰인다 — 각 줄의 기대값 검사와 유도 규칙의 digest(D71). 규칙을 바꾸면 여기 줄이 바뀌고 판이 오른다.
_STRIP_CASES = [
    # 코드 스팬 안은 글자 그대로다 — `event_stats` 가 `eventstats` 였다.
    ("`event_stats` 응답", "event_stats 응답"),
    ("루트 `README*`", "루트 README*"),
    ("`docs/**`·`adr/**`", "docs/**·adr/**"),
    ("``a`b_c``", "a`b_c"),
    ("`` a_b ``", "a_b"),
    ("`[not](url)`", "[not](url)"),
    # 링크·이미지는 표시 텍스트만. 링크 텍스트의 강조는 그 안에서만 짝을 짓고, 코드 스팬이 링크 괄호보다 먼저다.
    ("[`a_b`](http://x) 끝", "a_b 끝"),
    ("![그림](a.png) 설명", "그림 설명"),
    ("*a [b* c](d)", "*a b* c"),
    ("[`a](b)`", "[a](b)"),
    # 강조는 짝이 맞는 구분자만 지운다 — CommonMark 의 강조 처리 그대로 (markdown-it-py 와 대조, 2026-09-26 리뷰).
    ("**검증하다**", "검증하다"),
    ("_이탤릭_", "이탤릭"),
    ("**굵은**다", "굵은다"),
    ("***a**", "*a"),
    ("*foo**bar*", "foo**bar"),
    ("**a*b*c**", "abc"),
    ("*a **b***", "a b"),
    ("1*2**3", "1*2**3"),
    # 코드 스팬 밖의 글롭 하나는 글자다 — 3의 배수 규칙이 없으면 `docs/*/.md` 가 됐다.
    ("docs/**/*.md", "docs/**/*.md"),
    ("**/*.md", "**/*.md"),
    # 둘이면 CommonMark 가 그 사이를 굵게 본다 — GitHub 가 보여 주는 글자가 이것이다 (markdown-it-py 와 같다).
    # 식별자를 지키려면 코드 스팬에 넣는다.
    ("docs/**/*.md 와 src/**/*.py", "docs//*.md 와 src//*.py"),
    # 단어 안의 `_` 는 글자다. 짝 없는 `*` 도 글자다.
    ("snake_case 이름", "snake_case 이름"),
    ("a_b_c 와 D30_x_y", "a_b_c 와 D30_x_y"),
    ("2*3", "2*3"),
    ("a ` b_c", "a ` b_c"),
    # 백슬래시 이스케이프는 그 글자다.
    (r"\*별\* 과 \_밑줄\_", "*별* 과 _밑줄_"),
    (r"\[x\] 와 \`y\`", "[x] 와 `y`"),
]


@pytest.mark.parametrize("raw, want", _STRIP_CASES)
def test_strip_inline_keeps_code_spans_and_strips_only_real_markup(raw, want):
    assert ingest.strip_inline(raw) == want


@pytest.mark.parametrize(
    "heading",
    [
        "_a " * 11_000 + "a* " * 11_000,  # 짝 없는 닫는 구분자가 여는 것 더미를 매번 다시 훑었다
        "".join("`" * k + "x" for k in range(1, 500)),  # 못 닫는 백틱 줄기마다 줄 끝까지 다시 훑었다
        "[" * 100_000,  # 실패한 링크 시도를 되풀이했다 (옛 정규식도 제곱이었다)
        "*" * 100_000 + "a" + "_" * 100_000,
        "!*a" * 20_000 + "_**" * 20_000,  # 바닥으로 적어 둔 구분자가 목록에서 빠져 매번 처음까지 걸었다 (#179 리뷰)
    ],
    # 입력 자체를 id 로 쓰면 pytest 가 그것을 환경 변수에 넣어 Windows 의 32767자 한도에 걸린다.
    ids=["unmatched-closers", "unclosed-backtick-runs", "brackets", "long-runs", "removed-bottom"],
)
def test_strip_inline_is_near_linear(heading):
    """ingest 는 모든 헤딩을 이 함수에 넣고 run 내내 락을 쥔다 (D32). 처음 구현은 3만 자에 1.4초, 12만 자에 20초였다
    (2026-09-26 리뷰 실측) — #73(D71)이 없앤 `\\s+#.*$` 과 같은 부류다."""
    import time

    started = time.perf_counter()
    ingest.strip_inline(heading)
    assert time.perf_counter() - started < 0.5


def test_heading_path_keeps_identifiers_inside_code_spans():
    pieces = ingest.chunk("## `event_stats` 응답\n\n본문\n")
    assert pieces[0].heading_path == "event_stats 응답"


# --- 메타 파서의 가장자리 (D29 · D30 §7 — 2026-09-26 감사 F020) --------------------


def test_tilde_is_not_null():
    """D30 §7 은 빈 값과 `null` 만 NULL 이다. 코드가 적힌 적 없는 `~` 까지 접고 있었다."""
    text = "---\ntitle: T\ndoc_type: other\nstatus: current\nmodule: ~\n---\n\n본문\n"
    assert ingest.derive_meta("docs/a.md", text)["module"] == "~"
    assert ingest.derive_meta("docs/a.md", FM + "본문\n")["module"] is None


def test_an_empty_title_with_front_matter_stays_null():
    """H1 유도는 front matter 가 **없을 때만**이다 (D30 §7). front matter 안의 `# 주석` 줄도 제목이 아니다."""
    for title in ("", "null"):
        text = f"---\ntitle: {title}\n# 주석\ndoc_type: other\nstatus: current\nmodule: null\n---\n\n# 본문 제목\n"
        assert ingest.derive_meta("docs/a.md", text)["title"] is None


def test_a_readme_with_front_matter_looks_for_its_h1_after_it():
    """README 는 front matter 를 갖지 않는다(D29). 다른 project 의 README 에 있으면 안의 `# 주석` 이 제목이 됐다."""
    text = "---\ntitle: x\n# 주석\n---\n\n# 진짜\n"
    assert ingest.derive_meta("README.md", text)["title"] == "진짜"


_H1_CASES = [
    # D29: HTML 블록(6형)은 지나가고 빈 줄에서 끝난다. 빈 줄 없이 블록 안에 든 `# ` 를 제목으로 잡았다.
    ('<div align="center">\n# 가짜\n\n# 진짜\n', "진짜"),
    ('<div align="center">\n\n# Sillok · 실록\n', "Sillok · 실록"),
    # 6형이 아닌 태그는 블록을 열지 않는다.
    ("<span>x</span>\n# 제목\n", "제목"),
    # 빈 `# ` 도 첫 H1 이다 — 텍스트가 비어 NULL 이 되고 다음 H1 으로 넘어가지 않는다 (지금 동작 그대로).
    ("# \n# 두번째\n", None),
    ("#붙음\n", None),
    ("```\n# 가짜\n```\n\n# 진짜\n", "진짜"),
    ("~~~\n# 가짜\n~~~\n\n# 진짜\n", "진짜"),
    # 펜스 판정은 게이트의 fenceStep 과 같다 (2026-12-18 감사) — 기대값은 GitHub 렌더로 쟀다.
    # 백틱 정보 문자열에 백틱이 있으면 펜스가 아니다. 예전에는 이 줄이 펜스를 열어 뒤 제목이 전부 사라졌다.
    ("```x``` intro\n\n# 진짜\n", "진짜"),
    # 물결 정보 문자열에는 백틱이 있어도 된다.
    ("~~~ a`b\nx\n~~~\n# 물결\n", "물결"),
    # U+2028 도 정보 문자열의 글자다 (GitHub 렌더 — 게이트의 JS 정규식만 다르다).
    ("~~~ a\u2028b\n# 안\n~~~\n# 뒤\n", "뒤"),
    # 닫는 줄 뒤에 글이 오면 닫지 않는다. 예전에는 닫아 펜스 안의 `# 여전히` 를 제목으로 잡을 수 있었다.
    ("```\n# 가짜\n``` x\n# 여전히\n```\n\n# 밖\n", "밖"),
    # `search` 는 GitHub(cmark-gfm)의 6형 태그가 아니다 — 게이트의 HTML_BLOCK_TAGS 와 같다.
    ("<search> hi\n# 제목\n", "제목"),
    # 6형 블록 안의 펜스 줄은 펜스가 아니다 — 블록은 빈 줄에서 끝나고 그 뒤 H1 이 제목이다. 예전에는 그 줄이 닫히지 않는
    # 펜스를 열어 NULL 이었다 (2026-12-18 감사 P13). 기대값은 GitHub 렌더로 쟀다 (2026-12-19 `gh api markdown`)
    ('<div align="center">\n```\n</div>\n\n# 제목\n', "제목"),
    ("<div>\n~~~\n</div>\n\n# 제목\n", "제목"),
    # 블록이 끝난 뒤의 펜스 줄은 펜스다 — 그 안의 `# 밖` 은 제목이 아니고 앞의 `# 안` 이 제목이다
    ("<div>\n```\n\n# 안\n```\n\n# 밖\n", "안"),
    # 펜스 안의 `<div>` 는 블록을 열지 않는다
    ("```\n<div>\n```\n# 펜스뒤\n", "펜스뒤"),
    # 태그 이름 뒤의 `\v` · `\f` 도 6형 블록을 연다 — 블록 안의 `# A` 는 제목이 아니다 (#152 1차 리뷰, GitHub 렌더)
    ("<div\x0bx>\n# A\n\n# B\n", "B"),
    ("<div\x0cx>\n# A\n\n# B\n", "B"),
]


@pytest.mark.parametrize("text, want", _H1_CASES)
def test_first_h1_passes_html_blocks_and_fences(text, want):
    assert ingest.first_h1(text) == want


# --- 선형 파서 (Sonar S8786) --------------------------------------------------

_HEADING_CASES = [
    ("####### 일곱\n본문\n", [None]),
    ("#\t탭\n본문\n", ["탭"]),
    ("###### 여섯\n본문\n", ["여섯"]),
    # 청크는 D30 §5 그대로 HTML 블록을 보지 않는다.
    ("<div>\n# 안\n본문\n", [None, "안"]),
    # 인라인 코드 줄은 펜스를 열지 않는다 (2026-12-18 감사 — 예전에는 `['A']`).
    ("# A\n\n```x``` is inline code\n\n## B\n\nbody\n", ["A", "A > B"]),
    # 닫는 줄은 여는 길이 이상이어야 한다.
    ("````\n```\n# 안\n````\n# 뒤\n본문\n", [None, "뒤"]),
]


@pytest.mark.parametrize("text, want", _HEADING_CASES)
def test_atx_heading_recognition_is_unchanged(text, want):
    assert [c.heading_path for c in ingest.chunk(text)] == want


_COMMENT_CASES = [
    ("T  # 주석", "T"),
    ("C# 가이드", "C# 가이드"),
    ("foo  # a # b", "foo"),
    # 콜론 뒤의 공백 다음 `#` 은 주석이다 — 값이 빈다 (게이트와 같다, 지금 동작 그대로).
    ("#맨앞", ""),
]


def _title_of(value: str) -> str:
    return ingest.split_front_matter(f"---\ntitle: {value}\n---\n")[0]["title"]


@pytest.mark.parametrize("value, want", _COMMENT_CASES)
def test_front_matter_comment_cut_is_unchanged(value, want):
    assert _title_of(value) == want


def test_a_long_whitespace_value_is_parsed_in_linear_time():
    """`\\s+#.*$` 는 `#` 없는 긴 공백에서 자리마다 다시 시도해 제곱 시간이 걸렸다."""
    import time

    started = time.perf_counter()
    title = _title_of("T" + " " * 50_000 + "x")
    assert time.perf_counter() - started < 0.5
    assert title.endswith("x")


# --- 유도 규칙의 판 (D71) --------------------------------------------------------

# 규칙이 닿는 가장자리를 담은 고정 표본이다. 위의 표들도 함께 digest 에 들어간다.
# 규칙을 바꾸는 변경은 그 경우를 표본이나 표에 더한다 (D71 이 닫지 않는 것).
_DERIVATION_SAMPLE = {
    "docs/rule-first.md": "---\n\n# 소개\n\n본문: 값\n\n---\n\n# 다음\n",  # 구분선 사이의 글은 본문이다 (D106)
    "README.md": '<div align="center">\n# 가짜\n\n# 진짜 `a_b` **굵게**\n\n소개\n',
    "README.ko.md": "---\ntitle: x\n# 주석\n---\n\n# 진짜\n",
    "docs/a.md": (
        "---\ntitle: T  # 주석\ndoc_type: other\nstatus: current\nmodule: ~\n---\n\n"
        "서두\n\n# 하나 `event_stats`\n\n본문 가\n\n### `README*` [링크](x) _기울임_\n\n본문 나\n\n"
        "```\n# 펜스 안\n```\n\n## snake_case 2*3 \\*별\\*\n\n본문 다\n\n제목\n===\n\n<div>\n# 블록 안\n</div>\n"
    ),
    "docs/b.md": "---\ntitle:\n# 주석\ndoc_type: api\nstatus: draft\nmodule: null\n---\n\n# 본문 제목\n\n본문\n",
    "docs/c.md": "<p>\n# 가짜\n</p>\n\n# 제목 ***a** \n\n본문\n",
    # 청크의 상한 셋(1200 소프트 · 4000 하드 · 줄 하나)과 `~~~` 펜스.
    "docs/long.md": (
        FM + "# 긴\n\n" + ("가" * 700 + "\n\n") * 3 + "나" * 4100 + "\n\n" + "줄 다\n" * 1500
        + "\n~~~\n# 펜스 안\n~~~\n"
    ),
}

# 판마다 digest. 규칙을 바꾸면 `RULES_VERSION` 을 올리고 새 판의 줄을 더한다 — 옛 줄은 지우지 않는다.
_DERIVATION_DIGEST = {
    1: "ad854c4d6c26f0df6fa2f4e6ee5784268d537f4ed4f13efcaaf0b86699444359",
    # 2: 펜스 판정을 게이트의 fenceStep 과 맞추고 6형 태그에서 `search` 를 뺐다 (2026-12-18 감사).
    2: "c2a705783ff9850f2cd4c72e527df08496bd45b7c44bd6e4398213d7e10aef7b",
    # 3: 6형 HTML 블록 안의 펜스 줄을 펜스로 보지 않고, 태그 이름 뒤 `\v` · `\f` 도 블록을 연다 (2026-12-18 감사 P13 · #152).
    3: "f461fd731c9460d560765919c17233da882e13088718dc103b3235095f374ccc",
    # 4: 유도 규칙은 그대로다. 원천은 커밋 트리다 — 그래서 행마다 `commit_sha` 를 채우려고 한 번 다시 쓴다 (D88 · D71).
    4: "f461fd731c9460d560765919c17233da882e13088718dc103b3235095f374ccc",
    # 5: 키가 있는 블록만 front matter 다 — 구분선 사이의 글을 메타로 떼지 않는다. 표본에 그런 글을 더했다 (D106).
    5: "3dd71bb29785f6714e907ab9c82ef95501a151dabcdf3f9cc4dcaaf10ca807c0",
}


def _derivation_digest() -> str:
    import json

    rows: list[object] = []
    for path in sorted(_DERIVATION_SAMPLE):
        text = _DERIVATION_SAMPLE[path]
        meta = ingest.derive_meta(path, text)
        _, body = ingest.split_front_matter(text)
        rows.append([path, meta, [[c.chunk_idx, c.heading_path, c.content] for c in ingest.chunk(body)]])
    rows.append([[raw, ingest.strip_inline(raw)] for raw, _ in _STRIP_CASES])
    rows.append([[text, ingest.first_h1(text)] for text, _ in _H1_CASES])
    rows.append([[text, [c.heading_path for c in ingest.chunk(text)]] for text, _ in _HEADING_CASES])
    rows.append([[value, _title_of(value)] for value, _ in _COMMENT_CASES])
    rows.append([ingest.split_front_matter(text) for text in _RULE_CASES + [f"---\n{b}\n---\n본문\n" for b in _META_BLOCKS]])
    return hashlib.sha256(json.dumps(rows, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def test_derivation_rules_are_pinned_to_their_version():
    """유도 규칙이 바뀌면 본문이 같은 문서는 판이 올라야만 다시 만들어진다 (D71).
    올리지 않고 바꾸면 여기서 운다 — 사람이 기억하는 길을 두지 않는다 (D31 이 버린 모양)."""
    assert sorted(_DERIVATION_DIGEST) == list(range(1, ingest.RULES_VERSION + 1)), (
        f"판마다 한 줄이다 — RULES_VERSION {ingest.RULES_VERSION} 의 줄을 더한다: {_derivation_digest()}"
    )
    assert _derivation_digest() == _DERIVATION_DIGEST[ingest.RULES_VERSION], (
        f"유도 규칙이 바뀌었다 — RULES_VERSION 을 올리고 새 판의 digest 를 더한다: {_derivation_digest()}"
    )


# --- 청크 (D30 §5) ----------------------------------------------------------


def test_heading_path_joins_with_the_separator():
    body = "# A\n\n본문1\n\n## B\n\n본문2\n"
    got = ingest.chunk(body)
    assert [(c.heading_path, c.content) for c in got] == [("A", "본문1"), ("A > B", "본문2")]


def test_text_before_the_first_heading_has_no_heading_path():
    got = ingest.chunk("서두\n\n# A\n\n본문\n")
    assert got[0].heading_path is None
    assert got[0].content == "서두"


def test_heading_line_is_not_in_the_content():
    """넣으면 tsv 생성식이 heading_path 와 이어 붙여 제목 토큰이 두 번 들어간다."""
    got = ingest.chunk("# A\n\n본문\n")
    assert got[0].content == "본문"


def test_skipped_heading_level_does_not_invent_a_title():
    got = ingest.chunk("# A\n\n x\n\n### C\n\n y\n")
    assert [c.heading_path for c in got] == ["A", "A > C"]


def test_setext_underline_is_not_a_heading():
    """front matter 를 뗀 자리와 수평선이 줄 스캐너에서 제목처럼 보이는 것을 막는다."""
    got = ingest.chunk("제목처럼 보이는 줄\n---\n\n본문\n")
    assert all(c.heading_path is None for c in got)


def test_atx_inside_a_code_fence_does_not_split():
    body = "# A\n\n```bash\n# 주석이지 제목이 아니다\nls\n```\n"
    got = ingest.chunk(body)
    assert len(got) == 1
    assert "# 주석이지 제목이 아니다" in got[0].content


def test_empty_section_makes_no_chunk():
    got = ingest.chunk("# A\n\n# B\n\n본문\n")
    assert [(c.heading_path, c.content) for c in got] == [("B", "본문")]


def test_chunk_idx_is_document_order_from_zero():
    got = ingest.chunk("# A\n\nx\n\n# B\n\ny\n\n# C\n\nz\n")
    assert [c.chunk_idx for c in got] == [0, 1, 2]


def test_blocks_are_not_split_below_the_hard_limit():
    """코드 펜스와 표가 한가운데서 잘리지 않는다. 실측 최장 표가 1330자다."""
    fence = "```\n" + "\n".join("x" * 60 for _ in range(20)) + "\n```"
    body = "# A\n\n" + fence + "\n"
    got = ingest.chunk(body)
    assert len(got) == 1
    assert got[0].content.count("```") == 2


def test_soft_limit_breaks_before_the_block_that_would_exceed_it():
    block = "y" * 700
    got = ingest.chunk("# A\n\n" + block + "\n\n" + block + "\n")
    assert len(got) == 2
    assert all(len(c.content) <= ingest.CHUNK_SOFT_LIMIT for c in got)


def test_hard_limit_splits_a_huge_block_at_line_boundaries():
    """천장이 없으면 거대한 코드 펜스 하나가 임베딩 요청 하나를 그만큼 키운다."""
    body = "# A\n\n" + "\n".join("z" * 100 for _ in range(80)) + "\n"
    got = ingest.chunk(body)
    assert len(got) > 1
    assert all(len(c.content) <= ingest.CHUNK_HARD_LIMIT for c in got)
    assert all(line == "z" * 100 for c in got for line in c.content.split("\n"))


def test_a_single_line_over_the_hard_limit_becomes_its_own_chunk():
    """문자 단위로 자르는 경로는 만들지 않는다 — 규칙에 종점이 있어야 한다.

    천장이 실제로 있다는 것은 위의 여러 줄 검사가 문다. 이 검사가 잠그는 것은 종점이다.
    """
    long_line = "w" * (ingest.CHUNK_HARD_LIMIT + 500)
    got = ingest.chunk("# A\n\n" + long_line + "\n")
    assert [c.content for c in got] == [long_line]


def test_there_is_no_overlap():
    """같은 문단을 두 번 임베딩하면 비용만 늘고 Q8(6단계)을 키운다."""
    first, second = "a" * 700, "b" * 700
    got = ingest.chunk("# A\n\n" + first + "\n\n" + second + "\n")
    assert [c.content for c in got] == [first, second]


def test_missing_front_matter_derives_the_title_from_the_first_h1():
    """D30 §7. 다른 project 에서는 front matter 가 없는 것이 정상이다.

    이것이 없으면 그 문서들의 title 이 전부 NULL 로 들어간다.
    """
    assert ingest.derive_meta("docs/a.md", "# 제목\n\n본문\n")["title"] == "제목"
    # front matter 가 있으면 그 값이 이긴다 — H1 로 덮어쓰지 않는다.
    assert ingest.derive_meta("docs/a.md", FM + "# 다른 제목\n\n본문\n")["title"] == "T"
    # 제목이 하나도 없으면 NULL 이다.
    assert ingest.derive_meta("docs/a.md", "본문뿐이다\n")["title"] is None


# --- 문서 본문의 NUL (D30 §2 — 2026-09-26 감사) ---------------------------------------------


def test_a_nul_in_the_body_is_a_decode_failure_that_names_the_file():
    """UTF-8 로는 멀쩡하지만 `text` 가 담지 못한다. 넘기면 청크 INSERT 가 DataError 로 터져
    경로 없는 500 이 되고 다음 run 들도 같은 파일에서 멈췄다. skip 이 아니다 — skip 은 삭제 후보가 아니라
    옛 청크가 `ok` 인 채 검색에 남는다."""
    with pytest.raises(ingest.DecodeFailed) as exc:
        ingest.normalize(b"# A\n\na\x00b\n", "docs/x.md")
    assert "docs/x.md" in str(exc.value)


@pytest.mark.parametrize(
    ("path", "yes"),
    [
        ("docs/a.md", True), ("adr/0001.md", True), ("README.md", True), ("readme.ko.md", True), ("docs/깊은 곳/나.md", True),
        ("src/a.md", False), ("notes.md", False), ("docs/a.txt", False), ("docs/a.MD", False), ("README", False),
        ("docs/node_modules/a.md", False), ("docs", False), ("", False),
    ],
)
def test_is_document_agrees_with_the_scan(path, yes):
    """`get_file` 이 묻는 규칙(D103 ③)과 스캔의 판정이 갈라지면 색인한 문서를 열지 못한다."""
    files, _ = ingest.scan_tree([gitsource.Entry(path, "100644", "0" * 40)])
    assert ingest.is_document(path) is yes
    assert bool(files) is yes


@pytest.mark.parametrize("path", ["docs/../src/a.md", "docs/./a.md", "docs//a.md", "docs/..", "docs/a/../b.md"])
def test_a_path_with_dot_segments_is_not_a_document(path):
    """git 이 만들지 않는 꼴이다. 스캔도 `is_document` 도 받지 않는다 — 받으면 `save_doc` 이 그 이름의 새 문서를 제안한다 (D103 ③)."""
    assert not ingest.is_document(path) and not ingest.in_index_paths(path)
    assert ingest.scan_tree([gitsource.Entry(path, "100644", "0" * 40)])[0] == []


def test_measuring_stops_where_the_limit_is_passed(monkeypatch):
    """끝까지 만들면 제목이 긴 문서 하나가 메모리를 수 GB 쓴다 (D105 ①)."""
    made = []
    real = ingest.Chunk
    monkeypatch.setattr(ingest, "Chunk", lambda *a: made.append(a) or real(*a))
    body = "# " + "t" * 1000 + "\n" + "## a\nb\n" * 5000
    pieces, size = ingest.measured_chunks("", body, 20_000)
    assert size > 20_000 and len(made) < 30 and len(pieces) == len(made) - 1


def test_a_document_that_fits_is_chunked_the_same_way():
    body = "서두\n\n# 가\n\n본문\n\n## 나\n\n글\n"
    pieces, size = ingest.measured_chunks("", body, 10_000)
    assert pieces == ingest.chunk(body)
    assert [c.chunk_idx for c in pieces] == list(range(len(pieces)))
    assert size == ingest.ROW_BYTES * (1 + len(pieces)) + sum(len((c.heading_path or "").encode()) + len(c.content.encode()) for c in pieces)


def test_empty_sections_do_not_pay_for_a_long_heading():
    """본문 없는 절은 청크를 내지 않아 상한이 멈추지 못한다 — 절마다 제목 경로를 이으면 이 입력이 분 단위다 (D105)."""
    import time

    body = "# " + "t" * 1_000_000 + "\n" + "## a\n" * 100_000
    start = time.perf_counter()
    pieces, size = ingest.measured_chunks("docs/a.md", body, ingest.MAX_DOCUMENT_BYTES)
    assert (pieces, size) == ([], ingest.ROW_BYTES + len("docs/a.md"))
    assert time.perf_counter() - start < 5


# --- 구분선은 front matter 가 아니다 (D106) ---------------------------------------------------------------------


_RULE_CASES = [
    "---\n\n# 소개\n\n본문: 값\n\n---\n\n# 다음\n",  # 구분선으로 시작하는 문서
    "---\n참고할 글이다\n---\n# 다음\n",
    "---\nhttps://example.com/x\n---\n# 다음\n",
    "---\n이 문서의 목적: 설명\n---\n# 다음\n",
    "---\n- 하나\n- 둘\n---\n# 다음\n",
    "---\n# 주석뿐\n---\n# 다음\n",
    "---\n    code\n---\n# 다음\n",
    "---\n---\n# 다음\n",
    "---\ntitle: T\n---글\n본문\n",  # 닫는 줄이 아니다
    "---\ntitle: T\n----\n본문\n",
    "---\ntitle: T\n\n글 한 줄\n---\n# 다음\n",
    "---\ntitle: T\n본문이 이어진다\n",
    "---\nStatus: draft\n\n## Goals\n\n- fast\n- small\n\n---\n\n# Design\n",  # 값이 있는 키 뒤의 목록은 본문이다
    "---\n- 하나\n주의: 둘\n---\n# 다음\n",  # 목록이 키보다 먼저다
    "---\n    code\nx: 둘\n---\n# 다음\n",
    "---\ntags:\n-하나\n---\n# 다음\n",
    "---\n**주의**: 이 글은 낡았다\n---\n# 다음\n",
    "---\n> 인용: 글\n---\n# 다음\n",
    "---\nstd::vector: 컨테이너\n---\n# 다음\n",
    "---\nx: 1\n" + "길게 이어지는 산문 " * 8 + ": 값\n---\n# 다음\n",
    "---\nx: 1\n" + "가 " * 19 + "나다: 값\n---\n# 다음\n",  # 빈칸이 든 이름이 상한을 하나 넘는다
    # 그 줄에서 닫힌 괄호는 연 것이 아니다 — 뒤의 절과 목록은 글이다 (#180 리뷰)
    "---\nRelated: [ADR-3](3.md)\n\n## Context\n\n- we need X\n\n## Decision\n\n- do Z\n\n---\n\n# Appendix\n",
    "---\n주의: [중요] 이 글은 낡았다\n\n- 첫째\n---\n# 다음\n",
    "---\ntags: [\n- 하나\n]\n---\n# 다음\n",
    "---\ntags:\n]\n---\n# 다음\n",
    "---\ntags: [a]\n]\n---\n# 다음\n",
    '---\n"첫째 원칙": 단순하게\n---\n# 다음\n',
    "---\nStatus: draft\nsee https://x.com/y\n---\n# 다음\n",  # 빈칸이 든 이름도 콜론 뒤가 빈칸이거나 줄 끝이다
    "---\nStatus: draft\n회의 14:30 시작\n---\n# 다음\n",
    # 목록과 강조는 키 꼴이어도 글이다 (#180 2차 리뷰)
    "---\nStatus: draft\n\n1. Goal: fast\n2. Scope: small\n\n---\n\n# Design\n",
    "---\nx: 1\n12) 목표: 빠르게\n---\n# 다음\n",
    "---\n__Note__: outdated\n---\n# 다음\n",
    "---\nx: 1\n_주의 사항_ : 낡았다\n---\n# 다음\n",
    "---\nx: 1\n~~주의~~: 낡았다\n---\n# 다음\n",
    "---\nStatus: draft\n\nGoals:\n\n- fast\n- small\n\n---\n\n# Design\n",
    "---\nRelated:\n\n## Context\n\n- we need X\n\n---\n\n# Design\n",
    "---\nTags:\nStatus: draft\n- 글\n---\n# 다음\n",  # 값이 있는 키가 앞 키의 허용을 지운다
    "---\ntags: [\n] 뒤의 글\n---\n# 다음\n",
    "---\ntags: [\n]글\n---\n# 다음\n",
    *(f"---\nx: 1\n{mark}주의: 글\n---\n# 다음\n" for mark in "*&!|>%@`<[]{},\"'+-"),
]
_META_BLOCKS = [
    "title: T",
    "# 주석\ntitle: T",
    "title: T\ntags:\n- a\n- b",
    "title: T\ntags:\n  - a\n\nsidebar_position: 2",
    "title: T\ntags: [\n  a,\n]",
    "title: T\ndesc: >\n  글이\n  이어진다\nmap: {\n}",
    "title: T\n'x': 1\n\"@type\": 2\nog:title: x\n$schema: y\na.b-c: z\na/b: 1\n<<: *base",
    "external help file: x.xml\ntitle: T\nonline version:\nlast updated: 2024",
    "title:\tT",
    "title: T\ntags: # 목록\n- a",
    "title : T",
    "제목: 가\ntitle: T",
    "title: T\r\nstatus: draft\r",
    "title: T  \nurl:",
    "title: T\n" + "a " * 19 + "b: 1",  # 빈칸이 든 이름의 상한
    "title: T\nmap: {a: [1],\n  b: 2\n}",
    "title: T\n\"last updated\" : 2024",
    "title: T\na: [\n],",
    "title: T\na: [\n\n]",
    "title: T\ntags:\n-\n-\ta\n# 주석\n- b",
    "title: T\ndesc: >\n\t글",
    "title: T\na b:c d: 1",
    "title: T\n_id: 1\n__typename: x\n2024: y\n1.0: z",
    "title: T\na: [{\n  b: 1\n}]  # 끝\nc: 1",
]


@pytest.mark.parametrize("text", _RULE_CASES)
def test_text_between_two_rules_stays_in_the_body(text):
    """메타로 읽은 글은 색인에서 말없이 사라진다."""
    assert ingest.split_front_matter(text) == ({}, text)
    assert ingest.derive_meta("docs/a.md", text)["title"] == ingest.first_h1(text)


def test_a_name_with_a_colon_inside_is_a_name_without_spaces():
    assert ingest.split_front_matter("---\nog:title: T\n---\n본문\n")[1] == "본문\n"


@pytest.mark.parametrize("block", _META_BLOCKS)
@pytest.mark.parametrize("fence", ["---", "---  ", "\ufeff---"])
@pytest.mark.parametrize("close", ["---\n본문\n", "---  \n본문\n", "---"])
def test_real_front_matter_is_still_read(block, fence, close):
    meta, body = ingest.split_front_matter(f"{fence}\n{block}\n{close}")
    assert meta["title"] == "T"
    assert body == ("본문\n" if "본문" in close else "")
