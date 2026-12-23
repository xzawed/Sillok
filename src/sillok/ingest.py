"""5단계 ingest 의 순수 로직 (D30).

**여기에는 DB 가 없다.** 스캔·정규화·해시·front matter·청크까지가 이 모듈이고,
쓰기는 `service.ingest` 가 한다 — DB 를 만지는 문은 하나여야 한다 (D19).

이 분리가 검사를 싸게 만든다. 아래 규칙은 대부분 순수 함수라 `tmp_path` 로 만든
최소 workspace 트리에서 확인할 수 있고, 그것이 D22 가 남긴 숙제(`test` 이미지에
`docs/`·`adr/` 가 없다)를 우회하는 방법이다 — 작업 트리를 마운트하면 검사가
저장소의 지금 내용에 묶여 문서를 고칠 때마다 깨진다.
"""

from __future__ import annotations

import bisect
import hashlib
import re
import unicodedata
from collections.abc import Iterator
from dataclasses import dataclass

from . import gitsource

# --- D30 이 못 박은 값 ------------------------------------------------------
# 정본은 adr/0001-v1-stack-decisions.md §D30 이다. 여기서 바꾸지 않는다.

MD_SUFFIX = ".md"
CHUNK_SOFT_LIMIT = 1200
CHUNK_HARD_LIMIT = 4000
HEADING_SEPARATOR = " > "

# 색인 경로 (D9). 게이트의 INCLUDE 와 같은 집합을 봐야 한다 —
# 다르면 "게이트는 초록인데 색인은 비어 있는" 부류가 생긴다.
_ROOT_README = re.compile(r"^README[^/]*$", re.IGNORECASE)
# 빈 마디와 점 마디. git 이 만들지 않는 꼴이다 — 손으로 만든 트리나 행에만 있다.
_DOTTED = re.compile(r"(?:^|/)\.{0,2}/|(?:^|/)\.{1,2}$")
# D47. 게이트의 walk 와 **같은 목록**이어야 한다 — 두 벌이 되면 갈라진다.
_SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", ".pytest_cache"}

# front matter 의 두 울타리 (D30 §7 · D106). 닫는 줄은 `---` 뿐인 줄이다 — `----` 나 `---글` 은 본문이다.
_FRONT_MATTER = re.compile(r"^\ufeff?---[ \t]*\r?\n([\s\S]*?)\r?\n---[ \t]*(?:\r?\n|\Z)")
# 0열에서 시작하는 키 (D106 ①). 콜론 뒤는 빈칸이거나 줄 끝이다 — `https://…` 는 키가 아니다. 이름은 따옴표로 감쌌거나, YAML 이나 마크다운이
# 줄 앞에 따로 쓰는 글자(`**주의**:` · `> 인용:`)로 시작하지 않는 글이다. 번호 목록(`1. 목표:`)과 밑줄로 감싼 강조(`__주의__:`)도 글이다.
_NAME_START = r"""(?![0-9]+[.)][ \t]|_[^:]*_[ \t]*:)[^\s:#*&!|>%@`<\[\]{},"'+~-]"""
_META_KEY = re.compile(rf"""(?:"[^"]*"|'[^']*'|<<|{_NAME_START}[^\s:]*(?::[^\s:]+)*)[ \t]*:(?=[ \t]|$)""")
# 이름에 빈칸이 든 키(`last updated:`). 산문 한 줄과 같은 꼴이라 빈칸 없는 키가 하나는 있어야 하고 길이에 끝이 있다.
_META_SPACED = re.compile(rf"{_NAME_START}[^:]*(?::[^\s:][^:]*)*:(?=[ \t]|$)")
_SPACED_MAX = 40
# 0열로 올 수 있는 나머지: 값이 빈 키 뒤의 목록의 칸, 괄호가 열린 채인 키 뒤의 닫음.
_META_ITEM = re.compile(r"-(?:[ \t]|$)")
_META_CLOSE = re.compile(r"[\]}]+,?(?:[ \t]+#.*)?$")

# taxonomy 정본은 docs/data-model.md 다. 검증은 서비스에 두고 DDL 에 CHECK 를 넣지 않는다 (D25).
DOC_TYPES = frozenset({"adr", "api", "runbook", "readme", "schema", "other"})
STATUSES = frozenset({"current", "draft", "superseded", "stale"})

# front matter 에서 읽는 키는 넷뿐이다 (D30 §7). 나머지는 무시한다.
_META_KEYS = ("title", "doc_type", "status", "module")
# taxonomy 밖의 `doc_type`·`status` 는 그 저장소의 말이다 — 거절하지 않고 이 길이까지 싣는다 (D98 ⑤).
FOREIGN_META_MAX = 64

