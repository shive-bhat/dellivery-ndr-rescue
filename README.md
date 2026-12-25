# Dellivery NDR Rescue

Saves failed deliveries (NDRs) by talking to the customer on a WhatsApp-style chat and writing the agreed outcome back to the TMS: a new delivery slot, a corrected address, a switch from cash-on-delivery to prepaid, or a confirmed return. Built solo for India AI Open, Round 2 (Forward Deployed Engineer, Build).

- **Live:** https://ndr-shive.indiasouthcentral.cloudapp.azure.com  (customer chat at `/chat`, ops console at `/`, self-test at `/selftest`, health at `/healthz`)
- **Docs:** [docs/discovery.md](docs/discovery.md) (problem, users, metrics, scope, risks) · [ARCHITECTURE.md](ARCHITECTURE.md) · [docs/AI_LOG.md](docs/AI_LOG.md) (where AI helped and what I changed) · [docs/tms_findings.md](docs/tms_findings.md) (how the TMS really behaves, measured)

## Try it in two minutes
1. Open `/chat`, enter an AWB from the sandbox (for example `DLV4841100001`), and answer in any of English, Hinglish, Hindi or Tamil, e.g. "kal subah" then "haan sahi hai".
2. Open the console (`/`) and watch the conversation, the shipment timeline with write receipts, and the numbers.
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
| M3 Conversation agent: right flow per reason, replies in the customer's language, confirm-back before any write, one reminder, polite close | Done: English, Hinglish, Hindi, Tamil. Kannada is not supported (the agent hands off) |
| M4 Write-back and per-shipment timeline with receipts | Done |
| M5 Ops console: filters, take over, hand back, reply, metrics (contacted, resolved, rescued %, median time to resolve, cost per rescue) | Done |
| M6 Safety: PII masked before any model call and in logs, no refund or discount promises (templated replies), STOP is permanent silence | Done |
| G1 Evaluation: replay of the 300 sample conversations, a 68-case held-out set, rupee cost per rescue in the console | Done (see below) |
| G2 Per-brand config | Not done |
| Bonus: pincode serviceability check before any address write | Done |
| Bonus: Hindi and Tamil script replies | Done |
| Bonus: outbound voice call | Not done |

## Evaluation (numbers are reproducible)
- `python -m pytest -q`: 200 tests. Includes the 300 sample conversations replayed against a stateful mock TMS (all 300 reach the gold TMS state). Those samples are template-generated, so this shows the plumbing works, not how well it handles new phrasing.
- `python -m evals.run_eval <set>` with sets `heldout`, `frozen`, `frozen2`, `tuning`: about 250 hand-written customer conversations (typos, emoji, "bus stop" vs STOP, "don't send it" vs "don't send me messages", two requests at once, prompt injection, refund bait, pay-at-the-door vs prepaid, unserviceable pincodes, Sundays, Kannada). The `frozen` sets were run once before any fix for them. **First, untuned run on unseen phrasing: 2 wrong actions in 76 conversations and 2 in 55** (both were fixed, each against new look-alike cases, and the log says what they were). After the fixes: 0 wrong actions on every set, and the exact wanted write in 86 to 90% of the cases that wanted one; the rest safely hand off. Wrong actions and hand-offs are reported separately on purpose: an agent that never acts has zero wrong actions and is useless. The story is in `docs/AI_LOG.md`.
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
I used Claude throughout (research of the problem, writing code with me, writing tests, reviewing). `docs/AI_LOG.md` lists each place it helped, what it got wrong, and what I changed or decided. I can explain every file in this repository.
