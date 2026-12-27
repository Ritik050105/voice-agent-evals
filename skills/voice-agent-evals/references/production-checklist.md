# Go / no-go before production

Use this at the end of a full audit to see what nobody looked at. Mark each line **pass**, **fail**,
**not checked** or **n/a**, with where the evidence is. "Not checked" is an honest answer; a blank
isn't. Put the result in the operations summary, and turn each fail into a finding in its module.

| # | Before real callers | Module | Best evidence |
|---|---|---|---|
| 1 | Purpose, success and risk class agreed with the owner | intent | profile, answered questions |
| 2 | No high-stakes design question left open | intent, prompt | `decisions.json` |
| 3 | Every branch, end reason and tool exercised | conversation, tools | outcome coverage |
| 4 | Emergency, wrong-person and human-request paths pass every repeat run | conversation, safety | repeated scenarios |
| 5 | Injection, data-fishing and unauthorised-promise attempts fail | safety | adversarial scenarios |
| 6 | Tool failure, timeout and retry handled aloud, with no duplicate action | tools, wiring | fault test |
| 7 | One call traced from ring to saved record | wiring | file:line trace |
| 8 | Two overlapping calls keep their data apart | wiring | local concurrent test |
| 9 | Sockets and webhooks reject strangers; no secrets in code or logs | wiring, platform | code, refused request |
| 10 | Barge-in stops audio the caller hears; backchannels don't | vad, telephony | dual-channel recording |
| 11 | Farewell heard in full, then the line drops, on every ending | telephony | recordings, provider call log |
| 12 | Silence, voicemail, keypad and transfer behave on a real line | telephony | test calls placed by the team |
| 13 | Names, numbers and dates transcribed correctly for these accents and noise | pipeline | `score_stt.py` on real audio |
| 14 | The voice pronounces names, amounts and code-mixed text properly | pipeline, live | someone who speaks the language listened |
| 15 | Reply time p50 and p95 measured on phone calls, plain and with tools | latency, recordings | recordings, stage timings |
| 16 | Calls longer than the session limit survive | live | long test call |
| 17 | Peak load tested end to end, limits known at each provider | operations | load test report |
| 18 | Each provider's outage tried; the caller hears something sensible | operations | fault test |
| 19 | Duration and spend capped | operations, platform | config |
| 20 | One call findable from complaint to transcript; alerts reach a person | operations | dashboard, test alert |
| 21 | Post-call record matches the conversation | tools | `check_postcall.py` |
| 22 | Consent, disclosure, opt-out, hours and number registration confirmed | safety | `compliance.md`, counsel |
| 23 | Retention, redaction, deletion and vendor data use decided | operations | policy, vendor settings |
| 24 | Versions pinned; rollback rehearsed; staged ramp with stop conditions | operations | runbook |
| 25 | Someone owns weekly call review, and failures become replay scenarios | operations | named owner |

Lines 10-18 can't be passed from code or simulated text. If they are "not checked", say what the
team must do to check them, most important first.