# 코드 펜스는 게이트(scripts/check-layout.mjs)의 fenceStep 과 같은 규칙으로 판정한다 (CommonMark 4.5).
# 백틱으로 여는 줄의 정보 문자열에는 백틱이 없다 — "```x``` 는 인라인 코드" 같은 줄은 펜스가 아니다.
# 닫는 줄은 여는 표지와 같은 글자가 여는 길이 이상이고 그 뒤에 공백만 온다.
# 예전에는 줄 머리만 봐서 그런 줄이 펜스를 열었고, 그 뒤 제목이 전부 펜스 안으로 사라졌다 (2026-12-18 감사).
# 하나 다르다 — 물결 정보 문자열의 U+2028·U+2029 는 GitHub 처럼 글자로 받는다. 게이트의 JS `.` 는 그 글자를 넘지 못해
# 그 줄을 펜스로 보지 않는다(2026-12-18 `gh api markdown` 으로 확인: GitHub 은 펜스를 연다).
# 줄기는 소유 수량자로 잡는다 — 되물리며 다시 훑지 않게.
_FENCE_OPEN = re.compile(r" {0,3}(?:(`{3,}+)[^`]*+|(~{3,}+).*)")
_FENCE_CLOSE = re.compile(r" {0,3}(`{3,}+|~{3,}+)[ \t]*+")

_Fence = tuple[str, int] | None


def _fence_step(fence: _Fence, line: str) -> tuple[_Fence, bool]:
    """줄 하나를 지난 뒤의 펜스 상태와, 그 줄이 펜스를 열거나 닫는 줄인지."""
    if fence is None:
        m = _FENCE_OPEN.fullmatch(line)
        if m is None:
            return None, False
        run = m.group(1) or m.group(2)
        return (run[0], len(run)), True
    m = _FENCE_CLOSE.fullmatch(line)
    if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= fence[1]:
        return None, True
    return fence, False


# 유도 규칙(청크·`heading_path`·메타)의 판 (D71). 규칙이 바뀌면 올린다 — 본문이 같은 문서도 한 번 다시 만든다.
# 올리지 않고 바꾸면 tests/test_ingest.py 의 digest 검사가 운다.
RULES_VERSION = 5

# D105 ①. 문서 하나의 최대 크기(바이트). 파일의 크기도 실리는 크기(`measured_chunks`)도 이것을 넘으면 `too-large` 다.
MAX_DOCUMENT_BYTES = 4_000_000
# 실리는 크기를 셀 때 행 하나(문서 · 청크)에 더하는 값 — 행 머리와 인덱스의 몫이다 (D105 ①).
ROW_BYTES = 200

# CommonMark 6형 HTML 블록을 여는 태그 (D29 — 빈 줄에서 끝난다). 제목 찾기만 쓴다; 청크는 보지 않는다 (D30 §5).
# 목록은 GitHub(cmark-gfm)을 따른다 — 게이트의 HTML_BLOCK_TAGS 와 같고, CommonMark 최신판과 달리 `search` 가 없다
# (2026-12-18 `gh api markdown`: `<search> hi` 뒤의 `# 제목` 을 GitHub 은 제목으로 그린다). 7형(태그 하나뿐인 줄)은 보지 않는다 (D29).
_HTML_BLOCK_TAGS = frozenset(
    "address article aside base basefont blockquote body caption center col colgroup dd details dialog"
    " dir div dl dt fieldset figcaption figure footer form frame frameset h1 h2 h3 h4 h5 h6 head header"
    " hr html iframe legend li link main menu menuitem nav noframes ol optgroup option p param"
    " section source summary table tbody td tfoot th thead title tr track ul".split()
)
# 태그 이름 뒤 글자도 게이트의 6형 꼴과 같다 — 스페이스 · 탭 · `\v` · `\f` · `\r`(cmark-gfm 의 spacechar). 스페이스 · 탭만 받던 동안
# `<div` `\v` `x>` 를 블록으로 보지 않아 그 안의 `# ` 를 제목으로 잡았다 (#152 1차 Claude 리뷰 MINOR, GitHub 렌더로 잼)
_HTML_BLOCK_START = re.compile(r" {0,3}</?([A-Za-z][A-Za-z0-9]*)(?:[ \t\v\f\r>]|/>|$)")


class FileFailed(Exception):
    """문서 하나를 싣지 못했다 (D98). run 은 나머지를 계속하고 `partial` 로 끝난다 — 조용히 빠지지 않는다.

    `reason` 은 닫힌 코드라 응답과 `kb_status` 에 실린다. 문구는 표시형 경로를 품고 `error` 컬럼과 로그에만 간다 (D32).
    """

    def __init__(self, message: str, reason: str = "error") -> None:
        super().__init__(message)
        self.reason = reason


class DecodeFailed(FileFailed):
    """UTF-8 로 못 읽는 파일(`not-utf8`), NUL 이 든 파일(`nul`), 이름을 담을 수 없는 문서(`name`) (D30 §2 · D70 ②)."""


@dataclass(frozen=True)
class Scanned:
    path: str          # 저장소 뿌리 기준 상대 경로, 구분자는 슬래시
    # 그 커밋의 blob. 읽기는 `gitsource.read_blobs` 이고 작업 트리를 열지 않는다 (D88).
    oid: str
    # 이름이 유니코드로 담기지 않는 문서다 (D70 ②). 스캔에서 터뜨리지 않고 **정렬 순서의 제자리에서**
    # service 가 그 문서의 실패로 적는다 — 실패의 순서가 곧 `failed[]` 의 순서다 (D98).
    storable: bool = True


@dataclass(frozen=True)
class Skipped:
    path: str
    reason: str        # not-md | symlink | submodule (D88) | not-regular (D70 ① — 커밋 트리에는 생기지 않는다)
    # 이름이 유니코드로 담기지 않으면 `path` 는 표시형이고 **삭제 판정의 키가 아니다** (D70 ②).
    exact: bool = True


