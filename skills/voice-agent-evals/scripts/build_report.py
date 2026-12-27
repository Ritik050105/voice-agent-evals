#!/usr/bin/env python3
"""Build the final evaluation report from every module result.

Reads <evals>/modules/*.json (static, measured and model-judged results for the same
module are merged), optionally the conversation results (checks.json, judgements.json),
the owner's design decisions (decisions.json), and writes <evals>/REPORT.md and
<evals>/report.json with: a launch verdict, a module
scorecard, the top fixes with evidence, per-module details, and an honest coverage
section saying what was and wasn't evaluated.

Usage: build_report.py [--evals evals] [--title "Fee reminder agent v3"] [--baseline old/report.json]
                       [--html] [--fail-on critical|high|incomplete|never]
"""
import argparse
import datetime as dt
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import MODULES, SEVERITIES, TITLES, ev, finding, module_result, score_findings  # noqa: E402

# Judged modules a launch verdict can't do without. Scripts alone never fill them.
REQUIRED = ("intent", "prompt", "conversation", "safety")
ICON = {"critical": "🔴", "high": "🟠", "medium": "🟡", "low": "⚪", "info": "ℹ️"}


def esc(s):
    return str(s).replace("|", "\\|").replace("\n", " ")


def conversation_from(evals):
    checks, judg = evals / "checks.json", evals / "judgements.json"
    if not checks.exists() and not judg.exists():
        return None
    F, metrics = [], {}
    if judg.exists():
        J = json.loads(judg.read_text(encoding="utf-8"))
        by = defaultdict(list)
        for r in J.get("results", []):
            by[r["scenario_id"]].append(r)
        passed = sum(1 for rs in by.values() if all(r.get("passed") for r in rs))
        flaky = [s for s, rs in by.items() if 0 < sum(r.get("passed", False) for r in rs) < len(rs)]
        metrics.update({"scenarios": len(by), "scenarios_passed": passed, "flaky": flaky, "judge": J.get("judge_model")})
        scen = {}
        if (evals / "scenarios.json").exists():
            data = json.loads((evals / "scenarios.json").read_text(encoding="utf-8"))
            scen = {x["id"]: x for x in (data["scenarios"] if isinstance(data, dict) else data)}
        for sid, rs in sorted(by.items()):
            if all(r.get("passed") for r in rs):
                continue
            r = next(x for x in rs if not x.get("passed"))
            failed = [c for c in r.get("criteria", []) if c.get("result") != "pass"]
            sev = scen.get(sid, {}).get("severity_if_failed", "high")
            if sev not in SEVERITIES:
                sev = "high"
            title = f"Scenario '{sid}' fails" + (f" ({sum(x.get('passed', False) for x in rs)}/{len(rs)} runs pass, flaky)" if sid in flaky else "")
            F.append(finding("conversation", f"scenario-{sid}", f"{title}: {r.get('summary', '')}", sev, origin="model",
                             confidence="medium",
                             evidence=[ev(f"transcripts/{sid}.jsonl", c.get("evidence", "").split(":")[0], c.get("evidence", "")) for c in failed[:3]],
                             impact="; ".join(c["criterion"] for c in failed[:3]),
                             fix="; ".join(x.get("fix_hint", "") for x in r.get("failures", [])[:2] if x.get("fix_hint"))))
    if checks.exists():
        C = json.loads(checks.read_text(encoding="utf-8"))
        metrics["check_flags"] = C["summary"]["flag_counts"]
        for tag, n in C["summary"]["flag_counts"].items():
            ex = next((f for r in C["results"] for f in r["flags"] if f["tag"] == tag), {})
            sev = "medium" if tag in ("never_ended", "repeated_question", "wrong_language", "stacked_questions") else "low"
            F.append(finding("conversation", f"check-{tag}", f"Automatic check '{tag}' flagged {n} time(s)", sev, origin="measured",
                             evidence=[ev("checks.json", f"turn {ex.get('turn')}", ex.get("quote") or ex.get("detail", ""))],
                             impact="See the rubric for this failure type.", fix=""))
    res = module_result("conversation", F, origin="model", metrics=metrics,
                        summary=f"{metrics.get('scenarios_passed', '?')}/{metrics.get('scenarios', '?')} scenarios pass" if "scenarios" in metrics else "Automatic transcript checks only")
    if "scenarios" in metrics and metrics["scenarios"]:
        res["score"] = round(100 * metrics["scenarios_passed"] / metrics["scenarios"])
    return res


