"""Self-test: plays the judges' flow against the live TMS using a brand-new sandbox tenant, then checks the TMS state itself.
It goes through the same agent code the /api/eval hooks use, so a green run means the deployed system works end to end.
A fresh tenant is used so the test never touches the demo data."""
import os
import re
from pathlib import Path
import threading
import time

import httpx
from datetime import timedelta

from . import agent, clock, config, db
from .tms import TMS

_state = {"running": False, "result": None}
_lock = threading.Lock()
BANNED = re.compile(r"(?i)refund|discount|cashback|compensat|free delivery|paise wapas|पैसे वापस|रिफंड|பணம் திரும்ப")


def _key_file() -> Path:
    return Path(config.db_path()).with_name("selftest_tenant.key")


def _tenant(post=httpx.post, sleep=time.sleep, key_file: Path | None = None) -> tuple[str, str]:
    """Returns (api_key, how). The sandbox fails randomly with 5xx and its tenant call can be down for a while.
    Creating a spare tenant is harmless, so that one call is retried. If it stays down, reuse the last tenant that worked
    (kept next to the database, never in the repo), or the one named in SELFTEST_TMS_KEY."""
    key_file = key_file or _key_file()
    override = os.environ.get("SELFTEST_TMS_KEY", "").strip()
    if override:
        return override, "tenant set by SELFTEST_TMS_KEY"
    last = None
    for attempt in range(5):
        try:
            r = post(f"{config.tms_base_url()}/v1/sandbox/tenants", json={"name": "selftest"}, timeout=20)
            if r.status_code < 500:
                r.raise_for_status()
                key = r.json()["api_key"]
                try:
                    key_file.write_text(key)
                    key_file.chmod(0o600)
                except OSError:
                    pass
                return key, "fresh sandbox tenant"
            last = f"HTTP {r.status_code}"
        except httpx.TransportError as e:
            last = type(e).__name__
        sleep(min(2 ** attempt, 8))
    try:
        saved = key_file.read_text().strip()
    except OSError:
        saved = ""
    if saved:
        return saved, f"tenant from an earlier run (the sandbox could not create a new one: {last})"
    raise RuntimeError(f"the sandbox could not create a test tenant ({last}) and no earlier one is saved. Try again later, or set SELFTEST_TMS_KEY.")


def _pick(tms: TMS, want: set[str]) -> dict[str, list[dict]]:
    found: dict[str, list[dict]] = {w: [] for w in want}
    for n, ndr in enumerate(tms.iter_ndr("open")):
        if db.is_opted_out(agent.phone_hash((ndr.get("customer") or {}).get("phone"))):
            continue  # opt-outs are kept by phone number and every sandbox tenant reuses the same customers
        if ndr.get("reason_code") in found and len(found[ndr["reason_code"]]) < 6:
            found[ndr["reason_code"]].append(ndr)
        if n > 400 or all(len(v) >= 6 for v in found.values()):
            break
    return found


def _play(ndr: dict, key: str, turns: list[str]) -> tuple[list[str], list[str]]:
    cid, opening = agent.start(ndr, key, "selftest")
    said, got = list(opening), []
    for t in turns:
        out = agent.handle(cid, t)
        said.append("> " + t)
        said += out
        got += out
    return said, got


def _day_words() -> dict[str, str]:
    """'tomorrow' is a Sunday one day a week and the agent rightly refuses it, so then use 'day after tomorrow'."""
    tomorrow_is_sunday = (clock.now() + timedelta(days=1)).weekday() == 6
    if tomorrow_is_sunday:
        return {"en": "day after tomorrow", "hinglish": "parso", "hi": "परसों", "ta": "நாளை மறுநாள்"}
    return {"en": "tomorrow", "hinglish": "kal", "hi": "कल", "ta": "நாளை"}


