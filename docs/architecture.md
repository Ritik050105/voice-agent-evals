# Architecture

voice-agent-evals is one skill that behaves like an evaluation team. The coding agent you
already use is the evaluator; deterministic scripts do everything that can be measured or
checked without judgement. Nothing calls a model API unless you choose the optional API mode.

## Goal

Give anyone shipping a phone or voice agent a report they can act on before real callers
hear it: a launch verdict, a scorecard per part of the system, and the fixes that matter,
each tied to evidence. The same report should work for one prompt on a laptop, a full bot
repository, real call exports, and a CI check on every pull request.

## Design principles

- **Intent first.** Every judgement is made against what this agent is for (`agent_profile.md`), not generic taste.
- **No evidence, no finding.** Every finding cites a file:line, a transcript turn or a recording timestamp.
- **Measure where possible, judge where necessary.** Scripts own anything countable (config rules, audio, timestamps, schema checks); the agent owns intent, conversations and safety, and reviews every script finding.
- **Independent roles.** The agent under test sees only the prompt; the caller sees only the persona; the judge didn't write the transcripts.
- **Honest coverage.** The report says what wasn't evaluated and what text simulation can't test.
- **Portable core, thin adapters.** One `skills/` folder works in every harness; harness folders only wire it in.
- **No dependencies.** Scripts are Python 3.9+ standard library, so they run in any harness and in CI.

## Lifecycle

```
  INTENT         AUDIT          SIMULATE        MEASURE         JUDGE           REPORT
 ┌────────┐    ┌────────┐     ┌──────────┐    ┌──────────┐    ┌─────────┐     ┌──────────┐
 │Profile │──▶ │Code,   │ ──▶ │Synthetic │──▶ │Recordings│──▶ │Modules, │ ──▶ │Verdict,  │
 │& risk  │    │config, │     │& replayed│    │& call    │    │review   │     │fixes, CI │
 │class   │    │prompt  │     │calls     │    │timestamps│    │findings │     │gate      │
 └────────┘    └────────┘     └──────────┘    └──────────┘    └─────────┘     └──────────┘
 intent.md     audit.py       simulation-     analyze_audio   module          build_report
               check_*.py     protocol.md     analyze_timing  playbooks       --fail-on
```

## Layers

| Layer | Paths | Owns |
|---|---|---|
| Orchestrator | `skills/voice-agent-evals/SKILL.md` | Modes, workflow, trust rules, verification checklist. The only file loaded up front. |
| Playbooks | `skills/voice-agent-evals/references/modules/*.md` | What to check per module and how to grade it. Loaded only for modules that run. |
| Shared knowledge | `references/design-review.md`, `agent-types.md`, `providers/`, `compliance.md`, `production-checklist.md` | How to question a design; what changes by agent type; dated provider and regulation facts with sources; go/no-go list. |
| Conversation kit | `references/scenario-design.md`, `personas.md`, `simulation-protocol.md`, `rubric.md` | Scenario coverage, caller personas, turn loop, replay rules, judging rubric. |
| Deterministic scripts | `skills/voice-agent-evals/scripts/` | Scanning, rules, audio and timing measurement, import, replay generation, report. |
| Evaluator roles | `agents/` | Module auditor, caller, agent under test, judge (subagents where the harness supports them). |
| Harness adapters | `.claude-plugin/`, `commands/`, `.codex-plugin/`, `.agents/plugins/`, `.gemini/commands/` | Install metadata and the `/voice-eval` command. No logic. |
| CI and releases | `action.yml`, `examples/voice-agent-evals.yml`, `.github/workflows/` | Static audit on pull requests, PR comment, fail on verdict; tests; releases from `CHANGELOG.md` on tag push. |
| Tests | `tests/` | Fixture bot, synthetic recordings and platform exports; run on Python 3.9 and 3.13. |

## Data flow

```
 prompt / bot repo / tools / post-call schema          real call exports (Vapi, Retell, LiveKit, ...)
          │                                                         │
          ▼                                                         ▼
   audit.py ── scan_project ── check_config ── lint_prompt   import_transcripts ──▶ real_transcripts/ + real_records/
          │        check_tools ── analyze_audio                     │                     │
          │                                                         ├── make_replay ──▶ replay_scenarios.json
          ▼                                                         ├── analyze_timing ──▶ latency.timing.json
   evals/modules/<module>.static|measured.json                      └── check_postcall ──▶ tools.postcall.json
          │
          ▼   coding agent: intent, module review, simulations (synthetic + replay), judge
   evals/modules/<module>.json      evals/transcripts/      evals/judgements.json
          │
          ▼
   build_report.py ──▶ REPORT.md · REPORT.html · report.json · summary.md   (--fail-on for CI)
```

## The module contract

Every producer, script or agent, writes the same shape to `evals/modules/<module>.<origin>.json`
(see `references/finding-format.md`): status, summary, metrics, and findings with id, severity,
confidence, origin, evidence, impact and fix. `build_report.py` merges all files for a module;
the evaluator's `<module>.json` is read last, so it can override a script finding with the same id or dismiss it with a reason.

One file sits beside the modules: `evals/decisions.json`, the design questions put to the owner with pros and
cons (`references/design-review.md`). A finding the owner confirms as intentional leaves the verdict, unless it is critical.

This contract is the extension point. A new check is a script that writes one module file,
plus a few lines in the module's playbook telling the evaluator how to review it. The report,
CI gate and HTML need no changes.

## Verdict

| Verdict | Rule |
|---|---|
| NOT READY | any critical finding |
| FIX BEFORE LAUNCH | any high finding |
| INCOMPLETE | neither, but intent, prompt, conversation or safety wasn't judged, or a high-stakes design question is open |
| READY FOR PILOT | none of the above; watch the medium items in a small pilot |

Severity is defined by caller impact (`references/finding-format.md`): critical can harm a
caller, break policy or make the agent unusable; high is a visible failure on a common path.

## What it deliberately doesn't do

- Place real phone calls, or read `.env` files and API keys.
- Fix the agent during an evaluation (one run evaluates one version).
- State provider limits or telecom rules from memory; those are cited or marked "verify".
- Estimate cost per call or carrier-side latency without real data.
