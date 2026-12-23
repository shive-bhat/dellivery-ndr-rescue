import threading
from datetime import date, datetime

import httpx
import pytest

from app import clock, db
from app.tms import TMS, TMSError, TMSUnavailable
from app.writes import Writer
from tests.mock_tms import MockTMS


@pytest.fixture(autouse=True)
def _today():
    clock.set_now(datetime(2026, 12, 22, 12, 0, tzinfo=clock.IST))  # Tuesday
    yield


class FakeClock:
    t = 0.0

    def now(self):
        return self.t

    def sleep(self, s):
        self.t += s


def setup(mock: MockTMS, **kw):
    fc = FakeClock()
    tms = TMS(f"k{id(mock)}", "http://tms", client=httpx.Client(transport=httpx.MockTransport(mock.handler)),
              sleep=fc.sleep, monotonic=fc.now, max_retries=3, **kw)
    tms.limiter.sleep, tms.limiter.clock = fc.sleep, fc.now
    return Writer(tms)


TOMORROW, SLOT = "2026-12-23", "evening"


def test_happy_path_books_once_and_leaves_a_receipt(tmpdb):
    m = MockTMS()
    w = setup(m)
    r = w.reattempt("A1", TOMORROW, SLOT, conv_id="c1")
    assert r.status == "ok" and r.ok and r.confirmed
    assert m.count("REATTEMPT_SCHEDULED") == 1 and len(m.posts) == 1
    rc = db.get_receipts("A1")[0]
    assert rc["action"] == "reattempt" and rc["seq"] == 1 and rc["status"] == "ok" and rc["idem_key"]
    assert rc["readback"]["after"]["next_date"] == TOMORROW
    assert len(rc["readback"]["new_events"]) == 1


def test_idempotency_key_is_sent_and_stable_across_retries(tmpdb):
    m = MockTMS()
    m.faults = ["before", "before"]
    setup(m).reattempt("A1", TOMORROW, SLOT)
    keys = {k for _, _, k in m.posts}
    assert len(m.posts) == 3 and len(keys) == 1 and None not in keys


def test_lost_response_does_not_double_book(tmpdb):
    m = MockTMS()
    m.faults = ["after"]  # applied, then the response is lost
    r = setup(m).reattempt("A1", TOMORROW, SLOT)
    assert r.status == "landed" and r.ok
    assert m.count("REATTEMPT_SCHEDULED") == 1 and len(m.posts) == 1


def test_lost_response_when_tms_ignores_idempotency_key(tmpdb):
    """Worst case: the TMS does not dedupe at all. Our read-back must stop the resend."""
    m = MockTMS(ignore_idem=True)
    m.faults = ["after"]
    r = setup(m).reattempt("A1", TOMORROW, SLOT)
    assert r.status == "landed"
    assert m.count("REATTEMPT_SCHEDULED") == 1 and len(m.posts) == 1


def test_failure_before_apply_is_retried_and_lands_once(tmpdb):
    m = MockTMS()
    m.faults = ["before", "drop"]
    r = setup(m).reattempt("A1", TOMORROW, SLOT)
    assert r.ok and m.count("REATTEMPT_SCHEDULED") == 1


def test_rate_limit_responses_do_not_cause_failure(tmpdb):
    m = MockTMS()
    m.faults = ["429", "429", "429", "429", "429"]
    assert setup(m).reattempt("A1", TOMORROW, SLOT).ok


def test_already_in_state_sends_nothing(tmpdb):
    m = MockTMS()
    w = setup(m)
    w.reattempt("A1", TOMORROW, SLOT)
    m.posts.clear()
    r = w.reattempt("A1", TOMORROW, SLOT)  # duplicate customer "yes"
    assert r.status == "already_in_state" and m.posts == [] and m.count("REATTEMPT_SCHEDULED") == 1


def test_changing_mind_rewrites_with_a_fresh_key(tmpdb):
    m = MockTMS()
    w = setup(m)
    w.reattempt("A1", TOMORROW, "evening")
    w.reattempt("A1", "2026-12-24", "morning")
    r = w.reattempt("A1", TOMORROW, "evening")  # back to the first choice: state differs, must send again
    assert r.status == "ok" and m.ship["next_attempt"]["date"] == TOMORROW
    assert len({k for _, _, k in m.posts}) == 3


def test_unreadable_shipment_does_not_block_or_double_send(tmpdb):
    m = MockTMS(unreadable=True)
    w = setup(m)
    assert w.reattempt("A1", TOMORROW, SLOT).status in ("ok",)
    m.posts.clear()
    assert w.reattempt("A1", TOMORROW, SLOT).status == "deduped"
    assert m.posts == []


def test_unreadable_and_lost_response_resends_with_same_key_and_tms_dedupes(tmpdb):
    m = MockTMS(unreadable=True)
    m.faults = ["after"]
    r = setup(m).reattempt("A1", TOMORROW, SLOT)
    assert r.ok and m.count("REATTEMPT_SCHEDULED") == 1
    assert len(m.posts) == 2 and len({k for _, _, k in m.posts}) == 1