@dataclass(frozen=True)
class Chunk:
    chunk_idx: int
    heading_path: str | None
    content: str


# --- 스캔 ------------------------------------------------------------------


def in_index_paths(rel: str) -> bool:
    """D9. 경로 판정은 확장자·대소문자를 가리지 않는다 — 무엇을 먹는지는 D30 이 정한다."""
    if _DOTTED.search(rel):
        return False
    return rel.startswith("docs/") or rel.startswith("adr/") or bool(_ROOT_README.match(rel))


def is_document(rel: str) -> bool:
    """ingest 가 문서로 실을 수 있는 경로인가 (D9 · D30 · D47). `get_file` · `save_doc` 이 행의 경로에 묻는다 (D103 ③)."""
    return in_index_paths(rel) and rel.endswith(MD_SUFFIX) and not any(part in _SKIP_DIRS for part in rel.split("/"))


def scan_tree(entries: list[gitsource.Entry]) -> tuple[list[Scanned], list[Skipped]]:
    """커밋 트리의 항목을 판정해 D9 경로의 `.md` 만 돌려준다. 제외한 것은 조용히 사라지지 않는다 (D30 §1 · D88).

    순서는 `path` 의 UTF-8 바이트 오름차순이다 — 부분 run 이 남긴 상태가 실행마다 같아야 한다 (D23 선례).
    담을 수 없는 이름(`surrogateescape`)도 터지지 않고 그 바이트로 정렬된다 (D70 ②).

    종류는 **모드**로 정한다 (D88): `100644`·`100755` 문서 · `120000` 링크 · `160000` 서브모듈 · `040000` 디렉터리(뿌리 한 층).
    D47 의 디렉터리 이름이 경로의 어느 성분이든 그 항목은 보지 않는다 — 옛 걸음이 그 이름에서 내려가지 않던 것과 같다.
    """
    files: list[Scanned] = []
    skipped: list[Skipped] = []
    for entry in sorted(entries, key=lambda e: e.path.encode("utf-8", "surrogateescape")):
        if any(part in _SKIP_DIRS for part in entry.path.split("/")):
            continue
        judged = _judge(entry.path, _MODE_KINDS.get(entry.mode, "other"), entry.oid)
        if isinstance(judged, Scanned):
            files.append(judged)
        elif judged is not None:
            skipped.append(judged)
    return files, skipped


# D88. git 의 모드 → 판정의 종류. 목록 밖(그런 모드는 트리에 없다)은 `other` 다.
_MODE_KINDS = {"100644": "file", "100755": "file", "120000": "link", "160000": "submodule", "040000": "dir"}


def _judge(rel: str, kind: str, oid: str) -> Scanned | Skipped | None:
    """항목 하나. D9 경로 밖이거나 디렉터리면 None 이다."""
    if kind == "dir":
        return None
    exact = _storable(rel)
    shown = rel if exact else printable(rel)
    if kind == "link":
        # 심볼릭 링크는 따라가지 않는다. workspace 밖을 가리키는 링크 하나가
        # D9 경로를 무의미하게 만든다. 최상위 `docs`·`adr` 자체가 링크여도 싣는다 —
        # `docs/` 접두 판정에 걸리지 않아 조용히 사라졌고 그 아래 행이 전부 지워졌다 (D30 §1).
        indexed = in_index_paths(rel) or in_index_paths(rel + "/")
        return Skipped(shown, "symlink", exact) if indexed else None
    if kind == "submodule":
        # 다른 저장소의 커밋을 가리킬 뿐 이 트리에 내용이 없다 (D88). 링크와 같이 그 경로와 그 아래 행을 지우지 않는다 (D88 ②).
        indexed = in_index_paths(rel) or in_index_paths(rel + "/")
        return Skipped(shown, "submodule", exact) if indexed else None
    if not in_index_paths(rel):
        return None
    if not rel.endswith(MD_SUFFIX):
        return Skipped(shown, "not-md", exact)
    if kind != "file":
        # 커밋 트리에는 FIFO·소켓·장치가 없다 (D88). 모르는 모드가 오면 읽지 않고 사유를 남긴다 (D70 ①).
        return Skipped(shown, "not-regular", exact)
    # `exact` 가 거짓이면 문서로 받을 것인데 `path` 가 `text` 컬럼과 JSON 에 담기지 않는다.
    # 건너뛰면 옛 청크가 `ok` 인 채 남는다 — NUL 과 같은 부류다 (D30 §2 · D70 ②). 실패는 service 가
    # 그 순서에서 낸다 (`unstorable`).
    return Scanned(rel, oid, exact)


def unstorable(item: Scanned) -> DecodeFailed:
    """이름을 담을 수 없는 문서의 실패. 열기 전에 낸다 — 열 이유가 없다 (D70 ②)."""
    return DecodeFailed(f"경로를 UTF-8 로 담을 수 없다: {printable(item.path)}", "name")


def _storable(rel: str) -> bool:
    """이름이 유니코드로 담기는가 — 비-UTF-8 바이트(Linux 의 surrogateescape)·짝 없는 서로게이트가 없는가."""
    try:
        rel.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


# --- 진단 문자열의 표시형 (D32) ----------------------------------------------

