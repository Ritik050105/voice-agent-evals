# Module: prompt

Will a realtime voice model, on a phone line, with *these* callers, do what the owner wants from
this text? Not "is it a good prompt". Judge every line against `agent_profile.md`.

`prompt.static.json` is a keyword search: it can't see a rule phrased differently, and it can't see
a bad rule at all. Read the whole prompt first, then use it as a list of things to confirm or dismiss.

## 1. Line by line
For each instruction and scripted line ask:
- **What was this for?** If you can't tell, ask the owner (`references/design-review.md`).
- **What will the model literally do with it** on a bad turn: caller silent, angry, off-topic, answering a different question?
- **What does it cost?** Seconds of speech, a caller lost, a rule it weakens elsewhere.
- **If it were deleted, which call would go worse?** If none, say so.

Sort the result: clearly broken → finding. Defensible either way → question with pros and cons in
`evals/decisions.json`. Deliberate and working → leave it alone, and don't pad the report with it.

## 2. Say it aloud
- Count seconds before the caller can first speak, and words in each scripted line, against the prompt's own limit.
- Two questions in one example; digits, symbols or URLs in examples; examples in the wrong language. Models copy examples literally.
- Does the line still work after an interruption, or the second time it's said?
- Words this voice may mispronounce: names, brands, code-mixed terms, abbreviations.

## 3. Follow the rules to where they collide
- Pairs that can't both hold on one turn ("always confirm the name" and "never repeat yourself"). Quote both, and say which the model will likely follow.
- Absolute rules with an obvious exception. Language locks. Fallbacks that loop.
- A question left pending when an edge case ends with its own fixed question.
- The ending: farewell, then the end tool, with no question in the same turn.

## 4. What isn't there
Go through what these callers will do that the prompt never mentions, using the matching
`references/agent-types.md` row. Write what the model will probably improvise and whether the owner
would accept that. A gap that's harmless isn't a finding.

## 5. Mechanics
- Every `{x}`/`{{x}}` filled at runtime; what is spoken when one is empty, null or in the wrong format.
- Current date and time zone available if any rule needs them.
- Critical rules near the top or repeated at the end; ALL CAPS everywhere emphasises nothing.
- Size: above ~8k tokens on live models, look for repeats and rarely used detail.
- Untrusted text placed in the prompt (CRM notes, web pages, caller name) kept apart from instructions.

Quote the exact line for every finding. In `fix`, give the replacement wording, in the prompt's own
language and style, not a description of it.
