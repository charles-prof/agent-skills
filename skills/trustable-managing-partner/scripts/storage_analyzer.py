#!/usr/bin/env python3
"""
Cross-OS Storage Analyzer (`storage_analyzer.py`).

Provides:
- Cross-OS SCM scan root detection (Linux, macOS, Windows, Android/Termux, iOS note).
- Metadata-first scanning that skips `node_modules`, `.git`, and `vendor` by default.
- Exact SHA-256 duplicate grouping (hashing only files that share the same byte size).
- Huge files ranking with media type classification (`image`, `video`, `audio`, `other`).
- WizTree-style nested folder tree sorted largest -> smallest with share percentages.
- Safe Trash quarantine (`~/.agents/managing-partner/trash/<timestamp>/`).
"""

from __future__ import annotations

import hashlib
import json
import os
import platform
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from storage_profile import (
    PROFILE_PATH,
    infer_storage_profile,
    load_storage_profile,
    save_storage_profile,
    score_keep_priority,
)
from storage_scan import MANAGING_DIR

TRASH_DIR = MANAGING_DIR / "trash"
ANALYSIS_PATH = MANAGING_DIR / "storage_analysis.json"


def format_bytes(size: int | float) -> str:
    """Format a byte count into a concise human-readable label."""
    num = float(max(0, size))
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if num < 1024 or unit == "TB":
            return f"{int(num)} {unit}" if unit == "B" else f"{num:.1f} {unit}"
        num /= 1024.0
    return f"{num:.1f} TB"

# Skip rebuildable build/dependency artifacts (handled by folder-level npkill sweeps)
# and WordPress core directories (`wp-includes`, `wp-admin`) so Duplicate Curation
# only surfaces real user files and never risks breaking WP core `js/dist/` assets.
DEFAULT_SKIP_DIRS = {
    "node_modules",
    ".git",
    "vendor",
    ".venv",
    "venv",
    "__pycache__",
    ".next",
    ".cache",
    "dist",
    "build",
    "out",
    "coverage",
    "wp-includes",
    "wp-admin",
}

MEDIA_EXTENSIONS = {
    "image": {".jpg", ".jpeg", ".png", ".webp", ".gif", ".heic", ".heif", ".bmp", ".tiff", ".svg"},
    "video": {".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v", ".wmv", ".flv"},
    "audio": {".mp3", ".wav", ".flac", ".m4a", ".aac", ".ogg", ".opus"},
}


def detect_os_scan_roots() -> dict[str, Any]:
    """
    Detect the current OS and suggest sensible default media/clutter scan roots.

    Returns both the detected platform label, candidate existing directories,
    and an optional sandboxed-OS guidance note (e.g., for iOS).
    """
    system = platform.system().lower()
    home = Path.home()
    env = os.environ

    is_termux = bool(env.get("TERMUX_VERSION")) or "com.termux" in env.get("PREFIX", "")
    is_ios = system == "darwin" and platform.machine().lower().startswith(("iphone", "ipad"))

    if is_ios:
        return {
            "os_id": "ios",
            "os_label": "iOS (Sandboxed)",
            "roots": [],
            "note": (
                "iOS apps cannot scan arbitrary folders directly. "
                "Enter a specific accessible directory path or export media to a synced folder."
            ),
        }

    if is_termux or (system == "linux" and Path("/sdcard").exists()):
        candidates = [
            Path("/sdcard/DCIM"),
            Path("/sdcard/Download"),
            Path("/sdcard/Pictures"),
            Path("/sdcard/Movies"),
            home / "Downloads",
        ]
        return {
            "os_id": "android",
            "os_label": "Android (Termux)",
            "roots": [str(p) for p in candidates if p.exists() and p.is_dir()],
            "note": "Shared storage roots detected automatically; grant Termux storage access if empty.",
        }

    if system == "darwin":
        candidates = [
            home / "Downloads",
            home / "Pictures",
            home / "Movies",
            home / "Desktop",
            home / "Documents",
        ]
        return {
            "os_id": "macos",
            "os_label": "macOS",
            "roots": [str(p) for p in candidates if p.exists() and p.is_dir()],
            "note": "",
        }

    if system == "windows":
        candidates = [
            home / "Downloads",
            home / "Pictures",
            home / "Videos",
            home / "Desktop",
            home / "Documents",
        ]
        return {
            "os_id": "windows",
            "os_label": "Windows",
            "roots": [str(p) for p in candidates if p.exists() and p.is_dir()],
            "note": "",
        }

    # Default: Linux desktop / server
    candidates = [
        home / "Downloads",
        home / "Pictures",
        home / "Videos",
        home / "Projects",
    ]
    return {
        "os_id": "linux",
        "os_label": "Linux",
        "roots": [str(p) for p in candidates if p.exists() and p.is_dir()],
        "note": "",
    }


