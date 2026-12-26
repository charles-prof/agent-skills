#!/usr/bin/env python3
"""
Progressive Spaces-Homes AI Search (`ai_search.py`).

Provides lightweight natural-language -> structured FTS5/filter translation
across Conversations, Projects, and Storage while obeying strict restraint:
  1. Deterministic SQLite FTS5 & manual filters remain the non-negotiable base.
  2. Conversational intent triggers budgeted Local AI or Cloud BYOK (Groq) only
     within user-configured token & latency limits.
  3. Any offline state, timeout, or budget limit falls back silently to
     zero-model Spice Rack rules (<10ms) with transparent "why it matched" chips.
"""

from __future__ import annotations

import json
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

IST_OFFSET = timezone(timedelta(hours=5, minutes=30))
TIP_SCRIPTS_DIR = Path.home() / ".gemini" / "config" / "skills" / "trustable-intelligent-partner" / "scripts"
PARTNER_DIR = Path.home() / ".agents" / "partner"
USAGE_LEDGER_PATH = PARTNER_DIR / "ai_search_usage.json"

STOPWORDS = {
    "a", "an", "and", "are", "about", "all", "any", "at", "before", "after",
    "between", "by", "can", "did", "do", "does", "every", "find", "for",
    "from", "get", "give", "have", "how", "i", "in", "into", "is", "it",
    "last", "list", "me", "my", "of", "on", "or", "our", "past", "please",
    "related", "search", "show", "tell", "that", "the", "them", "these",
    "this", "those", "to", "us", "we", "what", "when", "where", "which",
    "who", "why", "with", "within", "conversations", "conversation", "chats",
    "chat", "threads", "thread", "projects", "project", "files", "file",
}

CONVERSATIONAL_HINTS = re.compile(
    r"\b(what|which|where|when|why|who|how|find|show|before|after|between|about|"
    r"biggest|largest|huge|heavy|duplicate|copies|overdue|colliding|overlap|slip|"
    r"related|inactive)\b",
    re.IGNORECASE,
)


def _load_device_ai_module():
    """Import shared device_ai module from repo-relative or installed TIP scripts."""
    repo_relative = Path(__file__).resolve().parents[2] / "trustable-intelligent-partner" / "scripts"
    for candidate_dir in (repo_relative, TIP_SCRIPTS_DIR):
        if (candidate_dir / "device_ai.py").exists():
            if str(candidate_dir) not in sys.path:
                sys.path.insert(0, str(candidate_dir))
            import device_ai  # type: ignore

            return device_ai
    return None


def _ist_today_str() -> str:
    """Return today's date in IST (YYYY-MM-DD) for daily budget rollovers."""
    return datetime.now(IST_OFFSET).strftime("%Y-%m-%d")