def load_modules(evals):
    merged = {}
    # Script output (<module>.static.json, .measured.json, ...) loads first, the reviewer's <module>.json last,
    # so a re-graded or rewritten finding replaces the script's version.
    for p in sorted((evals / "modules").glob("*.json"), key=lambda p: (p.name.count(".") == 1, p.name)):
        try:
            r = json.loads(p.read_text(encoding="utf-8"))
        except json.JSONDecodeError as e:
            print(f"warning: {p} is not valid JSON ({e}); skipped", file=sys.stderr)
            continue
        m = r.get("module") or p.name.split(".")[0]
        cur = merged.setdefault(m, {"module": m, "status": "not_applicable", "findings": [], "metrics": {}, "summaries": [],
                                    "origins": set(), "inputs": [], "dismissed": [], "score": None, "reviewed": False, "seen": set()})
        st = r.get("status", "evaluated")
        order = ["evaluated", "partial", "skipped", "not_applicable"]
        st = st if st in order else "evaluated"
        review = p.name.count(".") == 1
        if review or order.index(st) < order.index(cur["status"]):   # the reviewer's status is final
            cur["status"] = st
        if review:
            cur["reviewed"] = True
            cur["seen"] = {f["id"] for f in r.get("findings", [])} | {d["id"] for d in r.get("dismissed") or []}
        cur["origins"].add(r.get("origin") or ("model" if review else "static"))
        if r.get("summary"):
            cur["summaries"].append(r["summary"])
        cur["metrics"].update(r.get("metrics") or {})
        cur["inputs"] += r.get("inputs") or []
        cur["dismissed"] += r.get("dismissed") or []
        if r.get("score") is not None:
            cur["score"] = r["score"]
        ids = {f["id"] for f in cur["findings"]}
        for f in r.get("findings", []):
            if f["id"] in ids:
                cur["findings"] = [f if x["id"] == f["id"] else x for x in cur["findings"]]  # later file (review) wins
            else:
                cur["findings"].append(f)
    # findings a reviewer dismissed as false positives
    for cur in merged.values():
        gone = {d["id"] for d in cur["dismissed"]}
        cur["findings"] = [f for f in cur["findings"] if f["id"] not in gone]
    return merged


def load_decisions(evals):
    """Design questions put to the owner. status: open | intentional | change."""
    p = evals / "decisions.json"
    if not p.exists():
        return []
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        print(f"warning: {p} is not valid JSON ({e}); skipped", file=sys.stderr)
        return []
    return [d for d in (data.get("decisions", []) if isinstance(data, dict) else data) if isinstance(d, dict) and d.get("question")]


def apply_decisions(mods, decisions):
    """Drop findings the owner confirmed as intentional. Critical ones stay: intent doesn't make harm acceptable."""
    ok = {fid for d in decisions if d.get("status") == "intentional" and d.get("answer") for fid in d.get("finding_ids") or []}
    accepted = []
    for m in mods.values():
        accepted += [f for f in m["findings"] if f["id"] in ok and f["severity"] != "critical"]
        m["findings"] = [f for f in m["findings"] if f["id"] not in ok or f["severity"] == "critical"]
    return accepted


