from datetime import date, datetime

import pytest

from app import clock, dates


@pytest.fixture(autouse=True)
def wed():
    # Wednesday 23 Dec 2026, 11:33 IST
    clock.set_now(datetime(2026, 12, 23, 11, 33, tzinfo=clock.IST))
    yield
    clock.set_now(None)


def d(s):
    return dates.parse(s)


@pytest.mark.parametrize("text,want", [
    ("tomorrow morning", date(2026, 12, 24)),
    ("day after tomorrow please", date(2026, 12, 25)),
    ("kal bhej do", date(2026, 12, 24)),
    ("parso aana", date(2026, 12, 25)),
    ("आज शाम को", date(2026, 12, 23)),
    ("कल सुबह", date(2026, 12, 24)),
    ("परसों दोपहर", date(2026, 12, 25)),
    ("நாளை காலை", date(2026, 12, 24)),
    ("நாளை மறுநாள் மாலை", date(2026, 12, 25)),
    ("in 2 days", date(2026, 12, 25)),
    ("friday please", date(2026, 12, 25)),
    ("25th december", date(2026, 12, 25)),
    ("25/12", date(2026, 12, 25)),
])
def test_dates(text, want):
    r = d(text)
    assert r.date == want and r.ok, (text, r)


def test_day_after_tomorrow_is_not_tomorrow():
    r = d("day after tomorrow")
    assert r.date == date(2026, 12, 25) and r.candidates == [date(2026, 12, 25)]


def test_tamil_day_after_not_tomorrow():
    assert d("நாளை மறுநாள்").date == date(2026, 12, 25)


def test_sunday_refused_with_alternatives():
    clock.set_now(datetime(2026, 12, 25, 10, 0, tzinfo=clock.IST))  # Friday
    r = d("sunday")  # 27 Dec, inside the +3 window but not bookable
    assert r.date is None and r.problems == ["sunday"]
    assert dates.alternatives(r.asked_date) == [date(2026, 12, 26), date(2026, 12, 28)]


def test_out_of_range_has_no_date():
    r = d("28th december")  # +5 days
    assert r.date is None and r.problems == ["out_of_range"]
    assert r.asked_date == date(2026, 12, 28)


def test_two_dates_is_ambiguous_not_a_guess():
    r = d("tomorrow or day after")
    assert r.date is None and "ambiguous" in r.problems


def test_no_date():
    assert d("ok thanks").problems == ["none"]


@pytest.mark.parametrize("text,slot", [
    ("4 pm", "afternoon"), ("5 pm", "evening"), ("11 am", "morning"), ("12 pm", "afternoon"),
    ("subah", "morning"), ("शाम", "evening"), ("மாலை", "evening"), ("காலை", "morning"),
    ("evening", "evening"), ("4 baje", "afternoon"), ("morning or evening", None), ("hello", None),
])
def test_slots(text, slot):
    assert dates.parse_slot(text) == slot


def test_four_pm_day_after_tomorrow():
    r = d("4 pm day after tomorrow")
    assert r.date == date(2026, 12, 25) and r.slot == "afternoon"


def test_year_rollover():
    clock.set_now(datetime(2026, 12, 30, 9, 0, tzinfo=clock.IST))
    r = d("2 jan")
    assert r.asked_date == date(2027, 1, 2) and r.date == date(2027, 1, 2)
