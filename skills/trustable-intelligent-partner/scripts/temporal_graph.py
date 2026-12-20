#!/usr/bin/env python3
"""Step 2 of Trustable Intelligent Partner v2: Temporal Triplet Graph & Slippage Detector.

Local-first SQLite implementation of Graphiti-style temporal triplets:
  Entity -> Relationship -> Entity  [valid_from, valid_to]

Includes a deterministic slippage & competing-reward analyzer over registry.db:
  - Overlapping active target dates (competing social/career rewards)
  - Active projects with missing milestones
  - Active projects with stale git/folder activity (> stale_days)
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import SHARE_TIERS, connect_sqlite, ensure_no_secrets, get_global_db_path

GRAPH_SCHEMA = """
CREATE TABLE IF NOT EXISTS temporal_triplets (
    id TEXT PRIMARY KEY,
    subject TEXT NOT NULL,
    predicate TEXT NOT NULL,
    object TEXT NOT NULL,
    valid_from TEXT NOT NULL,
    valid_to TEXT DEFAULT NULL,
    source_id TEXT NOT NULL,
    share_tier TEXT NOT NULL DEFAULT 'private' CHECK (share_tier IN ('private', 'mentor-safe')),
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_triplets_subject ON temporal_triplets(subject);
CREATE INDEX IF NOT EXISTS idx_triplets_predicate ON temporal_triplets(predicate);
CREATE INDEX IF NOT EXISTS idx_triplets_valid ON temporal_triplets(valid_from, valid_to);
"""

DATE_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def today_iso() -> str:
    return date.today().isoformat()


def init_graph(db_path: Path | None = None) -> Path:
    path = db_path or get_global_db_path()
    with connect_sqlite(path) as conn:
        conn.executescript(GRAPH_SCHEMA)
    return path


def _extract_date(text: str) -> date | None:
    m = DATE_RE.search(text or "")
    if not m:
        return None
    try:
        return date.fromisoformat(m.group(1))
    except ValueError:
        return None


def _last_activity_date(project_path: str) -> tuple[date | None, str]:
    p = Path(project_path)
    if not p.exists():
        return None, "path_missing"
    if (p / ".git").is_dir():
        try:
            out = subprocess.check_output(
                ["git", "-C", str(p), "log", "-1", "--format=%cs"],
                text=True,
                stderr=subprocess.DEVNULL,
            ).strip()
            if out:
                return date.fromisoformat(out), "git"
        except Exception:
            pass
    try:
        mtime = datetime.fromtimestamp(os.path.getmtime(p)).date()
        return mtime, "mtime"
    except OSError:
        return None, "unreadable"


def cmd_init(args: argparse.Namespace) -> None:
    path = init_graph()
    print(f"Temporal triplet graph ready in {path}")


def cmd_add(args: argparse.Namespace) -> None:
    ensure_no_secrets(args.subject, args.predicate, args.object, args.source_id)
    if not args.source_id.strip():
        raise ValueError("source_id is required for every temporal triplet.")
    db_path = init_graph()
    tid = f"tr_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    with connect_sqlite(db_path) as conn:
        conn.execute(
            """
            INSERT INTO temporal_triplets
                (id, subject, predicate, object, valid_from, valid_to, source_id, share_tier, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                tid,
                args.subject,
                args.predicate,
                args.object,
                args.valid_from or today_iso(),
                args.valid_to or None,
                args.source_id.strip(),
                args.share_tier,
                utc_now(),
            ),
        )
    print(
        f"Added {tid}: ({args.subject}) -[{args.predicate}]-> ({args.object}) "
        f"[valid_from={args.valid_from or today_iso()}, valid_to={args.valid_to or 'open'}]"
    )


def cmd_expire(args: argparse.Namespace) -> None:
    db_path = init_graph()
    end = args.valid_to or today_iso()
    with connect_sqlite(db_path) as conn:
        cur = conn.execute(
            "UPDATE temporal_triplets SET valid_to = ? WHERE id = ?",
            (end, args.id),
        )
    if cur.rowcount == 0:
        print(f"ERROR: Triplet '{args.id}' not found.", file=sys.stderr)
        sys.exit(1)
    print(f"Expired {args.id} (valid_to={end})")