def test_persistent_outage_fails_loudly_and_books_nothing(tmpdb):
    m = MockTMS()
    m.faults = ["before"] * 20
    with pytest.raises(TMSUnavailable):
        setup(m).reattempt("A1", TOMORROW, SLOT)
    assert db.get_receipts("A1")[0]["status"] == "failed"
    assert m.count("REATTEMPT_SCHEDULED") == 0 and len(m.posts) == 4  # bounded attempts


def test_recovers_on_a_later_call_after_an_outage(tmpdb):
    m = MockTMS()
    m.faults = ["before"] * 4
    w = setup(m)
    with pytest.raises(TMSUnavailable):
        w.reattempt("A1", TOMORROW, SLOT)
    assert w.reattempt("A1", TOMORROW, SLOT).status == "ok"
    assert m.count("REATTEMPT_SCHEDULED") == 1


def test_2xx_without_effect_is_flagged_not_resent(tmpdb):
    m = MockTMS(silent_noop=True)
    r = setup(m).reattempt("A1", TOMORROW, SLOT)
    assert r.status == "unconfirmed" and r.ok and not r.confirmed and len(m.posts) == 1


def test_4xx_is_rejected_and_recorded(tmpdb):
    m = MockTMS()
    with pytest.raises(TMSError):
        setup(m).execute("A1", "rto", {}, None)
    assert db.get_receipts("A1")[0]["status"] == "rejected"


def test_bad_dates_never_reach_the_tms(tmpdb):
    m = MockTMS()
    w = setup(m)
    for d in ("2026-12-21", "2026-12-26", "2026-12-27"):  # past, +4 days, Sunday
        with pytest.raises(ValueError):
            w.reattempt("A1", d, SLOT)
    with pytest.raises(ValueError):
        w.reattempt("A1", TOMORROW, "night")
    assert m.posts == []


def test_overtaken_write_is_superseded_not_applied(tmpdb):
    m = MockTMS()
    w = setup(m)
    stale_seq = db.next_seq("A1")  # an older request that gets delayed...
    w.reattempt("A1", "2026-12-24", "morning")  # ...while a newer one completes
    # now run the stale request through the same path with its old sequence number
    key = "k"
    rid = db.add_receipt("A1", None, "reattempt", stale_seq, key, {"date": TOMORROW, "slot": SLOT})
    res = w._run("A1", "reattempt", "/v1/shipments/A1/reattempt", {"date": TOMORROW, "slot": SLOT},
                 {"date": TOMORROW, "slot": SLOT}, key, stale_seq, rid)
    assert res.status == "superseded" and not res.ok
    assert m.ship["next_attempt"]["date"] == "2026-12-24"


def test_sequence_numbers_increase_per_shipment(tmpdb):
    assert [db.next_seq("X"), db.next_seq("X"), db.next_seq("Y"), db.next_seq("X")] == [1, 2, 1, 3]


def test_rto_is_terminal(tmpdb):
    m = MockTMS()
    w = setup(m)
    assert w.rto("A1", "customer refused").ok
    r = w.reattempt("A1", TOMORROW, SLOT)
    assert r.status == "blocked" and not r.ok
    assert m.count("REATTEMPT_SCHEDULED") == 0


def test_opt_out_is_terminal_and_idempotent(tmpdb):
    m = MockTMS()
    w = setup(m)
    assert w.opt_out("A1").ok
    assert w.opt_out("A1").status == "already_in_state"
    assert w.prepaid("A1").status == "blocked"
    assert m.count("OPTED_OUT") == 1


def test_concurrent_identical_writes_book_once(tmpdb):
    m = MockTMS(ignore_idem=True)
    w = setup(m)
    out = []
    ts = [threading.Thread(target=lambda: out.append(w.reattempt("A1", TOMORROW, SLOT).status)) for _ in range(6)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert m.count("REATTEMPT_SCHEDULED") == 1
    assert sorted(out).count("ok") == 1 and set(out) <= {"ok", "already_in_state", "superseded"}


def test_address_and_prepaid_flow(tmpdb):
    m = MockTMS()
    w = setup(m)
    assert w.address("A1", "Flat 302, Shanti Apartments", "SBI ATM", "Pune", "411021").confirmed
    assert m.ship["address"]["pincode"] == "411021"
    assert w.prepaid("A1").confirmed and m.ship["payment_mode"] == "PREPAID_PENDING"


def test_timeline_records_every_write_outcome(tmpdb):
    m = MockTMS()
    w = setup(m)
    w.reattempt("A1", TOMORROW, SLOT, conv_id="c9")
    kinds = [t["kind"] for t in db.get_timeline("A1")]
    assert kinds == ["write_reattempt"]
