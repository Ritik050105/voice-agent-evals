#!/usr/bin/env python3
"""Print the CHANGELOG.md section for one version (used by the release workflow).

Usage: python3 scripts/release_notes.py 1.2.0 [--changelog CHANGELOG.md]
"""
import argparse
import re
import sys
from pathlib import Path


def section(text, version):
    m = re.search(rf"^## \[{re.escape(version)}\][^\n]*\n(.*?)(?=^## \[|^\[[^\]]+\]: |\Z)", text, re.M | re.S)
    return m.group(1).strip() if m else None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("version", help="1.2.0 or v1.2.0")
    ap.add_argument("--changelog", default="CHANGELOG.md")
    args = ap.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    body = section(Path(args.changelog).read_text(encoding="utf-8"), args.version.lstrip("v"))
    if not body:
        sys.exit(f"no section for {args.version} in {args.changelog}")
    print(body + "\n\nFull history: [CHANGELOG.md](https://github.com/spiritcoder666/voice-agent-evals/blob/main/CHANGELOG.md)")


if __name__ == "__main__":
    main()
