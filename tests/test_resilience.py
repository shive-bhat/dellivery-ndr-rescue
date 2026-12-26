"""Crash, restart, double-tap and load. These are the failures a real WhatsApp integration produces."""
import statistics
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import httpx
import pytest

from app import agent, clock, db
from app.tms import TMS
from app.writes import Writer
from tests.mock_tms import MockTMS


@pytest.fixture(autouse=True)
def _clock():
    clock.set_now(datetime(2026, 12, 22, 12, 0, tzinfo=clock.IST))  # Tuesday


def _ndr(awb: str, reason="CUSTOMER_NOT_REACHABLE", n=0):
    return {"ndr_id": f"N{n}", "awb": awb, "brand": "Zest", "reason_code": reason, "attempt_no": 1, "cod_amount": 499,
            "customer": {"name": "Asha Rao", "phone": f"97000{n:05d}", "preferred_language": "en"},
            "address": {"line1": "12 Old Rd", "city": "Pune", "pincode": "411001"}}


def _rig(monkeypatch, awbs):
    mocks, tmss = {}, {}
    for a in awbs:
        m = MockTMS()
        m.ship["awb"] = a
        mocks[a] = m
        tmss[a] = TMS(f"k-{a}", "http://tms", client=httpx.Client(transport=httpx.MockTransport(m.handler)), sleep=lambda s: None, max_retries=3)
    monkeypatch.setattr(agent, "_tms", lambda key: tmss[key.removeprefix("k-")])
    monkeypatch.setattr(agent, "_writer", lambda conv: Writer(tmss[conv["awb"]]))
    return mocks


class Crash(Exception):
    pass


def test_crash_after_the_write_lands_then_customer_resends_yes(tmpdb, monkeypatch):
    """The process dies after the TMS applied the write but before the reply was saved. On restart the customer taps 'yes' again."""
    mocks = _rig(monkeypatch, ["C1"])
    cid, _ = agent.start(_ndr("C1"), "k-C1")
    agent.handle(cid, "tomorrow morning")
    real = Writer.execute

    def die_after(self, *a, **kw):
        real(self, *a, **kw)
        raise Crash()

    monkeypatch.setattr(Writer, "execute", die_after)
    with pytest.raises(Crash):
        agent.handle(cid, "yes")
    assert mocks["C1"].count("REATTEMPT_SCHEDULED") == 1  # it did land
    monkeypatch.setattr(Writer, "execute", real)  # "restart": a fresh process, same database
    agent.handle(cid, "yes")
    agent.handle(cid, "yes")
    assert mocks["C1"].count("REATTEMPT_SCHEDULED") == 1  # never booked twice


def test_crash_before_the_write_then_restart_books_once(tmpdb, monkeypatch):
    mocks = _rig(monkeypatch, ["C2"])
    cid, _ = agent.start(_ndr("C2"), "k-C2")
    agent.handle(cid, "tomorrow morning")
    real = Writer.execute
    monkeypatch.setattr(Writer, "execute", lambda self, *a, **kw: (_ for _ in ()).throw(Crash()))
    with pytest.raises(Crash):
        agent.handle(cid, "yes")
    assert mocks["C2"].count("REATTEMPT_SCHEDULED") == 0
    monkeypatch.setattr(Writer, "execute", real)
    out = agent.handle(cid, "yes")
    assert out and mocks["C2"].count("REATTEMPT_SCHEDULED") == 1


def test_conversation_state_survives_a_restart(tmpdb, monkeypatch):
    mocks = _rig(monkeypatch, ["C3"])
    cid, _ = agent.start(_ndr("C3"), "k-C3")
    agent.handle(cid, "tomorrow evening")
    before = db.get_conv(cid)
    db.reset_init_cache() if hasattr(db, "reset_init_cache") else None  # a new process would reopen the file
    after = db.get_conv(cid)
    assert after["state"] == before["state"] == "confirming" and after["collected"] == before["collected"]
    agent.handle(cid, "yes")
    assert mocks["C3"].ship["next_attempt"]["slot"] == "evening"


def test_double_tap_yes_at_the_same_moment_books_once(tmpdb, monkeypatch):
    mocks = _rig(monkeypatch, ["C4"])
    cid, _ = agent.start(_ndr("C4"), "k-C4")
    agent.handle(cid, "tomorrow morning")
    gate = threading.Barrier(2)

    def tap():
        gate.wait()
        agent.handle(cid, "yes")

    ts = [threading.Thread(target=tap) for _ in range(2)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert mocks["C4"].count("REATTEMPT_SCHEDULED") == 1


def test_25_customers_at_once_all_correct_and_fast(tmpdb, monkeypatch):
    awbs = [f"L{i:02d}" for i in range(25)]
    mocks = _rig(monkeypatch, awbs)
    lat: list[float] = []

    def customer(i: int):
        a = awbs[i]
        cid, _ = agent.start(_ndr(a, n=i), f"k-{a}")
        for t in ("tomorrow morning", "yes"):
            s = time.perf_counter()
            agent.handle(cid, t)
            lat.append(time.perf_counter() - s)
        return a

    with ThreadPoolExecutor(25) as ex:
        done = list(ex.map(customer, range(25)))
    assert len(done) == 25
    assert all(mocks[a].count("REATTEMPT_SCHEDULED") == 1 for a in awbs)
    assert all(mocks[a].ship["next_attempt"]["slot"] == "morning" for a in awbs)
    p95 = sorted(lat)[int(len(lat) * 0.95) - 1]
    print(f"25 concurrent conversations: median {statistics.median(lat)*1000:.0f} ms, p95 {p95*1000:.0f} ms per reply (mock TMS, no network)")
    assert p95 < 2.0
