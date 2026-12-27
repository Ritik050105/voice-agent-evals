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

0. Pick an issue and comment `/assign` to claim it (`/unassign` to let it go). A bot assigns it to you.
1. Read `docs/architecture.md` and `AGENTS.md`.
2. Keep changes small and focused; one feature per pull request.
3. Add or update tests; run `python3 -m unittest discover -s tests -p 'test_*.py'`.
4. Update the relevant playbook in `references/modules/`, the README table if user-facing, and `CHANGELOG.md`.
5. Title the pull request in [Conventional Commits](https://www.conventionalcommits.org) style, e.g. `feat: add early-answering persona`
   or `fix(importer): keep null offsets`. Types: feat, fix, docs, test, refactor, perf, ci, build, chore, revert.

## What runs on your pull request

- **Tests** on Linux and Windows, Python 3.9 and 3.13, and the GitHub Action self-test when the skill changes.
- **Title check** for the Conventional Commits format.
- **Labels** added from the files you changed, after the checks finish (skill, scripts, personas-and-scenarios, tests, docs, ci, harness-adapters).
- A **welcome note** on your first pull request.

Scripts must stay dependency-free and must never read secrets or place real calls.
