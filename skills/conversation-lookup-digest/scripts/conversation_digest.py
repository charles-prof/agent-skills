#!/usr/bin/env python3
"""
CharNithi Conversation Digest & Lookup Generator.

Extracts Antigravity conversation history (USER_EXPLICIT/USER_INPUT and final
MODEL/PLANNER_RESPONSE entries) alongside git commit stats, supports HITL
curation (3/7/15-line summaries, optional git commit stats, key decisions), and
renders gitignored lookup docs under:
  - docs/conversations/conversation.md (Master index + Project & Git Overview)
  - docs/conversations/<YYYY>/weekly/<YYYY>-W<ww>.md
  - docs/conversations/<YYYY>/monthly/<YYYY>-<MM>.md
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import subprocess
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

IST = dt.timezone(dt.timedelta(hours=5, minutes=30), name="IST")
_PWD = Path(os.environ.get("PWD", "") or Path.cwd())
REPO_ROOT = _PWD if (_PWD / "scripts" / "conversation_digest.py").exists() else Path(__file__).parent.parent
DOCS_ROOT = REPO_ROOT / "docs" / "conversations"
DEFAULT_BRAIN_ROOT = Path(
    os.environ.get("ANTIGRAVITY_BRAIN_ROOT", Path.home() / ".gemini" / "antigravity-cli" / "brain")
)

DECISION_MARKERS = (
    "[Approved]",
    "[Rejected]",
    "/plan",
    "/grill-me",
    "deploy",
    "commit",
    "schema",
    "architecture",
)
NON_CHARNITHI_PREFIXES = (
    "rotary short film",
    "local real estate",
    "stock connoisseur",
    "travel agency",
    "github repository old version",
    "reviewing documentation and process",
)
CHARNITHI_KEYWORDS = ("charnithi", "productions.charnithi", "rhythm", "spatial interactive ui")


def is_charnithi_conversation(conv_id: str, title: str) -> bool:
    """Filter out unrelated client/side-project conversations sharing the same IDE project."""
    if conv_id == os.environ.get("ANTIGRAVITY_CONVERSATION_ID", ""):
        return True
    low = title.lower()
    if any(low.startswith(prefix) for prefix in NON_CHARNITHI_PREFIXES):
        return False
    if any(kw in low for kw in CHARNITHI_KEYWORDS):
        return True
    path = DEFAULT_BRAIN_ROOT / conv_id / ".system_generated" / "logs" / "transcript.jsonl"
    if not path.exists():
        return False
    head = path.read_text(encoding="utf-8", errors="ignore")[:12000].lower()
    return "charnithi" in head


def parse_iso_to_ist(ts: str | None) -> dt.datetime | None:
    """Parse an RFC3339/ISO timestamp string and convert it to IST."""
    if not ts:
        return None
    normalized = ts.strip().replace("Z", "+00:00")
    try:
        parsed = dt.datetime.fromisoformat(normalized)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.timezone.utc)
    return parsed.astimezone(IST)


def period_keys(when: dt.datetime) -> tuple[str, str, str]:
    """Return (year, iso_week_key, month_key) for an IST datetime."""
    iso_year, iso_week, _ = when.isocalendar()
    return str(when.year), f"{iso_year}-W{iso_week:02d}", f"{when.year}-{when.month:02d}"


def period_bounds(period: str) -> tuple[dt.datetime, dt.datetime, str]:
    """Return (start_ist, end_ist_exclusive, kind) for YYYY-Www or YYYY-MM."""
    week_match = re.fullmatch(r"(\d{4})-W(\d{2})", period)
    if week_match:
        year, week = int(week_match.group(1)), int(week_match.group(2))
        start_date = dt.date.fromisocalendar(year, week, 1)
        start = dt.datetime.combine(start_date, dt.time.min, tzinfo=IST)
        return start, start + dt.timedelta(days=7), "weekly"

    month_match = re.fullmatch(r"(\d{4})-(\d{2})", period)
    if month_match:
        year, month = int(month_match.group(1)), int(month_match.group(2))
        start = dt.datetime(year, month, 1, tzinfo=IST)
        next_month = dt.datetime(year + (month // 12), (month % 12) + 1, 1, tzinfo=IST)
        return start, next_month, "monthly"

    raise ValueError(f"Unsupported period '{period}'. Expected YYYY-Www or YYYY-MM.")


def run_git(args: list[str]) -> str:
    """Execute a git command in REPO_ROOT and return stripped stdout."""
    proc = subprocess.run(
        ["git", *args],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    return proc.stdout.strip() if proc.returncode == 0 else ""


def discover_conversations() -> list[dict[str, str]]:
    """Discover project conversations via ConversationService or local brain dir."""
    ls_addr = os.environ.get("ANTIGRAVITY_LS_ADDRESS", "").strip()
    csrf = os.environ.get("ANTIGRAVITY_CSRF_TOKEN", "").strip()
    project_id = os.environ.get("ANTIGRAVITY_PROJECT_ID", "").strip()
    convs: dict[str, dict[str, str]] = {}
    api_succeeded = False

    if ls_addr and csrf:
        page_token = ""
        while True:
            payload: dict[str, Any] = {"pageSize": 100, "includeArchived": True}
            if project_id:
                payload["projectId"] = project_id
            if page_token:
                payload["pageToken"] = page_token
            req = urllib.request.Request(
                f"http://{ls_addr}/product.v1.ConversationService/ListConversations",
                data=json.dumps(payload).encode("utf-8"),
                headers={
                    "Content-Type": "application/json",
                    "Connect-Protocol-Version": "1",
                    "x-antigravity-csrf-token": csrf,
                },
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=5) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                api_succeeded = True
            except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
                break
            for item in data.get("conversations", []):
                cid = item.get("id")
                if not cid:
                    continue
                ann = item.get("annotations") or {}
                state = item.get("state") or {}
                convs[cid] = {
                    "id": cid,
                    "title": ann.get("title") or state.get("summary") or cid[:8],
                }
            page_token = data.get("nextPageToken") or ""
            if not page_token:
                break

    if not api_succeeded and DEFAULT_BRAIN_ROOT.exists():
        for entry in sorted(DEFAULT_BRAIN_ROOT.iterdir()):
            if entry.is_dir() and (entry / ".system_generated" / "logs" / "transcript.jsonl").exists():
                convs.setdefault(entry.name, {"id": entry.name, "title": entry.name[:8]})

    return [c for c in convs.values() if is_charnithi_conversation(c["id"], c["title"])]


def clean_user_text(raw: str) -> str:
    """Strip wrapper tags/metadata from USER_INPUT text for compact indexing."""
    text = raw.strip()
    match = re.search(r"<USER_REQUEST>\s*(.*?)\s*</USER_REQUEST>", text, re.DOTALL)
    if match:
        text = match.group(1).strip()
    text = re.sub(r"\s+", " ", text)
    return text


def parse_transcript(conv_id: str, title: str) -> list[dict[str, Any]]:
    """Extract clean user/model turns from a conversation's transcript.jsonl."""
    path = DEFAULT_BRAIN_ROOT / conv_id / ".system_generated" / "logs" / "transcript.jsonl"
    if not path.exists():
        return []

    events: list[dict[str, Any]] = []
    last_user: dict[str, Any] | None = None

    with path.open("r", encoding="utf-8", errors="ignore") as handle:
        for line in handle:
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            src = row.get("source")
            typ = row.get("type")
            when = parse_iso_to_ist(row.get("created_at"))
            if not when:
                continue

            if src == "USER_EXPLICIT" and typ == "USER_INPUT":
                content = clean_user_text(str(row.get("content") or ""))
                if not content:
                    continue
                _, week_key, month_key = period_keys(when)
                is_candidate_decision = any(m.lower() in content.lower() for m in DECISION_MARKERS)
                entry = {
                    "conversation_id": conv_id,
                    "conversation_title": title,
                    "timestamp_ist": when.strftime("%Y-%m-%d %H:%M IST"),
                    "week": week_key,
                    "month": month_key,
                    "user_request": content[:320],
                    "assistant_outcome": "",
                    "candidate_decision": is_candidate_decision,
                }
                events.append(entry)
                last_user = entry
            elif src == "MODEL" and typ == "PLANNER_RESPONSE" and not row.get("tool_calls"):
                reply = re.sub(r"\s+", " ", str(row.get("content") or "").strip())
                if reply and last_user is not None and not last_user["assistant_outcome"]:
                    last_user["assistant_outcome"] = reply[:280]

    return events


