#!/usr/bin/env python3
"""
Interactive Managing Partner Dashboard Generator (`partner-visualizer`).

Uses Jinja2 templates + Tailwind CSS v4 CDN + Chart.js CDN + vis-network CDN
to generate lightweight, non-tech-friendly static HTML in Read Mode:
  - `~/.agents/managing-partner/dashboard.html` (Kanban, Timeline, Collisions, Network, Storage)
  - `~/.agents/managing-partner/projects/<slug>.html` (Dedicated individual project views)
"""

from __future__ import annotations

import json
import os
import re
import shutil
import sys
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

sys.path.insert(0, str(Path(__file__).resolve().parent))
from conversation_archiver import DEFAULT_DB_PATH as CONVERSATIONS_DB_PATH, query_conversations
from projects_db import PROJECTS_DB_PATH, connect_projects_db, list_milestones, list_projects
from storage_analyzer import load_storage_analysis
from storage_scan import LATEST_SCAN_PATH, MANAGING_DIR, _atomic_write_json, load_reclaimed_summary

TIP_SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "trustable-intelligent-partner" / "scripts"
SHARED_DEVICE_AI_PATH = Path.home() / ".agents" / "partner" / "device_ai_profile.json"


def _load_device_ai_module():
    """Import TIP's device_ai module cleanly without duplicating hardware detection (DRY)."""
    if not (TIP_SCRIPTS_DIR / "device_ai.py").exists():
        return None
    if str(TIP_SCRIPTS_DIR) not in sys.path:
        sys.path.insert(0, str(TIP_SCRIPTS_DIR))
    import device_ai  # type: ignore
    return device_ai


def get_shared_device_ai(force_rescan: bool = False) -> dict:
    """Return shared Device AI capability profile from TIP or cached JSON."""
    from ai_search import read_daily_usage

    mod = _load_device_ai_module()
    if mod is not None:
        profile = mod.load_or_detect_device_ai(force_rescan=force_rescan)
        profile["daily_usage"] = read_daily_usage()
        return profile
    if SHARED_DEVICE_AI_PATH.exists():
        try:
            profile = json.loads(SHARED_DEVICE_AI_PATH.read_text(encoding="utf-8"))
            if isinstance(profile, dict):
                profile["daily_usage"] = read_daily_usage()
                return profile
        except Exception:
            pass
    return {
        "assessment": {"tier_label": "Unknown", "cooking_badge": "Spice Rack (FTS5)", "warnings": []},
        "preferences": {},
        "daily_usage": read_daily_usage(),
    }


def save_shared_device_ai_preferences(updates: dict) -> dict:
    """Persist Device AI mode & budget updates into shared device_ai_profile.json."""
    mod = _load_device_ai_module()
    if mod is not None:
        return mod.update_device_ai_preferences(updates)
    profile = get_shared_device_ai(force_rescan=False)
    prefs = dict(profile.get("preferences") or {})
    prefs.update(updates)
    profile["preferences"] = prefs
    SHARED_DEVICE_AI_PATH.parent.mkdir(parents=True, exist_ok=True)
    SHARED_DEVICE_AI_PATH.write_text(json.dumps(profile, indent=2) + "\n", encoding="utf-8")
    return profile

DASHBOARD_PATH = MANAGING_DIR / "dashboard.html"
STORAGE_PAGE_PATH = MANAGING_DIR / "storage.html"
CONVERSATIONS_PAGE_PATH = MANAGING_DIR / "conversations.html"
SNAPSHOT_META_PATH = MANAGING_DIR / "snapshot_meta.json"
ASSETS_OUT_DIR = MANAGING_DIR / "assets"
PROJECTS_OUT_DIR = MANAGING_DIR / "projects"
TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"
IST_OFFSET = timezone(timedelta(hours=5, minutes=30))


def parse_target_date(raw_target: str) -> date | None:
    """
    Extract an ISO calendar date (YYYY-MM-DD) from a project's timeline string.

    Returns None for free-text labels like 'on hold' or empty values so the
    dashboard can group those projects calmly without inventing deadlines.
    """
    if not raw_target:
        return None
    match = re.search(r"\d{4}-\d{2}-\d{2}", raw_target)
    if not match:
        return None
    try:
        return datetime.strptime(match.group(0), "%Y-%m-%d").date()
    except ValueError:
        return None


def short_text(text: str, limit: int = 44) -> str:
    """Truncate long reward notes so graph nodes stay crisp and readable."""
    cleaned = " ".join((text or "").split())
    return cleaned if len(cleaned) <= limit else cleaned[: limit - 1] + "…"


def format_short_project_label(raw_path: str, category: str) -> str:
    """
    Build a human-friendly chart label showing which project owns a folder.

    Replaces repeated generic names like `node_modules` with e.g.
    `suites/Space-Clocker (node_modules)`.
    """
    path = Path(raw_path)
    kind = path.name
    parent_parts = [p for p in path.parent.parts if p not in ("/", "home", "Projects")]
    if len(parent_parts) >= 2:
        owner = "/".join(parent_parts[-2:])
    elif parent_parts:
        owner = parent_parts[-1]
    else:
        owner = category
    return f"{owner} ({kind})"


