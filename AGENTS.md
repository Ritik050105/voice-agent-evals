# AGENTS.md

Guidance for coding agents working on this repository. It is not meant to be copied into other
projects: the reusable asset is `skills/voice-agent-evals/`.

## What this repo is

One portable skill that evaluates phone and voice AI agents, plus thin harness adapters, a GitHub
Action and tests. Read `docs/architecture.md` before changing structure.

## Rules

- **Keep the core portable.** All logic lives in `skills/voice-agent-evals/`. Harness folders
  (`.claude-plugin/`, `commands/`, `.codex-plugin/`, `.agents/plugins/`, `.gemini/commands/`) hold
  metadata and command wrappers only.
- **Standard library only.** Scripts run on Python 3.9+ with no packages (numpy is an optional
  speed-up in `analyze_audio.py` and must never be required).
- **Respect the module contract.** A new check writes one `evals/modules/<module>.<origin>.json` in
  the format in `references/finding-format.md`. Don't add report special cases for it.
- **No evidence, no finding.** Every finding a script emits carries evidence (file, location, quote).
- **Never read secrets.** The scanner skips `.env` and key files; keep it that way and keep the test
  that proves it.
- **Don't state external facts as rules.** Provider limits, telecom regulation and platform formats
  change: cite a source in comments or label the finding "verify".
- **Keep `SKILL.md` under 500 lines.** Detail belongs in `references/`, loaded on demand.
- **Versions move together.** `SKILL.md` metadata, `.claude-plugin/plugin.json`,
  `.codex-plugin/plugin.json` and `.agents/plugins/marketplace.json`; add a `CHANGELOG.md` entry.
  Releases are cut by pushing a `vX.Y.Z` tag; the release workflow publishes that version's notes.

## Before you commit

```bash
python3 -m unittest discover -s tests -p 'test_*.py' -v
```

CI runs the same suite on Python 3.9 and 3.13. Add a test with every new script or rule, using the
fixtures in `tests/` (bot repo, synthetic recordings, platform exports).
