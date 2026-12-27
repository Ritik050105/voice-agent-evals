# Connecting to your coding agent

The skill is one portable folder, `skills/voice-agent-evals/`. Every harness either reads it
directly or copies it into its own skills location. Harness-specific folders in this repo only
add install metadata and the `/voice-eval` command; they contain no logic.

| Harness | Recommended install | What you get |
|---|---|---|
| Any agent (70+) | `npx skills add spiritcoder666/voice-agent-evals` | The skill, auto-activated by your request |
| Claude Code | Plugin marketplace | Skill + `/voice-eval` + evaluator subagents (module auditor, caller, agent under test, judge) |
| Codex | Plugin marketplace | Skill, invoked with `@voice-agent-evals` |
| Gemini CLI | `gemini skills install` | Skill; optional `/voice-eval` command |
| Cursor, OpenCode, Copilot, others | `npx skills add`, or copy the folder | Skill |

## Any agent: skills CLI

```bash
npx skills add spiritcoder666/voice-agent-evals          # detects installed agents
npx skills add spiritcoder666/voice-agent-evals -g       # for all projects
npx skills add spiritcoder666/voice-agent-evals -a codex -a cursor -y
```

## Claude Code

```
/plugin marketplace add spiritcoder666/voice-agent-evals
/plugin install voice-agent-evals@voice-agent-evals
```

If the marketplace step fails over SSH, use the HTTPS URL:
`/plugin marketplace add https://github.com/spiritcoder666/voice-agent-evals.git`.

Then, from your voice agent's repo: `/voice-eval`, `/voice-eval quick`, `/voice-eval vad`,
`/voice-eval replay exports/`. Full audits run one module auditor per module in parallel, and
conversations use separate caller, agent-under-test and judge subagents.

## Codex

```bash
codex plugin marketplace add spiritcoder666/voice-agent-evals
codex plugin add voice-agent-evals@voice-agent-evals
```

Codex reads `skills/` through `.codex-plugin/plugin.json`; the marketplace entry is
`.agents/plugins/marketplace.json`. Invoke with `@voice-agent-evals evaluate my agent`.
Without the plugin, `npx skills add ... -a codex` or copying the folder to `~/.codex/skills/` works too.

## Gemini CLI

```bash
gemini skills install https://github.com/spiritcoder666/voice-agent-evals.git --path skills
```

For the `/voice-eval` command, copy `.gemini/commands/voice-eval.toml` into your project's
`.gemini/commands/` (or `~/.gemini/commands/`).

## Cursor, OpenCode, Copilot and others

Use `npx skills add`, or copy `skills/voice-agent-evals/` into the agent's skills folder
(for example `.cursor/skills/`, `.opencode/skills/`, `.agents/skills/`). Harnesses without
subagents run the modules one by one; the report notes that conversations ran in a single
context.

## CI (no coding agent)

The GitHub Action runs the deterministic part on every pull request:

```yaml
- uses: spiritcoder666/voice-agent-evals@main
  with:
    prompt: prompts/agent.md
    fail-on: critical
```

See `examples/voice-agent-evals.yml`. Model-judged modules (intent, conversations, safety)
still need a run in a coding agent.

## Verifying the install

Ask your agent: "Which skill would you use to test my voice agent?" It should name
voice-agent-evals. Then run a quick check on the bundled example:

```bash
python3 <skill>/scripts/audit.py --prompt <skill>/assets/example-agent-prompt.md --tools <skill>/assets/example-tools.json --out /tmp/evals
python3 <skill>/scripts/build_report.py --evals /tmp/evals --title example
```

If a harness integration here doesn't work for your version, open an issue with the error;
the portable `skills/` folder always works by copying it.