def count_working_days(start_d: date, end_d: date, include_weekends: bool = False) -> int:
    """
    Count working days between `start_d` and `end_d` inclusive.

    Excludes Saturday (5) and Sunday (6) by default so effort estimates match
    real-world workweeks unless a project explicitly enables weekends.
    """
    if end_d < start_d:
        return 0
    total = 0
    cursor = start_d
    while cursor <= end_d:
        if include_weekends or cursor.weekday() < 5:
            total += 1
        cursor += timedelta(days=1)
    return total


WORK_WINDOWS_MIN: tuple[tuple[int, int], ...] = (
    (10 * 60 + 30, 12 * 60 + 30),  # 10:30 - 12:30 (2.0h)
    (13 * 60 + 30, 15 * 60 + 30),  # 13:30 - 15:30 (2.0h)
)
LUNCH_WINDOW_MIN: tuple[int, int] = (12 * 60 + 30, 13 * 60 + 30)  # 12:30 - 13:30
DEFAULT_FOCUS_CAPACITY_H = 4.0


def _fmt_local_dt(d: date, minutes: int) -> str:
    """Format a date and minute-of-day offset as a vis-timeline local ISO string."""
    hrs, mins = divmod(minutes, 60)
    return f"{d.isoformat()}T{hrs:02d}:{mins:02d}:00"


def allocate_daily_work_slots(
    overlap_projects: list[dict[str, object]],
    primary_slug: str,
    today: date,
) -> list[dict[str, object]]:
    """
    Distribute each project's daily workload into the 10:30-12:30 and 13:30-15:30
    focus windows, skipping the 12:30-13:30 lunch break.

    If combined daily hours exceed the 4.0h window (e.g. 1.4h + 3.0h = 4.4h),
    any remainder is placed after 15:30 and labeled as overflow so no effort is lost.
    """
    active = [
        p for p in overlap_projects
        if p.get("target_date_obj") is not None and p.get("daily_load_hours") not in (None, 0)
    ]
    if not active:
        return []

    min_d = min(p.get("start_date_obj") or today for p in active)
    max_d = max(p["target_date_obj"] for p in active)
    items: list[dict[str, object]] = []
    palette = [
        "background:linear-gradient(90deg,#2563eb 0%,#10b981 100%);color:#ffffff;border-color:#0f172a;",
        "background:linear-gradient(90deg,#d97706 0%,#f59e0b 100%);color:#ffffff;border-color:#78350f;",
        "background:linear-gradient(90deg,#7c3aed 0%,#a78bfa 100%);color:#ffffff;border-color:#4c1d95;",
        "background:linear-gradient(90deg,#0d9488 0%,#2dd4bf 100%);color:#ffffff;border-color:#134e4a;",
    ]
    color_by_slug = {
        str(p["slug"]): palette[idx % len(palette)]
        for idx, p in enumerate(active)
    }

    cursor_day = min_d
    while cursor_day <= max_d:
        slot_cursor = WORK_WINDOWS_MIN[0][0]
        for proj in active:
            p_start = proj.get("start_date_obj") or today
            p_end = proj["target_date_obj"]
            if not (p_start <= cursor_day <= p_end):
                continue
            if not bool(proj.get("include_weekends")) and cursor_day.weekday() >= 5:
                continue

            slug = str(proj["slug"])
            name = str(proj["name"])
            remaining_min = int(round(float(proj["daily_load_hours"]) * 60))
            if remaining_min <= 0:
                continue

            # Place across morning (10:30-12:30), afternoon (13:30-15:30), then overflow.
            chunk_idx = 0
            while remaining_min > 0:
                if slot_cursor == LUNCH_WINDOW_MIN[0]:
                    slot_cursor = LUNCH_WINDOW_MIN[1]
                elif LUNCH_WINDOW_MIN[0] < slot_cursor < LUNCH_WINDOW_MIN[1]:
                    slot_cursor = LUNCH_WINDOW_MIN[1]

                if slot_cursor < WORK_WINDOWS_MIN[0][1]:
                    end_min = min(slot_cursor + remaining_min, WORK_WINDOWS_MIN[0][1])
                    overflow = False
                elif slot_cursor < WORK_WINDOWS_MIN[1][1]:
                    end_min = min(slot_cursor + remaining_min, WORK_WINDOWS_MIN[1][1])
                    overflow = False
                else:
                    end_min = slot_cursor + remaining_min
                    overflow = True

                dur_min = end_min - slot_cursor
                dur_h = round(dur_min / 60.0, 2)
                is_primary = slug == primary_slug
                suffix = " (overflow)" if overflow else ""
                start_lbl = f"{slot_cursor // 60:02d}:{slot_cursor % 60:02d}"
                end_lbl = f"{end_min // 60:02d}:{end_min % 60:02d}"
                items.append(
                    {
                        "id": f"slot:{slug}:{cursor_day.isoformat()}:{chunk_idx}",
                        "content": f"{name} · {dur_h:g}h{suffix}",
                        "title": f"{name} ({start_lbl}-{end_lbl}, {dur_h:g}h{suffix})",
                        "start": _fmt_local_dt(cursor_day, slot_cursor),
                        "end": _fmt_local_dt(cursor_day, end_min),
                        "editable": False,
                        "style": (
                            f"{color_by_slug[slug]}"
                            "border-radius:6px;font-size:11px;font-weight:600;"
                            f"{'opacity:1;' if is_primary else 'opacity:0.9;'}"
                            f"{'outline:1px dashed #fca5a5;' if overflow else ''}"
                            "text-shadow:0 1px 2px rgba(0,0,0,0.35);"
                        ),
                    }
                )
                remaining_min -= dur_min
                slot_cursor = end_min
                chunk_idx += 1

        cursor_day += timedelta(days=1)
    return items


