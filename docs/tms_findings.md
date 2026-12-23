# What the TMS sandbox actually does (probed 23 Dec 2026)

Measured against a throwaway tenant, not taken from the docs.

- List: `GET /v1/ndr` returns `{data:[...], page, per_page, total, next_page}`; `next_page` is null on the last page. Events carry the same fields as the pilot pack.
- Shipment: `{awb, brand, status, payment_mode, cod_amount, address, next_attempt:{date,slot}|null, opted_out, timeline:[{at,event,detail}]}`.
- Writes are `POST /v1/shipments/{awb}/{reattempt|address|payment-mode|rto|opt-out}` and return the shipment view, not a bare ack.
- Re-attempt window is today to today+3 (IST). Slots are `morning|afternoon|evening`. Errors: `BAD_DATE`, `BAD_SLOT` (422).
- Address errors: `BAD_PINCODE` ("must be 6 digits"), `NOT_SERVICEABLE` (both 422). `GET /v1/pincodes/{p}` returns `{pincode, valid, serviceable}`.
- Prepaid switch sets `payment_mode` to `PREPAID_PENDING` and adds `payment_link`.
- Opt-out only sets `opted_out: true`; status is unchanged.
- **Idempotency:** the same key replays the first answer and adds no second timeline row. A write with no key adds a duplicate row. The server dedupes on the key alone and ignores the body, so a key must change when the payload changes (ours hashes awb, action, fields and generation).
- **The TMS does not enforce terminal states.** A re-attempt after `RTO_CONFIRMED` succeeded and moved the status back to `REATTEMPT_SCHEDULED`. Our own guard in `writes.py` is the only protection.
- Random 5xx (`INTERNAL`, "Upstream timeout") happens on reads and writes; `RATE_LIMITED` once the 30/min budget is spent.
