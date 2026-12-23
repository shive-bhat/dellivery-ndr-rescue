"""The only path by which outcomes reach the TMS.

Guarantees, in order of importance:
  1. Never double-book. A re-attempt is sent at most once per logical write, even when the TMS loses the
     response to a write that succeeded, and even if the TMS ignores the Idempotency-Key.
  2. Per-shipment ordering. Every write gets a sequence number; a write that was overtaken by a newer
     successful write of the same kind is dropped instead of overwriting it.
  3. Terminal states stick. After an RTO or opt-out succeeded, nothing else is written for that shipment.
  4. Everything is auditable. Each attempt leaves a receipt: key, sequence, status, and a read-back
     (state before, state after, new timeline events).

How an ambiguous failure is resolved: read the shipment before the write and after the failure. The write
"landed" only if the target state is present now AND was not present before. If it was already present
before, nothing is sent at all. We compare state, not a substring of the timeline.

Single-process assumption: per-shipment locks are in memory. Run one worker, or move the lock into the DB.
"""
import threading
from collections import Counter
from dataclasses import dataclass, field

from . import clock, db
from .tms import TMS, TMSError, TMSUnavailable, idem_key

ACTION_PATH = {
    "reattempt": "/v1/shipments/{awb}/reattempt",
    "address": "/v1/shipments/{awb}/address",
    "payment-mode": "/v1/shipments/{awb}/payment-mode",
    "rto": "/v1/shipments/{awb}/rto",
    "opt-out": "/v1/shipments/{awb}/opt-out",
}
# Fields that define the identity of a logical write (the free-text note does not).
KEY_FIELDS = {
    "reattempt": ("date", "slot"),
    "address": ("line1", "landmark", "city", "pincode"),
    "payment-mode": ("mode",),
    "rto": ("reason",),
    "opt-out": (),
}

MAX_ATTEMPTS = 4

_locks: dict[str, threading.Lock] = {}
_locks_guard = threading.Lock()


def awb_lock(awb: str) -> threading.Lock:
    with _locks_guard:
        return _locks.setdefault(awb, threading.Lock())


# ---------------------------------------------------------------- reading the shipment
def _first(d: dict, *keys, default=None):
    for k in keys:
        if isinstance(d, dict) and d.get(k) not in (None, ""):
            return d[k]
    return default


def view(ship: dict) -> dict:
    """Normalise a TMS shipment into the few facts we check. The ONLY place that knows field names."""
    na = _first(ship, "next_attempt", "reattempt", "scheduled_attempt", default={}) or {}
    addr = _first(ship, "address", "delivery_address", default={}) or {}
    events = _first(ship, "timeline", "events", "history", default=[]) or []
    return {
        "next_date": str(_first(na, "date", default="")) if isinstance(na, dict) else "",
        "next_slot": str(_first(na, "slot", default="")).lower() if isinstance(na, dict) else "",
        "line1": str(_first(addr, "line1", default="")),
        "pincode": str(_first(addr, "pincode", default="")),
        "payment_mode": str(_first(ship, "payment_mode", default="")),
        "status": str(_first(ship, "status", default="")),
        "opted_out": bool(_first(ship, "opted_out", "opt_out", default=False)),
        "events": [_event_key(e) for e in events],
    }


def _event_key(e) -> str:
    import json

    return json.dumps(e, sort_keys=True, ensure_ascii=False, default=str)


def _norm(s) -> str:
    return " ".join(str(s or "").lower().split())


# Does the shipment already reflect this write?
EFFECT = {
    "reattempt": lambda v, p: v["next_date"] == p["date"] and v["next_slot"] == _norm(p["slot"]),
    "address": lambda v, p: v["pincode"] == str(p["pincode"]) and _norm(v["line1"]) == _norm(p["line1"]),
    "payment-mode": lambda v, p: v["payment_mode"].upper().startswith("PREPAID"),
    "rto": lambda v, p: "RTO" in v["status"].upper(),
    "opt-out": lambda v, p: v["opted_out"],
}


@dataclass
class WriteResult:
    status: str
    receipt_id: int
    seq: int
    response: dict = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return self.status in db.OK_STATUSES

    @property
    def confirmed(self) -> bool:
        """True if a read-back proved the TMS now reflects the write."""
        return self.status in ("landed", "ok", "already_in_state", "deduped")