def compute_peak_daily_load(
    timeline_projects: list[dict[str, object]],
    today: date,
) -> dict[str, object] | None:
    """
    Find the highest combined daily hour load across overlapping project bars.

    Returns a compact summary dict when at least one project has `estimated_hours`
    so the timeline can display an honest capacity warning banner.
    """
    day_loads: dict[date, float] = {}
    max_capacity = DEFAULT_FOCUS_CAPACITY_H
    for proj in timeline_projects:
        est = proj.get("estimated_hours")
        end_d = proj.get("target_date_obj")
        if est is None or float(est) <= 0 or end_d is None:
            continue
        start_d = proj.get("start_date_obj") or today
        include_weekends = bool(proj.get("include_weekends"))
        w_days = count_working_days(start_d, end_d, include_weekends)
        if w_days <= 0:
            continue
        per_day = float(est) / w_days
        cursor = start_d
        while cursor <= end_d:
            if include_weekends or cursor.weekday() < 5:
                day_loads[cursor] = day_loads.get(cursor, 0.0) + per_day
            cursor += timedelta(days=1)

    if not day_loads:
        return None
    peak_day, peak_hours = max(day_loads.items(), key=lambda kv: kv[1])
    return {
        "date": peak_day.strftime("%b %d"),
        "hours": round(peak_hours, 1),
        "capacity": round(max_capacity, 1),
        "overloaded": peak_hours > max_capacity,
    }


def enrich_projects(
    projects: list[dict[str, object]],
    today: date,
) -> list[dict[str, object]]:
    """
    Enrich raw database rows with temporal risk, Kanban group, and next steps.

    Centralizes all plain-English status rules so the Overview page and every
    individual project page speak the exact same language.
    """
    enriched: list[dict[str, object]] = []
    for raw in projects:
        proj = dict(raw)
        done = int(proj.get("milestone_done") or 0)
        total = int(proj.get("milestone_total") or 0)
        proj["milestone_done"] = done
        proj["milestone_total"] = total
        proj["progress_pct"] = int(round((done / total) * 100)) if total > 0 else 0

        target_str = str(proj.get("timeline_target") or "").strip()
        target_date = parse_target_date(target_str)
        lower_target = target_str.lower()

        if total > 0 and done == total:
            proj["kanban_col"] = "done"
            proj["kanban_group"] = "done"
            proj["kanban_label"] = "Completed"
            proj["deadline_label"] = "All steps done"
            proj["days_left"] = None
            proj["risk_tailwind"] = "bg-emerald-100 text-emerald-700 dark:bg-emerald-900/40 dark:text-emerald-300"
            proj["risk_stat_class"] = "accent"
            proj["timeline_color"] = "#10b981"
        elif "hold" in lower_target or not target_date:
            proj["kanban_col"] = "on_hold"
            proj["kanban_group"] = "on_hold"
            proj["kanban_label"] = "On Hold"
            proj["deadline_label"] = "Parked / No deadline" if "hold" in lower_target else "Unscheduled"
            proj["days_left"] = None
            proj["risk_tailwind"] = "bg-slate-200 text-slate-700 dark:bg-slate-800 dark:text-slate-300"
            proj["risk_stat_class"] = ""
            proj["timeline_color"] = "#64748b"
        else:
            days_left = (target_date - today).days
            proj["days_left"] = days_left
            proj["kanban_group"] = "active"
            if days_left < 0:
                proj["kanban_col"] = "at_risk"
                proj["kanban_label"] = "Overdue"
                proj["deadline_label"] = f"{abs(days_left)}d overdue"
                proj["risk_tailwind"] = "bg-rose-100 text-rose-700 dark:bg-rose-900/40 dark:text-rose-300"
                proj["risk_stat_class"] = "danger"
                proj["timeline_color"] = "#ef4444"
            elif days_left <= 3:
                proj["kanban_col"] = "at_risk"
                proj["kanban_label"] = "At Risk"
                proj["deadline_label"] = "Due today" if days_left == 0 else f"Due in {days_left}d"
                proj["risk_tailwind"] = "bg-amber-100 text-amber-700 dark:bg-amber-900/40 dark:text-amber-300"
                proj["risk_stat_class"] = "warn"
                proj["timeline_color"] = "#f59e0b"
            else:
                proj["kanban_col"] = "active"
                proj["kanban_label"] = "Active & On Track"
                proj["deadline_label"] = f"{days_left}d left"
                proj["risk_tailwind"] = "bg-sky-100 text-sky-700 dark:bg-sky-900/40 dark:text-sky-300"
                proj["risk_stat_class"] = "accent"
                proj["timeline_color"] = "#38bdf8"

        proj["target_date_obj"] = target_date
        override = str(proj.get("status_override") or "").strip()
        if override in ("at_risk", "active", "on_hold", "done"):
            proj["kanban_col"] = override
            proj["kanban_group"] = "active" if override == "at_risk" else override
            override_labels = {
                "at_risk": "At Risk",
                "active": "Active & On Track",
                "on_hold": "On Hold",
                "done": "Completed",
            }
            proj["kanban_label"] = override_labels[override]
        start_str = str(proj.get("start_date") or "").strip()
        start_date_obj = parse_target_date(start_str) or today
        proj["start_date"] = start_str
        proj["start_date_obj"] = start_date_obj
        include_weekends = bool(proj.get("include_weekends"))
        proj["include_weekends"] = 1 if include_weekends else 0
        hpd = float(proj.get("hours_per_day") or 8.0)
        proj["hours_per_day"] = hpd
        raw_est = proj.get("estimated_hours")
        est_hours = float(raw_est) if raw_est not in (None, "") else None
        proj["estimated_hours"] = est_hours

        if target_date is not None:
            w_days = count_working_days(start_date_obj, target_date, include_weekends)
        else:
            w_days = 0
        proj["working_days"] = w_days
        if est_hours is not None and est_hours > 0:
            days_equiv = round(est_hours / hpd, 1) if hpd > 0 else 0
            proj["effort_label"] = f"{est_hours:g}h · ~{days_equiv:g}d"
            proj["daily_load_hours"] = round(est_hours / w_days, 1) if w_days > 0 else None
        else:
            proj["effort_label"] = "No estimate"
            proj["daily_load_hours"] = None

        proj["collision_count"] = 0
        if total == 0:
            proj["next_step"] = "Break this project into 1–3 small milestones so progress feels light and visible."
        elif done < total:
            proj["next_step"] = f"Finish the remaining {total - done} milestone(s) to unlock the reward."
        else:
            proj["next_step"] = "Celebrate the win and archive or promote to your portfolio."
        enriched.append(proj)
    return enriched


