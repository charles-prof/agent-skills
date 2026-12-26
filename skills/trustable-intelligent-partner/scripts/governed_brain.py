#!/usr/bin/env python3
"""Step 1 of Trustable Intelligent Partner v2: Governed Brain, Source Links & Audit Log.

Enforces fail-closed per-agent allowlists over scopes, share_tiers, and skills.
Every fact carries a mandatory source_id link.
Every retrieval, skill check, and write is logged in audit_log.
"""

from __future__ import annotations

import argparse
import json
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (
    SHARE_TIERS,
    connect_sqlite,
    ensure_no_secrets,
    get_global_db_path,
)

GOVERNANCE_SCHEMA = """
CREATE TABLE IF NOT EXISTS agent_policies (
    agent_id TEXT PRIMARY KEY,
    allowed_scopes TEXT NOT NULL,
    allowed_share_tiers TEXT NOT NULL,
    allowed_skills TEXT NOT NULL,
    enabled INTEGER NOT NULL DEFAULT 1,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS governed_facts (
    id TEXT PRIMARY KEY,
    scope TEXT NOT NULL,
    subject TEXT NOT NULL,
    claim TEXT NOT NULL,
    source_id TEXT NOT NULL,
    source_kind TEXT NOT NULL DEFAULT 'user',
    share_tier TEXT NOT NULL DEFAULT 'private' CHECK (share_tier IN ('private', 'mentor-safe')),
    created_at TEXT NOT NULL,
    superseded_by TEXT DEFAULT NULL,
    lifecycle_state TEXT NOT NULL DEFAULT 'active' CHECK (lifecycle_state IN ('active', 'merged', 'superseded', 'synthesized')),
    version INTEGER NOT NULL DEFAULT 1,
    immutable INTEGER NOT NULL DEFAULT 0,
    exclude_from_dream INTEGER NOT NULL DEFAULT 0,
    source_memory_ids TEXT NOT NULL DEFAULT '[]'
);

CREATE INDEX IF NOT EXISTS idx_governed_facts_scope ON governed_facts(scope);
CREATE INDEX IF NOT EXISTS idx_governed_facts_tier ON governed_facts(share_tier);
CREATE INDEX IF NOT EXISTS idx_governed_facts_lifecycle ON governed_facts(lifecycle_state);

CREATE TABLE IF NOT EXISTS memory_state_changes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    memory_id TEXT NOT NULL,
    old_state TEXT NOT NULL,
    new_state TEXT NOT NULL,
    pointer_id TEXT DEFAULT NULL,
    reason TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_memory_state_changes_mem ON memory_state_changes(memory_id);

CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    agent_id TEXT NOT NULL,
    action TEXT NOT NULL,
    scope TEXT NOT NULL,
    requested_skill TEXT NOT NULL DEFAULT '',
    decision TEXT NOT NULL CHECK (decision IN ('allow', 'deny')),
    reason TEXT NOT NULL,
    returned_count INTEGER NOT NULL DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_audit_log_agent ON audit_log(agent_id);

CREATE TABLE IF NOT EXISTS trusted_agents (
    agent_name TEXT PRIMARY KEY,
    trust_level TEXT NOT NULL CHECK (trust_level IN ('trusted', 'probation', 'blocked')),
    allowed_scopes TEXT NOT NULL,
    last_verified_at TEXT NOT NULL,
    notes TEXT NOT NULL DEFAULT ''
);
"""


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def init_governance(db_path: Path | None = None) -> Path:
    path = db_path or get_global_db_path()
    with connect_sqlite(path) as conn:
        conn.executescript(GOVERNANCE_SCHEMA)
        cols = {row["name"] for row in conn.execute("PRAGMA table_info(governed_facts)").fetchall()}
        migrations = [
            ("lifecycle_state", "ALTER TABLE governed_facts ADD COLUMN lifecycle_state TEXT NOT NULL DEFAULT 'active'"),
            ("version", "ALTER TABLE governed_facts ADD COLUMN version INTEGER NOT NULL DEFAULT 1"),
            ("immutable", "ALTER TABLE governed_facts ADD COLUMN immutable INTEGER NOT NULL DEFAULT 0"),
            ("exclude_from_dream", "ALTER TABLE governed_facts ADD COLUMN exclude_from_dream INTEGER NOT NULL DEFAULT 0"),
            ("source_memory_ids", "ALTER TABLE governed_facts ADD COLUMN source_memory_ids TEXT NOT NULL DEFAULT '[]'"),
        ]
        for col, sql in migrations:
            if col not in cols:
                conn.execute(sql)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_governed_facts_lifecycle ON governed_facts(lifecycle_state)")
    return path