def collect_git_period_stats(start: dt.datetime, end: dt.datetime) -> dict[str, Any]:
    """Collect commit list and shortstat summary for a bounded IST window."""
    since = start.isoformat()
    until = end.isoformat()
    oneline = run_git(["log", f"--since={since}", f"--until={until}", "--pretty=format:%h %ad %s", "--date=short"])
    commits = [line for line in oneline.splitlines() if line.strip()]
    stat_raw = run_git(["log", f"--since={since}", f"--until={until}", "--shortstat", "--pretty=format:"])

    files_changed = insertions = deletions = 0
    for line in stat_raw.splitlines():
        m_files = re.search(r"(\d+)\s+files?\s+changed", line)
        m_ins = re.search(r"(\d+)\s+insertions?\(\+\)", line)
        m_del = re.search(r"(\d+)\s+deletions?\(-\)", line)
        if m_files:
            files_changed += int(m_files.group(1))
        if m_ins:
            insertions += int(m_ins.group(1))
        if m_del:
            deletions += int(m_del.group(1))

    return {
        "commit_count": len(commits),
        "files_changed": files_changed,
        "insertions": insertions,
        "deletions": deletions,
        "commits": commits[:30],
    }


def collect_overall_project_stats(events: list[dict[str, Any]], convs: list[dict[str, str]]) -> dict[str, Any]:
    """Gather repository-wide git stats and conversation activity summary."""
    total_commits = run_git(["rev-list", "--count", "HEAD"]) or "0"
    root_hash = run_git(["rev-list", "--max-parents=0", "HEAD"]).splitlines()[0] if total_commits != "0" else ""
    first_commit = (
        run_git(["show", "-s", "--pretty=format:%ad (%h)", "--date=short", root_hash])
        if root_hash
        else "N/A"
    )
    latest_commit = run_git(["log", "--pretty=format:%ad %h — %s", "--date=short", "-n", "1"]) or "N/A"
    authors = run_git(["shortlog", "-sn", "HEAD"])
    top_dirs = run_git(["log", "--pretty=format:", "--name-only", "-n", "50"])
    dir_counts: dict[str, int] = {}
    for file_path in top_dirs.splitlines():
        if not file_path.strip() or file_path.startswith(("node_modules/", "wp-includes/", "wp-admin/")):
            continue
        top = file_path.split("/", 1)[0]
        dir_counts[top] = dir_counts.get(top, 0) + 1
    hot_areas = sorted(dir_counts.items(), key=lambda kv: kv[1], reverse=True)[:6]

    weeks = sorted({e["week"] for e in events})
    months = sorted({e["month"] for e in events})
    return {
        "total_commits": total_commits,
        "first_commit": first_commit,
        "latest_commit": latest_commit,
        "authors": [a.strip() for a in authors.splitlines() if a.strip()],
        "hot_areas": hot_areas,
        "conversation_count": len(convs),
        "logged_requests": len(events),
        "weeks_covered": weeks,
        "months_covered": months,
    }


