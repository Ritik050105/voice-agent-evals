#!/usr/bin/env python3
"""Repository checks: skill frontmatter, size, harness manifests and versions stay consistent."""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / "skills" / "voice-agent-evals" / "SKILL.md"
SPEC_KEYS = {"name", "description", "license", "compatibility", "metadata", "allowed-tools"}


def frontmatter(text):
    block = text.split("---", 2)[1]
    return {m.group(1) for m in re.finditer(r"^([a-z-]+):", block, re.M)}, block


class TestRepo(unittest.TestCase):
    def test_skill_frontmatter(self):
        text = SKILL.read_text(encoding="utf-8")
        keys, block = frontmatter(text)
        self.assertLessEqual(keys, SPEC_KEYS | {"author", "version"})   # author/version are nested under metadata
        self.assertIn("name: voice-agent-evals", block)
        desc = re.search(r"^description: (.+)$", block, re.M).group(1)
        self.assertLessEqual(len(desc), 1024)
        self.assertIn("Use when", desc)

    def test_skill_size_and_sections(self):
        text = SKILL.read_text(encoding="utf-8")
        self.assertLess(len(text.splitlines()), 500)
        for h in ("## Common rationalizations", "## Red flags", "## Verification"):
            self.assertIn(h, text)

    def test_versions_match(self):
        v = re.search(r'version: "([\d.]+)"', SKILL.read_text(encoding="utf-8")).group(1)
        found = {
            "claude-plugin": json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["version"],
            "codex-plugin": json.loads((ROOT / ".codex-plugin" / "plugin.json").read_text(encoding="utf-8"))["version"],
            "agents-marketplace": json.loads((ROOT / ".agents" / "plugins" / "marketplace.json").read_text(encoding="utf-8"))["plugins"][0]["version"],
        }
        self.assertEqual(set(found.values()), {v}, found)
        self.assertIn(f"## [{v}]", (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"))

    def test_manifests_point_at_skills(self):
        codex = json.loads((ROOT / ".codex-plugin" / "plugin.json").read_text(encoding="utf-8"))
        self.assertTrue((ROOT / codex["skills"] / "voice-agent-evals" / "SKILL.md").exists())
        mk = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
        self.assertEqual(mk["plugins"][0]["name"], "voice-agent-evals")

    def test_gemini_command(self):
        text = (ROOT / ".gemini" / "commands" / "voice-eval.toml").read_text(encoding="utf-8")
        try:
            import tomllib
        except ImportError:  # Python < 3.11
            self.assertIn('prompt = """', text)
            return
        data = tomllib.loads(text)
        self.assertIn("{{args}}", data["prompt"])
        self.assertIn("voice-agent-evals", data["prompt"])

    def test_docs_links_exist(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        for link in re.findall(r"\]\(((?:docs/|CHANGELOG|CONTRIBUTING)[^)#]+)\)", readme):
            self.assertTrue((ROOT / link).exists(), link)

    def test_release_notes_for_every_version(self):
        import subprocess
        import sys
        text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        for v in re.findall(r"^## \[([\d.]+)\]", text, re.M):
            out = subprocess.run([sys.executable, str(ROOT / "scripts" / "release_notes.py"), f"v{v}",
                                  "--changelog", str(ROOT / "CHANGELOG.md")], capture_output=True, encoding="utf-8", check=True).stdout
            self.assertNotIn("## [", out)
            self.assertNotIn("]: https://github.com", out)
            self.assertIn("Full history", out)

    def test_community_files(self):
        for f in ("CODE_OF_CONDUCT.md", "SECURITY.md", "CONTRIBUTING.md", "ACCESSIBILITY.md", "CITATION.cff", "LICENSE",
                  ".github/PULL_REQUEST_TEMPLATE.md", ".github/ISSUE_TEMPLATE/config.yml", "examples/sample-report/REPORT.md"):
            self.assertTrue((ROOT / f).exists(), f)
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        for link in re.findall(r"\]\(((?:examples|CODE_OF|SECURITY|ACCESSIBILITY|CITATION|LICENSE)[^)#]*)\)", readme):
            self.assertTrue((ROOT / link).exists(), link)

    def test_workflows_valid_and_safe(self):
        try:
            import yaml
        except ImportError:
            self.skipTest("PyYAML not installed")
        for f in (ROOT / ".github").rglob("*.yml"):
            data = yaml.safe_load(f.read_text(encoding="utf-8"))
            self.assertIsInstance(data, dict, f)
        wf = ROOT / ".github" / "workflows"
        for f in wf.glob("*.yml"):
            text = f.read_text(encoding="utf-8")
            self.assertNotIn("pull_request_target", text, f"{f.name}: blocked by default on public repos; use pull_request + workflow_run")
        triage = (wf / "pr-triage.yml").read_text(encoding="utf-8")
        self.assertIn("workflow_run", triage)
        self.assertNotIn("actions/checkout", triage)            # privileged workflow never runs PR code
        self.assertNotIn("download-artifact", triage)           # and never trusts data uploaded by the PR run
        checks = (wf / "pr-checks.yml").read_text(encoding="utf-8")
        self.assertIn("contents: read", checks)
        self.assertIn("TITLE: ${{ github.event.pull_request.title }}", checks)  # title via env, not inlined into shell

    def test_scripts_documented(self):
        skill = SKILL.read_text(encoding="utf-8")
        for p in (ROOT / "skills" / "voice-agent-evals" / "scripts").glob("*.py"):
            if not p.name.startswith("_"):
                self.assertIn(f"`{p.name}`", skill, f"{p.name} missing from SKILL.md scripts table")


if __name__ == "__main__":
    unittest.main()
