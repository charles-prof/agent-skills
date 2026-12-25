#!/usr/bin/env python3
"""Multi-source AI conversation reader, FTS5 indexer, and safe non-destructive archiver.

Supports Antigravity (brain/*/transcript.jsonl), Claude, Codex, and ChatGPT JSON
exports through a shared normalized schema. Conversation titles are prominently
extracted and FTS5-indexed, AI answers carry their active agent/tools/skills
context snapshot, and secrets are automatically redacted in Markdown digests.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

IST = timezone(timedelta(hours=5, minutes=30))
DEFAULT_BASE_DIR = Path.home() / ".agents" / "managing-partner"
DEFAULT_ARCHIVE_DIR = DEFAULT_BASE_DIR / "archives" / "conversations"
DEFAULT_DB_PATH = DEFAULT_BASE_DIR / "archives" / "conversations.db"
DEFAULT_AGY_BRAIN_DIR = Path.home() / ".gemini" / "antigravity-cli" / "brain"

SECRET_PATTERNS = [
    re.compile(r"(sk-[A-Za-z0-9_-]{16,})"),
    re.compile(r"(ghp_[A-Za-z0-9]{20,})"),
    re.compile(r"(github_pat_[A-Za-z0-9_]{20,})"),
    re.compile(r"(AIza[0-9A-Za-z_-]{20,})"),
    re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._~+/=-]{16,}"),
    re.compile(r"(?i)(ftp_pass|password|api_key|secret)\s*[:=]\s*['\"]?([^\s'\"]{6,})['\"]?"),
]

ARCHIVE_SCHEMA = """
CREATE TABLE IF NOT EXISTS conversations (
    id TEXT PRIMARY KEY,
    source TEXT NOT NULL,
    title TEXT NOT NULL,
    project_slug TEXT NOT NULL DEFAULT 'general',
    started_at TEXT NOT NULL,
    ended_at TEXT NOT NULL,
    month_bucket TEXT NOT NULL,
    share_tier TEXT NOT NULL DEFAULT 'private' CHECK (share_tier IN ('private', 'mentor-safe')),
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'archived')),
    tags TEXT NOT NULL DEFAULT '[]',
    turn_count INTEGER NOT NULL DEFAULT 0,
    source_path TEXT NOT NULL DEFAULT '',
    archive_path TEXT NOT NULL DEFAULT '',
    digest_path TEXT NOT NULL DEFAULT '',
    turns_json TEXT NOT NULL DEFAULT '[]',
    updated_at TEXT NOT NULL
);

