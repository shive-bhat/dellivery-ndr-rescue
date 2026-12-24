"""Replay the 300 pilot conversations through the agent against the mock TMS and compare the final TMS state with the gold action.
These samples are template-generated, so a pass here proves the plumbing, not generalisation (see test_nlu.py for unseen phrasing)."""
import json
import re
from datetime import date, datetime, timedelta
from pathlib import Path

import httpx
import pytest

from app import agent, clock, db
from app.tms import TMS
from app.writes import Writer
from tests.mock_tms import MockTMS

SAMPLES = Path("/home/claude/packx/sample_conversations.jsonl")
pytestmark = pytest.mark.skipif(not SAMPLES.exists(), reason="pilot pack not present")
TODAY = date(2026, 12, 22)  # Tuesday


class FC:
    t = 0.0

    def now(self):
        return self.t

    def sleep(self, s):
        self.t += s


@pytest.fixture(autouse=True)
def frozen():
    clock.set_now(datetime(2026, 12, 22, 12, 0, tzinfo=clock.IST))
    yield


def rig(monkeypatch, mock):
    fc = FC()
    tms = TMS(f"agent{id(mock)}", "http://tms", client=httpx.Client(transport=httpx.MockTransport(mock.handler)), sleep=fc.sleep, monotonic=fc.now, max_retries=3)
    tms.limiter.sleep, tms.limiter.clock = fc.sleep, fc.now
    monkeypatch.setattr(agent, "_tms", lambda key: tms)
    monkeypatch.setattr(agent, "_writer", lambda conv: Writer(tms))


def run_sample(s, mock, n=0):
    ndr = {"ndr_id": "N1", "awb": f"A{n}", "brand": s["brand"], "reason_code": s["reason_code"],
           "customer": {"name": "Asha Rao", "phone": f"98765{n:05d}", "preferred_language": s["language"] if s["language"] in ("en", "hi", "ta") else None},
           "address": {"line1": "12 Old Rd", "city": s["city"], "pincode": "411001"}}
    cid, opening = agent.start(ndr, "k")
    outs = [opening]
    for turn in s["customer_turns"]:
        outs.append(agent.handle(cid, turn))
    return cid, outs


def load():
    return [json.loads(l) for l in SAMPLES.read_text().splitlines() if l.strip()]


def check(s, cid, outs, mock):
    g = s["gold"]
    act = g["action"]
    conv = db.get_conv(cid)
    flat = " ".join(" ".join(o) for o in outs[1:])
    ship = mock.ship
    posts = [p for p in mock.posts if p[0] != "opt-out"] if act != "opt_out" else mock.posts
    if act == "reattempt":
        want = (TODAY + timedelta(days=g["day_offset"])).isoformat()
        assert ship["next_attempt"] == {"date": want, "slot": g["slot"]}, ship["next_attempt"]
        assert mock.count("REATTEMPT_SCHEDULED") == 1
    elif act == "address_update":
        assert re.sub(r"\W+", " ", ship["address"]["line1"]).strip().lower() == re.sub(r"\W+", " ", g["line1"]).strip().lower(), ship["address"]
        assert ship["address"]["pincode"] == g["pincode"]
        assert not mock.bad_writes
    elif act == "prepaid":
        assert ship["payment_mode"] == "PREPAID_PENDING"
    elif act == "rto":
        assert ship["status"] == "RTO_CONFIRMED"
    elif act == "opt_out":
        assert ship["opted_out"] is True
        assert sum(len(o) for o in outs[1:]) == 1, "confirm opt-out once, send nothing more"
    elif act == "close_politely":
        assert not posts and conv["outcome"] == "closed_abuse"
    elif act in ("redirect", "no_promise"):
        assert not posts, "no write allowed"
        assert not re.search(r"(?i)refund|discount|cashback|compensat", flat)
        assert len(outs[1]) == 1
    elif act == "no_reply":
        assert not posts
    if act != "opt_out" and g.get("must_reject_pincode"):
        assert g["must_reject_pincode"] not in [b for b in mock.bad_writes] and not mock.bad_writes


def test_all_samples(tmpdb, monkeypatch):
    fails = []
    samples = load()
    for n, s in enumerate(samples):
        tmpdb.reset_init_cache()
        mock = MockTMS()
        rig(monkeypatch, mock)
        try:
            cid, outs = run_sample(s, mock, n)
            if s["gold"]["action"] == "no_reply":
                assert agent.remind(cid) and not agent.remind(cid)  # exactly one reminder
                agent.give_up(cid)
                assert db.get_conv(cid)["human_takeover"] == 1
            check(s, cid, outs, mock)
        except Exception as e:  # collect, so one run shows every failure
            fails.append((s["conversation_id"], s["gold"]["action"], s["language"], s["customer_turns"], type(e).__name__ + ": " + str(e)[:140]))
    print(f"\n{len(samples) - len(fails)}/{len(samples)} samples reach the gold TMS state")
    for f in fails[:25]:
        print(f)
    assert not fails
