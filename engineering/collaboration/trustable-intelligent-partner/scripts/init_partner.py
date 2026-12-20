#!/usr/bin/env python3
"""Initialize local episodic memory, global partner registry, backend profile, and dependency checks."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (
    BACKENDS,
    connect_sqlite,
    get_global_db_path,
    get_global_partner_dir,
    get_local_db_path,
    get_local_memory_dir,
    get_project_root,
)

LOCAL_SCHEMA = """
CREATE TABLE IF NOT EXISTS episodes (
    id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    topic TEXT NOT NULL,
    memory_type TEXT NOT NULL DEFAULT 'episodic',
    emotion TEXT NOT NULL,
    valence INTEGER NOT NULL,
    intensity INTEGER NOT NULL CHECK (intensity BETWEEN 1 AND 5),
    pinned INTEGER NOT NULL DEFAULT 0,
    summary TEXT NOT NULL,
    why_it_mattered TEXT NOT NULL,
    guardrail TEXT DEFAULT '',
    status TEXT NOT NULL DEFAULT 'active',
    supersedes_id TEXT DEFAULT NULL
);

CREATE VIRTUAL TABLE IF NOT EXISTS episodes_fts USING fts5(
    id UNINDEXED,
    topic,
    memory_type,
    emotion,
    summary,
    why_it_mattered,
    guardrail
);
"""

GLOBAL_SCHEMA = """
CREATE TABLE IF NOT EXISTS projects (
    slug TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    path TEXT NOT NULL UNIQUE,
    purpose TEXT NOT NULL DEFAULT '',
    timeline_target TEXT NOT NULL DEFAULT '',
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
"""


def check_dependencies(project_root: Path) -> dict[str, dict[str, str | bool]]:
    """Check whether dependent skills (superpowers, agent-memory-systems) are installed."""
    search_bases = [
        project_root / ".agents" / "skills",
        Path.home() / ".gemini" / "config" / "skills",
        Path.home() / ".agents" / "skills",
        Path.home() / ".claude" / "skills",
    ]
    deps = {
        "superpowers": {
            "found": False,
            "install_cmd": "npx skills add obra/superpowers -g -y",
            "role": "Enforces Duty (verification-before-completion) and collaborative brainstorming",
        },
        "agent-memory-systems": {
            "found": False,
            "install_cmd": "npx skills add sickn33/agentic-awesome-skills --skill agent-memory-systems -g -y",
            "role": "Governs tenant/share-tier isolation and Postgres/Pinecone adapters",
        },
    }
    for base in search_bases:
        if not base.exists():
            continue
        for name in deps:
            if (base / name).exists() or any(base.glob(f"*{name}*")):
                deps[name]["found"] = True
    return deps


def init_local_db(project_dir: str | None) -> Path:
    """Create or migrate local episodes.db and episodes/ folder."""
    mem_dir = get_local_memory_dir(project_dir)
    (mem_dir / "episodes").mkdir(parents=True, exist_ok=True)
    db_path = get_local_db_path(project_dir)
    with connect_sqlite(db_path) as conn:
        conn.executescript(LOCAL_SCHEMA)
        for trig in conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'trigger' AND tbl_name = 'episodes'"
        ).fetchall():
            conn.execute(f"DROP TRIGGER IF EXISTS {trig['name']}")
        fts_cols = {row["name"] for row in conn.execute("PRAGMA table_info(episodes_fts)").fetchall()}
        if "memory_type" not in fts_cols or "guardrail" not in fts_cols:
            conn.execute("DROP TABLE IF EXISTS episodes_fts")
        cols = {row["name"] for row in conn.execute("PRAGMA table_info(episodes)").fetchall()}
        if "memory_type" not in cols:
            conn.execute("ALTER TABLE episodes ADD COLUMN memory_type TEXT NOT NULL DEFAULT 'episodic'")
        if "guardrail" not in cols:
            conn.execute("ALTER TABLE episodes ADD COLUMN guardrail TEXT DEFAULT ''")
            if "decision_or_rule" in cols:
                conn.execute("UPDATE episodes SET guardrail = COALESCE(decision_or_rule, '')")
        if "decision_or_rule" in cols:
            conn.execute("ALTER TABLE episodes DROP COLUMN decision_or_rule")
        if "supersedes_id" not in cols:
            conn.execute("ALTER TABLE episodes ADD COLUMN supersedes_id TEXT DEFAULT NULL")
            if "superseded_by" in cols:
                conn.execute("UPDATE episodes SET supersedes_id = superseded_by")
        if "superseded_by" in cols:
            conn.execute("ALTER TABLE episodes DROP COLUMN superseded_by")
        fts_cols = {row["name"] for row in conn.execute("PRAGMA table_info(episodes_fts)").fetchall()}
        if "memory_type" not in fts_cols or "guardrail" not in fts_cols:
            conn.execute("DROP TABLE IF EXISTS episodes_fts")
            conn.execute(
                """
                CREATE VIRTUAL TABLE episodes_fts USING fts5(
                    id UNINDEXED,
                    topic,
                    memory_type,
                    emotion,
                    summary,
                    why_it_mattered,
                    guardrail
                )
                """
            )
            conn.execute(
                """
                INSERT INTO episodes_fts (id, topic, memory_type, emotion, summary, why_it_mattered, guardrail)
                SELECT id, topic, memory_type, emotion, summary, why_it_mattered, guardrail FROM episodes
                """
            )
    return db_path


def init_global_db() -> Path:
    """Create global ~/.agents/partner/registry.db."""
    db_path = get_global_db_path()
    with connect_sqlite(db_path) as conn:
        conn.executescript(GLOBAL_SCHEMA)
    return db_path


def save_backend_profile(backend: str, background: str, eli5_confirmed: bool) -> Path:
    """Persist user's memory backend preference and onboarding status."""
    profile_path = get_global_partner_dir() / "backend.json"
    payload = {
        "backend": backend,
        "user_background": background,
        "eli5_confirmed": eli5_confirmed,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    profile_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return profile_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Initialize Trustable Intelligent Partner memory")
    parser.add_argument("--project-dir", default=None, help="Project directory (defaults to cwd)")
    parser.add_argument("--backend", choices=BACKENDS, default="sqlite", help="Memory backend preference")
    parser.add_argument("--background", default="software-engineer", help="User context (e.g. student, indie-dev, team-lead)")
    parser.add_argument("--eli5-confirmed", action="store_true", help="Mark ELI5 onboarding as understood")
    args = parser.parse_args()

    project_root = get_project_root(args.project_dir)
    local_db = init_local_db(args.project_dir)
    global_db = init_global_db()
    profile = save_backend_profile(args.backend, args.background, args.eli5_confirmed)
    deps = check_dependencies(project_root)

    print(f"Local memory DB ready: {local_db}")
    print(f"Global partner DB ready: {global_db}")
    print(f"Backend profile saved: {profile} (backend={args.backend}, eli5_confirmed={args.eli5_confirmed})")
    print("\nDependency Check:")
    for name, info in deps.items():
        status = "OK" if info["found"] else f"MISSING -> run: {info['install_cmd']}"
        print(f"  - {name}: {status} ({info['role']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