CREATE VIRTUAL TABLE IF NOT EXISTS conversations_fts USING fts5(
    id UNINDEXED,
    title,
    project_slug,
    source,
    tags,
    body
);
"""


def redact_secrets(text: str) -> str:
    """Mask API keys, tokens, and password assignments before saving Markdown digests."""
    if not text:
        return ""
    cleaned = text
    for pattern in SECRET_PATTERNS:
        if pattern.groups >= 2:
            cleaned = pattern.sub(lambda m: f"{m.group(1)}=[REDACTED]", cleaned)
        else:
            cleaned = pattern.sub("[REDACTED]", cleaned)
    return cleaned


def clean_user_prompt(raw: str) -> str:
    """Strip Antigravity wrapper tags and metadata blocks while keeping the full human prompt."""
    text = re.sub(r"<ADDITIONAL_METADATA>.*?</ADDITIONAL_METADATA>", "", raw or "", flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r"<ADDITIONAL_METADATA>.*$", "", text, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r"</?USER_REQUEST>", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def clean_title(raw: str, fallback: str = "Untitled conversation") -> str:
    """Normalize whitespace and strip wrapper/metadata tags so titles stay scannable."""
    text = re.sub(r"\s+", " ", clean_user_prompt(raw)).strip()
    if not text:
        return fallback
    return text if len(text) <= 90 else text[:87].rstrip() + "..."


def to_ist_display(iso_str: str) -> str:
    """Format an ISO timestamp in IST (day, date, HH:MM IST) for time-aware reading."""
    try:
        dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        local = dt.astimezone(IST)
        return local.strftime("%a, %d %b %Y · %H:%M IST")
    except ValueError:
        return iso_str or "Unknown time"


def month_bucket_from_iso(iso_str: str) -> str:
    """Return a YYYY-MM archive folder bucket derived from the conversation start time."""
    try:
        dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
        return dt.astimezone(IST).strftime("%Y-%m")
    except ValueError:
        return datetime.now(IST).strftime("%Y-%m")


TOPIC_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("team-lab", ("team-lab", "team lab", "coherent", "rotary team", "volunteer")),
    ("rotaract", ("rotaract", "/rotaract", "18+")),
    ("deploy", ("deploy", "ftp", "godaddy", "plesk", "production", "staging")),
    ("storage", ("storage", "duplicate", "quarantine", "trash", "reclaim", "wiztree", "dist")),
    ("memory", ("remember.py", "recall.py", "dream_cycle", "episodes.db", "compact", "episodic")),
    ("dashboard", ("dashboard", "kanban", "vis-timeline", "chart.js", "tailwind")),
    ("seo", ("noindex", "json-ld", "crawler", "sitemap", "seo")),
    ("drive-upload", ("google drive", "drive url", "bounced", "visitor #19", "submission")),
    ("jury", ("jury", "screening", "runtime", "winner")),
    ("skills", ("skill.md", "governed_brain", "temporal_graph", "init_partner", "subagent")),
    ("testing", ("phpunit", "artisan test", "smoke", "pytest", "e2e", "tdd")),
    ("git-workflow", ("git ", "commit", "branch", "merge", "diff")),
    ("timeline", ("deadline", "collision", "overlap", "realign", "milestone", "slip")),
)

OUTCOME_RE = re.compile(
    r"(?i)\b(deployed|verified|passed|fixed|settled|approved|guardrail|scar|pinned|winner|resolved|completed)\b"
)


def extract_topics(text: str, project_slug: str = "general", limit: int = 5) -> list[str]:
    """Extract concise kebab-case topic tags from conversation text for color linking."""
    haystack = (text or "").lower()
    matched: list[str] = []
    for topic, markers in TOPIC_RULES:
        if any(m in haystack for m in markers):
            matched.append(topic)
        if len(matched) >= limit:
            break
    if not matched and project_slug and project_slug != "general":
        matched.append(project_slug)
    return matched


def _safe_fts_query(raw_query: str) -> str:
    """Turn arbitrary user search input into safe quoted FTS5 prefix tokens."""
    tokens = re.findall(r"[A-Za-z0-9_]+", raw_query or "")
    if not tokens:
        return ""
    return " ".join(f'"{tok}"*' for tok in tokens[:8])


def load_projects_context() -> dict[str, dict[str, Any]]:
    """Load registered projects and milestones from projects.db for timeline linking."""
    try:
        from projects_db import PROJECTS_DB_PATH, connect_projects_db, list_milestones, list_projects

        if not PROJECTS_DB_PATH.exists():
            return {}
        with connect_projects_db(PROJECTS_DB_PATH) as conn:
            projects = list_projects(conn)
            milestones = list_milestones(conn)
    except Exception:  # noqa: BLE001
        return {}

    milestones_by_slug: dict[str, list[dict[str, Any]]] = {}
    for m in milestones:
        milestones_by_slug.setdefault(str(m["project_slug"]), []).append(dict(m))

    context: dict[str, dict[str, Any]] = {}
    for p in projects:
        slug = str(p["slug"])
        context[slug] = {
            "slug": slug,
            "name": str(p.get("name") or slug),
            "path": str(p.get("path") or ""),
            "timeline_target": str(p.get("timeline_target") or ""),
            "status_override": str(p.get("status_override") or ""),
            "career_reward": str(p.get("career_reward") or ""),
            "social_reward": str(p.get("social_reward") or ""),
            "milestones": milestones_by_slug.get(slug, []),
        }
    return context


def detect_project_slug(text: str, known_slugs: list[str] | None = None) -> str:
    """Match a conversation to a registered project slug using workspace paths and text."""
    haystack = (text or "").lower()
    if known_slugs:
        for slug in known_slugs:
            token = slug.lower().replace("-", " ")
            if slug.lower() in haystack or token in haystack:
                return slug
    common = [
        ("cinematrix/shortfilm", "cinematrix-shortfilm"),
        ("agent-skills", "agent-skills"),
        ("charnithi", "charnithi"),
        ("chitramaya", "chitramaya"),
        ("crayoladesignstudio", "crayoladesignstudio"),
        ("pmktemplearchitect", "pmktemplearchitect"),
        ("shanvi", "shanvi"),
        ("kalalayaa", "kalalayaa"),
        ("lrel", "lrel"),
    ]
    for marker, slug in common:
        if marker in haystack:
            return slug
    return "general"


def init_db(db_path: Path = DEFAULT_DB_PATH) -> Path:
    """Create the local SQLite database and FTS5 index for conversation search."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(str(db_path)) as conn:
        conn.executescript(ARCHIVE_SCHEMA)
        conn.commit()
    return db_path


