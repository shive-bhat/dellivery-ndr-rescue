"""The only place that knows what time it is.

Everything is IST (Asia/Kolkata). A server running in UTC is wrong about
"today" for the first 5.5 hours of every IST day, and the TMS validates
re-attempt dates against IST, so no other module may call date.today() or
datetime.now() directly. Tests freeze time with set_now().
"""
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
MAX_DAYS_AHEAD = 3  # TMS accepts re-attempt dates from today to today+3

_frozen: datetime | None = None


def set_now(dt: datetime | None) -> None:
    """Tests only. Pass an aware datetime, or None to unfreeze."""
    global _frozen
    if dt is not None and dt.tzinfo is None:
        raise ValueError("frozen time must be timezone-aware")
    _frozen = dt


def now() -> datetime:
    return (_frozen or datetime.now(IST)).astimezone(IST)


def today() -> date:
    return now().date()


def now_iso() -> str:
    return now().isoformat(timespec="seconds")


def is_sunday(d: date) -> bool:
    return d.weekday() == 6


def window() -> list[date]:
    """Dates the TMS will accept for a re-attempt: today..today+3, no Sundays."""
    t = today()
    return [t + timedelta(days=i) for i in range(MAX_DAYS_AHEAD + 1) if not is_sunday(t + timedelta(days=i))]


def check_date(d: date) -> str:
    """'' if bookable, else 'past' | 'out_of_range' | 'sunday'."""
    t = today()
    if d < t:
        return "past"
    if d > t + timedelta(days=MAX_DAYS_AHEAD):
        return "out_of_range"
    if is_sunday(d):
        return "sunday"
    return ""


def next_bookable(d: date) -> date | None:
    """First bookable date on or after d, or None if the window has none."""
    for w in window():
        if w >= d:
            return w
    return None
