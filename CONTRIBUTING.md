# Contributing

Contributions that make voice agents fail less on real calls are welcome.

## Most useful contributions

- **A real failure as a test.** Describe a call that went wrong (anonymised) and what the agent should
  have done. It becomes a persona, a scenario pattern or a rule.
- **Config rules** for VAD, telephony, live models or pipelines (`scripts/check_config.py`), with the
  source that justifies the threshold.
- **Framework scanners and importers** for stacks not covered yet (`scan_project.py`,
  `import_transcripts.py`), with a small fixture of the real format.
- **Language packs**: personas and the multilingual keyword rules in `check_postcall.py`.

## How

1. Read `docs/architecture.md` and `AGENTS.md`.
2. Keep changes small and focused; one feature per pull request.
3. Add or update tests; run `python3 -m unittest discover -s tests -p 'test_*.py'`.
4. Update the relevant playbook in `references/modules/`, the README table if user-facing, and `CHANGELOG.md`.

Scripts must stay dependency-free and must never read secrets or place real calls.
