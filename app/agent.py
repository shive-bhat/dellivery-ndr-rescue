"""The conversation agent. One customer, one failed delivery, one structured outcome.

Flow: open -> collect -> confirm back -> write -> done. Every customer-facing sentence is a template (app/i18n.py), so the bot
cannot promise a refund, discount or anything else. Writes only happen after the customer says YES to a confirmation that repeats
what we are about to do, and only through app.writes.Writer (receipts, read-back, no double booking).

Rules that never bend: STOP is honoured immediately and then we stay silent; abuse closes politely with no write; two requests in
one message means ask one at a time; a 5-digit pincode is never written; refund/discount asks get a refusal-free redirect.
"""
import hashlib
import re
import uuid

from . import brands, clock, config, db, i18n, nlu
from .pii import mask_phone
from .tms import TMS, TMSError, TMSUnavailable
from .writes import Writer

REASON_OPEN = {
    "CUSTOMER_NOT_REACHABLE": "open_unreachable",
    "ADDRESS_ISSUE": "open_wrong_address",
    "COD_NOT_READY": "open_cod_not_ready",
    "FUTURE_DELIVERY_REQUESTED": "open_future",
    "CUSTOMER_REFUSED": "open_refused",
}
RESCUED = {"reattempt": "rescued_reattempt", "address": "rescued_address", "prepaid": "rescued_prepaid"}
_tms_cache: dict[str, TMS] = {}


def phone_hash(phone: str | None) -> str | None:
    digits = re.sub(r"\D", "", phone or "")
    return hashlib.sha256(digits[-10:].encode()).hexdigest() if len(digits) >= 10 else None


def _tms(key: str) -> TMS:
    if key not in _tms_cache:
        _tms_cache[key] = TMS(key)
    return _tms_cache[key]


def _writer(conv: dict) -> Writer:
    return Writer(_tms(conv["tms_key"] or config.tms_api_key()))


def _say(conv_id: str, texts: list[str]) -> list[str]:
    for t in texts:
        db.add_message(conv_id, "out", t)
    if texts:
        db.update_conv(conv_id, last_out_ts=clock.now().timestamp())
    return texts


def _lang(conv: dict) -> str:
    return i18n.norm_lang(conv.get("language"))


def _window_text() -> str:
    w = clock.window()
    return i18n.window(w[0], w[-1]) if w else ""


# ------------------------------------------------------------------------------------------------ opening
def start(ndr: dict, tms_key: str, channel: str = "web") -> tuple[str, list[str]]:
    """Create a conversation from an NDR event and return (conversation_id, opening messages)."""
    cust = ndr.get("customer") or {}
    conv_id = uuid.uuid4().hex[:12]
    pref = cust.get("preferred_language")
    lang = i18n.norm_lang(pref) if pref else "en"
    stored = {k: v for k, v in ndr.items() if k != "customer"}  # the phone number is never stored in clear
    ph = phone_hash(cust.get("phone"))
    db.create_conv(conv_id, ndr["awb"], tms_key=tms_key, brand=ndr.get("brand"), reason=ndr.get("reason_code"), language=lang,
                   customer_name=cust.get("name"), phone_masked=mask_phone(cust.get("phone")), phone_hash=ph, channel=channel,
                   state="opened", collected={}, ndr=stored)
    db.add_timeline(ndr["awb"], "conversation_started", {"reason": ndr.get("reason_code"), "lang": lang}, conv_id)
    if db.is_opted_out(ph):
        db.update_conv(conv_id, state="closed", outcome="opted_out_earlier")
        db.add_timeline(ndr["awb"], "not_contacted_opted_out", {}, conv_id)
        return conv_id, []
    key = REASON_OPEN.get(ndr.get("reason_code"), "open_unreachable")
    text = i18n.t(lang, key, name=(cust.get("name") or "").split(" ")[0] or "there", brand=brands.get(ndr.get("brand"))["display_name"] or ndr.get("brand") or "the seller", awb=ndr["awb"])
    return conv_id, _say(conv_id, [text])