def classify_media_type(path: Path) -> str:
    """Classify a file into `image`, `video`, `audio`, or `other` by extension."""
    ext = path.suffix.lower()
    for media_type, exts in MEDIA_EXTENSIONS.items():
        if ext in exts:
            return media_type
    return "other"


def compute_sha256(path: Path, chunk_size: int = 1024 * 1024) -> str:
    """Stream-hash a file with SHA-256 so large videos never bloat RAM."""
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(chunk_size)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def _build_folder_tree(file_records: list[dict[str, Any]], root_paths: list[Path], max_depth: int = 4) -> list[dict[str, Any]]:
    """
    Build a WizTree-style nested folder tree sorted largest -> smallest.

    Each node reports `size_bytes`, `size_human`, `file_count`, `pct_of_parent`,
    and up to 12 largest child folders so the UI stays crisp and fast.
    """
    root_trees: list[dict[str, Any]] = []
    for root in root_paths:
        root_resolved = str(root.resolve())
        node_map: dict[str, dict[str, Any]] = {
            root_resolved: {
                "name": root.name or root_resolved,
                "path": root_resolved,
                "size_bytes": 0,
                "file_count": 0,
                "children": {},
            }
        }
        for rec in file_records:
            fpath = Path(rec["path"])
            try:
                rel = fpath.relative_to(root_resolved)
            except ValueError:
                continue
            size = int(rec["size_bytes"])
            root_node = node_map[root_resolved]
            root_node["size_bytes"] += size
            root_node["file_count"] += 1

            parts = rel.parts[:-1]  # folder segments only
            cur = root_node
            cur_path = Path(root_resolved)
            for depth, part in enumerate(parts[:max_depth]):
                cur_path = cur_path / part
                key = str(cur_path)
                if part not in cur["children"]:
                    cur["children"][part] = {
                        "name": part,
                        "path": key,
                        "size_bytes": 0,
                        "file_count": 0,
                        "children": {},
                    }
                child = cur["children"][part]
                child["size_bytes"] += size
                child["file_count"] += 1
                cur = child

        def _finalize(node: dict[str, Any], parent_size: int) -> dict[str, Any]:
            size = int(node["size_bytes"])
            pct = round((size / parent_size) * 100, 1) if parent_size > 0 else 0.0
            children_list = sorted(
                node["children"].values(),
                key=lambda c: int(c["size_bytes"]),
                reverse=True,
            )[:12]
            return {
                "name": node["name"],
                "path": node["path"],
                "size_bytes": size,
                "size_human": format_bytes(size),
                "file_count": int(node["file_count"]),
                "pct": pct,
                "children": [_finalize(c, size) for c in children_list],
            }

        root_trees.append(_finalize(node_map[root_resolved], node_map[root_resolved]["size_bytes"] or 1))

    root_trees.sort(key=lambda r: int(r["size_bytes"]), reverse=True)
    return root_trees