def cmd_extract(args: argparse.Namespace) -> None:
    """Extract candidate turns and git stats for HITL curation."""
    convs = discover_conversations()
    all_events: list[dict[str, Any]] = []
    for c in convs:
        all_events.extend(parse_transcript(c["id"], c["title"]))

    if args.period:
        start, end, kind = period_bounds(args.period)
        key = "week" if kind == "weekly" else "month"
        filtered = [e for e in all_events if e[key] == args.period]
        git_stats = collect_git_period_stats(start, end)
        payload = {
            "period": args.period,
            "kind": kind,
            "request_count": len(filtered),
            "candidate_decisions": [e for e in filtered if e["candidate_decision"]],
            "entries": filtered,
            "git_stats": git_stats,
        }
    else:
        payload = {
            "overall": collect_overall_project_stats(all_events, convs),
            "periods": {
                "months": sorted({e["month"] for e in all_events}),
                "weeks": sorted({e["week"] for e in all_events}),
            },
        }

    text = json.dumps(payload, indent=2, ensure_ascii=False)
    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(text + "\n", encoding="utf-8")
        print(f"Wrote extraction payload to {out_path}")
    else:
        print(text)


def render_master_index(events: list[dict[str, Any]], convs: list[dict[str, str]]) -> Path:
    """Generate docs/conversations/conversation.md with overview, git stats, and lookup links."""
    DOCS_ROOT.mkdir(parents=True, exist_ok=True)
    stats = collect_overall_project_stats(events, convs)

    doc_rows: list[tuple[str, str, str, str]] = []
    for md_file in sorted(DOCS_ROOT.glob("*/*/*.md")):
        rel = md_file.relative_to(DOCS_ROOT)
        parts = rel.parts  # (<year>, <kind>, <period>.md)
        if len(parts) != 3:
            continue
        year, kind, fname = parts
        period = fname.removesuffix(".md")
        first_summary = ""
        for line in md_file.read_text(encoding="utf-8", errors="ignore").splitlines():
            stripped = line.strip()
            if stripped and not stripped.startswith("#") and not stripped.startswith(">") and not stripped.startswith("- **"):
                first_summary = stripped[:110]
                break
        doc_rows.append((period, kind.capitalize(), f"[{rel}]({rel.as_posix()})", first_summary or "—"))

    lines = [
        "# CharNithi Conversation Lookup & Project Overview",
        "",
        f"> **Last Updated (IST):** {dt.datetime.now(IST).strftime('%Y-%m-%d %H:%M IST')}",
        "> **Scope:** Gitignored local lookup index across CharNithi WordPress (`charnithi.com`), Nuxt 4 Productions (`productions.charnithi.com`), and internal modules.",
        "",
        "## Project & Git History Stats",
        "",
        f"- **Total Git Commits:** {stats['total_commits']}",
        f"- **First Recorded Commit:** {stats['first_commit']}",
        f"- **Latest Commit:** {stats['latest_commit']}",
        f"- **Tracked Conversations:** {stats['conversation_count']} ({stats['logged_requests']} user prompts logged)",
        f"- **Active Months:** {', '.join(stats['months_covered']) or 'None'}",
        f"- **Active ISO Weeks:** {', '.join(stats['weeks_covered']) or 'None'}",
        "",
        "### Recent Activity Hotspots (Last 100 Commits)",
        "",
        "| Top-Level Area | Touched Files |",
        "|---|---|",
    ]
    for area, count in stats["hot_areas"]:
        lines.append(f"| `{area}` | {count} |")

    lines.extend([
        "",
        "### Contributors (Git Shortlog)",
        "",
    ])
    for author in stats["authors"]:
        lines.append(f"- {author}")

    lines.extend([
        "",
        "## Weekly & Monthly Lookup Index",
        "",
        "| Period | Type | Document | Summary Preview |",
        "|---|---|---|---|",
    ])
    if doc_rows:
        for period, kind, link, preview in sorted(doc_rows, reverse=True):
            lines.append(f"| `{period}` | {kind} | {link} | {preview} |")
    else:
        lines.append("| — | — | No weekly/monthly docs written yet | Run HITL curation to generate docs |")

    out_path = DOCS_ROOT / "conversation.md"
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out_path


