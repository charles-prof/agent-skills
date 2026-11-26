#!/usr/bin/env python3
"""
lint_local_copy.py — Anti-Jargon & Anti-LLM-Slop Copy Linter
Scans website templates and content files for generic corporate buzzwords,
hollow LLM phrasing, and manipulative FOMO copy.

Run:
  python3 scripts/lint_local_copy.py --path /path/to/project
"""

import argparse
import os
import re
import sys
from pathlib import Path

PASS = '\033[92m✔\033[0m'
FAIL = '\033[91m✘\033[0m'
BOLD = '\033[1m'
RESET = '\033[0m'

BANNED_PHRASES = [
    r"\bcomprehensive solutions?\b",
    r"\bend-to-end solutions?\b",
    r"\bempowering\b",
    r"\bsynergy\b",
    r"\bleverage\b",
    r"\bseamlessly\b",
    r"\bdelve into\b",
    r"\btestament to\b",
    r"\btapestry\b",
    r"\belevate your\b",
    r"\bunlock your\b",
    r"\bcutting-edge\b",
    r"\bstate-of-the-art\b",
    r"\bbespoke solutions?\b",
    r"\btransformative\b",
    r"\bparadigm shift\b",
    r"\bholistic approach\b",
    r"\bbefore everything changes\b",
    r"\bdon't miss out\b",
]

SCAN_EXTENSIONS = {".php", ".html", ".htm", ".jsx", ".tsx", ".vue", ".astro"}
IGNORE_DIRS = {".git", "node_modules", "vendor", "dist", "build", "__pycache__"}


def scan_file(file_path: Path, patterns: list[re.Pattern]) -> list[tuple[int, str, str]]:
    """Return list of (line_number, matched_phrase, line_snippet) for a file."""
    hits = []
    try:
        lines = file_path.read_text(encoding="utf-8", errors="ignore").splitlines()
    except Exception:
        return hits

    for idx, line in enumerate(lines, start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("//") or stripped.startswith("#"):
            continue
        for pat in patterns:
            match = pat.search(line)
            if match:
                hits.append((idx, match.group(0), stripped[:100]))
    return hits


def main():
    parser = argparse.ArgumentParser(description="Lint templates for corporate jargon and LLM slop.")
    parser.add_argument("--path", default=".", help="Project root directory to scan")
    args = parser.parse_args()

    root_path = Path(args.path).resolve()
    if not root_path.exists():
        print(f"Error: Path '{root_path}' does not exist.", file=sys.stderr)
        sys.exit(1)

    compiled_patterns = [re.compile(p, re.IGNORECASE) for p in BANNED_PHRASES]
    total_hits = []

    print(f"{BOLD}=== Local Dialect & Anti-Jargon Copy Linter ==={RESET}")
    print(f"Target: {root_path}\n")

    for root, dirs, files in os.walk(root_path):
        dirs[:] = [d for d in dirs if d not in IGNORE_DIRS]
        for fname in files:
            fpath = Path(root) / fname
            if fpath.suffix.lower() in SCAN_EXTENSIONS:
                for line_no, phrase, snippet in scan_file(fpath, compiled_patterns):
                    total_hits.append((fpath.relative_to(root_path), line_no, phrase, snippet))

    if total_hits:
        print(f"  {FAIL}  Found {len(total_hits)} corporate jargon / LLM-slop phrase(s):\n")
        for rel_path, line_no, phrase, snippet in total_hits:
            print(f"    - {rel_path}:{line_no} [{phrase}] -> {snippet}")
        print(f"\n{FAIL} {BOLD}Lint FAILED: Replace generic jargon with approved local human copy.{RESET}")
        sys.exit(1)

    print(f"  {PASS}  Zero corporate jargon, LLM slop, or FOMO phrases detected.")
    print(f"\n{PASS} {BOLD}Lint PASSED!{RESET}")
    sys.exit(0)


if __name__ == "__main__":
    main()
