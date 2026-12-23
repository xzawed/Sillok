"""질의의 낱말 — 순수 규칙 (D96 ①②⑥). DB 가 없다."""

from __future__ import annotations

import pytest

from sillok import search


def _texts(lexemes):
    return [term.text for term in search.query_terms(lexemes)]


@pytest.mark.parametrize(
    ("lexeme", "term"),
    [
        ("백업을", "백업"),
        ("방법은", "방법"),
        ("규칙은요", "규칙"),          # 요 → 은 — 두 번 뗀다
        ("이벤트인지는", "이벤트"),
        ("검증하나요", "검증"),
        ("남나요", "남"),              # 한 자 줄기도 뗀다 — 두 자를 요구하던 안은 버렸다 (D96 구현에서 버린 것)
        ("뭐를", "뭐"),
        ("값을", "값"),                # 한 자가 남아도 은 · 는 · 을 · 를 … 은 뗀다
        ("평가", "평가"),              # 한 자가 남는 한 자 꼬리는 낱말의 끝소리로 본다 — `평` 이 되면 `평소` 가 걸린다
        ("추가", "추가"),
        ("차이", "차이"),
        ("회의", "회의"),
        ("수요", "수요"),              # `수` 가 되면 의문사 목록에 걸려 질의에서 사라진다
        ("찾으려면", "찾으려면"),      # `으` 로 끝나는 줄기를 만들지 않는다 — 두 자 넘는 꼬리도 같다
        ("평가는", "평가"),            # 두 자가 남으면 뗀다 — 그다음 차례에 `평` 이 되지도 않는다
        ("c가", "c"),                  # 한글 한 자일 때만이다
        ("누가", "누가"),              # 의문사에서 멈춘다 — `누` 가 되면 목록을 비켜 간다
        ("얼마나", "얼마나"),
        ("누가는", "누가"),            # 떼다가 의문사가 되어도 멈춘다
        ("api를", "api"),              # 영문 머리에 붙은 조사
        ("층으로", "층"),
        ("으로", "으로"),              # `으로` 를 다 떼면 빈다 — `로` 만 떼어 `으` 를 만들지 않는다
        ("에서", "에서"),              # 다 떼면 남는 것이 없다 — 더 짧은 꼬리도 없다
        ("되나요", "되"),              # `되나요` 를 다 떼면 빈다 — 건너뛰고 더 짧은 `나요` 를 뗀다
        ("을", "을"),
        ("sillok", "sillok"),
        ("d80", "d80"),
        ("데이터베이스에서는", "데이터베이스"),
        # D101 ① — 묻는 말에 흔한 어미
        ("저장할지", "저장"),
        ("저장하도록", "저장"),
        ("검증합니다", "검증"),
        ("설정했는지", "설정"),
        ("백업해서", "백업"),
        # D101 ② — 긴 꼬리를 떼면 한 자가 남을 때, 첫 글자가 낱말의 것이면 더 짧은 꼬리를 뗀다
        ("결과는", "결과"),            # `결` 이 되면 `결정` 이 걸린다
        ("경로는", "경로"),
        ("변하는", "변하"),
        ("경로부터", "경로"),
        ("부하는", "부하"),
        ("이해도", "이해"),
        ("정할지", "정"),              # 명사의 끝소리로 읽을 수 없는 어미는 한 자 뒤에서도 뗀다
        ("구하나요", "구"),
        ("키라는", "키"),
        ("저한테", "저"),              # 의문사 목록에 닿아 질의에서 빠진다
        ("이라면", "이"),
        ("안되나요", "안"),            # 흔한 고장 물음이다 — `안되` 는 문서에 없다
        ("안되는", "안"),
        ("안하는", "안"),
        ("못하는", "못"),
        ("잘하는", "잘"),
        ("부하나", "부하"),
        ("키인가요", "키"),            # `인` · `입` 으로 시작하는 꼬리는 한 자 뒤에서도 꼬리다 (리뷰가 찾은 퇴행)
        ("값인지", "값"),
        ("뜻입니까", "뜻"),
        ("것인가요", "것"),            # 의문사 목록에 닿아 질의에서 빠진다
        ("원인인지", "원인"),
        ("뭐라고", "뭐"),              # 의문사의 한 자 뒤에서는 뗀다
        ("때로는", "때"),
        ("것과는", "것"),
        ("왜하는", "왜"),
        ("몇과는", "몇"),
        ("뭘하는", "뭘"),
        ("뭐하는", "뭐"),
        ("뭘로", "뭘로"),              # 한 자 꼬리의 규칙(D96)은 그대로다
        ("저하는", "저하"),            # `저` · `이` · `수` 는 두 자 명사의 머리다
        ("이하는", "이하"),
        ("차이란", "차이"),
        ("차이라면", "차이"),
        ("값이라면", "값"),
        ("차이나", "차이"),            # 받침 없는 `차` 뒤의 `이나` 는 `차이` + `나` 다
        ("값이나", "값"),              # 받침이 있으면 `이나` 가 꼬리다
        ("값이란", "값"),
        ("값에서는", "값"),            # 첫 글자가 낱말의 끝소리로 쓰이지 않는 긴 꼬리는 한 자 뒤에서도 뗀다
        ("확인하는", "확인"),          # 두 자가 남으면 이 규칙이 아니다
    ],
)
def test_strip_tail(lexeme, term):
    assert search.strip_tail(lexeme) == term


