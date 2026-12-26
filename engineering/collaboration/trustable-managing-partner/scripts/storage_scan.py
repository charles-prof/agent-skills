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
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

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


def _atomic_write_json(target: Path, payload: dict[str, Any]) -> None:
    """
    Persist JSON atomically via a sibling temp file and os.replace().

    Prevents truncated or half-written quarantine journals if execution stops mid-move.
    """
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = target.with_name(f".{target.name}.{os.getpid()}.{uuid.uuid4().hex[:6]}.tmp")
    tmp_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp_path, target)


def _unique_batch_dir(trash_root: Path) -> tuple[str, Path]:
    """Allocate a unique, collision-free quarantine batch identifier and directory."""
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    batch_id = f"{stamp}_{uuid.uuid4().hex[:6]}"
    batch_dir = trash_root / batch_id
    while batch_dir.exists():
        batch_id = f"{stamp}_{uuid.uuid4().hex[:6]}"
        batch_dir = trash_root / batch_id
    batch_dir.mkdir(parents=True, exist_ok=True)
    return batch_id, batch_dir


def _noncolliding_dest(target_dir: Path, name: str, tag: str = "") -> Path:
    """
    Return a unique destination path inside `target_dir` without overwriting existing entries.

    Preserves file extensions cleanly (e.g. `clip.restored_1.mp4`) when `tag` is provided.
    """
    probe = Path(name)
    base_name = f"{probe.stem}{tag}{probe.suffix}" if tag and probe.suffix else f"{name}{tag}"
    candidate = target_dir / base_name
    counter = 1
    while candidate.exists():
        if tag:
            alt = f"{probe.stem}{tag}_{counter}{probe.suffix}" if probe.suffix else f"{name}{tag}_{counter}"
        else:
            alt = f"{probe.stem}_{counter}{probe.suffix}" if probe.suffix else f"{name}_{counter}"
        candidate = target_dir / alt
        counter += 1
    return candidate


def _measure_entry_bytes(target: Path) -> int:
    """Return exact byte footprint for a regular file or directory tree."""
    try:
        if target.is_file():
            return int(target.stat().st_size)
        if target.is_dir():
            return directory_size_bytes(target)
    except OSError:
        return 0
    return 0


def quarantine_items(
    paths: list[str],
    trash_root: Path | None = None,
    allow_dirs: bool = True,
) -> dict[str, Any]:
    """
    Move approved files or folders into a journaled, crash-safe quarantine batch.

    Writes an intent journal (`manifest.json`) BEFORE moving any item, updates each
    item status atomically after every move, and records enough metadata for exact or
    collision-safe restoration even after mid-batch interruption.
    """
    effective_trash = trash_root or TRASH_ROOT
    resolved_candidates: list[dict[str, Any]] = []
    skipped: list[dict[str, str]] = []
    seen: set[Path] = set()

    for raw in paths:
        src = Path(raw).expanduser().resolve()
        if src in seen:
            continue
        seen.add(src)
        if not src.exists():
            skipped.append({"path": raw, "reason": "Missing path"})
            continue
        if not allow_dirs and not src.is_file():
            skipped.append({"path": raw, "reason": "Missing or not a file"})
            continue
        resolved_candidates.append(
            {
                "src": src,
                "kind": "dir" if src.is_dir() else "file",
                "size_bytes": _measure_entry_bytes(src),
            }
        )

    if not resolved_candidates:
        return {
            "ok": True,
            "batch_id": "",
            "batch_dir": "",
            "status": "noop",
            "moved_count": 0,
            "skipped_count": len(skipped),
            "total_bytes": 0,
            "total_human": human_size(0),
            "moved": [],
            "skipped": skipped,
        }

    batch_id, batch_dir = _unique_batch_dir(effective_trash)
    manifest_path = batch_dir / "manifest.json"
    reserved_names: set[Path] = set()
    journal_items: list[dict[str, Any]] = []

    for idx, entry in enumerate(resolved_candidates, start=1):
        src: Path = entry["src"]
        dest = _noncolliding_dest(batch_dir, src.name)
        counter = 1
        while dest in reserved_names:
            probe = Path(src.name)
            alt = f"{probe.stem}_{counter}{probe.suffix}" if probe.suffix else f"{src.name}_{counter}"
            dest = batch_dir / alt
            counter += 1
        reserved_names.add(dest)
        journal_items.append(
            {
                "id": f"item_{idx}",
                "original": str(src),
                "quarantined": str(dest),
                "kind": entry["kind"],
                "size_bytes": int(entry["size_bytes"]),
                "status": "planned",
                "error": "",
            }
        )

    manifest: dict[str, Any] = {
        "schema_version": 2,
        "batch_id": batch_id,
        "timestamp": batch_id,
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "status": "in_progress",
        "items": journal_items,
        "moved": [],
        "skipped": list(skipped),
        "total_bytes": 0,
        "total_human": human_size(0),
    }
    # Write the pre-move intent journal BEFORE mutating the filesystem.
    _atomic_write_json(manifest_path, manifest)

    moved: list[dict[str, Any]] = []
    failed_count = 0
    total_bytes = 0

    for item in journal_items:
        src = Path(item["original"])
        dest = Path(item["quarantined"])
        try:
            shutil.move(str(src), str(dest))
            item["status"] = "moved"
            total_bytes += int(item["size_bytes"])
            moved.append(
                {
                    "id": item["id"],
                    "original": item["original"],
                    "quarantined": item["quarantined"],
                    "kind": item["kind"],
                    "size_bytes": int(item["size_bytes"]),
                }
            )
        except OSError as exc:
            item["status"] = "failed"
            item["error"] = str(exc)
            failed_count += 1
            skipped.append({"path": item["original"], "reason": str(exc)})
        manifest["moved"] = list(moved)
        manifest["skipped"] = list(skipped)
        manifest["total_bytes"] = total_bytes
        manifest["total_human"] = human_size(total_bytes)
        _atomic_write_json(manifest_path, manifest)

    if moved and failed_count == 0:
        manifest["status"] = "committed"
    elif moved and failed_count > 0:
        manifest["status"] = "partial"
    else:
        manifest["status"] = "failed"
    _atomic_write_json(manifest_path, manifest)

    return {
        "ok": True,
        "batch_id": batch_id,
        "batch_dir": str(batch_dir),
        "status": manifest["status"],
        "moved_count": len(moved),
        "skipped_count": len(skipped),
        "total_bytes": total_bytes,
        "total_human": human_size(total_bytes),
        "moved": moved,
        "skipped": skipped,
    }