# 양방향 서식 문자. 보이는 순서를 바꿔 진단 줄을 위조할 수 있다.
_BIDI = frozenset("؜‎‏‪‫‬‭‮⁦⁧⁨⁩")
# 제어(C0·DEL·C1)·줄 구분자·문단 구분자·짝 없는 서로게이트.
_UNPRINTABLE = frozenset({"Cc", "Zl", "Zp", "Cs"})


def printable(text: str) -> str:
    """run 오류·서버 로그·CLI 에 싣는 **표시형**이다 (D32 · D70 ②).

    경로에 든 줄바꿈이 첫 줄 규칙으로 사유를 경로 한가운데서 잘랐고, ESC 가 운영자 터미널에
    그대로 닿았다 (2026-09-26 감사). 그 글자들을 `\\xNN`·`\\uNNNN` 으로 적는다.
    **진단 전용이다** — 백슬래시가 든 진짜 이름과 같은 글자가 될 수 있어 키로 쓰지 않는다.
    응답의 `skipped[].path` 와 행의 `path` 는 원문이다 — JSON 이 이스케이프한다.
    """
    return "".join(_escape(ch) for ch in text)


def _escape(ch: str) -> str:
    if ch in _BIDI or unicodedata.category(ch) in _UNPRINTABLE:
        code = ord(ch)
        return f"\\x{code:02x}" if code < 0x100 else f"\\u{code:04x}"
    return ch


# --- 정규화와 해시 ----------------------------------------------------------


def normalize(raw: bytes, path: str = "") -> str:
    """D30 §2. 정규화는 둘뿐이다 — 선행 BOM 제거, CRLF 와 홀로 있는 CR 을 LF 로.

    그 밖에는 아무것도 하지 않는다. 후행 공백을 다듬지 않고 마지막 개행을
    더하지도 빼지도 않는다. 손대는 만큼 해시가 무엇의 함수인지 흐려진다.
    NUL 은 정규화가 아니라 **거절**이다 — 못 읽는 파일과 같은 `DecodeFailed` 다 (D30 §2).
    """
    # 사유에 싣는 경로는 표시형이다 (D32) — 이름의 줄바꿈이 첫 줄 규칙으로 사유를 자른다.
    shown = printable(path) if path else "<bytes>"
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise DecodeFailed(f"UTF-8 로 읽을 수 없다: {shown}", "not-utf8") from exc
    # NUL 은 UTF-8 로는 멀쩡하지만 `text` 컬럼이 담지 못한다 — 못 읽는 파일과 같은 부류다 (D30 §2).
    # 넘기면 청크 INSERT 가 DataError 로 터져 경로 없는 실패가 됐다. 벗기지 않는다 — 해시가 바뀐다.
    if "\x00" in text:
        raise DecodeFailed(f"NUL 을 담을 수 없다: {shown}", "nul")
    if text.startswith("﻿"):
        text = text[1:]
    return text.replace("\r\n", "\n").replace("\r", "\n")


def content_hash(text: str) -> str:
    """정규화한 텍스트를 UTF-8 로 다시 인코드한 바이트의 SHA-256, 소문자 16진 64자.

    **본문만의 함수다.** `path`·`project`·`commit_sha` 를 섞지 않는다 —
    섞으면 체크아웃 한 번이 전 문서를 변경으로 만든다 (D30 §2).
    """
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# --- front matter 와 메타 ---------------------------------------------------


def _front_matter(text: str) -> re.Match[str] | None:
    """첫 블록이 front matter 인가 (D106). 구분선 `---` 둘 사이의 글을 메타로 읽으면 그 글은 색인에서 말없이 사라진다 —
    키의 줄만 있을 때만 그렇게 본다. 아니라고 잘못 보면 메타가 본문에 남을 뿐이다."""
    m = _FRONT_MATTER.match(text)
    if m is None:
        return None
    seen = plain = False  # 키가 나왔다 · 빈칸 없는 키가 나왔다
    rest = None  # 앞 키의 뒤에 0열로 올 수 있는 것
    for raw in m.group(1).split("\n"):
        line = raw.rstrip()
        if seen and not line and rest is _META_ITEM:
            rest = None  # `할 일:` 다음에 빈 줄을 두고 시작하는 목록은 글이다
        if line.startswith("#") or (seen and (not line or line[0] in " \t")):
            continue  # 주석이거나, 앞 키의 이어진 값이다
        key = _META_KEY.match(line)
        spaced = None if key else _META_SPACED.match(line)
        if key or (spaced and spaced.end() <= _SPACED_MAX):
            # 따옴표로 감싼 이름도 빈칸이 들었으면 `"첫째 원칙": 단순하게` 같은 글과 가릴 수 없다.
            seen, plain = True, plain or (key is not None and not re.search(r"\s", key.group().rstrip(" \t:")))
            value = _cut_comment(line[(key or spaced).end() :]).strip()
            # `Related: [ADR-3](3.md)` 처럼 그 줄에서 닫힌 괄호는 연 것이 아니다 — 뒤의 목록은 글이다.
            opened = value[:1] in ("[", "{") and sum(map(value.count, "[{")) > sum(map(value.count, "]}"))
            rest = _META_ITEM if not value else _META_CLOSE if opened else None
        elif rest is None or not rest.match(line):
            return None
    return m if plain else None


