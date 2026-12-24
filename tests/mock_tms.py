"""A stateful in-memory TMS for tests, with fault injection.

Faults are consumed one per POST, in order: "before" (500 without applying), "after" (applies, then 500:
the lost-response case), "429", "drop" (transport error without applying), or None (normal).
"""
import json
import re

import httpx


class MockTMS:
    def __init__(self, ignore_idem: bool = False, unreadable: bool = False, silent_noop: bool = False):
        self.ignore_idem, self.unreadable, self.silent_noop = ignore_idem, unreadable, silent_noop
        self.faults: list = []
        self.bad_writes: list = []
        self.posts: list[tuple[str, dict, str | None]] = []
        self._idem: dict[str, tuple[int, dict]] = {}
        self.ship = {
            "awb": "A1", "status": "NDR_OPEN", "payment_mode": "COD", "opted_out": False,
            "next_attempt": None, "address": {"line1": "12 Old Rd", "landmark": "", "city": "Pune", "pincode": "411001"},
            "timeline": [{"type": "NDR_RAISED"}],
        }

    def count(self, kind: str) -> int:
        return sum(1 for e in self.ship["timeline"] if e["type"] == kind)

    # --- applying a write
    def _apply(self, action: str, body: dict):
        if self.silent_noop:
            return
        s = self.ship
        if action == "reattempt":
            s["next_attempt"] = {"date": body["date"], "slot": body["slot"]}
            s["status"] = "REATTEMPT_SCHEDULED"
            s["timeline"].append({"type": "REATTEMPT_SCHEDULED", "date": body["date"], "slot": body["slot"]})
        elif action == "address":
            s["address"] = {k: body[k] for k in ("line1", "landmark", "city", "pincode")}
            s["timeline"].append({"type": "ADDRESS_UPDATED", "pincode": body["pincode"]})
        elif action == "payment-mode":
            s["payment_mode"] = "PREPAID_PENDING"
            s["timeline"].append({"type": "PAYMENT_MODE_CHANGED"})
        elif action == "rto":
            s["status"] = "RTO_CONFIRMED"
            s["timeline"].append({"type": "RTO_CONFIRMED"})
        elif action == "opt-out":
            s["opted_out"] = True
            s["timeline"].append({"type": "OPTED_OUT"})

    def handler(self, req: httpx.Request) -> httpx.Response:
        path = req.url.path
        if req.method == "GET":
            m = re.fullmatch(r"/v1/pincodes/(\w+)", path)
            if m:
                pin = m.group(1)
                ok = bool(re.fullmatch(r"[1-9]\d{5}", pin))
                return httpx.Response(200, json={"pincode": pin, "valid": ok, "serviceable": ok and not pin.startswith("9")})
            if re.fullmatch(r"/v1/shipments/\w+", path):
                if self.unreadable:
                    return httpx.Response(500)
                return httpx.Response(200, json=json.loads(json.dumps(self.ship)))
            return httpx.Response(404)
        m = re.fullmatch(r"/v1/shipments/\w+/([\w-]+)", path)
        action = m.group(1)
        body = json.loads(req.content or b"{}")
        key = req.headers.get("Idempotency-Key")
        self.posts.append((action, body, key))
        fault = self.faults.pop(0) if self.faults else None
        if fault == "429":
            return httpx.Response(429, headers={"Retry-After": "1"})
        if fault == "before":
            return httpx.Response(500)
        if fault == "drop":
            raise httpx.ConnectTimeout("dropped")
        if key and not self.ignore_idem and key in self._idem:
            code, resp = self._idem[key]
            return httpx.Response(code, json=resp)
        if action == "address":
            pin = str(body.get("pincode", ""))
            if not re.fullmatch(r"[1-9]\d{5}", pin):
                self.bad_writes.append(pin)
                return httpx.Response(422, json={"error": {"code": "BAD_PINCODE", "message": "pincode must be 6 digits"}})
        if action == "rto" and "reason" not in body:
            return httpx.Response(422, json={"error": {"code": "invalid", "message": "reason required"}})
        self._apply(action, body)
        resp = {"ok": True}
        if key:
            self._idem[key] = (200, resp)
        if fault == "after":
            return httpx.Response(500)
        return httpx.Response(200, json=resp)