def parse_antigravity_transcript(transcript_path: Path, known_slugs: list[str] | None = None) -> dict[str, Any] | None:
    """Parse an Antigravity transcript.jsonl file into our normalized conversation shape."""
    if not transcript_path.exists():
        return None
    conv_id = transcript_path.parents[2].name if len(transcript_path.parents) >= 3 else transcript_path.stem
    turns: list[dict[str, Any]] = []
    timestamps: list[str] = []
    full_text_parts: list[str] = []
    current_user = ""
    current_tools: list[str] = []
    current_skills: list[str] = []
    current_agent = "default"
    first_prompt = ""

    for line in transcript_path.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        ts = str(event.get("timestamp") or event.get("created_at") or "")
        if ts:
            timestamps.append(ts)
        role = str(event.get("role") or event.get("type") or "").lower()
        content = str(event.get("content") or event.get("text") or "").strip()

        if event.get("agent"):
            current_agent = str(event["agent"])
        if isinstance(event.get("skills"), list):
            current_skills.extend(str(s) for s in event["skills"])
        if event.get("tool_name") or event.get("tool"):
            current_tools.append(str(event.get("tool_name") or event.get("tool")))
        if isinstance(event.get("tool_calls"), list):
            for tc in event["tool_calls"]:
                if isinstance(tc, dict) and tc.get("name"):
                    current_tools.append(str(tc["name"]))

        if role in ("user", "human", "user_input") and content:
            cleaned_user = clean_user_prompt(content)
            if not cleaned_user:
                continue
            if not first_prompt:
                first_prompt = cleaned_user
            current_user = cleaned_user
            full_text_parts.append(cleaned_user)
        elif role in ("assistant", "model", "ai", "planner_response") and content:
            turns.append(
                {
                    "timestamp": ts,
                    "user_prompt": current_user,
                    "ai_answer": content,
                    "context": {
                        "agent": current_agent,
                        "tools": sorted(set(current_tools)),
                        "skills": sorted(set(current_skills)),
                    },
                    "trace": event.get("trace") or "",
                }
            )
            full_text_parts.append(content)
            current_tools = []
            current_skills = []

    if not turns and not first_prompt:
        return None
    started_at = timestamps[0] if timestamps else datetime.now(IST).isoformat()
    ended_at = timestamps[-1] if timestamps else started_at
    combined = "\n".join(full_text_parts)
    slug = detect_project_slug(combined, known_slugs)
    return {
        "id": f"agy_{conv_id}",
        "source": "antigravity",
        "title": clean_title(first_prompt, fallback=f"AGY Session {conv_id[:8]}"),
        "project_slug": slug,
        "started_at": started_at,
        "ended_at": ended_at,
        "month_bucket": month_bucket_from_iso(started_at),
        "share_tier": "private",
        "tags": extract_topics(combined, slug),
        "source_path": str(transcript_path),
        "turns": turns,
    }


def parse_chatgpt_export(export_path: Path, known_slugs: list[str] | None = None) -> list[dict[str, Any]]:
    """Parse a ChatGPT conversations.json export into normalized conversations."""
    if not export_path.exists():
        return []
    raw = json.loads(export_path.read_text(encoding="utf-8", errors="replace"))
    items = raw if isinstance(raw, list) else [raw]
    results: list[dict[str, Any]] = []
    for item in items:
        conv_id = str(item.get("id") or item.get("conversation_id") or "")
        title = clean_title(str(item.get("title") or ""), fallback=f"ChatGPT {conv_id[:8]}")
        create_ts = item.get("create_time")
        started_at = (
            datetime.fromtimestamp(float(create_ts), tz=timezone.utc).isoformat()
            if create_ts
            else datetime.now(IST).isoformat()
        )
        mapping = item.get("mapping") or {}
        turns: list[dict[str, Any]] = []
        current_user = ""
        text_parts: list[str] = [title]
        for node in mapping.values():
            msg = (node or {}).get("message") or {}
            author = ((msg.get("author") or {}).get("role") or "").lower()
            parts = ((msg.get("content") or {}).get("parts") or [])
            content = " ".join(str(p) for p in parts if isinstance(p, str)).strip()
            if not content:
                continue
            text_parts.append(content)
            if author == "user":
                current_user = content
            elif author == "assistant":
                turns.append(
                    {
                        "timestamp": started_at,
                        "user_prompt": current_user,
                        "ai_answer": content,
                        "context": {"agent": "chatgpt", "tools": [], "skills": []},
                        "trace": "",
                    }
                )
        combined_text = "\n".join(text_parts)
        slug = detect_project_slug(combined_text, known_slugs)
        results.append(
            {
                "id": f"chatgpt_{conv_id or abs(hash(title))}",
                "source": "chatgpt",
                "title": title,
                "project_slug": slug,
                "started_at": started_at,
                "ended_at": started_at,
                "month_bucket": month_bucket_from_iso(started_at),
                "share_tier": "private",
                "tags": extract_topics(combined_text, slug),
                "source_path": str(export_path),
                "turns": turns,
            }
        )
    return results


