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
import math
import os
import re
import subprocess
import sys
import uuid
from collections import Counter, deque
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import SHARE_TIERS, connect_sqlite, ensure_no_secrets, get_global_db_path

PRESCRIBED_ENTITY_TYPES = (
    "Project",
    "Milestone",
    "Reward",
    "Person",
    "Skill",
    "Risk",
    "Agent",
)

GRAPH_BACKENDS = (
    "local_hybrid_sqlite",
    "graphiti_neo4j",
    "graphiti_falkordb",
    "postgres_pgvector",
)

ONTOLOGY_MODES = (
    "prescribed_plus_hitl",
    "open",
    "strict_prescribed",
)

TOKEN_RE = re.compile(r"[a-z0-9]+")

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
    created_at TEXT NOT NULL,
    context_note TEXT NOT NULL DEFAULT '',
    subject_type TEXT NOT NULL DEFAULT '',
    object_type TEXT NOT NULL DEFAULT '',
    embedding_json TEXT NOT NULL DEFAULT '{}',
    superseded_by TEXT DEFAULT NULL
);

CREATE INDEX IF NOT EXISTS idx_triplets_subject ON temporal_triplets(subject);
CREATE INDEX IF NOT EXISTS idx_triplets_predicate ON temporal_triplets(predicate);
CREATE INDEX IF NOT EXISTS idx_triplets_valid ON temporal_triplets(valid_from, valid_to);

CREATE VIRTUAL TABLE IF NOT EXISTS temporal_triplets_fts USING fts5(
    id UNINDEXED,
    subject,
    predicate,
    object,
    context_note
);

CREATE TABLE IF NOT EXISTS ontology_candidates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL CHECK (kind IN ('entity_type', 'predicate')),
    name TEXT NOT NULL,
    sample_triplet_id TEXT DEFAULT NULL,
    status TEXT NOT NULL DEFAULT 'pending_approval' CHECK (status IN ('pending_approval', 'approved', 'rejected')),
    created_at TEXT NOT NULL,
    approved_at TEXT DEFAULT NULL,
    UNIQUE(kind, name)
);

