#!/usr/bin/env python3
"""
Managing Partner Project Registry (`projects.db`).

Serves as the single source of truth for registered projects and milestones,
scoped exclusively to `/trustable-managing-partner`. Supports safe one-way
migration from legacy `~/.agents/partner/registry.db`.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path

MANAGING_DIR = Path.home() / ".agents" / "managing-partner"
PROJECTS_DB_PATH = MANAGING_DIR / "projects.db"
LEGACY_REGISTRY_PATH = Path.home() / ".agents" / "partner" / "registry.db"

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS projects (
    slug TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    path TEXT NOT NULL UNIQUE,
    purpose TEXT NOT NULL DEFAULT '',
    start_date TEXT NOT NULL DEFAULT '',
    timeline_target TEXT NOT NULL DEFAULT '',
    estimated_hours REAL,
    include_weekends INTEGER NOT NULL DEFAULT 0,
    hours_per_day REAL NOT NULL DEFAULT 8.0,
    status_override TEXT NOT NULL DEFAULT '',
    career_reward TEXT NOT NULL DEFAULT '',
    social_reward TEXT NOT NULL DEFAULT '',
    personal_motivation TEXT NOT NULL DEFAULT '',
    share_tier TEXT NOT NULL DEFAULT 'private' CHECK (share_tier IN ('private', 'mentor-safe')),
    approved_by_user INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS project_milestones (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_slug TEXT NOT NULL REFERENCES projects(slug) ON DELETE CASCADE,
    title TEXT NOT NULL,
    due_date TEXT NOT NULL DEFAULT '',
    matched_benefit TEXT NOT NULL DEFAULT '',
    share_tier TEXT NOT NULL DEFAULT 'mentor-safe' CHECK (share_tier IN ('private', 'mentor-safe')),
    status TEXT NOT NULL DEFAULT 'planned' CHECK (status IN ('planned', 'in_progress', 'done', 'blocked'))
);

CREATE TABLE IF NOT EXISTS legacy_source_map (
    source_store TEXT NOT NULL,
    entity_type TEXT NOT NULL CHECK (entity_type IN ('project', 'milestone')),
    source_key TEXT NOT NULL,
    target_key TEXT NOT NULL,
    migrated_at TEXT NOT NULL,
    PRIMARY KEY (source_store, entity_type, source_key)
);
"""


def _ensure_effort_columns(conn: sqlite3.Connection) -> None:
    """
    Safely add effort-planning columns to existing `projects.db` tables.

    Runs lightweight `PRAGMA table_info` checks so upgrading an older database
    never loses existing project records or milestones.
    """
    existing = {row["name"] for row in conn.execute("PRAGMA table_info(projects)").fetchall()}
    migrations = (
        ("start_date", "TEXT NOT NULL DEFAULT ''"),
        ("estimated_hours", "REAL"),
        ("include_weekends", "INTEGER NOT NULL DEFAULT 0"),
        ("hours_per_day", "REAL NOT NULL DEFAULT 8.0"),
        ("status_override", "TEXT NOT NULL DEFAULT ''"),
    )
    for col, col_def in migrations:
        if col not in existing:
            conn.execute(f"ALTER TABLE projects ADD COLUMN {col} {col_def}")


def connect_projects_db(db_path: Path = PROJECTS_DB_PATH) -> sqlite3.Connection:
    """
    Open a SQLite connection to `projects.db` and ensure its schema exists.

    Creates the parent `~/.agents/managing-partner` directory automatically
    so first-time users never hit a missing-folder error.
    """
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA_SQL)
    _ensure_effort_columns(conn)
    return conn


def _record_legacy_mapping(
    conn: sqlite3.Connection,
    source_store: str,
    entity_type: str,
    source_key: str,
    target_key: str,
    migrated_at: str,
) -> None:
    """Persist an idempotent legacy-to-target primary key mapping."""
    conn.execute(
        """
        INSERT OR IGNORE INTO legacy_source_map (
            source_store, entity_type, source_key, target_key, migrated_at
        ) VALUES (?, ?, ?, ?, ?)
        """,
        (source_store, entity_type, source_key, target_key, migrated_at),
    )