def parse_generic_json_export(
    export_path: Path, source: str, known_slugs: list[str] | None = None
) -> list[dict[str, Any]]:
    """Parse Claude or Codex JSON exports sharing a messages/title list structure."""
    if not export_path.exists():
        return []
    raw = json.loads(export_path.read_text(encoding="utf-8", errors="replace"))
    items = raw if isinstance(raw, list) else [raw]
    results: list[dict[str, Any]] = []
    for item in items:
        conv_id = str(item.get("uuid") or item.get("id") or abs(hash(str(item.get("name", "")))))
        messages = item.get("chat_messages") or item.get("messages") or []
        first_user = next(
            (
                str(m.get("text") or m.get("content") or "")
                for m in messages
                if str(m.get("sender") or m.get("role") or "").lower() in ("human", "user")
            ),
            "",
        )
        title = clean_title(
            str(item.get("title") or item.get("name") or first_user),
            fallback=f"{source.title()} {conv_id[:8]}",
        )
        started_at = str(item.get("created_at") or datetime.now(IST).isoformat())
        turns: list[dict[str, Any]] = []
        current_user = ""
        text_parts: list[str] = [title]
        for msg in messages:
            role = str(msg.get("sender") or msg.get("role") or "").lower()
            content = str(msg.get("text") or msg.get("content") or "").strip()
            if not content:
                continue
            text_parts.append(content)
            if role in ("human", "user"):
                current_user = content
            elif role in ("assistant", "ai", "model"):
                turns.append(
                    {
                        "timestamp": str(msg.get("created_at") or started_at),
                        "user_prompt": current_user,
                        "ai_answer": content,
                        "context": {
                            "agent": str(msg.get("agent") or source),
                            "tools": list(msg.get("tools") or []),
                            "skills": list(msg.get("skills") or []),
                        },
                        "trace": "",
                    }
                )
        combined_text = "\n".join(text_parts)
        slug = detect_project_slug(combined_text, known_slugs)
        results.append(
            {
                "id": f"{source}_{conv_id}",
                "source": source,
                "title": title,
                "project_slug": slug,
                "started_at": started_at,
                "ended_at": str(item.get("updated_at") or started_at),
                "month_bucket": month_bucket_from_iso(started_at),
                "share_tier": "private",
                "tags": extract_topics(combined_text, slug),
                "source_path": str(export_path),
                "turns": turns,
            }
        )
    return results


def upsert_conversation(db_path: Path, conv: dict[str, Any]) -> None:
    """Insert or update a normalized conversation and refresh its FTS5 search entry."""
    init_db(db_path)
    turns = conv.get("turns") or []
    body = "\n".join(
        f"{t.get('user_prompt', '')}\n{t.get('ai_answer', '')}" for t in turns
    )
    tags_json = json.dumps(conv.get("tags") or [])
    now = datetime.now(IST).isoformat()
    with sqlite3.connect(str(db_path)) as conn:
        conn.execute(
            """
            INSERT INTO conversations (
                id, source, title, project_slug, started_at, ended_at,
                month_bucket, share_tier, status, tags, turn_count,
                source_path, archive_path, digest_path, turns_json, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                title = excluded.title,
                project_slug = excluded.project_slug,
                ended_at = excluded.ended_at,
                month_bucket = excluded.month_bucket,
                tags = excluded.tags,
                turn_count = excluded.turn_count,
                turns_json = excluded.turns_json,
                updated_at = excluded.updated_at
            """,
            (
                conv["id"],
                conv["source"],
                conv["title"],
                conv.get("project_slug", "general"),
                conv["started_at"],
                conv.get("ended_at", conv["started_at"]),
                conv.get("month_bucket", month_bucket_from_iso(conv["started_at"])),
                conv.get("share_tier", "private"),
                conv.get("status", "active"),
                tags_json,
                len(turns),
                conv.get("source_path", ""),
                conv.get("archive_path", ""),
                conv.get("digest_path", ""),
                json.dumps(turns),
                now,
            ),
        )
        conn.execute("DELETE FROM conversations_fts WHERE id = ?", (conv["id"],))
        conn.execute(
            "INSERT INTO conversations_fts (id, title, project_slug, source, tags, body) VALUES (?, ?, ?, ?, ?, ?)",
            (
                conv["id"],
                conv["title"],
                conv.get("project_slug", "general"),
                conv["source"],
                " ".join(conv.get("tags") or []),
                redact_secrets(body),
            ),
        )
        conn.commit()


