# Discovery note: Dellivery NDR Rescue

## Problem
About 18% of cash-on-delivery shipments fail the first attempt (an NDR). Each return-to-origin (RTO) costs the brand INR 150 to 200 in two-way freight, and brands are leaving over RTO rates. Pilot brands run a 31% RTO rate.

## Users
- **Customer** receiving a failed delivery. Replies on chat in English, Hinglish (Roman script), Hindi (Devanagari) or Tamil. Some are angry or abusive; some say "I never ordered this".
- **NDR desk agent** (Fatima's team, 40 people, Gurugram). Needs to see every conversation, jump in, and handle what the bot cannot.
- **Head of last-mile ops** (Ritu). Needs rescue counts and cost per rescue to defend the pilot to finance and brands.
- **TMS engineer** (Karan). Cares that the integration never double-books a courier or breaks the sandbox.

## Today's process
The desk calls customers from a spreadsheet. They reach about 35%, usually after the courier has already marked the shipment for return. The courier app only learns the outcome once the TMS is updated by hand.

## What the pilot does
Poll the TMS NDR feed (50 per page, 30 requests per minute per key, random 500s). Contact each customer on chat within 30 minutes of the failed attempt, in their language. Fix what can be fixed, confirm it back to the customer, write it to the TMS, and show everything on an ops console.

| NDR reason | Conversation goal | TMS write |
|---|---|---|
| Customer not reachable / future delivery requested | New slot (today to +3 days, no Sundays; morning, afternoon, evening) | re-attempt |
| Address issue | House number, landmark, and a pincode the TMS serves | address update |
| COD not ready | Offer to pay online instead | switch to prepaid |
| Customer refused / "never ordered" | Do not argue. If they insist, close | RTO confirmed |
| STOP, abuse, off-topic, no reply | STOP: opt out once, never message again. Abuse: close politely and give the ops contact. Off-topic: steer back. No reply: one reminder, then hand to ops | opt-out only for STOP |

## Success metrics
Targets from the client brief, measured per brand and per language:
- **RTO rate** on pilot brands: 31% down to below 24% in 4 weeks.
- **Re-attempt success** (a scheduled re-attempt ends delivered): above 70%.
- **Median time to resolve**: under 2 hours.
- **Rescued %**: NDRs that ended with a confirmed fix (slot, address or prepaid) divided by NDRs contacted.
- **Cost per rescued shipment**: under INR 10 (Ritu's threshold). Model calls are the main variable cost, so the bot understands messages with rules first and uses an LLM only as a fallback.
- **Wrong-action rate**: writes that did the wrong thing. This is tracked apart from the hand-off rate, because a safe hand-off costs a human minute while a wrong write costs a courier trip. We prefer handing off to guessing.

## Scope
**In:** TMS client (retries, backoff, rate limit, pagination, idempotent writes); conversation agent in four languages; write-back with a per-shipment timeline; ops console with filters, takeover and metrics; PII masking, no refund or discount promises, STOP handling; an eval harness on the 300 sample conversations and our own paraphrased set.

**Out for the pilot:** real WhatsApp Business API onboarding (we use a WhatsApp-style web chat); outbound voice calls; courier-side changes; payment-link creation (the TMS sends it); refunds or discounts of any kind; brands outside the pilot; analytics beyond the four ops metrics.

**Trade-offs:** rules-first understanding is cheap, fast and auditable but needs ongoing tuning for new phrasing, so an LLM fallback handles unclear messages on PII-masked text. Polling is the primary feed because the webhook is known to drop events.

## Risks and mitigations
| Risk | Mitigation |
|---|---|
| A retried write double-books a courier | Idempotency key on every write, a local write ledger, and a check of the TMS timeline after any ambiguous failure |
| The TMS is slow, rate-limited or returns 500s | Client-side limiter under 30 per minute, backoff, an overall deadline per call, and graceful hand-off to the desk |
| The bot promises a refund or discount | Replies come from fixed templates in each language, never from free text |
| Customer phone numbers or addresses leak to an AI provider | Masking before any model call and in logs; address fields are extracted locally |
| Customer says STOP and is messaged again | Opt-out is stored permanently and checked before every send |
| Misreading a message causes a wrong re-attempt | Confirm every outcome back to the customer before writing; ask or hand off when two intents conflict |
| Dates wrong around midnight or Sundays | One IST clock for the whole system, tested around midnight and Sundays |

## First week of a real rollout: what to measure
Contact within 30 minutes; reply rate by language; rescued % by reason; wrong-action and hand-off rates (from a daily sample audited by the desk); time to resolve; cost per rescue; opt-out rate; and, once re-attempts land, delivery success on the re-attempt.
