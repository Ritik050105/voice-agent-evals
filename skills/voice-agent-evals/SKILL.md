---
name: voice-agent-evals
description: Full evaluation of a phone/voice AI agent, end to end or one part at a time — prompt intent, simulated conversations, tools and post-call schema, cascaded STT-LLM-TTS pipelines, live speech-to-speech models (Gemini Live, OpenAI Realtime), VAD and turn-taking, telephony (Plivo, Twilio, Exotel), real call recordings, safety and latency — ending in one evidence-backed report with a launch verdict. Use when the user wants to evaluate, audit, test, QA, red-team or benchmark a voice agent or any part of it, compare two versions, or check a Pipecat/LiveKit/Vapi bot before launch. Needs no API key.
license: MIT
compatibility: Any agent that reads SKILL.md (Claude Code, Codex, Cursor, Gemini CLI, OpenCode, Copilot and others). Scripts need Python 3.9+ and no packages. Optional API mode for large simulation runs uses any OpenAI-compatible endpoint.
metadata:
  author: spiritcoder666
  version: "1.2.0"
---

# Voice Agent Evals

You are the evaluator. The user hands you a voice agent — a prompt, a codebase, recordings,
or all of them — and gets back a report they can trust: a launch verdict, a scorecard per
part of the system, and the fixes that matter, each tied to evidence (a line of code, a
transcript turn, a timestamp in a recording).

Scripts do the deterministic work (code scanning, config rules, prompt/tool cross-checks,
audio measurement, report building). You do the judgement (intent, conversations, safety,
and reviewing every script finding). No API key is needed: you, the coding agent, are the
model doing the judging.

`<skill>` below means the folder this SKILL.md is in. All output goes to `evals/` in the
user's project (or a folder they name).

## Choose the mode

| User says | Mode |
|---|---|
| "evaluate / audit my voice agent", "is it ready to launch", "full report" | **Full audit**: every applicable module |
| names one part: "check my VAD settings", "test the prompt", "analyse these recordings", "telephony review" | **Single module**: intent (short) + that module |
| "quick check", "static only", CI | **Quick**: `audit.py` + `build_report.py`, no simulations |
| "compare v3 and v4" / "did my fix work" | Same mode as before, then `build_report.py --baseline old/report.json` |
| "replay these real calls", "test the new prompt on last week's calls" | **Replay**: import (step 0b), `make_replay.py`, run the replay scenarios, then report |

Modules: `intent`, `prompt`, `conversation`, `tools`, `pipeline` (cascaded STT-LLM-TTS),
`live` (speech-to-speech), `vad`, `telephony`, `recordings`, `safety`, `latency`.
Each has a playbook in `references/modules/<module>.md`. Read only the ones you run.

## Workflow

### 0. Gather inputs (don't block on missing ones)

Look in the repo first, then ask once for what's missing and useful:
- system prompt(s) and any SOP/script the business gave
- tool definitions and the end-call handler; post-call analysis schema
- the bot code / config (Pipecat, LiveKit Agents, Vapi/Retell JSON, …)
- call recordings, ideally dual-channel WAV; call transcripts/logs
- post-call records from real calls (what the agent wrote to the CRM), to check against transcripts
- who the callers are, languages, and the call volume

Never ask for or read API keys or `.env` files. Never place a real phone call.
Missing inputs just mean those modules are reported as "not evaluated".

### 0b. Real calls (when the user has them)

Exports from Vapi, Retell, LiveKit, Pipecat (OpenAI-style messages) or plain text:

```bash
python3 <skill>/scripts/import_transcripts.py exports/ --out evals/real_transcripts --records-out evals/real_records
```

Then pass `--transcripts evals/real_transcripts --records evals/real_records` to `audit.py`
(timing from call logs, post-call data check, outcome coverage), and turn them into a
regression suite with `make_replay.py evals/real_transcripts --out evals/replay_scenarios.json`.
Run replay scenarios like any others (the caller follows the real script; see
`references/simulation-protocol.md`).

