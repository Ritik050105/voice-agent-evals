#!/usr/bin/env python3
"""Check post-call records against what was actually said on the call.

A voice agent usually writes a record after every call (outcome, callback time, answers,
amounts) into a CRM. When that record is wrong, nobody notices for weeks. This script
compares each record with its transcript and flags records that the call doesn't support:

  - a family member or "not home" answer logged as wrong_number        (critical)
  - a callback time in the record that the caller never said            (high)
  - the caller said a time but the record has no callback time          (high)
  - outcome/end reason values that aren't in the post-call schema enum  (high)
  - required schema fields missing or empty                             (medium)
  - numbers in the record (amounts, ratings) that never appear in the call (medium, low confidence)

Heuristic, multilingual keyword rules (English, Hindi, Telugu, Tamil, code-mixed).
Confirm low-confidence findings by reading the call.

Inputs
  --records      folder of <call_id>.json, or one .json (list) / .jsonl file of records
  --transcripts  folder of transcripts: <call_id>.jsonl (skill format), .json ([{role,text}]
                 or {"turns": [...]}/{"messages": [...]}) or .txt ("Agent: ..." / "Caller: ...")
  --schema       optional post-call JSON schema (enums, required fields)

Records and transcripts are matched by file name or by a call_id / id field.

Usage:
  check_postcall.py --records calls/records --transcripts calls/transcripts \
      [--schema post_call_schema.json] [--out evals]
"""
import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _common import ev, finding, module_result, write_module  # noqa: E402

CALLER_ROLES = {"caller", "user", "customer", "human", "client", "patient", "parent"}
AGENT_ROLES = {"agent", "assistant", "bot", "ai", "model"}

OUTCOME_KEYS = ("call_outcome", "outcome", "end_reason", "end_call_reason", "reason", "status", "disposition")
CALLBACK_KEYS = ("callback_time", "callback_at", "callback_datetime", "call_back_time", "next_call_time", "callback")
ID_KEYS = ("call_id", "id", "callId", "call_sid", "CallSid", "session_id")

WRONG_NUMBER = re.compile(r"wrong[_ -]?(number|person)|not[_ ]the[_ ]customer|invalid[_ ]contact", re.I)
CALLBACK_OUTCOME = re.compile(r"call[_ -]?back|reschedul|partial", re.I)

# Someone other than the customer answered, or the customer is away: NOT a wrong number.
FAMILY = re.compile(
    r"\b(his|her|my)\s+(wife|husband|son|daughter|father|mother|dad|mom|brother|sister)\b|"
    r"\bi'?m\s+(his|her)\b|\b(he|she)\s*('?s| is)\s*(not|out|busy|away|not at)\b|not (at )?home|"
    r"\b(beta|beti|papa|mummy|pati|patni|bhai|didi)\b|ghar (pe|par) nahi|bahar gaye|"
    r"\b(nanna|amma|ammayi|abbayi|bhartha|bharya|annayya|akka|thammudu|chelli)\b|"
    r"(intlo|inti daggara) ledu|bayata(ki)? (unnaru|vellaru)|"
    r"\b(appa|amma|magan|magal|purushan|manaivi)\b|veetla illa", re.I)

# Any spoken time/day/date expression.
TIME_WORDS = re.compile(
    r"\b\d{1,2}([:.]\d{2})\b|\b\d{1,2}\s*(am|pm|baje|ki|ku|ganta|gantalaku|o'?clock)\b|"
    r"\b(one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)\s*(am|pm|baje|ki|ku|o'?clock|thirty)\b|"
    r"\b(morning|afternoon|evening|night|tonight|tomorrow|today|weekend|next week|"
    r"monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b|"
    r"\b(kal|parson|subah|shaam|dopahar|raat|baje)\b|"
    r"\b(repu|ellundi|udayam|madhyahnam|sayantram|saayantram|sayankalam|ratri|evening ki|morning ki)\b|"
    r"\b(naalai|kaalai|maalai|saayangalam|iravu)\b", re.I)

NUM = re.compile(r"(?<![\w.])\d[\d,]*(\.\d+)?(?![\w.])")


def load_records(path):
    p = Path(path)
    out = {}
    if p.is_dir():
        for f in sorted(p.glob("*.json")):
            r = json.loads(f.read_text(encoding="utf-8"))
            out[str(record_id(r) or f.stem)] = (f, r)
        return out
    text = p.read_text(encoding="utf-8")
    items = [json.loads(line) for line in text.splitlines() if line.strip()] if p.suffix == ".jsonl" else json.loads(text)
    if isinstance(items, dict):
        items = items.get("records") or items.get("calls") or [items]
    for i, r in enumerate(items):
        out[str(record_id(r) or i)] = (p, r)
    return out


