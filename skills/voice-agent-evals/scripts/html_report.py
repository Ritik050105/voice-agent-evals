#!/usr/bin/env python3
"""Render report.json as one self-contained HTML file (no scripts, fonts or network requests).

Called by build_report.py --html; also runs on its own:
  html_report.py evals/report.json --out evals/REPORT.html
"""
import argparse
import html
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import TITLES  # noqa: E402

SEV_ORDER = ["critical", "high", "medium", "low", "info"]
SEV_LABEL = {"critical": "Critical", "high": "High", "medium": "Medium", "low": "Low", "info": "Info"}
VERDICT_CLASS = {"NOT READY": "bad", "FIX BEFORE LAUNCH": "warn", "INCOMPLETE": "warn", "READY FOR PILOT": "good"}

CSS = """
:root{--bg:#fafaf9;--fg:#1c1917;--muted:#57534e;--card:#fff;--line:#e7e5e4;
--crit:#b91c1c;--high:#c2410c;--med:#a16207;--low:#57534e;--good:#15803d}
@media (prefers-color-scheme:dark){:root{--bg:#1c1917;--fg:#f5f5f4;--muted:#a8a29e;--card:#292524;--line:#44403c;
--crit:#f87171;--high:#fb923c;--med:#facc15;--low:#a8a29e;--good:#4ade80}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.55 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
main{max-width:960px;margin:0 auto;padding:32px 20px 64px}h1{font-size:22px;margin:0 0 4px}h2{font-size:17px;margin:32px 0 12px}
.muted{color:var(--muted)}.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:16px 18px;margin:10px 0}
.verdict{font-size:20px;font-weight:700}.bad{color:var(--crit)}.warn{color:var(--high)}.good{color:var(--good)}
table{width:100%;border-collapse:collapse;font-size:14px}th,td{text-align:left;padding:8px 6px;border-bottom:1px solid var(--line)}
th{color:var(--muted);font-weight:600}td.num{text-align:right;font-variant-numeric:tabular-nums}
.pill{display:inline-block;padding:1px 8px;border-radius:999px;font-size:12px;font-weight:600;border:1px solid currentColor}
.critical{color:var(--crit)}.high{color:var(--high)}.medium{color:var(--med)}.low,.info{color:var(--low)}
.finding h3{font-size:15px;margin:0 0 6px}.ev{font:13px/1.45 ui-monospace,Menlo,Consolas,monospace;color:var(--muted);white-space:pre-wrap;word-break:break-word}
details summary{cursor:pointer;font-weight:600}ul{padding-left:20px}
"""


def e(s):
    return html.escape(str(s if s is not None else ""))


def finding_html(f):
    evs = "".join(f"<div class='ev'>{e(x.get('source'))}{(' ' + e(x.get('location'))) if x.get('location') else ''}"
                  f"{(': ' + e(x.get('quote'))) if x.get('quote') else ''}</div>" for x in f.get("evidence", [])[:3])
    return (f"<div class='card finding'><h3><span class='pill {e(f['severity'])}'>{SEV_LABEL[f['severity']]}</span> {e(f['title'])}</h3>"
            f"<div class='muted'>{e(TITLES.get(f['module'], f['module']))} · {e(f.get('confidence'))} confidence · {e(f.get('origin'))}</div>"
            f"{evs}"
            f"{'<p><b>Why it matters:</b> ' + e(f['impact']) + '</p>' if f.get('impact') else ''}"
            f"{'<p><b>Fix:</b> ' + e(f['fix']) + '</p>' if f.get('fix') else ''}</div>")


def decisions_html(rep):
    ds = rep.get("decisions") or []
    if not ds:
        return ""
    out = []
    for d in ds:
        opts = "".join(f"<li><b>{e(o.get('choice'))}</b><br>Pros: {e('; '.join(o.get('pros') or []) or '–')}<br>"
                       f"Cons: {e('; '.join(o.get('cons') or []) or '–')}</li>" for o in d.get("options") or [])
        out.append(f"<div class='card finding'><h3><span class='pill'>{e(d.get('status', 'open'))}</span> {e(d.get('question'))}</h3>"
                   f"<div class='ev'>{e(d.get('source'))}{(': ' + e(d.get('quote'))) if d.get('quote') else ''}</div>"
                   f"{'<p>' + e(d['why_it_matters']) + '</p>' if d.get('why_it_matters') else ''}<ul>{opts}</ul>"
                   f"{'<p><b>Suggested:</b> ' + e(d['recommendation']) + '</p>' if d.get('recommendation') else ''}"
                   f"{'<p><b>Owner:</b> ' + e(d['answer']) + '</p>' if d.get('answer') else ''}</div>")
    return "<h2>Is this intentional?</h2>" + "".join(out)