def render_markdown_digest(conv: dict[str, Any]) -> str:
    """Render a clean, secret-redacted Markdown digest centered on AI answers and context."""
    lines = [
        f"# {conv['title']}",
        "",
        f"- **Source:** {conv['source']}",
        f"- **Project:** `{conv.get('project_slug', 'general')}`",
        f"- **Time:** {to_ist_display(conv['started_at'])}",
        f"- **Privacy:** `{conv.get('share_tier', 'private')}`",
        f"- **Tags:** {', '.join(conv.get('tags') or []) or 'none'}",
        "",
    ]
    for idx, turn in enumerate(conv.get("turns") or [], 1):
        ctx = turn.get("context") or {}
        agent = ctx.get("agent") or "default"
        tools = ", ".join(ctx.get("tools") or []) or "none"
        skills = ", ".join(ctx.get("skills") or []) or "none"
        lines.extend(
            [
                f"## Turn {idx}",
                "",
                f"> **You:** {redact_secrets(turn.get('user_prompt', ''))}",
                "",
                f"**Context:** Agent `{agent}` · Skills: `{skills}` · Tools: `{tools}`",
                "",
                redact_secrets(turn.get("ai_answer", "")),
                "",
            ]
        )
    return "\n".join(lines).rstrip() + "\n"


def archive_conversation(
    conv_id: str,
    db_path: Path = DEFAULT_DB_PATH,
    archive_root: Path = DEFAULT_ARCHIVE_DIR,
) -> dict[str, str]:
    """Safely archive a conversation to YYYY-MM/<project-slug>/ without deleting its original."""
    init_db(db_path)
    with sqlite3.connect(str(db_path)) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute("SELECT * FROM conversations WHERE id = ?", (conv_id,)).fetchone()
        if not row:
            raise ValueError(f"Conversation not found: {conv_id}")
        conv = dict(row)
        conv["tags"] = json.loads(conv.get("tags") or "[]")
        conv["turns"] = json.loads(conv.get("turns_json") or "[]")

        dest_dir = archive_root / conv["month_bucket"] / conv["project_slug"]
        dest_dir.mkdir(parents=True, exist_ok=True)
        digest_path = dest_dir / f"{conv_id}.md"
        snapshot_path = dest_dir / f"{conv_id}.json"

        digest_path.write_text(render_markdown_digest(conv), encoding="utf-8")
        snapshot_path.write_text(json.dumps(conv, indent=2), encoding="utf-8")

        if conv["source_path"] and Path(conv["source_path"]).exists():
            backup_path = dest_dir / f"{conv_id}_raw{Path(conv['source_path']).suffix}"
            if not backup_path.exists():
                shutil.copy2(conv["source_path"], backup_path)

        conn.execute(
            """
            UPDATE conversations
            SET status = 'archived', archive_path = ?, digest_path = ?, updated_at = ?
            WHERE id = ?
            """,
            (str(snapshot_path), str(digest_path), datetime.now(IST).isoformat(), conv_id),
        )
        conn.commit()
    return {"id": conv_id, "archive_path": str(snapshot_path), "digest_path": str(digest_path)}


def restore_conversation(conv_id: str, db_path: Path = DEFAULT_DB_PATH) -> dict[str, str]:
    """Restore an archived conversation back to active status while preserving its digest."""
    init_db(db_path)
    with sqlite3.connect(str(db_path)) as conn:
        cur = conn.execute(
            "UPDATE conversations SET status = 'active', updated_at = ? WHERE id = ?",
            (datetime.now(IST).isoformat(), conv_id),
        )
        conn.commit()
        if cur.rowcount == 0:
            raise ValueError(f"Conversation not found: {conv_id}")
    return {"id": conv_id, "status": "active"}