def run_storage_analysis(
    roots: list[str] | None = None,
    min_size_mb: float = 1.0,
    max_huge: int = 100,
    save: bool = True,
) -> dict[str, Any]:
    """
    Scan the selected roots for exact SHA-256 duplicates, huge files, and folder tree.

    Updates and persists the local metadata-only Storage Profile so future scans
    order likely clutter hotspots first and suggest smarter KEEP copies.
    """
    os_info = detect_os_scan_roots()
    selected_roots = [Path(r).expanduser() for r in (roots or os_info["roots"])]
    existing_roots = [r.resolve() for r in selected_roots if r.exists() and r.is_dir()]

    file_records: list[dict[str, Any]] = []
    size_buckets: dict[int, list[dict[str, Any]]] = {}
    min_dup_bytes = 4096  # Ignore tiny empty/placeholder files for duplicate hashing.
    min_huge_bytes = int(max(0.0, min_size_mb) * 1024 * 1024)

    for root in existing_roots:
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if d not in DEFAULT_SKIP_DIRS]
            for name in filenames:
                fpath = Path(dirpath) / name
                try:
                    stat = fpath.lstat()
                except OSError:
                    continue
                if fpath.is_symlink():
                    continue
                size = int(stat.st_size)
                rec = {
                    "path": str(fpath),
                    "name": name,
                    "size_bytes": size,
                    "size_human": format_bytes(size),
                    "mtime": float(stat.st_mtime),
                    "modified_date": datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).strftime("%Y-%m-%d"),
                    "media_type": classify_media_type(fpath),
                }
                file_records.append(rec)
                if size >= min_dup_bytes:
                    size_buckets.setdefault(size, []).append(rec)

    profile = load_storage_profile(PROFILE_PATH)
    duplicate_groups: list[dict[str, Any]] = []

    for size, candidates in size_buckets.items():
        if len(candidates) < 2:
            continue
        by_hash: dict[str, list[dict[str, Any]]] = {}
        for rec in candidates:
            try:
                digest = compute_sha256(Path(rec["path"]))
            except OSError:
                continue
            by_hash.setdefault(digest, []).append(rec)
        for digest, group in by_hash.items():
            if len(group) < 2:
                continue
            scored_files = []
            for item in group:
                priority, reason = score_keep_priority(item["path"], profile)
                scored_files.append(
                    {
                        **item,
                        "keep_score": priority,
                        "keep_reason": reason,
                        "suggestion": "trash",
                    }
                )
            scored_files.sort(key=lambda x: (x["keep_score"], x["mtime"]), reverse=True)
            scored_files[0]["suggestion"] = "keep"
            reclaimable = size * (len(scored_files) - 1)
            duplicate_groups.append(
                {
                    "hash": digest[:16],
                    "full_hash": digest,
                    "size_bytes": size,
                    "size_human": format_bytes(size),
                    "reclaimable_bytes": reclaimable,
                    "reclaimable_human": format_bytes(reclaimable),
                    "media_type": scored_files[0]["media_type"],
                    "files": scored_files,
                }
            )

    duplicate_groups.sort(key=lambda g: int(g["reclaimable_bytes"]), reverse=True)

    huge_files = sorted(
        [r for r in file_records if int(r["size_bytes"]) >= min_huge_bytes],
        key=lambda r: int(r["size_bytes"]),
        reverse=True,
    )[:max_huge]

    updated_profile = infer_storage_profile(file_records, duplicate_groups, profile)
    if save:
        save_storage_profile(updated_profile, PROFILE_PATH)

    folder_tree = _build_folder_tree(file_records, existing_roots)
    total_dup_reclaimable = sum(int(g["reclaimable_bytes"]) for g in duplicate_groups)

    result = {
        "scanned_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "os": os_info,
        "roots": [str(r) for r in existing_roots],
        "total_files": len(file_records),
        "duplicate_group_count": len(duplicate_groups),
        "duplicate_reclaimable_bytes": total_dup_reclaimable,
        "duplicate_reclaimable_human": format_bytes(total_dup_reclaimable),
        "duplicates": duplicate_groups,
        "huge_files": huge_files,
        "folder_tree": folder_tree,
        "profile": updated_profile,
    }
    if save:
        MANAGING_DIR.mkdir(parents=True, exist_ok=True)
        ANALYSIS_PATH.write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result


