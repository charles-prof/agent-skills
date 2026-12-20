#!/usr/bin/env python3
"""Log an episode with cognitive memory type, human emotion, salience, and guardrail."""

from __future__ import annotations

import argparse
import hashlib
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (
    EMOTIONS,
    MEMORY_TYPES,
    connect_sqlite,
    ensure_no_secrets,
    get_local_db_path,
    get_local_memory_dir,
)
from init_partner import init_local_db


def append_markdown_log(
    project_dir: str | None,
    ep_id: str,
    created_at: str,
    args: argparse.Namespace,
    pinned: int,
) -> Path:
    """Append human-readable episode entry to monthly Markdown log."""
    mem_dir = get_local_memory_dir(project_dir)
    month_file = mem_dir / "episodes" / f"{created_at[:7]}.md"
    if not month_file.exists():
        month_file.write_text(f"# Partner Memory Log ({created_at[:7]})\n\n", encoding="utf-8")

    pin_tag = " [PINNED]" if pinned else ""
    lines = [
        f"## {ep_id} — `{args.topic}` ({args.memory_type}, {args.emotion}, valence {args.valence:+d}, intensity {args.intensity}/5){pin_tag}",
        f"- **When:** {created_at}",
        f"- **What:** {args.summary}",
        f"- **Why it mattered:** {args.why}",
    ]
    if args.rule:
        lines.append(f"- **Guardrail / Principle:** {args.rule}")
    if args.supersedes:
        lines.append(f"- **Supersedes:** `{args.supersedes}`")
    lines.append("")

    with month_file.open("a", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    return month_file


def main() -> int:
    parser = argparse.ArgumentParser(description="Record a project episode in partner memory")
    parser.add_argument("--project-dir", default=None, help="Project directory (defaults to cwd)")
    parser.add_argument("--topic", required=True, help="Short kebab-case topic (e.g. deploy-isolation)")
    parser.add_argument("--memory-type", choices=MEMORY_TYPES, default="episodic", help="Cognitive memory type")
    parser.add_argument("--emotion", choices=sorted(EMOTIONS), required=True, help="Emotion tag")
    parser.add_argument("--valence", type=int, choices=[-2, -1, 0, 1, 2], required=True, help="Emotional valence (-2..+2)")
    parser.add_argument("--intensity", type=int, choices=[1, 2, 3, 4, 5], required=True, help="Salience intensity (1..5; >=4 pins)")
    parser.add_argument("--summary", required=True, help="What happened")
    parser.add_argument("--why", required=True, help="Why it mattered to the human/project")
    parser.add_argument("--rule", default="", help="Guardrail or procedural rule to keep")
    parser.add_argument("--supersedes", default=None, help="Previous episode ID replaced by this one")
    args = parser.parse_args()

    ensure_no_secrets(args.topic, args.summary, args.why, args.rule)
    db_path = get_local_db_path(args.project_dir)
    if not db_path.exists():
        init_local_db(args.project_dir)

    now = datetime.now(timezone.utc)
    created_at = now.isoformat()
    digest = hashlib.sha1(f"{created_at}:{args.topic}:{args.summary}".encode("utf-8")).hexdigest()[:4]
    ep_id = f"ep_{now.strftime('%Y%m%d_%H%M%S')}_{digest}"
    pinned = 1 if args.intensity >= 4 else 0

    with connect_sqlite(db_path) as conn:
        if args.supersedes:
            conn.execute("UPDATE episodes SET status = 'superseded' WHERE id = ?", (args.supersedes,))
        conn.execute(
            """
            INSERT INTO episodes (
                id, created_at, topic, memory_type, emotion, valence, intensity,
                pinned, summary, why_it_mattered, guardrail, status, supersedes_id
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'active', ?)
            """,
            (
                ep_id,
                created_at,
                args.topic,
                args.memory_type,
                args.emotion,
                args.valence,
                args.intensity,
                pinned,
                args.summary,
                args.why,
                args.rule,
                args.supersedes,
            ),
        )
        conn.execute(
            """
            INSERT INTO episodes_fts (id, topic, memory_type, emotion, summary, why_it_mattered, guardrail)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (ep_id, args.topic, args.memory_type, args.emotion, args.summary, args.why, args.rule),
        )

    md_path = append_markdown_log(args.project_dir, ep_id, created_at, args, pinned)
    print(f"Saved {ep_id} (pinned={bool(pinned)}, type={args.memory_type}) -> {md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
