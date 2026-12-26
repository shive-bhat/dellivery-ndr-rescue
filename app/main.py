"""HTTP surface: customer chat, the judges' eval hooks, the ops console API, and the NDR poller."""
import itertools
import logging
import secrets
import threading
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from pydantic import BaseModel, Field

from . import voice, agent, clock, config, db, metrics, selftest
from .pii import mask_phone
from .tms import TMS, TMSError, TMSUnavailable

log = logging.getLogger("app")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
WEB = Path(__file__).resolve().parent.parent / "web"
_stop = threading.Event()
_creds: dict = {}
security = HTTPBasic()


# ------------------------------------------------------------------------------------------------ startup / poller
_poll_lock = threading.Lock()
_cursor = {"page": 1, "last": None}
PAGES_PER_POLL = 3  # the TMS allows 30 requests a minute per key: never walk the whole queue in one go


def _poll_once() -> dict:
    """Take a few pages of open NDRs, start conversations for the new ones, then run reminders. Remembers where it stopped."""
    key = config.tms_api_key()
    if not key:
        return {"skipped": "no TMS_API_KEY"}
    if not _poll_lock.acquire(blocking=False):
        return {"skipped": "a poll is already running"}
    try:
        tms, started, pages, seen = TMS(key), 0, 0, 0
        with db.conn() as c:
            open_auto = c.execute("SELECT COUNT(*) FROM conversations WHERE channel='poll' AND state IN ('opened','collecting','confirming')").fetchone()[0]
        room = max(0, config.auto_max_open() - open_auto)
        if room == 0:
            return {"started": 0, "skipped": f"{open_auto} auto-started conversations are still waiting for a reply", **agent.sweep()}
        page = _cursor["page"]
        try:
            while pages < PAGES_PER_POLL and started < min(room, config.poll_batch()):
                items = list(itertools.islice(tms.iter_ndr("open", start_page=page), 50))
                if not items:
                    page = 1  # reached the end: wrap round
                    break
                for ndr in items:
                    seen += 1
                    if started < min(room, config.poll_batch()) and not db.find_active_conv_for_awb(ndr["awb"], key):
                        agent.start(ndr, key, channel="poll")
                        started += 1
                page, pages = page + 1, pages + 1
        finally:
            _cursor["page"] = page
        _cursor["last"] = {"started": started, "seen": seen, "at": clock.now_iso()}
        return {"started": started, "seen": seen, "next_page": page, **agent.sweep()}
    finally:
        _poll_lock.release()


