#!/usr/bin/env python3
"""Measure transcription accuracy: word/character error rate and whether key facts survived.

Needs human-checked reference transcripts next to what the STT produced for the same audio.
Input: a JSONL file, one utterance per line:
  {"id": "c1-t4", "reference": "...", "hypothesis": "...", "entities": ["four thirty", "Ravi"], "group": "noisy"}
`entities` (names, numbers, dates that matter) and `group` (accent, noise, language) are optional.

WER counts a different but valid spelling as an error, so for code-mixed or romanized speech use the
entity score and CER first, and normalise spelling in the references.

Usage: score_stt.py pairs.jsonl [--max-wer 0.15] [--min-entity 0.95] [--out evals]
"""
import argparse
import json
import sys
import unicodedata
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import ev, finding, module_result, write_module  # noqa: E402


def norm(s):
    s = unicodedata.normalize("NFKC", s).lower()
    # keep letters, digits and combining marks (vowel signs in Indic scripts are marks, not punctuation)
    return " ".join("".join(ch if unicodedata.category(ch)[0] in "LNM" else " " for ch in s).split())


def edits(a, b):
    prev = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        cur = [i]
        for j, y in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[-1] + 1, prev[j - 1] + (x != y)))
        prev = cur
    return prev[-1]


def score(rows):
    g = defaultdict(lambda: {"utterances": 0, "words": 0, "word_errors": 0, "chars": 0, "char_errors": 0, "entities": 0, "entities_kept": 0})
    lost = []
    for r in rows:
        ref, hyp = norm(r["reference"]), norm(r["hypothesis"])
        w, c = edits(ref.split(), hyp.split()), edits(ref, hyp)
        kept = [f" {norm(e)} " in f" {hyp} " for e in r.get("entities") or []]
        lost += [(r, e) for e, k in zip(r.get("entities") or [], kept) if not k]
        for name in {"all", r.get("group") or "all"}:
            x = g[name]
            x["utterances"] += 1
            x["words"] += len(ref.split())
            x["word_errors"] += w
            x["chars"] += len(ref)
            x["char_errors"] += c
            x["entities"] += len(kept)
            x["entities_kept"] += sum(kept)
    for x in g.values():
        x["wer"] = round(x["word_errors"] / x["words"], 3) if x["words"] else None
        x["cer"] = round(x["char_errors"] / x["chars"], 3) if x["chars"] else None
        x["entity_accuracy"] = round(x["entities_kept"] / x["entities"], 3) if x["entities"] else None
    return dict(g), lost


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pairs")
    ap.add_argument("--max-wer", type=float, default=0.15, help="starting point, not a standard; set your own from a baseline")
    ap.add_argument("--min-entity", type=float, default=0.95)
    ap.add_argument("--out", default="evals")
    args = ap.parse_args()
    rows = []
    for i, l in enumerate(Path(args.pairs).read_text(encoding="utf-8").splitlines(), 1):
        if l.strip():
            try:
                r = json.loads(l)
                r["reference"], r["hypothesis"]
            except (json.JSONDecodeError, KeyError, TypeError) as e:
                sys.exit(f"error: {args.pairs} line {i}: needs JSON with reference and hypothesis ({e})")
            rows.append(r)
    if not rows:
        sys.exit(f"error: {args.pairs} has no utterances")
    groups, lost = score(rows)
    F = []
    for name, x in sorted(groups.items()):
        if x["wer"] is not None and x["wer"] > args.max_wer:
            F.append(finding("pipeline", f"stt-wer-{name}", f"Word error rate is {x['wer']:.0%} ({name}, {x['utterances']} utterances)", "medium", origin="measured",
                             evidence=[ev(args.pairs, name, f"{x['word_errors']} errors in {x['words']} words; CER {x['cer']:.0%}")],
                             impact="The model answers what was transcribed, not what was said.", fix="Compare STT models and language settings on this same set; add names and terms as keyterms."))
    a = groups["all"]["entity_accuracy"]
    if a is not None and a < args.min_entity:
        F.append(finding("pipeline", "stt-entities", f"Only {a:.0%} of names, numbers and dates were transcribed correctly", "high", origin="measured",
                         evidence=[ev(args.pairs, r.get("id", ""), f"said '{e}', got '{r['hypothesis']}'") for r, e in lost[:4]],
                         impact="Bookings, amounts and callbacks are recorded wrong.", fix="Have the agent read critical values back; add keyterms; capture phone numbers by keypad."))
    write_module(args.out, module_result("pipeline", F, origin="measured", metrics={"stt_accuracy": groups}, inputs=[args.pairs],
                                         summary=f"STT accuracy on {len(rows)} utterances: WER {groups['all']['wer']}, CER {groups['all']['cer']}, entities {a}"), "stt")
    for name, x in sorted(groups.items()):
        print(f"  {name:<14} n={x['utterances']:<4} WER={x['wer']} CER={x['cer']} entities={x['entity_accuracy']}")


if __name__ == "__main__":
    main()