def render(rep, generated=""):
    v = rep["verdict"]
    counts = rep.get("counts", {})
    findings = sorted(rep.get("findings", []), key=lambda f: SEV_ORDER.index(f["severity"]))
    top = [f for f in findings if f["severity"] in ("critical", "high", "medium")][:15]
    rows = []
    for m, title in TITLES.items():
        r = rep.get("modules", {}).get(m)
        if not r:
            rows.append(f"<tr><td>{title}</td><td class='muted'>not evaluated</td><td class='num'>–</td>" + "<td class='num'></td>" * 4 + "</tr>")
            continue
        c = {s: sum(1 for f in findings if f["module"] == m and f["severity"] == s) for s in SEV_ORDER}
        rows.append(f"<tr><td>{title}</td><td>{e(r['status'].replace('_', ' '))}</td><td class='num'>{e(r.get('score') if r.get('score') is not None else '–')}</td>"
                    + "".join(f"<td class='num {s}'>{c[s] or ''}</td>" for s in ("critical", "high", "medium", "low")) + "</tr>")
    cov = rep.get("outcome_coverage") or {}
    cov_html = ""
    if cov.get("reached"):
        items = "".join(f"<li><code>{e(r)}</code>: {n} call(s)</li>" for r, n in sorted(cov["reached"].items(), key=lambda x: -x[1]))
        never = (f"<p><b>Never reached:</b> {', '.join('<code>' + e(r) + '</code>' for r in cov['never_reached'])}</p>"
                 if cov.get("never_reached") else "")
        cov_html = f"<h2>Outcome coverage</h2><div class='card'><ul>{items}</ul>{never}</div>"
    details = "".join(f"<details class='card'><summary>{e(TITLES.get(m, m))} ({len([f for f in findings if f['module'] == m])})</summary>"
                      + "".join(f"<p class='muted'>{e(s)}</p>" for s in r.get("summaries", []))
                      + "".join(finding_html(f) for f in findings if f["module"] == m) + "</details>"
                      for m, r in rep.get("modules", {}).items())
    count_line = " · ".join(f"<span class='{s}'>{counts[s]} {s}</span>" for s in SEV_ORDER if counts.get(s)) or "No findings."
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(rep.get('title'))}: voice agent evaluation</title><style>{CSS}</style></head>
<body><main>
<h1>Voice agent evaluation: {e(rep.get('title'))}</h1><div class="muted">{e(generated)} · voice-agent-evals</div>
<div class="card"><div class="verdict {VERDICT_CLASS.get(v, '')}">{e(v)}</div><p>{e(rep.get('why'))}</p><div>{count_line}</div></div>
<h2>Scorecard</h2><div class="card"><table><thead><tr><th>Module</th><th>Status</th><th class="num">Score</th>
<th class="num">Critical</th><th class="num">High</th><th class="num">Medium</th><th class="num">Low</th></tr></thead><tbody>{''.join(rows)}</tbody></table></div>
<h2>Fix these first</h2>{''.join(finding_html(f) for f in top) or "<p class='muted'>Nothing above low severity.</p>"}
{decisions_html(rep)}
{cov_html}
<h2>Details by module</h2>{details}
<p class="muted">Findings about something missing cite the search that found nothing. Low-confidence findings should be confirmed on a real call.</p>
</main></body></html>
"""


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("report", help="report.json")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()
    rep = json.loads(Path(args.report).read_text(encoding="utf-8"))
    out = Path(args.out or Path(args.report).with_name("REPORT.html"))
    out.write_text(render(rep), encoding="utf-8")
    print(f"Wrote {out}")


if __name__ == "__main__":
    main()