def read_daily_usage() -> dict[str, Any]:
    """Read today's token usage counter from ~/.agents/partner/ai_search_usage.json."""
    today = _ist_today_str()
    default = {"date_ist": today, "tokens_used": 0, "queries_count": 0}
    if not USAGE_LEDGER_PATH.exists():
        return default
    try:
        data = json.loads(USAGE_LEDGER_PATH.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or data.get("date_ist") != today:
            return default
        return {
            "date_ist": today,
            "tokens_used": max(0, int(data.get("tokens_used", 0))),
            "queries_count": max(0, int(data.get("queries_count", 0))),
        }
    except Exception:
        return default


def record_daily_usage(tokens_used: int) -> dict[str, Any]:
    """Increment today's token and AI query counters safely on disk."""
    usage = read_daily_usage()
    usage["tokens_used"] += max(0, int(tokens_used))
    usage["queries_count"] += 1
    USAGE_LEDGER_PATH.parent.mkdir(parents=True, exist_ok=True)
    USAGE_LEDGER_PATH.write_text(json.dumps(usage, indent=2) + "\n", encoding="utf-8")
    return usage


def get_ai_search_status() -> dict[str, Any]:
    """Return normalized Progressive AI Search settings, safe BYOK hints, and daily usage."""
    mod = _load_device_ai_module()
    profile = mod.load_or_detect_device_ai(force_rescan=False) if mod else {}
    prefs = profile.get("preferences") or {}
    cfg = dict(prefs.get("ai_search") or {})
    byok_summary = profile.get("cloud_byok_summary") or (mod.load_byok_summary() if mod else {})
    has_groq = bool(mod and mod.get_byok_key(cfg.get("cloud_provider", "groq")))
    runtimes = profile.get("runtimes") or {}
    return {
        "enabled": bool(cfg.get("enabled", True)),
        "provider": str(cfg.get("provider", "auto")),
        "token_budget": int(cfg.get("token_budget", 450)),
        "daily_token_budget": int(prefs.get("daily_token_budget", 15000)),
        "max_latency_ms": int(cfg.get("max_latency_ms", prefs.get("max_latency_ms", 2500))),
        "allow_cloud_byok": bool(prefs.get("allow_cloud_byok", False)),
        "allow_tiny_local": bool(prefs.get("allow_tiny_local", False)),
        "cloud_provider": str(cfg.get("cloud_provider", "groq")),
        "cloud_model": str(cfg.get("cloud_model", "qwen/qwen3.8-27b")),
        "cloud_ready": has_groq,
        "local_models": list(runtimes.get("ollama_models") or []),
        "byok_summary": byok_summary,
        "daily_usage": read_daily_usage(),
    }


def _extract_keywords(query: str) -> str:
    """Strip conversational filler words to keep FTS5 and card filters crisp."""
    tokens = re.findall(r"[a-zA-Z0-9][a-zA-Z0-9._-]*", query.lower())
    kept = [tok for tok in tokens if tok not in STOPWORDS and len(tok) > 1]
    seen: list[str] = []
    for tok in kept:
        if tok not in seen:
            seen.append(tok)
    return " ".join(seen[:6])


def _match_project_slug(query_lower: str, known_projects: list[dict[str, str]]) -> str:
    """Identify an exact project slug mentioned by name, slug, or significant word."""
    for proj in known_projects:
        slug = str(proj.get("slug", "")).strip()
        name = str(proj.get("name", "")).strip().lower()
        if not slug:
            continue
        if slug.lower() in query_lower or (name and name in query_lower):
            return slug
    aliases = {
        "cinematrix": "cinematrix-shortfilm",
        "rotary": "cinematrix-shortfilm",
        "rotaract": "cinematrix-shortfilm",
        "shortfilm": "cinematrix-shortfilm",
        "team-lab": "cinematrix-shortfilm",
        "charnithi": "charnithi",
        "agent-skills": "agent-skills",
        "crayola": "crayoladesignstudio",
        "chitramaya": "chitramaya",
        "kalalayaa": "kalalayaa",
        "shanvi": "shanvi",
        "temple": "pmktemplearchitect",
        "lrel": "lrel",
    }
    known_slugs = {str(p.get("slug", "")) for p in known_projects}
    for alias, target in aliases.items():
        if alias in query_lower and target in known_slugs:
            return target
    return ""


def parse_deterministic_filters(
    scope: str,
    query: str,
    known_projects: list[dict[str, str]],
    known_topics: list[str],
) -> dict[str, Any]:
    """Run local zero-model Spice Rack rules (<5ms) to derive structured filters."""
    q = str(query or "").strip()
    q_low = q.lower()
    matched_project = _match_project_slug(q_low, known_projects)
    keywords = _extract_keywords(q)

    if scope == "conversations":
        topic = ""
        for t in known_topics:
            if re.search(rf"\b{re.escape(t.lower())}\b", q_low):
                topic = t
                break
        status = "archived" if "archived" in q_low else ("active" if re.search(r"\bactive\b", q_low) else "")
        return {
            "project": matched_project,
            "topic": topic,
            "status": status,
            "keywords": keywords or q,
        }

    if scope == "projects":
        status = "all"
        if "on hold" in q_low or "parked" in q_low:
            status = "on_hold"
        elif re.search(r"\b(done|completed|finished)\b", q_low):
            status = "done"
        elif re.search(r"\bactive\b", q_low):
            status = "active"
        risk_focus = "all"
        if re.search(r"\b(overdue|late|slip|risk|due)\b", q_low):
            risk_focus = "overdue"
        elif re.search(r"\b(overlap|competing|collision|conflict)\b", q_low):
            risk_focus = "overlap"
        return {
            "status": status,
            "risk_focus": risk_focus,
            "keywords": "" if (risk_focus != "all" or status != "all") and not matched_project else (matched_project or keywords),
        }

    # scope == "storage"
    tab = ""
    if re.search(r"\b(duplicate|duplicates|copies|copy|same)\b", q_low):
        tab = "duplicates"
    elif re.search(r"\b(huge|large|big|biggest|heavy|gigabyte|gb|mb)\b", q_low):
        tab = "huge"
    elif re.search(r"\b(folder|folders|tree|directory|wiztree)\b", q_low):
        tab = "tree"
    elif re.search(r"\b(dist|build|node_modules|vendor|artifact|artifacts|sweep)\b", q_low):
        tab = "artifacts"

    media_type = "all"
    if re.search(r"\b(video|videos|mp4|mkv|mov|clip|clips|footage)\b", q_low):
        media_type = "video"
    elif re.search(r"\b(image|images|photo|photos|jpg|jpeg|png|webp|raw)\b", q_low):
        media_type = "image"
    elif re.search(r"\b(zip|tar|archive|pdf|iso|other)\b", q_low):
        media_type = "other"

    min_bytes = 0
    mb_match = re.search(r"(\d+)\s*mb", q_low)
    if mb_match:
        val_mb = int(mb_match.group(1))
        if val_mb >= 100:
            min_bytes = 104857600
        elif val_mb >= 50:
            min_bytes = 52428800
        elif val_mb >= 10:
            min_bytes = 10485760

    artifact_filter = "all"
    if "inactive" in q_low:
        artifact_filter = "inactive"
    elif re.search(r"\bactive\b", q_low):
        artifact_filter = "active"

    return {
        "tab": tab or "duplicates",
        "media_type": media_type,
        "min_bytes": min_bytes,
        "artifact_filter": artifact_filter,
        "keywords": keywords,
    }


def looks_conversational(query: str) -> bool:
    """Detect whether natural-language intent warrants AI translation beyond FTS5."""
    clean = str(query or "").strip()
    if not clean:
        return False
    words = [w for w in re.split(r"\s+", clean) if w]
    if len(words) >= 3:
        return True
    if "?" in clean:
        return True
    return len(words) >= 2 and bool(CONVERSATIONAL_HINTS.search(clean))


def _build_translation_prompt(
    scope: str,
    query: str,
    known_projects: list[dict[str, str]],
    known_topics: list[str],
) -> tuple[str, str]:
    """Build compact system + user prompts instructing strict JSON filter output."""
    proj_lines = ", ".join(f"{p['slug']} ({p['name']})" for p in known_projects[:18]) or "none"
    topic_lines = ", ".join(known_topics[:20]) or "deploy, staging, database, ui, memory, audit"
    if scope == "conversations":
        schema_desc = (
            '{"keywords":"concise search words","project":"exact slug or empty",'
            '"topic":"exact topic or empty","status":"active|archived|empty","reason":"short 4-8 word reason"}'
        )
    elif scope == "projects":
        schema_desc = (
            '{"keywords":"concise project or reward words","status":"all|active|on_hold|done",'
            '"risk_focus":"all|overdue|overlap","reason":"short 4-8 word reason"}'
        )
    else:
        schema_desc = (
            '{"keywords":"folder or filename words","tab":"duplicates|huge|tree|artifacts",'
            '"media_type":"all|image|video|other","min_bytes":0,"artifact_filter":"all|inactive|active","reason":"short 4-8 word reason"}'
        )

    sys_msg = (
        "Translate search queries into compact structured JSON filters. Reply ONLY with valid JSON. "
        f"Scope: {scope}. Known projects: {proj_lines}. Known topics: {topic_lines}. "
        f"Allowed min_bytes integers: 0, 10485760, 52428800, 104857600. Output schema: {schema_desc}"
    )
    return sys_msg, f"User query: {query}"


def _extract_json_object(raw_text: str) -> dict[str, Any] | None:
    """Parse JSON safely even if a model wraps output in prose or fences."""
    text = str(raw_text or "").strip()
    if not text:
        return None
    try:
        parsed = json.loads(text)
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        match = re.search(r"\{[\s\S]*\}", text)
        if not match:
            return None
        try:
            parsed = json.loads(match.group(0))
            return parsed if isinstance(parsed, dict) else None
        except json.JSONDecodeError:
            return None


def _call_groq_translator(
    sys_msg: str,
    user_msg: str,
    api_key: str,
    model: str,
    max_tokens: int,
    timeout_s: float,
) -> tuple[dict[str, Any] | None, int, str]:
    """Send a bounded structured JSON request to Groq OpenAI-compatible chat endpoint."""
    chosen_model = model if model and model != "llama-3.1-8b-instant" else "qwen/qwen3.8-27b"
    payload = {
        "model": chosen_model,
        "temperature": 0,
        "max_tokens": max(80, min(320, int(max_tokens))),
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": sys_msg},
            {"role": "user", "content": user_msg},
        ],
    }
    req = urllib.request.Request(
        "https://api.groq.com/openai/v1/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "User-Agent": "TrustableManagingPartner/1.4",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=max(0.8, timeout_s)) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        content = (((body.get("choices") or [{}])[0]).get("message") or {}).get("content", "")
        usage = body.get("usage") or {}
        tokens = int(usage.get("total_tokens") or 0)
        parsed = _extract_json_object(content)
        if not parsed:
            return None, tokens, "AI returned non-JSON output"
        return parsed, tokens, ""
    except urllib.error.HTTPError as exc:
        return None, 0, f"Cloud HTTP {exc.code}"
    except Exception as exc:
        return None, 0, f"Cloud unavailable ({exc.__class__.__name__})"


def _call_local_ollama(
    sys_msg: str,
    user_msg: str,
    model: str,
    timeout_s: float,
) -> tuple[dict[str, Any] | None, int, str]:
    """Query localhost Ollama only when installed & selected by user settings."""
    payload = {
        "model": model,
        "prompt": f"{sys_msg}\n\n{user_msg}",
        "format": "json",
        "stream": False,
        "options": {"temperature": 0, "num_predict": 180},
    }
    req = urllib.request.Request(
        "http://127.0.0.1:11434/api/generate",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=max(1.0, timeout_s)) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        parsed = _extract_json_object(body.get("response", ""))
        tokens = int(body.get("prompt_eval_count") or 0) + int(body.get("eval_count") or 0)
        return (parsed, tokens, "") if parsed else (None, tokens, "Local model returned invalid JSON")
    except Exception as exc:
        return None, 0, f"Local model unavailable ({exc.__class__.__name__})"


def _normalize_keywords_field(raw_kw: Any) -> str:
    """Normalize string or list keywords returned by LLM output into crisp terms."""
    if isinstance(raw_kw, list):
        raw_text = " ".join(str(x) for x in raw_kw)
    else:
        raw_text = str(raw_kw or "")
    cleaned = re.sub(r"[,;]+", " ", raw_text)
    return " ".join(cleaned.split())[:120]


def _sanitize_filters(
    scope: str,
    raw: dict[str, Any],
    fallback: dict[str, Any],
    project_slugs: set[str],
    topic_set: set[str],
) -> tuple[dict[str, Any], str]:
    """Clamp LLM-translated filters against valid DB schemas and enums."""
    reason = str(raw.get("reason") or "").strip()[:100]
    kw = _normalize_keywords_field(raw.get("keywords"))

    if scope == "conversations":
        proj = str(raw.get("project") or "").strip()
        topic = str(raw.get("topic") or "").strip()
        status = str(raw.get("status") or "").strip()
        return {
            "project": proj if proj in project_slugs else fallback.get("project", ""),
            "topic": topic if topic in topic_set else fallback.get("topic", ""),
            "status": status if status in ("active", "archived") else fallback.get("status", ""),
            "keywords": kw or fallback.get("keywords", ""),
        }, reason

    if scope == "projects":
        status = str(raw.get("status") or "all").strip()
        risk = str(raw.get("risk_focus") or "all").strip()
        cleaned_kw_tokens = [
            tok
            for tok in kw.lower().split()
            if tok not in {"project", "projects", "active", "overdue", "overlap", "overlapping", "parked", "hold", "done", "completed", "risk", "risks"}
        ]
        final_kw = " ".join(cleaned_kw_tokens).strip()
        return {
            "status": status if status in ("all", "active", "on_hold", "done") else fallback.get("status", "all"),
            "risk_focus": risk if risk in ("all", "overdue", "overlap") else fallback.get("risk_focus", "all"),
            "keywords": final_kw,
        }, reason

    tab = str(raw.get("tab") or fallback.get("tab", "duplicates")).strip()
    media = str(raw.get("media_type") or fallback.get("media_type", "all")).strip()
    art = str(raw.get("artifact_filter") or fallback.get("artifact_filter", "all")).strip()
    raw_min = raw.get("min_bytes", fallback.get("min_bytes", 0))
    try:
        min_b = int(raw_min)
    except (TypeError, ValueError):
        min_b = int(fallback.get("min_bytes", 0))
    if min_b not in (0, 10485760, 52428800, 104857600):
        min_b = 0
    return {
        "tab": tab if tab in ("duplicates", "huge", "tree", "artifacts") else fallback.get("tab", "duplicates"),
        "media_type": media if media in ("all", "image", "video", "other") else fallback.get("media_type", "all"),
        "min_bytes": min_b,
        "artifact_filter": art if art in ("all", "inactive", "active") else fallback.get("artifact_filter", "all"),
        "keywords": kw,
    }, reason


def build_why_matched(
    scope: str,
    filters: dict[str, Any],
    project_names: dict[str, str],
    reason: str = "",
) -> list[dict[str, str]]:
    """Build compact Spaces-Homes 'why it matched' signal chips for the UI."""
    chips: list[dict[str, str]] = []
    if scope == "conversations":
        if filters.get("project"):
            slug = str(filters["project"])
            chips.append({"key": "project", "label": "Project", "value": project_names.get(slug, slug), "raw": slug})
        if filters.get("topic"):
            t = str(filters["topic"])
            chips.append({"key": "topic", "label": "Topic", "value": f"#{t}", "raw": t})
        if filters.get("status"):
            s = str(filters["status"])
            chips.append({"key": "status", "label": "Status", "value": s, "raw": s})
        if filters.get("keywords"):
            kw = str(filters["keywords"])
            chips.append({"key": "keywords", "label": "FTS5", "value": kw, "raw": kw})
    elif scope == "projects":
        if filters.get("status") and filters["status"] != "all":
            s = str(filters["status"])
            chips.append({"key": "status", "label": "Board", "value": s.replace("_", " "), "raw": s})
        if filters.get("risk_focus") and filters["risk_focus"] != "all":
            r = str(filters["risk_focus"])
            chips.append({"key": "risk_focus", "label": "Focus", "value": r, "raw": r})
        if filters.get("keywords"):
            kw = str(filters["keywords"])
            chips.append({"key": "keywords", "label": "Match", "value": kw, "raw": kw})
    else:
        if filters.get("tab"):
            t = str(filters["tab"])
            chips.append({"key": "tab", "label": "Tab", "value": t.title(), "raw": t})
        if filters.get("media_type") and filters["media_type"] != "all":
            m = str(filters["media_type"])
            chips.append({"key": "media_type", "label": "Media", "value": m, "raw": m})
        if filters.get("min_bytes"):
            mb = int(int(filters["min_bytes"]) / (1024 * 1024))
            chips.append({"key": "min_bytes", "label": "Size", "value": f"> {mb} MB", "raw": str(filters["min_bytes"])})
        if filters.get("artifact_filter") and filters["artifact_filter"] != "all":
            a = str(filters["artifact_filter"])
            chips.append({"key": "artifact_filter", "label": "Registry", "value": a, "raw": a})
        if filters.get("keywords"):
            kw = str(filters["keywords"])
            chips.append({"key": "keywords", "label": "Path", "value": kw, "raw": kw})

    if reason:
        chips.append({"key": "reason", "label": "Intent", "value": reason, "raw": ""})
    return chips


def translate_natural_search(
    scope: str,
    query: str,
    context: dict[str, Any] | None = None,
    force_ai: bool = False,
) -> dict[str, Any]:
    """Translate user query cleanly into structured filters with budget-safe AI + FTS5 fallback."""
    t0 = time.monotonic()
    norm_scope = scope if scope in ("conversations", "projects", "storage") else "conversations"
    ctx = context or {}
    known_projects = list(ctx.get("projects") or [])
    known_topics = list(ctx.get("topics") or [])
    project_slugs = {str(p.get("slug", "")) for p in known_projects if p.get("slug")}
    project_names = {str(p.get("slug", "")): str(p.get("name", p.get("slug", ""))) for p in known_projects}
    topic_set = set(known_topics)

    base_filters = parse_deterministic_filters(norm_scope, query, known_projects, known_topics)
    status = get_ai_search_status()
    usage = status["daily_usage"]
    daily_budget = int(status["daily_token_budget"])
    per_query_budget = int(status["token_budget"])
    remaining = max(0, daily_budget - int(usage["tokens_used"]))

    engine_used = "spice_rack_fts5"
    fallback_reason = ""
    tokens_used = 0
    reason = ""
    final_filters = base_filters

    has_intent = bool(str(query or "").strip()) and (force_ai or looks_conversational(query))
    should_use_ai = has_intent and bool(status["enabled"])

    if has_intent and not status["enabled"]:
        fallback_reason = "AI Search disabled in Settings"

    if should_use_ai:
        provider_pref = status["provider"]
        timeout_s = max(0.8, int(status["max_latency_ms"]) / 1000.0)
        sys_msg, user_msg = _build_translation_prompt(norm_scope, query, known_projects, known_topics)

        # Pick Cloud BYOK vs Local cleanly per user preference + capability
        tried_ai = False
        if provider_pref in ("auto", "cloud") and status["allow_cloud_byok"] and status["cloud_ready"]:
            if daily_budget > 0 and remaining < 60:
                fallback_reason = f"Daily token budget reached ({usage['tokens_used']}/{daily_budget})"
            else:
                tried_ai = True
                mod = _load_device_ai_module()
                api_key = mod.get_byok_key(status["cloud_provider"]) if mod else ""
                if api_key:
                    raw, tok, err = _call_groq_translator(
                        sys_msg,
                        user_msg,
                        api_key,
                        status["cloud_model"],
                        min(per_query_budget, remaining or per_query_budget),
                        timeout_s,
                    )
                    if raw:
                        final_filters, reason = _sanitize_filters(norm_scope, raw, base_filters, project_slugs, topic_set)
                        engine_used = f"cloud_{status['cloud_provider']}"
                        tokens_used = tok
                        usage = record_daily_usage(tok)
                    else:
                        fallback_reason = err

        if engine_used == "spice_rack_fts5" and provider_pref in ("auto", "local") and status["allow_tiny_local"]:
            local_models = status.get("local_models") or []
            if local_models:
                tried_ai = True
                raw, tok, err = _call_local_ollama(sys_msg, user_msg, local_models[0], timeout_s)
                if raw:
                    final_filters, reason = _sanitize_filters(norm_scope, raw, base_filters, project_slugs, topic_set)
                    engine_used = "local_ollama"
                    tokens_used = tok
                elif not fallback_reason:
                    fallback_reason = err

        if engine_used == "spice_rack_fts5" and not fallback_reason:
            if provider_pref in ("auto", "cloud") and not status["allow_cloud_byok"]:
                fallback_reason = "Cloud BYOK consent disabled in Settings"
            elif provider_pref == "cloud" and not status["cloud_ready"]:
                fallback_reason = "No Cloud BYOK key saved"
            elif provider_pref == "local" and not (status.get("local_models") or []):
                fallback_reason = "No local Ollama model available"

    latency_ms = max(1, int((time.monotonic() - t0) * 1000))
    why_matched = build_why_matched(norm_scope, final_filters, project_names, reason=reason)
    return {
        "ok": True,
        "scope": norm_scope,
        "query": query,
        "engine_used": engine_used,
        "fallback_reason": fallback_reason,
        "latency_ms": latency_ms,
        "tokens_used": tokens_used,
        "daily_tokens_used": int(usage["tokens_used"]),
        "daily_token_budget": daily_budget,
        "filters": final_filters,
        "why_matched": why_matched,
    }