def detect_collisions(
    projects: list[dict[str, object]],
    window_days: int = 3,
) -> list[dict[str, object]]:
    """
    Identify active projects whose target dates collide within `window_days`.

    Flags competing rewards early so the user can consciously stagger work
    instead of letting a social or career reward slip silently.
    """
    active = [p for p in projects if p["kanban_group"] == "active" and p["target_date_obj"] is not None]
    collisions: list[dict[str, object]] = []
    for i in range(len(active)):
        for j in range(i + 1, len(active)):
            a, b = active[i], active[j]
            da, db = a["target_date_obj"], b["target_date_obj"]
            gap = abs((da - db).days)
            if gap <= window_days:
                a["collision_count"] = int(a["collision_count"]) + 1
                b["collision_count"] = int(b["collision_count"]) + 1
                reward_note = short_text(str(a.get("career_reward") or a.get("personal_motivation") or a["name"]), 55)
                collisions.append(
                    {
                        "a_slug": a["slug"],
                        "a_name": a["name"],
                        "b_slug": b["slug"],
                        "b_name": b["name"],
                        "gap_days": gap,
                        "window_label": f"{da.isoformat()} vs {db.isoformat()}",
                        "reward_note": f"{reward_note} (and {b['name']})",
                    }
                )
    collisions.sort(key=lambda c: (int(c["gap_days"]), str(c["a_name"])))
    return collisions


