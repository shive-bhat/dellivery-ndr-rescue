from datetime import date, datetime, timezone

import pytest

from app import clock

IST = clock.IST


def freeze(y, m, d, hh=12, mm=0, tz=IST):
    clock.set_now(datetime(y, m, d, hh, mm, tzinfo=tz))


def test_today_is_ist_even_when_utc_is_still_yesterday():
    # 00:30 IST on Tue 22 Dec 2026 == 19:00 UTC on Mon 21 Dec
    clock.set_now(datetime(2026, 12, 21, 19, 0, tzinfo=timezone.utc))
    assert clock.today() == date(2026, 12, 22)


def test_just_before_ist_midnight_is_still_same_day():
    freeze(2026, 12, 22, 23, 59)
    assert clock.today() == date(2026, 12, 22)


def test_frozen_time_must_be_aware():
    with pytest.raises(ValueError):
        clock.set_now(datetime(2026, 12, 22, 12, 0))


def test_window_skips_sunday():
    freeze(2026, 12, 25)  # Friday: Fri, Sat, (Sun skipped), Mon
    assert clock.window() == [date(2026, 12, 25), date(2026, 12, 26), date(2026, 12, 28)]


def test_window_on_tuesday_has_four_days():
    freeze(2026, 12, 22)
    assert len(clock.window()) == 4


@pytest.mark.parametrize("d,expected", [
    (date(2026, 12, 21), "past"),
    (date(2026, 12, 22), ""),
    (date(2026, 12, 25), ""),
    (date(2026, 12, 26), "out_of_range"),
])
def test_check_date_tuesday(d, expected):
    freeze(2026, 12, 22)
    assert clock.check_date(d) == expected


def test_sunday_inside_window():
    freeze(2026, 12, 26)  # Saturday; Sunday 27 is +1
    assert clock.check_date(date(2026, 12, 27)) == "sunday"


def test_sunday_today():
    freeze(2026, 12, 27)
    assert clock.check_date(date(2026, 12, 27)) == "sunday"
    assert clock.window()[0] == date(2026, 12, 28)


def test_next_bookable_rolls_past_sunday():
    freeze(2026, 12, 26)
    assert clock.next_bookable(date(2026, 12, 27)) == date(2026, 12, 28)


def test_next_bookable_none_outside_window():
    freeze(2026, 12, 22)
    assert clock.next_bookable(date(2026, 12, 30)) is None