def split_front_matter(text: str) -> tuple[dict[str, str], str]:
    """키를 읽는 법은 게이트와 같다 (D30 §7). 어느 블록이 front matter 인지는 여기가 더 좁다 (D106). YAML 파서가 아니다.

    첫 콜론 앞이 키, 뒤가 값이며 값은 주석 표시 이후를 떼고 앞뒤 공백을 벗긴다.
    따옴표를 벗기지 않는다.
    """
    m = _front_matter(text)
    if m is None:
        return {}, text
    meta: dict[str, str] = {}
    for line in m.group(1).split("\n"):
        if ":" not in line:
            continue
        key, _, value = line.partition(":")
        meta[key.strip()] = _cut_comment(value).strip()
    return meta, text[m.end() :]


def _cut_comment(value: str) -> str:
    """`\\s+#.*$` 와 같은 자리를 자른다 — 공백 뒤에 오는 첫 `#` 앞의 공백 줄부터 끝까지.

    정규식은 `#` 없는 긴 공백에서 자리마다 다시 시도해 제곱 시간이었다 (Sonar S8786). 한 번 훑는다.
    게이트(scripts/check-layout.mjs)의 `cutComment` 와 같은 규칙이다 (D30 §7).
    """
    for i in range(1, len(value)):
        if value[i] == "#" and value[i - 1].isspace():
            start = i - 1
            while start > 0 and value[start - 1].isspace():
                start -= 1
            return value[:start]
    return value


def _atx(line: str) -> tuple[int, str] | None:
    """ATX 제목이면 `(레벨, 텍스트)`. `^(#{1,6})\\s+(.*)$` 와 같은 판정이다.

    정규식은 `\\s+` 와 `(.*)` 가 공백을 두고 겹쳐 Sonar 가 제곱 시간으로 봤다. 세어서 가른다.
    """
    level = len(line) - len(line.lstrip("#"))
    if not 1 <= level <= 6 or level == len(line) or not line[level].isspace():
        return None
    rest = line[level:]
    return level, rest[len(rest) - len(rest.lstrip()) :]


def strip_inline(text: str) -> str:
    """제목에서 인라인 마크업을 벗긴다 (D29 · D30 §5). 형식 정본은 docs/service-and-mcp.md 다.

    왼쪽에서 오른쪽으로 훑는다. **코드 스팬은 안의 글자를 그대로 둔다** — 예전에는 `_`·`*` 를 전부 지워
    `` `event_stats` `` 가 `eventstats` 였다 (2026-09-26 감사 F099). 코드 스팬이 링크 괄호보다 먼저다.
    링크·이미지는 표시 텍스트만 남기고, 그 텍스트의 강조는 그 안에서만 짝을 짓는다.
    강조 `*`·`_` 는 CommonMark 0.31.2 의 강조 처리 그대로 **짝이 맞는 구분자만** 지운다 — flanking, 단어 안의 `_`,
    3의 배수 규칙, 남은 닫는 구분자의 재시도까지. 그래서 코드 스팬 밖의 `docs/**/*.md` 도 글자 그대로다.
    백슬래시 이스케이프는 그 글자다. 참조 링크·HTML 태그는 벗기지 않는다.

    **줄 길이에 거의 선형이다** — 닫는 백틱 줄기는 한 번 세어 둔 목록에서 찾고, 강조 짝은 CommonMark 의
    openers_bottom 으로 찾으며, 실패한 링크 시도는 되풀이하지 않는다 (2026-09-26 리뷰 실측).
    이 규칙이 바뀌면 `RULES_VERSION` 을 올린다 (D71).
    """
    return "".join(_emphasis(_Inline(text).tokens(0, len(text)))).strip()


_ASCII_PUNCT = frozenset("!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~")


@dataclass(eq=False)
class _Delim:
    """강조 구분자 한 줄기 (`*`·`**`·`_` …). 짝을 지은 만큼 `count` 가 줄고, 남은 것은 글자다."""

    char: str
    count: int
    can_open: bool
    can_close: bool
    length: int = 0  # 원래 길이 — 3의 배수 규칙이 본다
    pos: int = 0  # 줄 안의 차례. 목록에서 빠진 뒤에도 남는다
    prev: _Delim | None = None
    next: _Delim | None = None


