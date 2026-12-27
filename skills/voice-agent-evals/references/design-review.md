# Design review: "is this intentional?"

A prompt or setting that looks wrong may be a business decision, and one that looks fine may be an
accident nobody noticed. Generic advice ("keep it concise") can't tell them apart. So before
grading, put the choices that matter back to the owner as questions, with what each option costs.

The answers change the evaluation: a confirmed choice stops being a finding, and an "oh, no, that's
wrong" becomes a fix the owner already agrees with.

## Finding the questions

Read the prompt, the flow and the config as if you were the caller, then as the business, and stop
wherever you'd have to guess why it is like this. Good places to look:

- **Purpose:** What does a successful call produce? Would the business still call it a success if the caller hung up annoyed? Which outcome matters more when two conflict (short call vs complete data)?
- **What the prompt doesn't say:** the caller is a child, a driver, the wrong person, already did it, is angry about something else, asks "are you a robot?". Silence there is a decision left to the model.
- **Absolute rules:** "never", "always", "only". What happens to the caller who is the exception? ("Speak only Telugu" when the caller answers in Hindi.)
- **Order:** why is this asked before that? What is lost if the caller hangs up after the second question?
- **Exact wording:** does a scripted line sound right when spoken? Does it presume something ("How was your visit?" to someone who never came)?
- **Limits and numbers:** two retries, 0.2 s, 10 minutes. Chosen, copied from an example, or a default?
- **Authority:** what may the agent promise, change, reveal? Who finds out when it gets that wrong?
- **Conflicts:** two rules that can't both hold on the same turn. Which wins?

Ask about *this* agent and quote it. If the same question could be put to any voice agent, it's a
checklist item, not a design question.

| Generic (don't) | Specific (do) |
|---|---|
| "Is your prompt concise enough?" | "The opening is 41 words before the caller can speak. Is the full legal name in line 3 required, or can it come after they confirm who they are?" |
| "Have you considered language handling?" | "Line 9 says 'speak only Telugu', but your caller list includes Hyderabad, where many will answer in Hindi or Urdu. Should the agent switch, offer a callback, or carry on in Telugu?" |

## Writing one

Offer 2-3 real options. Give each its honest pros and cons, including for the current choice: if you
can't find an advantage in how it is now, it's a finding, not a question. Recommend one, and say
what would change your mind.

Write them to `evals/decisions.json`:

```json
{"decisions": [{
  "id": "language-lock",
  "module": "prompt",
  "question": "Line 9 says 'Speak only Telugu'. If the parent answers in Hindi, should the agent stay in Telugu?",
  "source": "prompts/feedback.md:9",
  "quote": "Speak only Telugu, mixed with common English words.",
  "why_it_matters": "A parent who can't follow hangs up, and the call is logged as a refusal.",
  "stakes": "high",
  "options": [
    {"choice": "Keep Telugu only (now)", "pros": ["No drift into the wrong language after a misheard word"], "cons": ["Non-Telugu parents are lost"]},
    {"choice": "Switch after two turns in another language", "pros": ["Keeps those parents", "One stray word doesn't trigger it"], "cons": ["Voice and STT must support both", "Doubles the test scenarios"]}
  ],
  "recommendation": "Switch after two turns, unless the list is already filtered by language.",
  "finding_ids": ["prompt.language-lock"],
  "status": "open",
  "answer": ""
}]}
```

- `stakes`: `high` when the wrong answer harms callers, breaks a rule or loses the business outcome. An open high-stakes question keeps the verdict from being READY, because nobody has decided yet.
- `status`: `open`, `intentional` (owner confirms, reason in `answer`) or `change` (keep or add the matching finding).
- `finding_ids`: findings to drop if the answer is `intentional`. The report lists them as accepted. Critical findings stay: a harmful behaviour being deliberate doesn't make it safe.

## Asking

Aim for the 5-10 that would change the verdict or the fix; the rest stay in the report. Ask the top
3-5 in the conversation, a few at a time, highest stakes first, and use the harness's question
dialog if it has one. Don't answer for the owner. If nobody is available, leave them `open`, evaluate
the behaviour as written, and carry on: the report shows them as decisions waiting to be made.

When an answer comes back, record it in their words, update the finding, and check whether it
contradicts another answer or the prompt itself.