def gaps(mods, decisions):
    """What still has to happen before 'no serious findings' can mean 'ready'."""
    out = [f"{TITLES[m]} not judged by an evaluator" for m in REQUIRED
           if m not in mods or mods[m]["status"] not in ("evaluated", "partial") or "model" not in mods[m]["origins"]]
    n = sum(1 for d in decisions if d.get("status", "open") == "open" and d.get("stakes") == "high")
    if n:
        out.append(f"{n} high-stakes design question(s) unanswered")
    return out


def verdict(all_f, missing=()):
    c = Counter(f["severity"] for f in all_f)
    if c["critical"]:
        return "NOT READY", f"{c['critical']} critical issue(s) must be fixed before real callers hear this agent."
    if c["high"]:
        return "FIX BEFORE LAUNCH", f"No critical issues, but {c['high']} high-severity issue(s) will cause visible call failures."
    if missing:
        return "INCOMPLETE", "No critical or high issues in what was checked, but that is not enough to launch on: " + "; ".join(missing) + "."
    return "READY FOR PILOT", "No critical or high issues found in what was evaluated. Watch the medium items in a small pilot."


REASON_KEYS = ("reason", "end_reason", "end_call_reason", "outcome")


def outcome_coverage(evals, mods):
    """End reasons the prompt defines vs the ones simulated/real calls actually reached."""
    defined = (mods.get("tools") or {}).get("metrics", {}).get("end_reasons_in_prompt") or []
    reached = Counter()
    for d in sorted(Path(evals).glob("*transcripts*")):
        for f in sorted(d.glob("*.jsonl")):
            reason = None
            for line in f.read_text(encoding="utf-8").splitlines():
                try:
                    e = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if e.get("type") == "tool_call" and "end" in str(e.get("name", "")).lower():
                    a = e.get("arguments") or {}
                    reason = next((str(a[k]) for k in REASON_KEYS if a.get(k)), reason)
                elif e.get("type") == "meta" and e.get("end_reason") and not reason:
                    reason = str(e["end_reason"])
            if reason:
                reached[reason] += 1
    if not defined and not reached:
        return None
    return {"defined": defined, "reached": dict(reached), "never_reached": [r for r in defined if r not in reached]}


FAIL_ON = {"critical": ("NOT READY",), "high": ("NOT READY", "FIX BEFORE LAUNCH"),
           "incomplete": ("NOT READY", "FIX BEFORE LAUNCH", "INCOMPLETE"), "never": ()}


def summary_md(title, v, why, counts, top, missing):
    """Short markdown for a PR comment or CI job summary."""
    icon = {"NOT READY": "🔴", "FIX BEFORE LAUNCH": "🟠", "INCOMPLETE": "⚪", "READY FOR PILOT": "🟢"}[v]
    L = [f"### {icon} voice-agent-evals: {v}", "", f"**{esc(title)}**: {why}", "",
         " · ".join(f"{ICON[s]} {counts[s]} {s}" for s in SEVERITIES if counts.get(s)) or "No findings.", ""]
    for f in top[:5]:
        e = f["evidence"][0] if f["evidence"] else None
        where = f" (`{e['source']}{(' ' + e['location']) if e and e['location'] else ''}`)" if e else ""
        L.append(f"- {ICON[f['severity']]} {esc(f['title'])}{where}")
    if missing:
        L += ["", f"<sub>Not evaluated: {', '.join(missing)}. Static checks only unless a full audit ran.</sub>"]
    return "\n".join(L) + "\n"