class _Inline:
    """한 제목 줄을 토큰으로 가른다. 백틱 줄기는 한 번 세어 길이별로 둔다."""

    def __init__(self, text: str) -> None:
        self.text = text
        self.runs: dict[int, list[int]] = {}
        i, n = 0, len(text)
        while i < n:
            if text[i] == "`":
                j = self._run_end(i, n)
                self.runs.setdefault(j - i, []).append(i)
                i = j
            else:
                i += 1

    def _run_end(self, i: int, end: int) -> int:
        char = self.text[i]
        while i < end and self.text[i] == char:
            i += 1
        return i

    def _closer(self, length: int, after: int, end: int) -> int | None:
        """`after` 부터 `end` 안에서 시작하는, 길이가 **꼭** `length` 인 백틱 줄기의 자리."""
        spots = self.runs.get(length, [])
        k = bisect.bisect_left(spots, after)
        if k < len(spots) and spots[k] + length <= end:
            return spots[k]
        return None

    def _skip_code(self, i: int, end: int) -> tuple[int, int | None]:
        """`i` 의 백틱 줄기를 넘는다. `(줄기 끝, 닫는 줄기 자리 또는 None)`."""
        j = self._run_end(i, end)
        return j, self._closer(j - i, j, end)

    def _link(self, i: int, end: int) -> tuple[int, int, int] | int:
        """`[텍스트](목적지)`·`![…](…)` 이면 `(텍스트 시작, 텍스트 끝, 다음 자리)`.

        아니면 **이 자리까지는 링크가 시작될 수 없는** 끝 자리를 돌려준다 — 같은 `]` 를 다시 찾지 않게.
        텍스트는 코드 스팬 밖의 첫 `]` 까지, 목적지는 첫 `)` 까지다 (예전 정규식과 같은 모양, 코드 스팬만 앞선다).
        """
        text = self.text
        start = i + 1 if text[i] == "!" else i
        if start >= end or text[start] != "[":
            return i
        close = start + 1
        while close < end and text[close] != "]":
            close = self._past(close, end)
        if close >= end:
            return end
        if close + 1 >= end or text[close + 1] != "(":
            return close
        stop = text.find(")", close + 2, end)
        return end if stop < 0 else (start + 1, close, stop + 1)

    def _escaped(self, k: int, end: int) -> bool:
        return self.text[k] == "\\" and k + 1 < end and self.text[k + 1] in _ASCII_PUNCT

    def _past(self, k: int, end: int) -> int:
        """이스케이프·코드 스팬을 한 덩어리로 넘은 다음 자리."""
        if self._escaped(k, end):
            return k + 2
        if self.text[k] == "`":
            return self._code(k, end)[1]
        return k + 1

    def _code(self, i: int, end: int) -> tuple[str, int]:
        """`i` 의 백틱 줄기. 닫히면 안의 글자, 못 닫으면 백틱 그대로. `(글자, 다음 자리)`."""
        j, close = self._skip_code(i, end)
        if close is None:
            return self.text[i:j], j
        return _code_text(self.text[j:close]), close + (j - i)

    def tokens(self, start: int, end: int) -> list[str | _Delim]:
        text = self.text
        out: list[str | _Delim] = []
        no_link_until = start  # 이 자리 앞의 `[` 는 이미 실패한 시도와 같은 끝을 만난다
        i = start
        while i < end:
            ch = text[i]
            piece: str | _Delim
            if self._escaped(i, end):
                piece, i = text[i + 1], i + 2
            elif ch == "`":
                piece, i = self._code(i, end)
            elif ch in "![" and i >= no_link_until:
                link = self._link(i, end)
                if isinstance(link, tuple):
                    # 링크 텍스트의 강조는 그 안에서만 짝을 짓는다 (CommonMark).
                    piece, i = "".join(_emphasis(self.tokens(link[0], link[1]))), link[2]
                else:
                    no_link_until, piece, i = link, ch, i + 1
            elif ch in "*_":
                j = self._run_end(i, end)
                piece, i = _delim(text, i, j), j
            else:
                piece, i = ch, i + 1
            out.append(piece)
        return out


def _code_text(inner: str) -> str:
    """CommonMark: 양끝이 모두 공백이고 공백뿐이 아니면 한 칸씩 벗긴다."""
    if len(inner) >= 2 and inner[0] == " " and inner[-1] == " " and inner.strip(" "):
        return inner[1:-1]
    return inner


def _is_space(ch: str) -> bool:
    return ch.isspace()


def _is_punct(ch: str) -> bool:
    """CommonMark 0.31.2: 유니코드 P(구두점)와 S(기호) 범주. 0.30 까지는 P 만이었다."""
    return unicodedata.category(ch)[0] in "PS"


def _delim(text: str, i: int, j: int) -> _Delim:
    """CommonMark 의 left/right-flanking. 줄의 처음과 끝은 공백으로 본다."""
    before = text[i - 1] if i > 0 else " "
    after = text[j] if j < len(text) else " "
    left = not _is_space(after) and (not _is_punct(after) or _is_space(before) or _is_punct(before))
    right = not _is_space(before) and (not _is_punct(before) or _is_space(after) or _is_punct(after))
    if text[i] == "*":
        return _Delim("*", j - i, left, right, j - i)
    # `_` 는 단어 안에서 열거나 닫지 않는다 — `snake_case` 는 글자다.
    return _Delim("_", j - i, left and (not right or _is_punct(before)), right and (not left or _is_punct(after)), j - i)


def _unlink(d: _Delim) -> None:
    if d.prev is not None:
        d.prev.next = d.next
    if d.next is not None:
        d.next.prev = d.prev
    d.prev = d.next = None


def _can_pair(opener: _Delim, closer: _Delim) -> bool:
    """같은 글자이고, 3의 배수 규칙에 걸리지 않는가 (CommonMark · cmark 의 판정)."""
    if opener.char != closer.char or not opener.can_open:
        return False
    both_sides = opener.can_close or closer.can_open
    return not both_sides or closer.length % 3 == 0 or (opener.length + closer.length) % 3 != 0


