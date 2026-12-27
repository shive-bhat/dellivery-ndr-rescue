"""SQLite persistence. One short-lived connection per call (WAL mode) so it is safe across threads."""
import json
import os
import sqlite3
import threading
from contextlib import contextmanager

from . import clock, config

SCHEMA = """
CREATE TABLE IF NOT EXISTS conversations (
  id TEXT PRIMARY KEY,
  awb TEXT NOT NULL,
  tms_key TEXT,
  brand TEXT,
  reason TEXT,
  language TEXT,
  customer_name TEXT,
  phone_masked TEXT,
  phone_hash TEXT,
  channel TEXT DEFAULT 'web',
  state TEXT,
  collected TEXT DEFAULT '{}',
  ndr TEXT DEFAULT '{}',
  human_takeover INTEGER DEFAULT 0,
  reminder_sent INTEGER DEFAULT 0,
  outcome TEXT,
  created_at TEXT,
  updated_at TEXT,
  resolved_at TEXT,
  last_out_ts REAL,
  last_in_ts REAL
);
CREATE INDEX IF NOT EXISTS idx_conv_awb ON conversations(awb);
CREATE TABLE IF NOT EXISTS messages (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  conv_id TEXT NOT NULL,
  direction TEXT NOT NULL,          -- in | out | human | system
  text TEXT,
  created_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_msg_conv ON messages(conv_id);
CREATE TABLE IF NOT EXISTS timeline (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  awb TEXT NOT NULL,
  conv_id TEXT,
  kind TEXT NOT NULL,
  detail TEXT,
  created_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_tl_awb ON timeline(awb);
CREATE TABLE IF NOT EXISTS writes (
  idem_key TEXT PRIMARY KEY,
  awb TEXT, action TEXT, payload TEXT,
  status TEXT, response TEXT, created_at TEXT
);
CREATE TABLE IF NOT EXISTS awb_seq (awb TEXT PRIMARY KEY, last INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS receipts (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  awb TEXT NOT NULL, conv_id TEXT, action TEXT NOT NULL, seq INTEGER NOT NULL,
  idem_key TEXT, payload TEXT, status TEXT NOT NULL DEFAULT 'started',
  attempts INTEGER DEFAULT 0, readback TEXT, error TEXT, created_at TEXT, finished_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_rc_awb ON receipts(awb);
CREATE TABLE IF NOT EXISTS optouts (
  phone_hash TEXT PRIMARY KEY, awb TEXT, created_at TEXT
);
CREATE TABLE IF NOT EXISTS llm_usage (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  conv_id TEXT, tokens_in INTEGER, tokens_out INTEGER, cost_usd REAL, created_at TEXT
);
"""

_initialised: set[str] = set()
_init_lock = threading.Lock()


@contextmanager
def conn():
    path = config.db_path()
    d = os.path.dirname(path)
    if d:
        os.makedirs(d, exist_ok=True)
    c = sqlite3.connect(path, timeout=30)
    c.row_factory = sqlite3.Row
    if path not in _initialised:
        # first connection to a new file: one thread sets it up, the others wait,
        # because switching to WAL while another connection does the same can fail with "database is locked"
        with _init_lock:
            if path not in _initialised:
                c.execute("PRAGMA journal_mode=WAL")
                c.executescript(SCHEMA)
                _initialised.add(path)
    try:
        yield c
        c.commit()
    finally:
        c.close()


def reset_init_cache() -> None:
    _initialised.clear()


def row(r):
    return dict(r) if r is not None else None


def jl(s, default=None):
    try:
        return json.loads(s) if s else (default if default is not None else {})
    except Exception:
        return default if default is not None else {}


# ---------- timeline / messages ----------
def add_timeline(awb: str, kind: str, detail: dict | None = None, conv_id: str | None = None) -> None:
    with conn() as c:
        c.execute(
            "INSERT INTO timeline(awb,conv_id,kind,detail,created_at) VALUES (?,?,?,?,?)",
            (awb, conv_id, kind, json.dumps(detail or {}, ensure_ascii=False), clock.now_iso()),
        )


def get_timeline(awb: str) -> list[dict]:
    with conn() as c:
        rs = c.execute("SELECT * FROM timeline WHERE awb=? ORDER BY id", (awb,)).fetchall()
    out = []
    for r in rs:
        d = dict(r)
        d["detail"] = jl(d["detail"])
        out.append(d)
    return out


