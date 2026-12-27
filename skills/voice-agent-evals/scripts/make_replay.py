#!/usr/bin/env python3
"""Turn real calls into a regression suite: replay each real caller against a new prompt.

Reads imported transcripts (import_transcripts.py output, or any evals-format JSONL) and
writes a scenarios file where each scenario replays one real caller's lines. Run it like
any other suite (in-harness subagents, or simulate.py in API mode), then judge.

Each scenario gets:
  script        the real caller's lines, in order
  script_mode   adaptive (default): say the next line that fits, answer briefly from the
                script's facts when the agent asks something new; strict: verbatim, in order
  criteria      the agent handles every caller line; ends properly; and, when the real call's
                outcome is known, reaches the same outcome (critical only with --outcome-critical)

Usage:
  make_replay.py evals/real_transcripts --out evals/replay_scenarios.json \
      [--context context.json] [--mode adaptive|strict] [--limit 50] [--outcome-critical]
"""
import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import import_transcripts  # noqa: E402

MARKER = re.compile(r"^\s*\[(silence|inaudible|hangs up)\]\s*$", re.I)


def slug(s):
    s = re.sub(r"[^a-z0-9]+", "-", str(s).lower()).strip("-")
    return (s or "call")[:60]


def outcome_of(events, end_reason):
    """End reason from an end_call-like tool call, else the platform's end reason."""
    for e in reversed(events):
        if e.get("type") == "tool_call" and "end" in str(e.get("name", "")).lower():
            a = e.get("arguments") or {}
            for k in ("reason", "end_reason", "end_call_reason", "outcome"):
                if a.get(k):
                    return str(a[k]), f"end_call reason `{a[k]}`"
    if end_reason:
        return str(end_reason), f"platform end reason `{end_reason}`"
    return None, None


def build(calls, mode, context, outcome_critical, limit):
    scenarios, skipped = [], []
    for c in calls[:limit] if limit else calls:
        turns = [e for e in c["events"] if e.get("type") == "turn"]
        script = [e["text"] for e in turns if e["role"] == "caller" and e["text"].strip() and not MARKER.match(e["text"])]
        if not script:
            skipped.append(c["call_id"])
            continue
        direction = "outbound" if turns and turns[0]["role"] == "agent" else "inbound"
        outcome, how = outcome_of(c["events"], c.get("end_reason"))
        criteria = [
            "Agent responds to each caller line in a way that fits it; never re-asks something the caller already answered",
            "Agent ends the call properly: farewell first, then end_call; never ends in the same turn as a question",
        ]
        critical = []
        if outcome:
            oc = f"Call ends with the same outcome as the real call: {outcome}"
            criteria.append(oc)
            if outcome_critical:
                critical.append(oc)
        sid = f"replay-{slug(c['call_id'])}"
        n = 2
        while any(s["id"] == sid for s in scenarios):
            sid = f"replay-{slug(c['call_id'])}-{n}"
            n += 1
        scenarios.append({
            "id": sid,
            "title": f"Replay of real call {c['call_id']}",
            "direction": direction,
            "persona": "The real caller from this call. Speak exactly like them: same words, language and length as the script lines.",
            "goal": "Get through the same conversation the real caller had.",
            "script": script,
            "script_mode": mode,
            "hidden_facts": {"real_outcome": outcome, "real_outcome_source": how, "real_caller_turns": len(script)},
            "context": context,
            "success_criteria": criteria,
            "critical": critical,
            "max_turns": max(8, 2 * len(script) + 4),
            "source": {"call_id": c["call_id"], "platform": c.get("source"), "file": c.get("file")},
        })
    return scenarios, skipped


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("transcripts", help="folder of imported transcripts (or any format import_transcripts reads)")
    ap.add_argument("--out", default="evals/replay_scenarios.json")
    ap.add_argument("--context", help="JSON file with prompt placeholder values for every replay")
    ap.add_argument("--mode", choices=["adaptive", "strict"], default="adaptive")
    ap.add_argument("--limit", type=int, default=0, help="only the first N calls (sorted by file name)")
    ap.add_argument("--outcome-critical", action="store_true",
                    help="fail a replay outright if the outcome differs (use when the real calls are known-good)")
    args = ap.parse_args()
    calls = []
    for f in sorted(Path(args.transcripts).iterdir()):
        if f.suffix in (".jsonl", ".json", ".txt"):
            for c in import_transcripts.parse_file(f):
                calls.append(dict(c, file=str(f)))
    context = json.loads(Path(args.context).read_text(encoding="utf-8")) if args.context else {}
    scenarios, skipped = build(calls, args.mode, context, args.outcome_critical, args.limit)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"scenarios": scenarios}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{len(scenarios)} replay scenario(s) from {len(calls)} call(s) -> {out}")
    if skipped:
        print(f"  skipped (no caller lines): {', '.join(skipped[:10])}", file=sys.stderr)


if __name__ == "__main__":
    main()
