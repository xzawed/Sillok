"""앞의 사건을 가리키는 두 필드 — `repeats` · `supersedes` (D113). DB 가 필요하다."""

from __future__ import annotations

import json

import pytest

from sillok import service

from dbcheck import DSN, needs_db

PROJECT = "t_links"
OTHER = "t_links_other"

pytestmark = [needs_db]


@pytest.fixture(autouse=True)
def clean(db):
    def wipe():
        for table in ("kb_query_logs", "kb_events"):
            db.execute(f"DELETE FROM {table} WHERE project = ANY(%s)", ([PROJECT, OTHER],))

    wipe()
    yield
    wipe()


def save(cause=None, project=PROJECT, **extra):
    body = {"project": project, "kind": "incident", "title": "배치 멈춤", "summary": "요약", "module": "batch",
            "occurred_at": "2026-12-01T00:00:00Z", "result": "success", **extra}
    if cause is not None:
        body["root_cause"] = cause
    return service.save_event(DSN, body)["id"]


def causes(**filters):
    return [(r["root_cause"], r["count"]) for r in service.event_stats(DSN, PROJECT, **filters)["repeat_causes"]]


def head(event_id):
    return service.get_event(DSN, event_id, PROJECT)["superseded_by"]


def test_the_links_come_back_as_fields_and_not_in_the_payload():
    first = save("원인")
    later = save("원인", repeats=first, supersedes=first, payload={"k": 1})
    got = service.get_event(DSN, later, PROJECT)
    assert (got["repeats"], got["supersedes"], got["superseded_by"], got["payload"]) == (first, first, None, {"k": 1})
    got = service.get_event(DSN, first, PROJECT)
    assert (got["repeats"], got["supersedes"], got["superseded_by"], got["payload"]) == (None, None, later, {})


@pytest.mark.parametrize("field", ["repeats", "supersedes"])
@pytest.mark.parametrize("value", [True, 0, -1, "1", 1.0, 2**63])
def test_a_value_that_is_not_an_id_is_refused(field, value):
    with pytest.raises(service.ValidationFailed) as caught:
        save("원인", **{field: value})
    assert str(caught.value) == f"{field} must be an event id"


@pytest.mark.parametrize("field", ["repeats", "supersedes"])
def test_another_projects_event_and_a_missing_one_read_the_same(field):
    """D35. 존재를 흘리지 않는다. 거절하면 행도 남지 않는다."""
    theirs = save("원인", project=OTHER)
    said = set()
    for target in (theirs, theirs + 10_000_000):
        with pytest.raises(service.ValidationFailed) as caught:
            save("원인", **{field: target})
        said.add(str(caught.value))
    assert said == {f"{field} is not an event of this project"}
    assert service.event_stats(DSN, PROJECT)["total"] == 0


@pytest.mark.parametrize("field", ["repeats", "supersedes"])
def test_the_payload_may_not_carry_the_field_names(field):
    with pytest.raises(service.ValidationFailed, match="not payload keys"):
        save("원인", payload={field: 1})


@pytest.mark.parametrize("query", ["배치", None, '"배치"'])
def test_search_points_a_superseded_event_at_the_one_to_follow(query):
    """세 길(덮음 · 필터만 · 연산자) 다 싣는다. 고친 것이 또 고쳐졌으면 끝의 것이다."""
    first = save("첫 원인")
    second = save("둘째 원인", supersedes=first)
    third = save("셋째 원인", supersedes=second)
    rows = service.search_events(DSN, {"project": PROJECT, "query": query})["results"]
    assert {r["id"]: r["superseded_by"] for r in rows} == {first: third, second: third, third: None}


def test_the_later_of_two_replacements_wins():
    first = save("원인")
    save("하나", supersedes=first)
    last = save("둘", supersedes=first)
    assert head(first) == last


def test_a_repeat_with_its_own_wording_is_still_counted():
    """원인을 적는 말은 사람마다 다르다 — 글이 같은 것만 세면 재발이 보이지 않는다. 보이는 것은 나중에 적은 말이다."""
    first = save("풀이 바닥났다")
    second = save("커넥션을 다 썼다", repeats=first)
    save("접속 상한에 걸렸다", repeats=second)
    save("상관없는 원인")
    assert causes() == [("접속 상한에 걸렸다", 3)]


def test_the_same_wording_still_counts_without_a_link():
    save("같은 글")
    save("같은 글")
    assert causes() == [("같은 글", 2)]


