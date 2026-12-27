# Security policy

## Supported versions

Security fixes go into the latest release on `main`. Use the newest version of the skill and the
GitHub Action (`spiritcoder666/voice-agent-evals@main` or the latest tag).

## Reporting a vulnerability

Please don't open a public issue. Use GitHub's
[private vulnerability reporting](https://github.com/spiritcoder666/voice-agent-evals/security/advisories/new)
for this repository, or email the maintainer at the address on their GitHub profile.

Include what you found, how to reproduce it, and the impact. You'll get an acknowledgement within a
few days and a fix or a plan as soon as the issue is confirmed. Credit is given in the release notes
unless you'd rather stay anonymous.

## What's in scope

The skill reads other people's code, prompts, recordings and call exports, so these matter most:

- A script that reads secrets (`.env`, key files) or prints a secret it found. The scanner is built
  never to do either; any way around that is a vulnerability.
- A script that executes or imports code from the project under evaluation (scanning is AST-only).
- Path traversal or unsafe file writes from crafted inputs (transcripts, exports, recordings, schemas).
- Prompt-injection content in evaluated material that makes the evaluator change files or leak data,
  where the skill's own instructions should have prevented it.
- The GitHub Action exposing tokens, or running untrusted input as shell.

Out of scope: findings about the voice agents you evaluate (that's what the skill is for), and
issues in third-party platforms the skill reads exports from.