def summarize_thread_audit_and_outcomes(turns: list[dict[str, Any]], max_outcomes: int = 4) -> tuple[dict[str, Any], list[str]]:
    """Aggregate Agent/Skill/Tool counts and verified outcome lines across all turns."""
    agents: dict[str, int] = {}
    skills: dict[str, int] = {}
    tools: dict[str, int] = {}
    outcomes: list[str] = []
    seen_outcomes: set[str] = set()

    for idx, turn in enumerate(turns):
        ctx = turn.get("context") or {}
        agent = str(ctx.get("agent") or "default")
        agents[agent] = agents.get(agent, 0) + 1
        for s in ctx.get("skills") or []:
            skills[str(s)] = skills.get(str(s), 0) + 1
        for tool in ctx.get("tools") or []:
            tools[str(tool)] = tools.get(str(tool), 0) + 1

        if len(outcomes) < max_outcomes:
            answer = str(turn.get("ai_answer") or "")
            for raw_line in answer.splitlines():
                line = raw_line.strip(" -*#>`")
                if 24 <= len(line) <= 180 and OUTCOME_RE.search(line):
                    key = line.lower()[:60]
                    if key not in seen_outcomes:
                        seen_outcomes.add(key)
                        outcomes.append(f"Turn {idx + 1}: {line}")
                        break

    ai_audit = {
        "total_turns": len(turns),
        "agents": dict(sorted(agents.items(), key=lambda x: -x[1])),
        "skills": dict(sorted(skills.items(), key=lambda x: -x[1])),
        "tools": dict(sorted(tools.items(), key=lambda x: -x[1])),
    }
    return ai_audit, outcomes


def find_related_conversations(
    conn: sqlite3.Connection,
    conv: dict[str, Any],
    limit: int = 6,
) -> list[dict[str, Any]]:
    """Find sequential threads sharing the same project or topic tags for quick jump."""
    cid = str(conv["id"])
    slug = str(conv.get("project_slug") or "general")
    tags = set(conv.get("tags") or [])
    rows = conn.execute(
        """
        SELECT id, title, project_slug, started_at, tags, turn_count, status
        FROM conversations
        WHERE id != ?
        ORDER BY started_at DESC
        LIMIT 80
        """,
        (cid,),
    ).fetchall()

    scored: list[tuple[int, dict[str, Any]]] = []
    for row in rows:
        row_tags = set(json.loads(row["tags"] or "[]"))
        overlap = sorted(tags & row_tags)
        same_project = row["project_slug"] == slug and slug != "general"
        score = (3 if same_project else 0) + len(overlap) * 2
        if score <= 0:
            continue
        short_id = row["id"].replace("agy_", "")[:6]
        scored.append(
            (
                score,
                {
                    "id": row["id"],
                    "short_id": f"#{short_id}",
                    "title": row["title"],
                    "project_slug": row["project_slug"],
                    "started_at": row["started_at"],
                    "display_time": to_ist_display(row["started_at"]),
                    "shared_topic": overlap[0] if overlap else row["project_slug"],
                    "turn_count": row["turn_count"],
                    "status": row["status"],
                },
            )
        )

    scored.sort(key=lambda item: (-item[0], item[1]["started_at"]), reverse=False)
    top = [item[1] for item in scored[:limit]]
    top.sort(key=lambda item: item["started_at"], reverse=True)
    return top


