from datetime import datetime
"""HTTP layer: the judges' hooks keep their exact shapes, the console is closed without a login, STOP stays silent."""
import httpx
import pytest
from fastapi.testclient import TestClient

from app import clock, agent, config, main
from app.tms import TMS
from app.writes import Writer
from tests.mock_tms import MockTMS


@pytest.fixture
def client(tmpdb, monkeypatch):
    clock.set_now(datetime(2026, 12, 22, 12, 0, tzinfo=clock.IST))  # a Tuesday: tests must not depend on today's date
    monkeypatch.setenv("ENABLE_EVAL_HOOKS", "1")
    monkeypatch.setenv("CONSOLE_USER", "ops")
    monkeypatch.setenv("CONSOLE_PASSWORD", "pw-for-tests")
    mock = MockTMS()
    tms = TMS("k", "http://tms", client=httpx.Client(transport=httpx.MockTransport(mock.handler)), sleep=lambda s: None, max_retries=2)
    ndr = {"ndr_id": "N1", "awb": "A1", "brand": "Zest", "reason_code": "CUSTOMER_NOT_REACHABLE", "attempt_no": 1, "cod_amount": 499,
           "customer": {"name": "Asha Rao", "phone": "9876500001", "preferred_language": "en"}, "address": {"line1": "12 Old Rd", "city": "Pune", "pincode": "411001"}}
    monkeypatch.setattr(main, "TMS", lambda key: type("T", (), {"get_ndr": lambda self, awb: ndr if awb == "A1" else None})())
    monkeypatch.setattr(agent, "_tms", lambda key: tms)
    monkeypatch.setattr(agent, "_writer", lambda conv: Writer(tms))
    with TestClient(main.app) as c:
        c.mock = mock
        yield c


def test_eval_hooks_exact_shapes(client):
    r = client.post("/api/eval/conversations", json={"awb": "A1", "tms_api_key": "k"})
    assert r.status_code == 200
    body = r.json()
    assert set(body) == {"conversation_id", "messages"} and body["messages"] and set(body["messages"][0]) == {"text"}
    r2 = client.post(f"/api/eval/conversations/{body['conversation_id']}/messages", json={"text": "tomorrow morning please"})
    assert r2.status_code == 200 and set(r2.json()) == {"messages"} and r2.json()["messages"][0]["text"]


def test_eval_hooks_off_by_default(client, monkeypatch):
    monkeypatch.delenv("ENABLE_EVAL_HOOKS")
    assert client.post("/api/eval/conversations", json={"awb": "A1", "tms_api_key": "k"}).status_code == 404


def test_unknown_awb_and_conversation(client):
    assert client.post("/api/eval/conversations", json={"awb": "NOPE", "tms_api_key": "k"}).status_code == 404
    assert client.post("/api/eval/conversations/zzz/messages", json={"text": "hi"}).status_code == 404


def test_console_needs_login(client):
    assert client.get("/api/console/metrics").status_code == 401
    assert client.get("/").status_code == 401
    assert client.get("/api/console/metrics", auth=("ops", "wrong")).status_code == 401
    r = client.get("/api/console/metrics", auth=("ops", "pw-for-tests"))
    assert r.status_code == 200 and r.json()["contacted"] == 0


def test_full_flow_and_console_numbers(client):
    a = ("ops", "pw-for-tests")
    cid = client.post("/api/eval/conversations", json={"awb": "A1", "tms_api_key": "k"}).json()["conversation_id"]
    say = lambda t: client.post(f"/api/eval/conversations/{cid}/messages", json={"text": t}).json()["messages"]
    say("tomorrow morning")
    say("Yes, correct")
    assert client.mock.count("REATTEMPT_SCHEDULED") == 1
    m = client.get("/api/console/metrics", auth=a).json()
    assert m["contacted"] == 1 and m["rescued"] == 1 and m["rescued_pct"] == 100.0
    d = client.get(f"/api/console/conversations/{cid}", auth=a).json()
    assert d["messages"] and d["timeline"] and "tms_key" not in d["conversation"] and "9876500001" not in str(d)


def test_stop_is_silent_and_ops_cannot_message_after(client):
    a = ("ops", "pw-for-tests")
    cid = client.post("/api/eval/conversations", json={"awb": "A1", "tms_api_key": "k"}).json()["conversation_id"]
    r = client.post(f"/api/eval/conversations/{cid}/messages", json={"text": "STOP"}).json()["messages"]
    again = client.post(f"/api/eval/conversations/{cid}/messages", json={"text": "hello?"}).json()["messages"]
    assert again == []
    assert client.post(f"/api/console/conversations/{cid}/reply", json={"text": "hi"}, auth=a).status_code == 409


