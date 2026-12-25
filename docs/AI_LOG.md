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

## 25 Dec - held-out set, self-test, poller
- The 300 pilot conversations are template-generated, so I had the AI help write 68 NEW customer conversations by hand (`evals/heldout.py`): typos, emoji, "bus stop" vs STOP, two requests in one message, prompt-injection, refund bait, Kannada (unsupported), unserviceable pincode, out-of-window and Sunday dates. They were written after the agent and not used to tune it.
- First run, before any fix: 64/68 correct, 4 safe hand-offs, 0 wrong actions. Of the four, one was a real bug (a house number like "22/3" was read as the date 22 March, so the agent thought there were two requests) and three were my test's fault (the agent asks for a landmark and my "yes" answered that question, not the confirmation). Two more real problems showed up in the confirmation text: preambles like "mera pata:" were kept in the address, and the TMS city stayed as the old one (Pune for a Jaipur address). Fixed all three: house-number date guard, generic preamble strip, city guess (same postal region keeps city; else known city in the text; else last place name; the customer sees the city in the confirmation and can correct it).
- After fixes: 68/68 acceptable, 0 wrong actions, and it made the exact wanted write in 45 of the 50 cases where a write was wanted (the other 5 safely did nothing). I report "wrong action" and "did the right write" separately: an agent that never acts has 0 wrong actions and is useless.
- /selftest: runs the judges' flow (4 languages, address trap, prepaid, return, STOP, refund bait) through the live agent against a brand-new sandbox tenant and reads the TMS afterwards. 9/9 live. My first version of the address check would have passed without any write happening; strengthened it to require the new address on the TMS.
- Poller bug found on the VM: it opened a conversation for the whole backlog (800 in 15 min) and the console numbers became meaningless. Now capped (AUTO_MAX_OPEN) and tagged channel=poll; metrics show rescued % of contacted AND of customers who replied.

## 26 Dec - frozen set (honest number before fixing)
- Wrote `evals/frozen.py`: 76 new hand-written customer conversations, run ONCE before any fix. Result: 73 acceptable, 1 safe hand-off, **2 wrong actions**, and the exact wanted write in 40 of 55 cases that wanted one (15 safely did nothing). This is the number to quote, not the 100% on the earlier set, which I had already fixed against.
- The two wrong actions: (1) "I already got a refund from the seller, don't send" was read as "stop sending me messages" and opted the customer out for good: "don't send" needs an object that is a message. (2) "I want to pay by card at the door" switched the order to prepaid; the customer asked to pay on delivery. The hand-off: "Can I pay with Google Pay instead?" (wallet names were not known).
- Rule for fixing: never edit against a frozen case. Each fix is written against NEW look-alike cases in `evals/tuning.py`.
- Fixes for set 1 were written against new look-alike cases (`evals/tuning.py`): "don't send" now needs a message as its object ("don't send it" is about the parcel), "pay at the door" is never read as prepaid, wallet names (PhonePe, Paytm, GPay) count as online payment, "tonight"/"this evening", Hindi and Tamil weekday spellings, "not home tomorrow, come Thursday" and "X instead of Y" now drop the day that was refused, "after 3 days".
- **Frozen set 2** (55 more conversations, written after those fixes, run once): 51 acceptable, 2 safe hand-offs, **2 wrong actions** again, and the exact wanted write in 29 of 39. The wrong actions: "before noon" was booked as afternoon ("noon" matched the afternoon word), and "don't stop calling me till you deliver it" opted the customer out because "stop calling" matched. Fixed against new look-alikes: "before noon/lunch" is morning, "don't/never stop ..." is removed before checking for STOP, "no more texts/sms", "send me the pay link".
- Reading of these numbers: each fresh set found about two wrong actions in 55 to 76 conversations (2.6% and 3.6%) before fixes, and none after. That is the honest first-run rate on unseen phrasing: low but not zero, and the reason every write needs a confirmation from the customer first. All four sets now run in the test suite and must stay at zero wrong actions.

## Dec 25 (late): scoring items
- Used AI to sketch per-brand config and a viewer/admin split. I kept brand rules default-off and made bad config fall back to defaults, because a typo in a brand file must not stop customer messages. The Hindi and Tamil wording of the new slot message still needs a native speaker's read.
- The cost replay reuses the existing sample-test helpers. The Rs per message figures are assumptions and are labelled as such.