def _emphasis(tokens: list[str | _Delim]) -> list[str]:
    """CommonMark 의 강조 처리. 짝지은 만큼 지우고 남은 구분자는 글자로 돌려준다.

    닫는 구분자마다 아래로 내려가며 여는 것을 찾되, 한 번 실패한 (글자, 여는가, 길이 % 3) 은 그 아래를 다시 보지 않는다
    (openers_bottom). 짝을 지으면 사이의 구분자는 글자가 되고, 닫는 것이 남으면 같은 자리에서 다시 찾는다.
    """
    delims = [t for t in tokens if isinstance(t, _Delim)]
    for a, b in zip(delims, delims[1:]):
        a.next, b.prev, b.pos = b, a, a.pos + 1
    bottoms: dict[tuple[str, bool, int], int] = {}  # 구분자 자체를 두면 그것이 목록에서 빠진 뒤로 매번 처음까지 걷는다
    closer = delims[0] if delims else None
    while closer is not None:
        if not closer.can_close:
            closer = closer.next
            continue
        key = (closer.char, closer.can_open, closer.length % 3)
        opener = _find_opener(closer, bottoms.get(key, -1))
        if opener is not None:
            closer = _pair(opener, closer)
            continue
        bottoms[key] = -1 if closer.prev is None else closer.prev.pos
        following = closer.next
        if not closer.can_open:
            _unlink(closer)
        closer = following
    return [tok if isinstance(tok, str) else tok.char * tok.count for tok in tokens]


def _find_opener(closer: _Delim, bottom: int) -> _Delim | None:
    opener = closer.prev
    while opener is not None and opener.pos > bottom and not _can_pair(opener, closer):
        opener = opener.prev
    return opener if opener is not None and opener.pos > bottom else None


def _pair(opener: _Delim, closer: _Delim) -> _Delim | None:
    """짝지은 만큼 지우고 사이의 구분자를 글자로 만든다. 다음에 볼 닫는 구분자를 돌려준다."""
    used = 2 if opener.count >= 2 and closer.count >= 2 else 1
    opener.count -= used
    closer.count -= used
    between = opener.next
    while between is not None and between is not closer:
        following = between.next
        _unlink(between)
        between = following
    if opener.count == 0:
        _unlink(opener)
    if closer.count:
        return closer
    following = closer.next
    _unlink(closer)
    return following


def first_h1(text: str) -> str | None:
    """코드 펜스 밖 첫 `# ` 제목의 텍스트 (D29).

    HTML 블록은 CommonMark 6형이라 **빈 줄에서 끝난다** — `</div>` 를 기다리지 않는다.
    그래서 `<div align="center">` · 빈 줄 · H1 이면 그 H1 이 잡힌다. 빈 줄 없이 블록 **안에** 든 `# ` 는
    제목이 아니다 — 예전에는 그것을 잡았다 (2026-09-26 감사 F020). 청크는 HTML 블록을 보지 않는다 (D30 §5).
    HTML 블록 안의 줄은 펜스를 열지 않는다 — 블록과 펜스를 한 걸음에 본다. 펜스를 먼저 걷던 동안 `<div>` 바로 뒤의
    ```` ``` ```` 줄이 닫히지 않는 펜스를 열어 뒤의 제목이 전부 사라졌다(README 제목 NULL, 2026-12-18 감사 P13 · GitHub 렌더로 잼).
    """
    in_html = False
    fence: _Fence = None
    for line in text.split("\n"):
        if in_html:
            in_html = bool(line.strip(" \t"))
            continue
        fence, mark = _fence_step(fence, line)
        if mark or fence is not None:
            continue
        start = _HTML_BLOCK_START.match(line)
        if start and start.group(1).lower() in _HTML_BLOCK_TAGS:
            in_html = True
            continue
        head = _atx(line)
        if head and head[0] == 1:
            return strip_inline(head[1]) or None
    return None


def derive_meta(rel_path: str, text: str) -> dict[str, str | None]:
    """루트 `README*` 는 유도하고, 나머지는 front matter 를 읽는다 (D29·D30 §7)."""
    if _ROOT_README.match(rel_path):
        return {
            # README 는 front matter 를 갖지 않는다(D29). 다른 project 의 README 에 있으면 그 뒤에서 찾는다 —
            # 안의 `# 주석` 줄이 제목이 되지 않게 (2026-09-26 리뷰).
            "title": first_h1(split_front_matter(text)[1]),
            "doc_type": "readme",
            "status": "current",
            "module": None,
        }
    meta, _ = split_front_matter(text)
    out: dict[str, str | None] = {}
    for key in _META_KEYS:
        raw = meta.get(key, "")
        # 빈 값과 null 은 NULL 이다. 이 한 줄이 없으면 문자열 "null" 이 들어간다.
        # `~` 는 NULL 이 아니다 — D30 §7 에 없고 게이트도 접지 않는다 (2026-09-26 감사 F020).
        out[key] = None if raw in ("", "null") else raw
    for key, allowed, default in (("doc_type", DOC_TYPES, "other"), ("status", STATUSES, "current")):
        # 이 저장소에서는 게이트가 막는 값이다. 다른 저장소의 `accepted` 를 `current` 로 옮기면 `deprecated` 도 그렇게 된다 —
        # 적힌 말을 그대로 싣는다 (D98 ⑤). 모델이 읽는 응답에 실리므로 표시형이고 길이를 자른다.
        # 감싼 따옴표는 YAML 의 것이지 값이 아니다 — `status: "current"` 가 `status=current` 필터에서 빠진다.
        value = out[key] or ""
        if len(value) > 1 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1].strip()
        out[key] = value if value in allowed else printable(value)[:FOREIGN_META_MAX] or default
    if _front_matter(text) is None:
        # front matter 가 **없을 때만** title 을 D29 의 첫 H1 규칙으로 유도한다 (D30 §7).
        # 있는데 title 이 비면 NULL 이다 — 예전에는 채웠고 front matter 안의 `# 주석` 줄까지 훑었다 (F020).
        # 이 저장소에서는 게이트가 먼저 막지만, D5 가 말하는 다른 project 에서는 없는 것이 정상이다.
        out["title"] = first_h1(text)
    return out