def record_id(r):
    for k in ID_KEYS:
        if isinstance(r, dict) and r.get(k) not in (None, ""):
            return r[k]
    return None


def norm_role(role):
    r = str(role or "").lower()
    if r in CALLER_ROLES:
        return "caller"
    if r in AGENT_ROLES:
        return "agent"
    return r


def load_transcript(f):
    """Return list of (turn_no, role, text)."""
    turns = []
    if f.suffix == ".txt":
        for line in f.read_text(encoding="utf-8").splitlines():
            m = re.match(r"\s*(?:\[[^\]]*\]\s*)?([A-Za-z ]{2,20}):\s*(.+)", line)
            if m:
                turns.append((norm_role(m.group(1).strip().split()[-1]), m.group(2).strip()))
    elif f.suffix == ".jsonl":
        for line in f.read_text(encoding="utf-8").splitlines():
            if line.strip():
                e = json.loads(line)
                if e.get("type", "turn") == "turn" and "text" in e:
                    turns.append((norm_role(e.get("role")), e["text"]))
    else:
        data = json.loads(f.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            data = data.get("turns") or data.get("messages") or data.get("transcript") or []
        for e in data:
            if isinstance(e, dict):
                text = e.get("text") or e.get("content") or e.get("message") or ""
                turns.append((norm_role(e.get("role") or e.get("speaker")), text if isinstance(text, str) else json.dumps(text)))
    return [(i + 1, r, t) for i, (r, t) in enumerate(turns)]


def load_transcripts(path):
    out = {}
    for f in sorted(Path(path).iterdir()):
        if f.suffix in (".jsonl", ".json", ".txt"):
            turns = load_transcript(f)
            cid = f.stem.split("__run")[0]
            if f.suffix == ".json":
                try:
                    cid = str(record_id(json.loads(f.read_text(encoding="utf-8"))) or cid)
                except Exception:
                    pass
            out[cid] = (f, turns)
    return out


def schema_info(path):
    s = json.loads(Path(path).read_text(encoding="utf-8"))
    props = s.get("properties", s)
    enums = {k: [str(x) for x in v["enum"]] for k, v in props.items() if isinstance(v, dict) and isinstance(v.get("enum"), list)}
    return enums, list(s.get("required", [])), props


def first(rec, keys):
    for k in keys:
        if isinstance(rec, dict) and rec.get(k) not in (None, ""):
            return k, rec[k]
    return None, None


def flat_numbers(rec, prefix=""):
    """(field, number) pairs for numeric-looking values, skipping ids and timestamps."""
    out = []
    for k, v in (rec.items() if isinstance(rec, dict) else []):
        key = f"{prefix}{k}"
        if any(x in k.lower() for x in ("id", "sid", "time", "date", "phone", "number", "duration", "_at", "count", "score", "confidence")):
            continue
        if isinstance(v, dict):
            out += flat_numbers(v, key + ".")
        elif isinstance(v, bool):
            continue
        elif isinstance(v, (int, float)) and abs(v) >= 2:
            out.append((key, v))
        elif isinstance(v, str) and re.fullmatch(r"\s*[₹$]?\s*\d[\d,]*(\.\d+)?\s*", v):
            out.append((key, v))
    return out


def as_float(x):
    try:
        return float(re.sub(r"[^\d.]", "", str(x)))
    except ValueError:
        return None


def number_said(value, text):
    target = as_float(value)
    return any(as_float(m.group()) == target for m in NUM.finditer(text))


def check(records, transcripts, schema=None):
    F, checked, unmatched = [], 0, []
    enums, required, props = schema_info(schema) if schema else ({}, [], {})
    for cid, (rf, rec) in records.items():
        if not isinstance(rec, dict):
            continue
        loc = f"{rf.name}" if rf.is_file() and rf.suffix == ".json" and rf.stem == cid else f"{rf.name} [{cid}]"
        # schema checks need no transcript
        for field in required:
            if rec.get(field) in (None, "", []):
                F.append(finding("tools", f"postcall-missing-{field}-{cid}", f"Call {cid}: required field `{field}` is empty", "medium",
                                 origin="measured", evidence=[ev(rf, loc, json.dumps({field: rec.get(field)}))],
                                 impact="Downstream systems get an incomplete record for this call.",
                                 fix=f"Make the post-call prompt always fill `{field}`, with an explicit value for disconnected or partial calls."))
        for field, allowed in enums.items():
            v = rec.get(field)
            if v not in (None, "") and str(v) not in allowed:
                F.append(finding("tools", f"postcall-enum-{field}-{cid}", f"Call {cid}: `{field}` = `{v}` is not in the schema enum", "high",
                                 origin="measured", evidence=[ev(rf, loc, f"{field}={v}"), ev(schema, quote=f"enum={allowed}")],
                                 impact="Records with values outside the enum break CRM filters and reports.",
                                 fix=f"Map `{v}` to one of {allowed}, or add it to the enum."))
        t = transcripts.get(cid)
        if not t:
            unmatched.append(cid)
            continue
        checked += 1
        tf, turns = t
        caller = [(n, x) for n, r, x in turns if r == "caller"]
        _, outcome = first(rec, OUTCOME_KEYS)
        cb_key, cb = first(rec, CALLBACK_KEYS)
        outcome = str(outcome or "")

        if outcome and WRONG_NUMBER.search(outcome):
            hit = next(((n, x) for n, x in caller if FAMILY.search(x)), None)
            if hit:
                F.append(finding("tools", f"postcall-wrong-number-family-{cid}",
                                 f"Call {cid}: logged as `{outcome}`, but the person who answered is family or said the customer is away",
                                 "critical", origin="measured", confidence="medium",
                                 evidence=[ev(rf, loc, f"outcome={outcome}"), ev(tf, f"T{hit[0]}", hit[1])],
                                 impact="A valid customer is marked as a wrong number; nobody calls back and the CRM record stays wrong.",
                                 fix="Separate wrong person from 'customer not available': ask when to call back and log callback_requested."))
        time_turn = next(((n, x) for n, x in caller if TIME_WORDS.search(x)), None)
        if cb not in (None, "") and not time_turn:
            F.append(finding("tools", f"postcall-callback-not-said-{cid}", f"Call {cid}: record has `{cb_key}` = `{cb}`, but the caller never said a time or day",
                             "high", origin="measured", confidence="medium",
                             evidence=[ev(rf, loc, f"{cb_key}={cb}"), ev(tf, quote=f"{len(caller)} caller turn(s), no time expression")],
                             impact="A callback is scheduled at a time the customer never agreed to.",
                             fix="Only fill callback_time from the caller's own words; leave it empty when they gave none."))
        if CALLBACK_OUTCOME.search(outcome) and cb in (None, "") and time_turn:
            F.append(finding("tools", f"postcall-callback-lost-{cid}", f"Call {cid}: caller gave a time but the record has no callback time",
                             "high", origin="measured", confidence="medium",
                             evidence=[ev(rf, loc, f"outcome={outcome}, callback empty"), ev(tf, f"T{time_turn[0]}", time_turn[1])],
                             impact="The time the customer asked for is lost; the callback happens at a random time or not at all.",
                             fix="Capture the caller's time in callback_time (resolve relative days with the current date in context)."))
        all_text = " ".join(x for _, _, x in turns)
        for field, val in flat_numbers(rec):
            if not number_said(val, all_text):
                F.append(finding("tools", f"postcall-number-{field}-{cid}", f"Call {cid}: `{field}` = `{val}` doesn't appear anywhere in the call",
                                 "medium", origin="measured", confidence="low",
                                 evidence=[ev(rf, loc, f"{field}={val}"), ev(tf, quote="value not found in transcript (digits)")],
                                 impact="The record may contain a value the model made up.",
                                 fix="Check the call; if the number was spoken in words, ignore. Otherwise tell the post-call prompt to use null when not said."))
    return F, checked, unmatched


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--records", required=True)
    ap.add_argument("--transcripts", required=True)
    ap.add_argument("--schema")
    ap.add_argument("--out", default="evals")
    args = ap.parse_args()
    records = load_records(args.records)
    transcripts = load_transcripts(args.transcripts)
    F, checked, unmatched = check(records, transcripts, args.schema)
    status = "evaluated" if checked else "partial"
    res = module_result("tools", F, status=status, origin="measured",
                        metrics={"postcall_records": len(records), "postcall_checked_against_transcript": checked,
                                 "postcall_unmatched": unmatched[:50]},
                        inputs=[x for x in (args.records, args.transcripts, args.schema) if x],
                        summary=f"Post-call data check: {checked} of {len(records)} record(s) compared with their transcript.")
    path = write_module(args.out, res, suffix="postcall")
    crit = sum(f["severity"] == "critical" for f in F)
    print(f"post-call: {checked}/{len(records)} record(s) checked, {len(F)} finding(s) ({crit} critical). Wrote {path}")
    if unmatched:
        print(f"  no transcript for: {', '.join(unmatched[:10])}{' …' if len(unmatched) > 10 else ''}")


if __name__ == "__main__":
    main()
