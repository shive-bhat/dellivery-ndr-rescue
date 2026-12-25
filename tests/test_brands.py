"""Per-brand rules: off by default, never able to break the agent."""
import json
import httpx
import pytest

from app import agent, brands, clock
from app.tms import TMS
from app.writes import Writer
from tests.mock_tms import MockTMS
from datetime import datetime


@pytest.fixture(autouse=True)
def _clock():
    clock.set_now(datetime(2026, 12, 22, 12, 0, tzinfo=clock.IST))


def _rig(monkeypatch, tmp_path, cfg, brand):
    f = tmp_path / "b.json"
    f.write_text(json.dumps(cfg))
    monkeypatch.setenv("BRANDS_FILE", str(f))
    brands._cache["path"] = None
    mock = MockTMS()
    tms = TMS("k", "http://tms", client=httpx.Client(transport=httpx.MockTransport(mock.handler)), sleep=lambda s: None, max_retries=2)
    monkeypatch.setattr(agent, "_tms", lambda key: tms)
    monkeypatch.setattr(agent, "_writer", lambda conv: Writer(tms))
    ndr = {"ndr_id": "N", "awb": "A1", "brand": brand, "reason_code": "CUSTOMER_NOT_REACHABLE", "customer": {"name": "Asha Rao", "phone": "9700000001", "preferred_language": "en"}, "address": {"line1": "x", "city": "Pune", "pincode": "411001"}}
    return mock, ndr


def test_no_file_means_defaults():
    brands._cache["path"] = None
    assert brands.get("Anything") == brands.DEFAULTS


def test_bad_file_values_fall_back(monkeypatch, tmp_path):
    monkeypatch.setenv("BRANDS_FILE", str(tmp_path / "missing.json"))
    brands._cache["path"] = None
    assert brands.get("Plum") == brands.DEFAULTS
    f = tmp_path / "b.json"
    f.write_text(json.dumps({"Plum": {"allowed_slots": ["midnight"], "reminder_minutes": -5, "prepaid_offer": "yes"}}))
    monkeypatch.setenv("BRANDS_FILE", str(f))
    brands._cache["path"] = None
    assert brands.get("Plum") == brands.DEFAULTS


def test_slot_limit_asks_again_and_never_writes_a_closed_slot(tmpdb, monkeypatch, tmp_path):
    mock, ndr = _rig(monkeypatch, tmp_path, {"Plum": {"allowed_slots": ["morning", "afternoon"]}}, "Plum")
    cid, _ = agent.start(ndr, "k")
    out = agent.handle(cid, "tomorrow evening")
    assert "morning" in out[0].lower() and "evening" not in out[0].lower().split("slots:")[-1]
    agent.handle(cid, "afternoon")
    agent.handle(cid, "yes")
    assert mock.ship["next_attempt"]["slot"] == "afternoon"


def test_prepaid_not_offered_hands_off(tmpdb, monkeypatch, tmp_path):
    mock, ndr = _rig(monkeypatch, tmp_path, {"Bewakoof": {"prepaid_offer": False}}, "Bewakoof")
    ndr["reason_code"] = "COD_NOT_READY"
    cid, _ = agent.start(ndr, "k")
    agent.handle(cid, "I will pay online")
    agent.handle(cid, "yes")
    assert not [p for p in mock.posts if p[0] == "payment-mode"]
    assert tmpdb.get_conv(cid)["state"] == "handoff"


def test_display_name_in_opening(tmpdb, monkeypatch, tmp_path):
    _, ndr = _rig(monkeypatch, tmp_path, {"Sugar Cosmetics": {"display_name": "Sugar"}}, "Sugar Cosmetics")
    _, opening = agent.start(ndr, "k")
    assert "Sugar's delivery team" in opening[0] and "Cosmetics" not in opening[0]
