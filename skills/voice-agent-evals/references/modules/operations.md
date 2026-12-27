# Module: production operations

The agent works on one call. Will it on a Monday morning, and will anyone notice when it doesn't?
`operations.static.json` lists signals missing from the repository; the truth often lives in a
dashboard or a runbook, so ask before concluding. Record "team says yes, not seen" as evidence of
that kind, not as verified.

## Check
- **Load:** peak simultaneous calls expected vs tested. Limits at each hop: telephony channels and calls per second, model/STT/TTS concurrency and tokens per minute, bot instances, the CRM behind the tools. Latency and errors at peak, not on one call. Cold starts on the first call.
- **Seeing it:** one call id across telephony, bot, model and post-call record. Per-turn stage timings; p95, not averages. Alerts for failed calls, silence, rising latency, tool errors, short calls and transfer spikes. Can someone pull up one complaint call in five minutes?
- **Failing:** each provider down, slow or rate-limited: what does the caller hear? Tested or assumed? Regional failover, credentials expiring mid-campaign.
- **Changing:** prompt, model, voice and config versioned together. Evals run before release. Model versions pinned, not "latest". Rollback tried, and how long it takes. Deploys don't drop live calls.
- **Launching:** internal calls → small share of real traffic → more, with written numbers that stop the ramp. A kill switch someone on duty can use, and a human line behind it.
- **Money:** cost per call by minute, model and telephony; a maximum duration; a daily spend cap; protection against toll fraud and call-pumping on open inbound or web agents.
- **Outbound campaigns:** list hygiene, duplicate and do-not-call removal at dial time, time zones, retry spacing, pause on error, abandoned-call handling, answer rates and spam labelling of the number.
- **Data:** what is stored, where, for how long; redaction; deletion on request; access; vendors that keep or train on audio.
- **People:** who reviews calls each week and how many; who owns the prompt; where handoffs land out of hours; how a caller complains.
- **After launch:** production failures become replay scenarios; drift checks after provider model updates.

Severity: no way to stop it, or no limit on harm or spend → high. Nobody would notice an outage →
high for safety-critical agents, medium otherwise. A missing nicety is low.

The full go/no-go list is `references/production-checklist.md`.