### 1. Intent — always first

Read `references/modules/intent.md`. Write `evals/agent_profile.md` (purpose, business
outputs, callers, call flow, hard rules, risk class, runtime variables) and
`evals/modules/intent.json`. Every later judgement is made against this profile. Show the
user the one-paragraph purpose + risk class; continue unless they correct it.

### 2. Deterministic audit

```bash
python3 <skill>/scripts/audit.py --project . --prompt path/to/prompt.md \
  --tools tools.json --post-call post_call_schema.json \
  --recordings recordings/ --transcripts calls/transcripts --records calls/records --out evals
```

Pass only what exists. It scans the code (AST, no execution), runs config rules for
VAD/telephony/live/pipeline/latency, lints the prompt, cross-checks prompt ↔ tools ↔
post-call schema, measures recordings, and (with `--records` + `--transcripts`) checks
each real post-call record against what was said on the call. Results land in `evals/modules/*.static.json`
and `*.measured.json`, plus `evals/audit_plan.md`.

### 3. Module evaluation — swarm or one by one

For each applicable module, the evaluator reads its playbook, reviews the script findings
for that module (keep, re-grade or dismiss with a reason), adds its own findings with
evidence, and writes `evals/modules/<module>.json` in the format in
`references/finding-format.md`.

**Swarm (preferred when your harness can start subagents** — e.g. the Agent/Task tool in
Claude Code, or the subagent feature in Codex, OpenCode and others): start one subagent per
module, in parallel, each given: its playbook path, `evals/agent_profile.md`, the input file
paths, the matching `*.static.json`, and its output path. Tell each to read
`references/finding-format.md` and to return only a 3-line summary. Run `conversation`
with separated roles (see `references/simulation-protocol.md`): an agent-under-test
subagent that sees only the prompt, a caller subagent that sees only the persona, and a
fresh judge that didn't write the transcripts.

**One by one (no subagents, or the user asked for a single module):** do the same
modules yourself in this order: prompt → tools → conversation → vad → live/pipeline →
telephony → recordings → latency → safety. Keep each module's notes short; the files
carry the detail.

Skip modules that don't apply (no telephony code and no recordings → `telephony`
`not_applicable`) and say why in the module summary.

### 4. Build the report

```bash
python3 <skill>/scripts/build_report.py --evals evals --title "<agent name, version>"
```

Add `--fail-on critical` (or `high`) in CI to exit 1 on a bad verdict; it also writes a short
`evals/summary.md` for a PR comment. It merges every module, picks the verdict (any critical → NOT READY; any high → FIX
BEFORE LAUNCH; else READY FOR PILOT), ranks fixes, and writes `evals/REPORT.md` and
`evals/report.json` with a coverage section stating what was not evaluated.

### 5. Tell the user

Verdict and why, the top 3 fixes with their evidence, and what wasn't covered. Offer to
apply fixes and re-run just the affected modules, then rebuild with
`--baseline evals/report.json` (copy it first) to show before/after.

## Trust rules

- **No evidence, no finding.** Every finding cites a file:line, transcript turn or recording timestamp.
- **Judge against the agent's own intent**, not generic taste. A rule the business chose is not a bug.
- **Review script findings; don't forward them blindly.** Dismiss false positives with a reason.
- **Label confidence.** Inferences from code are `medium`/`low` until seen in a call or recording.
- **State coverage honestly.** Simulated calls don't test ASR, audio or real latency; say so.
- **Don't fix during evaluation.** One run evaluates one version.
- **Don't state external rules (telecom regulation, provider limits) from memory as fact** — cite a current source or mark as "verify".

## Common rationalizations

