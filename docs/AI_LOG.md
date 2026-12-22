# AI usage log

Tools: Claude (chat and code agent) for planning, drafting and testing. Every module is reviewed and understood by me before submission.

| Date | What AI did | What I checked or changed |
|---|---|---|
| 22 Dec | Planned the architecture and day-by-day commits | Chose scope and what to leave out |
| 22 Dec | Surveyed public repos for the same brief to find weaknesses to avoid (no code copied) | Decided to build everything from scratch |
| 22 Dec | Drafted the language parser and tested it on 81 tricky messages | Parser mishandled "bus stop" as STOP and missed Hinglish opt-out; both listed as fixes |
| 22 Dec | Wrote the IST clock, database layer, PII masker and TMS client | Added tests; found the database layer lacked a conversation insert and could overwrite a successful write record with a failed one; fixed both |
