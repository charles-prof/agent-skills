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
from device_ai import (
    format_device_report_text,
    get_device_ai_profile_path,
    load_or_detect_device_ai,
    run_device_ai_wizard,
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


AGENT_TARGETS = {
    "antigravity": Path.home() / ".gemini" / "config" / "agents" / "trustable-intelligent-partner",
    "claude": Path.home() / ".claude" / "agents" / "trustable-intelligent-partner",
    "codex": Path.home() / ".codex" / "agents" / "trustable-intelligent-partner",
    "opencode": Path.home() / ".config" / "opencode" / "agents" / "trustable-intelligent-partner",
}

DEFAULT_TOOLS = ["read_file", "run_command", "search_web", "invoke_subagent"]
SELECTABLE_TOOLS = ["read_file", "run_command", "search_web", "invoke_subagent", "write_file", "edit_file"]
TRUSTED_CORE_SKILLS = [
    "trustable-intelligent-partner",
    "agent-memory-systems",
    "verification-before-completion",
    "brainstorming",
]


def detect_agent_hosts() -> list[str]:
    """Return agent target names whose base config directory exists."""
    return [name for name, dest in AGENT_TARGETS.items() if dest.parent.parent.exists()]


def interactive_tool_selector(options: list[str], preselected: set[str] | None = None) -> list[str]:
    """Select tools with stdlib curses checkbox UI, falling back to numbered prompt."""
    selected = set(preselected or options)
    if sys.stdin.isatty() and sys.stdout.isatty():
        try:
            import curses

            def _ui(stdscr) -> list[str]:
                curses.curs_set(0)
                idx = 0
                while True:
                    stdscr.clear()
                    stdscr.addstr(0, 0, "Select tools (Space=toggle, Enter=confirm, q=keep default):")
                    for i, tool in enumerate(options):
                        mark = "[x]" if tool in selected else "[ ]"
                        prefix = "> " if i == idx else "  "
                        stdscr.addstr(i + 2, 0, f"{prefix}{mark} {tool}")
                    stdscr.refresh()
                    key = stdscr.getch()
                    if key in (curses.KEY_UP, ord("k")):
                        idx = (idx - 1) % len(options)
                    elif key in (curses.KEY_DOWN, ord("j")):
                        idx = (idx + 1) % len(options)
                    elif key == ord(" "):
                        t = options[idx]
                        if t in selected:
                            selected.remove(t)
                        else:
                            selected.add(t)
                    elif key in (10, 13, curses.KEY_ENTER):
                        return [t for t in options if t in selected] or list(options)
                    elif key in (ord("q"), 27):
                        return list(options)

            return curses.wrapper(_ui)
        except Exception:
            pass

    print("Available tools:")
    for i, tool in enumerate(options, 1):
        print(f"  {i}. {tool}")
    raw = input("Enter numbers to enable (comma-separated, blank=all): ").strip()
    if not raw:
        return list(options)
    picked: list[str] = []
    for part in raw.split(","):
        part = part.strip()
        if part.isdigit():
            pos = int(part) - 1
            if 0 <= pos < len(options):
                picked.append(options[pos])
    return picked or list(options)


def _write_agent_policy(tools: list[str], scm_mode: str = "strict") -> None:
    """Persist least-privilege TIP tool/scope grants to governed_brain.py."""
    from governed_brain import _log_audit, init_governance

    allowed_scopes = ["read:*", "write:memory", "delegate:docs"]
    if scm_mode == "git_safe_prompt":
        allowed_scopes.append("write:git_safe")
    if any(t in ("write_file", "edit_file") for t in tools):
        allowed_scopes.append("write:explicit_tools")

    db_path = init_governance()
    with connect_sqlite(db_path) as conn:
        conn.execute(
            """
            INSERT INTO agent_policies (agent_id, allowed_scopes, allowed_share_tiers, allowed_skills, enabled, updated_at)
            VALUES (?, ?, ?, ?, 1, ?)
            ON CONFLICT(agent_id) DO UPDATE SET
                allowed_scopes = excluded.allowed_scopes,
                allowed_share_tiers = excluded.allowed_share_tiers,
                allowed_skills = excluded.allowed_skills,
                enabled = 1,
                updated_at = excluded.updated_at
            """,
            (
                "trustable-intelligent-partner",
                json.dumps(allowed_scopes),
                json.dumps(["private", "mentor-safe"]),
                json.dumps(TRUSTED_CORE_SKILLS),
                datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
            ),
        )
        _log_audit(
            conn,
            agent_id="trustable-intelligent-partner",
            action="policy_set",
            scope=",".join(allowed_scopes),
            decision="allow",
            reason=f"init_partner installed least-privilege agent (scm={scm_mode}, tools={tools})",
        )


def install_custom_agent(
    tools_csv: str,
    agent_target: str = "antigravity",
    agent_dir_override: str | None = None,
    scm_mode: str = "strict",
) -> list[Path]:
    """Install the Trustable Intelligent Partner custom agent.md with selected tools."""
    tools = [t.strip() for t in tools_csv.split(",") if t.strip()] or list(DEFAULT_TOOLS)
    tools_yaml = "\n".join(f"  - {t}" for t in tools)
    src = Path(__file__).resolve().parent.parent / "agents" / "trustable-intelligent-partner.md"
    body = src.read_text(encoding="utf-8") if src.exists() else "# Trustable Intelligent Partner Agent\n"
    if body.startswith("---"):
        parts = body.split("---", 2)
        if len(parts) == 3:
            body = parts[2].lstrip("\n")
    content = (
        "---\n"
        "name: trustable-intelligent-partner\n"
        'description: "Human-centered AI Partner agent combining Duty, Dale Carnegie motivation alignment, fail-closed governed brain (source-linked facts + audit log), temporal triplet graph (deadline slippage & competing rewards), and ~150x token-saving /compact memory loops."\n'
        f"tools:\n{tools_yaml}\n"
        "---\n\n"
        f"{body}"
    )

    if agent_dir_override:
        destinations = [Path(agent_dir_override).expanduser()]
    elif agent_target == "all":
        detected = detect_agent_hosts()
        destinations = [AGENT_TARGETS[name] for name in (detected or ["antigravity"])]
    else:
        destinations = [AGENT_TARGETS[agent_target]]

    written: list[Path] = []
    for base in destinations:
        base.mkdir(parents=True, exist_ok=True)
        out = base / "agent.md"
        out.write_text(content, encoding="utf-8")
        written.append(out)
    _write_agent_policy(tools, scm_mode=scm_mode)
    return written


def main() -> int:
    parser = argparse.ArgumentParser(description="Initialize Trustable Intelligent Partner memory")
    parser.add_argument("--project-dir", default=None, help="Project directory (defaults to cwd)")
    parser.add_argument("--backend", choices=BACKENDS, default="sqlite", help="Memory backend preference")
    parser.add_argument("--background", default="software-engineer", help="User context (e.g. student, indie-dev, team-lead)")
    parser.add_argument("--eli5-confirmed", action="store_true", help="Mark ELI5 onboarding as understood")
    parser.add_argument("--install-agent", action="store_true", help="Install global custom agent.md for /agents")
    parser.add_argument(
        "--agent-target",
        choices=("all", "antigravity", "claude", "codex", "opencode"),
        default="antigravity",
        help="Target agent host(s) for agent.md installation",
    )
    parser.add_argument("--interactive-tools", action="store_true", help="Open curses/numbered tool selector TUI")
    parser.add_argument(
        "--tools",
        default=",".join(DEFAULT_TOOLS),
        help="Comma-separated tools to enable on the custom agent",
    )
    parser.add_argument("--agent-dir", default=None, help="Override destination directory for agent.md")
    parser.add_argument(
        "--scm-mode",
        choices=("strict", "git_safe_prompt"),
        default="git_safe_prompt",
        help="Two-tier SCM delegation policy (strict or git_safe_prompt)",
    )
    parser.add_argument(
        "--wizard",
        action="store_true",
        help="Guided plain-English setup (no flags to remember)",
    )
    args = parser.parse_args()

    checkpoint_mode = None
    if args.wizard:
        detected = detect_agent_hosts()
        print("\n=== Trustable Intelligent Partner — Guided Setup ===")
        print(f"Detected AI apps on this computer: {', '.join(detected) or 'none (will set up for antigravity)'}")
        choice = input(
            "Where should I install your Partner? [1] All detected apps  [2] Only Antigravity (agy)  [1]: "
        ).strip()
        args.agent_target = "antigravity" if choice == "2" else "all"
        print("\nHow should your Partner handle delegating work to other helpers?")
        print("  [1] Easy for git-tracked work, strict grave warning for delete/deploy/security (recommended)")
        print("  [2] Strict: always block until I manually add each helper")
        scm_choice = input("Choose [1/2] [1]: ").strip() or "1"
        args.scm_mode = "strict" if scm_choice == "2" else "git_safe_prompt"
        print("\nHow often should your Partner quietly save milestones so you don't lose context?")
        print("  [1] Intense coding (~2.5 min / 150s -> cron */3 * * * *)")
        print("  [2] Parallel / multi-tasking (~25 min / 1500s -> cron */25 * * * *)")
        print("  [3] Manual (I'll say 'can i /compact')")
        interval_choice = input("Choose [1/2/3] [2]: ").strip() or "2"
        checkpoint_mode = {
            "1": ("intense", "*/3 * * * *", "every ~3 min"),
            "2": ("parallel", "*/25 * * * *", "every ~25 min"),
            "3": ("manual", None, "manual ('can i /compact')"),
        }.get(interval_choice, ("parallel", "*/25 * * * *", "every ~25 min"))
        device_ai_profile = run_device_ai_wizard(interactive=True, offer_install=True)
        args.install_agent = True
        args.interactive_tools = True
    else:
        device_ai_profile = load_or_detect_device_ai(force_rescan=False)

    project_root = get_project_root(args.project_dir)
    local_db = init_local_db(args.project_dir)
    global_db = init_global_db()
    profile = save_backend_profile(args.backend, args.background, args.eli5_confirmed)
    try:
        import sqlite3
        from datetime import datetime, timezone
        with sqlite3.connect(str(global_db)) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS partner_preferences (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                INSERT INTO partner_preferences (key, value, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
                """,
                ("scm_delegation_mode", args.scm_mode, datetime.now(timezone.utc).isoformat()),
            )
    except Exception:
        pass
    deps = check_dependencies(project_root)

    print(f"Local memory DB ready: {local_db}")
    print(f"Global partner DB ready: {global_db}")
    print(f"Backend profile saved: {profile} (backend={args.backend}, eli5_confirmed={args.eli5_confirmed})")
    print(f"SCM delegation mode: {args.scm_mode} (grave warning always active for delete/deploy/security)")
    print(f"Detected agent hosts: {', '.join(detect_agent_hosts()) or 'none'}")
    print(format_device_report_text(device_ai_profile))
    print(f"Shared Device AI profile: {get_device_ai_profile_path()} (mode={device_ai_profile['preferences']['ai_mode']})")
    if args.install_agent:
        tools_csv = args.tools
        if args.interactive_tools:
            picked = interactive_tool_selector(SELECTABLE_TOOLS, {t.strip() for t in tools_csv.split(",") if t.strip()})
            tools_csv = ",".join(picked)
        installed = install_custom_agent(tools_csv, args.agent_target, args.agent_dir, scm_mode=args.scm_mode)
        for p in installed:
            print(f"Custom agent installed: {p} (tools={tools_csv})")
        print("\nWhat to do next:")
        target_names = detect_agent_hosts() if args.agent_target == "all" else [args.agent_target]
        hints = {
            "antigravity": "Antigravity (agy): Run /agents and pick trustable-intelligent-partner (or exit & reopen agy if you just changed permissions).",
            "claude": "Claude Code: Start a new session (or run /agents) so it loads trustable-intelligent-partner.",
            "codex": "Codex: Restart Codex to pick up the updated agent profile.",
            "opencode": "OpenCode: Restart OpenCode to reload your agents list.",
        }
        for name in target_names or ["antigravity"]:
            if name in hints:
                print(f"  - {hints[name]}")
        if checkpoint_mode:
            mode_name, cron_expr, label = checkpoint_mode
            print(f"\nAuto-checkpoint preference: {mode_name} ({label})")
            if cron_expr:
                print(
                    f"  Paste this in your chat to enable it: "
                    f"/schedule {cron_expr} Check recent progress; if there is a meaningful win, bug fix, or scar, "
                    f"save it with remember.py. Otherwise skip quietly."
                )
    print("\nDependency Check:")
    for name, info in deps.items():
        status = "OK" if info["found"] else f"MISSING -> run: {info['install_cmd']}"
        print(f"  - {name}: {status} ({info['role']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