def _loop():
    while not _stop.wait(max(5, config.poll_seconds())):
        try:
            log.info("poll: %s", _poll_once())
        except Exception as e:  # the poller must never die
            log.warning("poll failed: %s", type(e).__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    user, pw = config.console_creds()
    if not pw:
        pw = secrets.token_urlsafe(9)
        print(f"\n*** Console login (shown once): user={user} password={pw} ***\n", flush=True)
    _creds.update(user=user, pw=pw)
    if config.poll_seconds() > 0 and config.tms_api_key():
        threading.Thread(target=_loop, daemon=True).start()
    yield
    _stop.set()


app = FastAPI(title="Dellivery NDR Rescue", lifespan=lifespan, docs_url=None, redoc_url=None)


def viewer(cr: HTTPBasicCredentials = Depends(security)) -> tuple[str, str]:
    """Either login may look; the role decides what may change."""
    ju, jp = config.judge_creds()
    if secrets.compare_digest(cr.username.encode(), _creds["user"].encode()) and secrets.compare_digest(cr.password.encode(), _creds["pw"].encode()):
        return cr.username, "admin"
    if jp and secrets.compare_digest(cr.username.encode(), ju.encode()) and secrets.compare_digest(cr.password.encode(), jp.encode()):
        return cr.username, "viewer"
    raise HTTPException(401, "login required", headers={"WWW-Authenticate": "Basic"})


def ops(who: tuple[str, str] = Depends(viewer)) -> str:
    """Read access: both roles."""
    return who[0]


def admin(who: tuple[str, str] = Depends(viewer)) -> str:
    """Anything that changes a conversation or talks to a customer: the full-access login only."""
    if who[1] != "admin":
        raise HTTPException(403, "read-only login")
    return who[0]


def _texts(msgs: list[str]) -> list[dict]:
    return [{"text": m} for m in msgs]


def _begin(awb: str, key: str, channel: str) -> tuple[str, list[str]]:
    awb = (awb or "").strip()
    if not awb or not key:
        raise HTTPException(422, "awb and a TMS key are required")
    try:
        ndr = TMS(key).get_ndr(awb)
    except TMSError as e:
        raise HTTPException(401 if e.status in (401, 403) else 502, "TMS refused the request")
    except TMSUnavailable:
        raise HTTPException(503, "TMS is unavailable, try again")
    if not ndr:
        raise HTTPException(404, "no open NDR for that AWB")
    return agent.start(ndr, key, channel)


def _turn(conv_id: str, text: str) -> list[str]:
    try:
        return agent.handle(conv_id, text)
    except KeyError:
        raise HTTPException(404, "unknown conversation")


# ------------------------------------------------------------------------------------------------ the judges' hooks (exact shapes from the brief)
class EvalStart(BaseModel):
    awb: str
    tms_api_key: str


class Say(BaseModel):
    text: str = Field(max_length=2000)


@app.post("/api/eval/conversations")
def eval_start(body: EvalStart):
    if not config.eval_hooks_enabled():
        raise HTTPException(404, "not found")
    cid, msgs = _begin(body.awb, body.tms_api_key, "eval")
    return {"conversation_id": cid, "messages": _texts(msgs)}


@app.post("/api/eval/conversations/{cid}/messages")
def eval_message(cid: str, body: Say):
    if not config.eval_hooks_enabled():
        raise HTTPException(404, "not found")
    return {"messages": _texts(_turn(cid, body.text))}


# ------------------------------------------------------------------------------------------------ customer chat (web)
class ChatStart(BaseModel):
    awb: str


@app.post("/api/chat/start")
def chat_start(body: ChatStart):
    cid, msgs = _begin(body.awb, config.tms_api_key(), "web")
    return {"conversation_id": cid, "messages": _texts(msgs)}


@app.post("/api/chat/{cid}/message")
def chat_message(cid: str, body: Say):
    return {"messages": _texts(_turn(cid, body.text))}


@app.get("/api/chat/{cid}/messages")
def chat_messages(cid: str, after: int = 0):
    if not db.get_conv(cid):
        raise HTTPException(404, "unknown conversation")
    return {"messages": [{"id": m["id"], "from": m["direction"], "text": m["text"]} for m in db.get_messages(cid, after)]}


@app.post("/api/webhooks/ndr")
async def webhook(request: Request, secret: str = ""):
    want = config.webhook_secret()
    if want and not secrets.compare_digest(secret, want):
        raise HTTPException(401, "bad secret")
    ev = await request.json()
    if isinstance(ev, dict) and ev.get("awb") and config.tms_api_key() and not db.find_active_conv_for_awb(ev["awb"], config.tms_api_key()):
        agent.start(ev, config.tms_api_key(), "poll")
    return {"ok": True}  # the TMS drops events sometimes: the poller is the source of truth, this is only a speed-up


# ------------------------------------------------------------------------------------------------ ops console
def _public(conv: dict) -> dict:
    d = {k: v for k, v in conv.items() if k not in ("tms_key", "phone_hash", "ndr")}
    d["address_city"] = (conv.get("ndr") or {}).get("address", {}).get("city")
    return d


@app.get("/api/console/conversations")
def c_list(state: str | None = None, reason: str | None = None, language: str | None = None, q: str | None = None, _=Depends(ops)):
    return {"conversations": db.list_convs(state, reason, language, q)}


@app.get("/api/console/conversations/{cid}")
def c_get(cid: str, _=Depends(ops)):
    conv = db.get_conv(cid)
    if not conv:
        raise HTTPException(404, "unknown conversation")
    return {"conversation": _public(conv), "messages": db.get_messages(cid), "timeline": db.get_timeline(conv["awb"]), "receipts": db.get_receipts(conv["awb"]),
            "handoff_summary": handoff_summary(conv)}


def handoff_summary(conv: dict) -> str:
    """What an ops person needs in five seconds, built from facts, not generated."""
    col, ndr = conv["collected"], conv.get("ndr") or {}
    lines = [f"{conv.get('customer_name') or 'Customer'} ({conv.get('phone_masked')}), {conv.get('brand')}, reason {conv.get('reason')}, language {conv.get('language')}.",
             f"COD Rs {ndr.get('cod_amount')}, attempt {ndr.get('attempt_no')}."]
    outcome = (conv.get("outcome") or "").replace("_", " ")
    done = (conv.get("outcome") or "").startswith("rescued")
    if outcome:
        lines.append(f"Outcome: {outcome}." if done else f"Why it came to you: {outcome}.")
    if col.get("kind"):
        got = ", ".join(f"{k}={v}" for k, v in col.items() if k in ("kind", "date", "slot", "line1", "pincode", "landmark") and v)
        lines.append(("Booked: " if done else "Was in the middle of: ") + got)
    return " ".join(lines)


class Reply(BaseModel):
    text: str = Field(max_length=2000)


@app.post("/api/console/conversations/{cid}/takeover")
def c_takeover(cid: str, who: str = Depends(admin)):
    conv = db.get_conv(cid)
    if not conv:
        raise HTTPException(404, "unknown conversation")
    db.update_conv(cid, human_takeover=1, state="handoff", outcome=conv.get("outcome") or "ops_takeover")
    db.add_timeline(conv["awb"], "ops_takeover", {"by": who}, cid)
    return {"ok": True}


@app.post("/api/console/conversations/{cid}/reply")
def c_reply(cid: str, body: Reply, who: str = Depends(admin)):
    conv = db.get_conv(cid)
    if not conv:
        raise HTTPException(404, "unknown conversation")
    if conv.get("outcome") in ("opted_out", "opted_out_earlier"):
        raise HTTPException(409, "customer opted out: no messages may be sent")
    db.add_message(cid, "human", body.text)
    db.update_conv(cid, human_takeover=1, state="handoff")
    db.add_timeline(conv["awb"], "ops_reply", {"by": who}, cid)
    return {"ok": True}


@app.post("/api/console/conversations/{cid}/release")
def c_release(cid: str, who: str = Depends(admin)):
    conv = db.get_conv(cid)
    if not conv:
        raise HTTPException(404, "unknown conversation")
    db.update_conv(cid, human_takeover=0, state="collecting", outcome=None)
    db.add_timeline(conv["awb"], "ops_released_to_bot", {"by": who}, cid)
    return {"ok": True}


# ------------------------------------------------------------------------------------------------ outbound voice call (bonus; off unless configured)
class CallReq(BaseModel):
    awb: str
    to: str = Field(max_length=20)


@app.get("/api/console/voice")
def c_voice_status(_=Depends(ops)):
    return {"enabled": voice.enabled()}


@app.post("/api/console/voice/call")
def c_voice_call(body: CallReq, who: str = Depends(admin)):
    if not voice.enabled():
        raise HTTPException(503, "voice calling is not configured on this server")
    to = body.to.strip().replace(" ", "")
    if not voice.valid_number(to):
        raise HTTPException(422, "enter the number to call with country code, like +919812345678")
    cid, _ = _begin(body.awb, config.tms_api_key(), "voice")
    try:
        call_sid = voice.place_call(to, f"{config.public_base_url()}/api/voice/twiml/{cid}")
    except RuntimeError as e:
        raise HTTPException(502, str(e))
    db.add_timeline(db.get_conv(cid)["awb"], "voice_call_placed", {"by": who}, cid)
    return {"conversation_id": cid, "call": call_sid}


async def _twilio_form(request: Request) -> dict[str, str]:
    from urllib.parse import parse_qsl
    params = dict(parse_qsl((await request.body()).decode("utf-8", "replace"), keep_blank_values=True))
    url = config.public_base_url() + request.url.path + (("?" + request.url.query) if request.url.query else "")
    if not voice.verify(url, params, request.headers.get("X-Twilio-Signature")):
        raise HTTPException(403, "bad signature")
    return params


def _voice_lang(conv: dict) -> str:
    return conv.get("language") or "en"


@app.post("/api/voice/twiml/{cid}")
async def voice_start(cid: str, request: Request):
    await _twilio_form(request)
    conv = db.get_conv(cid)
    if not conv:
        raise HTTPException(404, "unknown conversation")
    opening = [m["text"] for m in db.get_messages(cid) if m["direction"] == "out"][:1]
    return Response(voice.twiml(opening, _voice_lang(conv), f"{config.public_base_url()}/api/voice/gather/{cid}"), media_type="application/xml")


@app.post("/api/voice/gather/{cid}")
async def voice_gather(cid: str, request: Request):
    params = await _twilio_form(request)
    conv = db.get_conv(cid)
    if not conv:
        raise HTTPException(404, "unknown conversation")
    url = f"{config.public_base_url()}/api/voice/gather/{cid}"
    heard = (params.get("SpeechResult") or "").strip()
    lang = _voice_lang(conv)
    if not heard:  # silence: ask once more, then say goodbye
        misses = int(conv["collected"].get("voice_misses", 0)) + 1
        db.update_conv(cid, collected={**conv["collected"], "voice_misses": misses})
        again = ["Sorry, I could not hear you. Please say a day and a time slot."] if misses < 3 else ["Sorry, I could not hear you. We will message you instead. Goodbye."]
        return Response(voice.twiml(again, lang, url, hangup=misses >= 3), media_type="application/xml")
    out = _turn(cid, heard)
    conv = db.get_conv(cid)
    done = conv["state"] in ("done", "closed", "handoff")
    return Response(voice.twiml(out or ["Thank you. Goodbye."], _voice_lang(conv), url, hangup=done), media_type="application/xml")


@app.get("/api/console/me")
def c_me(who: tuple[str, str] = Depends(viewer)):
    return {"user": who[0], "role": who[1]}


@app.get("/api/console/metrics")
def c_metrics(_=Depends(ops)):
    return metrics.compute()


@app.post("/api/console/poll")
def c_poll(_=Depends(admin)):
    threading.Thread(target=lambda: log.info("manual poll: %s", _poll_once()), daemon=True).start()  # returns at once; the list refreshes itself
    return {"started_in_background": True, "last": _cursor["last"]}


@app.post("/api/console/selftest")
def c_selftest(_=Depends(ops)):
    return {"started": selftest.start_background()}


@app.get("/api/console/selftest")
def c_selftest_status(_=Depends(ops)):
    return selftest.status()


@app.get("/selftest")
def selftest_page(_=Depends(ops)):
    return FileResponse(WEB / "selftest.html")


@app.get("/healthz")
def healthz():
    return {"ok": True, "time": clock.now_iso()}


# ------------------------------------------------------------------------------------------------ pages
@app.get("/")
def root(_=Depends(ops)):
    return FileResponse(WEB / "console.html")


@app.get("/proof")
@app.get("/welcome")
def proof_page():
    return FileResponse(WEB / "proof.html")


@app.get("/proof_data.json")
def proof_data():
    return FileResponse(WEB / "proof_data.json", media_type="application/json")


@app.get("/static/app.css")
def app_css():
    return FileResponse(WEB / "app.css", media_type="text/css")


@app.get("/chat")
def chat_page():
    return FileResponse(WEB / "chat.html")


@app.exception_handler(Exception)
async def boom(request: Request, exc: Exception):
    log.error("unhandled %s on %s", type(exc).__name__, request.url.path)  # no message text: it may hold personal data
    return JSONResponse({"error": "internal error"}, status_code=500)