def build_triplets(
    projects: list[dict[str, object]],
    milestones: list[dict[str, object]],
) -> tuple[dict[str, list[dict[str, str]]], dict[str, list[dict[str, object]]]]:
    """
    Build per-project triplet cards and the interactive overview vis-network graph.

    Every reward/milestone becomes a typed node connected back to its project so
    a non-tech owner can literally see *why* each project matters.
    """
    by_slug: dict[str, list[dict[str, str]]] = {}
    nodes: dict[str, dict[str, object]] = {}
    edges: list[dict[str, object]] = []

    for p in projects:
        slug = str(p["slug"])
        p_node_id = f"project:{slug}"
        nodes[p_node_id] = {
            "id": p_node_id,
            "label": str(p["name"]),
            "shape": "box",
            "shapeProperties": {"borderRadius": 999},
            "margin": {"top": 20, "bottom": 20, "left": 28, "right": 28},
            "borderWidth": 2,
            "color": {
                "background": "#1e3a3a" if p["kanban_group"] == "active" else "#1e293b",
                "border": "#5eead4" if p["kanban_group"] == "active" else "#64748b",
            },
        }
        p_triplets: list[dict[str, str]] = []
        for field, predicate, kind, bg, border in (
            ("career_reward", "earns", "Career / Money", "#1e293b", "#60a5fa"),
            ("social_reward", "supports", "Social / Team", "#2e2640", "#a78bfa"),
            ("personal_motivation", "fuels", "Personal", "#3b2f1e", "#d6a45b"),
        ):
            val = str(p.get(field) or "").strip()
            if not val:
                continue
            p_triplets.append({"subject": str(p["name"]), "predicate": predicate, "object": val, "kind": kind})
            target_id = f"{field}:{slug}"
            nodes[target_id] = {
                "id": target_id,
                "label": val,
                "title": val,
                "shape": "box",
                "widthConstraint": {"minimum": 180, "maximum": 260},
                "margin": {"top": 12, "bottom": 12, "left": 14, "right": 14},
                "font": {"color": "#f8fafc", "size": 12, "align": "left"},
                "color": {"background": bg, "border": border},
            }
            edges.append({"from": p_node_id, "to": target_id, "label": predicate})
        by_slug[slug] = p_triplets

    for m in milestones:
        slug = str(m["project_slug"])
        if slug in by_slug:
            by_slug[slug].append(
                {
                    "subject": str(slug),
                    "predicate": "includes step",
                    "object": str(m["title"]),
                    "kind": str(m["status"]),
                }
            )

    graph_payload = {"nodes": list(nodes.values()), "edges": edges}
    return by_slug, graph_payload


def build_storage_payload(items: list[dict[str, object]]) -> dict[str, list[object]]:
    """Prepare the top 10 reclaimable folders with project-owner labels."""
    top_items = items[:10]
    return {
        "labels": [format_short_project_label(str(i["path"]), str(i["category"])) for i in top_items],
        "sizes_mb": [round(int(i["size_bytes"]) / (1024 * 1024), 1) for i in top_items],
        "full_paths": [str(i["path"]) for i in top_items],
        "human_sizes": [str(i["size_human"]) for i in top_items],
    }


def build_artifact_sweep_items(
    scan_items: list[dict[str, object]],
    projects: list[dict[str, object]],
) -> list[dict[str, object]]:
    """Tag reclaimable build/vendor artifacts with registry status for filtering.

    Active projects stay trashable (never locked); the UI uses `registry_status`
    so the user can filter between All, Inactive, and Active cleanly.
    """
    active_statuses = {"active", "in_progress", "at_risk", "overdue"}
    tagged: list[dict[str, object]] = []
    for item in scan_items:
        item_path = str(item.get("path", ""))
        matched = next(
            (
                p for p in projects
                if p.get("path") and item_path.startswith(str(p["path"]).rstrip("/") + "/")
            ),
            None,
        )
        raw_status = str(matched.get("status", "")).lower() if matched else "unregistered"
        is_active = bool(matched and raw_status in active_statuses)
        tagged.append(
            {
                "path": item_path,
                "category": str(item.get("category", "artifact")),
                "size_bytes": int(item.get("size_bytes", 0)),
                "size_human": str(item.get("size_human", "0 B")),
                "project_name": str(matched["name"]) if matched else format_short_project_label(item_path, str(item.get("category", ""))),
                "registry_status": "active" if is_active else "inactive",
                "raw_status": raw_status,
                "is_active": is_active,
            }
        )
    return tagged


def _atomic_write_text(target: Path, content: str) -> None:
    """
    Write text output atomically using a temporary sibling file and os.replace().

    Guarantees static Read Mode pages are never left truncated mid-render.
    """
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = target.with_name(f".{target.name}.{os.getpid()}.{uuid.uuid4().hex[:6]}.tmp")
    tmp_path.write_text(content, encoding="utf-8")
    os.replace(tmp_path, target)