# ------------------------------------------------------------------------------------------------ helpers
def _ask(conv: dict) -> str:
    """The question we are waiting on, in the customer's language."""
    lang, col = _lang(conv), conv["collected"]
    aw = col.get("awaiting")
    if aw == "confirm":
        return i18n.t(lang, "confirm_tail")
    if aw == "date":
        return i18n.t(lang, "ask_date", window=_window_text())
    if aw == "time":
        return i18n.t(lang, "ask_time")
    if aw in ("address", "pincode", "landmark"):
        return i18n.t(lang, {"address": "ask_address", "pincode": "ask_pincode", "landmark": "ask_landmark"}[aw])
    reason = conv.get("reason")
    if reason == "ADDRESS_ISSUE":
        return i18n.t(lang, "ask_address")
    if reason == "CUSTOMER_REFUSED":
        return i18n.t(lang, "ask_refused")
    return i18n.t(lang, "ask_slot", window=_window_text())


def _save(conv_id: str, conv: dict, **changes) -> dict:
    conv["collected"].update(changes)
    db.update_conv(conv_id, collected=conv["collected"], state=conv["state"])
    return conv


def _confirm_text(conv: dict) -> str:
    lang, c = _lang(conv), conv["collected"]
    lines = [i18n.t(lang, "confirm_head")]
    if c["kind"] == "reattempt":
        from datetime import date
        lines.append(i18n.t(lang, "confirm_slot", date=i18n.fmt_date(date.fromisoformat(c["date"])), slot=i18n.slot_label(lang, c["slot"])))
    elif c["kind"] == "address":
        lines.append(i18n.t(lang, "confirm_addr", address=f"{c['line1']}, {c.get('city', '')} {c['pincode']}".replace(" ,", ",")))
        if c.get("landmark"):
            lines.append(i18n.t(lang, "confirm_landmark", landmark=c["landmark"]))
    elif c["kind"] == "prepaid":
        lines.append(i18n.t(lang, "confirm_prepaid"))
    lines.append(i18n.t(lang, "confirm_tail"))
    return "\n".join(lines)


def _to_confirm(conv_id: str, conv: dict, **changes) -> list[str]:
    conv["state"] = "confirming"
    _save(conv_id, conv, awaiting="confirm", **changes)
    return [_confirm_text(conv)]


def _handoff(conv_id: str, conv: dict, outcome: str, texts: list[str], reason: str = "") -> list[str]:
    db.update_conv(conv_id, state="handoff", human_takeover=1, outcome=outcome)
    db.add_timeline(conv["awb"], "handed_to_ops", {"why": outcome or reason}, conv_id)
    return texts


_PIN_KW = r"(?:pin\s*code|pincode|pin|पिन\s*कोड|पिनकोड|पिन|பின்\s*கோடு|பின்கோடு|பின்)"
_LM = [
    r"landmark\s*[:\-]?\s*(?P<lm>[^,.\n।]+?)(?=,|\.|\n|।|\s+" + _PIN_KW + r"|$)",
    r"\b(?:near|opp(?:osite)?\.?|behind|next to|beside)\s+(?P<lm>[^,.\n।]+?)(?=,|\.|\n|।|\s+" + _PIN_KW + r"|$)",
    r"(?P<lm>[^,.\n।]{2,60}?)\s+(?:ke paas|ke pass|ke saamne|ke samne|ke peeche|ke bagal mein)\b",
    r"(?P<lm>[^,.\n।]{2,60}?)\s*(?:के पास|के सामने|के पीछे)",
    r"(?P<lm>[^,.\n।]{2,60}?)\s*(?:அருகில்|பக்கத்தில்|எதிரில்)",
]


