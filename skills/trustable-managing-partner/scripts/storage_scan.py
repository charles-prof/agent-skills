#!/usr/bin/env python3
"""
Safe Storage Hygiene Scanner & Quarantine Manager.

Follows a strict three-step safety contract so developers never lose real work:
1. Dry-run scan first (read-only report + JSON snapshot).
2. Quarantine (Trash) by default into `~/.agents/managing-partner/trash/<ts>/`.
3. Permanent deletion only when explicitly confirmed for specific paths.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path

MANAGING_DIR = Path.home() / ".agents" / "managing-partner"
LATEST_SCAN_PATH = MANAGING_DIR / "storage_scan.json"
HISTORY_PATH = MANAGING_DIR / "storage_history.json"
TRASH_ROOT = MANAGING_DIR / "trash"

ACHIEVEMENT_MILESTONES = [
    (10.0, "10 GB Fresh Year"),
    (5.0, "5 GB Clean Machine"),
    (2.5, "2.5 GB Club"),
    (1.0, "First 1 GB"),
]


def load_reclaimed_summary(history_path: Path = HISTORY_PATH) -> dict[str, object]:
    """
    Calculate all-time reclaimed disk space and the user's current achievement badge.

    Reads the append-only `storage_history.json` ledger so every cleanup win
    (whether via `npkill` or `quarantine`) is permanently celebrated.
    """
    entries: list[dict[str, object]] = []
    if history_path.exists():
        entries = list(json.loads(history_path.read_text(encoding="utf-8")))

    total_gb = round(sum(float(item.get("gb", 0.0)) for item in entries), 2)
    badge = "Getting Started"
    next_target = 1.0
    for threshold, label in ACHIEVEMENT_MILESTONES:
        if total_gb >= threshold:
            badge = label
            break
    for threshold, _ in reversed(ACHIEVEMENT_MILESTONES):
        if total_gb < threshold:
            next_target = threshold
            break
    else:
        next_target = total_gb or 10.0

    return {
        "total_gb": total_gb,
        "badge": badge,
        "next_target_gb": next_target,
        "entries": entries,
    }


def record_reclaimed(gb: float, note: str, history_path: Path = HISTORY_PATH) -> dict[str, object]:
    """
    Append a verified disk-space cleanup win to `storage_history.json`.
    """
    summary = load_reclaimed_summary(history_path)
    entries = list(summary["entries"])
    entries.append(
        {
            "recorded_at": datetime.now(timezone.utc).isoformat(),
            "gb": round(gb, 2),
            "note": note,
        }
    )
    history_path.parent.mkdir(parents=True, exist_ok=True)
    history_path.write_text(json.dumps(entries, indent=2), encoding="utf-8")
    return load_reclaimed_summary(history_path)

RECLAIMABLE_DIRS = {
    "node_modules": "npm/node_modules",
    "vendor": "php/composer-vendor",
    "dist": "build-dist",
    "build": "build-output",
    ".cache": "cache",
    "__pycache__": "python-cache",
}

# WordPress core directories contain `js/dist/` assets that are NOT rebuildable artifacts.
PROTECTED_CORE_DIRS = {"wp-includes", "wp-admin"}


def human_size(num_bytes: int) -> str:
    """
    Convert raw bytes into a short, human-readable string (e.g. `142.3 MB`).
    """
    size = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024 or unit == "TB":
            return f"{size:.1f} {unit}"
        size /= 1024
    return f"{num_bytes} B"


def directory_size_bytes(target: Path) -> int:
    """
    Sum the byte size of every file inside a directory without following symlinks.
    """
    total = 0
    for root, _, files in os.walk(target, followlinks=False):
        for filename in files:
            try:
                total += (Path(root) / filename).stat(follow_symlinks=False).st_size
            except OSError:
                continue
    return total


def scan_reclaimable_folders(root: Path, min_mb: int = 5) -> list[dict[str, object]]:
    """
    Walk `root` read-only and report heavy reclaimable dependency/cache folders.

    Stops descending into matched `node_modules` or `vendor` folders so scans
    stay fast even on large multi-project workspaces.
    """
    findings: list[dict[str, object]] = []
    min_bytes = min_mb * 1024 * 1024

    for current_root, dirnames, _ in os.walk(root, followlinks=False):
        base = Path(current_root)
        # Never descend into WordPress core directories (`wp-includes`, `wp-admin`).
        dirnames[:] = [d for d in dirnames if d not in PROTECTED_CORE_DIRS]
        matched = [d for d in dirnames if d in RECLAIMABLE_DIRS]
        for folder in matched:
            folder_path = base / folder
            size = directory_size_bytes(folder_path)
            if size >= min_bytes:
                findings.append(
                    {
                        "category": RECLAIMABLE_DIRS[folder],
                        "path": str(folder_path),
                        "size_bytes": size,
                        "size_human": human_size(size),
                    }
                )
            dirnames.remove(folder)

    findings.sort(key=lambda item: int(item["size_bytes"]), reverse=True)
    return findings


def scan_agent_artifacts(min_mb: int = 1) -> list[dict[str, object]]:
    """
    Report heavy temporary or media folders under `.gemini` and `.claude`.

    Only flags well-known artifact/log/cache directories and never modifies them.
    """
    candidates = [
        Path.home() / ".gemini" / "antigravity-cli" / "brain",
        Path.home() / ".claude" / "cache",
    ]
    findings: list[dict[str, object]] = []
    min_bytes = min_mb * 1024 * 1024

    for candidate in candidates:
        if not candidate.exists():
            continue
        size = directory_size_bytes(candidate)
        if size >= min_bytes:
            findings.append(
                {
                    "category": "agent-artifacts",
                    "path": str(candidate),
                    "size_bytes": size,
                    "size_human": human_size(size),
                }
            )
    return findings


def quick_file_hash(file_path: Path) -> str:
    """
    Compute a SHA-256 digest for duplicate media detection using chunked reads.
    """
    digest = hashlib.sha256()
    with file_path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def quarantine_paths(paths: list[str]) -> list[dict[str, str]]:
    """
    Move explicitly approved paths into a timestamped Trash/quarantine folder.

    This keeps cleanup reversible — permanent removal is a separate explicit step.
    """
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    batch_dir = TRASH_ROOT / timestamp
    batch_dir.mkdir(parents=True, exist_ok=True)
    moved: list[dict[str, str]] = []

    for raw in paths:
        src = Path(raw).expanduser().resolve()
        if not src.exists():
            continue
        dest = batch_dir / src.name
        counter = 1
        while dest.exists():
            dest = batch_dir / f"{src.name}_{counter}"
            counter += 1
        shutil.move(str(src), str(dest))
        moved.append({"from": str(src), "to": str(dest)})
    return moved


def main() -> int:
    """Parse CLI flags and run read-only scans or reversible quarantine moves."""
    parser = argparse.ArgumentParser(description="Safe storage hygiene scanner for developers")
    sub = parser.add_subparsers(dest="command", required=True)

    scan_parser = sub.add_parser("scan", help="Run a dry-run read-only storage scan")
    scan_parser.add_argument("--root", default=str(Path.home() / "Projects"), help="Root folder to scan")
    scan_parser.add_argument("--min-mb", type=int, default=5, help="Minimum folder size in MB")

    q_parser = sub.add_parser("quarantine", help="Move approved paths to reversible Trash")
    q_parser.add_argument("--paths", nargs="+", required=True, help="Explicit paths to quarantine")

    r_parser = sub.add_parser("record", help="Log a reclaimed disk-space win for achievements")
    r_parser.add_argument("--gb", type=float, required=True, help="Gigabytes reclaimed")
    r_parser.add_argument("--note", default="Manual cleanup", help="Short note describing the win")

    args = parser.parse_args()

    if args.command == "scan":
        root = Path(args.root).expanduser()
        folders = scan_reclaimable_folders(root, min_mb=args.min_mb) if root.exists() else []
        artifacts = scan_agent_artifacts()
        all_items = folders + artifacts
        total_bytes = sum(int(i["size_bytes"]) for i in all_items)

        snapshot = {
            "scanned_at": datetime.now(timezone.utc).isoformat(),
            "root": str(root),
            "total_reclaimable_bytes": total_bytes,
            "total_reclaimable_human": human_size(total_bytes),
            "items": all_items,
        }
        LATEST_SCAN_PATH.parent.mkdir(parents=True, exist_ok=True)
        LATEST_SCAN_PATH.write_text(json.dumps(snapshot, indent=2), encoding="utf-8")

        print(f"Dry-run scan complete -> {LATEST_SCAN_PATH}")
        print(f"Total reclaimable: {snapshot['total_reclaimable_human']} across {len(all_items)} items")
        for item in all_items[:15]:
            print(f"  - [{item['category']}] {item['size_human']:>10}  {item['path']}")
        return 0

    if args.command == "record":
        summary = record_reclaimed(args.gb, args.note)
        print(
            f"Recorded +{args.gb:.2f} GB ({args.note}) -> "
            f"All-time: {summary['total_gb']:.2f} GB | Badge: {summary['badge']}"
        )
        return 0

    moved = quarantine_paths(args.paths)
    print(f"Quarantined {len(moved)} item(s) to {TRASH_ROOT}")
    for entry in moved:
        print(f"  - {entry['from']} -> {entry['to']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
