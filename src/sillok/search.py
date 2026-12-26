"""6단계 검색의 순수 로직 (D33).

**여기에는 DB 가 없다.** 두 순위를 RRF 로 합치고, 문서당 상한을 걸고, 최종 순서를 정하는
것까지가 이 모듈이다. SQL 은 `service.py` 에만 있다 (D19). `ingest.py` 와 같은 갈래이고
이유도 같다 — 검사가 싸다.

검색은 틀려도 예외를 던지지 않는다. 병합이 틀리면 결과가 조금 덜 맞을 뿐이고 응답은 200 이다.
그래서 규칙 하나하나가 검사로 잠겨야 한다.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# --- D33 이 못 박은 값 ------------------------------------------------------
# 정본은 adr/0001-v1-stack-decisions.md §D33 이다. 여기서 바꾸지 않는다.

RRF_K = 60
CANDIDATE_POOL = 60          # 고정(D86 뒤 팔은 하나). top_k 에 비례시키지 않는다
PER_DOCUMENT_CAP = 2
TOP_K_DEFAULT = 8
TOP_K_MAX = 12
EXCERPT_MAX = 800
ELLIPSIS = "…"
SCORE_DIGITS = 6

# --- D96 이 못 박은 값 ------------------------------------------------------
# 정본은 adr/0001-v1-stack-decisions.md §D96 · §D112 이다. 문턱 둘은 재서 고른 수다 — 여기서 바꾸지 않는다.

TERM_MAX = 16               # 접은 낱말이 이보다 많으면 VALIDATION (D96 ②)
COVER_MIN = 0.40            # 행이 맞힌 낱말 무게 합 ≥ 이 값 × 전체 무게 합 (D96 ④ · D112 ①)
COVER_MANY_MIN = 0.30       # 서로 다른 낱말을 COVER_MANY_TERMS 이상 맞힌 행의 문턱 (D112 ①)
COVER_MANY_TERMS = 3
STRIP_ROUNDS = 3            # 조사·어미를 되풀이해 떼는 횟수 (D96 ①)
WEIGHT_FLOOR = 300          # 무게를 셀 때 project 의 행 수는 적어도 이만큼으로 본다 (D96 ③)
WEIGHT_DIGITS = 9           # 무게 합을 접는 자리 — 수학적으로 같은 합이 끝자리로 갈리지 않는다 (D96 ⑤)

# --- D111 이 못 박은 값 -----------------------------------------------------
# 지난 일을 적은 문서는 맞힌 무게를 이만큼으로 보고 순서를 정한다. 히트는 정하지 않는다 (덮음은 낮추기 전의 무게로 잰다).
# 0.9 와 폴더 이름은 이 저장소와 다른 저장소 셋으로 골랐다 — 바꾸면 D111 의 질문으로 다시 잰다. `specs` 는 지금의 명세를 두는 저장소가 있어 넣지 않는다.

RECORD_WEIGHT = "0.9"  # SQL 의 numeric 으로 그대로 간다 — 부동소수점이면 같은 무게가 끝자리로 갈린다
RECORD_FOLDERS = frozenset({"history", "plans", "releases", "reports"})
RETIRED_STATUSES = frozenset({"stale", "superseded"})
RECORD_PATH = "(^|/)(" + "|".join(sorted(RECORD_FOLDERS)) + ")/"

# 낱말 끝에서 떼는 한글 조사·어미 (D96 ① · D101 ①). 사전이 아니라 손으로 고른 목록이다 — 고르는 셋으로 쟀다.
# 가장 긴 것부터 본다. 같은 길이의 둘이 한 낱말의 꼬리가 될 수는 없으므로 길이 다음 순서는 판정을 바꾸지 않는다.
KO_TAILS: tuple[str, ...] = tuple(
    sorted(
        set(
            """
            에서부터 으로부터 로부터 에게서 한테서 에서는 에서도 에서의 으로는 으로도 으로서 으로써 이라는 이라고 이라면
            하려면 되려면 하나요 되나요 인가요 한가요 하는가 되는가 됩니까 합니까 입니까 하는지 되는지 인지
            에서 에게 한테 까지 부터 마다 처럼 보다 으로 로는 로도 로서 로써 에는 에도 와는 과는 이나 이란 라는 라고 이며 이고 이다
            인가 하나 되나 나요 까요 는가 은가 하면 되면 려면 으면 하는 되는 하기 되기 한다 된다 했다 됐다 하고 되고 해야 돼야 는지 은지
            합니다 됩니다 입니다 습니다 하세요 할지 될지 할까 될까 해서 돼서 되어 하여 하며 되며 해도 돼도 하도록 되도록
            하려고 되려고 하거나 되거나 했던 하던 했을 됐을 했는지 됐는지 하였다 되었다 하지 되지 인데 하는데 되는데 한다면 된다면
            했습니다 됐습니다 했는데 됐는데 하면서 되면서 해요 돼요 했나요 됐나요 합니까 됩니까 라면 란
            할 될 한 된 은 는 이 가 을 를 의 에 로 와 과 도 만 나 요 랑 엔 면
            """.split()
        ),
        key=lambda tail: (-len(tail), tail),
    )
)

# 꼬리만으로 된 렉심은 질의에서 뺀다 (D96 ①). 파서는 `` `타임아웃`을 `` · `docs/plan.md를` 에서 `을` · `를` 을 따로 낸다 —
# 두면 색인에 없는 낱말로 세어져 앞의 낱말을 덮는다. 명사이기도 한 넷은 남긴다.
KO_LONE_TAILS = frozenset(KO_TAILS) - frozenset("인가 하나 이란 인지".split())

# 떼면 한글 한 자가 남을 때 떼는 한 자 꼬리 (D96 ①). 나머지 한 자 꼬리는 낱말의 끝소리이기도 하다 —
# `평가` · `추가` · `차이` · `회의` · `수요` 를 `평` · `추` · `차` 로 줄이면 머리가 같은 남의 낱말이 걸린다.
KO_AFTER_ONE_SYLLABLE = frozenset("은 는 을 를 에 와 엔 랑".split())
# 긴 꼬리를 떼면 한 자가 남는 자리에서 지키는 두 자 명사 (D101 ②) — 끝소리가 꼬리의 첫 글자와 같다.
# `결과는` 은 `과는` 을 떼어 `결` 이 되지 않고 `결과` 다. 여기 없는 것은 그대로 뗀다 — `원하는` · `안되나요` · `키라는` 은 `원` · `안` · `키` 다.
# 빠진 명사는 한 자로 줄어 범위만 넓어지지만, 잘못 지키면 문서에 없는 낱말이 되어 질의가 0건이 된다. 그래서 막을 것이 아니라 지킬 것을 적는다.
KO_SHORT_NOUNS = frozenset(
    """
    결과 효과 성과 통과 초과 경과 부과 사과 학과
    경로 회로 도로 진로 통로 선로 항로 미로 세로 가로 서로
    부하 이하 저하 지하 상하 인하 낙하
    이해 피해 오해 손해 방해 침해 저해 견해 재해 분해
    차이 사이 길이 높이 깊이 넓이 나이 놀이 나라 정보
    """.split()
)

# 묻는 말에만 있고 문서에는 거의 없는 낱말 (D96 ①). 떼는 중에 이 꼴이 되면 더 떼지 않는다 — `누가` 는 `누` 가 되지 않는다.
KO_QUESTION_WORDS = frozenset("어디서 어떻게 왜 무엇 뭐 뭘 무슨 어디 어느 어떤 누가 누구 언제 몇 얼마 얼마나 그 이 저 것 수 때 뭐가 것이 것도 때가 때도".split())

# 영어의 기능어 (D112 ②). PostgreSQL 이 싣는 `english.stop` 그대로다 — 손으로 고르지 않는다.
# 한글이 든 질의에서는 빼지 않는다. `AND 재현율` 의 `AND` 는 묻는 말이 아니라 찾는 말이다.
EN_STOP_WORDS = frozenset(
    """
    i me my myself we our ours ourselves you your yours yourself yourselves he him his himself she her
    hers herself it its itself they them their theirs themselves what which who whom this that these
    those am is are was were be been being have has had having do does did doing a an the and but if or
    because as until while of at by for with about against between into through during before after
    above below to from up down in out on off over under again further then once here there when where
    why how all any both each few more most other some such no nor not only own same so than too very s
    t can will just don should now
    """.split()
)

# tsquery 글의 렉심 하나 — 따옴표 안이고 `''` 는 따옴표 하나다. 연산자를 찾기 전에 이것을 지운다.
_TSQUERY_LEXEME = re.compile(r"'(?:[^']|'')*'")
_HANGUL = re.compile("[가-힣]")


def strip_tail(lexeme: str) -> str:
    """낱말 끝의 조사·어미를 떼는 일을 `STRIP_ROUNDS` 번까지 되풀이한다 (D96 ①).

    한 번에는 가장 긴 꼬리 하나를 뗀다. 떼면 아무것도 남지 않는 꼬리는 건너뛰고 더 짧은 꼬리를 본다
    (`에서` 한 낱말은 그대로다). 떼고 남는 것이 `으` 로 끝나면 그 낱말은 더 떼지 않는다 —
    `으로` 한 낱말에서 `로` 만 떼어 `으` 를 만들지 않는다. 남는 것이 한글 한 자면 한 자 꼬리는
    `KO_AFTER_ONE_SYLLABLE` 만 떼고, 더 긴 꼬리는 `KO_SHORT_NOUNS` 의 명사를 남긴다. 의문사가 되면 거기서 멈춘다.
    """
    for _ in range(STRIP_ROUNDS):
        if lexeme in KO_QUESTION_WORDS:
            break
        stripped = _strip_once(lexeme)
        if stripped == lexeme:
            break
        lexeme = stripped
    return lexeme


def _strip_once(lexeme: str) -> str:
    for tail in KO_TAILS:
        if lexeme.endswith(tail):
            stem = lexeme[: -len(tail)]
            if not stem:
                continue
            if stem.endswith("으"):
                return lexeme
            if len(stem) == 1 and "가" <= stem <= "힣":
                if len(tail) == 1 and tail not in KO_AFTER_ONE_SYLLABLE:
                    return lexeme
                if len(tail) > 1 and lexeme[:2] in KO_SHORT_NOUNS:
                    return lexeme[:2]
            return stem
    return lexeme


@dataclass(frozen=True)
class Term:
    """질의의 낱말 하나 (D96 ①). `text` 는 머리 일치로 맞추는 줄기, `lexemes` 는 그 줄기로 접힌 질의의 렉심들이다."""

    text: str
    lexemes: tuple[str, ...]


def query_terms(lexemes: list[str]) -> list[Term]:
    """질의의 렉심 → 낱말 (D96 ①). 순서를 지키며 겹치는 것을 접는다.

    의문사와 꼬리만으로 된 것, 한글이 없는 질의의 영어 기능어(D112 ②)는 빼되, 다 빠지면 그대로 둔다 —
    `어디` 만 묻는 질의를 0건이 아니라 그 낱말로 찾는다.
    """
    folded: dict[str, list[str]] = {}
    for lexeme in lexemes:
        folded.setdefault(strip_tail(lexeme), []).append(lexeme)
    terms = [Term(text, tuple(raw)) for text, raw in folded.items()]
    stop = frozenset() if any(_HANGUL.search(lexeme) for lexeme in lexemes) else EN_STOP_WORDS
    return [term for term in terms if term.text not in stop and not _says_nothing(term)] or terms


def _says_nothing(term: Term) -> bool:
    """의문사이거나 꼬리만으로 된 낱말인가. `에서만` 은 떼면 `에서` 가 되고, `하는` 은 떼면 `하` 가 되어 적힌 꼴로도 본다."""
    return (
        term.text in KO_QUESTION_WORDS
        or term.text in KO_LONE_TAILS
        or all(lexeme in KO_LONE_TAILS for lexeme in term.lexemes)
    )


def _quoted(lexeme: str) -> str:
    """렉심 하나를 `::tsquery` 로 바꿀 글로 — 사전을 다시 거치지 않는다.

    따옴표 안에서 tsquery 는 `\\` 를 다음 글자의 탈출로, `''` 를 따옴표 하나로 읽는다.
    """
    return "'" + lexeme.replace("\\", "\\\\").replace("'", "''") + "'"


def prefix_lexeme(term: str) -> str:
    """줄기 하나를 머리 일치 tsquery 로 (D96 ①)."""
    return _quoted(term) + ":*"


def exact_lexemes(term: Term) -> str:
    """그 낱말의 줄기나 질의의 렉심 그대로에만 맞는 tsquery (D96 ⑤) — `d9` 가 `d90` 보다 먼저 나온다."""
    return " | ".join(_quoted(lexeme) for lexeme in dict.fromkeys((term.text, *term.lexemes)))


def reads_operators(query: str, websearch: str) -> bool:
    """이벤트 질의가 websearch 의 연산자를 쓰는가 (D96 ⑥). `websearch` 는 `websearch_to_tsquery(query)::text` 다.

    글자로 흉내 내지 않고 Postgres 가 읽은 것을 본다 — 부정(`!`)이나 OR(`|`)을 만들었거나 질의에 `"` 가 있으면 쓴 것이다.
    `<->` 는 보지 않는다 — websearch 는 연산자가 없어도 `pre-commit` · `1-2` 를 구로 읽는다.
    글자로 정하면 두 쪽으로 다 틀린다: `- -` · `(-x` 를 놓치고 `x-` · `--` 를 연산자로 본다 (2026-12-22 퍼지 2만).
    """
    return '"' in query or any(op in _TSQUERY_LEXEME.sub("", websearch) for op in "!|")


@dataclass(frozen=True)
class Ranked:
    """한 팔이 돌려준 한 행. `rank` 는 그 팔의 완결된 정렬 위의 `rank()` 다."""

    key: tuple            # 최종 정렬 키 (repo, path, chunk_idx)
    doc: object           # 문서당 상한을 셀 단위 — 문서 id
    rank: int
    row: dict


def rrf(*lists: list[Ranked]) -> dict:
    """순위만 합친다. 점수는 섞지 않는다.

    **없는 목록의 항은 더하지 않는다.** 한 목록에 없는 행은 "꼴찌"가 아니라 그 목록에 없다 —
    없는 것에 순위를 매기면 그 목록에 들지 못한 행이 조직적으로 밀리거나 앞선다.
    지금 호출자는 목록 하나만 넘긴다 — 문서의 키워드 팔이다 (D86). 그 위의 RRF 는 순위의 단조 재표기다.

    덧셈 순서를 고정한다. 정하지 않으면 같은 입력이 마지막 자리에서 다른 값을 낼 수 있고
    그 차이가 동점 판정을 바꾼다 — **키워드 항을 먼저 더한다** (호출자가 그 순서로 넘긴다).
    """
    merged: dict = {}
    for ranked in lists:
        for item in ranked:
            slot = merged.get(item.key)
            if slot is None:
                slot = merged[item.key] = {"score": 0.0, "doc": item.doc, "row": item.row}
            slot["score"] += 1.0 / (RRF_K + item.rank)
    return merged


def cap_per_document(merged: dict) -> list[tuple]:
    """한 문서는 최대 두 행이다 (D33 §6).

    **상한은 `LIMIT` 앞에 적용한다.** 그래야 `top_k=8` 의 결과가 `top_k=12` 결과의 앞 여덟 줄이 된다.
    **버린 행을 다른 문서로 메우지 않는다** — 메우면 `top_k` 가 늘 가득 차 상한이 도는지 아무도 모른다.
    """
    seen: dict = {}
    kept: list[tuple] = []
    for key in sorted(merged, key=lambda k: (-merged[k]["score"], k)):
        doc = merged[key]["doc"]
        n = seen.get(doc, 0)
        if n >= PER_DOCUMENT_CAP:
            continue
        seen[doc] = n + 1
        kept.append(key)
    return kept


def order_and_cut(merged: dict, top_k: int) -> list[dict]:
    """최종 정렬은 `score DESC` 다음에 키다 — 한 project 안의 총순서다.

    같은 입력에 같은 여덟 줄이 나온다. 순서가 실행마다 달라지면
    9단계의 `kb_query_logs` 가 무엇의 기록도 아니게 된다.
    """
    out: list[dict] = []
    for key in cap_per_document(merged)[:top_k]:
        slot = merged[key]
        row = dict(slot["row"])
        # 자릿수는 표시 안정성 때문이고, 정렬은 반올림 전 값으로 이미 끝났다.
        row["score"] = round(slot["score"], SCORE_DIGITS)
        out.append(row)
    return out


def clip_excerpt(text: str) -> str:
    """800자에서 자르고, 잘렸으면 말줄임표 한 글자를 붙인다 (D33 §8).

    붙이지 않으면 절단과 청크의 끝을 구분할 수 없다.
    **그 글자(와 두 조각 사이의 ` … `, D96 ⑤)가 API 가 넣는 유일한 문자다** — 빈 결과에 문장을 넣지 않는 금지와 다르다.
    """
    if len(text) <= EXCERPT_MAX:
        return text
    return text[: EXCERPT_MAX - 1] + ELLIPSIS