# --- 청크 ------------------------------------------------------------------


def chunk(body: str) -> list[Chunk]:
    return list(iter_chunks(body))


def measured_chunks(path: str, body: str, limit: int) -> tuple[list[Chunk], int]:
    """청크와, 이 경로로 실을 때의 실리는 크기 (D105 ①). 크기가 `limit` 을 넘는 자리에서 멈춘다 — 그때의 목록은 모자란다.

    파일의 크기로는 모른다. 청크마다 제목 경로를 다시 실으므로 긴 제목 아래 짧은 절을 늘어놓으면 수백 배가 되고, 다 만들면 메모리도 그만큼 쓴다.
    """
    pieces: list[Chunk] = []
    size = ROW_BYTES + len(path.encode("utf-8"))
    for piece in iter_chunks(body):
        size += ROW_BYTES + len(piece.content.encode("utf-8")) + len((piece.heading_path or "").encode("utf-8"))
        if size > limit:
            break
        pieces.append(piece)
    return pieces, size


def iter_chunks(body: str) -> Iterator[Chunk]:
    """헤딩이 자르고 블록이 지킨다 (D30 §5).

    1차는 ATX 헤딩, 2차는 블록 채우기다. **블록은 쪼개지 않는다** —
    다만 하드 상한에서만 줄 경계로 나눈다. 문자 단위로 자르는 경로는 없다.
    setext 제목은 제목으로 보지 않는다.
    """
    count = 0
    stack: list[tuple[int, str]] = []
    section: list[str] = []

    def flush() -> Iterator[Chunk]:
        nonlocal section, count
        texts = _fill(section)
        section = []
        if not texts:
            return  # 본문 없는 절의 제목 경로는 잇지 않는다 — 긴 제목 아래 빈 절을 늘어놓으면 그것만으로 분 단위가 된다
        heading_path = HEADING_SEPARATOR.join(t for _, t in stack) if stack else None
        for text in texts:
            yield Chunk(count, heading_path, text)
            count += 1

    fence: _Fence = None
    for line in body.split("\n"):
        fence, mark = _fence_step(fence, line)
        if mark:
            section.append(line)
            continue
        head = None if fence is not None else _atx(line)
        if head is None:
            section.append(line)
            continue

        yield from flush()
        level, title = head
        # 레벨을 건너뛰면 빈 칸을 채우지 않고 스택에 그대로 쌓는다 — 없는 제목을 만들지 않는다.
        while stack and stack[-1][0] >= level:
            stack.pop()
        stack.append((level, strip_inline(title)))

    yield from flush()


def _blocks(lines: list[str]) -> list[str]:
    """빈 줄로 구분되는 연속 줄 뭉치. 코드 펜스는 안에 빈 줄이 있어도 한 블록이다."""
    out: list[str] = []
    buf: list[str] = []
    fence: _Fence = None
    for line in lines:
        fence, mark = _fence_step(fence, line)
        if mark:
            buf.append(line)
            continue
        if fence is None and not line.strip():
            if buf:
                out.append("\n".join(buf))
                buf = []
            continue
        buf.append(line)
    if buf:
        out.append("\n".join(buf))
    return out


def _split_hard(block: str) -> list[str]:
    """하드 상한을 넘는 블록만 줄 경계로 나눈다.

    줄 하나가 그것마저 넘으면 **그 줄은 그대로 한 조각이다** —
    문자 단위로 자르는 경로는 만들지 않는다 (D30 §5).
    """
    if len(block) <= CHUNK_HARD_LIMIT:
        return [block]
    out: list[str] = []
    buf: list[str] = []
    size = 0
    for line in block.split("\n"):
        add = len(line) + (1 if buf else 0)
        if buf and size + add > CHUNK_HARD_LIMIT:
            out.append("\n".join(buf))
            buf, size = [], 0
            add = len(line)
        buf.append(line)
        size += add
    if buf:
        out.append("\n".join(buf))
    return out


def _fill(lines: list[str]) -> list[str]:
    """블록을 순서대로 담다가 소프트 상한을 넘으면 새 청크를 시작한다.

    담은 것이 있는데 다음 블록을 더하면 상한을 넘을 때는 **그 블록 앞에서 끊는다.**
    본문이 비어 있는 절은 청크를 만들지 않는다.
    """
    out: list[str] = []
    buf: list[str] = []
    size = 0
    for block in _blocks(lines):
        for piece in _split_hard(block):
            add = len(piece) + (2 if buf else 0)
            if buf and size + add > CHUNK_SOFT_LIMIT:
                out.append("\n\n".join(buf))
                buf, size = [], 0
                add = len(piece)
            buf.append(piece)
            size += add
    if buf:
        out.append("\n\n".join(buf))
    return out
