"""Outbound voice call over Twilio: signature check, TwiML, the call flow and who may start a call. Twilio itself is never contacted."""
import pytest

from app import voice
from tests.test_api import client  # noqa: F401  (fixture)

A = ("ops", "pw-for-tests")
BASE = "https://ndr.example.test"


@pytest.fixture
def on(monkeypatch):
    monkeypatch.setenv("TWILIO_ACCOUNT_SID", "ACtest")
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", "12345")
    monkeypatch.setenv("TWILIO_FROM", "+15005550006")
    monkeypatch.setenv("PUBLIC_BASE_URL", BASE)


def _post(client, path, params):
    from urllib.parse import urlencode
    sig = voice.signature(BASE + path, params, "12345")
    return client.post(path, content=urlencode(params), headers={"X-Twilio-Signature": sig, "content-type": "application/x-www-form-urlencoded"})


def test_signature_matches_the_official_twilio_library():
    params = {"CallSid": "CA1234567890ABCDE", "Caller": "+14158675310", "Digits": "1234", "From": "+14158675310", "To": "+18005551212"}
    assert voice.signature("https://mycompany.com/myapp.php?foo=1&bar=2", params, "12345") == "GvWf1cFY/Q7PnoempGyD5oXAezc="  # same value as the official twilio library gives


def test_twiml_listens_in_the_right_language_and_escapes_text():
    x = voice.twiml(["Hi <b> & bye"], "hi", "https://x/g")
    assert 'language="hi-IN"' in x and "&lt;b&gt; &amp; bye" in x and "<Gather" in x and 'action="https://x/g"' in x
    assert "<Hangup/>" in voice.twiml(["Bye"], "ta", "https://x/g", hangup=True) and "<Gather" not in voice.twiml(["Bye"], "ta", "https://x/g", hangup=True)


def test_number_must_be_international_format():
    assert voice.valid_number("+919812345678") and not voice.valid_number("9812345678") and not voice.valid_number("+0123")


def test_off_by_default(client, monkeypatch):
    for k in ("TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "TWILIO_FROM", "PUBLIC_BASE_URL"):
        monkeypatch.delenv(k, raising=False)
    assert client.get("/api/console/voice", auth=A).json() == {"enabled": False}
    assert client.post("/api/console/voice/call", json={"awb": "A1", "to": "+919812345678"}, auth=A).status_code == 503


def test_only_the_full_access_login_can_call_and_numbers_are_checked(client, on, monkeypatch):
    monkeypatch.setenv("JUDGE_PASSWORD", "look")
    monkeypatch.setenv("TMS_API_KEY", "k")
    placed = []
    monkeypatch.setattr(voice, "place_call", lambda to, url, post=None: placed.append((to, url)) or "CAxyz")
    body = {"awb": "A1", "to": "+919812345678"}
    assert client.post("/api/console/voice/call", json=body, auth=("judge", "look")).status_code == 403
    assert client.post("/api/console/voice/call", json={"awb": "A1", "to": "98123"}, auth=A).status_code == 422
    r = client.post("/api/console/voice/call", json=body, auth=A)
    assert r.status_code == 200 and r.json()["call"] == "CAxyz" and placed[0][0] == "+919812345678"
    assert placed[0][1].startswith(BASE + "/api/voice/twiml/")


def test_webhooks_reject_unsigned_and_badly_signed_requests(client, on):
    cid = client.post("/api/eval/conversations", json={"awb": "A1", "tms_api_key": "k"}).json()["conversation_id"]
    assert client.post(f"/api/voice/twiml/{cid}", content="").status_code == 403
    assert client.post(f"/api/voice/gather/{cid}", content="SpeechResult=hi", headers={"X-Twilio-Signature": "nope"}).status_code == 403


def test_a_call_books_after_the_customer_says_yes(client, on):
    cid = client.post("/api/eval/conversations", json={"awb": "A1", "tms_api_key": "k"}).json()["conversation_id"]
    first = _post(client, f"/api/voice/twiml/{cid}", {"CallSid": "CA1"})
    assert first.status_code == 200 and "<Gather" in first.text and "delivery team" in first.text
    r1 = _post(client, f"/api/voice/gather/{cid}", {"CallSid": "CA1", "SpeechResult": "tomorrow morning"})
    assert "<Gather" in r1.text and client.mock.count("REATTEMPT_SCHEDULED") == 0  # nothing written before the yes
    r2 = _post(client, f"/api/voice/gather/{cid}", {"CallSid": "CA1", "SpeechResult": "yes"})
    assert "<Hangup/>" in r2.text and client.mock.count("REATTEMPT_SCHEDULED") == 1


def test_silence_asks_again_then_hangs_up_without_writing(client, on):
    cid = client.post("/api/eval/conversations", json={"awb": "A1", "tms_api_key": "k"}).json()["conversation_id"]
    outs = [_post(client, f"/api/voice/gather/{cid}", {"CallSid": "CA1"}).text for _ in range(3)]
    assert "<Hangup/>" not in outs[0] and "<Hangup/>" not in outs[1] and "<Hangup/>" in outs[2]
    assert client.mock.count("REATTEMPT_SCHEDULED") == 0