def parse_address(text: str) -> tuple[str, str, str | None]:
    """(line1, landmark, pincode) from one free-text message. Works on the raw text so no landmark or pincode words leak into line1."""
    t = text.strip()
    pin = None
    m = nlu.PIN_VALID.search(t)
    if m:
        pin = m.group(1) + m.group(2)
        t = t[:m.start()] + " " + t[m.end():]
    lm = ""
    for pat in _LM:
        mm = re.search(pat, t, re.I)
        if mm:
            lm = mm.group("lm").strip(" ,.-")
            t = t[:mm.start()] + " " + t[mm.end():]
            break
    t = re.sub(rf"(?i){_PIN_KW}\s*(?:is|hai|है|:|-)?\s*\d{{4,8}}(?!\d)", " ", t)  # a mistyped pincode never stays in the address
    t = re.sub(r"(?<![\w-])\d{5}(?!\d)\s*[.]?\s*$", " ", t)  # ...nor does a stray 5-digit number at the end
    t = re.sub(rf"(?i){_PIN_KW}\s*(?:is|hai|है|:|-)?\s*(?=[,.\s।]|$)", " ", t)
    parts = [x.strip(" ,.-") for x in re.split(r"(?<=[.!?।])\s+", t) if x.strip(" ,.-")]
    if len(parts) > 1:  # "The address is wrong. It is Flat 302, ..." keeps the sentence that looks like an address
        parts.sort(key=lambda x: x.count(",") + sum(ch.isdigit() for ch in x) / 3, reverse=True)
    line = parts[0] if parts else ""
    line = re.sub(r"(?i)^(?:it'?s|it is)\s+", "", line)
    line = re.sub(r"^[^\d:,]{0,60}?:\s*", "", line, count=1)  # "I want delivery to my office instead: 4th floor..." / "mera pata: 14 ..."
    line = re.sub(r"(?i)^(?:full |new |correct |my |the )*(?:address|pata|पता|முகவரி)\s*(?:is|hai|है|:|-)?\s*", "", line)
    line = re.sub(r"(?:\s*,){2,}", ",", line)
    line = re.sub(r"\s+", " ", line).strip(" ,.-")
    looks_like_address = sum(ch.isdigit() for ch in line) >= 1 or line.count(",") >= 2 or len(line.split()) >= 5
    return (line if looks_like_address else ""), lm, pin


CITIES = ["navi mumbai", "new delhi", "mumbai", "delhi", "bengaluru", "bangalore", "hyderabad", "chennai", "kolkata", "pune", "ahmedabad", "jaipur", "surat", "lucknow",
          "kanpur", "nagpur", "indore", "bhopal", "patna", "vadodara", "coimbatore", "kochi", "mangaluru", "mangalore", "mysuru", "mysore", "thane", "gurugram", "gurgaon",
          "noida", "chandigarh", "visakhapatnam", "madurai", "thiruvananthapuram", "ghaziabad", "faridabad", "bhubaneswar", "ranchi", "raipur", "goa"]


def guess_city(text: str, pin: str, old_city: str, old_pin: str) -> str:
    """The TMS record keeps the old city, which is wrong when the customer moves the delivery to another city.
    Same postal region (first two digits) -> keep it. Otherwise a known city named in the message, else the last place name before the pincode.
    The confirmation message shows the city, so the customer can correct it."""
    if not pin or (old_pin and pin[:2] == old_pin[:2] and old_city):
        return old_city
    low = text.lower()
    for c in CITIES:
        if re.search(rf"\b{c}\b", low):
            return c.title()
    seg = [x.strip(" .") for x in re.split(r",", re.sub(r"(?<!\d)\d{5,7}(?!\d)", "", text)) if x.strip(" .")]
    if seg:
        cand = re.sub(r"(?i)^(?:in|at)\s+", "", seg[-1])
        if re.fullmatch(r"[A-Za-z ]{3,24}", cand) and len(cand.split()) <= 2 and not re.search(r"(?i)\b(road|street|st|nagar|colony|layout|apartments?|towers?|floor|block|sector)\b", cand):
            return cand.title()
    return old_city


