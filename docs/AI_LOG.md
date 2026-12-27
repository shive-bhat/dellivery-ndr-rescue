# AI usage log

**How it was built.** This project was built with Claude (Anthropic's AI assistant, used in a chat and coding-agent setup) as the coding assistant. Claude was used for planning, writing code and tests, and drafting documents. The goal, scope, hosting (Azure VM), console password and approval of changes came from me. I also deployed the app to the VM, ran the live self-test there and reported the results back. This log was drafted from that work.

**About the test sets.** Every conversation set under `evals/` was written by the AI assistant, not collected from real customers. "Unseen" means unseen by the agent's rules at the time, not independent of whoever wrote both the sets and the rules. The honest numbers are the first runs, before any fix.

## 22 Dec
- Architecture and day-by-day commit plan drafted.
- Public repositories for the same brief were looked at for inspiration (nothing copied). Used only to decide what to build and what to prove.
- Language parser drafted and tested on 81 messages written for the purpose. "bus stop" was read as STOP and a Hinglish opt-out was missed; both fixed.
- IST clock, database layer, PII masker and TMS client written. Tests showed the database layer lacked a conversation insert and could overwrite a successful write record with a failed one; both fixed.

## 23 Dec: write path
- Write path written (per-shipment lock, sequence numbers, read-back, receipts) with a fault-injecting mock TMS. A design flaw was found: the transport retried the POST blindly, so a TMS that ignores the idempotency key could double-book before any read-back. Every failed attempt is now followed by a state read-back before any resend.

## 23 Dec: date engine
- `app/dates.py` was written (4 pm is afternoon, "day after tomorrow" must not match "tomorrow", two dates means ask, never guess).
- Tests caught two mistakes: a Sunday test used a date outside the +3 window, and a bare "day after" was not recognised. Both fixed.

## 23 Dec: understanding customer messages
- `app/nlu.py` was rewritten around the date engine. Rules decide STOP, abuse, refund asks and conflicts; the optional LLM only fills gaps on masked text and is off in the deployment.
- Design rule: two different actions in one message ("tomorrow evening and change my address") means ask, never act. "Bus stop" and "don't stop the delivery" are not opt-outs.
- Numbers: 81/81 on the first probe set (written first, parser tuned to it, so it proves little). On 31 fresh messages the first run was 28/31. The 3 misses were fixed and are now regression tests.

## 24 Dec: the conversation agent
- `app/agent.py` was written (open, collect, confirm back, write, done). Rules it was built to: customer text is templates only; a write happens only after the customer confirms; two requests in one message means ask one at a time; a 5-digit pincode is never written; STOP means silence afterwards.
- Replaying the 300 pilot conversations against a mock TMS: first run 88/300. Most causes were in the test itself (one phone number and one AWB shared by all samples, so earlier opt-outs correctly blocked later ones). Then real bugs: landmark text leaking into line 1, a landmark regex that swallowed the whole message, the first address message being discarded when its pincode had 5 digits, rude-but-not-profane messages not closing politely, "stop bhejna band karo" not recognised. Now 300/300.
- Caveat: those samples are template-generated (140 unique customer turns across 499), so 300/300 shows the plumbing works, not that the agent generalises.
- The "I can't give refunds" template was reworded to avoid the words refund, discount and compensation, because a keyword checker could mistake it for a promise.

## 25 Dec: held-out set, self-test, poller
- 68 new customer conversations were written (`evals/heldout.py`): typos, emoji, "bus stop" vs STOP, two requests in one message, prompt injection, refund bait, an unsupported language, unserviceable pincode, out-of-window and Sunday dates. They were written after the agent and not used to tune it at first.
- First run before any fix: 64/68 correct, 4 safe hand-offs, 0 wrong actions. One was a real bug (a house number like "22/3" read as the date 22 March), three were test mistakes (the agent asks for a landmark and the test's "yes" answered that). Two more real problems: preambles like "mera pata:" kept in the address, and the TMS city staying the old one. Fixed.
- After fixes: 68/68 acceptable, 0 wrong actions, the exact wanted write in 45 of the 50 cases that wanted one. "Wrong action" and "did the right write" are reported separately.
- `/selftest` runs the judges' flow (4 languages, address trap, prepaid, return, STOP, refund bait) against a new sandbox tenant and reads the TMS afterwards. The first version of the address check would have passed without any write happening; it was strengthened.
- A poller bug was found on the VM (I ran it and reported the console numbers): it opened a conversation for the whole backlog (800 in 15 minutes). It is now capped (`AUTO_MAX_OPEN`) and tagged channel=poll.

## 25 Dec: frozen sets (honest first-run numbers)
- Frozen set 1 (`evals/frozen.py`, 76 conversations), run once before any fix: 73 acceptable, 1 safe hand-off, **2 wrong actions**, the exact wanted write in 40 of 55. Wrong actions: "I already got a refund from the seller, don't send" opted the customer out; "I want to pay by card at the door" switched the order to prepaid. Hand-off: "Can I pay with Google Pay instead?" (wallets were unknown).
- Rule for fixing: never edit against a frozen case; each fix is written against new look-alike cases in `evals/tuning.py`.
- Frozen set 2 (55 more, written after those fixes, run once): 51 acceptable, 2 safe hand-offs, **2 wrong actions** ("before noon" booked as afternoon; "don't stop calling me till you deliver it" opted the customer out). Fixed against new look-alikes.
- Reading: each fresh set found about two wrong actions in 55 to 76 conversations before fixes, and none after. Frozen sets are no longer clean tests after fixing, so the first-run numbers are the honest ones. All sets run in the test suite and must stay at zero wrong actions.

## 25 Dec (late): scoring items
- Per-brand config was added (off by default; bad config falls back to defaults so a typo cannot stop customer messages) with a read-only judge login. The Hindi and Tamil wording of the new slot message still needs a native speaker's read.
- The cost replay was written on the existing sample-test helpers. The rupee-per-message prices are assumptions and are labelled as such.

## 26 Dec: UI, self-test, resilience
- The pages were designed (shared style, a public `/proof` page generated from the real eval runs, a simulated in-browser call).
- The self-test failed on the live site (results pasted back by me): the sandbox's tenant call was down for a while (retry and fallback added), then 4 of 9 failed. Both causes were in the test script, not the agent: it said "tomorrow" on a Saturday (Sunday deliveries are refused), and opt-outs from earlier runs silenced the STOP customer. The script now avoids Sunday words and skips customers opted out earlier. The agent behaved correctly both times.
- Crash, restart, double-tap and 25-at-once tests were written (`tests/test_resilience.py`). They passed on the first run, and the first assertion in the crash test shows the write landed before the restart.
- Frozen set 3 (63 conversations), run once before fixes: 61 acceptable, **2 wrong actions** (a past time like "came at 3pm" taken as a request; "no more calls, message is fine" taken as an opt-out). Fixed generically, with ranges, corrections and "wrong number" handled.

## 26 to 27 Dec: outbound voice call, frozen set 4
- An optional outbound Twilio voice call was added to the ops console (off unless configured; signed webhooks; same agent; see `docs/voice.md`). A live attempt on 27 Dec failed at Twilio: a limited trial account only accepts calls that use Twilio's own template webhooks, so our call request was refused with HTTP 400. The call path is therefore unit-tested but not seen working on a phone.
- Frozen set 4 (61 conversations, written before the agent was run on it). First run on our agent: **1 wrong action** ("maybe pay online" + "yes" switched the order to prepaid). The miss was fixed generically (a hedged message such as "maybe" or "not sure" is never acted on) against new look-alike cases. All sets were written by the same AI assistant as the code, so they are regression checks, not an outside benchmark.
