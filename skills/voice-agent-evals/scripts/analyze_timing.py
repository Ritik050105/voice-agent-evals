#!/usr/bin/env python3
"""Response timing from call logs: plain replies vs replies that waited on a tool, and per-stage latency.

Uses timestamps that platforms already record, so it works without recordings:
  - turn timing: "t" (start) and "t_end" on turns, in seconds from call start
    (import_transcripts.py fills these for Vapi, Retell and timed generic/text exports)
  - tool calls between a caller turn and the next agent turn mark that reply as a tool reply
  - optional per-turn stage timings, one line each, in the same JSONL or a <call>.timing.jsonl:
      {"type": "timing", "turn": 3, "stt_ms": 280, "llm_ttfb_ms": 640, "tts_ttfb_ms": 210, "tool_ms": 0}
    (emit these from your framework's metrics, e.g. TTFB metrics per service)

With --recordings (recordings.measured.json from analyze_audio.py), dead-air gaps in a recording
whose file name matches a call id are checked against that call's tool-call windows.

Writes evals/modules/latency.timing.json.

Usage:
  analyze_timing.py evals/real_transcripts [--recordings evals/modules/recordings.measured.json] [--out evals]
"""
import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _common import ev, finding, module_result, write_module  # noqa: E402
import import_transcripts  # noqa: E402

STAGES = ("stt_ms", "llm_ttfb_ms", "tts_ttfb_ms", "tool_ms")
PLAIN_P90_HIGH_S = 2.0      # phone target: p90 under ~2 s (references/modules/latency.md)
TOOL_SILENCE_S = 3.0        # silence a caller tolerates before saying "hello?"
MAX_GAP_S = 15.0            # longer gaps are not replies (hold, caller left)
CONTROL_TOOL = re.compile(r"end_?call|hang_?up|transfer", re.I)  # call-control tools: the agent isn't waiting on data


def pct(xs, p):
    if not xs:
        return None
    s = sorted(xs)
    return round(s[min(len(s) - 1, int(round(p * (len(s) - 1))))], 2)


def reply_gaps(events):
    """[(gap_s, tool_names, agent_turn_no, caller_text)] for agent turns that follow a timed caller turn."""
    out, last_caller, tools, n = [], None, [], 0
    for e in events:
        if e.get("type") == "turn":
            n += 1
            if e["role"] == "caller":
                end = e.get("t_end", e.get("t"))
                last_caller = (end, e.get("text", ""), "t_end" in e) if end is not None else None
                tools = []
            elif e["role"] == "agent" and last_caller and e.get("t") is not None:
                end, text, exact = last_caller
                gap = e["t"] - end
                if 0 <= gap <= MAX_GAP_S and exact:
                    out.append((round(gap, 2), list(tools), n, text))
                last_caller, tools = None, []
        elif e.get("type") == "tool_call" and last_caller and not CONTROL_TOOL.search(str(e.get("name") or "")):
            tools.append(e.get("name") or "tool")
    return out


def tool_windows(events):
    """[(start, end, name)] from tool_call/tool_result pairs that carry t."""
    win, open_ = [], {}
    for e in events:
        if e.get("type") == "tool_call" and e.get("t") is not None:
            open_[e.get("name")] = e["t"]
        elif e.get("type") == "tool_result" and e.get("t") is not None and e.get("name") in open_:
            win.append((open_.pop(e.get("name")), e["t"], e.get("name")))
    return win


def load_calls(folder):
    calls = {}
    for f in sorted(Path(folder).iterdir()):
        if f.suffix not in (".jsonl", ".json", ".txt") or f.name.endswith(".timing.jsonl"):
            continue
        for c in import_transcripts.parse_file(f):
            timing = [e for e in c["events"] if e.get("type") == "timing"]
            side = f.with_name(f.stem + ".timing.jsonl")
            if side.exists():
                timing += [json.loads(x) for x in side.read_text(encoding="utf-8").splitlines() if x.strip()]
            calls[str(c["call_id"])] = {"file": f, "events": c["events"], "timing": timing}
    return calls


