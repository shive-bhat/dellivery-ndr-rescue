"""Per-brand rules (G2). A JSON file maps brand name -> overrides on top of the defaults; with no file every brand behaves the same.
BRANDS_FILE points at the file. Unknown keys are ignored, bad values fall back to the defaults, so a typo in a brand file cannot break the agent."""
import json
import os

DEFAULTS = {"display_name": None, "reminder_minutes": None, "allowed_slots": ["morning", "afternoon", "evening"], "prepaid_offer": True}
_cache: dict = {"path": None, "data": {}}


def _load() -> dict:
    path = os.environ.get("BRANDS_FILE", "")
    if path != _cache["path"]:
        data = {}
        if path:
            try:
                data = json.load(open(path, encoding="utf-8"))
            except (OSError, ValueError):
                data = {}
        _cache.update(path=path, data=data if isinstance(data, dict) else {})
    return _cache["data"]


def get(brand: str | None) -> dict:
    cfg = dict(DEFAULTS)
    over = _load().get(brand or "", {})
    if isinstance(over, dict):
        if isinstance(over.get("display_name"), str) and over["display_name"].strip():
            cfg["display_name"] = over["display_name"].strip()
        if isinstance(over.get("reminder_minutes"), (int, float)) and over["reminder_minutes"] > 0:
            cfg["reminder_minutes"] = float(over["reminder_minutes"])
        slots = over.get("allowed_slots")
        if isinstance(slots, list) and slots and all(x in DEFAULTS["allowed_slots"] for x in slots):
            cfg["allowed_slots"] = list(slots)
        if isinstance(over.get("prepaid_offer"), bool):
            cfg["prepaid_offer"] = over["prepaid_offer"]
    return cfg
