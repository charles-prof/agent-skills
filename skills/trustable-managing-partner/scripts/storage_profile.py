#!/usr/bin/env python3
"""
Local Storage User Profiling (`storage_profile.py`).

Infers clutter habits strictly from file metadata (folder density, modified/access
dates, media types, and duplicate clusters) — never reads file contents and stays
100% local (`share_tier = "private"`).
"""

from __future__ import annotations

import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from storage_scan import MANAGING_DIR

PROFILE_PATH = MANAGING_DIR / "storage_profile.json"

# Folders commonly treated as temporary clutter hubs.
CLUTTER_FOLDER_NAMES = {
    "downloads",
    "desktop",
    "tmp",
    "temp",
    "cache",
    ".cache",
    "screenshots",
    "untitled",
    "misc",
    "new folder",
}

# Folders commonly treated as intentionally organized archives.
ORGANIZED_FOLDER_NAMES = {
    "documents",
    "projects",
    "pictures",
    "photos",
    "music",
    "videos",
    "movies",
    "work",
    "archive",
    "archives",
    "library",
}


def default_profile() -> dict[str, Any]:
    """
    Build a clean, private default Storage Profile structure.

    All inferred traits start as unconfirmed so the user can confirm,
    dismiss, or reset them at any time.
    """
    return {
        "schema_version": 1,
        "share_tier": "private",
        "updated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "hotspots": [],
        "media_habits": [],
        "traits": [],
        "dismissed_trait_ids": [],
        "confirmed_trait_ids": [],
        "disputed_trait_ids": [],
        "feedback_score": {
            "accepted": 0,
            "disputed": 0,
            "accuracy_pct": None,
            "strategy_state": "observing",
        },
        "strategy_recommendations": [],
    }


def load_storage_profile(path: Path = PROFILE_PATH) -> dict[str, Any]:
    """
    Load the local Storage Profile JSON, returning a safe default if missing.
    """
    if not path.exists():
        return default_profile()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return default_profile()
    if not isinstance(data, dict):
        return default_profile()
    base = default_profile()
    base.update(data)
    base["share_tier"] = "private"
    return base