def _log_audit(
    conn,
    agent_id: str,
    action: str,
    scope: str,
    decision: str,
    reason: str,
    requested_skill: str = "",
    returned_count: int = 0,
) -> None:
    conn.execute(
        """
        INSERT INTO audit_log (ts, agent_id, action, scope, requested_skill, decision, reason, returned_count)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (utc_now(), agent_id, action, scope, requested_skill, decision, reason, returned_count),
    )


def _load_policy(conn, agent_id: str) -> dict | None:
    row = conn.execute(
        "SELECT * FROM agent_policies WHERE agent_id = ?", (agent_id,)
    ).fetchone()
    if not row:
        return None
    return {
        "agent_id": row["agent_id"],
        "allowed_scopes": json.loads(row["allowed_scopes"]),
        "allowed_share_tiers": json.loads(row["allowed_share_tiers"]),
        "allowed_skills": json.loads(row["allowed_skills"]),
        "enabled": bool(row["enabled"]),
        "updated_at": row["updated_at"],
    }


def _matches_scope(allowed_patterns: list[str], requested_scope: str) -> bool:
    """Return True only if an explicit grant, '*', or prefix 'ns:*' authorizes requested_scope."""
    req = requested_scope.strip()
    if not req:
        return False
    if "*" in allowed_patterns:
        return True
    if req == "*":
        return False
    for raw_pattern in allowed_patterns:
        pattern = str(raw_pattern).strip()
        if req == pattern:
            return True
        if pattern.endswith(":*") and req.startswith(pattern[:-1]):
            return True
    return False


def _scope_allowed(policy: dict, scope: str) -> bool:
    return _matches_scope(policy["allowed_scopes"], scope)


def _skill_allowed(policy: dict, skill: str) -> bool:
    skills = policy["allowed_skills"]
    return "*" in skills or skill in skills


def cmd_init(args: argparse.Namespace) -> None:
    path = init_governance()
    print(f"Governance schema ready in {path}")


def cmd_policy_set(args: argparse.Namespace) -> None:
    db_path = init_governance()
    scopes = [s.strip() for s in args.scopes.split(",") if s.strip()]
    tiers = [t.strip() for t in args.share_tiers.split(",") if t.strip()]
    skills = [s.strip() for s in args.skills.split(",") if s.strip()]

    for t in tiers:
        if t not in SHARE_TIERS:
            raise ValueError(f"Invalid share_tier '{t}'. Must be one of: {', '.join(SHARE_TIERS)}")
    if not scopes or not tiers or not skills:
        raise ValueError("scopes, share_tiers, and skills must each have at least one entry.")

    with connect_sqlite(db_path) as conn:
        conn.execute(
            """
            INSERT INTO agent_policies (agent_id, allowed_scopes, allowed_share_tiers, allowed_skills, enabled, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(agent_id) DO UPDATE SET
                allowed_scopes = excluded.allowed_scopes,
                allowed_share_tiers = excluded.allowed_share_tiers,
                allowed_skills = excluded.allowed_skills,
                enabled = excluded.enabled,
                updated_at = excluded.updated_at
            """,
            (
                args.agent_id,
                json.dumps(scopes),
                json.dumps(tiers),
                json.dumps(skills),
                0 if args.disable else 1,
                utc_now(),
            ),
        )
        _log_audit(
            conn,
            agent_id=args.agent_id,
            action="policy_set",
            scope=",".join(scopes),
            decision="allow",
            reason=f"tiers={tiers}, skills={skills}, enabled={not args.disable}",
        )
    print(f"Policy saved for '{args.agent_id}' (enabled={not args.disable})")


def cmd_policy_list(args: argparse.Namespace) -> None:
    db_path = init_governance()
    with connect_sqlite(db_path) as conn:
        rows = conn.execute("SELECT * FROM agent_policies ORDER BY agent_id").fetchall()
    if not rows:
        print("No agent policies configured yet.")
        return
    for r in rows:
        status = "ENABLED" if r["enabled"] else "DISABLED"
        print(
            f"• {r['agent_id']} [{status}]\n"
            f"  scopes: {r['allowed_scopes']} | tiers: {r['allowed_share_tiers']} | skills: {r['allowed_skills']}"
        )


def cmd_add_fact(args: argparse.Namespace) -> None:
    ensure_no_secrets(args.subject, args.claim, args.source_id)
    if args.share_tier not in SHARE_TIERS:
        raise ValueError(f"Invalid share_tier '{args.share_tier}'.")
    if not args.source_id.strip():
        raise ValueError("source_id is required — every governed fact must link to its source.")

    db_path = init_governance()
    fact_id = f"fact_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    with connect_sqlite(db_path) as conn:
        conn.execute(
            """
            INSERT INTO governed_facts (id, scope, subject, claim, source_id, source_kind, share_tier, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                fact_id,
                args.scope,
                args.subject,
                args.claim,
                args.source_id.strip(),
                args.source_kind,
                args.share_tier,
                utc_now(),
            ),
        )
        _log_audit(
            conn,
            agent_id=args.agent_id,
            action="write_fact",
            scope=args.scope,
            decision="allow",
            reason=f"fact_id={fact_id}, source_id={args.source_id.strip()}, tier={args.share_tier}",
            returned_count=1,
        )
    print(f"Stored {fact_id} (scope={args.scope}, tier={args.share_tier}, source={args.source_id.strip()})")


def cmd_query(args: argparse.Namespace) -> None:
    db_path = init_governance()
    with connect_sqlite(db_path) as conn:
        policy = _load_policy(conn, args.agent_id)
        if policy is None:
            _log_audit(conn, args.agent_id, "query", args.scope, "deny", "No policy registered (fail-closed)")
            conn.commit()
            print(f"DENIED: No policy registered for agent '{args.agent_id}' (fail-closed).", file=sys.stderr)
            sys.exit(2)
        if not policy["enabled"]:
            _log_audit(conn, args.agent_id, "query", args.scope, "deny", "Agent policy is disabled")
            conn.commit()
            print(f"DENIED: Agent '{args.agent_id}' is disabled.", file=sys.stderr)
            sys.exit(2)
        if not _scope_allowed(policy, args.scope):
            _log_audit(conn, args.agent_id, "query", args.scope, "deny", f"Scope '{args.scope}' not in allowlist")
            conn.commit()
            print(f"DENIED: Scope '{args.scope}' is not allowed for '{args.agent_id}'.", file=sys.stderr)
            sys.exit(2)

        tiers = policy["allowed_share_tiers"]
        placeholders = ",".join("?" for _ in tiers)
        sql = f"""
            SELECT * FROM governed_facts
            WHERE superseded_by IS NULL
              AND share_tier IN ({placeholders})
        """
        params: list[object] = list(tiers)
        if args.scope != "*":
            if args.scope.endswith(":*"):
                sql += " AND scope LIKE ?"
                params.append(args.scope[:-1] + "%")
            else:
                sql += " AND scope = ?"
                params.append(args.scope)
        if args.contains:
            sql += " AND (subject LIKE ? OR claim LIKE ?)"
            like = f"%{args.contains}%"
            params.extend([like, like])
        sql += " ORDER BY created_at DESC LIMIT ?"
        params.append(args.limit)

        rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
        _log_audit(
            conn,
            args.agent_id,
            "query",
            args.scope,
            "allow",
            f"tiers={tiers}, contains={args.contains or ''}",
            returned_count=len(rows),
        )

    if args.json:
        print(json.dumps(rows, indent=2))
        return
    if not rows:
        print(f"0 governed facts returned for agent='{args.agent_id}' scope='{args.scope}'.")
        return
    for r in rows:
        print(
            f"• [{r['id']}] ({r['scope']} | {r['share_tier']}) {r['subject']}: {r['claim']}\n"
            f"  source: {r['source_id']} ({r['source_kind']})"
        )


def cmd_check_skill(args: argparse.Namespace) -> None:
    db_path = init_governance()
    with connect_sqlite(db_path) as conn:
        policy = _load_policy(conn, args.agent_id)
        if policy is None or not policy["enabled"]:
            reason = "No policy registered (fail-closed)" if policy is None else "Agent policy is disabled"
            _log_audit(conn, args.agent_id, "check_skill", "*", "deny", reason, requested_skill=args.skill)
            conn.commit()
            print(f"DENIED: {reason}", file=sys.stderr)
            sys.exit(2)
        if not _skill_allowed(policy, args.skill):
            _log_audit(
                conn,
                args.agent_id,
                "check_skill",
                "*",
                "deny",
                f"Skill '{args.skill}' not in allowlist",
                requested_skill=args.skill,
            )
            conn.commit()
            print(f"DENIED: Skill '{args.skill}' is not allowed for '{args.agent_id}'.", file=sys.stderr)
            sys.exit(2)
        _log_audit(
            conn,
            args.agent_id,
            "check_skill",
            "*",
            "allow",
            f"Skill '{args.skill}' permitted",
            requested_skill=args.skill,
        )
    print(f"ALLOWED: '{args.agent_id}' may use skill '{args.skill}'.")


def cmd_audit(args: argparse.Namespace) -> None:
    db_path = init_governance()
    with connect_sqlite(db_path) as conn:
        if args.agent_id:
            rows = conn.execute(
                "SELECT * FROM audit_log WHERE agent_id = ? ORDER BY id DESC LIMIT ?",
                (args.agent_id, args.limit),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM audit_log ORDER BY id DESC LIMIT ?",
                (args.limit,),
            ).fetchall()
    if not rows:
        print("Audit log is empty.")
        return
    for r in rows:
        skill_part = f" skill={r['requested_skill']}" if r["requested_skill"] else ""
        print(
            f"[{r['ts']}] {r['decision'].upper():5s} agent={r['agent_id']} "
            f"action={r['action']} scope={r['scope']}{skill_part} "
            f"rows={r['returned_count']} | {r['reason']}"
        )


def cmd_trust_set(args: argparse.Namespace) -> None:
    db_path = init_governance()
    scopes = [s.strip() for s in args.scopes.split(",") if s.strip()]
    if not scopes:
        raise ValueError("scopes must have at least one entry.")
    with connect_sqlite(db_path) as conn:
        conn.execute(
            """
            INSERT INTO trusted_agents (agent_name, trust_level, allowed_scopes, last_verified_at, notes)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(agent_name) DO UPDATE SET
                trust_level = excluded.trust_level,
                allowed_scopes = excluded.allowed_scopes,
                last_verified_at = excluded.last_verified_at,
                notes = excluded.notes
            """,
            (args.agent_name, args.trust_level, json.dumps(scopes), utc_now(), args.notes or ""),
        )
        _log_audit(
            conn,
            agent_id="trustable-intelligent-partner",
            action="trust_set",
            scope=",".join(scopes),
            requested_skill=args.agent_name,
            decision="allow" if args.trust_level == "trusted" else "deny",
            reason=f"trust_level={args.trust_level}",
        )
    print(f"Trusted agent record updated: {args.agent_name} ({args.trust_level}, scopes={scopes})")


def cmd_trust_list(args: argparse.Namespace) -> None:
    db_path = init_governance()
    with connect_sqlite(db_path) as conn:
        rows = [dict(r) for r in conn.execute("SELECT * FROM trusted_agents ORDER BY agent_name").fetchall()]
    if not rows:
        print("No trusted agents registered.")
        return
    for r in rows:
        print(
            f"• {r['agent_name']} [{r['trust_level']}] "
            f"scopes={r['allowed_scopes']} | verified={r['last_verified_at']}"
        )


def _classify_delegation_tier(scope: str) -> str:
    """Classify delegation scope into safe git-reversible vs grave destructive/security (fail-closed)."""
    s = scope.lower().strip()
    grave_tokens = ("delete", "drop", "remove", "force", "deploy", "security", "prod", "secret", "credential", "key")
    if any(tok in s for tok in grave_tokens):
        return "GRAVE_DESTRUCTIVE_OR_SECURITY"
    safe_prefixes = ("write:docs", "write:code", "review:code", "edit:docs", "edit:code", "read:", "test:")
    if s.startswith(safe_prefixes):
        return "SAFE_GIT_REVERSIBLE"
    return "GRAVE_DESTRUCTIVE_OR_SECURITY"


def cmd_check_delegation(args: argparse.Namespace) -> None:
    """Fail-closed delegation gate with two-tier SCM risk classification."""
    db_path = init_governance()
    denied_reason = ""
    tier = _classify_delegation_tier(args.scope)
    is_sensitive = any(tok in args.scope.lower() for tok in ("write", "edit", "deploy", "security", "prod", "secret"))
    with connect_sqlite(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM trusted_agents WHERE agent_name = ?",
            (args.target_agent,),
        ).fetchone()
        if not row:
            denied_reason = f"Unknown/unverified agent '{args.target_agent}' is blocked from delegation."
        elif row["trust_level"] != "trusted":
            denied_reason = f"Agent '{args.target_agent}' has trust_level='{row['trust_level']}' (must be 'trusted')."
        else:
            allowed_scopes = json.loads(row["allowed_scopes"])
            if not _matches_scope(allowed_scopes, args.scope):
                denied_reason = (
                    f"Agent '{args.target_agent}' is not approved for scope '{args.scope}' "
                    f"(allowed: {allowed_scopes})."
                )
        if denied_reason:
            _log_audit(
                conn,
                agent_id=args.agent_id,
                action="delegate",
                scope=args.scope,
                requested_skill=args.target_agent,
                decision="deny",
                reason=f"[{tier}] {denied_reason}",
            )
            conn.commit()
            print(f"DENIED [{tier}]: {denied_reason}", file=sys.stderr)
            if tier == "GRAVE_DESTRUCTIVE_OR_SECURITY":
                print(
                    "GRAVE WARNING: Destructive or security-sensitive scope requires fresh explicit "
                    "human approval every single time.",
                    file=sys.stderr,
                )
            else:
                print(
                    f"SCM ALLOWLIST OPTION (git-reversible only): "
                    f"governed_brain.py trust-set --agent-name {args.target_agent} "
                    f"--trust-level trusted --scopes {args.scope}",
                    file=sys.stderr,
                )
            sys.exit(2)
        _log_audit(
            conn,
            agent_id=args.agent_id,
            action="delegate",
            scope=args.scope,
            requested_skill=args.target_agent,
            decision="allow",
            reason=f"[{tier}] delegated to trusted agent '{args.target_agent}'",
        )
    print(f"ALLOWED [{tier}]: Delegate '{args.scope}' -> '{args.target_agent}'")
    if tier == "GRAVE_DESTRUCTIVE_OR_SECURITY":
        print(
            "GRAVE WARNING: Destructive or security-sensitive scope — confirm explicitly "
            "with the user before executing and run /agents to observe."
        )
    elif is_sensitive:
        print("WATCH NOTICE: Write task — run /agents to observe which agent is executing this.")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Governed Brain, Source Links, Delegation & Audit Log (v3)")
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", help="Initialize governance tables in registry.db")
    p_init.set_defaults(func=cmd_init)

    p_tset = sub.add_parser("trust-set", help="Register or update a trusted agent for delegation")
    p_tset.add_argument("--agent-name", required=True)
    p_tset.add_argument("--trust-level", required=True, choices=("trusted", "probation", "blocked"))
    p_tset.add_argument("--scopes", required=True, help="Comma-separated scopes or '*'")
    p_tset.add_argument("--notes", default="")
    p_tset.set_defaults(func=cmd_trust_set)

    p_tlist = sub.add_parser("trust-list", help="List trusted/blocked agents")
    p_tlist.set_defaults(func=cmd_trust_list)

    p_del = sub.add_parser("check-delegation", help="Fail-closed delegation check before invoking a subagent")
    p_del.add_argument("--agent-id", default="trustable-intelligent-partner")
    p_del.add_argument("--target-agent", required=True)
    p_del.add_argument("--scope", required=True)
    p_del.set_defaults(func=cmd_check_delegation)

    p_pset = sub.add_parser("policy-set", help="Set fail-closed allowlist for an agent")
    p_pset.add_argument("--agent-id", required=True)
    p_pset.add_argument("--scopes", required=True, help="Comma-separated project slugs or '*'")
    p_pset.add_argument("--share-tiers", required=True, help="Comma-separated: private,mentor-safe")
    p_pset.add_argument("--skills", required=True, help="Comma-separated skill names or '*'")
    p_pset.add_argument("--disable", action="store_true")
    p_pset.set_defaults(func=cmd_policy_set)

    p_plist = sub.add_parser("policy-list", help="List configured agent policies")
    p_plist.set_defaults(func=cmd_policy_list)

    p_add = sub.add_parser("add-fact", help="Store a source-linked governed fact")
    p_add.add_argument("--scope", required=True, help="Project slug or 'global'")
    p_add.add_argument("--subject", required=True)
    p_add.add_argument("--claim", required=True)
    p_add.add_argument("--source-id", required=True, help="e.g. episode:ep_..., file:..., user:2026-12-20")
    p_add.add_argument("--source-kind", default="user")
    p_add.add_argument("--share-tier", default="private", choices=SHARE_TIERS)
    p_add.add_argument("--agent-id", default="user")
    p_add.set_defaults(func=cmd_add_fact)

    p_q = sub.add_parser("query", help="Fail-closed governed query")
    p_q.add_argument("--agent-id", required=True)
    p_q.add_argument("--scope", required=True)
    p_q.add_argument("--contains", default="")
    p_q.add_argument("--limit", type=int, default=20)
    p_q.add_argument("--json", action="store_true")
    p_q.set_defaults(func=cmd_query)

    p_cs = sub.add_parser("check-skill", help="Fail-closed skill permission check")
    p_cs.add_argument("--agent-id", required=True)
    p_cs.add_argument("--skill", required=True)
    p_cs.set_defaults(func=cmd_check_skill)

    p_aud = sub.add_parser("audit", help="View recent audit log entries")
    p_aud.add_argument("--agent-id", default="")
    p_aud.add_argument("--limit", type=int, default=20)
    p_aud.set_defaults(func=cmd_audit)

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    try:
        args.func(args)
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
