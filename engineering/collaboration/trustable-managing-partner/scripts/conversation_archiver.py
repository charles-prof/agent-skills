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
from urllib.parse import unquote

IST = timezone(timedelta(hours=5, minutes=30))
DEFAULT_BASE_DIR = Path.home() / ".agents" / "managing-partner"
DEFAULT_ARCHIVE_DIR = DEFAULT_BASE_DIR / "archives" / "conversations"
DEFAULT_DB_PATH = DEFAULT_BASE_DIR / "archives" / "conversations.db"
DEFAULT_AGY_BRAIN_DIR = Path.home() / ".gemini" / "antigravity-cli" / "brain"
DEFAULT_AGY_SUMMARIES_DBS = (
    Path.home() / ".gemini" / "antigravity-cli" / "conversation_summaries.db",
    Path.home() / ".gemini" / "antigravity" / "conversation_summaries.db",
)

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
    parent_id TEXT NOT NULL DEFAULT '',
    is_subagent INTEGER NOT NULL DEFAULT 0,
    agent_name TEXT NOT NULL DEFAULT '',
    preview TEXT NOT NULL DEFAULT '',
    child_count INTEGER NOT NULL DEFAULT 0,
    children_json TEXT NOT NULL DEFAULT '[]',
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
    """Strip Antigravity wrapper tags, settings notices, and metadata blocks from human prompts."""
    text = re.sub(r"<ADDITIONAL_METADATA>.*?</ADDITIONAL_METADATA>", "", raw or "", flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r"<ADDITIONAL_METADATA>.*$", "", text, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r"<USER_SETTINGS_CHANGE>.*?</USER_SETTINGS_CHANGE>", "", text, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r"</?(?:USER_REQUEST|USER_SETTINGS_CHANGE)>", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


TRIVIAL_PROMPTS = frozenset(
    {
        "hello",
        "hello there",
        "hello tip",
        "hi",
        "hey",
        "continue",
        "go",
        "yes",
        "no",
        "ok",
        "okay",
        "ready",
        "i am ready",
        "im ready",
        "done",
        "thanks",
        "thank you",
        "y",
        "n",
        "can i compact now",
        "can i /compact now",
        "can i /compact now/compact",
    }
)
GENERIC_FALLBACK_RE = re.compile(r"^(?:AGY Session|Untitled|ChatGPT)\b", re.IGNORECASE)
SHELL_PASTE_RE = re.compile(r"^[❯>$#]\s")
META_ACK_RE = re.compile(
    r"^(?:hello|hi|hey|yes|no|ok|okay|ready|i am ready|continue|go|done|can i /?compact).*$",
    re.IGNORECASE,
)


def _strip_skill_prefix(text: str) -> str:
    """Remove leading /skill-name slash tokens so the actual human ask stays visible."""
    cleaned = re.sub(r"^(?:/[A-Za-z0-9_.-]+\s*)+", "", (text or "").strip())
    return cleaned.strip()


def _is_trivial_prompt(text: str) -> bool:
    """Return True when text is only a greeting, slash ack, or raw shell paste."""
    raw = re.sub(r"\s+", " ", clean_user_prompt(text)).strip()
    if not raw or SHELL_PASTE_RE.match(raw):
        return True
    stripped = _strip_skill_prefix(raw)
    if not stripped:
        return True
    lowered = stripped.lower().strip(" .!?:/-")
    if lowered in TRIVIAL_PROMPTS:
        return True
    words = re.findall(r"[A-Za-z0-9]+", stripped)
    if len(words) <= 5 and META_ACK_RE.match(lowered):
        return True
    return len(words) < 3 and len(stripped) < 16


def _clean_preview_snippet(raw: str, max_len: int = 120) -> str:
    """Normalize Markdown and wrapper noise into a calm single-line card snippet."""
    text = clean_user_prompt(raw)
    text = re.sub(r"<CONTEXT_SUMMARY>.*?</CONTEXT_SUMMARY>", " ", text, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r"<SYSTEM_MESSAGE>.*?</SYSTEM_MESSAGE>", " ", text, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r"```.*?```", " ", text, flags=re.DOTALL)
    text = re.sub(r"[#*_`>|]+", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return ""
    return text if len(text) <= max_len else text[: max_len - 3].rstrip() + "..."


def _extract_compacted_requests(raw_text: str) -> list[str]:
    """Pull earlier human asks from a /compact <CONTEXT_SUMMARY> block when prompts scrolled off."""
    match = re.search(
        r"#\s*User Requests\s*(.*?)(?:\n#\s+[A-Za-z]|\Z)",
        raw_text or "",
        flags=re.DOTALL | re.IGNORECASE,
    )
    if not match:
        return []
    requests: list[str] = []
    for line in match.group(1).splitlines():
        cleaned = re.sub(r"^\s*\d+\.\s*", "", line).strip()
        if not cleaned or cleaned.startswith("- [Attachment"):
            continue
        cleaned = _strip_skill_prefix(cleaned)
        if not _is_trivial_prompt(cleaned):
            requests.append(cleaned)
    return requests


def clean_title(raw: str, fallback: str = "Untitled conversation") -> str:
    """Normalize whitespace and strip wrapper/metadata tags so titles stay scannable."""
    text = _strip_skill_prefix(re.sub(r"\s+", " ", clean_user_prompt(raw)).strip())
    if not text:
        return fallback
    first_sentence = re.split(r"(?<=[.!?])\s+|\n", text, maxsplit=1)[0].strip()
    candidate = first_sentence if len(first_sentence) >= 18 else text
    return candidate if len(candidate) <= 84 else candidate[:81].rstrip() + "..."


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


def _parse_workspace_uris(raw_uris: Any) -> list[str]:
    """Decode Antigravity workspace_uris JSON strings into clean local directory paths."""
    if not raw_uris:
        return []
    items = raw_uris
    if isinstance(raw_uris, str):
        try:
            items = json.loads(raw_uris)
        except json.JSONDecodeError:
            items = [raw_uris]
    if not isinstance(items, list):
        return []
    paths: list[str] = []
    for uri in items:
        raw = str(uri or "").strip()
        if not raw:
            continue
        if raw.startswith("file://"):
            raw = unquote(raw[7:])
        paths.append(raw.rstrip("/").lower())
    return paths


def load_antigravity_summaries(
    summary_dbs: tuple[Path, ...] = DEFAULT_AGY_SUMMARIES_DBS,
) -> dict[str, dict[str, Any]]:
    """Load title, preview, workspace_uris, and parent/sub-agent links from Antigravity DBs."""
    merged: dict[str, dict[str, Any]] = {}
    desired_cols = (
        "conversation_id",
        "title",
        "preview",
        "workspace_uris",
        "parent_conversation_id",
        "spawner_conversation_id",
        "agent_name",
        "nesting_depth",
        "non_top_level",
        "step_count",
    )
    for db_path in summary_dbs:
        if not db_path.exists():
            continue
        try:
            with sqlite3.connect(f"file:{db_path}?mode=ro", uri=True) as conn:
                conn.row_factory = sqlite3.Row
                cols = {
                    str(r[1])
                    for r in conn.execute("PRAGMA table_info(conversation_summaries)").fetchall()
                }
                if "conversation_id" not in cols:
                    continue
                select_cols = [c for c in desired_cols if c in cols]
                rows = conn.execute(
                    f"SELECT {', '.join(select_cols)} FROM conversation_summaries"
                ).fetchall()
        except sqlite3.Error:
            continue

        for row in rows:
            data = dict(row)
            cid = str(data.get("conversation_id") or "").strip()
            if not cid:
                continue
            existing = merged.setdefault(
                cid,
                {
                    "title": "",
                    "preview": "",
                    "workspace_uris": [],
                    "parent_conversation_id": "",
                    "spawner_conversation_id": "",
                    "agent_name": "",
                    "nesting_depth": 0,
                    "non_top_level": 0,
                    "step_count": 0,
                },
            )
            for key in ("title", "preview", "parent_conversation_id", "spawner_conversation_id", "agent_name"):
                val = str(data.get(key) or "").strip()
                if val and not existing[key]:
                    existing[key] = val
            uris = _parse_workspace_uris(data.get("workspace_uris"))
            if uris and not existing["workspace_uris"]:
                existing["workspace_uris"] = uris
            existing["nesting_depth"] = max(existing["nesting_depth"], int(data.get("nesting_depth") or 0))
            existing["non_top_level"] = max(existing["non_top_level"], int(data.get("non_top_level") or 0))
            existing["step_count"] = max(existing["step_count"], int(data.get("step_count") or 0))
    return merged


def detect_project_slug(
    text: str,
    known_slugs: list[str] | None = None,
    workspace_uris: list[str] | None = None,
    projects_ctx: dict[str, dict[str, Any]] | None = None,
) -> str:
    """Match workspace_uris first, breaking multi-workspace ties via content density."""
    haystack = (text or "").lower()
    ctx = projects_ctx or {}

    workspace_pairs: list[tuple[str, str]] = []
    for slug, info in ctx.items():
        raw_path = str(info.get("path") or "").strip().rstrip("/").lower()
        if raw_path:
            workspace_pairs.append((raw_path, slug))
    workspace_pairs.extend(
        [
            ("projects/cinematrix/shortfilm", "cinematrix-shortfilm"),
            ("projects/agent-skills", "agent-skills"),
            ("projects/charnithi", "charnithi"),
        ]
    )
    workspace_pairs.sort(key=lambda item: -len(item[0]))

    ws_candidates: list[str] = []
    for uri_path in workspace_uris or []:
        norm = str(uri_path or "").strip().rstrip("/").lower()
        if not norm:
            continue
        for marker, slug in workspace_pairs:
            if norm == marker or norm.startswith(marker + "/") or norm.endswith(marker):
                if slug not in ws_candidates:
                    ws_candidates.append(slug)
                break

    if len(ws_candidates) == 1:
        return ws_candidates[0]

    if len(ws_candidates) > 1:
        best_slug = ws_candidates[0]
        best_score = -1
        for slug in ws_candidates:
            info = ctx.get(slug) or {}
            tokens = {slug.lower(), slug.lower().replace("-", " ")}
            p_path = str(info.get("path") or "").strip().rstrip("/").lower()
            if p_path:
                tokens.add(Path(p_path).name)
            score = sum(haystack.count(tok) for tok in tokens if len(tok) >= 3)
            if slug == "cinematrix-shortfilm" and any(k in haystack for k in ("trichymatrix", "team-lab", "rotaract", "shortfilm")):
                score += 6
            if score > best_score:
                best_score = score
                best_slug = slug
        return best_slug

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


def resolve_human_title_and_preview(
    conv_id: str,
    meta: dict[str, Any],
    user_prompts: list[str],
    compacted_requests: list[str],
    ai_answers: list[str],
    tags: list[str],
    project_slug: str,
    projects_ctx: dict[str, dict[str, Any]] | None,
    started_at: str,
) -> tuple[str, str]:
    """Resolve a human-scannable title and 1-line preview using a 4-step cascade."""
    meta_title = clean_title(str(meta.get("title") or ""), fallback="")
    if meta_title and GENERIC_FALLBACK_RE.match(meta_title):
        meta_title = ""

    meta_preview = _clean_preview_snippet(str(meta.get("preview") or ""))
    substantive_prompts = [p for p in user_prompts if not _is_trivial_prompt(p)]
    if not substantive_prompts and compacted_requests:
        substantive_prompts = [p for p in compacted_requests if not _is_trivial_prompt(p)]

    title = meta_title
    if not title and meta_preview and not _is_trivial_prompt(meta_preview):
        title = clean_title(meta_preview, fallback="")
    if not title and substantive_prompts:
        title = clean_title(substantive_prompts[-1] if len(substantive_prompts) == 1 else substantive_prompts[0], fallback="")
    if not title and ai_answers:
        for ans in ai_answers:
            snippet = _clean_preview_snippet(ans, max_len=84)
            if snippet and not _is_trivial_prompt(snippet):
                title = clean_title(snippet, fallback="")
                if title:
                    break

    if not title:
        proj_name = str((projects_ctx or {}).get(project_slug, {}).get("name") or project_slug.replace("-", " ").title())
        topic_label = " · ".join(t.replace("-", " ").title() for t in tags[:2])
        if topic_label:
            title = f"{proj_name} — {topic_label}"
        else:
            short_date = to_ist_display(started_at).split("·")[0].strip()
            title = f"{proj_name} ({short_date})" if short_date else f"Conversation #{conv_id[:6]}"

    preview = ""
    if meta_preview and meta_preview.lower() != title.lower() and not _is_trivial_prompt(meta_preview):
        preview = meta_preview
    if not preview:
        for cand in [*substantive_prompts, *ai_answers]:
            snippet = _clean_preview_snippet(cand, max_len=125)
            if snippet and snippet.lower()[:35] != title.lower()[:35] and not _is_trivial_prompt(snippet):
                preview = snippet
                break
    return title, preview


def init_db(db_path: Path = DEFAULT_DB_PATH) -> Path:
    """Create the local SQLite database, run additive column migrations, and build indexes."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(str(db_path)) as conn:
        conn.executescript(ARCHIVE_SCHEMA)
        existing_cols = {
            str(r[1])
            for r in conn.execute("PRAGMA table_info(conversations)").fetchall()
        }
        migrations = {
            "parent_id": "TEXT NOT NULL DEFAULT ''",
            "is_subagent": "INTEGER NOT NULL DEFAULT 0",
            "agent_name": "TEXT NOT NULL DEFAULT ''",
            "preview": "TEXT NOT NULL DEFAULT ''",
            "child_count": "INTEGER NOT NULL DEFAULT 0",
            "children_json": "TEXT NOT NULL DEFAULT '[]'",
        }
        for col, ddl in migrations.items():
            if col not in existing_cols:
                conn.execute(f"ALTER TABLE conversations ADD COLUMN {col} {ddl}")
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_conversations_parent ON conversations(parent_id, is_subagent)"
        )
        conn.commit()
    return db_path


def parse_antigravity_transcript(
    transcript_path: Path,
    known_slugs: list[str] | None = None,
    summaries: dict[str, dict[str, Any]] | None = None,
    projects_ctx: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any] | None:
    """Parse an Antigravity transcript.jsonl file into our normalized conversation shape."""
    if not transcript_path.exists():
        return None
    conv_id = transcript_path.parents[2].name if len(transcript_path.parents) >= 3 else transcript_path.stem
    meta = (summaries or {}).get(conv_id) or {}
    parent_uuid = str(meta.get("parent_conversation_id") or meta.get("spawner_conversation_id") or "").strip()
    is_subagent = bool(parent_uuid or int(meta.get("non_top_level") or 0))
    agent_name = str(meta.get("agent_name") or "").strip()

    turns: list[dict[str, Any]] = []
    timestamps: list[str] = []
    full_text_parts: list[str] = []
    user_prompts: list[str] = []
    compacted_requests: list[str] = []
    ai_answers: list[str] = []
    current_user = ""
    current_tools: list[str] = []
    current_skills: list[str] = []
    current_agent = agent_name or "default"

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
        raw_content = str(event.get("content") or event.get("text") or "").strip()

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

        if role in ("system", "system_message") and "<CONTEXT_SUMMARY>" in raw_content:
            compacted_requests.extend(_extract_compacted_requests(raw_content))
            continue

        if role in ("user", "human", "user_input") and raw_content:
            if "<CONTEXT_SUMMARY>" in raw_content:
                compacted_requests.extend(_extract_compacted_requests(raw_content))
            cleaned_user = clean_user_prompt(re.sub(r"<CONTEXT_SUMMARY>.*?</CONTEXT_SUMMARY>", "", raw_content, flags=re.DOTALL | re.IGNORECASE))
            if not cleaned_user:
                continue
            user_prompts.append(cleaned_user)
            current_user = cleaned_user
            full_text_parts.append(cleaned_user)
        elif role in ("assistant", "model", "ai", "planner_response") and raw_content:
            turns.append(
                {
                    "timestamp": ts,
                    "user_prompt": current_user,
                    "ai_answer": raw_content,
                    "context": {
                        "agent": current_agent,
                        "tools": sorted(set(current_tools)),
                        "skills": sorted(set(current_skills)),
                    },
                    "trace": event.get("trace") or "",
                }
            )
            ai_answers.append(raw_content)
            full_text_parts.append(raw_content)
            current_tools = []
            current_skills = []

    if not is_subagent and not user_prompts and not compacted_requests and not ai_answers:
        return None
    if not turns and not user_prompts and not compacted_requests:
        return None

    started_at = timestamps[0] if timestamps else datetime.now(IST).isoformat()
    ended_at = timestamps[-1] if timestamps else started_at
    combined = "\n".join(filter(None, [str(meta.get("title") or ""), str(meta.get("preview") or ""), *full_text_parts, *compacted_requests]))
    slug = detect_project_slug(
        combined,
        known_slugs=known_slugs,
        workspace_uris=meta.get("workspace_uris"),
        projects_ctx=projects_ctx,
    )
    tags = extract_topics(combined, slug)
    title, preview = resolve_human_title_and_preview(
        conv_id=conv_id,
        meta=meta,
        user_prompts=user_prompts,
        compacted_requests=compacted_requests,
        ai_answers=ai_answers,
        tags=tags,
        project_slug=slug,
        projects_ctx=projects_ctx,
        started_at=started_at,
    )
    return {
        "id": f"agy_{conv_id}",
        "source": "antigravity",
        "title": title,
        "preview": preview,
        "project_slug": slug,
        "started_at": started_at,
        "ended_at": ended_at,
        "month_bucket": month_bucket_from_iso(started_at),
        "share_tier": "private",
        "tags": tags,
        "source_path": str(transcript_path),
        "parent_id": f"agy_{parent_uuid}" if parent_uuid else "",
        "is_subagent": is_subagent,
        "agent_name": agent_name or current_agent,
        "children": [],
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


def _build_child_rollup_text(children: list[dict[str, Any]]) -> str:
    """Flatten rolled-up sub-agent titles and answers so FTS5 still finds parent conversations."""
    parts: list[str] = []
    for child in children:
        parts.append(str(child.get("agent_name") or ""))
        parts.append(str(child.get("title") or ""))
        parts.append(str(child.get("preview") or ""))
        for t in child.get("turns") or []:
            parts.append(str(t.get("ai_answer") or ""))
    return "\n".join(p for p in parts if p)


def upsert_conversation(db_path: Path, conv: dict[str, Any]) -> None:
    """Insert or update a normalized conversation and refresh its top-level FTS5 search entry."""
    init_db(db_path)
    turns = conv.get("turns") or []
    children = conv.get("children") or []
    is_subagent = 1 if conv.get("is_subagent") else 0
    body_parts = [f"{t.get('user_prompt', '')}\n{t.get('ai_answer', '')}" for t in turns]
    if children:
        body_parts.append(_build_child_rollup_text(children))
    body = "\n".join(body_parts)
    tags_json = json.dumps(conv.get("tags") or [])
    children_json = json.dumps(children)
    now = datetime.now(IST).isoformat()
    with sqlite3.connect(str(db_path)) as conn:
        conn.execute(
            """
            INSERT INTO conversations (
                id, source, title, project_slug, started_at, ended_at,
                month_bucket, share_tier, status, tags, turn_count,
                source_path, archive_path, digest_path, turns_json,
                parent_id, is_subagent, agent_name, preview, child_count, children_json,
                updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                title = excluded.title,
                project_slug = excluded.project_slug,
                ended_at = excluded.ended_at,
                month_bucket = excluded.month_bucket,
                tags = excluded.tags,
                turn_count = excluded.turn_count,
                turns_json = excluded.turns_json,
                parent_id = excluded.parent_id,
                is_subagent = excluded.is_subagent,
                agent_name = excluded.agent_name,
                preview = excluded.preview,
                child_count = excluded.child_count,
                children_json = excluded.children_json,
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
                str(conv.get("parent_id") or ""),
                is_subagent,
                str(conv.get("agent_name") or ""),
                str(conv.get("preview") or ""),
                len(children),
                children_json,
                now,
            ),
        )
        conn.execute("DELETE FROM conversations_fts WHERE id = ?", (conv["id"],))
        if not is_subagent:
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
        WHERE id != ? AND COALESCE(is_subagent, 0) = 0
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
        subagents = json.loads(conv.pop("children_json", "[]") or "[]")
        all_turns = json.loads(conv.get("turns_json") or "[]")
        conv.pop("turns_json", None)

        ai_audit, outcomes = summarize_thread_audit_and_outcomes(all_turns)
        ai_audit["spawned_subagents"] = len(subagents)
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
        "subagents": subagents,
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
    include_subagents: bool = False,
) -> dict[str, Any]:
    """Query top-level conversations with FTS5 search, project/topic filtering, and pagination."""
    init_db(db_path)
    where_clauses: list[str] = []
    params: list[Any] = []
    from_sql = "FROM conversations c"

    if not include_subagents:
        where_clauses.append("COALESCE(c.is_subagent, 0) = 0")

    cleaned_q = (q or "").strip()
    fts_expr = _safe_fts_query(cleaned_q)
    use_fts = bool(fts_expr)

    if use_fts:
        from_sql = "FROM conversations_fts f JOIN conversations c ON c.id = f.id"
        where_clauses.append("conversations_fts MATCH ?")
        params.append(fts_expr)
    elif cleaned_q:
        where_clauses.append("(c.title LIKE ? OR c.preview LIKE ? OR c.project_slug LIKE ? OR c.tags LIKE ?)")
        like = f"%{cleaned_q}%"
        params.extend([like, like, like, like])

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
                SELECT c.id, c.source, c.title, c.preview, c.project_slug, c.started_at,
                       c.month_bucket, c.share_tier, c.status, c.tags, c.turn_count,
                       c.child_count, c.agent_name, c.digest_path
                {from_sql}{where_sql}
                ORDER BY c.started_at DESC
                LIMIT ? OFFSET ?
                """,
                [*params, safe_limit, safe_offset],
            ).fetchall()
        except sqlite3.OperationalError:
            like = f"%{cleaned_q}%"
            top_filter = "" if include_subagents else "COALESCE(is_subagent, 0) = 0 AND "
            fallback_where = f" WHERE {top_filter}(title LIKE ? OR preview LIKE ? OR project_slug LIKE ? OR tags LIKE ?)"
            total = conn.execute(f"SELECT COUNT(*) FROM conversations{fallback_where}", [like, like, like, like]).fetchone()[0]
            rows = conn.execute(
                f"""
                SELECT id, source, title, preview, project_slug, started_at,
                       month_bucket, share_tier, status, tags, turn_count,
                       child_count, agent_name, digest_path
                FROM conversations{fallback_where}
                ORDER BY started_at DESC
                LIMIT ? OFFSET ?
                """,
                [like, like, like, like, safe_limit, safe_offset],
            ).fetchall()

        tag_rows = conn.execute(
            "SELECT tags FROM conversations WHERE COALESCE(is_subagent, 0) = 0"
        ).fetchall()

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
            "preview": str(r["preview"] or ""),
            "child_count": int(r["child_count"] or 0),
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


def _compact_child_snapshot(child: dict[str, Any]) -> dict[str, Any]:
    """Create a lightweight sub-agent summary + collapsible trace payload for its parent."""
    turns = child.get("turns") or []
    tools = sorted({tool for t in turns for tool in (t.get("context") or {}).get("tools") or []})
    return {
        "id": child["id"],
        "short_id": "#" + str(child["id"]).replace("agy_", "")[:6],
        "agent_name": child.get("agent_name") or "subagent",
        "title": child["title"],
        "preview": child.get("preview") or "",
        "started_at": child["started_at"],
        "display_time": to_ist_display(child["started_at"]),
        "turn_count": len(turns),
        "tags": child.get("tags") or [],
        "tools": tools,
        "turns": [
            {
                "timestamp": t.get("timestamp", ""),
                "user_prompt": clean_user_prompt(str(t.get("user_prompt") or "")),
                "ai_answer": str(t.get("ai_answer") or ""),
                "context": t.get("context") or {},
            }
            for t in turns[:20]
        ],
    }


def scan_antigravity_dir(
    brain_dir: Path = DEFAULT_AGY_BRAIN_DIR,
    db_path: Path = DEFAULT_DB_PATH,
    limit: int = 1000,
) -> int:
    """Scan Antigravity brain transcripts, group sub-agents under parents, and refresh FTS5."""
    if not brain_dir.exists():
        return 0
    init_db(db_path)
    projects_ctx = load_projects_context()
    known_slugs = list(projects_ctx.keys())
    summaries = load_antigravity_summaries()

    transcripts = sorted(
        brain_dir.glob("*/.system_generated/logs/transcript.jsonl"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )[:limit]

    parsed_by_id: dict[str, dict[str, Any]] = {}
    children_by_parent: dict[str, list[dict[str, Any]]] = {}

    for transcript in transcripts:
        conv = parse_antigravity_transcript(
            transcript,
            known_slugs=known_slugs,
            summaries=summaries,
            projects_ctx=projects_ctx,
        )
        if not conv:
            continue
        parsed_by_id[conv["id"]] = conv
        if conv.get("parent_id"):
            children_by_parent.setdefault(conv["parent_id"], []).append(conv)

    indexed = 0
    for cid, conv in parsed_by_id.items():
        if not conv.get("is_subagent"):
            kids = sorted(
                children_by_parent.get(cid, []),
                key=lambda item: item.get("started_at", ""),
            )
            conv["children"] = [_compact_child_snapshot(k) for k in kids]
            if kids and conv.get("project_slug") == "general":
                kid_slugs = [k["project_slug"] for k in kids if k.get("project_slug") != "general"]
                if kid_slugs:
                    conv["project_slug"] = kid_slugs[0]
            upsert_conversation(db_path, conv)
            indexed += 1
        elif conv.get("parent_id") in parsed_by_id:
            upsert_conversation(db_path, conv)

    with sqlite3.connect(str(db_path)) as conn:
        conn.execute(
            "DELETE FROM conversations_fts WHERE id IN (SELECT id FROM conversations WHERE COALESCE(is_subagent, 0) = 1)"
        )
        if parsed_by_id:
            for cid, conv in parsed_by_id.items():
                if not conv.get("is_subagent"):
                    continue
                if conv.get("parent_id") not in parsed_by_id:
                    conn.execute(
                        "UPDATE conversations SET is_subagent = 1, parent_id = ? WHERE id = ?",
                        (conv.get("parent_id", ""), cid),
                    )
        # Clean up empty pre-upgrade Antigravity boot shells that have zero turns & weren't archived.
        conn.execute(
            """
            DELETE FROM conversations_fts
            WHERE id IN (
                SELECT id FROM conversations
                WHERE source = 'antigravity' AND COALESCE(is_subagent, 0) = 0
                  AND status = 'active' AND turn_count = 0 AND child_count = 0
            )
            """
        )
        conn.execute(
            """
            DELETE FROM conversations
            WHERE source = 'antigravity' AND COALESCE(is_subagent, 0) = 0
              AND status = 'active' AND turn_count = 0 AND child_count = 0
            """
        )
        conn.commit()
    return indexed


def main() -> int:
    """CLI entrypoint for scanning, searching, listing, archiving, and restoring chats."""
    parser = argparse.ArgumentParser(description="TMP AI Conversation Reader & Archiver")
    parser.add_argument("--db", default=str(DEFAULT_DB_PATH), help="Path to conversations.db")
    parser.add_argument("--archive-dir", default=str(DEFAULT_ARCHIVE_DIR), help="Archive root folder")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_scan = sub.add_parser("scan", help="Scan Antigravity brain transcripts")
    p_scan.add_argument("--brain-dir", default=str(DEFAULT_AGY_BRAIN_DIR))
    p_scan.add_argument("--limit", type=int, default=1000)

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