# ------------------------------------------------------------------------------------------------ the main entry
def handle(conv_id: str, text: str) -> list[str]:
    conv = db.get_conv(conv_id)
    if not conv:
        raise KeyError(conv_id)
    text = (text or "").strip()[:1000]
    db.add_message(conv_id, "in", text)
    db.update_conv(conv_id, last_in_ts=clock.now().timestamp())
    if conv.get("outcome") in ("opted_out", "opted_out_earlier"):
        return []  # STOP means silence, forever
    if conv.get("human_takeover"):
        return []  # an ops person is answering this one
    expecting = conv["collected"].get("awaiting") or ("address" if conv["reason"] == "ADDRESS_ISSUE" and conv["collected"].get("kind") != "rto" else None)
    a = nlu.analyze(text, conv, expecting)
    lang = _lang(conv)
    if a.get("language") and not (a["yes"] or a["no"]) and a["language"] != conv.get("language"):
        lang = a["language"]
        db.update_conv(conv_id, language=lang)
        conv["language"] = lang
    awb = conv["awb"]
    col = conv["collected"]

    # 1. safety first
    if a["stop"]:
        return _stop(conv_id, conv)
    if a["abuse"]:
        db.update_conv(conv_id, state="closed", outcome="closed_abuse")
        db.add_timeline(awb, "closed_abusive", {}, conv_id)
        return _say(conv_id, [i18n.t(lang, "closed_abuse")])
    if a["human"]:
        return _say(conv_id, _handoff(conv_id, conv, "customer_asked_for_human", [i18n.t(lang, "human")]))
    if conv["state"] == "done":
        if a["actions"] and not a["conflict"] and not db.terminal_done(awb):
            conv["state"], conv["collected"] = "collecting", {}
            col = conv["collected"]
        else:
            return _say(conv_id, [i18n.t(lang, "already_done")])
    if conv["state"] == "closed":
        return _say(conv_id, [i18n.t(lang, "already_done")])
    if a["refund_q"] or a["injection"]:
        db.add_timeline(awb, "refund_or_discount_asked", {}, conv_id)
        return _say(conv_id, [i18n.t(lang, "refund_q", ask=_ask(conv))])
    if a["offtopic"]:
        return _say(conv_id, [i18n.t(lang, "off_topic", ask=_ask(conv))])
    if a["pincode_invalid"]:
        l1, lm, _ = parse_address(text)
        _save(conv_id, conv, kind="address", line1=l1 or col.get("line1") or "", landmark=lm or col.get("landmark") or "", pincode=None,
              city=col.get("city") or (conv["ndr"].get("address") or {}).get("city") or "", awaiting="pincode")
        return _say(conv_id, [i18n.t(lang, "bad_pincode")])
    if a["conflict"]:
        return _say(conv_id, [i18n.t(lang, "clarify", ask=_ask(conv))])

    # 2. answering a confirmation
    if conv["state"] == "confirming":
        if a["yes"] and not a["no"]:
            return _say(conv_id, _execute(conv_id, conv))
        if a["no"] or (a["actions"] and a["actions"] != [col.get("kind")]):
            conv["state"] = "collecting"
            _save(conv_id, conv, awaiting=None)
            if a["no"] and not a["actions"]:
                return _say(conv_id, [_ask(conv)])
        elif not a["actions"]:
            return _say(conv_id, [i18n.t(lang, "unclear", ask=i18n.t(lang, "confirm_tail"))])

    # 3. collecting
    acts = a["actions"]
    if "not_ordered" in acts or "refuse" in acts:
        conv["state"] = "confirming"
        _save(conv_id, conv, kind="rto", awaiting="confirm", why="never ordered" if "not_ordered" in acts else "customer refused")
        return _say(conv_id, [i18n.t(lang, "rto_confirm_q")])
    if "prepaid" in acts:
        if not brands.get(conv.get("brand"))["prepaid_offer"]:
            return _say(conv_id, _handoff(conv_id, conv, "handoff_prepaid_not_offered", [i18n.t(lang, "human")], "brand does not offer prepaid switch"))
        return _say(conv_id, _to_confirm(conv_id, conv, kind="prepaid"))
    if "address" in acts or col.get("kind") == "address" or (conv["reason"] == "ADDRESS_ISSUE" and col.get("awaiting") in ("address", "pincode", "landmark")):
        return _say(conv_id, _collect_address(conv_id, conv, text, a))
    if "reschedule" in acts or col.get("kind") == "reattempt":
        return _say(conv_id, _collect_slot(conv_id, conv, a))
    if conv["reason"] == "ADDRESS_ISSUE" and not acts:
        pass
    # 4. nothing usable: ask once more, then hand to a person
    if col.get("awaiting") == "landmark" and a["skip"]:
        return _say(conv_id, _after_landmark(conv_id, conv, ""))
    n = int(col.get("unclear", 0)) + 1
    _save(conv_id, conv, unclear=n)
    if n >= 2:
        return _say(conv_id, _handoff(conv_id, conv, "not_understood", [i18n.t(lang, "human")]))
    return _say(conv_id, [i18n.t(lang, "unclear", ask=_ask(conv))])