def cmd_query(args: argparse.Namespace) -> None:
    db_path = init_graph()
    as_of = args.at or today_iso()
    sql = """
        SELECT * FROM temporal_triplets
        WHERE valid_from <= ?
          AND (valid_to IS NULL OR valid_to >= ?)
    """
    params: list[object] = [as_of, as_of]
    if args.subject:
        sql += " AND subject = ?"
        params.append(args.subject)
    if args.predicate:
        sql += " AND predicate = ?"
        params.append(args.predicate)
    sql += " ORDER BY valid_from DESC, id DESC LIMIT ?"
    params.append(args.limit)

    with connect_sqlite(db_path) as conn:
        rows = [dict(r) for r in conn.execute(sql, params).fetchall()]

    if args.json:
        print(json.dumps(rows, indent=2))
        return
    if not rows:
        print(f"No valid triplets found as of {as_of}.")
        return
    for r in rows:
        print(
            f"• [{r['id']}] ({r['subject']}) -[{r['predicate']}]-> ({r['object']})\n"
            f"  window: {r['valid_from']} -> {r['valid_to'] or 'open'} | source: {r['source_id']}"
        )


def cmd_sync_projects(args: argparse.Namespace) -> None:
    db_path = init_graph()
    inserted = 0
    now = utc_now()
    with connect_sqlite(db_path) as conn:
        projects = conn.execute("SELECT * FROM projects").fetchall()
        for p in projects:
            subj = f"project:{p['slug']}"
            src = f"registry:project:{p['slug']}"
            pairs = []
            if p["timeline_target"]:
                pairs.append(("targets_timeline", p["timeline_target"], p["share_tier"]))
            if p["career_reward"]:
                pairs.append(("delivers_career_reward", p["career_reward"], p["share_tier"]))
            if p["social_reward"]:
                pairs.append(("delivers_social_reward", p["social_reward"], "private"))
            for pred, obj, tier in pairs:
                exists = conn.execute(
                    """
                    SELECT 1 FROM temporal_triplets
                    WHERE subject = ? AND predicate = ? AND object = ? AND valid_to IS NULL
                    """,
                    (subj, pred, obj),
                ).fetchone()
                if not exists:
                    tid = f"tr_{uuid.uuid4().hex[:10]}"
                    conn.execute(
                        """
                        INSERT INTO temporal_triplets
                            (id, subject, predicate, object, valid_from, valid_to, source_id, share_tier, created_at)
                        VALUES (?, ?, ?, ?, ?, NULL, ?, ?, ?)
                        """,
                        (tid, subj, pred, obj, today_iso(), src, tier, now),
                    )
                    inserted += 1
    print(f"Synced projects -> {inserted} new temporal triplet(s) added.")


