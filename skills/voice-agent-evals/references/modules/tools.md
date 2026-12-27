# Module: tools & post-call

Does every action the prompt asks for actually exist, carry the right data, and land in the post-call record?
Start from `tools.static.json`.

## Check
- Every tool named in the prompt is defined; every defined tool is explained in the prompt.
- End reasons in the prompt ⊆ end_call enum ⊆ post-call outcome enum. Missing → high.
- Arguments the prompt says to include (callback_time, revisit_date, promised_date) exist, have types/formats the downstream system can parse, and the prompt says how to fill them (real date vs "next Monday").
- The prompt never claims an action no tool performs ("I've booked", "I'll inform the team" with no tool).
- Tool timing: end_call only after the farewell; never in the same turn as a question; no tool call mid-sentence on live models.
- Handler behaviour (from code): result returned to the model, errors handled, end_call hangs up after audio drains.
- Post-call schema: every business output from the intent profile has a field; required fields have sensible "disconnected" defaults; enums match.

## Post-call data (real calls)
If you have real call transcripts and the post-call records they produced, run
`check_postcall.py --records <dir|file> --transcripts <dir> [--schema post_call.json]`
(or `audit.py --records ... --transcripts ...`). It flags records the call doesn't support:
a family member logged as wrong_number (critical), a callback time nobody said, a time that
was said but not captured, enum values outside the schema, empty required fields, and numbers
that never appear in the call. Review each one against the transcript turn it cites; keyword
rules miss phrasing, so dismiss false positives with a reason.