def get_conversation_detail(
    conv_id: str,
    db_path: Path = DEFAULT_DB_PATH,
    turn_offset: int = 0,
    turn_limit: int = 25,
    match_query: str = "",
) -> dict[str, Any] | None:
    """Return a conversation with paginated turns, AI audit stats, outcomes, and related IDs."""
    init_db(db_path)
    with sqlite3.connect(str(db_path)) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute("SELECT * FROM conversations WHERE id = ?", (conv_id,)).fetchone()
        if not row:
            return None
        conv = dict(row)
        conv["tags"] = json.loads(conv.get("tags") or "[]")
        all_turns = json.loads(conv.get("turns_json") or "[]")
        conv.pop("turns_json", None)

        ai_audit, outcomes = summarize_thread_audit_and_outcomes(all_turns)
        total_turns = len(all_turns)
        safe_offset = max(0, min(turn_offset, max(0, total_turns - 1))) if total_turns else 0
        safe_limit = max(1, min(turn_limit, 100))

        match_turn_index: int | None = None
        if match_query.strip():
            needle = match_query.strip().lower()
            for idx, t in enumerate(all_turns):
                blob = f"{t.get('user_prompt', '')}\n{t.get('ai_answer', '')}".lower()
                if needle in blob:
                    match_turn_index = idx
                    break

        sliced_turns = [
            {
                **t,
                "user_prompt": clean_user_prompt(str(t.get("user_prompt") or "")),
                "turn_index": safe_offset + idx,
            }
            for idx, t in enumerate(all_turns[safe_offset : safe_offset + safe_limit])
        ]
        projects = load_projects_context()
        related = find_related_conversations(conn, conv)

    return {
        **conv,
        "display_time": to_ist_display(conv["started_at"]),
        "short_id": "#" + conv["id"].replace("agy_", "")[:6],
        "total_turns": total_turns,
        "turn_offset": safe_offset,
        "turn_limit": safe_limit,
        "has_more_turns": (safe_offset + safe_limit) < total_turns,
        "match_turn_index": match_turn_index,
        "ai_audit": ai_audit,
        "outcomes": outcomes,
        "project": projects.get(conv.get("project_slug", "")),
        "related_threads": related,
        "turns": sliced_turns,
    }


def query_conversations(
    db_path: Path = DEFAULT_DB_PATH,
    q: str = "",
    project: str | None = None,
    topic: str | None = None,
    status: str | None = None,
    source: str | None = None,
    limit: int = 30,
    offset: int = 0,
) -> dict[str, Any]:
    """Query conversations with FTS5 search, project/topic filtering, and pagination."""
    init_db(db_path)
    where_clauses: list[str] = []
    params: list[Any] = []
    from_sql = "FROM conversations c"

    cleaned_q = (q or "").strip()
    fts_expr = _safe_fts_query(cleaned_q)
    use_fts = bool(fts_expr)

    if use_fts:
        from_sql = "FROM conversations_fts f JOIN conversations c ON c.id = f.id"
        where_clauses.append("conversations_fts MATCH ?")
        params.append(fts_expr)
    elif cleaned_q:
        where_clauses.append("(c.title LIKE ? OR c.project_slug LIKE ? OR c.tags LIKE ?)")
        like = f"%{cleaned_q}%"
        params.extend([like, like, like])

    if project:
        where_clauses.append("c.project_slug = ?")
        params.append(project)
    if topic:
        where_clauses.append("c.tags LIKE ?")
        params.append(f'%"{topic}"%')
    if status:
        where_clauses.append("c.status = ?")
        params.append(status)
    if source:
        where_clauses.append("c.source = ?")
        params.append(source)

    where_sql = (" WHERE " + " AND ".join(where_clauses)) if where_clauses else ""
    safe_limit = max(1, min(limit, 100))
    safe_offset = max(0, offset)

    with sqlite3.connect(str(db_path)) as conn:
        conn.row_factory = sqlite3.Row
        try:
            total = conn.execute(f"SELECT COUNT(*) {from_sql}{where_sql}", params).fetchone()[0]
            rows = conn.execute(
                f"""
                SELECT c.id, c.source, c.title, c.project_slug, c.started_at,
                       c.month_bucket, c.share_tier, c.status, c.tags, c.turn_count,
                       c.digest_path
                {from_sql}{where_sql}
                ORDER BY c.started_at DESC
                LIMIT ? OFFSET ?
                """,
                [*params, safe_limit, safe_offset],
            ).fetchall()
        except sqlite3.OperationalError:
            like = f"%{cleaned_q}%"
            fallback_where = " WHERE (title LIKE ? OR project_slug LIKE ? OR tags LIKE ?)"
            total = conn.execute(f"SELECT COUNT(*) FROM conversations{fallback_where}", [like, like, like]).fetchone()[0]
            rows = conn.execute(
                f"""
                SELECT id, source, title, project_slug, started_at,
                       month_bucket, share_tier, status, tags, turn_count, digest_path
                FROM conversations{fallback_where}
                ORDER BY started_at DESC
                LIMIT ? OFFSET ?
                """,
                [like, like, like, safe_limit, safe_offset],
            ).fetchall()

        tag_rows = conn.execute("SELECT tags FROM conversations").fetchall()

    topic_counts: dict[str, int] = {}
    for tr in tag_rows:
        for t in json.loads(tr["tags"] or "[]"):
            topic_counts[str(t)] = topic_counts.get(str(t), 0) + 1
    top_topics = [
        {"name": name, "count": cnt}
        for name, cnt in sorted(topic_counts.items(), key=lambda x: (-x[1], x[0]))[:16]
    ]

    items = [
        {
            **dict(r),
            "short_id": "#" + str(r["id"]).replace("agy_", "")[:6],
            "tags": json.loads(r["tags"] or "[]"),
            "display_time": to_ist_display(r["started_at"]),
        }
        for r in rows
    ]
    return {
        "items": items,
        "total": int(total),
        "offset": safe_offset,
        "limit": safe_limit,
        "has_more": (safe_offset + safe_limit) < int(total),
        "topics": top_topics,
        "projects": load_projects_context(),
    }


