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
import re
import sys
from datetime import date, datetime
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

sys.path.insert(0, str(Path(__file__).resolve().parent))
from projects_db import list_milestones, list_projects
from storage_scan import LATEST_SCAN_PATH, MANAGING_DIR, load_reclaimed_summary

DASHBOARD_PATH = MANAGING_DIR / "dashboard.html"
PROJECTS_OUT_DIR = MANAGING_DIR / "projects"
TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"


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


def generate_dashboard() -> tuple[Path, int]:
    """
    Render `dashboard.html` and every `projects/<slug>.html` page in Read Mode.

    Returns the overview HTML path and the number of individual project pages
    generated so the CLI can report a concise summary.
    """
    env = Environment(
        loader=FileSystemLoader(str(TEMPLATES_DIR)),
        autoescape=select_autoescape(["html", "xml"]),
    )
    overview_tpl = env.get_template("overview.html")
    project_tpl = env.get_template("project.html")

    raw_projects = list_projects()
    all_milestones = list_milestones()
    scan = json.loads(LATEST_SCAN_PATH.read_text(encoding="utf-8")) if LATEST_SCAN_PATH.exists() else {}
    scan_items = list(scan.get("items", [])) if isinstance(scan, dict) else []
    achievement_raw = load_reclaimed_summary()
    achievement = {
        "total_gb_label": f"{float(achievement_raw['total_gb']):.2f} GB",
        "badge": str(achievement_raw["badge"]),
        "next_target_label": f"{float(achievement_raw['next_target_gb']):.1f} GB",
    }

    today = date.today()
    projects = enrich_projects(raw_projects, today)
    collisions = detect_collisions(projects, window_days=3)
    triplets_by_slug, graph_payload = build_triplets(projects, all_milestones)

    kanban_columns = [
        {"key": "at_risk", "title": "At Risk / Overdue", "projects": [p for p in projects if p["kanban_col"] == "at_risk"]},
        {"key": "active", "title": "Active & On Track", "projects": [p for p in projects if p["kanban_col"] == "active"]},
        {"key": "on_hold", "title": "On Hold / Parked", "projects": [p for p in projects if p["kanban_col"] == "on_hold"]},
        {"key": "done", "title": "Completed", "projects": [p for p in projects if p["kanban_col"] == "done"]},
    ]

    dated = sorted(
        [p for p in projects if p["days_left"] is not None],
        key=lambda p: int(p["days_left"]),
    )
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
    PROJECTS_OUT_DIR.mkdir(parents=True, exist_ok=True)

    overview_html = overview_tpl.render(
        stats=stats,
        achievement=achievement,
        kanban_columns=kanban_columns,
        collisions=collisions,
        triplet_count=len(graph_payload["edges"]),
        scan={
            "scanned_at": str(scan.get("scanned_at", "Not scanned yet")),
            "total_reclaimable_human": str(scan.get("total_reclaimable_human", "0 B")),
        },
        timeline_payload_json=json.dumps(timeline_payload),
        storage_payload_json=json.dumps(build_storage_payload(scan_items)),
        graph_payload_json=json.dumps(graph_payload),
    )
    DASHBOARD_PATH.write_text(overview_html, encoding="utf-8")

    for p in projects:
        slug = str(p["slug"])
        proj_path = str(p["path"]).rstrip("/")
        proj_milestones = [m for m in all_milestones if m["project_slug"] == slug]
        proj_collisions = []
        overlap_items = []
        if p.get("target_date_obj") is not None:
            overlap_items.append(
                {
                    "id": slug,
                    "content": f"<b>{p['name']}</b> (this project)",
                    "start": today.isoformat(),
                    "end": p["target_date_obj"].isoformat(),
                    "style": "background:#10b981;color:#022c22;border-color:#059669;border-radius:6px;font-weight:600;",
                }
            )
        for c in collisions:
            if c["a_slug"] == slug:
                other_slug, other_name = str(c["b_slug"]), str(c["b_name"])
            elif c["b_slug"] == slug:
                other_slug, other_name = str(c["a_slug"]), str(c["a_name"])
            else:
                continue
            proj_collisions.append({**c, "other_slug": other_slug, "other_name": other_name})
            other_proj = next((x for x in projects if str(x["slug"]) == other_slug), None)
            if other_proj and other_proj.get("target_date_obj") is not None:
                overlap_items.append(
                    {
                        "id": other_slug,
                        "content": other_name,
                        "start": today.isoformat(),
                        "end": other_proj["target_date_obj"].isoformat(),
                        "style": (
                            "background:#ef4444;color:#fff;border-color:#dc2626;border-radius:6px;"
                            if int(c["gap_days"]) == 0
                            else "background:#f59e0b;color:#451a03;border-color:#d97706;border-radius:6px;"
                        ),
                    }
                )
        proj_storage = [
            item for item in scan_items if proj_path and str(item.get("path", "")).startswith(proj_path)
        ]
        page_html = project_tpl.render(
            project=p,
            milestones=proj_milestones,
            project_collisions=proj_collisions,
            overlap_timeline_json=json.dumps(overlap_items),
            triplets=triplets_by_slug.get(slug, []),
            storage_items=proj_storage,
        )
        (PROJECTS_OUT_DIR / f"{slug}.html").write_text(page_html, encoding="utf-8")

    return DASHBOARD_PATH, len(projects)


def main() -> int:
    """Build the full Read Mode dashboard and print the generated paths."""
    out_path, count = generate_dashboard()
    print(f"Dashboard generated -> {out_path} ({count} individual project page(s) in {PROJECTS_OUT_DIR})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
