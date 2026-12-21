"""7단계에서 DB 없이 판정되는 것 (D36 · D37 · D38 · D40 · D41).

요청 검증은 **DB 에 닿기 전에** 끝나야 한다. 그래야 죽은 DSN 으로도 같은 답이 나오고,
클라이언트 입력 문제가 `INTERNAL` 로 둔갑하지 않는다 (D21).
"""

from __future__ import annotations

import re
import shutil
import subprocess

import pytest

from sillok import service

DEAD_DSN = "postgresql://sillok:x@127.0.0.1:1/sillok"


# --- base_hash 의 와이어 형식 (D40) ------------------------------------------


def test_base_hash_accepts_only_the_documented_form():
    digest = "a" * 64
    assert service._require_base_hash(f"sha256:{digest}") == digest


def test_missing_base_hash_is_not_checked():
    """모르고 보낸 것과 알고 덮어쓰는 것은 다르다 (D38)."""
    assert service._require_base_hash(None) is None


@pytest.mark.parametrize(
    "bad",
    [
        "a" * 64,  # 접두사 없는 16진 — 관대하게 받지 않는다
        "sha256:" + "A" * 64,  # 대문자
        "sha256:" + "a" * 63,  # 짧다
        "sha1:" + "a" * 64,
        "sha256:",
        f" sha256:{'a' * 64}",
        # 끝의 개행. `^…$` + match 는 이것을 통과시키고 개행이 digest 에 남아
        # **영원한 CONFLICT** 가 된다 — 입력 문제가 충돌로 보고되는 자리다 (Grok 지적).
        "sha256:" + "a" * 64 + "\n",
        "sha256:" + "a" * 64 + "\n" + "sha256:" + "b" * 64,
        123,
    ],
)
def test_other_base_hash_shapes_are_validation(bad):
    """접두사를 벗기거나 붙여 주면 "무엇이 같은 해시인가" 라는 두 번째 규칙이 생긴다 (D40)."""
    with pytest.raises(service.ValidationFailed):
        service._require_base_hash(bad)


# --- offset 과 path (D36) ----------------------------------------------------


@pytest.mark.parametrize("bad", [-1, "0", 1.0, True])
def test_offset_must_be_a_non_negative_integer(bad):
    with pytest.raises(service.ValidationFailed):
        service._require_offset(bad)


def test_offset_defaults_are_integers():
    assert service._require_offset(0) == 0
    assert service._require_offset(4000) == 4000


def test_an_absent_offset_is_zero():
    """D36 가장자리 표: 생략은 0 이다.

    기본값이 **Service 한 곳에만** 있어야 두 얼굴이 같은 값을 쓴다 (D46) —
    MCP 도구에서는 이 인자를 비울 수 있다 (D42).
    """
    assert service._require_offset(None) == 0


@pytest.mark.parametrize("path", ["", "docs/plan.md/", "docs//plan.md", "./docs/plan.md"])
def test_path_is_not_normalized(path):
    """정규화 대상이 아니라 **그냥 행이 없는 것**이다 (D36).

    여기서 다듬으면 허용 목록을 느슨하게 만드는 손잡이가 생긴다.
    """
    assert service._require_path(path) == path


def test_path_with_a_nul_is_validation_not_internal():
    """Postgres 의 text 는 NUL 을 담지 못한다 — 그대로 넘기면 드라이버 예외가 500 이 된다.

    클라이언트 입력 문제가 서버 결함으로 보고되는 자리다 (D25 가 project 에서 이미 막았다).
    실측으로 `path=docs/plan.md%00.txt` 가 `INTERNAL` 을 냈다 (Grok 이 라이브에서 찾았다).
    """
    with pytest.raises(service.ValidationFailed):
        service._require_path("docs/plan.md\x00.txt")
    with pytest.raises(service.ValidationFailed):
        service.get_file(DEAD_DSN, "t_sillok", "docs/plan.md\x00.txt", 0, ".", "t_sillok")
    with pytest.raises(service.ValidationFailed):
        service.save_doc(DEAD_DSN, {"project": "t_sillok", "path": "a\x00b", "body": "본문"}, ".", "t_sillok")


# --- diff (D38 · D41) --------------------------------------------------------


def test_identical_body_makes_an_empty_diff():
    """바꿀 것이 없다는 답이지 오류가 아니다 — 오류로 만들면 모델이 같은 제안을 반복한다."""
    assert service._unified_diff("docs/a.md", "본문\n", "본문\n") == ""