def search_conversations(
    query: str,
    db_path: Path = DEFAULT_DB_PATH,
    source: str | None = None,
    limit: int = 25,
) -> list[dict[str, Any]]:
    """Search conversations by title, project, tags, and content using SQLite FTS5."""
    return query_conversations(db_path=db_path, q=query, source=source, limit=limit)["items"]


def list_conversations(
    db_path: Path = DEFAULT_DB_PATH,
    status: str | None = None,
    limit: int = 50,
) -> list[dict[str, Any]]:
    """List indexed conversations ordered newest-first with human IST timestamps."""
    return query_conversations(db_path=db_path, status=status, limit=limit)["items"]


def scan_antigravity_dir(
    brain_dir: Path = DEFAULT_AGY_BRAIN_DIR,
    db_path: Path = DEFAULT_DB_PATH,
    limit: int = 200,
) -> int:
    """Scan Antigravity brain directories and index compact transcripts into SQLite FTS5."""
    if not brain_dir.exists():
        return 0
    known_slugs = list(load_projects_context().keys())
    indexed = 0
    for transcript in sorted(brain_dir.glob("*/.system_generated/logs/transcript.jsonl")):
        if indexed >= limit:
            break
        conv = parse_antigravity_transcript(transcript, known_slugs=known_slugs)
        if conv:
            upsert_conversation(db_path, conv)
            indexed += 1
    return indexed


def main() -> int:
    """CLI entrypoint for scanning, searching, listing, archiving, and restoring chats."""
    parser = argparse.ArgumentParser(description="TMP AI Conversation Reader & Archiver")
    parser.add_argument("--db", default=str(DEFAULT_DB_PATH), help="Path to conversations.db")
    parser.add_argument("--archive-dir", default=str(DEFAULT_ARCHIVE_DIR), help="Archive root folder")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_scan = sub.add_parser("scan", help="Scan Antigravity brain transcripts")
    p_scan.add_argument("--brain-dir", default=str(DEFAULT_AGY_BRAIN_DIR))
    p_scan.add_argument("--limit", type=int, default=200)

    p_list = sub.add_parser("list", help="List indexed conversations")
    p_list.add_argument("--status", choices=("active", "archived"), default=None)
    p_list.add_argument("--limit", type=int, default=30)

    p_search = sub.add_parser("search", help="Search conversations by title or content")
    p_search.add_argument("query")
    p_search.add_argument("--source", default=None)
    p_search.add_argument("--limit", type=int, default=25)

    p_arch = sub.add_parser("archive", help="Safely archive a conversation (non-destructive)")
    p_arch.add_argument("id")

    p_rest = sub.add_parser("restore", help="Restore an archived conversation to active view")
    p_rest.add_argument("id")

    args = parser.parse_args()
    db_path = Path(args.db)
    archive_dir = Path(args.archive_dir)

    if args.cmd == "scan":
        count = scan_antigravity_dir(Path(args.brain_dir), db_path, args.limit)
        print(f"Indexed {count} conversation(s) into {db_path}")
        return 0
    if args.cmd == "list":
        rows = list_conversations(db_path, args.status, args.limit)
        for r in rows:
            print(f"[{r['status']}] {r['title']} ({r['id']}) | {r['project_slug']} | {r['display_time']}")
        print(f"Total: {len(rows)}")
        return 0
    if args.cmd == "search":
        rows = search_conversations(args.query, db_path, args.source, args.limit)
        for r in rows:
            print(f"[{r['source']}] {r['title']} ({r['id']}) | {r['project_slug']} | {r['display_time']}")
        print(f"Matches: {len(rows)}")
        return 0
    if args.cmd == "archive":
        res = archive_conversation(args.id, db_path, archive_dir)
        print(f"Archived {res['id']} -> {res['digest_path']}")
        return 0
    if args.cmd == "restore":
        res = restore_conversation(args.id, db_path)
        print(f"Restored {res['id']} -> status={res['status']}")
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