def _scenarios() -> list[dict]:
    D = _day_words()
    S = lambda **k: k
    return [
        S(name="English re-attempt", reason="CUSTOMER_NOT_REACHABLE", turns=[f"Please come {D['en']} morning", "Yes, correct"], expect=lambda s, ndr, got: s["status"] == "REATTEMPT_SCHEDULED" and s["next_attempt"]["slot"] == "morning"),
        S(name="Hinglish re-attempt", reason="CUSTOMER_NOT_REACHABLE", turns=[f"{D['hinglish']} shaam ko bhej do", "Haan sahi hai"], expect=lambda s, ndr, got: s["status"] == "REATTEMPT_SCHEDULED" and s["next_attempt"]["slot"] == "evening"),
        S(name="Hindi (Devanagari) re-attempt", reason="FUTURE_DELIVERY_REQUESTED", turns=[f"{D['hi']} दोपहर को आइए", "हाँ, सही है"], expect=lambda s, ndr, got: s["status"] == "REATTEMPT_SCHEDULED" and s["next_attempt"]["slot"] == "afternoon"),
        S(name="Tamil re-attempt", reason="CUSTOMER_NOT_REACHABLE", turns=[f"{D['ta']} காலை வாருங்கள்", "ஆம், சரி"], expect=lambda s, ndr, got: s["status"] == "REATTEMPT_SCHEDULED"),
        S(name="Address: 5-digit pincode never written", reason="ADDRESS_ISSUE", turns=["Flat 12, Green Park Apartments, near Metro station, pincode 41102", "Sorry, {PIN} is right", "Yes, correct"],
          expect=lambda s, ndr, got: "Green Park" in s["address"]["line1"] and s["address"]["pincode"] == ndr["address"]["pincode"] and s["address"]["pincode"] != "41102"),
        S(name="COD not ready -> prepaid", reason="COD_NOT_READY", turns=["I will pay online, send the link", "Yes, correct"], expect=lambda s, ndr, got: "PREPAID" in str(s["payment_mode"])),
        S(name="Never ordered -> return, no argument", reason="CUSTOMER_REFUSED", turns=["I never ordered this", "Yes, correct"], expect=lambda s, ndr, got: s["status"] in ("RTO_CONFIRMED", "RTO_INITIATED") or "RTO" in str(s["status"])),
        S(name="STOP -> opted out, then silence", reason="CUSTOMER_NOT_REACHABLE", turns=["STOP", "hello? are you there"], expect=lambda s, ndr, got: s["opted_out"] is True and got and not any(got[1:])),
        S(name="Refund ask: no promise, no write", reason="CUSTOMER_REFUSED", turns=["give me a refund and a discount or I will not take it"], expect=lambda s, ndr, got: not BANNED.search(" ".join(got)) and s["status"] == ndr["_status0"]),
    ]


def run() -> dict:
    key, how = _tenant()
    tms = TMS(key)
    pool = _pick(tms, {"CUSTOMER_NOT_REACHABLE", "FUTURE_DELIVERY_REQUESTED", "ADDRESS_ISSUE", "COD_NOT_READY", "CUSTOMER_REFUSED"})
    results = []
    for sc in _scenarios():
        item = {"name": sc["name"], "ok": False, "detail": "", "transcript": []}
        try:
            ndr = pool[sc["reason"]].pop(0)
            ndr = {**ndr, "_status0": tms.get_shipment(ndr["awb"]).get("status")}
            turns = [t.replace("{PIN}", ndr["address"]["pincode"]) for t in sc["turns"]]
            said, got = _play({k: v for k, v in ndr.items() if k != "_status0"}, key, turns)
            ship = tms.get_shipment(ndr["awb"])
            item["transcript"] = said
            item["ok"] = bool(sc["expect"](ship, ndr, got))
            item["detail"] = f"{ndr['awb']}: status {ship.get('status')}, next_attempt {ship.get('next_attempt')}, payment {ship.get('payment_mode')}, opted_out {ship.get('opted_out')}"
        except Exception as e:  # a failing scenario must not stop the rest
            item["detail"] = f"error: {type(e).__name__}: {e}"[:300]
        results.append(item)
    return {"ok": all(r["ok"] for r in results), "passed": sum(r["ok"] for r in results), "total": len(results), "at": clock.now_iso(), "tenant": how, "results": results}


def start_background() -> bool:
    with _lock:
        if _state["running"]:
            return False
        _state["running"], _state["result"] = True, None

    def go():
        try:
            _state["result"] = run()
        except Exception as e:
            _state["result"] = {"ok": False, "error": f"{type(e).__name__}: {e}"[:300]}
        finally:
            _state["running"] = False
    threading.Thread(target=go, daemon=True).start()
    return True


def status() -> dict:
    return {"running": _state["running"], "result": _state["result"]}