def test_a_two_syllable_noun_keeps_both_syllables_under_every_long_tail():
    """D101 ② — 명사마다 꼬리 전부를 붙여 본다. 한 자로 줄면 머리가 같은 남의 낱말이 걸린다 (`결` → `결정`)."""
    nouns = "결과 효과 통과 경로 회로 차이 사이 원인 확인 기한 권한 평가 증가 주의 정도 완료 필요 화면".split()
    cut = [(noun + tail, search.strip_tail(noun + tail)) for noun in nouns for tail in search.KO_TAILS
           if len(search.strip_tail(noun + tail)) < 2]
    assert cut == [("원인가", "원"), ("확인가", "확")]  # 받침 뒤에 `가` 는 오지 않는다 — 있을 수 없는 꼴이다


@pytest.mark.parametrize("ending", """
    합니다 됩니다 하세요 할지 될지 할까 될까 해서 돼서 되어 하여 하며 되며 해도 돼도 하도록 되도록
    하려고 되려고 하거나 되거나 했던 하던 했을 됐을 했는지 됐는지 하였다 되었다 하지 되지 하는데 되는데 한다면 된다면
    했습니다 됐습니다 했는데 됐는데 하면서 되면서 해요 돼요 했나요 됐나요 합니까 됩니까 입니다 인데 란 라면
""".split())
def test_every_added_ending_is_stripped(ending):
    """D101 ① — 어미마다다. 떼지 못하면 그 꼴로 물은 질의가 문서에 없는 낱말이 된다."""
    assert search.strip_tail("설정" + ending) == "설정"


def test_a_polite_verb_loses_its_ending():
    assert search.strip_tail("찾습니다") == "찾"


@pytest.mark.parametrize("tail", sorted(search.KO_NOUN_ENDING_TAILS))
def test_a_tail_that_may_hold_a_noun_ending_needs_two_syllables(tail):
    """D101 ② — 꼬리마다다. 목록의 것은 모두 꼬리이고, 건너뛰면 더 짧은 꼬리가 받는다."""
    assert tail in search.KO_TAILS
    assert search.strip_tail("무" + tail) == "무" + tail[0]


def test_what_did_you_call_it_leaves_only_the_content_word():
    assert _texts(["공백을", "뭐라고", "하나요"]) == ["공백"]


def test_why_does_it_not_work_leaves_words_the_documents_have():
    assert _texts(["로그인이", "왜", "안되나요"]) == ["로그인", "안"]


def test_strip_tail_stops_after_three_rounds():
    """세 번까지다 (D96 ①). 네 번째 꼬리는 남는다."""
    assert search.strip_tail("가나다를의는은") == "가나다를"


def test_tails_are_tried_longest_first():
    """`이라는` 을 `는` 보다 먼저 본다 — 짧은 것부터면 `규칙이라는` 이 `규칙이라` 에서 멈춘다(`라` · `이라` 는 꼬리가 아니다)."""
    lengths = [len(tail) for tail in search.KO_TAILS]
    assert lengths == sorted(lengths, reverse=True)
    assert search.strip_tail("규칙이라는") == "규칙"


