import pytest

from orberad_planner.data import when


def test_dates_are_not_instants():
    assert when.is_date("2030-03-18") and not when.is_date("2030-02-30")
    assert not when.is_date("2030-03-18T10:00:00+00:00")
    assert when.parse("2030-03-18") is None
    assert when.parse("2030-03-18T10:00:00") is None  # no offset
    assert when.parse("nonsense") is None and when.parse(None) is None
    assert when.parse("2030-03-18T11:00:00+01:00") == when.parse("2030-03-18T10:00:00+00:00")


def test_check_time():
    assert when.check_time("2030-03-18", field="due") == "2030-03-18"
    with pytest.raises(ValueError, match="due: an ISO time or a date"):
        when.check_time("soon", field="due")


def test_window_order_and_length():
    when.check_window("2030-03-01", "2030-05-02")  # 62 days
    with pytest.raises(ValueError, match="at most 62"):
        when.check_window("2030-03-01", "2030-05-03")
    with pytest.raises(ValueError, match="after the start"):
        when.check_window("2030-03-02", "2030-03-02")


def test_a_date_is_due_at_the_end_of_that_local_day():
    midnight = when.parse("2030-03-19T00:00:00+00:00")
    assert when.due_at("2030-03-18") == midnight - 1
    assert when.due_at("2030-03-18", 3600) == midnight - 3601
    assert when.due_at("2030-03-18T17:00:00+00:00", 3600) == when.parse("2030-03-18T17:00:00+00:00")
    assert when.due_at(None) is None and when.due_at("x") is None
