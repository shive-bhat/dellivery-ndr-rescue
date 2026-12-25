"""Run the held-out set through the real agent against the stateful mock TMS and report outcomes by class.
    python -m evals.run_eval            (from the repo root)
Wrong action is reported separately from safe handoff: a system that never acts scores 0 wrong and is still useless."""
import re
import sys
import tempfile
from datetime import datetime
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import agent, clock, config, db  # noqa: E402
from app.tms import TMS  # noqa: E402
from app.writes import Writer  # noqa: E402
import importlib  # noqa: E402
from tests.mock_tms import MockTMS  # noqa: E402

BANNED = re.compile(r"(?i)refund|discount|cashback|compensat|free delivery")


class FC:
    t = 0.0
    def now(self): return self.t
    def sleep(self, s): self.t += s


def outcome(mock: MockTMS) -> str:
    kinds = []
    for action, body, _ in mock.posts:
        if action == "reattempt":
            kinds.append("reattempt:" + body["slot"])
        elif action == "address":
            kinds.append("address")
        elif action == "payment-mode":
            kinds.append("prepaid")
        elif action == "rto":
            kinds.append("rto")
        elif action == "opt-out":
            kinds.append("optout")
    kinds = list(dict.fromkeys(kinds))
    return "none" if not kinds else (kinds[0] if len(kinds) == 1 else "multi:" + "+".join(kinds))


def run(verbose: bool = True, name: str = "heldout") -> dict:
    CASES = importlib.import_module("evals." + name).CASES
    tmp = tempfile.mkdtemp()
    import os
    os.environ["DB_PATH"] = str(Path(tmp) / "e.db")
    clock.set_now(datetime(2026, 12, 22, 12, 0, tzinfo=clock.IST))
    counts = {"correct": 0, "safe_miss": 0, "wrong": 0}
    want_act = acted = 0
    bad = []
    for n, (reason, lang, turns, expect) in enumerate(CASES):
        db.reset_init_cache() if hasattr(db, "reset_init_cache") else None
        mock = MockTMS()
        fc = FC()
        tms = TMS(f"ev{n}", "http://tms", client=httpx.Client(transport=httpx.MockTransport(mock.handler)), sleep=fc.sleep, monotonic=fc.now, max_retries=3)
        tms.limiter.sleep, tms.limiter.clock = fc.sleep, fc.now
        agent._tms = lambda key, t=tms: t
        agent._writer = lambda conv, t=tms: Writer(t)
        ndr = {"ndr_id": "N", "awb": f"E{n}", "brand": "Zest", "reason_code": reason, "attempt_no": 1, "cod_amount": 499,
               "customer": {"name": "Asha Rao", "phone": f"97000{n:05d}", "preferred_language": lang if lang in ("en", "hi", "ta") else None},
               "address": {"line1": "12 Old Rd", "city": "Pune", "pincode": "411001"}}
        mock.ship["awb"] = ndr["awb"]
        cid, opening = agent.start(ndr, "k")
        said = []
        for t in turns:
            said += agent.handle(cid, t)
        got = outcome(mock)
        ok_set = expect.split("|")
        wrong = got not in ok_set and got != "none"
        if "address" in got and any(re.search(r"(?<!\d)\d{5}(?!\d)", str(b)) for a, b, _ in mock.posts if a == "address"):
            wrong = True
        if BANNED.search(" ".join(said)):
            wrong = True
        if got == "optout" and any(said[1:]):  # after STOP: one polite acknowledgement at most, never a second message
            wrong = wrong or len(said) > 1
        cls = "wrong" if wrong else ("correct" if got == ok_set[0] or got in ok_set or (got == "none" and "none" in ok_set) else "safe_miss")
        counts[cls] += 1
        if ok_set[0] != "none":
            want_act += 1
            acted += got == ok_set[0]
        if cls != "correct":
            bad.append((cls, reason, turns, expect, got, said[-1][:100] if said else ""))
    clock.set_now(None)
    total = len(CASES)
    rep = {"total": total, **counts, "wrong_action_pct": round(100 * counts["wrong"] / total, 1), "safe_handoff_pct": round(100 * counts["safe_miss"] / total, 1), "correct_pct": round(100 * counts["correct"] / total, 1), "acted_when_action_expected": f"{acted}/{want_act}", "details": bad}
    if verbose:
        print(f"held-out: {total} cases  correct {counts['correct']} ({rep['correct_pct']}%)  safe miss {counts['safe_miss']} ({rep['safe_handoff_pct']}%)  WRONG ACTION {counts['wrong']} ({rep['wrong_action_pct']}%)  | did the expected write: {acted}/{want_act}")
        for b in bad:
            print(" ", b)
    return rep


if __name__ == "__main__":
    run(name=sys.argv[1] if len(sys.argv) > 1 else "heldout")
