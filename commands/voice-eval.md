---
description: Evaluate a voice agent — full audit or one module (intent, prompt, conversation, tools, pipeline, live, vad, telephony, recordings, safety, latency)
argument-hint: "[full|quick|replay|<module>] [path to prompt, project, recordings or call exports]"
---

Use the voice-agent-evals skill to evaluate the voice agent in this project.

Request: $ARGUMENTS

- No arguments or "full": run the full audit (every applicable module, as a swarm of subagents if available).
- "quick": run only the deterministic audit and build the report.
- A module name: run intent (short) plus that module, then build the report.
- "replay": import the real calls given, build replay scenarios, run them and compare outcomes.
- Paths in the request are the inputs (prompt file, project folder, recordings folder).

Finish with the verdict, the top three fixes with their evidence, and what was not covered.
