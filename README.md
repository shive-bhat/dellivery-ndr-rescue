<div align="center">

# Dellivery NDR Rescue

**Failed deliveries, saved in a WhatsApp-style chat.**

[![ci](https://github.com/shive-bhat/dellivery-ndr-rescue/actions/workflows/ci.yml/badge.svg)](https://github.com/shive-bhat/dellivery-ndr-rescue/actions/workflows/ci.yml)

[**Live site**](https://ndr-shive.indiasouthcentral.cloudapp.azure.com) ·
[Customer chat](https://ndr-shive.indiasouthcentral.cloudapp.azure.com/chat) ·
[Ops console](https://ndr-shive.indiasouthcentral.cloudapp.azure.com/console) ·
[Proof](https://ndr-shive.indiasouthcentral.cloudapp.azure.com/proof) ·
[Live self-test](https://ndr-shive.indiasouthcentral.cloudapp.azure.com/selftest)

</div>

A customer misses a delivery. The agent talks to them in a WhatsApp-style web chat (real WhatsApp Business is not connected; the web chat stands in for it) in English, Hinglish, Hindi or Tamil, offers a new delivery slot, an address fix, a switch from cash-on-delivery to prepaid, or a confirmed return, reads it back, and writes to the TMS **only after the customer says yes**. Anything unclear goes to a person. Built solo for India AI Open, Round 2 (Forward Deployed Engineer, Build).

## At a glance

| | |
|---|---|
| **Rescued** | 183 of 300 pilot conversations (61% of contacted) |
| **Cost per rescue** | Rs 0.63 to Rs 3.49, at an assumed Rs 0.145 to Rs 0.80 a message (model cost is zero, the agent is rules-only) |
| **Wrong actions** | 7 on the first, untuned run over 255 unseen conversations; 0 on every set now, after fixes written against new look-alike cases |
| **Tests** | 227 automated tests, run on every push |
| **Languages** | English, Hinglish, Hindi, Tamil (others go to a person) |

## How it works

```mermaid
flowchart LR
    C["Customer on chat"] -->|message| A["Agent: rules-first understanding"]
    A -->|"offer + read back"| C
    C -->|yes| W["Write path: lock, idempotency key, read-back"]
    W -->|"only after yes"| T[("TMS")]
    A -->|"unclear, angry, refund, unknown language"| H["Ops console: take over"]
    W --> R["Receipt on the shipment timeline"]
```

Design, data model and trade-offs are in [ARCHITECTURE.md](ARCHITECTURE.md).

## Docs

- [docs/discovery.md](docs/discovery.md): problem, users, metrics, scope, risks
- [ARCHITECTURE.md](ARCHITECTURE.md): diagram, data model, trade-offs
- [docs/AI_LOG.md](docs/AI_LOG.md): where AI helped, what it got wrong and what changed
- [docs/tms_findings.md](docs/tms_findings.md): how the TMS really behaves, measured
- [docs/voice.md](docs/voice.md): the optional phone-call feature and its status

## Try it in two minutes
1. Open `/chat`, enter an AWB from the sandbox (for example `DLV4841100001`), and answer in any of English, Hinglish, Hindi or Tamil, e.g. "kal subah" then "haan sahi hai".
2. Open the console (`/console`, login below) and watch the conversation, the shipment timeline with write receipts, and the numbers.
3. Open `/selftest` and press the button: it plays the judging flow in four languages against a brand-new sandbox tenant and checks what changed on the TMS.

**Logins.** Console: user `ops`, password `iremembermypw` (demo-only, for this sandbox deployment; the data is the sandbox TMS's synthetic data, and the password is changed after the judging window). The customer chat and the `/api/eval/*` hooks need no login. `/api/eval/*` is on only when `ENABLE_EVAL_HOOKS=1`.

## Judges' test hooks (exact shapes from the brief)
```
POST /api/eval/conversations                       {"awb","tms_api_key"}  -> {"conversation_id","messages":[{"text"}]}
POST /api/eval/conversations/{id}/messages         {"text"}               -> {"messages":[{"text"}]}
```
The second call returns after any TMS write-back has finished. If the TMS loses the reply to a write that actually succeeded, the write layer reads the shipment back before deciding to retry, so nothing is booked twice.

## Feature status
| Item | Status |
|---|---|
| M1 Discovery note (`docs/discovery.md`) | Done |
| M2 TMS client: retries with backoff, 30/min rate limiter, pagination, idempotent writes, ambiguous-failure read-back | Done, with a stateful fault-injecting mock and live checks |
| M3 Conversation agent: right flow per reason, replies in the customer's language, confirm-back before any write, one reminder, polite close | Done: English, Hinglish, Hindi, Tamil. Other languages are handed to a person |
| M4 Write-back and per-shipment timeline with receipts | Done |
| M5 Ops console: filters, take over, hand back, reply, metrics (contacted, resolved, rescued %, median time to resolve, cost per rescue) | Done |
| M6 Safety: PII masked before any model call and in logs, no refund or discount promises (templated replies), STOP is permanent silence | Done |
| G1 Evaluation: replay of the 300 sample conversations, a 68-case held-out set, rupee cost per rescue in the console | Done (see below) |
| G2 Per-brand config | Done (see Per-brand rules below) |
| Bonus: pincode serviceability check before any address write | Done |
| Bonus: Hindi and Tamil script replies | Done |
| Bonus: outbound voice call | Built and unit-tested, off unless Twilio is configured (`docs/voice.md`). A real call was refused by Twilio because the account is a trial one, so it has not been tested on a phone. The browser call on `/chat` is a labelled simulation |

## Evaluation (numbers are reproducible)
- `python -m pytest -q`: 227 tests. Includes the 300 sample conversations replayed against a stateful mock TMS (all 300 reach the gold TMS state). Those samples are template-generated, so this shows the plumbing works, not how well it handles new phrasing.
- `python -m evals.run_eval <set>` with sets `heldout`, `frozen`, `frozen2`, `frozen3`, `frozen4`, `tuning`: about 320 customer conversations (plus 95 look-alike fixes) written by the AI assistant (not real customers) (typos, emoji, "bus stop" vs STOP, "don't send it" vs "don't send me messages", two requests at once, prompt injection, refund bait, pay-at-the-door vs prepaid, unserviceable pincodes, Sundays, an unsupported language). The `frozen` sets were run once before any fix for them. **First, untuned run on unseen phrasing: 2 wrong actions in 76 conversations, 2 in 55, 2 in 63 and 1 in 61** (both were fixed, each against new look-alike cases, and the log says what they were). After the fixes: 0 wrong actions on every set, and the exact wanted write in 71 to 90% of the cases that wanted one, depending on the set (see the table on `/proof`); the rest safely hand off. Wrong actions and hand-offs are reported separately on purpose: an agent that never acts has zero wrong actions and is useless. The story is in `docs/AI_LOG.md`.
- `/selftest` (live): 9 scenarios against a fresh tenant, verified on the TMS.

## Run it yourself
```
pip install -r requirements.txt
cp .env.example .env            # fill TMS_API_KEY and CONSOLE_PASSWORD; never commit .env
python -m uvicorn app.main:app --workers 1
```
Create a sandbox key: `POST $TMS_BASE_URL/v1/sandbox/tenants {"name": "me"}`.
Run one worker only: per-shipment write locks live in process memory (see ARCHITECTURE.md).
Docker + HTTPS on a VM: `deploy/AZURE.md`.

Environment variables are listed with comments in `.env.example`. `ANTHROPIC_API_KEY` is optional: without it understanding is rules-only. With it, a model sees only PII-masked text and returns intent flags, and it can never override STOP, abuse or refund handling.

## Repo map
`app/` server and agent · `app/tms.py` TMS client · `app/writes.py` write path · `app/nlu.py`, `app/dates.py`, `app/i18n.py` understanding and templates · `app/metrics.py` console numbers · `web/` chat, console and self-test pages · `evals/` held-out set and runner · `tests/` · `deploy/` Docker and Caddy · `scripts/` secret scan, demo reset

## AI usage
This project was built with Claude (Anthropic's AI assistant) as the coding assistant. Claude was used for planning, writing code and tests, and drafting documents. The goal and scope, the hosting choice, deployment and the live testing came from me. `docs/AI_LOG.md` lists where AI helped, what went wrong, and what changed. Every evaluation set under `evals/` was written by the AI assistant, not taken from real customers.

## Pages

- `/proof` (public): the numbers behind the claims, regenerated by `python scripts/make_proof.py`.
- `/chat` (public): customer chat, with a "Call me" button that is a **simulated** call in the browser (microphone in, speaker out, same agent). It is not a phone call: there is no telephony account behind it.
- `/` (public): the same proof page as `/proof`.
- `/console` (login): ops console. `/selftest` (login): live end-to-end self-test.

## Resilience tests

`tests/test_resilience.py` covers failures a real WhatsApp setup produces:
- the process dies after the TMS applied a write but before the reply was saved, and the customer sends "yes" again: still booked once;
- the process dies before the write and restarts: booked once;
- two "yes" messages at the same moment: booked once;
- conversation state read back unchanged after a restart;
- 25 customers talking at once: all booked correctly (mock TMS, no network: about 40 ms median and under 200 ms p95 per reply; the real TMS adds its own latency and its 30 requests a minute limit).

## Cost per rescue (G1)

`python -m evals.replay_cost <sample_conversations.jsonl>` replays the 300 pilot conversations through the agent against a mock TMS.

- 300 conversations, 799 messages sent, 183 rescued (61.0% of contacted).
- Rs 0.63 per rescued shipment at an assumed Rs 0.145 per message; Rs 3.49 at a conservative Rs 0.80 per message. Model cost is Rs 0 because the agent is rules-only. The per-message price is an assumption, not a measured figure.
- CUSTOMER_REFUSED conversations (0/45) are not counted as rescues: the agent hands them over or closes them instead of pushing the customer.

## Per-brand rules (G2)

Set `BRANDS_FILE` to a JSON file shaped like `config/brands.example.json`. A brand can override its display name, reminder gap, allowed delivery slots and whether the COD-to-prepaid switch is offered. A closed slot is never written to the TMS, and an unavailable prepaid switch goes to a human. With no file every brand behaves the same, and bad values fall back to the defaults.
