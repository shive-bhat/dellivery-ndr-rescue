# AI usage log

Tools: Claude (chat and code agent) for planning, drafting and testing. Every module is reviewed and understood by me before submission.

| Date | What AI did | What I checked or changed |
|---|---|---|
| 22 Dec | Planned the architecture and day-by-day commits | Chose scope and what to leave out |
| 22 Dec | Surveyed public repos for the same brief to find weaknesses to avoid (no code copied) | Decided to build everything from scratch |
| 22 Dec | Drafted the language parser and tested it on 81 tricky messages | Parser mishandled "bus stop" as STOP and missed Hinglish opt-out; both listed as fixes |
| 22 Dec | Wrote the IST clock, database layer, PII masker and TMS client | Added tests; found the database layer lacked a conversation insert and could overwrite a successful write record with a failed one; fixed both |
| 23 Dec | Wrote the write path (per-shipment lock, sequence numbers, read-back, receipts) and a fault-injecting mock TMS | Tests exposed a design flaw: the transport retried the POST blindly, so a TMS that ignores Idempotency-Key would be double-booked before any read-back. I changed it so every failed attempt is followed by a state read-back before any resend |


## 23 Dec (continued) - date engine
- AI drafted `app/dates.py`; I reviewed the rules (4 pm is afternoon, "day after tomorrow" must not match "tomorrow", two dates = ask, never guess).
- Tests caught two mistakes: my Sunday test used a date outside the +3 window, and a bare "day after" was not recognised. Both fixed.
