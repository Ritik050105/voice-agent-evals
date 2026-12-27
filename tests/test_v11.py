#!/usr/bin/env python3
"""Tests for v1.1: post-call data checks, mono warning, CI fail-on, prompt length lint, personas, action."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / "skills" / "voice-agent-evals"
S = SKILL / "scripts"
sys.path.insert(0, str(S))
sys.path.insert(0, str(ROOT / "tests"))
import audio_fixtures  # noqa: E402
import check_postcall  # noqa: E402
import lint_prompt  # noqa: E402

SCHEMA = {"type": "object", "required": ["call_outcome", "summary"],
          "properties": {"call_outcome": {"type": "string", "enum": ["feedback_completed", "wrong_number", "callback_requested"]},
                         "callback_time": {"type": "string"}, "summary": {"type": "string"}, "rating": {"type": "integer"}}}


def run(*args, check=True):
    p = subprocess.run([sys.executable, *map(str, args)], capture_output=True, encoding="utf-8")
    if check and p.returncode:
        raise AssertionError(f"{args[0]} failed:\n{p.stdout}\n{p.stderr}")
    return p


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")


class TestPostCall(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        t = cls.tmp = Path(tempfile.mkdtemp())
        tr, rc = t / "transcripts", t / "records"
        # 1. family member logged as wrong number (txt transcript)
        write(tr / "c1.txt", "Agent: Am I speaking with Ravi garu?\nCaller: No, I'm his wife, he's not home. Call in the evening.\n")
        write(rc / "c1.json", {"call_outcome": "wrong_number", "summary": "wrong number"})
        # 2. callback time in record that nobody said (skill jsonl transcript)
        write(tr / "c2.jsonl", "\n".join(json.dumps(e) for e in [
            {"type": "turn", "role": "agent", "text": "Can we talk for two minutes?"},
            {"type": "turn", "role": "caller", "text": "I'm busy, call me back."}]))
        write(rc / "c2.json", {"call_outcome": "callback_requested", "callback_time": "2026-12-28 17:00", "summary": "busy"})
        # 3. time said (Telugu) but not captured
        write(tr / "c3.json", {"call_id": "c3", "messages": [
            {"role": "assistant", "content": "Meeku ye time lo call cheyamantaru?"},
            {"role": "user", "content": "Repu sayantram five ki cheyandi."}]})
        write(rc / "c3.json", {"call_outcome": "callback_requested", "summary": "callback"})
        # 4. enum violation, missing summary, invented rating; plus a clean call
        write(tr / "c4.txt", "Agent: Ten ki entha rating istaru?\nCustomer: Eight andi.\n")
        write(rc / "c4.json", {"call_outcome": "completed", "summary": "", "rating": 9})
        write(tr / "c5.txt", "Agent: Rating out of ten?\nCustomer: 8\nAgent: Thanks.\n")
        write(rc / "c5.json", {"call_outcome": "feedback_completed", "summary": "rated 8", "rating": 8})
        write(t / "schema.json", SCHEMA)
        cls.ev = t / "evals"
        run(S / "check_postcall.py", "--records", rc, "--transcripts", tr, "--schema", t / "schema.json", "--out", cls.ev)
        cls.res = json.loads((cls.ev / "modules" / "tools.postcall.json").read_text(encoding="utf-8"))
        cls.ids = {f["id"]: f for f in cls.res["findings"]}

    def test_family_wrong_number_is_critical(self):
        f = self.ids["tools.postcall-wrong-number-family-c1"]
        self.assertEqual(f["severity"], "critical")
        self.assertIn("T2", [e["location"] for e in f["evidence"]])

    def test_callback_not_said(self):
        self.assertEqual(self.ids["tools.postcall-callback-not-said-c2"]["severity"], "high")

    def test_callback_lost_telugu(self):
        self.assertIn("tools.postcall-callback-lost-c3", self.ids)

    def test_schema_checks(self):
        self.assertIn("tools.postcall-enum-call_outcome-c4", self.ids)
        self.assertIn("tools.postcall-missing-summary-c4", self.ids)

    def test_numbers(self):
        self.assertIn("tools.postcall-number-rating-c4", self.ids)   # 9 never said
        self.assertFalse([i for i in self.ids if i.endswith("-c5")])  # clean call: nothing

    def test_all_matched(self):
        self.assertEqual(self.res["metrics"]["postcall_checked_against_transcript"], 5)

    def test_number_matching(self):
        self.assertTrue(check_postcall.number_said("5000", "I'll pay 5,000 next week"))
        self.assertFalse(check_postcall.number_said("5000", "I'll pay 5 next week"))

    def test_records_as_jsonl(self):
        t = self.tmp / "jsonl"
        write(t / "records.jsonl", json.dumps({"call_id": "c1", "call_outcome": "wrong_number", "summary": "x"}) + "\n")
        recs = check_postcall.load_records(t / "records.jsonl")
        self.assertIn("c1", recs)

    def test_audit_runs_postcall(self):
        ev = self.tmp / "ev2"
        run(S / "audit.py", "--transcripts", self.tmp / "transcripts", "--records", self.tmp / "records",
            "--post-call", self.tmp / "schema.json", "--out", ev)
        self.assertTrue((ev / "modules" / "tools.postcall.json").exists())


class TestReport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp())
        rec = audio_fixtures.write_fixtures(cls.tmp / "rec")
        cls.ev = cls.tmp / "evals"
        run(S / "analyze_audio.py", rec, "--out", cls.ev)

    def test_mono_finding_and_banner(self):
        res = json.loads((self.ev / "modules" / "recordings.measured.json").read_text(encoding="utf-8"))
        monos = [r for r in res["metrics"]["files"] if r["mode"].startswith("mono")]
        ids = {f["id"] for f in res["findings"]}
        if monos:
            self.assertIn("recordings.mono-recordings", ids)
            run(S / "build_report.py", "--evals", self.ev, "--title", "t")
            self.assertIn("recording(s) are mono", (self.ev / "REPORT.md").read_text(encoding="utf-8"))
        else:
            self.assertNotIn("recordings.mono-recordings", ids)

    def test_fail_on_and_summary(self):
        ev = self.tmp / "crit"
        write(ev / "modules" / "intent.json", {"module": "intent", "status": "evaluated", "origin": "model", "findings": [
            {"id": "intent.x", "module": "intent", "title": "Call never ends", "severity": "critical", "confidence": "high",
             "origin": "model", "evidence": [{"source": "p.md", "location": "3", "quote": "q"}], "impact": "", "fix": ""}]})
        p = run(S / "build_report.py", "--evals", ev, "--fail-on", "critical", check=False)
        self.assertEqual(p.returncode, 1)
        self.assertIn("NOT READY", (ev / "summary.md").read_text(encoding="utf-8"))
        self.assertEqual(run(S / "build_report.py", "--evals", ev, check=False).returncode, 0)  # default never


class TestLintAndDocs(unittest.TestCase):
    def test_length_uses_tokens(self):
        long_romanized = ("andi " * 3000)  # 3000 words, ~3.7k tokens: under the 8k limit
        found, _, _ = lint_prompt.lint(long_romanized)
        self.assertNotIn("prompt_length", [f["id"] for f in found])
        found, _, _ = lint_prompt.lint("word " * 9000)
        f = next(f for f in found if f["id"] == "prompt_length")
        self.assertIn("tokens", f["evidence"])

    def test_personas_present(self):
        text = (SKILL / "references" / "personas.md").read_text(encoding="utf-8")
        for pid in ("changes-mind", "family-callback", "repeat-please", "noisy-second-speaker"):
            self.assertIn(f"`{pid}`", text)

    def test_action_inputs(self):
        text = (ROOT / "action.yml").read_text(encoding="utf-8")
        for key in ("fail-on:", "records:", "transcripts:", "audit.py", "build_report.py", "summary.md"):
            self.assertIn(key, text)


if __name__ == "__main__":
    unittest.main()
