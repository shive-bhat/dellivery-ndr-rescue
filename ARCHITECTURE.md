# Architecture

## Picture
```
 customer chat (/chat) ──┐                             ┌── Ops console (/console) ── takeover, reply, metrics, timeline
 judges' hooks (/api/eval)┼─▶ FastAPI (one worker) ◀────┘            ▲
 TMS poller (every 60 s) ─┘        │                                  │ reads
                                   ▼                                  │
                              agent.handle()  ── nlu (rules first, optional masked LLM) ── dates / pincode / address parsing
                                   │ templates only (i18n: en, hi, hinglish, ta)
                                   ▼
                              writes.Writer ── per-AWB sequence + lock ── idempotency key ── read-back receipts
                                   │
                                   ▼
                              tms.TMS (limiter 30/min, backoff, pagination) ──▶ Dellivery TMS
                                   │
                              SQLite (conversations, messages, timeline, receipts, opt-outs, usage)
 Caddy terminates HTTPS in front; Azure VM, Docker.
```

## One conversation
1. An NDR arrives from the poller (or the judges' hook). `agent.start` stores the conversation with the phone number hashed and masked (never in clear) and sends a templated opening in the customer's language for that NDR reason.
2. Each customer message goes through `nlu.analyze`. Rules decide STOP, abuse, refund asks, injection attempts, yes/no, dates, slots, pincodes and address text. Only a message the rules cannot understand and that has no conflict is shown to the optional LLM, after PII masking, and the model returns flags only.
3. The agent collects what is missing, then **confirms back** in the customer's language. Nothing is written to the TMS until the customer says yes to that exact summary.
4. `Writer` performs the write (below), records a receipt and a timeline row, and the agent replies from a template.
5. No reply: one reminder, then the conversation goes to ops with a generated summary of where it stopped.

## Data model (SQLite, WAL)
`conversations` (state, reason, language, outcome, collected fields, masked phone, hashed phone, channel poll/web/eval) · `messages` · `timeline` (per AWB, what happened in order) · `receipts` (every write attempt, sequence number, idempotency key, status, read-back) · `writes` (idempotency ledger) · `awb_seq` · `optouts` (hashed phone, permanent) · `llm_usage` (tokens and cost).

## Why the write path looks the way it does
What was measured on the TMS sandbox (details in `docs/tms_findings.md`): it sometimes returns 500 for a write that succeeded; the same idempotency key replays the first answer, but it keys on the header alone and ignores the body; a write with no key creates a duplicate timeline row; and it does **not** enforce terminal states (a re-attempt after RTO succeeds). So:
- The key is a hash of the AWB, action, key fields and a generation counter, so a changed request never replays an old answer.
- The transport never retries a POST by itself. After any failure `Writer` reads the shipment back; it resends (same key, at most 4 attempts) only if the write did not land.
- A 2xx with no visible effect is `unconfirmed`: not resent, handed to a human.
- A per-shipment sequence number is taken before waiting for the lock so two near-simultaneous customer messages are applied in arrival order.
- RTO and opt-out are terminal in our own guard, because the TMS will not protect us.
- One uvicorn worker, because those locks are in memory. At pilot scale that is enough; at larger scale they become row locks in the database.

## Safety
Templates for every customer reply, none containing refund, discount or compensation wording. STOP is matched by explicit phrases only (so "bus stop" and "don't stop the delivery" do not opt out) and means silence forever, enforced at every send and in the console reply endpoint. Abuse closes politely with no write. Two different actions in one message means ask, never act. The address and pincode that go to the TMS are extracted locally from the raw text, never from a model. A five-digit pincode is never written. The console is behind a login with no default password; CORS is not opened.

## Trade-offs
- **Rules first, LLM last.** Cheap (the target is under INR 10 per rescue), fast and auditable, but needs tuning for new phrasing; the held-out set measures that gap honestly.
- **Templates, not generated replies.** The agent cannot promise anything it should not, at the cost of a stiffer tone. Hindi and Tamil wording should be reviewed by a native speaker.
- **Polling over webhook.** The webhook is known to drop events; the poller is the source of truth and the webhook only speeds things up.
- **Hand off over guess.** A wrong write costs a courier trip; a hand-off costs a minute of an agent's time. The metrics show both separately.
- **City on address changes is a heuristic.** The TMS record keeps the old city; the agent keeps it within the same postal region, otherwise uses a named city or the last place name, and shows the city in the confirmation so the customer can correct it.

## Known gaps
Languages other than English, Hinglish, Hindi and Tamil hand off instead of replying. WhatsApp Business is simulated by the web chat. Per-brand rules are optional (`BRANDS_FILE`). A customer can still change a booked slot (it becomes a new, separately keyed write), but a confirmed return or an opt-out is final in our guard and any change goes to ops.
