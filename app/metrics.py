"""Console numbers. Definitions are written next to each figure so the walkthrough can defend them."""
import statistics
from datetime import datetime

from . import config, db

RESCUED = ("rescued_reattempt", "rescued_address", "rescued_prepaid")
CLOSED_BY_BOT = RESCUED + ("rto", "opted_out", "closed_abuse")


def compute() -> dict:
    with db.conn() as c:
        convs = [dict(r) for r in c.execute("SELECT id, state, outcome, created_at, resolved_at, reason, language, channel, last_in_ts FROM conversations").fetchall()]
        sent = c.execute("SELECT COUNT(*) FROM messages WHERE direction='out'").fetchone()[0]
        llm = c.execute("SELECT COALESCE(SUM(cost_usd),0), COALESCE(SUM(tokens_in),0), COALESCE(SUM(tokens_out),0) FROM llm_usage").fetchone()
    contacted = [x for x in convs if x["outcome"] != "opted_out_earlier"]
    rescued = [x for x in contacted if x["outcome"] in RESCUED]
    by_outcome: dict[str, int] = {}
    for x in contacted:
        by_outcome[x["outcome"] or ("handed_off" if x["state"] == "handoff" else "in_progress")] = by_outcome.get(x["outcome"] or ("handed_off" if x["state"] == "handoff" else "in_progress"), 0) + 1
    mins = []
    for x in rescued:
        if x["resolved_at"] and x["created_at"]:
            mins.append((datetime.fromisoformat(x["resolved_at"]) - datetime.fromisoformat(x["created_at"])).total_seconds() / 60)
    llm_inr = llm[0] * config.usd_inr()
    msg_inr = sent * config.msg_cost_inr()
    total = llm_inr + msg_inr
    replied = [x for x in contacted if x["last_in_ts"]]
    return {
        "contacted": len(contacted),
        "customer_replied": len(replied),
        "awaiting_reply": len(contacted) - len(replied),
        "rescued_pct_of_replied": round(100 * len(rescued) / len(replied), 1) if replied else 0.0,
        "by_channel": {ch: sum(1 for x in contacted if x["channel"] == ch) for ch in {x["channel"] for x in contacted}},
        "resolved": sum(1 for x in contacted if x["outcome"] in CLOSED_BY_BOT),
        "rescued": len(rescued),
        "rescued_pct": round(100 * len(rescued) / len(contacted), 1) if contacted else 0.0,
        "median_minutes_to_resolve": round(statistics.median(mins), 1) if mins else None,
        "handed_to_ops": sum(1 for x in contacted if x["state"] == "handoff"),
        "by_outcome": by_outcome,
        "messages_sent": sent,
        "cost": {"llm_inr": round(llm_inr, 2), "messages_inr": round(msg_inr, 2), "assumed_inr_per_message": config.msg_cost_inr(),
                 "inr_per_rescue": round(total / len(rescued), 2) if rescued else None, "target_inr_per_rescue": 10, "llm_tokens": [llm[1], llm[2]]},
        "definitions": {
            "contacted": "conversations where we sent at least one message (customers already opted out are never contacted)",
            "resolved": "closed without a person: re-attempt booked, address fixed, switched to prepaid, return confirmed, opted out, or closed after abuse",
            "rescued": "re-attempt booked, address fixed or switched to prepaid: the shipment goes out again instead of returning",
            "rescued_pct": "rescued / contacted. Unanswered conversations count against it on purpose: a message nobody answers is not a rescue",
            "rescued_pct_of_replied": "rescued / conversations where the customer wrote back: the quality of the conversation itself",
            "median_minutes_to_resolve": "median minutes from the first message to the confirmed write, rescued conversations only",
            "inr_per_rescue": "(model cost + assumed per-message cost) / rescues. Every message sent counts, so while many contacts have not answered yet this is high; the 300-sample replay on the Proof page shows the cost when customers answer as in the pilot",
        },
    }