def _load_snapshot_meta() -> dict:
    """Read snapshot_meta.json safely, returning empty defaults when missing."""
    if not SNAPSHOT_META_PATH.exists():
        return {}
    try:
        data = json.loads(SNAPSHOT_META_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def get_snapshot_freshness() -> dict:
    """
    Compare published offline HTML state against live SQLite writes.

    Returns whether offline `file://` snapshots are `fresh`, `stale` after live
    single-page edits or out-of-band DB writes, or `unbuilt`.
    """
    meta = _load_snapshot_meta()
    published_at = str(meta.get("published_at") or "")
    published_display = str(meta.get("published_display") or "Not published yet")
    dirty_after_live_edit = bool(meta.get("dirty_after_live_edit", False))
    pending_slugs = [str(s) for s in (meta.get("pending_slugs") or []) if str(s)]
    live_edit_count = int(meta.get("live_edit_count") or 0)
    last_live_edit_at = str(meta.get("last_live_edit_at") or "")
    project_count = int(meta.get("project_count") or 0)

    db_latest_at = ""
    if PROJECTS_DB_PATH.exists():
        try:
            with connect_projects_db(PROJECTS_DB_PATH) as conn:
                row = conn.execute("SELECT COALESCE(MAX(updated_at), '') FROM projects").fetchone()
                db_latest_at = str(row[0] or "") if row else ""
        except Exception:
            db_latest_at = ""

    if not DASHBOARD_PATH.exists() or not published_at:
        state = "unbuilt"
    elif dirty_after_live_edit or (db_latest_at and db_latest_at > published_at):
        state = "stale"
    else:
        state = "fresh"

    return {
        "state": state,
        "published_at": published_at,
        "published_display": published_display,
        "dirty_after_live_edit": dirty_after_live_edit or state == "stale",
        "pending_slugs": pending_slugs,
        "pending_count": max(live_edit_count, len(pending_slugs)) if state == "stale" else 0,
        "last_live_edit_at": last_live_edit_at,
        "db_latest_at": db_latest_at,
        "project_count": project_count,
    }


def _create_jinja_env(snapshot_meta: dict | None = None) -> Environment:
    """Create the autoescaping Jinja2 environment shared by full and incremental renderers."""
    env = Environment(
        loader=FileSystemLoader(str(TEMPLATES_DIR)),
        autoescape=select_autoescape(["html", "xml"]),
    )
    env.globals["snapshot_meta"] = snapshot_meta or get_snapshot_freshness()
    return env


def _load_project_surface_context() -> dict:
    """Load projects, milestones, scan items, collisions, and triplets for rendering."""
    raw_projects = list_projects(PROJECTS_DB_PATH)
    all_milestones = list_milestones(PROJECTS_DB_PATH)
    scan = json.loads(LATEST_SCAN_PATH.read_text(encoding="utf-8")) if LATEST_SCAN_PATH.exists() else {}
    scan_items = list(scan.get("items", [])) if isinstance(scan, dict) else []
    today = date.today()
    projects = enrich_projects(raw_projects, today)
    collisions = detect_collisions(projects, window_days=3)
    triplets_by_slug, graph_payload = build_triplets(projects, all_milestones)
    return {
        "today": today,
        "projects": projects,
        "all_milestones": all_milestones,
        "scan": scan,
        "scan_items": scan_items,
        "collisions": collisions,
        "triplets_by_slug": triplets_by_slug,
        "graph_payload": graph_payload,
    }


def _render_single_project_html(project_tpl, p: dict, ctx: dict) -> str:
    """Render HTML for one dedicated project detail page cleanly."""
    slug = str(p["slug"])
    today = ctx["today"]
    proj_path = str(p["path"]).rstrip("/")
    proj_milestones = [m for m in ctx["all_milestones"] if m["project_slug"] == slug]
    proj_collisions = []
    overlap_items = []
    overlap_projects = []

    if p.get("target_date_obj") is not None:
        p_start = p.get("start_date_obj") or today
        p_badge = (
            f" <span style='opacity:.9;font-weight:500'>(~{p['daily_load_hours']}h/d)</span>"
            if p.get("daily_load_hours") is not None
            else ""
        )
        overlap_projects.append(p)
        overlap_items.append(
            {
                "id": slug,
                "content": f"<b>{p['name']}</b> (this project){p_badge}",
                "start": p_start.isoformat(),
                "end": p["target_date_obj"].isoformat(),
                "style": (
                    "background:linear-gradient(90deg,#2563eb 0%,#f59e0b 52%,#10b981 100%);"
                    "color:#ffffff;border-color:#0f172a;border-radius:8px;font-weight:600;"
                    "text-shadow:0 1px 2px rgba(0,0,0,0.45);"
                ),
            }
        )

    for c in ctx["collisions"]:
        if c["a_slug"] == slug:
            other_slug, other_name = str(c["b_slug"]), str(c["b_name"])
        elif c["b_slug"] == slug:
            other_slug, other_name = str(c["a_slug"]), str(c["a_name"])
        else:
            continue
        proj_collisions.append({**c, "other_slug": other_slug, "other_name": other_name})
        other_proj = next((x for x in ctx["projects"] if str(x["slug"]) == other_slug), None)
        if other_proj and other_proj.get("target_date_obj") is not None:
            o_start = other_proj.get("start_date_obj") or today
            o_badge = (
                f" <span style='opacity:.9;font-weight:500'>(~{other_proj['daily_load_hours']}h/d)</span>"
                if other_proj.get("daily_load_hours") is not None
                else ""
            )
            overlap_projects.append(other_proj)
            overlap_items.append(
                {
                    "id": other_slug,
                    "content": f"{other_name}{o_badge}",
                    "start": o_start.isoformat(),
                    "end": other_proj["target_date_obj"].isoformat(),
                    "style": (
                        "background:linear-gradient(90deg,#3b82f6 0%,#f59e0b 50%,#10b981 100%);"
                        "color:#ffffff;border-color:#1e293b;border-radius:8px;"
                        "text-shadow:0 1px 2px rgba(0,0,0,0.45);opacity:0.9;"
                    ),
                }
            )

    peak_load = compute_peak_daily_load(overlap_projects, today)
    daily_slot_items = allocate_daily_work_slots(overlap_projects, slug, today)
    timeline_items = daily_slot_items if daily_slot_items else overlap_items
    proj_storage = [
        item for item in ctx["scan_items"] if proj_path and str(item.get("path", "")).startswith(proj_path)
    ]
    return project_tpl.render(
        project=p,
        milestones=proj_milestones,
        project_collisions=proj_collisions,
        overlap_timeline=timeline_items,
        uses_daily_slots=bool(daily_slot_items),
        peak_load=peak_load,
        triplets=ctx["triplets_by_slug"].get(slug, []),
        storage_items=proj_storage,
    )


def rebuild_single_project_page(slug: str) -> dict:
    """
    Incrementally rebuild ONLY `projects/<slug>.html` after a live edit.

    Skips unrelated project pages, storage scans, and conversation exports to keep
    single-edit rebuild latency O(1), while marking `snapshot_meta.json` dirty so
    the offline snapshot indicator prompts an explicit staged publish.
    """
    ctx = _load_project_surface_context()
    target_proj = next((p for p in ctx["projects"] if str(p["slug"]) == slug), None)
    if target_proj is None:
        raise ValueError(f"Project slug not found for incremental rebuild: {slug}")

    now_iso = datetime.now(timezone.utc).isoformat(timespec="seconds")
    meta = _load_snapshot_meta()
    pending = [str(s) for s in (meta.get("pending_slugs") or []) if str(s)]
    if slug not in pending:
        pending.append(slug)
    meta.update(
        {
            "schema_version": 1,
            "dirty_after_live_edit": True,
            "pending_slugs": pending,
            "live_edit_count": int(meta.get("live_edit_count") or 0) + 1,
            "last_live_edit_at": now_iso,
            "project_count": len(ctx["projects"]),
        }
    )
    meta["state"] = "stale"

    env = _create_jinja_env(snapshot_meta=meta)
    project_tpl = env.get_template("project.html")
    page_html = _render_single_project_html(project_tpl, target_proj, ctx)
    out_path = PROJECTS_OUT_DIR / f"{slug}.html"
    _atomic_write_text(out_path, page_html)
    _atomic_write_json(SNAPSHOT_META_PATH, meta)
    return {
        "ok": True,
        "slug": slug,
        "path": str(out_path),
        "snapshot": get_snapshot_freshness(),
    }


def rebuild_storage_page() -> dict:
    """Incrementally rebuild ONLY `storage.html` after a storage or Device AI change."""
    ctx = _load_project_surface_context()
    now_iso = datetime.now(timezone.utc).isoformat(timespec="seconds")
    meta = _load_snapshot_meta()
    meta.update(
        {
            "schema_version": 1,
            "dirty_after_live_edit": True,
            "live_edit_count": int(meta.get("live_edit_count") or 0) + 1,
            "last_live_edit_at": now_iso,
            "project_count": len(ctx["projects"]),
        }
    )
    meta["state"] = "stale"

    env = _create_jinja_env(snapshot_meta=meta)
    storage_tpl = env.get_template("storage.html")
    storage_html = storage_tpl.render(
        analysis=load_storage_analysis(),
        artifact_items=build_artifact_sweep_items(ctx["scan_items"], ctx["projects"]),
        device_ai=get_shared_device_ai(force_rescan=False),
    )
    _atomic_write_text(STORAGE_PAGE_PATH, storage_html)
    _atomic_write_json(SNAPSHOT_META_PATH, meta)
    return {"ok": True, "path": str(STORAGE_PAGE_PATH), "snapshot": get_snapshot_freshness()}


def publish_offline_snapshot() -> dict:
    """
    Stage and atomically publish the full offline Read-Mode dashboard snapshot.

    Renders all HTML pages into an isolated staging directory first; if any render
    raises, existing offline pages remain untouched. On success, swaps pages into
    place atomically and records a clean `fresh` status in `snapshot_meta.json`.
    """
    ctx = _load_project_surface_context()
    projects = ctx["projects"]
    today = ctx["today"]
    collisions = ctx["collisions"]
    scan = ctx["scan"]
    scan_items = ctx["scan_items"]

    now_utc = datetime.now(timezone.utc)
    now_iso = now_utc.isoformat(timespec="seconds")
    now_ist_label = now_utc.astimezone(IST_OFFSET).strftime("%d %b %H:%M IST")
    fresh_meta = {
        "schema_version": 1,
        "state": "fresh",
        "published_at": now_iso,
        "published_display": now_ist_label,
        "dirty_after_live_edit": False,
        "pending_slugs": [],
        "live_edit_count": 0,
        "last_live_edit_at": "",
        "project_count": len(projects),
    }

    env = _create_jinja_env(snapshot_meta=fresh_meta)
    overview_tpl = env.get_template("overview.html")
    project_tpl = env.get_template("project.html")
    storage_tpl = env.get_template("storage.html")
    conv_tpl = env.get_template("conversations.html")

    achievement_raw = load_reclaimed_summary()
    achievement = {
        "total_gb_label": f"{float(achievement_raw['total_gb']):.2f} GB",
        "badge": str(achievement_raw["badge"]),
        "next_target_label": f"{float(achievement_raw['next_target_gb']):.1f} GB",
    }
    kanban_columns = [
        {"key": "at_risk", "title": "At Risk / Overdue", "projects": [p for p in projects if p["kanban_col"] == "at_risk"]},
        {"key": "active", "title": "Active & On Track", "projects": [p for p in projects if p["kanban_col"] == "active"]},
        {"key": "on_hold", "title": "On Hold / Parked", "projects": [p for p in projects if p["kanban_col"] == "on_hold"]},
        {"key": "done", "title": "Completed", "projects": [p for p in projects if p["kanban_col"] == "done"]},
    ]
    dated = sorted([p for p in projects if p["days_left"] is not None], key=lambda p: int(p["days_left"]))
    timeline_payload = {
        "labels": [str(p["name"]) for p in dated],
        "days": [int(p["days_left"]) for p in dated],
        "colors": [str(p["timeline_color"]) for p in dated],
        "slugs": [str(p["slug"]) for p in dated],
        "dates": [str(p["timeline_target"]) for p in dated],
    }
    stats = {
        "total_count": len(projects),
        "active_count": sum(1 for p in projects if p["kanban_group"] == "active"),
        "overdue_count": sum(1 for p in projects if p["kanban_col"] == "at_risk"),
        "collision_count": len(collisions),
    }

    MANAGING_DIR.mkdir(parents=True, exist_ok=True)
    stage_dir = MANAGING_DIR / f".snapshot_stage_{uuid.uuid4().hex[:8]}"
    stage_projects = stage_dir / "projects"
    stage_projects.mkdir(parents=True, exist_ok=True)

    try:
        overview_html = overview_tpl.render(
            stats=stats,
            achievement=achievement,
            kanban_columns=kanban_columns,
            collisions=collisions,
            triplet_count=len(ctx["graph_payload"]["edges"]),
            scan={
                "scanned_at": str(scan.get("scanned_at", "Not scanned yet")),
                "total_reclaimable_human": str(scan.get("total_reclaimable_human", "0 B")),
            },
            timeline_payload=timeline_payload,
            storage_payload=build_storage_payload(scan_items),
            graph_payload=ctx["graph_payload"],
        )
        (stage_dir / "dashboard.html").write_text(overview_html, encoding="utf-8")

        storage_html = storage_tpl.render(
            analysis=load_storage_analysis(),
            artifact_items=build_artifact_sweep_items(scan_items, projects),
            device_ai=get_shared_device_ai(force_rescan=False),
        )
        (stage_dir / "storage.html").write_text(storage_html, encoding="utf-8")

        initial_convs = query_conversations(CONVERSATIONS_DB_PATH, limit=30, offset=0)
        conv_html = conv_tpl.render(initial_payload=initial_convs)
        (stage_dir / "conversations.html").write_text(conv_html, encoding="utf-8")

        for p in projects:
            slug = str(p["slug"])
            page_html = _render_single_project_html(project_tpl, p, ctx)
            (stage_projects / f"{slug}.html").write_text(page_html, encoding="utf-8")

        # Promote staged bundle atomically into live Read Mode outputs.
        PROJECTS_OUT_DIR.mkdir(parents=True, exist_ok=True)
        assets_src = TEMPLATES_DIR / "assets"
        if assets_src.is_dir():
            ASSETS_OUT_DIR.mkdir(parents=True, exist_ok=True)
            for asset in assets_src.iterdir():
                if asset.is_file():
                    shutil.copy2(asset, ASSETS_OUT_DIR / asset.name)

        os.replace(stage_dir / "dashboard.html", DASHBOARD_PATH)
        os.replace(stage_dir / "storage.html", STORAGE_PAGE_PATH)
        os.replace(stage_dir / "conversations.html", CONVERSATIONS_PAGE_PATH)
        for staged_proj in stage_projects.iterdir():
            if staged_proj.is_file():
                os.replace(staged_proj, PROJECTS_OUT_DIR / staged_proj.name)

        _atomic_write_json(SNAPSHOT_META_PATH, fresh_meta)
    finally:
        if stage_dir.exists():
            shutil.rmtree(stage_dir, ignore_errors=True)

    return {
        "ok": True,
        "dashboard_path": str(DASHBOARD_PATH),
        "project_count": len(projects),
        "snapshot": get_snapshot_freshness(),
    }


def generate_dashboard() -> tuple[Path, int]:
    """
    Render `dashboard.html` and every `projects/<slug>.html` page in Read Mode.

    Delegates cleanly to `publish_offline_snapshot()` so full offline publications
    stage atomically and refresh `snapshot_meta.json`.
    """
    summary = publish_offline_snapshot()
    return DASHBOARD_PATH, int(summary["project_count"])


def main() -> int:
    """Build the full Read Mode dashboard and print the generated paths."""
    out_path, count = generate_dashboard()
    print(f"Dashboard generated -> {out_path} ({count} individual project page(s) in {PROJECTS_OUT_DIR})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