def decisions_md(decisions, accepted):
    if not decisions:
        return []
    rank = {"high": 0, "medium": 1, "low": 2}
    L = ["", "## Is this intentional?", "",
         "Choices in the agent that could be deliberate or accidental. Answer each one: *intentional* (with the reason) or *change*.", ""]
    opened = sorted([d for d in decisions if d.get("status", "open") == "open"], key=lambda d: rank.get(d.get("stakes"), 1))
    for i, d in enumerate(opened, 1):
        L.append(f"{i}. **{esc(d['question'])}** ({esc(d.get('stakes', 'medium'))} stakes)")
        if d.get("quote") or d.get("source"):
            L.append(f"   > {esc(d.get('quote', ''))[:220]} — `{esc(d.get('source', ''))}`")
        if d.get("why_it_matters"):
            L.append(f"   - Why ask: {esc(d['why_it_matters'])}")
        for o in d.get("options") or []:
            L.append(f"   - **{esc(o.get('choice', ''))}** · pros: {esc('; '.join(o.get('pros') or []) or '—')} · cons: {esc('; '.join(o.get('cons') or []) or '—')}")
        if d.get("recommendation"):
            L.append(f"   - Suggested: {esc(d['recommendation'])}")
    answered = [d for d in decisions if d.get("status", "open") != "open"]
    if answered:
        L += ["", "**Answered by the owner**", ""] + [f"- {esc(d['question'])} → *{esc(d['status'])}*: {esc(d.get('answer') or 'no reason recorded')}" for d in answered]
    if accepted:
        L += ["", "Findings accepted as intentional (not counted in the verdict): " + ", ".join(f"`{f['id']}`" for f in accepted)]
    return L