def test_diff_names_both_sides():
    diff = service._unified_diff("docs/a.md", "옛 줄\n", "새 줄\n")
    assert diff.startswith("--- a/docs/a.md\n+++ b/docs/a.md\n")
    assert "-옛 줄" in diff and "+새 줄" in diff


def test_missing_file_diffs_from_dev_null():
    """행은 있는데 파일이 없으면 빈 내용이 아니라 **부재**다 (D41)."""
    diff = service._unified_diff("docs/a.md", None, "새 본문\n")
    assert diff.startswith("--- /dev/null\n+++ b/docs/a.md\n")
    assert "+새 본문" in diff


def test_an_absent_file_and_an_empty_body_is_an_empty_diff():
    """옛 diff 꼴에는 빈 새 파일을 나타낼 줄이 없다 — `exists: false` 가 가른다 (D41)."""
    assert service._unified_diff("docs/a.md", None, "") == ""


def test_trailing_newline_only_change_is_still_a_diff():
    """줄 끝만 달라도 다른 본문이다. 여기서 접으면 제안이 조용히 사라진다."""
    assert service._unified_diff("docs/a.md", "본문\n", "본문") != ""


_GIT = shutil.which("git")


def _apply(tmp_path, current, proposed):
    """`_unified_diff` 의 출력을 진짜 `git apply` 에 먹여 결과 바이트를 돌려준다.

    "unified diff 다"(D38) 는 글자 모양이 아니라 **적용된다**는 주장이다. 모양만 보던 검사는
    끝 개행 없는 줄을 그대로 통과시켰다 — git 은 그것을 `corrupt patch` 로 거절한다 (감사 F078).
    """
    target = tmp_path / "docs" / "a.md"
    target.parent.mkdir()
    if current is not None:
        target.write_bytes(current.encode("utf-8"))
    (tmp_path / "p.diff").write_bytes(
        service._unified_diff("docs/a.md", current, proposed).encode("utf-8")
    )
    done = subprocess.run(
        [_GIT, "-c", "core.autocrlf=false", "apply", "p.diff"],
        cwd=tmp_path,
        capture_output=True,
    )
    assert done.returncode == 0, done.stderr.decode("utf-8", "replace")
    return target.read_bytes()


_CASES = pytest.mark.parametrize(
    ("current", "proposed"),
    [
        ("옛 줄\n", "새 줄\n"),  # 대조군 — 끝 개행이 양쪽에 있다
        ("a\nb", "a\nc\n"),  # 현재 쪽에 끝 개행이 없다
        ("a\nb\n", "a\nb"),  # 제안 쪽에 끝 개행이 없다
        ("x\ny", "x\nz"),  # 양쪽 다 없다
        ("본문\n", "본문"),  # 끝 개행만 빠진다
        ("본문", "본문\n"),  # 끝 개행만 생긴다
        (None, "새 본문"),  # 파일이 없다 (D41) — /dev/null 에서
        ("", "첫 줄\n"),  # 있지만 비었다
        ("a\n", ""),  # 비운다 — 파일은 남는다
        ("a", ""),  # 끝 개행 없는 줄을 비운다
        # git 의 줄은 LF 로만 끝난다. `str.splitlines` 는 VT·FF·FS·GS·RS·NEL·U+2028·U+2029 에서도 끊는다.
        ("a\u2028b\nc\n", "a\u2028b\nd\n"),
        ("a\x0cb\nc\n", "a\x0cb\nd\n"),
        ("a\x85b\nc", "a\x85b\nd"),
        ("a\x1cb\x1dc\x1ed\x0be\u2029f\n", "a\x1cb\x1dc\x1ed\x0be\u2029g\n"),
    ],
)


@pytest.mark.skipif(_GIT is None, reason="git 이 없다 — diff 를 적용해 볼 도구가 없다")
@_CASES
def test_the_diff_applies_with_git(tmp_path, current, proposed):
    assert _apply(tmp_path, current, proposed) == proposed.encode("utf-8")


