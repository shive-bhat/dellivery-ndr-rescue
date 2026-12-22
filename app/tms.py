"""Client for the Dellivery TMS API.

Reliability model (the sandbox is flaky by design):
  * Rate limiting   - client-side sliding window (default 26/min, under the 30/min cap) per API key,
                      shared by every thread; 429 + Retry-After is honoured as well.
  * Retries         - 5xx, 429 and transport errors are retried with exponential backoff + jitter.
  * Pagination      - iter_ndr() follows next_page until it is null, tolerant of page-size caps.
  * Idempotent writes
        1. deterministic Idempotency-Key = sha256(awb|action|canonical payload), sent on every attempt;
        2. a local ledger short-circuits a write we already completed (restart / duplicate message);
        3. if a write attempt ends *ambiguously* (timeout / 5xx - the "lost response" case) we read the
           shipment timeline and compare with a baseline taken before the write. If the effect is already
           there we treat the write as done instead of sending it again, so we never double-reschedule
           even when the server ignores the Idempotency-Key.
"""
import hashlib
import json
import logging
import random
import threading
import time
from collections import Counter, deque
from typing import Callable, Iterator

import httpx

from . import config

log = logging.getLogger("tms")


class TMSError(Exception):
    """Non-retryable 4xx from the TMS (bad request, validation, not found...)."""

    def __init__(self, status: int, body):
        super().__init__(f"TMS {status}: {str(body)[:200]}")
        self.status = status
        self.body = body


class TMSUnavailable(Exception):
    """Retries exhausted; the request may or may not have been applied."""


class RateLimiter:
    def __init__(self, per_minute: int = 26, clock=time.monotonic, sleep=time.sleep):
        self.per_minute, self.clock, self.sleep = per_minute, clock, sleep
        self._hits: deque[float] = deque()
        self._lock = threading.Lock()

    def acquire(self) -> None:
        while True:
            with self._lock:
                now = self.clock()
                while self._hits and now - self._hits[0] >= 60:
                    self._hits.popleft()
                if len(self._hits) < self.per_minute:
                    self._hits.append(now)
                    return
                wait = 60 - (now - self._hits[0]) + 0.05
            self.sleep(max(wait, 0.05))

    def penalise(self, seconds: float) -> None:
        """Server told us to back off: fill the window so every thread waits."""
        with self._lock:
            now = self.clock()
            self._hits.clear()
            for _ in range(self.per_minute):
                self._hits.append(now + seconds - 60)


_limiters: dict[str, RateLimiter] = {}
_limiters_lock = threading.Lock()


def limiter_for(key: str, per_minute: int) -> RateLimiter:
    with _limiters_lock:
        if key not in _limiters:
            _limiters[key] = RateLimiter(per_minute)
        return _limiters[key]


def idem_key(awb: str, action: str, payload: dict) -> str:
    canon = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(f"{awb}|{action}|{canon}".encode()).hexdigest()[:40]