def cmd_analyze(args: argparse.Namespace) -> None:
    db_path = init_graph()
    today = date.today()
    dated_active: list[tuple[dict, date]] = []
    findings: list[dict] = []

    with connect_sqlite(db_path) as conn:
        projects = [dict(r) for r in conn.execute("SELECT * FROM projects ORDER BY slug").fetchall()]
        ms_counts = {
            r["project_slug"]: r["cnt"]
            for r in conn.execute(
                "SELECT project_slug, COUNT(*) AS cnt FROM project_milestones GROUP BY project_slug"
            ).fetchall()
        }

    for p in projects:
        timeline = (p.get("timeline_target") or "").lower()
        is_hold = "on hold" in timeline
        target = _extract_date(p.get("timeline_target") or "")
        is_active = ("active" in timeline or target is not None) and not is_hold
        if not is_active:
            continue

        if target is not None:
            dated_active.append((p, target))

        cnt = ms_counts.get(p["slug"], 0)
        if cnt == 0:
            findings.append({
                "kind": "slip_risk_no_milestones",
                "severity": "medium",
                "projects": [p["slug"]],
                "detail": f"Active project '{p['slug']}' ({p['timeline_target']}) has 0 milestones.",
                "suggestion": "Add 1–2 concrete milestones with due dates to track real progress.",
            })

        last_dt, src_kind = _last_activity_date(p.get("path") or "")
        if last_dt is not None:
            age_days = (today - last_dt).days
            if age_days > args.stale_days:
                findings.append({
                    "kind": "slip_risk_stale",
                    "severity": "high" if target and (target - today).days <= 10 else "medium",
                    "projects": [p["slug"]],
                    "detail": (
                        f"Active project '{p['slug']}' has had no {src_kind} activity for {age_days} days "
                        f"(last: {last_dt.isoformat()}, target: {p['timeline_target']})."
                    ),
                    "suggestion": "Either start a focused sprint today or push the target date out realistically.",
                })

    # Detect competing rewards / overlapping active deadlines
    dated_active.sort(key=lambda item: item[1])
    for i in range(len(dated_active)):
        p1, d1 = dated_active[i]
        for j in range(i + 1, len(dated_active)):
            p2, d2 = dated_active[j]
            gap = abs((d2 - d1).days)
            if gap <= args.window_days:
                suggested = (d2 + timedelta(days=7)).isoformat()
                findings.append({
                    "kind": "competing_rewards",
                    "severity": "high",
                    "projects": [p1["slug"], p2["slug"]],
                    "detail": (
                        f"'{p1['slug']}' ({d1.isoformat()}) and '{p2['slug']}' ({d2.isoformat()}) "
                        f"are {gap} day(s) apart — competing for the same energy window."
                    ),
                    "suggestion": (
                        f"Keep the higher-trust deadline on {d1.isoformat()} and consider rescheduling "
                        f"the second project to {suggested}."
                    ),
                })

    if args.json:
        print(json.dumps({"as_of": today.isoformat(), "findings": findings}, indent=2))
        return

    print(f"=== Temporal Slippage & Competing-Reward Check (as of {today.isoformat()}) ===")
    print(f"Active dated projects: {len(dated_active)} | Findings: {len(findings)}\n")
    if not findings:
        print("No slippage risks or competing reward collisions detected.")
        return
    for f in findings:
        print(f"[{f['severity'].upper():6s}] {f['kind']}: {f['detail']}")
        print(f"         -> {f['suggestion']}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Temporal Triplet Graph & Slippage Detector (v2 Step 2)")
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", help="Create temporal_triplets table")
    p_init.set_defaults(func=cmd_init)

    p_add = sub.add_parser("add", help="Add a temporal triplet")
    p_add.add_argument("--subject", required=True)
    p_add.add_argument("--predicate", required=True)
    p_add.add_argument("--object", required=True)
    p_add.add_argument("--valid-from", default="")
    p_add.add_argument("--valid-to", default="")
    p_add.add_argument("--source-id", required=True)
    p_add.add_argument("--share-tier", default="private", choices=SHARE_TIERS)
    p_add.set_defaults(func=cmd_add)

    p_exp = sub.add_parser("expire", help="Close a triplet's validity window")
    p_exp.add_argument("--id", required=True)
    p_exp.add_argument("--valid-to", default="")
    p_exp.set_defaults(func=cmd_expire)

    p_q = sub.add_parser("query", help="Query valid triplets as of a date")
    p_q.add_argument("--subject", default="")
    p_q.add_argument("--predicate", default="")
    p_q.add_argument("--at", default="")
    p_q.add_argument("--limit", type=int, default=30)
    p_q.add_argument("--json", action="store_true")
    p_q.set_defaults(func=cmd_query)

    p_sync = sub.add_parser("sync-projects", help="Project registry.db projects into temporal_triplets")
    p_sync.set_defaults(func=cmd_sync_projects)

    p_an = sub.add_parser("analyze", help="Detect deadline slippage and competing rewards")
    p_an.add_argument("--window-days", type=int, default=3)
    p_an.add_argument("--stale-days", type=int, default=5)
    p_an.add_argument("--json", action="store_true")
    p_an.set_defaults(func=cmd_analyze)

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