def test_poller_respects_cap_and_marks_channel(tmpdb, monkeypatch):
    monkeypatch.setenv("TMS_API_KEY", "k")
    monkeypatch.setenv("AUTO_MAX_OPEN", "3")
    items = [{"awb": f"P{i}", "brand": "Zest", "reason_code": "CUSTOMER_NOT_REACHABLE", "customer": {"name": "A B", "phone": f"98000{i:05d}"}, "address": {}} for i in range(10)]

    class Fake:
        def __init__(self, key): pass
        def iter_ndr(self, status="open", per_page=50, start_page=1):
            return iter(items if start_page == 1 else [])
    monkeypatch.setattr(main, "TMS", Fake)
    main._cursor.update(page=1, last=None)
    assert main._poll_once()["started"] == 3
    main._cursor["page"] = 1
    r = main._poll_once()
    assert r["started"] == 0 and "waiting" in r["skipped"]
    with tmpdb.conn() as c:
        assert c.execute("SELECT COUNT(*) FROM conversations WHERE channel='poll'").fetchone()[0] == 3


def test_read_only_judge_login(client, monkeypatch):
    monkeypatch.setenv("JUDGE_USER", "judge")
    monkeypatch.setenv("JUDGE_PASSWORD", "look-only")
    j, a = ("judge", "look-only"), ("ops", "pw-for-tests")
    cid = client.post("/api/eval/conversations", json={"awb": "A1", "tms_api_key": "k"}).json()["conversation_id"]
    assert client.get("/api/console/metrics", auth=j).status_code == 200
    assert client.get(f"/api/console/conversations/{cid}", auth=j).status_code == 200
    assert client.get("/api/console/me", auth=j).json() == {"user": "judge", "role": "viewer"}
    for path in (f"/api/console/conversations/{cid}/takeover", f"/api/console/conversations/{cid}/release", "/api/console/poll"):
        assert client.post(path, auth=j).status_code == 403
    assert client.post(f"/api/console/conversations/{cid}/reply", json={"text": "hi"}, auth=j).status_code == 403
    assert client.post(f"/api/console/conversations/{cid}/takeover", auth=a).status_code == 200
    assert client.get("/api/console/metrics", auth=("judge", "wrong")).status_code == 401


def test_judge_login_off_when_no_password(client, monkeypatch):
    monkeypatch.delenv("JUDGE_PASSWORD", raising=False)
    assert client.get("/api/console/metrics", auth=("judge", "")).status_code == 401


def test_selftest_tenant_retries_then_falls_back_to_saved_key(tmp_path, monkeypatch):
    from app import selftest
    monkeypatch.delenv("SELFTEST_TMS_KEY", raising=False)
    kf, calls = tmp_path / "t.key", []

    def flaky(url, **kw):
        calls.append(1)
        return httpx.Response(500 if len(calls) < 3 else 200, json={"api_key": "K1"}, request=httpx.Request("POST", url))

    def down(url, **kw):
        return httpx.Response(500, request=httpx.Request("POST", url))

    assert selftest._tenant(post=flaky, sleep=lambda s: None, key_file=kf) == ("K1", "fresh sandbox tenant")
    assert len(calls) == 3 and kf.read_text() == "K1"
    key, how = selftest._tenant(post=down, sleep=lambda s: None, key_file=kf)  # sandbox down: reuse the saved tenant
    assert key == "K1" and "earlier run" in how
    kf.unlink()
    with pytest.raises(RuntimeError, match="SELFTEST_TMS_KEY"):
        selftest._tenant(post=down, sleep=lambda s: None, key_file=kf)
    monkeypatch.setenv("SELFTEST_TMS_KEY", "MINE")
    assert selftest._tenant(post=down, sleep=lambda s: None, key_file=kf)[0] == "MINE"


def test_selftest_day_words_avoid_sunday(tmpdb):
    from app import selftest
    clock.set_now(datetime(2026, 12, 26, 21, 0, tzinfo=clock.IST))  # Saturday: tomorrow is Sunday
    assert selftest._day_words()["en"] == "day after tomorrow"
    clock.set_now(datetime(2026, 12, 22, 12, 0, tzinfo=clock.IST))  # Tuesday
    assert selftest._day_words()["hinglish"] == "kal"


def test_selftest_skips_customers_already_opted_out(tmpdb):
    from app import selftest, db
    db.add_optout(agent.phone_hash("9000000001"), "OLD")

    class FakeTMS:
        def iter_ndr(self, status):
            for i in (1, 2):
                yield {"awb": f"A{i}", "reason_code": "CUSTOMER_NOT_REACHABLE", "customer": {"phone": f"900000000{i}"}}

    got = selftest._pick(FakeTMS(), {"CUSTOMER_NOT_REACHABLE"})["CUSTOMER_NOT_REACHABLE"]
    assert [n["awb"] for n in got] == ["A2"]