class Writer:
    def __init__(self, tms: TMS, verify: bool = True):
        self.tms = tms
        self.verify = verify

    # convenience wrappers ------------------------------------------------------------
    def reattempt(self, awb, date, slot, note="", conv_id=None):
        return self.execute(awb, "reattempt", {"date": date, "slot": slot, "note": note}, conv_id)

    def address(self, awb, line1, landmark, city, pincode, conv_id=None):
        return self.execute(awb, "address", {"line1": line1, "landmark": landmark, "city": city, "pincode": pincode}, conv_id)

    def prepaid(self, awb, conv_id=None):
        return self.execute(awb, "payment-mode", {"mode": "prepaid"}, conv_id)

    def rto(self, awb, reason, conv_id=None):
        return self.execute(awb, "rto", {"reason": reason}, conv_id)

    def opt_out(self, awb, conv_id=None):
        return self.execute(awb, "opt-out", {}, conv_id)

    # core ----------------------------------------------------------------------------
    def _read(self, awb: str) -> dict | None:
        try:
            return view(self.tms.get_shipment(awb))
        except Exception:  # an unreadable shipment must never block or fake a write
            return None

    def execute(self, awb: str, action: str, payload: dict, conv_id: str | None = None) -> WriteResult:
        path = ACTION_PATH[action].format(awb=awb)
        if action == "reattempt":
            from datetime import date as _d

            why = clock.check_date(_d.fromisoformat(payload["date"]))
            if why:
                raise ValueError(f"re-attempt date {payload['date']} not bookable: {why}")
            if payload["slot"] not in ("morning", "afternoon", "evening"):
                raise ValueError(f"bad slot {payload['slot']!r}")
        key_payload = {k: payload.get(k) for k in KEY_FIELDS[action]}

        seq = db.next_seq(awb)  # taken BEFORE waiting for the lock: this is what makes ordering meaningful
        with awb_lock(awb):
            # Same logical write retried => same key. A deliberate later rewrite gets a new generation.
            gen = db.ok_count(awb, action)
            key = idem_key(awb, action, {**key_payload, "_gen": gen})
            rid = db.add_receipt(awb, conv_id, action, seq, key, payload)
            try:
                res = self._run(awb, action, path, payload, key_payload, key, seq, rid)
            except TMSError as e:
                db.update_receipt(rid, status="rejected", error=str(e))
                db.add_timeline(awb, f"write_rejected_{action}", {"seq": seq, "error": str(e)[:200]}, conv_id)
                raise
            except TMSUnavailable as e:
                db.update_receipt(rid, status="failed", error=str(e)[:300])
                db.add_timeline(awb, f"write_failed_{action}", {"seq": seq}, conv_id)
                raise
            db.add_timeline(awb, f"write_{action}", {"seq": seq, "status": res.status}, conv_id)
            return res

    def _run(self, awb, action, path, payload, kp, key, seq, rid) -> WriteResult:
        def done(status, response=None, before=None, after=None, attempts=0):
            diff = []
            if before is not None and after is not None:
                diff = list((Counter(after["events"]) - Counter(before["events"])).elements())
            db.update_receipt(
                rid, status=status, attempts=attempts,
                readback={
                    "before": _slim(before), "after": _slim(after), "new_events": diff,
                },
            )
            return WriteResult(status, rid, seq, response or {})

        if db.newer_ok_exists(awb, action, seq):
            return done("superseded")  # a newer write of this kind already succeeded; never overwrite it
        t = db.terminal_done(awb)
        if t and t != action:
            return done("blocked")  # RTO / opt-out is final

        before = self._read(awb)
        effect = EFFECT[action]
        if before is not None and effect(before, kp):
            return done("already_in_state", before=before, after=before)
        if before is None and db.last_ok_payload(awb, action) == payload:
            return done("deduped")  # can't read the shipment; trust our own record of the same write

        def landed(after):
            return after is not None and effect(after, kp) and (before is None or not effect(before, kp))

        # No blind retries inside the transport: after ANY failed attempt we read the shipment back and only
        # resend if the write demonstrably did not land. The same key is reused (the TMS dedupes on it, but
        # we do not rely on that).
        attempts = 0
        while True:
            attempts += 1
            try:
                resp = self.tms.send(path, payload, key, max_retries=0)
                break
            except TMSUnavailable:
                after = self._read(awb)
                if landed(after):  # it succeeded, only the response was lost
                    return done("landed" if before is not None else "landed_unverified", before=before, after=after, attempts=attempts)
                if attempts >= MAX_ATTEMPTS:
                    raise
                self.tms.sleep(self.tms._backoff(attempts - 1))

        after = self._read(awb) if self.verify else None
        if after is not None and not effect(after, kp):
            # 2xx but the shipment doesn't show it. Do NOT resend (that could double-book); flag for a human.
            return done("unconfirmed", resp if isinstance(resp, dict) else {"result": resp}, before, after, attempts)
        return done("ok", resp if isinstance(resp, dict) else {"result": resp}, before, after, attempts)


def _slim(v):
    if v is None:
        return None
    return {k: val for k, val in v.items() if k != "events"} | {"event_count": len(v["events"])}
