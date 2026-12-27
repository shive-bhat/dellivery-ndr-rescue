# Outbound voice call (bonus)

Ops can ring a customer from the console. The call is the same agent as the chat: Twilio turns the customer's speech into text, `agent.handle` decides, and the templated reply is read back in English, Hindi, Tamil or Hinglish. Nothing is written to the TMS until the customer says yes after the read-back.

It is **off** unless `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_FROM` and `PUBLIC_BASE_URL` are all set as server environment variables (see `.env.example`). The browser call on `/chat` is a separate, clearly labelled simulation and needs none of this.

How it is kept safe
- Only the full-access ops login can start a call; the read-only reviewer login cannot.
- The number is typed by the person starting the call and must be in international format. It is never taken from the NDR data.
- Twilio's webhooks are accepted only with a valid `X-Twilio-Signature` (checked against Twilio's own library in `tests/test_voice.py`).
- Silence is asked about twice, then the call ends politely and nothing is booked.
- Credentials are read from the environment only and are never logged or returned.

Limits to know about
- A Twilio trial account can only call numbers verified in that account, and plays a short trial message first. A limited trial account also refuses the call request itself when it carries our own webhook address: on 27 Dec Twilio answered HTTP 400 "trial accounts have limited parameter access". Starting a call that talks to this agent needs an upgraded (paid) Twilio account. So the call path is covered by unit tests, and its real-phone behaviour has not been observed.
- Speech recognition on a phone line is imperfect; that is why every booking still needs a spoken yes after the read-back.