def _apply_in_python(current, diff):
    """git 없이 도는 적용기. 테스트 컨테이너(`python:3.12-slim`)에는 git 이 없어 위 검사가 전부 skip 이다 (2026-12-09 리뷰).

    git 의 규칙만 옮긴다 — 줄은 LF 로만 끝나고, `\\ No newline at end of file` 는 바로 앞 줄의 LF 를 지운다.
    맥락 줄과 지울 줄은 현재 내용과 글자로 맞아야 한다. 안 맞으면 git 도 거절한다.
    **현재 내용은 여기서 따로 끊는다** — `service._lf_lines` 를 빌리면 그것이 틀릴 때 적용기도 같이 틀려 통과한다.
    """
    parts = (current or "").split("\n")
    old = [part + "\n" for part in parts[:-1]] + [parts[-1]] * bool(parts[-1])
    rows = diff.split("\n")
    assert rows.pop() == "" and rows[0].startswith("--- ") and rows[1].startswith("+++ "), diff
    out, i, k = [], 0, 2
    while k < len(rows):
        hunk = re.fullmatch(r"@@ -(\d+)(?:,(\d+))? \+\d+(?:,(\d+))? @@", rows[k])
        assert hunk, rows[k]
        start = int(hunk[1]) - (0 if hunk[2] == "0" else 1)
        out += old[i:start]
        i, k = start, k + 1
        # 머리의 줄 수도 git 처럼 대조한다 — 안 맞으면 git 은 `corrupt patch` 다 (2026-12-09 리뷰)
        want = (int(hunk[2] or 1), int(hunk[3] or 1))
        took = [0, 0]
        while k < len(rows) and not rows[k].startswith("@@"):
            tag, text = rows[k][0], rows[k][1:] + "\n"
            k += 1
            if k < len(rows) and rows[k] == "\\ No newline at end of file":
                text, k = text[:-1], k + 1
            assert tag in " +-", rows[k - 1]
            if tag in " -":
                assert old[i] == text, (old[i], text)
                i += 1
                took[0] += 1
            if tag in " +":
                out.append(text)
                took[1] += 1
        assert tuple(took) == want, (took, want)
    return "".join(out + old[i:])


def test_the_python_applier_rejects_a_hunk_whose_counts_lie():
    """대조군 — 머리의 줄 수가 틀린 diff 를 git 은 `corrupt patch` 로 거절한다. 적용기도 그래야 판정자다."""
    diff = service._unified_diff("docs/a.md", "a\nb\n", "a\nc\n")
    assert _apply_in_python("a\nb\n", diff) == "a\nc\n"
    with pytest.raises(AssertionError):
        _apply_in_python("a\nb\n", diff.replace("@@ -1,2 +1,2 @@", "@@ -1,3 +1,3 @@"))


@_CASES
def test_the_diff_applies_without_git(current, proposed):
    """위 검사의 git 없는 짝 — 컨테이너에서도 F078 회귀를 문다."""
    diff = service._unified_diff("docs/a.md", current, proposed)
    assert _apply_in_python(current, diff) == proposed


@pytest.mark.parametrize(
    ("path", "header"),
    [
        ("docs/a.md", "a/docs/a.md"),  # 대조군
        ("docs/한글.md", "a/docs/한글.md"),  # 비ASCII 는 날것 — git 이 읽는다
        ("docs/a b.md", "a/docs/a b.md\t"),  # 공백 — 끝에 탭
        ("docs/x\ty.md", '"a/docs/x\\ty.md"'),  # 탭 — 인용하지 않으면 git 이 docs/x 로 읽는다
        ("docs/x\ny.md", '"a/docs/x\\ny.md"'),
        ('docs/"q".md', '"a/docs/\\"q\\".md"'),
        ("docs/b\\s.md", '"a/docs/b\\\\s.md"'),
        ("docs/e\x1bx.md", '"a/docs/e\\033x.md"'),  # 글자 이름이 없는 제어문자는 8진
        ("docs/d\x7fx.md", '"a/docs/d\\177x.md"'),
        ("docs/v\x0bf\x0cr\rx.md", '"a/docs/v\\vf\\fr\\rx.md"'),
        ("docs/a b\tc.md", '"a/docs/a b\\tc.md"\t'),  # 둘 다 — 인용하고 탭
        ("docs/x\x85y.md", "a/docs/x\x85y.md"),  # C1(NEL)은 비ASCII 라 인용하지 않는다
    ],
)
def test_the_diff_header_names_the_path_as_git_does(path, header):
    diff = service._unified_diff(path, "a\n", "b\n")
    assert diff.split("\n")[0] == "--- " + header
    assert diff.split("\n")[1] == "+++ " + header.replace("a/", "b/", 1)