def add_message(conv_id: str, direction: str, text: str) -> int:
    with conn() as c:
        cur = c.execute(
            "INSERT INTO messages(conv_id,direction,text,created_at) VALUES (?,?,?,?)",
            (conv_id, direction, text, clock.now_iso()),
        )
        mid = cur.lastrowid
        if direction in ("out", "human"):
            c.execute("UPDATE conversations SET last_out_ts=?, updated_at=? WHERE id=?", (clock.now().timestamp(), clock.now_iso(), conv_id))
        elif direction == "in":
            c.execute("UPDATE conversations SET last_in_ts=?, updated_at=? WHERE id=?", (clock.now().timestamp(), clock.now_iso(), conv_id))
    return mid


def get_messages(conv_id: str, after_id: int = 0) -> list[dict]:
    with conn() as c:
        rs = c.execute("SELECT * FROM messages WHERE conv_id=? AND id>? ORDER BY id", (conv_id, after_id)).fetchall()
    return [dict(r) for r in rs]


# ---------- conversations ----------
def create_conv(conv_id: str, awb: str, **fields) -> None:
    """Insert a conversation row. collected/ndr may be dicts."""
    for k in ("collected", "ndr"):
        if k in fields and not isinstance(fields[k], str):
            fields[k] = json.dumps(fields[k], ensure_ascii=False)
    fields.setdefault("created_at", clock.now_iso())
    fields["updated_at"] = fields["created_at"]
    cols = ["id", "awb", *fields]
    with conn() as c:
        c.execute(
            f"INSERT INTO conversations({', '.join(cols)}) VALUES ({', '.join('?' for _ in cols)})",
            (conv_id, awb, *fields.values()),
        )


def get_conv(conv_id: str) -> dict | None:
    with conn() as c:
        r = c.execute("SELECT * FROM conversations WHERE id=?", (conv_id,)).fetchone()
    d = row(r)
    if d:
        d["collected"] = jl(d["collected"])
        d["ndr"] = jl(d["ndr"])
    return d


def update_conv(conv_id: str, **fields) -> None:
    if not fields:
        return
    for k in ("collected", "ndr"):
        if k in fields and not isinstance(fields[k], str):
            fields[k] = json.dumps(fields[k], ensure_ascii=False)
    fields["updated_at"] = clock.now_iso()
    cols = ", ".join(f"{k}=?" for k in fields)
    with conn() as c:
        c.execute(f"UPDATE conversations SET {cols} WHERE id=?", (*fields.values(), conv_id))


def find_active_conv_for_awb(awb: str, tms_key: str | None = None) -> dict | None:
    with conn() as c:
        if tms_key:
            r = c.execute("SELECT * FROM conversations WHERE awb=? AND tms_key=? ORDER BY created_at DESC LIMIT 1", (awb, tms_key)).fetchone()
        else:
            r = c.execute("SELECT * FROM conversations WHERE awb=? ORDER BY created_at DESC LIMIT 1", (awb,)).fetchone()
    d = row(r)
    if d:
        d["collected"] = jl(d["collected"])
        d["ndr"] = jl(d["ndr"])
    return d


def list_convs(state: str | None = None, reason: str | None = None, language: str | None = None, q: str | None = None, limit: int = 200) -> list[dict]:
    sql, args = "SELECT * FROM conversations WHERE 1=1", []
    if state == "active":
        sql += " AND state IN ('opened','collecting','confirming')"
    elif state == "human":
        sql += " AND (human_takeover=1 OR state='handoff')"
    elif state == "done":
        sql += " AND state IN ('done','closed')"
    elif state:
        sql += " AND state=?"
        args.append(state)
    if reason:
        sql += " AND reason=?"
        args.append(reason)
    if language:
        sql += " AND language=?"
        args.append(language)
    if q:
        sql += " AND (awb LIKE ? OR customer_name LIKE ?)"
        args += [f"%{q}%", f"%{q}%"]
    sql += " ORDER BY updated_at DESC LIMIT ?"
    args.append(limit)
    with conn() as c:
        rs = c.execute(sql, args).fetchall()
    out = []
    for r in rs:
        d = dict(r)
        d.pop("tms_key", None)
        d["collected"] = jl(d["collected"])
        d.pop("ndr", None)
        out.append(d)
    return out


# ---------- write ledger / optouts / usage ----------
def ledger_get(key: str) -> dict | None:
    with conn() as c:
        r = c.execute("SELECT * FROM writes WHERE idem_key=?", (key,)).fetchone()
    d = row(r)
    if d:
        d["response"] = jl(d["response"])
    return d


