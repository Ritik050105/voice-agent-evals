# Getting started: how to proceed

A typical path from "I have a prompt" to "every prompt change is checked automatically".
Each step is useful on its own; stop wherever you have enough confidence.

## 1. First evaluation (5 minutes)

Install (see [harness-setup.md](harness-setup.md)), open your voice agent's repo and ask:

> Evaluate my voice agent. Is it ready to launch?

Or start smaller: "test only the prompt in prompts/agent.md". The evaluator first writes
`evals/agent_profile.md` (purpose, call flow, risk class) and shows you the summary. Correct it
if it's wrong: everything after is judged against it.

## 2. Read the report

`evals/REPORT.md` (add `--html` for a page you can send to anyone):

- **Verdict**: NOT READY (critical), FIX BEFORE LAUNCH (high), INCOMPLETE (nothing serious found, but not enough was judged), READY FOR PILOT.
- **Fix these first**: ranked findings, each with the evidence line, why it matters and the smallest fix.
- **Coverage**: what wasn't evaluated, and end reasons no call ever reached. Treat those as untested, not as passing.

Low-confidence findings are inferences from code or keyword rules: confirm them on a call before acting.

## 3. Fix, then compare

Apply fixes in your prompt or code, then:

```bash
cp evals/report.json evals/previous.json
```

> Re-run the prompt and tools modules and compare with evals/previous.json.

The report gains a "Compared with the previous run" section: fixed, new and still open.

## 4. Add measurements

- **Recordings**: put dual-channel WAVs in `recordings/` for measured latency, talk-overs, cut-ins and dead air. Mono files only give levels and dead air; the report warns about them.
- **Real calls**: export calls from your platform and import them:

```bash
python3 <skill>/scripts/import_transcripts.py exports/ --out evals/real_transcripts --records-out evals/real_records
```

Then ask for a full evaluation with those folders. You get timing from call logs (plain replies vs
replies waiting on a tool), a check of every post-call record against what was said, and outcome coverage.

## 5. Turn real calls into a regression suite

```bash
python3 <skill>/scripts/make_replay.py evals/real_transcripts --out evals/replay_scenarios.json
```

> Run the replay scenarios against prompts/agent_v2.md.

Each real caller is replayed against the new prompt; the report shows which calls still reach the
same outcome. Use `--outcome-critical` only when the original calls are known to be good.

## 6. Gate every change in CI

Copy `examples/voice-agent-evals.yml` to `.github/workflows/`. Every pull request that touches the
prompt, tools or bot code gets a static audit, a verdict comment and a failed check on critical
issues. Keep running full evaluations in your coding agent before releases: CI covers what scripts
can check, not the judged modules.

## What a good loop looks like

```
 change prompt ─▶ CI static audit ─▶ replay last week's calls ─▶ full eval before release ─▶ ship
       ▲                                                                                  │
       └──────────── new failure on a real call becomes a new scenario ◀──────────────────┘
```