def migrate_from_legacy(
    legacy_path: Path = LEGACY_REGISTRY_PATH,
    target_path: Path = PROJECTS_DB_PATH,
) -> dict[str, int]:
    """
    Copy all projects and milestones from legacy `registry.db` into `projects.db`.

    Uses `legacy_source_map` plus `(project_slug, title, due_date)` fallback so
    same-title milestones on different dates are preserved cleanly and repeat
    migrations remain idempotent without overwriting TMP edits.
    """
    if not legacy_path.exists():
        return {"projects_migrated": 0, "milestones_migrated": 0}

    from datetime import datetime, timezone

    migrated_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    source_store = "registry.db"

    with connect_projects_db(target_path) as dst, sqlite3.connect(legacy_path) as src:
        src.row_factory = sqlite3.Row
        projects = src.execute("SELECT * FROM projects").fetchall()
        milestones = src.execute("SELECT * FROM project_milestones").fetchall()

        project_count = 0
        for row in projects:
            cur = dst.execute(
                """
                INSERT OR IGNORE INTO projects (
                    slug, name, path, purpose, timeline_target,
                    career_reward, social_reward, personal_motivation,
                    share_tier, approved_by_user, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    row["slug"],
                    row["name"],
                    row["path"],
                    row["purpose"],
                    row["timeline_target"],
                    row["career_reward"],
                    row["social_reward"],
                    row["personal_motivation"],
                    row["share_tier"],
                    row["approved_by_user"],
                    row["updated_at"],
                ),
            )
            project_count += cur.rowcount
            _record_legacy_mapping(dst, source_store, "project", str(row["slug"]), str(row["slug"]), migrated_at)

        milestone_count = 0
        for row in milestones:
            source_key = f"{row['project_slug']}:{row['id']}"
            mapped = dst.execute(
                """
                SELECT target_key FROM legacy_source_map
                WHERE source_store = ? AND entity_type = 'milestone' AND source_key = ?
                """,
                (source_store, source_key),
            ).fetchone()
            if mapped:
                still_exists = dst.execute(
                    "SELECT 1 FROM project_milestones WHERE id = ?",
                    (int(mapped["target_key"]),),
                ).fetchone()
                if still_exists:
                    continue

            # Pre-map fallback for DBs populated before legacy_source_map existed:
            # match same project + title + due_date that is not already mapped elsewhere.
            fallback_row = dst.execute(
                """
                SELECT m.id FROM project_milestones m
                WHERE m.project_slug = ? AND m.title = ? AND m.due_date = ?
                  AND NOT EXISTS (
                      SELECT 1 FROM legacy_source_map lm
                      WHERE lm.source_store = ? AND lm.entity_type = 'milestone'
                        AND lm.target_key = CAST(m.id AS TEXT)
                  )
                LIMIT 1
                """,
                (row["project_slug"], row["title"], row["due_date"], source_store),
            ).fetchone()
            if fallback_row:
                _record_legacy_mapping(dst, source_store, "milestone", source_key, str(fallback_row["id"]), migrated_at)
                continue

            # Preserve legacy numeric ID only when unoccupied; avoid silent drops on ID collision.
            id_taken = dst.execute(
                "SELECT 1 FROM project_milestones WHERE id = ?",
                (row["id"],),
            ).fetchone()
            if id_taken:
                cur = dst.execute(
                    """
                    INSERT INTO project_milestones (
                        project_slug, title, due_date, matched_benefit, share_tier, status
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        row["project_slug"],
                        row["title"],
                        row["due_date"],
                        row["matched_benefit"],
                        row["share_tier"],
                        row["status"],
                    ),
                )
                target_id = cur.lastrowid
            else:
                cur = dst.execute(
                    """
                    INSERT INTO project_milestones (
                        id, project_slug, title, due_date, matched_benefit, share_tier, status
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        row["id"],
                        row["project_slug"],
                        row["title"],
                        row["due_date"],
                        row["matched_benefit"],
                        row["share_tier"],
                        row["status"],
                    ),
                )
                target_id = row["id"]
            _record_legacy_mapping(dst, source_store, "milestone", source_key, str(target_id), migrated_at)
            milestone_count += cur.rowcount

        dst.commit()

    return {
        "projects_migrated": project_count,
        "milestones_migrated": milestone_count,
    }


def list_projects(db_path: Path = PROJECTS_DB_PATH) -> list[dict[str, object]]:
    """
    Return all registered projects along with rewards and milestone counts.

    Keeps the query lightweight and returns plain dicts so both CLI output
    and the Jinja2 dashboard generator can reuse the exact same data shape.
    """
    with connect_projects_db(db_path) as conn:
        rows = conn.execute(
            """
            SELECT p.slug, p.name, p.path, p.start_date, p.timeline_target,
                   p.estimated_hours, p.include_weekends, p.hours_per_day, p.status_override,
                   p.share_tier, p.purpose, p.career_reward, p.social_reward,
                   p.personal_motivation, p.updated_at,
                   COUNT(m.id) AS milestone_total,
                   SUM(CASE WHEN m.status = 'done' THEN 1 ELSE 0 END) AS milestone_done
            FROM projects p
            LEFT JOIN project_milestones m ON m.project_slug = p.slug
            GROUP BY p.slug
            ORDER BY p.timeline_target ASC, p.name ASC
            """
        ).fetchall()
    return [dict(row) for row in rows]


def list_milestones(db_path: Path = PROJECTS_DB_PATH) -> list[dict[str, object]]:
    """
    Return all project milestones ordered by due date and project slug.

    Used by the dashboard generator to render per-project checklists and
    to build milestone triplets in the overview relationship graph.
    """
    with connect_projects_db(db_path) as conn:
        rows = conn.execute(
            """
            SELECT id, project_slug, title, due_date, matched_benefit, share_tier, status
            FROM project_milestones
            ORDER BY CASE WHEN due_date = '' THEN 1 ELSE 0 END, due_date ASC, id ASC
            """
        ).fetchall()
    return [dict(row) for row in rows]


def main() -> int:
    """Parse CLI arguments and dispatch to the requested projects command."""
    parser = argparse.ArgumentParser(description="Manage ~/.agents/managing-partner/projects.db")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("init", help="Create projects.db schema if missing")
    sub.add_parser("migrate", help="Migrate projects from legacy registry.db into projects.db")
    list_parser = sub.add_parser("list", help="List projects from projects.db")
    list_parser.add_argument("--json", action="store_true", help="Output JSON instead of text")
    args = parser.parse_args()

    if args.command == "init":
        with connect_projects_db():
            pass
        print(f"Initialized {PROJECTS_DB_PATH}")
        return 0

    if args.command == "migrate":
        stats = migrate_from_legacy()
        print(
            f"Migration complete -> {PROJECTS_DB_PATH} "
            f"(projects={stats['projects_migrated']}, milestones={stats['milestones_migrated']})"
        )
        return 0

    projects = list_projects()
    if args.json:
        print(json.dumps(projects, indent=2))
        return 0

    if not projects:
        print("No projects registered yet. Run `projects_db.py migrate` or add a project.")
        return 0

    for item in projects:
        done = item["milestone_done"] or 0
        total = item["milestone_total"] or 0
        print(
            f"- {item['slug']} ({item['timeline_target'] or 'unscheduled'}) "
            f"[{done}/{total} milestones, tier={item['share_tier']}] — {item['name']}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
