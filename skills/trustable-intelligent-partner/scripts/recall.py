#!/usr/bin/env python3
"""Recall pinned episodes, project motivation/timeline, and FTS5 topic matches."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (
    MEMORY_TYPES,
    connect_sqlite,
    get_global_db_path,
    get_local_db_path,
    get_project_root,
)


def print_project_anchor(project_dir: str | None) -> None:
    """Print the current project's approved motivation & timeline from global registry if present."""
    try:
        global_db = get_global_db_path()
    except (OSError, PermissionError):
        print(
            "Note: Couldn't open your global Partner notebook (~/.agents/partner) in this restricted environment. "
            "Approve access to run outside the sandbox if you want project anchors loaded here."
        )
        return
    if not global_db.exists():
        return
    resolved = str(get_project_root(project_dir))
    with connect_sqlite(global_db) as conn:
        row = conn.execute(
            "SELECT * FROM projects WHERE path = ? AND approved_by_user = 1",
            (resolved,),
        ).fetchone()
        if not row:
            return
        print("=== PARTNER PROJECT ANCHOR (Approved Motivation & Timeline) ===")
        print(f"Project: {row['name']} ({row['slug']}) | Timeline: {row['timeline_target'] or 'TBD'}")
        if row["purpose"]:
            print(f"Purpose: {row['purpose']}")
        if row["career_reward"]:
            print(f"Career / Financial Reward: {row['career_reward']}")
        if row["social_reward"]:
            print(f"Social / Personal Reward: {row['social_reward']}")
        if row["personal_motivation"]:
            print(f"Personal Drive: {row['personal_motivation']}")
        milestones = conn.execute(
            "SELECT title, due_date, matched_benefit, status FROM project_milestones WHERE project_slug = ? ORDER BY id ASC",
            (row["slug"],),
        ).fetchall()
        if milestones:
            print("Milestones -> Matched Benefits:")
            for m in milestones:
                print(f"  - [{m['status']}] {m['title']} ({m['due_date'] or 'TBD'}) -> {m['matched_benefit']}")
        print()


def format_episodes(rows: list) -> str:
    """Format episode rows concisely to save context tokens."""
    if not rows:
        return "No matching episodes found."
    out = []
    for r in rows:
        pin = " [PINNED]" if r["pinned"] else ""
        out.append(
            f"- **{r['id']}** [{r['topic']}] ({r['memory_type']}, {r['emotion']}, "
            f"valence {r['valence']:+d}, intensity {r['intensity']}/5){pin}\n"
            f"  - What: {r['summary']}\n"
            f"  - Why it mattered: {r['why_it_mattered']}\n"
            f"  - Guardrail: {r['guardrail'] or 'None'}"
        )
    return "\n".join(out)


def main() -> int:
    parser = argparse.ArgumentParser(description="Recall partner episodes after /compact or on demand")
    parser.add_argument("--project-dir", default=None, help="Project directory (defaults to cwd)")
    parser.add_argument("--boot", action="store_true", help="Boot recall: project anchor + pinned scars/wins + recent episodes")
    parser.add_argument("--query", default=None, help="FTS5 search query")
    parser.add_argument("--memory-type", choices=MEMORY_TYPES, default=None, help="Filter by memory type")
    parser.add_argument("--limit", type=int, default=8, help="Max episodes to return")
    args = parser.parse_args()

    if args.boot:
        try:
            from user_profile import render_boot_block

            profile_block = render_boot_block(args.project_dir)
            if profile_block:
                print(profile_block)
        except Exception:
            pass
        print_project_anchor(args.project_dir)

    local_db = get_local_db_path(args.project_dir)
    if not local_db.exists():
        print("Local partner memory not initialized yet. Run init_partner.py first.")
        return 0

    with connect_sqlite(local_db) as conn:
        if args.query:
            sql = """
                SELECT e.*
                FROM episodes_fts f
                JOIN episodes e ON e.id = f.id
                WHERE episodes_fts MATCH ? AND e.status = 'active'
            """
            params: list = [args.query]
            if args.memory_type:
                sql += " AND e.memory_type = ?"
                params.append(args.memory_type)
            sql += " ORDER BY e.pinned DESC, e.intensity DESC, e.created_at DESC LIMIT ?"
            params.append(args.limit)
            rows = conn.execute(sql, params).fetchall()
            print(f"=== PARTNER RECALL: '{args.query}' ===")
            print(format_episodes(rows))
            return 0

        if args.boot:
            rows = conn.execute(
                """
                SELECT * FROM episodes
                WHERE status = 'active'
                ORDER BY pinned DESC, intensity DESC, created_at DESC
                LIMIT ?
                """,
                (args.limit,),
            ).fetchall()
            print("=== PARTNER BOOT RECALL (Pinned Scars/Wins + Recent) ===")
            print(format_episodes(rows))
            return 0

        sql = "SELECT * FROM episodes WHERE status = 'active'"
        params = []
        if args.memory_type:
            sql += " AND memory_type = ?"
            params.append(args.memory_type)
        sql += " ORDER BY created_at DESC LIMIT ?"
        params.append(args.limit)
        rows = conn.execute(sql, params).fetchall()
        print("=== RECENT PARTNER EPISODES ===")
        print(format_episodes(rows))
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
