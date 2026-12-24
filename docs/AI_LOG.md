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

## 23 Dec (continued) - understanding customer messages
- AI rewrote `app/nlu.py` around the new date engine. Rules decide STOP, abuse, refund asks and conflicts; the optional LLM only fills gaps on masked text.
- Design choice I made: two different actions in one message ("tomorrow evening and change my address") means ask, never act. "Bus stop" and "don't stop the delivery" are not opt-outs.
- Honest numbers: 81/81 on my own probe set (written first, parser tuned to it, so it proves little). On 31 fresh messages the first run was 28/31 (90%). The 3 misses (bare "23rd", "do not return it", "your manager") were fixed and are now regression tests. The next unseen set will say whether 90% holds.

## 24 Dec - the conversation agent
- AI wrote `app/agent.py` (open -> collect -> confirm back -> write -> done) on top of the date engine, NLU and write layer. I set the rules: customer text is templates only; a write happens only after the customer says YES to a confirmation; two requests in one message means ask one at a time; a 5-digit pincode is never written; STOP means silence afterwards.
- Replaying the 300 pilot conversations against a mock TMS: first run 88/300, and the causes were mostly my own test (one phone number and one AWB shared by all samples, so opt-out and RTO from earlier samples correctly blocked later ones). Then real bugs: landmark text leaking into line 1, a landmark regex that swallowed the whole message, the first address message being thrown away when its pincode had 5 digits, rude-but-not-profane messages not closing politely, "stop bhejna band karo" not recognised as STOP. Now 300/300.
- Caveat: those samples are template-generated (140 unique customer turns across 499), so 300/300 shows the plumbing works, not that we generalise. The unseen-message score is the honest one (90% on the first fresh set).
- Reworded the "I can't give refunds" template so it contains none of the words refund/discount/compensation: a keyword checker could mistake it for a promise.
