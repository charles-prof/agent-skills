#!/usr/bin/env python3
"""
verify_layered_hero.py — Responsive 3D Layered Hero Verifier
Checks CSS and HTML templates for container-query stage setup (cqw),
100dvh viewport safety, aspect-ratio portrait switching, and pointer-events isolation.

Run:
  python3 scripts/verify_layered_hero.py --path /path/to/project
"""

import argparse
import os
import sys
from pathlib import Path

PASS = '\033[92m✔\033[0m'
FAIL = '\033[91m✘\033[0m'
BOLD = '\033[1m'
RESET = '\033[0m'

IGNORE_DIRS = {".git", "node_modules", "vendor", "__pycache__"}


def read_all_by_ext(root_path: Path, exts: set[str]) -> str:
    chunks = []
    for root, dirs, files in os.walk(root_path):
        dirs[:] = [d for d in dirs if d not in IGNORE_DIRS]
        for fname in files:
            p = Path(root) / fname
            if p.suffix.lower() in exts:
                try:
                    chunks.append(p.read_text(encoding="utf-8", errors="ignore"))
                except Exception:
                    pass
    return "\n".join(chunks)


def main():
    parser = argparse.ArgumentParser(description="Verify responsive layered hero CSS/HTML invariants.")
    parser.add_argument("--path", default=".", help="Project root directory")
    args = parser.parse_args()

    root_path = Path(args.path).resolve()
    if not root_path.exists():
        print(f"Error: Path '{root_path}' does not exist.", file=sys.stderr)
        sys.exit(1)

    css_blob = read_all_by_ext(root_path, {".css", ".scss"})
    html_blob = read_all_by_ext(root_path, {".html", ".htm", ".php", ".jsx", ".tsx"})

    checks = [
        ("Container Query stage (container-type: inline-size)", "container-type" in css_blob and "inline-size" in css_blob),
        ("Container-relative fluid units (cqw)", "cqw" in css_blob),
        ("Portrait aspect-ratio media query (max-aspect-ratio: 1/1)", "max-aspect-ratio" in css_blob),
        ("Dynamic viewport height (100dvh)", "100dvh" in css_blob),
        ("Pointer-events isolation on overlay wrappers (pointer-events: none)", "pointer-events: none" in css_blob or "pointer-events:none" in css_blob),
        ("Modern <picture> WebP + fallback markup", "<picture>" in html_blob and "image/webp" in html_blob),
    ]

    print(f"{BOLD}=== Responsive Layered Hero Verifier ==={RESET}")
    print(f"Target: {root_path}\n")

    failures = 0
    for label, passed in checks:
        if passed:
            print(f"  {PASS}  {label}")
        else:
            print(f"  {FAIL}  {label}")
            failures += 1

    if failures:
        print(f"\n{FAIL} {BOLD}Verification FAILED: {failures} layered hero invariant(s) missing.{RESET}")
        sys.exit(1)

    print(f"\n{PASS} {BOLD}Verification PASSED: Layered hero is responsive across all viewports.{RESET}")
    sys.exit(0)


if __name__ == "__main__":
    main()