CREATE TABLE IF NOT EXISTS partner_preferences (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""

DATE_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def today_iso() -> str:
    return date.today().isoformat()


def _compute_vector(text: str) -> dict[str, float]:
    """Compute a normalized term-frequency vector using pure Python stdlib."""
    tokens = TOKEN_RE.findall((text or "").lower())
    if not tokens:
        return {}
    counts = Counter(tokens)
    norm = math.sqrt(sum(c * c for c in counts.values()))
    if norm == 0:
        return {}
    return {tok: round(c / norm, 6) for tok, c in counts.items()}


def _cosine_sim(v1: dict[str, float], v2: dict[str, float]) -> float:
    if not v1 or not v2:
        return 0.0
    if len(v1) > len(v2):
        v1, v2 = v2, v1
    return sum(val * v2.get(tok, 0.0) for tok, val in v1.items())


def _get_pref(conn, key: str, default: str) -> str:
    row = conn.execute("SELECT value FROM partner_preferences WHERE key = ?", (key,)).fetchone()
    return str(row["value"]) if row else default


def _queue_ontology_candidate(conn, kind: str, name: str, triplet_id: str) -> None:
    clean = (name or "").strip()
    if not clean:
        return
    if kind == "entity_type" and clean in PRESCRIBED_ENTITY_TYPES:
        return
    conn.execute(
        """
        INSERT OR IGNORE INTO ontology_candidates (kind, name, sample_triplet_id, status, created_at)
        VALUES (?, ?, ?, 'pending_approval', ?)
        """,
        (kind, clean, triplet_id, utc_now()),
    )


def init_graph(db_path: Path | None = None) -> Path:
    path = db_path or get_global_db_path()
    with connect_sqlite(path) as conn:
        conn.executescript(GRAPH_SCHEMA)
        cols = {row["name"] for row in conn.execute("PRAGMA table_info(temporal_triplets)").fetchall()}
        migrations = [
            ("context_note", "ALTER TABLE temporal_triplets ADD COLUMN context_note TEXT NOT NULL DEFAULT ''"),
            ("subject_type", "ALTER TABLE temporal_triplets ADD COLUMN subject_type TEXT NOT NULL DEFAULT ''"),
            ("object_type", "ALTER TABLE temporal_triplets ADD COLUMN object_type TEXT NOT NULL DEFAULT ''"),
            ("embedding_json", "ALTER TABLE temporal_triplets ADD COLUMN embedding_json TEXT NOT NULL DEFAULT '{}'"),
            ("superseded_by", "ALTER TABLE temporal_triplets ADD COLUMN superseded_by TEXT DEFAULT NULL"),
        ]
        for col, sql in migrations:
            if col not in cols:
                conn.execute(sql)
        # Ensure defaults for configurable preferences
        now = utc_now()
        conn.execute(
            "INSERT OR IGNORE INTO partner_preferences (key, value, updated_at) VALUES ('graph_backend', 'local_hybrid_sqlite', ?)",
            (now,),
        )
        conn.execute(
            "INSERT OR IGNORE INTO partner_preferences (key, value, updated_at) VALUES ('ontology_mode', 'prescribed_plus_hitl', ?)",
            (now,),
        )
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
    context_note = getattr(args, "context_note", "") or ""
    subject_type = getattr(args, "subject_type", "") or ""
    object_type = getattr(args, "object_type", "") or ""
    ensure_no_secrets(args.subject, args.predicate, args.object, args.source_id, context_note)
    if not args.source_id.strip():
        raise ValueError("source_id is required for every temporal triplet.")
    db_path = init_graph()
    tid = f"tr_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    emb_text = f"{args.subject} {args.predicate} {args.object} {context_note}"
    emb_json = json.dumps(_compute_vector(emb_text))
    with connect_sqlite(db_path) as conn:
        ontology_mode = _get_pref(conn, "ontology_mode", "prescribed_plus_hitl")
        if ontology_mode == "strict_prescribed":
            for etype in (subject_type, object_type):
                if etype and etype not in PRESCRIBED_ENTITY_TYPES:
                    raise ValueError(
                        f"Entity type '{etype}' rejected by strict_prescribed ontology. "
                        f"Allowed: {', '.join(PRESCRIBED_ENTITY_TYPES)}"
                    )
        conn.execute(
            """
            INSERT INTO temporal_triplets
                (id, subject, predicate, object, valid_from, valid_to, source_id, share_tier,
                 created_at, context_note, subject_type, object_type, embedding_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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
                context_note,
                subject_type,
                object_type,
                emb_json,
            ),
        )
        conn.execute(
            "INSERT INTO temporal_triplets_fts (id, subject, predicate, object, context_note) VALUES (?, ?, ?, ?, ?)",
            (tid, args.subject, args.predicate, args.object, context_note),
        )
        if ontology_mode == "prescribed_plus_hitl":
            if subject_type:
                _queue_ontology_candidate(conn, "entity_type", subject_type, tid)
            if object_type:
                _queue_ontology_candidate(conn, "entity_type", object_type, tid)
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


def _private_project_refs() -> set[str]:
    """Return slugs and names of projects marked private so mentor-safe queries fail closed."""
    global_db = get_global_db_path()
    if not global_db.exists():
        return set()
    refs: set[str] = set()
    with connect_sqlite(global_db) as conn:
        for row in conn.execute("SELECT slug, name FROM projects WHERE share_tier != 'mentor-safe'").fetchall():
            if row["slug"]:
                refs.add(str(row["slug"]).strip().lower())
            if row["name"]:
                refs.add(str(row["name"]).strip().lower())
    return refs


def _filter_mentor_safe_triplets(rows: list[dict]) -> list[dict]:
    """Exclude triplets owned by or referencing a private project even if labeled mentor-safe."""
    private_refs = _private_project_refs()
    filtered: list[dict] = []
    for row in rows:
        if row.get("share_tier") != "mentor-safe":
            continue
        if private_refs:
            subj = str(row.get("subject") or "").strip().lower()
            obj = str(row.get("object") or "").strip().lower()
            src = str(row.get("source_id") or "").strip().lower()
            if subj in private_refs or obj in private_refs or src in private_refs:
                continue
        filtered.append(row)
    return filtered


def cmd_query(args: argparse.Namespace) -> None:
    db_path = init_graph()
    as_of = args.at or today_iso()
    audience = getattr(args, "audience", "private")
    sql = """
        SELECT * FROM temporal_triplets
        WHERE valid_from <= ?
          AND (valid_to IS NULL OR valid_to >= ?)
    """
    params: list[object] = [as_of, as_of]
    if audience == "mentor-safe":
        sql += " AND share_tier = 'mentor-safe'"
    if args.subject:
        sql += " AND subject = ?"
        params.append(args.subject)
    if args.predicate:
        sql += " AND predicate = ?"
        params.append(args.predicate)
    sql += " ORDER BY valid_from DESC, id DESC"
    if audience != "mentor-safe":
        sql += " LIMIT ?"
        params.append(args.limit)

    with connect_sqlite(db_path) as conn:
        rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
    if audience == "mentor-safe":
        rows = _filter_mentor_safe_triplets(rows)[: args.limit]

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


def cmd_hybrid_search(args: argparse.Namespace) -> None:
    """Hybrid RRF search: FTS5 keyword + local cosine similarity + bounded BFS graph traversal."""
    db_path = init_graph()
    as_of = args.at or today_iso()
    query_text = args.query.strip()
    if not query_text:
        raise ValueError("query must not be empty.")
    q_vec = _compute_vector(query_text)
    k = 60.0

    with connect_sqlite(db_path) as conn:
        audience = getattr(args, "audience", "private")
        base_sql = """
            SELECT * FROM temporal_triplets
            WHERE valid_from <= ? AND (valid_to IS NULL OR valid_to >= ?)
        """
        if audience == "mentor-safe":
            base_sql += " AND share_tier = 'mentor-safe'"
        all_rows = [
            dict(r)
            for r in conn.execute(base_sql, (as_of, as_of)).fetchall()
        ]
        if audience == "mentor-safe":
            all_rows = _filter_mentor_safe_triplets(all_rows)
        by_id = {r["id"]: r for r in all_rows}

        # 1. FTS5 keyword ranking
        fts_ranks: dict[str, int] = {}
        tokens = TOKEN_RE.findall(query_text.lower())
        if tokens:
            fts_query = " OR ".join(f"{t}*" for t in tokens[:8])
            try:
                fts_rows = conn.execute(
                    "SELECT id FROM temporal_triplets_fts WHERE temporal_triplets_fts MATCH ? LIMIT 50",
                    (fts_query,),
                ).fetchall()
                for idx, row in enumerate(fts_rows):
                    if row["id"] in by_id:
                        fts_ranks[row["id"]] = idx + 1
            except Exception:
                pass

        # 2. Local semantic cosine-similarity ranking
        sem_scores: list[tuple[str, float]] = []
        for r in all_rows:
            emb_raw = r.get("embedding_json") or "{}"
            try:
                vec = json.loads(emb_raw) if emb_raw and emb_raw != "{}" else {}
            except json.JSONDecodeError:
                vec = {}
            if not vec:
                vec = _compute_vector(f"{r['subject']} {r['predicate']} {r['object']} {r.get('context_note', '')}")
            sim = _cosine_sim(q_vec, vec)
            if sim > 0:
                sem_scores.append((r["id"], sim))
        sem_scores.sort(key=lambda item: item[1], reverse=True)
        sem_ranks = {tid: idx + 1 for idx, (tid, _) in enumerate(sem_scores)}

        # 3. Bounded BFS graph traversal (depth <= args.depth) from top seed entities
        seed_ids = list(dict.fromkeys(list(fts_ranks.keys())[:3] + [tid for tid, _ in sem_scores[:3]]))
        adj: dict[str, list[tuple[str, str]]] = {}
        for r in all_rows:
            adj.setdefault(r["subject"], []).append((r["object"], r["id"]))
            adj.setdefault(r["object"], []).append((r["subject"], r["id"]))

        hop_map: dict[str, int] = {}
        queue: deque[tuple[str, int]] = deque()
        for sid in seed_ids:
            hop_map[sid] = 0
            sr = by_id[sid]
            queue.append((sr["subject"], 0))
            queue.append((sr["object"], 0))

        visited_nodes: set[str] = set()
        while queue:
            node, depth = queue.popleft()
            if node in visited_nodes or depth >= args.depth:
                continue
            visited_nodes.add(node)
            for neighbor, tid in adj.get(node, []):
                next_hop = depth + 1
                if tid not in hop_map or next_hop < hop_map[tid]:
                    hop_map[tid] = next_hop
                if neighbor not in visited_nodes and next_hop < args.depth:
                    queue.append((neighbor, next_hop))

        # 4. Reciprocal Rank Fusion (RRF)
        scored: list[dict] = []
        candidate_ids = set(fts_ranks) | set(sem_ranks) | set(hop_map)
        for tid in candidate_ids:
            score = 0.0
            if tid in fts_ranks:
                score += 1.0 / (k + fts_ranks[tid])
            if tid in sem_ranks:
                score += 1.0 / (k + sem_ranks[tid])
            if tid in hop_map:
                score += 1.0 / (k + 1 + hop_map[tid] * 5)
            r = by_id[tid]
            scored.append({
                "id": tid,
                "score": round(score, 6),
                "hop": hop_map.get(tid),
                "subject": r["subject"],
                "predicate": r["predicate"],
                "object": r["object"],
                "valid_from": r["valid_from"],
                "valid_to": r["valid_to"],
                "source_id": r["source_id"],
                "share_tier": r["share_tier"],
            })
        scored.sort(key=lambda item: item["score"], reverse=True)
        top = scored[: args.limit]

    if args.json:
        print(json.dumps({"query": query_text, "as_of": as_of, "results": top}, indent=2))
        return
    if not top:
        print(f"No hybrid matches for '{query_text}' as of {as_of}.")
        return
    for item in top:
        hop_label = f"hop={item['hop']}" if item["hop"] is not None else "hop=-"
        print(
            f"• [{item['id']}] score={item['score']} ({hop_label}) "
            f"({item['subject']}) -[{item['predicate']}]-> ({item['object']}) "
            f"| source={item['source_id']}"
        )


def cmd_ontology_list(args: argparse.Namespace) -> None:
    db_path = init_graph()
    with connect_sqlite(db_path) as conn:
        rows = [dict(r) for r in conn.execute("SELECT * FROM ontology_candidates ORDER BY id DESC").fetchall()]
        mode = _get_pref(conn, "ontology_mode", "prescribed_plus_hitl")
    if args.json:
        print(json.dumps({"ontology_mode": mode, "prescribed": list(PRESCRIBED_ENTITY_TYPES), "candidates": rows}, indent=2))
        return
    print(f"Ontology mode: {mode}")
    print(f"Prescribed entity types: {', '.join(PRESCRIBED_ENTITY_TYPES)}")
    if not rows:
        print("No learned candidate types queued.")
        return
    for r in rows:
        print(f"  [{r['id']}] {r['kind']}: {r['name']} — {r['status']} (sample: {r['sample_triplet_id']})")


def cmd_ontology_approve(args: argparse.Namespace) -> None:
    db_path = init_graph()
    with connect_sqlite(db_path) as conn:
        cur = conn.execute(
            "UPDATE ontology_candidates SET status = 'approved', approved_at = ? WHERE id = ?",
            (utc_now(), args.id),
        )
    if cur.rowcount == 0:
        print(f"ERROR: Ontology candidate #{args.id} not found.", file=sys.stderr)
        sys.exit(1)
    print(f"Approved ontology candidate #{args.id}.")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Temporal Context Graph & Slippage Detector (v3)")
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", help="Create temporal_triplets, FTS5, ontology & preference tables")
    p_init.set_defaults(func=cmd_init)

    p_add = sub.add_parser("add", help="Add a temporal triplet")
    p_add.add_argument("--subject", required=True)
    p_add.add_argument("--predicate", required=True)
    p_add.add_argument("--object", required=True)
    p_add.add_argument("--subject-type", default="")
    p_add.add_argument("--object-type", default="")
    p_add.add_argument("--context-note", default="")
    p_add.add_argument("--valid-from", default="")
    p_add.add_argument("--valid-to", default="")
    p_add.add_argument("--source-id", required=True)
    p_add.add_argument("--share-tier", default="private", choices=SHARE_TIERS)
    p_add.set_defaults(func=cmd_add)

    p_hs = sub.add_parser("hybrid-search", help="Hybrid RRF search (FTS5 + local semantic + BFS graph)")
    p_hs.add_argument("--query", required=True)
    p_hs.add_argument("--at", default="")
    p_hs.add_argument("--depth", type=int, default=2)
    p_hs.add_argument("--limit", type=int, default=10)
    p_hs.add_argument("--audience", default="private", choices=("private", "mentor-safe"))
    p_hs.add_argument("--json", action="store_true")
    p_hs.set_defaults(func=cmd_hybrid_search)

    p_ol = sub.add_parser("ontology-list", help="List prescribed ontology and learned candidates")
    p_ol.add_argument("--json", action="store_true")
    p_ol.set_defaults(func=cmd_ontology_list)

    p_oa = sub.add_parser("ontology-approve", help="Approve a learned ontology candidate by ID")
    p_oa.add_argument("--id", type=int, required=True)
    p_oa.set_defaults(func=cmd_ontology_approve)

    p_exp = sub.add_parser("expire", help="Close a triplet's validity window")
    p_exp.add_argument("--id", required=True)
    p_exp.add_argument("--valid-to", default="")
    p_exp.set_defaults(func=cmd_expire)

    p_q = sub.add_parser("query", help="Query valid triplets as of a date")
    p_q.add_argument("--subject", default="")
    p_q.add_argument("--predicate", default="")
    p_q.add_argument("--at", default="")
    p_q.add_argument("--audience", default="private", choices=("private", "mentor-safe"))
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
