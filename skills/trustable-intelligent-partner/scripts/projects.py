#!/usr/bin/env python3
"""Global project, motivation, timeline, and mentor-safe brief manager."""

from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (
    SHARE_TIERS,
    connect_sqlite,
    ensure_no_secrets,
    get_global_db_path,
    get_global_partner_dir,
    get_project_root,
)
from init_partner import init_global_db


def sync_projects_markdown() -> Path:
    """Write a human-readable ~/.agents/partner/projects.md overview."""
    db_path = get_global_db_path()
    md_path = get_global_partner_dir() / "projects.md"
    with connect_sqlite(db_path) as conn:
        projects = conn.execute("SELECT * FROM projects ORDER BY updated_at DESC").fetchall()
        lines = ["# Global Partner Projects Overview", ""]
        if not projects:
            lines.append("No projects registered yet.")
        for p in projects:
            lines.append(f"## {p['name']} (`{p['slug']}`)")
            lines.append(f"- **Path:** `{p['path']}`")
            lines.append(f"- **Timeline Target:** {p['timeline_target'] or 'TBD'}")
            lines.append(f"- **Purpose:** {p['purpose'] or 'Not set'}")
            lines.append(f"- **Career / Financial Reward:** {p['career_reward'] or 'Not set'}")
            lines.append(f"- **Social / Personal Reward:** {p['social_reward'] or 'Not set'}")
            lines.append(f"- **Share Tier:** `{p['share_tier']}` | **User Approved:** {bool(p['approved_by_user'])}")
            milestones = conn.execute(
                "SELECT * FROM project_milestones WHERE project_slug = ? ORDER BY id ASC",
                (p["slug"],),
            ).fetchall()
            if milestones:
                lines.append("- **Timeline & Matched Benefits:**")
                for m in milestones:
                    lines.append(
                        f"  - [{m['status']}] **{m['title']}** ({m['due_date'] or 'TBD'}) — {m['matched_benefit']} (`{m['share_tier']}`)"
                    )
            lines.append("")
    md_path.write_text("\n".join(lines), encoding="utf-8")
    return md_path


def cmd_register(args: argparse.Namespace) -> int:
    if not args.approved:
        print(
            "Consent required: ask the user to approve storing project motivations/rewards, "
            "then re-run with --approved.",
            file=sys.stderr,
        )
        return 2

    ensure_no_secrets(
        args.name,
        args.purpose,
        args.timeline,
        args.career_reward,
        args.social_reward,
        args.personal_motivation,
    )
    if not get_global_db_path().exists():
        init_global_db()

    resolved_path = str(get_project_root(args.path))
    now = datetime.now(timezone.utc).isoformat()
    with connect_sqlite(get_global_db_path()) as conn:
        conn.execute(
            """
            INSERT INTO projects (
                slug, name, path, purpose, timeline_target, career_reward,
                social_reward, personal_motivation, share_tier, approved_by_user, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
            ON CONFLICT(slug) DO UPDATE SET
                name = excluded.name,
                path = excluded.path,
                purpose = excluded.purpose,
                timeline_target = excluded.timeline_target,
                career_reward = excluded.career_reward,
                social_reward = excluded.social_reward,
                personal_motivation = excluded.personal_motivation,
                share_tier = excluded.share_tier,
                approved_by_user = 1,
                updated_at = excluded.updated_at
            """,
            (
                args.slug,
                args.name,
                resolved_path,
                args.purpose,
                args.timeline,
                args.career_reward,
                args.social_reward,
                args.personal_motivation,
                args.share_tier,
                now,
            ),
        )
    md_path = sync_projects_markdown()
    print(f"Registered project '{args.slug}' (share_tier={args.share_tier}) -> {md_path}")
    return 0