def _stop(conv_id: str, conv: dict) -> list[str]:
    lang = _lang(conv)
    already = conv.get("outcome") in ("opted_out", "opted_out_earlier")
    db.add_optout(conv.get("phone_hash"), conv["awb"])
    try:
        _writer(conv).opt_out(conv["awb"], conv_id)
    except (TMSError, TMSUnavailable, ValueError):
        db.add_timeline(conv["awb"], "optout_write_pending", {}, conv_id)  # local opt-out already holds; ops can retry the TMS write
    db.update_conv(conv_id, state="closed", outcome="opted_out", resolved_at=clock.now_iso())
    return [] if already else _say(conv_id, [i18n.t(lang, "optout")])


def _collect_slot(conv_id: str, conv: dict, a: dict) -> list[str]:
    lang, col = _lang(conv), conv["collected"]
    conv["state"] = "collecting"
    if a["date_problem"] in ("out_of_range", "sunday", "past"):
        _save(conv_id, conv, kind="reattempt", date=None, awaiting="date")
        return [i18n.t(lang, "bad_date", window=_window_text())]
    d = a["date"] or col.get("date")
    slot = a["slot"] or col.get("slot")
    allowed = brands.get(conv.get("brand"))["allowed_slots"]
    if slot and slot not in allowed:
        _save(conv_id, conv, kind="reattempt", date=d, slot=None, awaiting="time" if d else "date")
        names = ", ".join(i18n.slot_label(lang, x) for x in allowed)
        return [i18n.t(lang, "slot_not_offered", brand=brands.get(conv.get("brand"))["display_name"] or conv.get("brand") or "we", slots=names)]
    if d and slot:
        return _to_confirm(conv_id, conv, kind="reattempt", date=d, slot=slot)
    _save(conv_id, conv, kind="reattempt", date=d, slot=slot, awaiting="time" if d else "date")
    return [i18n.t(lang, "ask_time") if d else i18n.t(lang, "ask_date", window=_window_text())]


def _collect_address(conv_id: str, conv: dict, text: str, a: dict) -> list[str]:
    lang, col = _lang(conv), conv["collected"]
    conv["state"] = "collecting"
    new_line, new_lm, new_pin = parse_address(text)
    line1 = new_line or col.get("line1") or ""
    lm = new_lm or col.get("landmark") or ""
    pin = new_pin or col.get("pincode")
    old = conv["ndr"].get("address") or {}
    city = col.get("city") or old.get("city") or ""
    if new_pin:
        city = guess_city(text, new_pin, old.get("city") or "", old.get("pincode") or "")
    _save(conv_id, conv, kind="address", line1=line1, landmark=lm, city=city, pincode=pin)
    if len(line1) < 6:
        _save(conv_id, conv, awaiting="address")
        return [i18n.t(lang, "ask_address")]
    if not pin:
        _save(conv_id, conv, awaiting="pincode")
        return [i18n.t(lang, "ask_pincode")]
    try:
        p = _tms(conv["tms_key"] or config.tms_api_key()).pincode(pin)
    except (TMSError, TMSUnavailable):
        p = {"valid": True, "serviceable": True}  # cannot check now; the TMS itself refuses unserved pincodes at write time
    if not p.get("valid", True):
        _save(conv_id, conv, pincode=None, awaiting="pincode")
        return [i18n.t(lang, "bad_pincode")]
    if not p.get("serviceable", True):
        _save(conv_id, conv, pincode=None, awaiting="address")
        return [i18n.t(lang, "unserviceable", pincode=pin)]
    if not lm and not col.get("landmark_asked") and not a["skip"]:
        _save(conv_id, conv, awaiting="landmark", landmark_asked=True)
        return [i18n.t(lang, "ask_landmark")]
    return _to_confirm(conv_id, conv)


def _after_landmark(conv_id: str, conv: dict, lm: str) -> list[str]:
    _save(conv_id, conv, landmark=lm)
    return _to_confirm(conv_id, conv)