def recover_interrupted_batch(batch_dir: Path) -> dict[str, Any]:
    """
    Reconcile an interrupted quarantine batch manifest with actual filesystem paths.

    Inspects every journaled item and updates planned entries to `moved`, `not_moved`,
    or `missing` based on what currently exists inside `batch_dir` vs `original`.
    """
    manifest_path = batch_dir / "manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError(f"Quarantine manifest not found: {manifest_path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    items = list(manifest.get("items") or [])
    moved: list[dict[str, Any]] = []
    pending_count = 0
    restored_count = 0
    total_bytes = 0

    for item in items:
        orig = Path(item["original"])
        quar = Path(item["quarantined"])
        cur_status = str(item.get("status") or "planned")
        if cur_status == "restored":
            restored_count += 1
            continue
        if quar.exists():
            item["status"] = "moved"
            total_bytes += int(item.get("size_bytes") or 0)
            moved.append(
                {
                    "id": item.get("id", ""),
                    "original": item["original"],
                    "quarantined": item["quarantined"],
                    "kind": item.get("kind", "file"),
                    "size_bytes": int(item.get("size_bytes") or 0),
                }
            )
        elif orig.exists():
            item["status"] = "not_moved"
            pending_count += 1
        elif cur_status != "failed":
            item["status"] = "missing"

    if moved and pending_count > 0:
        manifest["status"] = "partial"
    elif moved and pending_count == 0 and restored_count == 0:
        manifest["status"] = "committed"
    elif restored_count > 0 and not moved:
        manifest["status"] = "restored"
    elif restored_count > 0 and moved:
        manifest["status"] = "partial_restored"
    elif pending_count > 0:
        manifest["status"] = "interrupted_noop"

    manifest["moved"] = moved
    manifest["total_bytes"] = total_bytes
    manifest["total_human"] = human_size(total_bytes)
    _atomic_write_json(manifest_path, manifest)

    return {
        "batch_id": str(manifest.get("batch_id") or batch_dir.name),
        "batch_dir": str(batch_dir),
        "status": str(manifest["status"]),
        "moved_count": len(moved),
        "pending_count": pending_count,
        "restored_count": restored_count,
        "total_bytes": total_bytes,
        "total_human": human_size(total_bytes),
    }


def list_quarantine_batches(trash_root: Path | None = None) -> list[dict[str, Any]]:
    """Return newest-first summary metadata for all journaled quarantine batches."""
    effective_trash = trash_root or TRASH_ROOT
    if not effective_trash.exists():
        return []
    batches: list[dict[str, Any]] = []
    for entry in sorted(effective_trash.iterdir(), key=lambda p: p.name, reverse=True):
        manifest_path = entry / "manifest.json"
        if not entry.is_dir() or not manifest_path.exists():
            continue
        try:
            data = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        items = list(data.get("items") or [])
        moved_count = sum(1 for i in items if i.get("status") == "moved")
        pending_count = sum(1 for i in items if i.get("status") in ("planned", "not_moved"))
        restored_count = sum(1 for i in items if i.get("status") == "restored")
        batches.append(
            {
                "batch_id": str(data.get("batch_id") or entry.name),
                "batch_dir": str(entry),
                "created_at": str(data.get("created_at") or data.get("timestamp") or ""),
                "status": str(data.get("status") or "unknown"),
                "item_count": len(items),
                "moved_count": moved_count,
                "pending_count": pending_count,
                "restored_count": restored_count,
                "total_bytes": int(data.get("total_bytes") or 0),
                "total_human": str(data.get("total_human") or human_size(int(data.get("total_bytes") or 0))),
            }
        )
    return batches


def restore_quarantine_batch(
    batch_id_or_path: str,
    trash_root: Path | None = None,
    conflict_policy: str = "rename",
) -> dict[str, Any]:
    """
    Restore quarantined files or folders back safely without clobbering newer files.

    Reconciles any interrupted batch state first, then moves each available quarantined
    entry back to `original` (or `<stem>.restored_<n><ext>` when `original` already exists
    and `conflict_policy == 'rename'`).
    """
    effective_trash = (trash_root or TRASH_ROOT).resolve()
    raw = str(batch_id_or_path or "").strip()
    if not raw:
        raise ValueError("Batch id or directory is required.")

    candidate = Path(raw)
    if candidate.is_absolute():
        batch_dir = candidate.resolve()
    else:
        if "/" in raw or "\\" in raw or raw in (".", ".."):
            raise ValueError("Batch id must be a single directory name.")
        batch_dir = (effective_trash / raw).resolve()

    if not batch_dir.is_relative_to(effective_trash):
        raise ValueError("Batch path escapes configured quarantine directory.")
    if not (batch_dir / "manifest.json").exists():
        raise FileNotFoundError(f"No quarantine manifest found in {batch_dir}")

    # Reconcile first so crashes right after shutil.move() are still restorable.
    recover_interrupted_batch(batch_dir)
    manifest_path = batch_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    restored: list[dict[str, Any]] = []
    skipped: list[dict[str, str]] = []
    collision_count = 0

    for item in manifest.get("items") or []:
        if item.get("status") != "moved":
            continue
        quar = Path(item["quarantined"])
        orig = Path(item["original"])
        if not quar.exists():
            item["status"] = "missing"
            skipped.append({"path": item["original"], "reason": "Quarantined copy missing"})
            continue

        orig.parent.mkdir(parents=True, exist_ok=True)
        has_collision = orig.exists()
        if has_collision and conflict_policy == "skip":
            item["status"] = "conflict_skipped"
            skipped.append({"path": str(orig), "reason": "Destination already exists (conflict_policy=skip)"})
            continue

        if has_collision:
            collision_count += 1
            dest = _noncolliding_dest(orig.parent, orig.name, tag=".restored")
        else:
            dest = orig

        shutil.move(str(quar), str(dest))
        item["status"] = "restored"
        item["restored_to"] = str(dest)
        item["collision"] = has_collision
        restored.append(
            {
                "id": item.get("id", ""),
                "original": str(orig),
                "restored_to": str(dest),
                "collision": has_collision,
            }
        )

    remaining_moved = sum(1 for i in manifest.get("items") or [] if i.get("status") in ("moved", "conflict_skipped"))
    manifest["status"] = "restored" if remaining_moved == 0 else "partial_restored"
    manifest["restored_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    _atomic_write_json(manifest_path, manifest)

    return {
        "ok": True,
        "batch_id": str(manifest.get("batch_id") or batch_dir.name),
        "batch_dir": str(batch_dir),
        "status": manifest["status"],
        "restored_count": len(restored),
        "collision_count": collision_count,
        "skipped_count": len(skipped),
        "restored": restored,
        "skipped": skipped,
    }


def quarantine_paths(paths: list[str], trash_root: Path | None = None) -> list[dict[str, str]]:
    """
    Move explicitly approved paths into a journaled Trash/quarantine batch.

    Delegates to the unified crash-safe quarantine engine so folder sweeps and file
    curation share identical intent journaling and restore safety.
    """
    result = quarantine_items(paths, trash_root=trash_root, allow_dirs=True)
    return [{"from": item["original"], "to": item["quarantined"]} for item in result["moved"]]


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

    sub.add_parser("batches", help="List journaled quarantine batches and any interrupted batches")

    restore_p = sub.add_parser("restore", help="Restore a quarantined batch without overwriting newer files")
    restore_p.add_argument("--batch", required=True, help="Batch ID or full batch path inside Trash")
    restore_p.add_argument(
        "--on-conflict",
        choices=("rename", "skip"),
        default="rename",
        help="How to handle files whose original path already exists again (default: rename)",
    )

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

    if args.command == "batches":
        batches = list_quarantine_batches()
        if not batches:
            print(f"No quarantine batches found in {TRASH_ROOT}")
            return 0
        for b in batches:
            print(
                f"- {b['batch_id']} [{b['status']}] "
                f"moved={b['moved_count']} pending={b['pending_count']} restored={b['restored_count']} "
                f"({b['total_human']})"
            )
        return 0

    if args.command == "restore":
        summary = restore_quarantine_batch(args.batch, conflict_policy=args.on_conflict)
        print(
            f"Restored {summary['restored_count']} item(s) from {summary['batch_id']} "
            f"(collisions={summary['collision_count']}, status={summary['status']})"
        )
        return 0

    moved = quarantine_paths(args.paths)
    print(f"Quarantined {len(moved)} item(s) to {TRASH_ROOT}")
    for entry in moved:
        print(f"  - {entry['from']} -> {entry['to']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