def save_storage_profile(profile: dict[str, Any], path: Path = PROFILE_PATH) -> Path:
    """
    Persist the local Storage Profile JSON with `share_tier` locked to `private`.
    """
    profile["share_tier"] = "private"
    profile["updated_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(profile, indent=2), encoding="utf-8")
    return path


def _folder_name_tokens(file_path: str) -> list[str]:
    """Extract lowercase parent directory names for clutter vs organized scoring."""
    return [part.lower() for part in Path(file_path).parent.parts if part not in ("/", "\\")]


def is_clutter_path(file_path: str) -> bool:
    """
    Return True when a path sits inside a typical clutter hub (e.g. Downloads/Desktop).
    """
    tokens = _folder_name_tokens(file_path)
    return any(tok in CLUTTER_FOLDER_NAMES for tok in tokens)


def score_keep_priority(file_path: str, profile: dict[str, Any] | None = None) -> tuple[int, str]:
    """
    Score a file path for auto-suggesting KEEP inside a duplicate cluster.

    Higher scores are preferred for KEEP:
    - Organized folders (Projects, Documents, Pictures, etc.) beat clutter folders.
    - Known hotspot folders from the user's local profile are penalized.
    - Shorter, cleaner paths get a slight tie-break bonus.
    """
    tokens = _folder_name_tokens(file_path)
    score = 0
    reason = "Clean path"

    hotspots = set()
    if profile:
        hotspots = {str(h.get("folder", "")).lower() for h in profile.get("hotspots", [])}

    parent_lower = str(Path(file_path).parent).lower()
    if any(tok in ORGANIZED_FOLDER_NAMES for tok in tokens):
        score += 20
        reason = "Organized folder"
    if any(tok in CLUTTER_FOLDER_NAMES for tok in tokens):
        score -= 25
        reason = "Clutter folder"
    if parent_lower in hotspots:
        score -= 10

    # Slight preference for shallower, more structured paths.
    score -= min(len(tokens), 10)
    return score, reason


def infer_storage_profile(
    file_records: list[dict[str, Any]],
    duplicate_groups: list[dict[str, Any]],
    existing_profile: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Infer clutter hotspots and media habits strictly from file metadata.

    Preserves the user's confirmed and dismissed trait IDs so feedback sticks
    across future scans.
    """
    profile = dict(existing_profile) if existing_profile else load_storage_profile()
    confirmed = set(profile.get("confirmed_trait_ids", []))
    dismissed = set(profile.get("dismissed_trait_ids", []))

    folder_counts: Counter[str] = Counter()
    folder_bytes: Counter[str] = Counter()
    media_bytes: Counter[str] = Counter()
    media_counts: Counter[str] = Counter()
    dup_folder_hits: Counter[str] = Counter()

    now_ts = datetime.now(timezone.utc).timestamp()
    stale_count = 0

    for rec in file_records:
        parent = str(Path(rec["path"]).parent)
        size = int(rec.get("size_bytes", 0))
        media = str(rec.get("media_type", "other"))
        mtime = float(rec.get("mtime", now_ts))

        folder_counts[parent] += 1
        folder_bytes[parent] += size
        media_bytes[media] += size
        media_counts[media] += 1

        if (now_ts - mtime) > (180 * 86400):
            stale_count += 1

    for group in duplicate_groups:
        for item in group.get("files", []):
            dup_folder_hits[str(Path(item["path"]).parent)] += 1

    # Rank likely clutter hotspots by duplicate hits, clutter folder heuristic, and density.
    hotspots: list[dict[str, Any]] = []
    for folder, count in folder_counts.most_common(12):
        clutter_bonus = 3 if is_clutter_path(str(Path(folder) / "placeholder")) else 0
        score = dup_folder_hits[folder] * 2 + clutter_bonus + (1 if count >= 20 else 0)
        if score <= 0:
            continue
        hotspots.append(
            {
                "folder": folder,
                "file_count": count,
                "size_bytes": folder_bytes[folder],
                "duplicate_hits": dup_folder_hits[folder],
                "score": score,
            }
        )
    hotspots.sort(key=lambda h: (h["score"], h["duplicate_hits"], h["size_bytes"]), reverse=True)

    media_habits = [
        {"media_type": m_type, "count": media_counts[m_type], "size_bytes": size}
        for m_type, size in media_bytes.most_common(6)
    ]

    # Build plain-English, editable traits.
    raw_traits: list[dict[str, str]] = []
    if hotspots:
        top = hotspots[0]
        raw_traits.append(
            {
                "id": "top-clutter-hotspot",
                "label": f"Top clutter hotspot: {Path(top['folder']).name or top['folder']}",
                "detail": f"{top['file_count']} files · {top['duplicate_hits']} duplicate hits",
            }
        )
    if duplicate_groups:
        total_dups = sum(max(0, len(g.get("files", [])) - 1) for g in duplicate_groups)
        raw_traits.append(
            {
                "id": "duplicate-cluster-habit",
                "label": "Frequent duplicate clusters",
                "detail": f"{len(duplicate_groups)} SHA-256 groups ({total_dups} extra copies)",
            }
        )
    if stale_count > 0:
        raw_traits.append(
            {
                "id": "aging-files-habit",
                "label": "Aging untouched files (180+ days)",
                "detail": f"{stale_count} file(s) haven't been modified in 6+ months",
            }
        )
    if media_habits:
        top_media = media_habits[0]
        raw_traits.append(
            {
                "id": "dominant-media-type",
                "label": f"Heaviest media type: {top_media['media_type'].title()}",
                "detail": f"{top_media['count']} files dominate local space",
            }
        )

    traits = []
    for trait in raw_traits:
        tid = trait["id"]
        if tid in dismissed:
            continue
        trait_entry = dict(trait)
        trait_entry["status"] = "confirmed" if tid in confirmed else "inferred"
        traits.append(trait_entry)

    profile["hotspots"] = hotspots[:6]
    profile["media_habits"] = media_habits
    profile["traits"] = traits
    profile["confirmed_trait_ids"] = sorted(confirmed)
    profile["dismissed_trait_ids"] = sorted(dismissed)
    profile["share_tier"] = "private"
    return profile


def compute_feedback_score(profile: dict[str, Any]) -> dict[str, Any]:
    """
    Calculate the Accept vs Dispute accuracy score and trigger the re-strategize loop.

    When users dispute inferred traits (e.g. `dominant-media-type` skewed by `dist/`
    or `wp-includes/` noise), this helper lowers accuracy and emits actionable
    scan-strategy recommendations instead of repeating noisy suggestions.
    """
    accepted = len(profile.get("confirmed_trait_ids", []))
    disputed = len(profile.get("disputed_trait_ids", [])) + len(
        set(profile.get("dismissed_trait_ids", [])) - set(profile.get("disputed_trait_ids", []))
    )
    total = accepted + disputed
    accuracy_pct = round((accepted / total) * 100, 1) if total > 0 else None

    if total == 0:
        state = "observing"
    elif accuracy_pct is not None and accuracy_pct >= 75.0:
        state = "calibrated"
    else:
        state = "re_strategize"

    disputed_ids = set(profile.get("disputed_trait_ids", [])) | set(profile.get("dismissed_trait_ids", []))
    recommendations: list[str] = []
    if "dominant-media-type" in disputed_ids:
        recommendations.append(
            "Exclude build/vendor folders (dist/, build/, wp-includes/) and focus scan on media folders."
        )
    if "frequent-duplicate-clusters" in disputed_ids:
        recommendations.append(
            "Switch from file-by-file duplicate curation to folder-level npkill-style sweeps."
        )
    if any(tid.startswith("clutter-hotspot") for tid in disputed_ids):
        recommendations.append(
            "Re-rank hotspot folders by user activity date and ignore intentionally organized archives."
        )
    if state == "re_strategize" and not recommendations:
        recommendations.append(
            "Lower confidence threshold and re-run a read-only scan with tighter skip rules."
        )

    score = {
        "accepted": accepted,
        "disputed": disputed,
        "accuracy_pct": accuracy_pct,
        "strategy_state": state,
    }
    profile["feedback_score"] = score
    profile["strategy_recommendations"] = recommendations
    return score


def apply_profile_action(
    action: str,
    trait_id: str | None = None,
    path: Path = PROFILE_PATH,
) -> dict[str, Any]:
    """
    Apply a user feedback action (`accept`/`confirm`, `dispute`/`dismiss`, or `reset`).

    Updates `feedback_score` and `strategy_recommendations` on every vote so the
    re-strategize loop adapts the next scan automatically.
    """
    normalized = action.strip().lower()
    if normalized == "reset":
        fresh = default_profile()
        save_storage_profile(fresh, path)
        return fresh

    profile = load_storage_profile(path)
    confirmed = set(profile.get("confirmed_trait_ids", []))
    dismissed = set(profile.get("dismissed_trait_ids", []))
    disputed = set(profile.get("disputed_trait_ids", []))

    if normalized in ("confirm", "accept") and trait_id:
        confirmed.add(trait_id)
        dismissed.discard(trait_id)
        disputed.discard(trait_id)
        for t in profile.get("traits", []):
            if t.get("id") == trait_id:
                t["status"] = "accepted"
    elif normalized in ("dismiss", "dispute") and trait_id:
        dismissed.add(trait_id)
        disputed.add(trait_id)
        confirmed.discard(trait_id)
        profile["traits"] = [t for t in profile.get("traits", []) if t.get("id") != trait_id]

    profile["confirmed_trait_ids"] = sorted(confirmed)
    profile["dismissed_trait_ids"] = sorted(dismissed)
    profile["disputed_trait_ids"] = sorted(disputed)
    compute_feedback_score(profile)
    save_storage_profile(profile, path)
    return profile