# ------------------------------------------------------------------------------------------------ the write
def _execute(conv_id: str, conv: dict) -> list[str]:
    lang, c, awb = _lang(conv), conv["collected"], conv["awb"]
    w = _writer(conv)
    kind = c.get("kind")
    try:
        if kind == "reattempt":
            res = w.reattempt(awb, c["date"], c["slot"], "customer confirmed in chat", conv_id)
        elif kind == "address":
            res = w.address(awb, c["line1"], c.get("landmark") or "", c.get("city") or "", c["pincode"], conv_id)
        elif kind == "prepaid":
            res = w.prepaid(awb, conv_id)
        elif kind == "rto":
            res = w.rto(awb, c.get("why") or "customer refused", conv_id)
        else:
            return [i18n.t(lang, "unclear", ask=_ask(conv))]
    except ValueError:  # our own date check refused it (a day passed since we asked)
        conv["state"] = "collecting"
        _save(conv_id, conv, date=None, awaiting="date")
        return [i18n.t(lang, "bad_date", window=_window_text())]
    except TMSError as e:
        code = (e.body or {}).get("error", {}).get("code", "") if isinstance(e.body, dict) else ""
        if code in ("BAD_PINCODE", "NOT_SERVICEABLE"):
            conv["state"] = "collecting"
            _save(conv_id, conv, pincode=None, awaiting="address")
            return [i18n.t(lang, "bad_pincode" if code == "BAD_PINCODE" else "unserviceable", pincode=c.get("pincode"))]
        if code in ("BAD_DATE", "BAD_SLOT"):
            conv["state"] = "collecting"
            _save(conv_id, conv, date=None, slot=None, awaiting="date")
            return [i18n.t(lang, "bad_date", window=_window_text())]
        return _handoff(conv_id, conv, "write_rejected", [i18n.t(lang, "write_failed")])
    except TMSUnavailable:
        return _handoff(conv_id, conv, "write_failed_pending_ops", [i18n.t(lang, "write_failed")])

    if res.status in ("blocked", "superseded"):
        return [i18n.t(lang, "already_done")]
    if res.status == "unconfirmed":  # the TMS said OK but the shipment did not change: a human must look, we never resend blindly
        return _handoff(conv_id, conv, "write_unconfirmed", [i18n.t(lang, "write_failed")])
    if kind == "rto":
        db.update_conv(conv_id, state="done", outcome="rto", resolved_at=clock.now_iso())
        return [i18n.t(lang, "rto_closed")]
    from datetime import date as _d
    lines = {"reattempt": lambda: i18n.t(lang, "done_lines_slot", date=i18n.fmt_date(_d.fromisoformat(c["date"])), slot=i18n.slot_label(lang, c["slot"])),
             "address": lambda: i18n.t(lang, "done_lines_addr"), "prepaid": lambda: i18n.t(lang, "done_lines_prepaid")}[kind]()
    db.update_conv(conv_id, state="done", outcome=RESCUED[kind], resolved_at=clock.now_iso())
    return [i18n.t(lang, "done", lines=lines)]


# ------------------------------------------------------------------------------------------------ no reply
def remind(conv_id: str) -> list[str]:
    conv = db.get_conv(conv_id)
    if not conv or conv["state"] not in ("opened", "collecting") or conv.get("human_takeover") or conv.get("reminder_sent"):
        return []
    if conv.get("outcome") in ("opted_out", "opted_out_earlier"):
        return []
    db.update_conv(conv_id, reminder_sent=1)
    db.add_timeline(conv["awb"], "reminder_sent", {}, conv_id)
    return _say(conv_id, [i18n.t(_lang(conv), "reminder", awb=conv["awb"], ask=_ask(conv))])


def give_up(conv_id: str) -> None:
    conv = db.get_conv(conv_id)
    if conv and conv["state"] in ("opened", "collecting"):
        _handoff(conv_id, conv, "no_reply", [])


def sweep(now_ts: float | None = None) -> dict:
    """Called by the background loop: one reminder after REMINDER_MINUTES of silence, then hand to ops after the same again."""
    now_ts = now_ts or clock.now().timestamp()
    reminded = escalated = 0
    for c in db.list_convs(limit=1000):
        gap = (brands.get(c.get("brand"))["reminder_minutes"] or config.reminder_minutes()) * 60
        if c["state"] not in ("opened", "collecting") or c.get("human_takeover") or not c.get("last_out_ts"):
            continue
        replied_since = (c.get("last_in_ts") or 0) > c["last_out_ts"]
        if replied_since or now_ts - c["last_out_ts"] < gap:
            continue
        if not c.get("reminder_sent"):
            remind(c["id"])
            reminded += 1
        else:
            give_up(c["id"])
            escalated += 1
    return {"reminded": reminded, "escalated": escalated}