def ledger_put(key: str, awb: str, action: str, payload: dict, status: str, response: dict | None) -> None:
    with conn() as c:
        c.execute(
            # A later "failed" record must never overwrite a confirmed "ok" one.
            "INSERT INTO writes(idem_key,awb,action,payload,status,response,created_at) VALUES (?,?,?,?,?,?,?) "
            "ON CONFLICT(idem_key) DO UPDATE SET status=excluded.status, response=excluded.response, created_at=excluded.created_at "
            "WHERE writes.status != 'ok'",
            (key, awb, action, json.dumps(payload, ensure_ascii=False), status, json.dumps(response or {}, ensure_ascii=False), clock.now_iso()),
        )


def is_opted_out(phone_hash: str | None) -> bool:
    if not phone_hash:
        return False
    with conn() as c:
        return c.execute("SELECT 1 FROM optouts WHERE phone_hash=?", (phone_hash,)).fetchone() is not None


def add_optout(phone_hash: str | None, awb: str) -> None:
    if not phone_hash:
        return
    with conn() as c:
        c.execute("INSERT OR IGNORE INTO optouts(phone_hash,awb,created_at) VALUES (?,?,?)", (phone_hash, awb, clock.now_iso()))


def add_usage(conv_id: str | None, tin: int, tout: int, cost: float) -> None:
    with conn() as c:
        c.execute("INSERT INTO llm_usage(conv_id,tokens_in,tokens_out,cost_usd,created_at) VALUES (?,?,?,?,?)", (conv_id, tin, tout, cost, clock.now_iso()))


# ---------- write receipts / sequencing ----------
# Receipt statuses that mean "the TMS now reflects this action".
OK_STATUSES = ("ok", "landed", "landed_unverified", "already_in_state", "deduped", "unconfirmed")


def next_seq(awb: str) -> int:
    """Strictly increasing per-AWB sequence number (atomic)."""
    with conn() as c:
        return c.execute(
            "INSERT INTO awb_seq(awb,last) VALUES (?,1) ON CONFLICT(awb) DO UPDATE SET last=last+1 RETURNING last", (awb,)
        ).fetchone()[0]


def add_receipt(awb: str, conv_id: str | None, action: str, seq: int, idem: str, payload: dict) -> int:
    with conn() as c:
        cur = c.execute(
            "INSERT INTO receipts(awb,conv_id,action,seq,idem_key,payload,created_at) VALUES (?,?,?,?,?,?,?)",
            (awb, conv_id, action, seq, idem, json.dumps(payload, ensure_ascii=False), clock.now_iso()),
        )
        return cur.lastrowid


def update_receipt(rid: int, **fields) -> None:
    if "readback" in fields and not isinstance(fields["readback"], str):
        fields["readback"] = json.dumps(fields["readback"], ensure_ascii=False, default=str)
    if "status" in fields and fields["status"] != "started":
        fields.setdefault("finished_at", clock.now_iso())
    cols = ", ".join(f"{k}=?" for k in fields)
    with conn() as c:
        c.execute(f"UPDATE receipts SET {cols} WHERE id=?", (*fields.values(), rid))


def get_receipts(awb: str) -> list[dict]:
    with conn() as c:
        rs = c.execute("SELECT * FROM receipts WHERE awb=? ORDER BY id", (awb,)).fetchall()
    out = []
    for r in rs:
        d = dict(r)
        d["payload"] = jl(d["payload"])
        d["readback"] = jl(d["readback"])
        out.append(d)
    return out


def _ok_clause() -> str:
    return "status IN (%s)" % ",".join("'%s'" % s for s in OK_STATUSES)


def ok_count(awb: str, action: str) -> int:
    with conn() as c:
        return c.execute(f"SELECT COUNT(*) FROM receipts WHERE awb=? AND action=? AND {_ok_clause()}", (awb, action)).fetchone()[0]


def newer_ok_exists(awb: str, action: str, seq: int) -> bool:
    with conn() as c:
        return c.execute(f"SELECT 1 FROM receipts WHERE awb=? AND action=? AND seq>? AND {_ok_clause()}", (awb, action, seq)).fetchone() is not None


def terminal_done(awb: str) -> str | None:
    """'rto' or 'opt-out' if one already succeeded for this shipment, else None."""
    with conn() as c:
        r = c.execute(f"SELECT action FROM receipts WHERE awb=? AND action IN ('rto','opt-out') AND {_ok_clause()} LIMIT 1", (awb,)).fetchone()
    return r[0] if r else None


def last_ok_payload(awb: str, action: str) -> dict | None:
    with conn() as c:
        r = c.execute(f"SELECT payload FROM receipts WHERE awb=? AND action=? AND {_ok_clause()} ORDER BY seq DESC LIMIT 1", (awb, action)).fetchone()
    return jl(r[0]) if r else None