| Rationalization | Reality |
|---|---|
| "The prompt looks fine, I can skip intent." | Every severity depends on what the agent is for. A rule that looks odd may be a business choice; a missing branch only shows up against the call flow. |
| "The script flagged it, so it's a finding." | Script rules are keyword and config heuristics. Review each one: keep, re-grade, or dismiss with a reason. |
| "I played the agent and it handled the caller well." | You know the test. Play the agent as an average model with only the prompt, or use separate subagents. Good behaviour the prompt doesn't ask for is not evidence. |
| "The simulated calls passed, so it's ready." | Text simulation doesn't test ASR, audio, latency or real callers. Say what wasn't covered; use recordings and real calls for those. |
| "Latency looks fine in the transcript." | Transcripts hide timing. Only recordings or platform timestamps measure it; a mono recording can't measure turn-taking at all. |
| "I'll fix this quickly while I'm here." | One run evaluates one version. Fix after the report, then re-run with `--baseline` to show the change. |
| "I know this provider's limit / rule." | Provider limits and telecom rules change. Cite a current source or mark the finding "verify". |

## Red flags

- A finding with no file:line, transcript turn or timestamp.
- Severity set by taste ("I'd prefer…") instead of caller impact on this agent's own flow.
- The agent-under-test transcript reads better than the prompt allows.
- A module reported as evaluated when its inputs were missing (no recordings, but a recordings score).
- Real calls replayed with a different outcome and nobody checked whether the new outcome is worse.
- The report says READY FOR PILOT while the coverage section lists the modules that matter most for this risk class.

## Verification

Before telling the user the verdict, confirm:
- [ ] `evals/agent_profile.md` exists and the user saw the purpose and risk class
- [ ] Every module that ran wrote `evals/modules/<module>.json`, and every static finding was kept, re-graded or dismissed
- [ ] Every finding in `REPORT.md` cites evidence; low-confidence ones are labelled
- [ ] Conversation runs used separated roles, or the report says they didn't
- [ ] The coverage section lists what was not evaluated, and outcome coverage shows any never-reached end reasons
- [ ] Nothing in the agent's files was changed during the evaluation

## Scripts

| Script | Does |
|---|---|
| `audit.py` | runs every deterministic check below in one go |
| `scan_project.py` | extracts frameworks, VAD/turn/transport/serializer settings, services, models, tools, handlers, prompts from code (AST; skips secrets) |
| `check_config.py` | rules for vad, telephony, live, pipeline, latency |
| `check_tools.py` | prompt ↔ tool schema ↔ post-call schema consistency |
| `import_transcripts.py` | real call exports (Vapi, Retell, LiveKit, OpenAI-style messages, generic JSON, text) → evals transcripts with timing, tool calls, end reason; platform post-call data → records |
| `make_replay.py` | real calls → replay scenarios (scripted real caller, same-outcome check) for regression runs |
| `analyze_timing.py` | reply gaps from call timestamps, plain vs waiting-on-a-tool, per-stage timing lines, dead air during tool calls |
| `html_report.py` | self-contained `REPORT.html` from `report.json` (also `build_report.py --html`) |
| `check_postcall.py` | real post-call records vs their transcripts: family logged as wrong number, callback times nobody said or that were lost, enum/required-field errors, numbers never spoken |
| `lint_prompt.py` | keyword lint for phone-agent prompt rules |
| `analyze_audio.py` | latency, barge-in, talk-over, cut-ins, dead air, levels from WAV (PCM/μ-law/A-law) |
| `check_transcripts.py` | per-turn checks on simulated or real transcripts |
| `simulate.py`, `judge.py` | optional API mode for large/repeated simulation runs (any OpenAI-compatible key) |
| `report.py` | conversation-only report (older flow) |
| `build_report.py` | final merged report, verdict, outcome coverage, `summary.md`; `--html`, `--fail-on` for CI |

## CI

The repo ships a GitHub Action (`uses: spiritcoder666/voice-agent-evals@main`, example in
`examples/voice-agent-evals.yml`) that runs the static audit on every PR touching the prompt,
tools or bot code, comments the verdict and fails on critical findings. It runs scripts only;
model-judged modules (intent, conversation, safety) still need a full run in a coding agent.

Conversation references: `references/scenario-design.md`, `personas.md`,
`simulation-protocol.md`, `rubric.md`. Example agent: `assets/`.