def test_question_words_are_dropped_unless_they_are_all_there_is():
    assert _texts(["백업은", "어떻게", "뜨나요"]) == ["백업", "뜨"]
    assert _texts(["누가", "얼마나", "뭐가", "학교"]) == ["학교"]
    assert _texts(["수요", "예측"]) == ["수요", "예측"]  # 내용 낱말을 의문사로 버리지 않는다
    assert _texts(["어디", "왜"]) == ["어디", "왜"]


def test_query_terms_fold_duplicates_after_stripping():
    """겹침은 떼고 나서 접는다 — `백업 백업을 백업은` 은 낱말 하나다 (D96 ② 가 세는 단위)."""
    assert search.query_terms(["백업", "백업을", "백업은", "방법"]) == [
        search.Term("백업", ("백업", "백업을", "백업은")),
        search.Term("방법", ("방법",)),
    ]


@pytest.mark.parametrize(
    ("lexemes", "kept"),
    [
        (["타임아웃", "을"], ["타임아웃"]),          # `타임아웃`을 — 파서가 둘로 낸다
        (["docs/plan.md", "에서만"], ["docs/plan.md"]),  # 떼고 나면 `에서` 다
        (["migrate", "하는", "하면"], ["migrate"]),  # 떼면 `하` 라 적힌 꼴로 본다
        (["토큰", "인가", "하나", "이란", "인지"], ["토큰", "인가", "하나", "이란", "인지"]),  # 명사이기도 하다
        (["을", "어디"], ["을", "어디"]),            # 다 빠지면 둔다
    ],
)
def test_lone_tails_are_dropped_unless_they_are_all_there_is(lexemes, kept):
    assert _texts(lexemes) == kept


def test_exact_lexemes_are_the_stem_and_the_lexemes_as_written():
    """순서의 둘째 열쇠 (D96 ⑤) — 줄기와 질의에 적힌 꼴이고, 머리 일치(`:*`)가 아니다."""
    assert search.exact_lexemes(search.Term("백업", ("백업을", "백업은"))) == "'백업' | '백업을' | '백업은'"
    assert search.exact_lexemes(search.Term("d9", ("d9",))) == "'d9'"
    assert search.exact_lexemes(search.Term("it's", ("it's",))) == "'it''s'"


@pytest.mark.parametrize(
    ("term", "literal"),
    [
        ("백업", "'백업':*"),
        ("it's", "'it''s':*"),
        ("a\\b", "'a\\\\b':*"),
        ("a:b", "'a:b':*"),
    ],
)
def test_prefix_lexeme_quotes_for_tsquery(term, literal):
    assert search.prefix_lexeme(term) == literal


@pytest.mark.parametrize(
    ("query", "websearch"),
    [
        ("배포 -롤백", "'배포' & !'롤백'"),
        ("배포 or 롤백", "'배포' | '롤백'"),
        ('"배포"', "'배포'"),  # `"` 는 Postgres 가 무엇으로 읽든 연산자를 쓴 것이다
    ],
)
def test_operators_are_read_from_what_postgres_parsed(query, websearch):
    assert search.reads_operators(query, websearch)


@pytest.mark.parametrize(
    ("query", "websearch"),
    [
        ("배포 실패", "'배포' & '실패'"),
        ("pre-commit 훅", "'pre-commit' <-> 'pre' <-> 'commit' & '훅'"),  # 구는 연산자가 아니다
        ("x!y|z", "'x!y|z'"),  # 렉심 안의 `!` · `|` 는 연산자가 아니다 — 따옴표 안을 지운 뒤 본다
        ("it's|", "'it''s|' & 'x'"),  # `''` 는 렉심 안의 따옴표 하나다 — 렉심이 거기서 끝나지 않는다
    ],
)
def test_phrases_and_quoted_lexemes_are_not_operators(query, websearch):
    assert not search.reads_operators(query, websearch)


def test_the_pinned_values():
    """정본은 ADR D96 이다. 바꾸려면 ADR 을 먼저 고친다."""
    assert search.TERM_MAX == 16
    assert search.COVER_MIN == 0.45
    assert search.STRIP_ROUNDS == 3
    assert search.WEIGHT_FLOOR == 300
    assert search.WEIGHT_DIGITS == 9
    assert search.KO_AFTER_ONE_SYLLABLE == frozenset("은 는 을 를 에 와 엔 랑".split())