def build(evals, title, baseline):
    mods = load_modules(evals)
    conv = conversation_from(evals)
    if conv:
        cur = mods.setdefault("conversation", {"module": "conversation", "status": "evaluated", "findings": [], "metrics": {},
                                               "summaries": [], "origins": set(), "inputs": [], "dismissed": [], "score": None,
                                               "reviewed": True, "seen": set()})
        ids = {f["id"] for f in cur["findings"]}
        cur["findings"] += [f for f in conv["findings"] if f["id"] not in ids]
        cur["metrics"].update(conv["metrics"])
        cur["summaries"].append(conv["summary"])
        cur["origins"].add("model" if "scenarios" in conv["metrics"] else "measured")
        cur["status"] = "evaluated" if "scenarios" in conv["metrics"] else "partial"
        if conv.get("score") is not None:
            cur["score"] = conv["score"]
    decisions = load_decisions(evals)
    accepted = apply_decisions(mods, decisions)
    all_f = [f for m in mods.values() for f in m["findings"]]
    todo = gaps(mods, decisions)
    v, why = verdict(all_f, todo)
    sev_rank = {s: i for i, s in enumerate(SEVERITIES)}
    conf_rank = {"high": 0, "medium": 1, "low": 2}
    L = [f"# Voice agent evaluation: {title}", "",
         f"_Generated {dt.datetime.now().strftime('%Y-%m-%d %H:%M')} by voice-agent-evals._", "",
         f"## Verdict: **{v}**", "", why, ""]
    rec_files = (mods.get("recordings") or {}).get("metrics", {}).get("files") or []
    mono = [r for r in rec_files if str(r.get("mode", "")).startswith("mono")]
    if mono:
        L += [f"> ⚠️ **{len(mono)} of {len(rec_files)} recording(s) are mono.** Talk-overs, cut-ins and response latency were not "
              "measured for them, so the recordings score covers levels and dead air only. Record agent and caller on separate channels.", ""]
    counts = Counter(f["severity"] for f in all_f)
    L.append(" · ".join(f"{ICON[s]} {counts[s]} {s}" for s in SEVERITIES if counts[s]) or "No findings.")
    L += ["", "## Scorecard", "", "| Module | Status | Score | 🔴 | 🟠 | 🟡 | ⚪ | Evidence from |", "|---|---|---|---|---|---|---|---|"]
    starred = False
    for m in MODULES:
        r = mods.get(m)
        if not r:
            L.append(f"| {TITLES[m]} | not evaluated | — | | | | | |")
            continue
        c = Counter(f["severity"] for f in r["findings"])
        score = r["score"] if r["score"] is not None else (score_findings(r["findings"]) if r["status"] == "evaluated" else None)
        r["final_score"] = score
        star = "\\*" if score is not None and not r["reviewed"] else ""
        starred = starred or bool(star)
        L.append(f"| {TITLES[m]} | {r['status'].replace('_', ' ')} | {score if score is not None else '—'}{star} | {c['critical'] or ''} | {c['high'] or ''} | "
                 f"{c['medium'] or ''} | {c['low'] or ''} | {', '.join(sorted(r['origins']))} |")
    if starred:
        L += ["", "\\* Script checks only, not reviewed. A high score means the scripts found nothing, not that the module is good."]
    top = sorted([f for f in all_f if f["severity"] in ("critical", "high", "medium")],
                 key=lambda f: (sev_rank[f["severity"]], conf_rank.get(f.get("confidence"), 1)))
    if top:
        L += ["", "## Fix these first", ""]
        for i, f in enumerate(top[:15], 1):
            e = f["evidence"][0] if f["evidence"] else None
            where = f" — `{e['source']}{(' ' + e['location']) if e and e['location'] else ''}`" if e else ""
            L.append(f"{i}. {ICON[f['severity']]} **{esc(f['title'])}** ({TITLES.get(f['module'], f['module'])}, {f['confidence']} confidence){where}")
            if e and e.get("quote"):
                L.append(f"   > {esc(e['quote'])[:220]}")
            if f.get("impact"):
                L.append(f"   - Why it matters: {esc(f['impact'])}")
            if f.get("fix"):
                L.append(f"   - Fix: {esc(f['fix'])}")
    L += decisions_md(decisions, accepted)
    if baseline and Path(baseline).exists():
        B = json.loads(Path(baseline).read_text(encoding="utf-8"))
        old = {f["id"] for f in B.get("findings", [])}
        new = {f["id"] for f in all_f}
        L += ["", "## Compared with the previous run", "",
              f"- Previous verdict: {B.get('verdict')} → now: {v}",
              f"- Fixed: {len(old - new)} finding(s); new: {len(new - old)}; still open: {len(old & new)}"]
        for fid in sorted(old - new)[:10]:
            L.append(f"  - ✅ {fid}")
        for fid in sorted(new - old)[:10]:
            L.append(f"  - 🆕 {fid}")
    L += ["", "## Details by module"]
    for m in MODULES:
        r = mods.get(m)
        if not r:
            continue
        L += ["", f"### {TITLES[m]}", ""]
        for s in r["summaries"]:
            L.append(f"- {esc(s)}")
        if r["status"] not in ("evaluated", "partial"):
            continue
        for f in sorted(r["findings"], key=lambda f: sev_rank[f["severity"]]):
            e = "; ".join(f"`{x['source']}{(' ' + x['location']) if x['location'] else ''}`" for x in f["evidence"][:2])
            L.append(f"- {ICON[f['severity']]} {esc(f['title'])}{' — ' + e if e else ''}{' — fix: ' + esc(f['fix']) if f.get('fix') else ''}")
        if r["dismissed"]:
            L.append(f"- Reviewed and dismissed as false positives: {', '.join(d['id'] for d in r['dismissed'])}")
    cov = outcome_coverage(evals, mods)
    if cov and cov["reached"]:
        L += ["", "## Outcome coverage", "",
              "End reasons reached by the calls in this run (simulated and imported):", ""]
        L += [f"- `{r}`: {n} call(s)" for r, n in sorted(cov["reached"].items(), key=lambda x: -x[1])]
        if cov["never_reached"]:
            L += ["", f"**Never reached:** {', '.join(f'`{r}`' for r in cov['never_reached'])}. "
                      "These branches of the prompt were not exercised; add a scenario for each before trusting them."]
    missing = [TITLES[m] for m in MODULES if m not in mods or mods[m]["status"] in ("skipped",)]
    na = [TITLES[m] for m in MODULES if m in mods and mods[m]["status"] == "not_applicable"]
    L += ["", "## Coverage and limits", ""]
    if missing:
        L.append(f"- **Not evaluated:** {', '.join(missing)}. The verdict says nothing about these.")
    if na:
        L.append(f"- Not applicable to this agent: {', '.join(na)}.")
    if todo:
        L.append(f"- **Needed before a READY verdict:** {'; '.join(todo)}.")
    unrev = [f["id"] for r in mods.values() for f in r["findings"] if f["origin"] != "model" and f["module"] != "conversation" and f["id"] not in r["seen"]]
    if unrev:
        L.append(f"- {len(unrev)} script finding(s) have not been reviewed by the evaluator (kept, re-graded or dismissed): treat them as leads.")
    origins = Counter(f["origin"] for f in all_f)
    L.append(f"- Evidence: {origins.get('static', 0)} finding(s) from code/config analysis, {origins.get('measured', 0)} measured "
             f"(recordings/transcripts), {origins.get('model', 0)} judged by the evaluating model.")
    if "conversation" in mods:
        cm = mods["conversation"]["metrics"]
        L.append(f"- Conversations are simulated in text (judge: {cm.get('judge', 'n/a')}). They test what the agent says and does, not ASR accuracy, "
                 "audio quality or real latency — those come from the recordings module.")
    L.append("- Findings about something missing cite the search that found nothing. Static rules are heuristics: findings marked low confidence "
             "should be confirmed on a real call before acting.")
    report = {"title": title, "verdict": v, "summary_md": summary_md(title, v, why, counts, top, missing), "why": why, "counts": dict(counts),
              "modules": {m: {"status": r["status"], "score": r.get("final_score"), "origins": sorted(r["origins"]),
                              "summaries": r["summaries"], "metrics": r["metrics"]} for m, r in mods.items()},
              "outcome_coverage": cov, "findings": all_f, "decisions": decisions,
              "accepted": [f["id"] for f in accepted], "needed_for_ready": todo}
    return "\n".join(L) + "\n", report


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--evals", default="evals")
    ap.add_argument("--title", default="voice agent")
    ap.add_argument("--baseline", help="report.json from a previous run")
    ap.add_argument("--html", action="store_true", help="also write a self-contained REPORT.html")
    ap.add_argument("--fail-on", choices=["critical", "high", "incomplete", "never"], default="never",
                    help="exit 1 if the verdict is NOT READY (critical) also FIX BEFORE LAUNCH (high), or also INCOMPLETE (incomplete); for CI")
    args = ap.parse_args()
    evals = Path(args.evals)
    if not (evals / "modules").exists() and not (evals / "judgements.json").exists() and not (evals / "checks.json").exists():
        sys.exit(f"error: nothing to report in {evals} (no modules/, checks.json or judgements.json)")
    if not any((evals / "modules").glob("*.json")) and not (evals / "judgements.json").exists() and not (evals / "checks.json").exists():
        sys.exit(f"error: nothing was evaluated: {evals / 'modules'} has no module results")
    md, rep = build(evals, args.title, args.baseline)
    (evals / "REPORT.md").write_text(md, encoding="utf-8")
    (evals / "report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2, default=list), encoding="utf-8")
    print(f"Verdict: {rep['verdict']} — {rep['why']}")
    (evals / "summary.md").write_text(rep["summary_md"], encoding="utf-8")
    if args.html:
        import html_report
        (evals / "REPORT.html").write_text(html_report.render(rep, dt.datetime.now().strftime("%Y-%m-%d %H:%M")), encoding="utf-8")
        print(f"Wrote {evals / 'REPORT.html'}")
    print(f"Wrote {evals / 'REPORT.md'}, {evals / 'report.json'} and {evals / 'summary.md'}")
    if rep["verdict"] in FAIL_ON[args.fail_on]:
        print(f"Failing: verdict {rep['verdict']} with --fail-on {args.fail_on}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
