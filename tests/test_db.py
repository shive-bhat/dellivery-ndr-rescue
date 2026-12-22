import threading
from datetime import datetime

from app import clock


def _conv(db, cid="c1", awb="AWB1", **kw):
    db.create_conv(cid, awb, state="collecting", reason="CUSTOMER_NOT_REACHABLE", language="en",
                   phone_hash="h1", tms_key="key1", collected={"x": 1}, **kw)


def test_create_and_get_roundtrips_json_fields(tmpdb):
    _conv(tmpdb)
    c = tmpdb.get_conv("c1")
    assert c["awb"] == "AWB1" and c["collected"] == {"x": 1} and c["state"] == "collecting"
    assert tmpdb.get_conv("nope") is None


def test_update_conv_sets_fields_and_json(tmpdb):
    _conv(tmpdb)
    tmpdb.update_conv("c1", state="confirming", collected={"date": "2026-12-23", "slot": "morning"})
    c = tmpdb.get_conv("c1")
    assert c["state"] == "confirming" and c["collected"]["slot"] == "morning"


def test_messages_ordered_and_incremental(tmpdb):
    _conv(tmpdb)
    a = tmpdb.add_message("c1", "out", "hello")
    tmpdb.add_message("c1", "in", "hi")
    tmpdb.add_message("c1", "human", "agent here")
    all_msgs = tmpdb.get_messages("c1")
    assert [m["direction"] for m in all_msgs] == ["out", "in", "human"]
    assert [m["text"] for m in tmpdb.get_messages("c1", after_id=a)] == ["hi", "agent here"]


def test_message_directions_update_last_timestamps(tmpdb):
    clock.set_now(datetime(2026, 12, 22, 12, 0, tzinfo=clock.IST))
    _conv(tmpdb)
    tmpdb.add_message("c1", "in", "hi")
    assert tmpdb.get_conv("c1")["last_in_ts"] == clock.now().timestamp()
    assert tmpdb.get_conv("c1")["last_out_ts"] is None
    tmpdb.add_message("c1", "out", "hello")
    assert tmpdb.get_conv("c1")["last_out_ts"] == clock.now().timestamp()


def test_unicode_text_survives(tmpdb):
    _conv(tmpdb)
    tmpdb.add_message("c1", "in", "நாளை மாலை வாருங்கள்")
    assert tmpdb.get_messages("c1")[0]["text"] == "நாளை மாலை வாருங்கள்"


def test_timeline_is_per_awb_and_ordered(tmpdb):
    tmpdb.add_timeline("A", "ndr_received", {"reason": "X"})
    tmpdb.add_timeline("B", "ndr_received")
    tmpdb.add_timeline("A", "reattempt_scheduled", {"date": "2026-12-23"})
    tl = tmpdb.get_timeline("A")
    assert [t["kind"] for t in tl] == ["ndr_received", "reattempt_scheduled"]
    assert tl[1]["detail"]["date"] == "2026-12-23"


def test_list_filters_and_hides_secrets(tmpdb):
    _conv(tmpdb, "c1", "A1")
    tmpdb.create_conv("c2", "A2", state="needs_human", reason="ADDRESS_ISSUE", language="ta", customer_name="Asha")
    tmpdb.create_conv("c3", "A3", state="resolved", reason="ADDRESS_ISSUE", language="en", human_takeover=1)
    assert {c["id"] for c in tmpdb.list_convs(state="active")} == {"c1", "c2"}
    assert {c["id"] for c in tmpdb.list_convs(state="human")} == {"c2", "c3"}
    assert [c["id"] for c in tmpdb.list_convs(reason="ADDRESS_ISSUE", language="ta")] == ["c2"]
    assert [c["id"] for c in tmpdb.list_convs(q="Asha")] == ["c2"]
    assert all("tms_key" not in c and "ndr" not in c for c in tmpdb.list_convs())


def test_find_active_conv_scopes_by_tms_key(tmpdb):
    tmpdb.create_conv("c1", "A1", tms_key="k1", state="collecting")
    tmpdb.create_conv("c2", "A1", tms_key="k2", state="collecting")
    assert tmpdb.find_active_conv_for_awb("A1", "k1")["id"] == "c1"
    assert tmpdb.find_active_conv_for_awb("A1", "k2")["id"] == "c2"
    assert tmpdb.find_active_conv_for_awb("ZZ") is None


def test_ledger_ok_is_never_overwritten_by_failed(tmpdb):
    tmpdb.ledger_put("k", "A", "reattempt", {"d": 1}, "ok", {"r": 1})
    tmpdb.ledger_put("k", "A", "reattempt", {"d": 1}, "failed", None)
    row = tmpdb.ledger_get("k")
    assert row["status"] == "ok" and row["response"] == {"r": 1}


def test_ledger_failed_can_be_upgraded_to_ok(tmpdb):
    tmpdb.ledger_put("k", "A", "reattempt", {}, "failed", None)
    tmpdb.ledger_put("k", "A", "reattempt", {}, "ok", {"r": 2})
    assert tmpdb.ledger_get("k")["status"] == "ok"
    assert tmpdb.ledger_get("missing") is None


def test_optout_is_permanent_and_idempotent(tmpdb):
    assert not tmpdb.is_opted_out("h1")
    tmpdb.add_optout("h1", "A")
    tmpdb.add_optout("h1", "B")  # duplicate must not raise
    assert tmpdb.is_opted_out("h1")
    assert not tmpdb.is_opted_out("h2")


def test_optout_ignores_missing_hash(tmpdb):
    tmpdb.add_optout(None, "A")
    assert not tmpdb.is_opted_out(None)


def test_persists_across_connections_and_threads(tmpdb):
    _conv(tmpdb)
    errs = []

    def work(i):
        try:
            tmpdb.add_message("c1", "in", f"m{i}")
        except Exception as e:  # pragma: no cover
            errs.append(e)

    ts = [threading.Thread(target=work, args=(i,)) for i in range(12)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert not errs and len(tmpdb.get_messages("c1")) == 12
