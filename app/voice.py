"""Outbound voice call over Twilio (bonus). Off unless TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_FROM and PUBLIC_BASE_URL are set.

It is the same agent as the chat: what the customer says is turned into text by Twilio, goes through agent.handle, and the templated
reply is read back. Nothing is written to the TMS without the customer saying yes, exactly as in the chat.
Safety: only the ops login can start a call, and the number to call is typed by that person (it is never taken from the NDR data).
Credentials are read from the environment only."""
import base64
import hashlib
import hmac
import re
from xml.sax.saxutils import escape

import httpx

from . import config

E164 = re.compile(r"^\+[1-9]\d{7,14}$")
# What is spoken, and what language the speech recogniser listens for. Hinglish is Roman-script Hindi: spoken with an Indian-English voice, recognised as Hindi.
LANGS = {
    "en": ("en-IN", "Google.en-IN-Standard-A", "en-IN"),
    "hinglish": ("en-IN", "Google.en-IN-Standard-A", "hi-IN"),
    "hi": ("hi-IN", "Google.hi-IN-Standard-A", "hi-IN"),
    "ta": ("ta-IN", "Google.ta-IN-Standard-A", "ta-IN"),
}


def enabled() -> bool:
    return bool(config.twilio_sid() and config.twilio_token() and config.twilio_from() and config.public_base_url())


def valid_number(n: str) -> bool:
    return bool(E164.match((n or "").strip()))


def signature(url: str, params: dict[str, str], token: str) -> str:
    """Twilio's request signature: HMAC-SHA1 over the full URL followed by each POST field name and value, sorted by name."""
    data = url + "".join(k + params[k] for k in sorted(params))
    return base64.b64encode(hmac.new(token.encode(), data.encode(), hashlib.sha1).digest()).decode()


def verify(url: str, params: dict[str, str], header: str | None) -> bool:
    tok = config.twilio_token()
    if not tok or not header:
        return False
    return hmac.compare_digest(signature(url, params, tok), header)


def twiml(lines: list[str], lang: str, gather_url: str | None, hangup: bool = False, prompt_again: bool = False) -> str:
    say_lang, voice, hear_lang = LANGS.get(lang, LANGS["en"])
    body = "".join(f'<Say language="{say_lang}" voice="{voice}">{escape(t)}</Say>' for t in lines if t)
    if gather_url and not hangup:
        body = f'<Gather input="speech" language="{hear_lang}" speechTimeout="auto" timeout="6" action="{escape(gather_url)}" method="POST">{body}</Gather>'
        body += f'<Redirect method="POST">{escape(gather_url)}</Redirect>'  # nothing heard: come back and ask again
    if hangup:
        body += "<Hangup/>"
    return f'<?xml version="1.0" encoding="UTF-8"?><Response>{body}</Response>'


def place_call(to: str, twiml_url: str, post=httpx.post) -> str:
    """Starts the call. Returns Twilio's call id. Raises RuntimeError with a short, secret-free message on failure."""
    sid = config.twilio_sid()
    try:
        r = post(f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Calls.json", auth=(sid, config.twilio_token()),
                 data={"To": to, "From": config.twilio_from(), "Url": twiml_url, "Method": "POST"}, timeout=20)
    except httpx.HTTPError as e:
        raise RuntimeError(f"could not reach Twilio ({type(e).__name__})")
    if r.status_code >= 300:
        msg = ""
        try:
            msg = r.json().get("message", "")
        except ValueError:
            pass
        raise RuntimeError(f"Twilio refused the call (HTTP {r.status_code}): {msg[:160]}")
    return r.json().get("sid", "")