@pytest.mark.skipif(_GIT is None, reason="git 이 없다")
@pytest.mark.parametrize(
    "path", ["docs/a.md", "docs/한글.md", "docs/a b.md", "docs/x\ty.md", "docs/x\ny.md", 'docs/"q".md',
             "docs/b\\s.md", "docs/e\x1bx.md", "docs/v\x0bf\x0cr\rx.md", "docs/a b\tc.md", "docs/1 2026-01-01 00:00:00",
             "docs/x\x85y.md"]
)
def test_git_reads_the_header_back_as_the_same_path(tmp_path, path):
    """파일을 만들지 않고 git 이 **어느 경로로 읽는지**만 본다 — 탭·따옴표가 든 이름은 NTFS 에 못 만든다.

    `-z --numstat` 은 git 이 해석한 이름을 인용 없이 NUL 로 끝내 준다. 마지막 경우는 공백 뒤가 날짜처럼 생긴
    이름이다 — 끝의 탭이 없으면 git 이 그것을 날짜로 떼어 낼 수 있다.
    """
    (tmp_path / "p.diff").write_bytes(service._unified_diff(path, "a\n", "b\n").encode("utf-8"))
    done = subprocess.run([_GIT, "apply", "-z", "--numstat", "p.diff"], cwd=tmp_path, capture_output=True)
    assert done.returncode == 0, done.stderr.decode("utf-8", "replace")
    assert done.stdout == f"1\t1\t{path}\0".encode("utf-8")


# --- D37 workspace 거절 -------------------------------------------------------


def test_absent_workspace_falls_back_to_the_configured_one(tmp_path):
    for absent in (None, ""):
        assert service.resolve_workspace(absent, str(tmp_path)) == str(tmp_path)


def test_the_same_tree_spelled_differently_is_accepted(tmp_path, monkeypatch):
    """`.` 과 절대 경로가 같은 곳을 가리켜도 문자열은 다르다 (D37)."""
    monkeypatch.chdir(tmp_path)
    assert service.resolve_workspace(".", str(tmp_path)) == str(tmp_path)
    assert service.resolve_workspace(str(tmp_path), ".") == "."


def test_a_different_tree_is_refused(tmp_path):
    """저쪽 나무를 색인해 두면 `get_file` 이 **이 나무**를 저쪽의 path 로 연다 (D37)."""
    other = tmp_path / "other"
    other.mkdir()
    with pytest.raises(service.ValidationFailed) as exc:
        service.resolve_workspace(str(other), str(tmp_path))
    assert "SILLOK_WORKSPACE" in str(exc.value)


def test_the_refusal_does_not_echo_the_configured_path(tmp_path):
    """거절 문구는 요청자가 이미 아는 값만 담는다 — 서버 쪽 경로를 흘리지 않는다."""
    configured = tmp_path / "server-side-secret-name"
    configured.mkdir()
    requested = tmp_path / "asked"
    requested.mkdir()
    with pytest.raises(service.ValidationFailed) as exc:
        service.resolve_workspace(str(requested), str(configured))
    assert "server-side-secret-name" not in str(exc.value)


def test_non_string_workspace_is_validation(tmp_path):
    with pytest.raises(service.ValidationFailed):
        service.resolve_workspace(7, str(tmp_path))


# --- D78 UNC·장치 경로는 파일시스템에 닿기 전에 거절한다 ---------------------------
#
# Windows 에서 `Path.resolve()` 는 `\\서버\공유` 를 푸는 동안 그 서버에 접속한다(2026-12-10 실측, 앱의 CPython 3.12,
# 없는 이름마다 1.25초). 슬래시가 섞여도, `\\?\UNC` · `\\.\UNC` 로 감싸도, NT 접두사 `\??\UNC` 여도 같았고,
# `.`·`..` 를 접으면 `\??\` 가 되는 꼴도 같았다(리뷰 실측 — 앞 네 글자만 보던 첫 판을 지나갔다).

UNC_LIKE = ['\\\\nohost\\share', '//nohost/share', '\\/nohost/share', '/\\nohost\\share', '\\\\?\\UNC\\nohost\\share', '\\\\.\\UNC\\nohost\\share', '\\\\?\\C:\\Windows', '\\??\\UNC\\nohost\\share', '/??/UNC/nohost/share', '\\.\\??\\UNC\\nohost\\share', '/./??/UNC/nohost/share', '\\x\\..\\??\\UNC\\nohost\\share', '\\..\\??\\UNC\\nohost\\share']


@pytest.mark.parametrize("requested", UNC_LIKE)
def test_a_unc_or_device_workspace_is_refused_before_anything_resolves_it(requested, tmp_path, monkeypatch):
    touched = []
    monkeypatch.setattr(service, "_real", lambda path: touched.append(path) or path)
    with pytest.raises(service.ValidationFailed) as exc:
        service.resolve_workspace(requested, str(tmp_path))
    assert str(exc.value) == "workspace must not be a UNC or device path (D78)"
    assert touched == []