def load_storage_analysis() -> dict[str, Any]:
    """Load the latest persisted Storage Analysis JSON, or return an empty baseline."""
    if not ANALYSIS_PATH.exists():
        return {
            "scanned_at": "Not scanned yet",
            "os": detect_os_scan_roots(),
            "roots": detect_os_scan_roots()["roots"],
            "total_files": 0,
            "duplicate_group_count": 0,
            "duplicate_reclaimable_bytes": 0,
            "duplicate_reclaimable_human": "0 B",
            "duplicates": [],
            "huge_files": [],
            "folder_tree": [],
            "profile": load_storage_profile(PROFILE_PATH),
        }
    try:
        data = json.loads(ANALYSIS_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (json.JSONDecodeError, OSError):
        return load_storage_analysis.__defaults__ or {}


def quarantine_files(paths: list[str], trash_root: Path = TRASH_DIR) -> dict[str, Any]:
    """
    Move explicitly selected files to `~/.agents/managing-partner/trash/<timestamp>/`.

    Never permanently deletes files. Every move is recorded inside a manifest JSON
    alongside the quarantined files so the user can restore them anytime.
    """
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    batch_dir = trash_root / timestamp
    moved: list[dict[str, Any]] = []
    skipped: list[dict[str, str]] = []
    total_bytes = 0

    for raw in paths:
        src = Path(raw).expanduser().resolve()
        if not src.exists() or not src.is_file():
            skipped.append({"path": raw, "reason": "Missing or not a file"})
            continue
        batch_dir.mkdir(parents=True, exist_ok=True)
        dest = batch_dir / src.name
        counter = 1
        while dest.exists():
            dest = batch_dir / f"{src.stem}_{counter}{src.suffix}"
            counter += 1
        size = int(src.stat().st_size)
        try:
            shutil.move(str(src), str(dest))
            moved.append({"original": str(src), "quarantined": str(dest), "size_bytes": size})
            total_bytes += size
        except OSError as exc:
            skipped.append({"path": str(src), "reason": str(exc)})

    if moved:
        manifest = {
            "timestamp": timestamp,
            "moved": moved,
            "skipped": skipped,
            "total_bytes": total_bytes,
            "total_human": format_bytes(total_bytes),
        }
        (batch_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    return {
        "ok": True,
        "batch_dir": str(batch_dir) if moved else "",
        "moved_count": len(moved),
        "skipped_count": len(skipped),
        "total_bytes": total_bytes,
        "total_human": format_bytes(total_bytes),
        "moved": moved,
        "skipped": skipped,
    }


def main() -> int:
    """CLI entry point for dry-run Storage Analysis scans."""
    import argparse

    parser = argparse.ArgumentParser(description="Analyze duplicate media, huge files, and folder tree.")
    sub = parser.add_subparsers(dest="command", required=True)
    scan_p = sub.add_parser("scan", help="Run a read-only Storage Analysis scan.")
    scan_p.add_argument("--root", action="append", help="Folder(s) to scan (defaults to OS-detected roots).")
    scan_p.add_argument("--min-size-mb", type=float, default=1.0, help="Huge-file threshold in MB.")
    args = parser.parse_args()

    if args.command == "scan":
        result = run_storage_analysis(roots=args.root, min_size_mb=args.min_size_mb, save=True)
        print(
            f"Scanned {result['total_files']} files across {len(result['roots'])} root(s) "
            f"[{result['os']['os_label']}] -> "
            f"{result['duplicate_group_count']} duplicate group(s) "
            f"({result['duplicate_reclaimable_human']} reclaimable), "
            f"{len(result['huge_files'])} huge file(s)."
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
