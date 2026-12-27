# Module: hosted platform config

For agents built on Vapi, Retell, ElevenLabs Agents or a similar platform, the config *is* the code.
Start from `platform.static.json`. Facts and sources: `references/providers/platforms.md`.

If the user has only the dashboard, ask for the agent's JSON export or API response with secrets
removed. No checker exists for other platforms (Bland, Synthflow, Bolna, Dialogflow, Amazon Connect,
Genesys...): use the same questions on whatever export or screenshots there are.

## Check
- **Which version is live?** Draft vs published, and the phone number pointing at the one being tested.
- **Overrides:** per-call or per-number values that replace what you're reading.
- **Endings:** end-call tool or phrases; silence, maximum duration and voicemail settings, each a deliberate number. A phrase that ends calls can also be said innocently.
- **Turn-taking:** wait time, interruption words/sensitivity, backchannels, against these callers (elderly, noisy, second language).
- **Language:** transcriber, voice and prompt all support the same languages; fallback voice in the same language and gender.
- **Tools and webhooks:** authenticated, timeouts, what the agent says while waiting and on failure; async vs blocking.
- **Flows/squads/multi-prompt agents:** every node has an exit and a "none of these" path; what context crosses a handoff; no re-greeting.
- **Knowledge base:** current, no contradictions with the prompt, what happens when nothing matches.
- **Data:** recording, transcript retention, redaction, public share links, who has dashboard access.
- **Dependence:** built-in vs own provider keys (rate limits differ), concurrency limit of the plan, what happens when the platform is down.

A default you'd have chosen anyway is fine, but write it into the config: defaults change.
