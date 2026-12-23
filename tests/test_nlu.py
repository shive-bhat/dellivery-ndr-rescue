from datetime import date, datetime

import pytest

from app import clock, nlu
from tests.nlu_cases import T

TODAY = date(2026, 12, 22)  # Tuesday


@pytest.fixture(autouse=True)
def tue():
    clock.set_now(datetime(2026, 12, 22, 12, 0, tzinfo=clock.IST))
    yield
    clock.set_now(None)


def run(msg):
    return nlu.heuristic(msg, TODAY)


def judge(cat, msg, e):
    h = run(msg)
    if cat in ("multi", "ambig"):
        assert not h["confident"], f"committed on an unclear message: {h['actions']} {h['date']} {h['slot']}"
        return
    off = (date.fromisoformat(h["date"]) - TODAY).days if h["date"] else None
    acts = h["actions"]
    if e["intent"] == "reschedule":
        assert acts == ["reschedule"], acts
    elif e["intent"] == "refusal":
        assert acts == ["refuse"], acts
    elif e["intent"] == "prepaid":
        assert acts == ["prepaid"], acts
    elif e["intent"] == "address":
        assert "address" in acts, acts
    elif e["intent"] == "affirm":
        assert h["yes"] and not h["no"]
    elif e["intent"] == "deny":
        assert h["no"] and not h["yes"]
    if e["off"] is not None:
        assert off == e["off"], (off, h["date"])
    if e["slot"]:
        assert h["slot"] == e["slot"], h["slot"]
    if e["stop"] is not None:
        assert h["stop"] == e["stop"]
    if e["abusive"] is not None:
        assert h["abuse"] == e["abusive"]
    if e["notord"] is not None:
        assert h["not_ordered"] == e["notord"]
    if e["human"] is not None:
        assert h["human"] == e["human"]
    if e["disc"] is not None:
        assert h["refund_q"] == e["disc"]
    if e["offtopic"] is not None:
        assert h["offtopic"] == e["offtopic"]
        assert h["date"] is None and h["slot"] is None  # "weather today" is not a reschedule
    if e["pin"]:
        assert h["pincode"] == e["pin"]
    if e["pininv"] is not None:
        assert h["pincode_invalid"] == e["pininv"]
    if e["err"]:
        ok = e["err"] if isinstance(e["err"], tuple) else (e["err"],)
        assert h["date_problem"] in ok, h["date_problem"]
        assert h["date"] is None  # never carry a date the TMS would refuse


@pytest.mark.parametrize("cat,msg,e", T, ids=[f"{c}:{m[:28]}" for c, m, _ in T])
def test_probe_set(cat, msg, e):
    judge(cat, msg, e)


# Found by a second, unseen set of 31 messages (28 passed first time). These are the three that failed.
@pytest.mark.parametrize("msg,check", [
    ("23rd evening", lambda h: h["date"] == "2026-12-23" and h["slot"] == "evening"),
    ("12th main road, 5th cross, Pune 411001", lambda h: h["date"] is None and h["actions"] == ["address"]),
    ("do not return it, I need it", lambda h: not h["refuse"]),
    ("I don't want it, return it", lambda h: h["refuse"]),
    ("can I speak to your manager", lambda h: h["human"]),
    ("the bus stop is 100m from my house", lambda h: not h["stop"]),
    ("pls stop calling me", lambda h: h["stop"]),
    ("my pincode is 560 034", lambda h: h["pincode"] == "560034"),
])
def test_second_set_fixes(msg, check):
    assert check(run(msg))