# 사건마다 (원인, repeats, supersedes). 뒤의 둘은 이 목록에서의 차례(1부터)다.
@pytest.mark.parametrize("story, want", [
    # 사건 하나를 바로잡아 다시 적은 것이다 — 재시도로 두 번 적혀도, 사이에 원인 없는 결정이 끼어도 한 번 난 일이다
    ([("틀림", 0, 0), ("맞음", 0, 1)], []),
    ([("틀림", 0, 0), ("맞음", 0, 1), ("맞음", 0, 1)], []),
    ([("틀림", 0, 0), (None, 0, 1), ("맞음", 0, 2)], []),
    # 재발이면서 앞의 원인도 바로잡았다 — 두 번 난 일이고 원인은 나중 것이다
    ([("틀림", 0, 0), ("맞음", 1, 1)], [("맞음", 2)]),
    ([("틀림", 0, 0), ("틀림2", 1, 0), ("맞음", 2, 2)], [("맞음", 3)]),
    # 바로잡힌 사건의 재발은 이어진 끝에서 함께 센다
    ([("틀림", 0, 0), ("맞음", 0, 1), ("다른 말", 1, 0)], [("다른 말", 2)]),
    ([("틀림", 0, 0), ("맞음", 0, 1), (None, 1, 0)], [("맞음", 2)]),
    ([("가", 0, 0), ("틀림", 1, 0), ("맞음", 0, 2)], [("맞음", 2)]),
    # 원인 없는 결정이 장애를 대체해도 장애는 난 일이고, 결정은 난 일이 아니다
    ([("가", 0, 0), ("나", 1, 0), (None, 0, 1)], [("나", 2)]),
    ([("가", 0, 0), (None, 0, 1)], []),
    ([("틀림", 0, 0), ("맞음", 0, 1), (None, 0, 2), (None, 1, 0)], [("맞음", 2)]),  # 원인이 다 대체됐으면 나중 것이다
    # 결정이 틀렸음을 장애가 드러냈다 — 그 장애는 난 일이다
    ([(None, 0, 0), ("가", 0, 1), ("나", 2, 0)], [("나", 2)]),
    ([(None, 0, 0), ("가", 0, 1), ("나", 0, 1)], [("나", 2)]),
    # 나중에 적었어도 틀렸다고 한 원인은 보이지 않는다
    ([("가", 0, 0), ("나", 1, 0), (None, 0, 2)], [("가", 2)]),
    # 원인을 모르던 사건은 나중에 안 원인으로 센다. 아무도 적지 않았으면 원인이 아니다
    ([(None, 0, 0), ("가", 1, 0)], [("가", 2)]),
    ([(None, 0, 0), (None, 1, 0)], []),
    # 서로 다른 둘을 한 사건이 이었다
    ([("가", 0, 0), ("나", 0, 0), ("다", 1, 2)], [("다", 3)]),
])
def test_what_counts_as_one_more_time(story, want):
    ids = [None]
    for cause, repeats, supersedes in story:
        links = {k: ids[v] for k, v in (("repeats", repeats), ("supersedes", supersedes)) if v}
        ids.append(save(cause, **links))
    assert causes() == want


def test_the_filters_choose_the_rows_and_not_the_links():
    first = save("첫 말", occurred_at="2026-11-01T00:00:00Z", module="web")
    save("둘째 말", repeats=first)
    assert causes(since=service.parse_timestamp("2026-11-15T00:00:00Z", "since")) == []
    save("셋째 말", repeats=first)
    assert causes(since=service.parse_timestamp("2026-11-15T00:00:00Z", "since")) == [("셋째 말", 2)]
    assert causes(module="batch") == [("셋째 말", 2)] and causes(module="web") == []


@pytest.mark.parametrize("junk", ['{"repeats": "x", "supersedes": [1]}', '{"repeats": 1.5, "supersedes": true}',
                                  '{"repeats": 99999999999999999999, "supersedes": 99999999}'])
def test_links_an_older_version_let_through_are_read_as_absent(db, junk):
    """D113 전의 판은 `payload` 의 두 키를 막지 않는다. 읽는 쪽이 멈추지 않는다."""
    event = save("원인")
    db.execute("UPDATE kb_events SET payload = %s::jsonb WHERE id = %s", (junk, event))
    got = service.get_event(DSN, event, PROJECT)
    assert (got["repeats"], got["supersedes"], got["superseded_by"]) == (None, None, None)
    assert got["payload"] == json.loads(junk), "읽지 않은 값은 적힌 그대로 남는다"
    assert causes() == []
    assert service.search_events(DSN, {"project": PROJECT})["results"][0]["superseded_by"] is None


@pytest.mark.parametrize("field", ["repeats", "supersedes"])
@pytest.mark.parametrize("cause", [None, "제 원인"])
def test_a_link_into_another_project_shows_nothing_of_it(db, cause, field):
    """옛 판은 남의 id 도 `payload` 에 담는다. 그 원인이 이 project 의 통계로 나오지 않는다 (D35)."""
    theirs = save("남의 원인", project=OTHER)
    for _ in range(2):
        mine = save(cause)
        db.execute("UPDATE kb_events SET payload = jsonb_build_object(%s::text, %s::bigint) WHERE id = %s", (field, theirs, mine))
        assert service.get_event(DSN, mine, PROJECT)[field] is None
    assert causes() == ([] if cause is None else [(cause, 2)])


def test_a_link_to_itself_or_to_a_later_event_is_not_read(db):
    """옛 판은 아무 수나 담는다. 읽으면 고리가 생긴다."""
    first, second = save("가"), save("나")
    for event, target in ((first, second), (second, second)):
        db.execute("UPDATE kb_events SET payload = jsonb_build_object('repeats', %s::bigint, 'supersedes', %s::bigint)"
                   " WHERE id = %s", (target, target, event))
    assert (head(first), head(second), causes()) == (None, None, [])


def test_a_ledger_without_links_counts():
    assert causes() == []
    save("하나뿐")
    assert causes() == []
