#!/usr/bin/env python3
"""Step 4 of Trustable Intelligent Partner v2: mem0-Style Dream Cycle.

Zero-deletion memory consolidation & conservative synthesis over registry.db:
  - Lifecycle states live on governed_facts (indexed `lifecycle_state` column).
  - Conditional writes check `id`, `version`, `lifecycle_state='active'`,
    `immutable=0`, and `exclude_from_dream=0`.
  - Every state change is recorded in `memory_state_changes` and `audit_log`.
  - Synthesis runs off the request path and only creates a summary memory when
    >= min_sources (default 3) independent observations support a group.
"""

from __future__ import annotations

import argparse
import json
import sys
import uuid
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import connect_sqlite, get_global_db_path
from governed_brain import _log_audit, init_governance


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _record_state_change(
    conn,
    memory_id: str,
    old_state: str,
    new_state: str,
    pointer_id: str | None,
    reason: str,
) -> None:
    conn.execute(
        """
        INSERT INTO memory_state_changes (ts, memory_id, old_state, new_state, pointer_id, reason)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (utc_now(), memory_id, old_state, new_state, pointer_id, reason),
    )


def _conditional_transition(
    conn,
    old_id: str,
    new_state: str,
    pointer_id: str,
    reason: str,
) -> bool:
    """Conditional optimistic write. Returns True if transition applied."""
    row = conn.execute(
        "SELECT version, lifecycle_state, immutable, exclude_from_dream FROM governed_facts WHERE id = ?",
        (old_id,),
    ).fetchone()
    if not row:
        return False
    if row["immutable"] or row["exclude_from_dream"] or row["lifecycle_state"] != "active":
        return False

    cur = conn.execute(
        """
        UPDATE governed_facts
        SET lifecycle_state = ?,
            superseded_by = ?,
            version = version + 1
        WHERE id = ?
          AND version = ?
          AND lifecycle_state = 'active'
          AND immutable = 0
          AND exclude_from_dream = 0
        """,
        (new_state, pointer_id, old_id, row["version"]),
    )
    if cur.rowcount != 1:
        return False
    _record_state_change(conn, old_id, row["lifecycle_state"], new_state, pointer_id, reason)
    return True


def cmd_transition(args: argparse.Namespace) -> None:
    db_path = init_governance()
    with connect_sqlite(db_path) as conn:
        ok = _conditional_transition(conn, args.old_id, args.command, args.new_id, args.reason)
        _log_audit(
            conn,
            agent_id="mem0-dream",
            action=args.command,
            scope="*",
            decision="allow" if ok else "deny",
            reason=f"old={args.old_id} new={args.new_id} | {args.reason}"
            if ok
            else f"Skipped (immutable, excluded, non-active, or version conflict): {args.old_id}",
            returned_count=1 if ok else 0,
        )
    if ok:
        print(f"Transitioned {args.old_id} -> {args.command} (pointer={args.new_id})")
    else:
        print(f"SKIPPED: {args.old_id} is immutable, excluded from dream, not active, or conflicted.")


def cmd_synthesize(args: argparse.Namespace) -> None:
    db_path = init_governance()
    created: list[dict] = []

    with connect_sqlite(db_path) as conn:
        rows = conn.execute(
            """
            SELECT * FROM governed_facts
            WHERE lifecycle_state = 'active'
              AND immutable = 0
              AND exclude_from_dream = 0
            ORDER BY created_at ASC
            """
        ).fetchall()

        groups: dict[tuple[str, str], list[dict]] = defaultdict(list)
        for r in rows:
            key = (r["scope"], r["subject"].strip().lower())
            groups[key].append(dict(r))

        for (scope, subject_key), items in groups.items():
            # Conservative rule: require >= min_sources distinct claims
            distinct_claims: dict[str, dict] = {}
            for it in items:
                norm_claim = " ".join(it["claim"].strip().lower().split())
                distinct_claims.setdefault(norm_claim, it)
            if len(distinct_claims) < args.min_sources:
                continue

            support = list(distinct_claims.values())
            support_ids = [s["id"] for s in support]
            subject_display = support[0]["subject"]
            # Avoid duplicating an already-synthesized summary over the exact same set
            existing = conn.execute(
                """
                SELECT id FROM governed_facts
                WHERE scope = ? AND lower(subject) = ? AND source_kind = 'synthesis'
                  AND source_memory_ids = ?
                """,
                (scope, subject_key, json.dumps(support_ids)),
            ).fetchone()
            if existing:
                continue

            share_tier = "private" if any(s["share_tier"] == "private" for s in support) else "mentor-safe"
            summary_claim = (
                f"Synthesized pattern from {len(support)} independent observations: "
                + "; ".join(s["claim"].strip() for s in support)
            )
            syn_id = f"syn_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
            created.append({
                "id": syn_id,
                "scope": scope,
                "subject": subject_display,
                "claim": summary_claim,
                "source_ids": support_ids,
                "share_tier": share_tier,
            })

            if args.apply:
                conn.execute(
                    """
                    INSERT INTO governed_facts
                        (id, scope, subject, claim, source_id, source_kind, share_tier,
                         created_at, lifecycle_state, version, immutable, exclude_from_dream, source_memory_ids)
                    VALUES (?, ?, ?, ?, ?, 'synthesis', ?, ?, 'active', 1, 0, 0, ?)
                    """,
                    (
                        syn_id,
                        scope,
                        subject_display,
                        summary_claim,
                        f"synthesis:{len(support_ids)}_sources",
                        share_tier,
                        utc_now(),
                        json.dumps(support_ids),
                    ),
                )
                _record_state_change(
                    conn,
                    syn_id,
                    "none",
                    "synthesized",
                    syn_id,
                    f"Created from {len(support_ids)} independent observations: {support_ids}",
                )

        mode = "APPLY" if args.apply else "DRY-RUN"
        _log_audit(
            conn,
            agent_id="mem0-dream",
            action="synthesize",
            scope="*",
            decision="allow",
            reason=f"mode={mode} min_sources={args.min_sources} created={len(created)}",
            returned_count=len(created),
        )

    print(f"=== mem0 Conservative Synthesis [{mode}] (min_sources={args.min_sources}) ===")
    if not created:
        print("No groups met the conservative synthesis threshold.")
        return
    for c in created:
        verb = "Created" if args.apply else "Would create"
        print(
            f"• {verb} {c['id']} ({c['scope']} | {c['share_tier']}) {c['subject']}\n"
            f"  sources ({len(c['source_ids'])}): {', '.join(c['source_ids'])}\n"
            f"  summary: {c['claim']}"
        )
    if not args.apply:
        print("\nRe-run with --apply to write these synthesized summary memories.")


def cmd_changes(args: argparse.Namespace) -> None:
    db_path = init_governance()
    with connect_sqlite(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM memory_state_changes ORDER BY id DESC LIMIT ?",
            (args.limit,),
        ).fetchall()
    if not rows:
        print("No memory state changes recorded yet.")
        return
    for r in rows:
        print(
            f"[{r['ts']}] {r['memory_id']}: {r['old_state']} -> {r['new_state']} "
            f"(pointer={r['pointer_id']}) | {r['reason']}"
        )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="mem0-style Dream Cycle & Synthesis (v2 Step 4)")
    sub = parser.add_subparsers(dest="command", required=True)

    p_syn = sub.add_parser("synthesize", help="Conservative off-path synthesis (dry-run by default)")
    p_syn.add_argument("--min-sources", type=int, default=3)
    p_syn.add_argument("--apply", action="store_true")
    p_syn.set_defaults(func=cmd_synthesize)

    for cmd_name, help_txt in (
        ("merge", "Mark old fact merged into new fact (conditional write, zero deletion)"),
        ("supersede", "Mark old fact superseded by new fact (conditional write, zero deletion)"),
    ):
        p = sub.add_parser(cmd_name, help=help_txt)
        p.add_argument("--old-id", required=True)
        p.add_argument("--new-id", required=True)
        p.add_argument("--reason", required=True)
        p.set_defaults(func=cmd_transition)

    p_ch = sub.add_parser("changes", help="Review recorded memory state changes")
    p_ch.add_argument("--limit", type=int, default=20)
    p_ch.set_defaults(func=cmd_changes)

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