class TMS:
    def __init__(
        self,
        api_key: str,
        base_url: str | None = None,
        client: httpx.Client | None = None,
        per_minute: int = 26,
        max_retries: int = 6,
        sleep: Callable[[float], None] = time.sleep,
        use_ledger: bool = True,
        deadline_s: float = 45.0,
        monotonic: Callable[[], float] = time.monotonic,
    ):
        self.api_key = api_key
        self.base_url = (base_url or config.tms_base_url()).rstrip("/")
        self.client = client or httpx.Client(timeout=httpx.Timeout(12.0, connect=6.0))
        self.limiter = limiter_for(f"{self.base_url}|{api_key}", per_minute)
        self.max_retries = max_retries
        self.sleep = sleep
        self.use_ledger = use_ledger
        self.deadline_s = deadline_s
        self.monotonic = monotonic

    # ------------------------------------------------------------------ transport
    def _headers(self, idem: str | None = None) -> dict:
        h = {"Authorization": f"Bearer {self.api_key}", "Accept": "application/json"}
        if idem:
            h["Idempotency-Key"] = idem
        return h

    def _backoff(self, attempt: int) -> float:
        return min(8.0, 0.4 * (2**attempt)) * (0.7 + 0.6 * random.random())

    def _request(self, method: str, path: str, *, params=None, body=None, idem: str | None = None,
                 max_retries: int | None = None, deadline: float | None = None):
        """One logical call. Failures (5xx, transport) use the retry budget; 429s do not,
        because being rate limited says nothing about whether the request is bad. Everything
        is bounded by an overall deadline so a flaky server cannot hold a chat turn forever."""
        retries = self.max_retries if max_retries is None else max_retries
        limit = self.monotonic() + (self.deadline_s if deadline is None else deadline)
        failures = 0
        last: Exception | None = None
        while True:
            if self.monotonic() >= limit:
                raise TMSUnavailable(f"{method} {path} deadline exceeded: {last!r}")
            self.limiter.acquire()
            try:
                r = self.client.request(method, self.base_url + path, params=params, json=body, headers=self._headers(idem))
            except httpx.TransportError:  # timeouts, resets
                last = TMSUnavailable("transport")
                log.warning("tms transport error on %s %s (failure %d)", method, path, failures + 1)
            else:
                if r.status_code == 429:
                    wait = _retry_after(r)
                    if wait is None:
                        wait = self._backoff(min(failures, 3))
                    self.limiter.penalise(wait)
                    last = TMSUnavailable("429")
                    self.sleep(wait)
                    continue  # does not consume the retry budget
                if r.status_code >= 500:
                    last = TMSUnavailable(str(r.status_code))
                elif r.status_code >= 400:
                    raise TMSError(r.status_code, _body(r))
                else:
                    return _body(r)
            failures += 1
            if failures > retries:
                raise TMSUnavailable(f"{method} {path} failed after {failures} attempts: {last!r}")
            self.sleep(self._backoff(failures - 1))

    # ------------------------------------------------------------------ reads
    def iter_ndr(self, status: str = "open", per_page: int = 50) -> Iterator[dict]:
        page: int | None = 1
        seen_pages = 0
        while page and seen_pages < 500:
            data = self._request("GET", "/v1/ndr", params={"status": status, "page": page, "per_page": per_page})
            items, nxt = _unwrap_list(data)
            for it in items:
                yield it
            seen_pages += 1
            page = nxt

    def get_ndr(self, awb: str) -> dict | None:
        data = self._request("GET", "/v1/ndr", params={"awb": awb})
        items, _ = _unwrap_list(data)
        for it in items:
            if str(it.get("awb")) == str(awb):
                return it
        return items[0] if items else None

    def get_shipment(self, awb: str) -> dict:
        return self._request("GET", f"/v1/shipments/{awb}")

    def pincode(self, pin: str) -> dict:
        return self._request("GET", f"/v1/pincodes/{pin}")

    # ------------------------------------------------------------------ writes
    def reattempt(self, awb: str, date: str, slot: str, note: str = "") -> dict:
        return self._write(awb, "reattempt", f"/v1/shipments/{awb}/reattempt", {"date": date, "slot": slot, "note": note}, marker=f"{date}")

    def update_address(self, awb: str, line1: str, landmark: str, city: str, pincode: str) -> dict:
        return self._write(
            awb, "address", f"/v1/shipments/{awb}/address", {"line1": line1, "landmark": landmark, "city": city, "pincode": pincode}, marker=str(pincode)
        )

    def switch_prepaid(self, awb: str) -> dict:
        return self._write(awb, "payment-mode", f"/v1/shipments/{awb}/payment-mode", {"mode": "prepaid"}, marker="prepaid")

    def confirm_rto(self, awb: str, reason: str) -> dict:
        return self._write(awb, "rto", f"/v1/shipments/{awb}/rto", {"reason": reason}, marker="rto")

    def opt_out(self, awb: str) -> dict:
        return self._write(awb, "opt-out", f"/v1/shipments/{awb}/opt-out", {}, marker="opt")

    def _fingerprint(self, awb: str) -> Counter:
        ship = self.get_shipment(awb)
        events = ship.get("timeline") or ship.get("events") or ship.get("history") or []
        return Counter(json.dumps(e, sort_keys=True, ensure_ascii=False) for e in events)

    def _write(self, awb: str, action: str, path: str, payload: dict, marker: str) -> dict:
        key = idem_key(awb, action, payload)
        if self.use_ledger:
            done = config_ledger_get(key)
            if done and done.get("status") == "ok":
                return {**(done.get("response") or {}), "_deduped": "ledger"}

        baseline: Counter | None
        try:
            baseline = self._fingerprint(awb)
        except Exception:  # a failed pre-read must not block the write
            baseline = None

        try:
            resp = self._request("POST", path, body=payload, idem=key, max_retries=2)
        except TMSError:
            raise
        except TMSUnavailable:
            # Ambiguous: did the write land and only the response get lost?
            if self._effect_present(awb, baseline, marker):
                resp = {"_deduped": "timeline"}
            else:
                # One more full retry round with the same Idempotency-Key.
                try:
                    resp = self._request("POST", path, body=payload, idem=key)
                except TMSUnavailable:
                    if self._effect_present(awb, baseline, marker):
                        resp = {"_deduped": "timeline"}
                    else:
                        if self.use_ledger:
                            config_ledger_put(key, awb, action, payload, "failed", None)
                        raise
        if self.use_ledger:
            config_ledger_put(key, awb, action, payload, "ok", resp if isinstance(resp, dict) else {"result": resp})
        return resp if isinstance(resp, dict) else {"result": resp}

    def _effect_present(self, awb: str, baseline: Counter | None, marker: str) -> bool:
        try:
            now = self._fingerprint(awb)
        except Exception:
            return False
        marker_l = marker.lower()
        new = now - (baseline or Counter())
        candidates = new if baseline is not None else now
        return any(marker_l in k.lower() for k in candidates)


# ---------------------------------------------------------------------- helpers
def config_ledger_get(key):
    from . import db

    return db.ledger_get(key)


def config_ledger_put(key, awb, action, payload, status, response):
    from . import db

    db.ledger_put(key, awb, action, payload, status, response)


def _retry_after(r: httpx.Response) -> float | None:
    """Seconds to wait, or None if the header is missing, malformed, NaN, infinite or negative."""
    try:
        v = float(r.headers.get("Retry-After", ""))
    except ValueError:
        return None
    if v != v or v in (float("inf"), float("-inf")) or v < 0:
        return None
    return min(v, 30.0)


def _body(r: httpx.Response):
    if not r.content:
        return {}
    try:
        return r.json()
    except Exception:
        return {"raw": r.text[:500]}


def _unwrap_list(data) -> tuple[list[dict], int | None]:
    """The docs say 'paginated (next_page null at the end)' but not the list key; accept the common shapes."""
    if isinstance(data, list):
        return data, None
    if not isinstance(data, dict):
        return [], None
    items = None
    for k in ("items", "data", "results", "ndr", "events", "ndrs"):
        if isinstance(data.get(k), list):
            items = data[k]
            break
    if items is None:
        items = next((v for v in data.values() if isinstance(v, list)), [])
    nxt = data.get("next_page")
    return items, (int(nxt) if nxt not in (None, "", False) else None)
