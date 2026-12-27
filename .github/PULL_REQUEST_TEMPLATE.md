## What this changes

<!-- One or two sentences. Link the issue if there is one: Closes #123 -->

## Why

<!-- The real-call failure, false positive or gap this addresses. -->

## Checklist

- [ ] Tests added or updated, and `python3 -m unittest discover -s tests -p 'test_*.py'` passes
- [ ] Scripts stay standard-library only and never read secrets or run the evaluated project's code
- [ ] New findings carry evidence (file, location, quote) and follow `references/finding-format.md`
- [ ] Relevant playbook in `references/modules/` and the README updated if user-facing
- [ ] `CHANGELOG.md` entry under the unreleased version
- [ ] No real callers' personal data in fixtures, examples or descriptions