def analyze(calls, recordings=None):
    F, plain, tool, stage_vals = [], [], [], {s: [] for s in STAGES}
    worst_plain, worst_tool = None, None
    for cid, c in calls.items():
        for gap, tools, n, text in reply_gaps(c["events"]):
            item = (gap, cid, c["file"], n, text, tools)
            if tools:
                tool.append(gap)
                worst_tool = item if worst_tool is None or gap > worst_tool[0] else worst_tool
            else:
                plain.append(gap)
                worst_plain = item if worst_plain is None or gap > worst_plain[0] else worst_plain
        for t in c["timing"]:
            for s in STAGES:
                if isinstance(t.get(s), (int, float)) and t[s] >= 0:
                    stage_vals[s].append(float(t[s]))
    metrics = {"calls": len(calls), "plain_replies": len(plain), "tool_replies": len(tool),
               "plain_p50_s": pct(plain, .5), "plain_p90_s": pct(plain, .9),
               "tool_p50_s": pct(tool, .5), "tool_p90_s": pct(tool, .9)}
    if plain and pct(plain, .9) > PLAIN_P90_HIGH_S:
        g, cid, f, n, text, _ = worst_plain
        F.append(finding("latency", "reply-p90-logs", f"Replies without a tool call take {pct(plain, .9)} s at p90 (p50 {pct(plain, .5)} s), from call timestamps",
                         "high", origin="measured", confidence="medium",
                         evidence=[ev(f, f"T{n}", f"{g} s after caller: {text[:80]}")],
                         impact="Over two seconds of silence after the caller stops makes them say 'hello?' and talk over the agent.",
                         fix="Break the reply time down per stage (stt/llm/tts timing lines) and cut the largest one first."))
    if tool and pct(tool, .9) > TOOL_SILENCE_S:
        g, cid, f, n, text, names = worst_tool
        F.append(finding("latency", "tool-silence", f"Replies that wait on a tool take {pct(tool, .9)} s at p90 (worst {g} s, {', '.join(sorted(set(names)))})",
                         "medium", origin="measured", confidence="medium",
                         evidence=[ev(f, f"T{n}", f"{g} s of silence while {', '.join(names)} ran")],
                         impact="The caller hears dead air while the tool runs and may think the call dropped.",
                         fix="Say a short filler line before slow tools ('one second, checking'), run them without blocking speech, or speed up the tool."))
    stage_p50 = {s: pct(v, .5) for s, v in stage_vals.items() if v}
    stage_p90 = {s: pct(v, .9) for s, v in stage_vals.items() if v}
    if stage_p50:
        metrics["stage_p50_ms"], metrics["stage_p90_ms"] = stage_p50, stage_p90
        total = sum(stage_p50.values()) or 1
        top = max(stage_p50, key=stage_p50.get)
        metrics["slowest_stage"] = top
        if sum(stage_p90.values()) > 1500:
            F.append(finding("latency", f"stage-{top}", f"{top.replace('_ms', '')} is the slowest stage: p50 {stage_p50[top]:.0f} ms, p90 {stage_p90[top]:.0f} ms "
                             f"({round(100 * stage_p50[top] / total)}% of the median reply)", "medium", origin="measured",
                             evidence=[ev("timing lines", quote=", ".join(f"{k} p90 {v:.0f} ms" for k, v in stage_p90.items()))],
                             impact="Stage times add up to more than 1.5 s at p90, so replies feel slow on the phone.",
                             fix={"stt_ms": "Use a streaming STT with faster finals, or lower the endpointing wait.",
                                  "llm_ttfb_ms": "Shorten the prompt, use a faster model, or stream tokens into TTS sooner.",
                                  "tts_ttfb_ms": "Use streaming TTS and send the first sentence as soon as it's ready.",
                                  "tool_ms": "Speed up or cache the tool, and say a filler line while it runs."}[top]))
    tagged = 0
    for r in (recordings or {}).get("metrics", {}).get("files", []):
        c = calls.get(Path(r["file"]).stem)
        if not c:
            continue
        wins = tool_windows(c["events"])
        for d in r.get("dead_air", []):
            a, b = d["from"], d["from"] + d["seconds"]
            hit = next((w for w in wins if w[0] < b and w[1] > a), None)
            if hit:
                tagged += 1
                F.append(finding("latency", f"deadair-tool-{Path(r['file']).stem}-{int(a)}",
                                 f"{Path(r['file']).name}: {d['seconds']} s of dead air at {a} s while `{hit[2]}` was running", "medium",
                                 origin="measured", evidence=[ev(r["file"], f"{a} s", f"{d['seconds']} s silence"),
                                                              ev(c["file"], quote=f"{hit[2]} {hit[0]}–{hit[1]} s")],
                                 impact="The silence comes from a tool call, not the model or VAD.",
                                 fix="Say a filler line before this tool or make it non-blocking."))
    metrics["dead_air_during_tools"] = tagged
    return F, metrics


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("transcripts")
    ap.add_argument("--recordings", help="recordings.measured.json from analyze_audio.py")
    ap.add_argument("--out", default="evals")
    args = ap.parse_args()
    calls = load_calls(args.transcripts)
    rec = json.loads(Path(args.recordings).read_text(encoding="utf-8")) if args.recordings else None
    F, m = analyze(calls, rec)
    timed = m["plain_replies"] + m["tool_replies"]
    status = "evaluated" if timed or m.get("stage_p50_ms") else "skipped"
    summary = (f"Timing from call logs: {timed} reply gap(s) across {m['calls']} call(s); plain p50 {m['plain_p50_s']} s, "
               f"tool p50 {m['tool_p50_s']} s." if status == "evaluated" else "No timestamps or timing lines in the transcripts.")
    res = module_result("latency", F, status=status, origin="measured", metrics={"timing": m}, inputs=[args.transcripts], summary=summary)
    path = write_module(args.out, res, suffix="timing")
    print(f"timing: {summary} Wrote {path}")


if __name__ == "__main__":
    main()