def cmd_write(args: argparse.Namespace) -> None:
    """Write a curated weekly/monthly Markdown doc from HITL JSON input and refresh index."""
    curated = json.loads(Path(args.input).read_text(encoding="utf-8"))
    period = curated["period"]
    start, end, kind = period_bounds(period)
    year = period[:4]
    target_dir = DOCS_ROOT / year / kind
    target_dir.mkdir(parents=True, exist_ok=True)
    target_file = target_dir / f"{period}.md"

    summary_lines = int(curated.get("summary_lines", 7))
    include_git = bool(curated.get("include_git_stats", True))
    summary_text = curated.get("summary_text", "").strip()
    decisions = curated.get("key_decisions", [])
    highlights = curated.get("highlights", [])

    lines = [
        f"# {period} ({kind.capitalize()} Conversation Digest)",
        "",
        f"> **Window (IST):** {start.strftime('%Y-%m-%d')} to {(end - dt.timedelta(days=1)).strftime('%Y-%m-%d')}",
        f"> **Summary Depth:** {summary_lines}-line HITL summary | **Git Stats Included:** {'Yes' if include_git else 'No'}",
        "",
        "## Executive Summary",
        "",
        summary_text,
        "",
        "## Key Decisions (HITL Curated)",
        "",
    ]
    if decisions:
        for dec in decisions:
            lines.append(f"- {dec}")
    else:
        lines.append("- None flagged.")

    if highlights:
        lines.extend(["", "## Notable Interactions & Outcomes", ""])
        for item in highlights:
            ts = item.get("timestamp_ist", "")
            req = item.get("user_request", "")
            out = item.get("assistant_outcome", "")
            lines.append(f"- **{ts}** — **{req}**")
            if out:
                lines.append(f"  - Outcome: {out}")

    if include_git:
        git_stats = collect_git_period_stats(start, end)
        lines.extend([
            "",
            "## Git Commit Stats",
            "",
            f"- **Commits:** {git_stats['commit_count']}",
            f"- **Diff Shortstat:** {git_stats['files_changed']} file(s) changed, +{git_stats['insertions']} / -{git_stats['deletions']}",
            "",
        ])
        for commit in git_stats["commits"]:
            lines.append(f"- `{commit}`")

    target_file.write_text("\n".join(lines) + "\n", encoding="utf-8")

    convs = discover_conversations()
    all_events: list[dict[str, Any]] = []
    for c in convs:
        all_events.extend(parse_transcript(c["id"], c["title"]))
    index_path = render_master_index(all_events, convs)

    print(f"Wrote curated doc: {target_file}")
    print(f"Updated master index: {index_path}")


def cmd_overview(_: argparse.Namespace) -> None:
    """Refresh only the master docs/conversations/conversation.md overview."""
    convs = discover_conversations()
    all_events: list[dict[str, Any]] = []
    for c in convs:
        all_events.extend(parse_transcript(c["id"], c["title"]))
    index_path = render_master_index(all_events, convs)
    print(f"Updated master index: {index_path}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate gitignored CharNithi conversation lookup docs.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_ext = sub.add_parser("extract", help="Extract candidate entries and git stats for a period or overall.")
    p_ext.add_argument("--period", help="ISO week (YYYY-Www) or month (YYYY-MM). Omit for overall summary.")
    p_ext.add_argument("--out", help="Optional path to write JSON extraction output.")
    p_ext.set_defaults(func=cmd_extract)

    p_write = sub.add_parser("write", help="Write curated weekly/monthly doc from HITL JSON.")
    p_write.add_argument("--input", required=True, help="Path to HITL-curated JSON file.")
    p_write.set_defaults(func=cmd_write)

    p_ov = sub.add_parser("overview", help="Regenerate docs/conversations/conversation.md.")
    p_ov.set_defaults(func=cmd_overview)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