def cmd_add_milestone(args: argparse.Namespace) -> int:
    ensure_no_secrets(args.title, args.due_date, args.benefit)
    if not get_global_db_path().exists():
        init_global_db()
    with connect_sqlite(get_global_db_path()) as conn:
        exists = conn.execute("SELECT 1 FROM projects WHERE slug = ?", (args.slug,)).fetchone()
        if not exists:
            print(f"Unknown project slug: {args.slug}", file=sys.stderr)
            return 1
        conn.execute(
            """
            INSERT INTO project_milestones (project_slug, title, due_date, matched_benefit, share_tier, status)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (args.slug, args.title, args.due_date, args.benefit, args.share_tier, args.status),
        )
    sync_projects_markdown()
    print(f"Added milestone '{args.title}' to '{args.slug}'.")
    return 0


def cmd_list(args: argparse.Namespace) -> int:
    db_path = get_global_db_path()
    if not db_path.exists():
        print("No global partner registry yet. Run init_partner.py first.")
        return 0
    with connect_sqlite(db_path) as conn:
        rows = conn.execute("SELECT * FROM projects ORDER BY updated_at DESC").fetchall()
        if not rows:
            print("No projects registered yet.")
            return 0
        for p in rows:
            print(f"• {p['name']} [{p['slug']}] — Timeline: {p['timeline_target'] or 'TBD'}")
            print(f"  Path: {p['path']}")
            if p["purpose"]:
                print(f"  Purpose: {p['purpose']}")
            if p["career_reward"]:
                print(f"  Career / Money Reward: {p['career_reward']}")
            if args.include_private and p["personal_motivation"]:
                print(f"  Personal Drive (private): {p['personal_motivation']}")
            if args.include_private and p["social_reward"]:
                print(f"  Social Reward (private): {p['social_reward']}")
            milestones = conn.execute(
                "SELECT title, due_date, matched_benefit, status FROM project_milestones WHERE project_slug = ? ORDER BY id ASC",
                (p["slug"],),
            ).fetchall()
            for m in milestones:
                print(f"    - [{m['status']}] {m['title']} ({m['due_date'] or 'TBD'}) -> {m['matched_benefit']}")
    return 0


def cmd_mentor_brief(args: argparse.Namespace) -> int:
    """Print a mentor-safe summary (never leaks private personal/family/partner motivations)."""
    db_path = get_global_db_path()
    if not db_path.exists():
        print("No global partner registry found.", file=sys.stderr)
        return 1
    with connect_sqlite(db_path) as conn:
        p = conn.execute("SELECT * FROM projects WHERE slug = ? AND approved_by_user = 1", (args.slug,)).fetchone()
        if not p:
            print(f"Project '{args.slug}' not found or not approved by user.", file=sys.stderr)
            return 1
        if str(p["share_tier"] or "private") != "mentor-safe":
            print(
                f"Blocked: project '{args.slug}' has share_tier='{p['share_tier']}' "
                "(must be 'mentor-safe' before exporting a mentor brief).",
                file=sys.stderr,
            )
            return 1
        milestones = conn.execute(
            """
            SELECT title, due_date, matched_benefit, status
            FROM project_milestones
            WHERE project_slug = ? AND share_tier = 'mentor-safe'
            ORDER BY id ASC
            """,
            (args.slug,),
        ).fetchall()

    print(f"# Mentor Update Brief: {p['name']}")
    print(f"- **Target Timeline:** {p['timeline_target'] or 'TBD'}")
    print(f"- **Project Goal:** {p['purpose'] or 'Not specified'}")
    print(f"- **Career / Learning Outcome:** {p['career_reward'] or 'Not specified'}")
    print("\n## Milestones & Expected Outcomes")
    if not milestones:
        print("- No mentor-safe milestones added yet.")
    else:
        for m in milestones:
            print(f"- [{m['status']}] **{m['title']}** (Target: {m['due_date'] or 'TBD'}) — Outcome: {m['matched_benefit']}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Manage global project motivations, timelines, and mentor briefs")
    sub = parser.add_subparsers(dest="command", required=True)

    reg = sub.add_parser("register", help="Register or update a project (requires --approved)")
    reg.add_argument("--slug", required=True)
    reg.add_argument("--name", required=True)
    reg.add_argument("--path", default=None)
    reg.add_argument("--purpose", default="")
    reg.add_argument("--timeline", default="")
    reg.add_argument("--career-reward", default="")
    reg.add_argument("--social-reward", default="")
    reg.add_argument("--personal-motivation", default="")
    reg.add_argument("--share-tier", choices=SHARE_TIERS, default="private")
    reg.add_argument("--approved", action="store_true", help="Explicit user approval to store motivation/timeline")
    reg.set_defaults(func=cmd_register)

    ms = sub.add_parser("add-milestone", help="Add a timeline milestone with matched benefit")
    ms.add_argument("--slug", required=True)
    ms.add_argument("--title", required=True)
    ms.add_argument("--due-date", default="")
    ms.add_argument("--benefit", required=True)
    ms.add_argument("--share-tier", choices=SHARE_TIERS, default="mentor-safe")
    ms.add_argument("--status", choices=["planned", "in_progress", "done", "blocked"], default="planned")
    ms.set_defaults(func=cmd_add_milestone)

    ls = sub.add_parser("list", help="List all registered projects")
    ls.add_argument("--include-private", action="store_true", help="Show private personal/social rewards")
    ls.set_defaults(func=cmd_list)

    mb = sub.add_parser("mentor-brief", help="Generate a mentor-safe Markdown brief")
    mb.add_argument("--slug", required=True)
    mb.set_defaults(func=cmd_mentor_brief)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
