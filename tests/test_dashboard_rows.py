import pytest

from dashboard.botadmin import rows


def test_tasks_round_trip():
    tasks = [{"text": "buy cake", "done": False}, {"text": "balloons", "done": True}]
    assert rows.rows_to_tasks(rows.tasks_to_rows(tasks)) == tasks


def test_rows_drop_deleted_and_blank_and_follow_order():
    got = rows.rows_to_tasks([{"text": "a", "done": False, "ORDER": 2},
                              {"text": "b", "done": True, "ORDER": 1},
                              {"text": "c", "done": False, "DELETE": True},
                              {"text": "  ", "done": False}])
    assert got == [{"text": "b", "done": True}, {"text": "a", "done": False}]


def test_text_stripped_and_unordered_rows_keep_position():
    got = rows.rows_to_tasks([{"text": " a ", "done": False, "ORDER": None},
                              {"text": "b", "done": False, "ORDER": 1}])
    assert got == [{"text": "b", "done": False}, {"text": "a", "done": False}]


@pytest.mark.parametrize("bad", [[{"text": "x", "done": False}] * 26,
                                 [{"text": "x" * 201, "done": False}], []])
def test_task_limits(bad):
    with pytest.raises(ValueError):
        rows.rows_to_tasks(bad)


def test_max_items_allowed():
    assert len(rows.rows_to_tasks([{"text": "x", "done": False}] * 25)) == 25


def test_signups_round_trip_with_string_keys():
    stored = {"11": {"display_name": "Ann", "plus_ones": 2}, "5": {"display_name": "Bo", "plus_ones": 0}}
    r = rows.signups_to_rows(stored)
    assert r[0]["user_id"] == 11
    assert rows.rows_to_signups(r) == stored
    assert list(rows.rows_to_signups(r)) == ["11", "5"]


def test_deleted_signup_dropped():
    r = [{"user_id": 1, "display_name": "A", "plus_ones": 0, "DELETE": True},
         {"user_id": 2, "display_name": "B", "plus_ones": 1}]
    assert rows.rows_to_signups(r) == {"2": {"display_name": "B", "plus_ones": 1}}


def test_duplicate_or_negative_signup_rejected():
    with pytest.raises(ValueError):
        rows.rows_to_signups([{"user_id": 1, "display_name": "A", "plus_ones": 0},
                              {"user_id": 1, "display_name": "B", "plus_ones": 0}])
    with pytest.raises(ValueError):
        rows.rows_to_signups([{"user_id": 1, "display_name": "A", "plus_ones": -1}])