def test_the_unc_rule_leaves_ordinary_paths_to_the_d37_comparison(tmp_path, monkeypatch):
    """대조군 — 한 글자 루트·상대 경로·앞 공백, 접어도 드라이브나 상대 경로로 남는 꼴은 거절하지 않고 D37 의 비교로 간다."""
    monkeypatch.chdir(tmp_path)
    assert service.resolve_workspace(str(tmp_path), str(tmp_path)) == str(tmp_path)
    assert service.resolve_workspace(".", str(tmp_path)) == str(tmp_path)
    for requested in ("/elsewhere", "  " + "\\\\nohost\\share", "sub/../.", "..\\..\\??\\x", "C:\\..\\??\\x"):
        try:
            service.resolve_workspace(requested, str(tmp_path))
        except service.ValidationFailed as exc:
            assert "UNC" not in str(exc), requested


# --- 검증이 DB 보다 먼저다 ----------------------------------------------------


def test_get_file_validates_before_touching_the_db():
    """죽은 DSN 으로도 VALIDATION 이다. DB 를 먼저 만지면 이것이 INTERNAL 로 나간다."""
    with pytest.raises(service.ValidationFailed):
        service.get_file(DEAD_DSN, "t_sillok", "docs/plan.md", -1, ".", "t_sillok")
    with pytest.raises(service.ValidationFailed):
        service.get_file(DEAD_DSN, "", "docs/plan.md", 0, ".", "t_sillok")


@pytest.mark.parametrize("body", [None, 7, 1.5, True, ["조각"], {"text": "본문"}])
def test_body_must_be_a_string(body):
    """문서 전체를 문자열로 받는다 (D38). 다른 모양을 서버가 풀어 주지 않는다."""
    request = {"project": "t_sillok", "path": "docs/plan.md"}
    if body is not None:
        request["body"] = body
    with pytest.raises(service.ValidationFailed):
        service.save_doc(DEAD_DSN, request, ".", "t_sillok")


def test_save_doc_validates_before_touching_the_db():
    with pytest.raises(service.ValidationFailed):
        service.save_doc(DEAD_DSN, {"project": "t_sillok", "path": "docs/plan.md"}, ".", "t_sillok")
    with pytest.raises(service.ValidationFailed):
        service.save_doc(
            DEAD_DSN,
            {"project": "t_sillok", "path": "docs/plan.md", "body": "새 본문", "base_hash": "sha256:x"},
            ".",
            "t_sillok",
        )


def test_get_event_validates_before_touching_the_db():
    with pytest.raises(service.ValidationFailed):
        service.get_event(DEAD_DSN, 1, "has/slash")


def test_event_response_leaves_out_derived_columns():
    """D39: `tsv` 는 생성 컬럼이고 `embedding` 은 v1 이 채우지 않는다 (D34)."""
    assert "tsv" not in service.EVENT_FIELDS
    assert "embedding" not in service.EVENT_FIELDS
    # 저장 계약의 필드는 하나도 빠지지 않는다 — 원문을 보라고 만든 표면이다.
    for field in service.REQUIRED_FIELDS:
        assert field in service.EVENT_FIELDS
    for field in ("root_cause", "resolution", "payload", "created_by", "id", "created_at"):
        assert field in service.EVENT_FIELDS


@pytest.mark.parametrize(
    ("face", "message"),
    [("get_file", service.NOT_FOUND_FILE), ("save_doc", service.NOT_FOUND_DOC)],
)
def test_a_blob_this_repository_lacks_answers_the_faces_own_not_found(tmp_path, monkeypatch, face, message):
    """blob 이 없는 행(부분 클론)도 그 표면의 NOT_FOUND 문구 하나다 — `get_file` 만 `document not found` 를 내
    "행은 있는데 이 PC 에 blob 이 없다" 가 응답에 드러났다 (D36 · D88 ⑤, 5라운드 리뷰). 구분은 로그에만 남긴다."""
    from gitrepo import commit_all, drop_blob

    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "a.md").write_bytes(b"# a\n")
    sha = commit_all(tmp_path)
    drop_blob(tmp_path, sha, "docs/a.md")
    monkeypatch.setattr(service, "_indexed", lambda dsn, project, path: sha)
    with pytest.raises(service.NotFound, match=f"^{message}$"):
        if face == "get_file":
            service.get_file("unused", "t_sillok", "docs/a.md", None, str(tmp_path), "t_sillok")
        else:
            service.save_doc("unused", {"project": "t_sillok", "path": "docs/a.md", "body": "x"}, str(tmp_path), "t_sillok")
