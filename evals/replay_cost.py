"""G1: replay the pilot pack's 300 sample conversations and report rescues and rupee cost per rescue.
    python -m evals.replay_cost /path/to/sample_conversations.jsonl
Cost = messages we sent x an assumed per-message price + model cost (zero here: rules-only, no model calls).
The per-message price is an ASSUMPTION; both a conservative and a typical figure are shown."""
import json
import sys
import tempfile
from datetime import datetime, date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import os  # noqa: E402

os.environ["DB_PATH"] = str(Path(tempfile.mkdtemp()) / "c.db")
import httpx  # noqa: E402

from app import agent, clock, db  # noqa: E402
from app.tms import TMS  # noqa: E402
from app.writes import Writer  # noqa: E402
from tests.mock_tms import MockTMS  # noqa: E402

RESCUED = ("rescued_reattempt", "rescued_address", "rescued_prepaid")


class FC:
    t = 0.0
    def now(self): return self.t
    def sleep(self, s): self.t += s


def main(path: str) -> None:
    clock.set_now(datetime(2026, 12, 22, 12, 0, tzinfo=clock.IST))
    samples = [json.loads(l) for l in Path(path).read_text().splitlines() if l.strip()]
    rescued = sent = 0
    by_reason: dict[str, list[int]] = {}
    for n, s in enumerate(samples):
        mock, fc = MockTMS(), FC()
        tms = TMS(f"c{n}", "http://tms", client=httpx.Client(transport=httpx.MockTransport(mock.handler)), sleep=fc.sleep, monotonic=fc.now, max_retries=3)
        tms.limiter.sleep, tms.limiter.clock = fc.sleep, fc.now
        agent._tms, agent._writer = (lambda key, t=tms: t), (lambda conv, t=tms: Writer(t))
        mock.ship["awb"] = f"A{n}"
        ndr = {"ndr_id": "N", "awb": f"A{n}", "brand": s["brand"], "reason_code": s["reason_code"], "attempt_no": 1, "cod_amount": 499,
               "customer": {"name": "Asha Rao", "phone": f"96000{n:05d}", "preferred_language": s["language"] if s["language"] in ("en", "hi", "ta") else None},
               "address": {"line1": "12 Old Rd", "city": s["city"], "pincode": "411001"}}
        cid, opening = agent.start(ndr, "k")
        msgs = len(opening)
        for t in s["customer_turns"]:
            msgs += len(agent.handle(cid, t))
        conv = db.get_conv(cid)
        ok = conv["outcome"] in RESCUED
        rescued += ok
        sent += msgs
        r = by_reason.setdefault(s["reason_code"], [0, 0])
        r[0] += 1
        r[1] += ok
    print(f"{len(samples)} conversations, {sent} messages sent, {rescued} rescued ({100*rescued/len(samples):.1f}% of contacted)")
    for price in (0.145, 0.80):
        print(f"  at Rs {price}/message: Rs {price*sent/rescued:.2f} per rescued shipment (target < Rs 10); model cost Rs 0 (rules-only)")
    for k, (tot, ok) in sorted(by_reason.items()):
        print(f"  {k:28} {ok}/{tot} rescued")
    clock.set_now(None)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "/home/claude/packx/sample_conversations.jsonl")
