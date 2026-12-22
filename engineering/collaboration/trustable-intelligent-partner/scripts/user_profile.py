#!/usr/bin/env python3
"""Local Supermemory-style User & Project Profile (static + dynamic, share_tier=private).

Supports adaptive write modes (v4 attention bridge):
- suggest: HITL proposal (default for static/high-impact preferences)
- auto: reversible low-risk dynamic preference log
- confirmed: explicitly approved by the user
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import get_project_root


def _now_date() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def _slug_id(text: str, prefix: str = "pref") -> str:
    cleaned = "".join(ch.lower() if ch.isalnum() else "_" for ch in text).strip("_")
    while "__" in cleaned:
        cleaned = cleaned.replace("__", "_")
    return f"{prefix}_{cleaned[:32]}" if cleaned else f"{prefix}_{_now_date()}"


def get_global_profile_dir() -> Path:
    return Path.home() / ".agents" / "partner"


def get_global_profile_json() -> Path:
    return get_global_profile_dir() / "user_profile.json"


def get_global_profile_md() -> Path:
    return get_global_profile_dir() / "user_profile.md"


def get_project_profile_json(project_dir: str | None = None) -> Path:
    return get_project_root(project_dir) / ".agents" / "memory" / "project_profile.json"


def _empty_profile() -> dict:
    return {
        "schema_version": 1,
        "share_tier": "private",
        "static": [],
        "dynamic": [],
    }


def load_profile(path: Path) -> dict:
    if not path.exists():
        return _empty_profile()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return _empty_profile()
        data.setdefault("schema_version", 1)
        data.setdefault("share_tier", "private")
        data.setdefault("static", [])
        data.setdefault("dynamic", [])
        return data
    except (OSError, json.JSONDecodeError):
        return _empty_profile()


def save_profile(path: Path, data: dict, md_path: Path | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    if md_path is not None:
        md_path.write_text(render_markdown(data), encoding="utf-8")


def render_markdown(data: dict) -> str:
    lines = ["# User Profile (Local Supermemory-Style, Private)", ""]
    lines.append("## Static (Durable Preferences)")
    if data.get("static"):
        for item in data["static"]:
            rule = f" — Rule: {item['rule']}" if item.get("rule") else ""
            lines.append(f"- **{item['id']}** [{item.get('mode', 'confirmed')}]: {item['text']}{rule}")
    else:
        lines.append("- (none yet)")
    lines.append("")
    lines.append("## Dynamic (Recent Context & Habits)")
    if data.get("dynamic"):
        for item in data["dynamic"]:
            lines.append(f"- **{item['id']}** [{item.get('mode', 'auto')}, {item.get('updated_at', '')}]: {item['text']}")
    else:
        lines.append("- (none yet)")
    lines.append("")
    return "\n".join(lines)


def upsert_entry(
    data: dict,
    bucket: str,
    text: str,
    rule: str | None = None,
    mode: str = "confirmed",
    entry_id: str | None = None,
) -> dict:
    eid = entry_id or _slug_id(text)
    entries: list[dict] = data.setdefault(bucket, [])
    payload = {
        "id": eid,
        "text": text.strip(),
        "mode": mode,
        "updated_at": _now_date(),
    }
    if rule:
        payload["rule"] = rule.strip()
    for idx, existing in enumerate(entries):
        if existing.get("id") == eid:
            entries[idx] = payload
            return payload
    entries.append(payload)
    return payload


def remove_entry(data: dict, entry_id: str) -> bool:
    for bucket in ("static", "dynamic"):
        entries = data.get(bucket, [])
        filtered = [e for e in entries if e.get("id") != entry_id]
        if len(filtered) != len(entries):
            data[bucket] = filtered
            return True
    return False


def render_boot_block(project_dir: str | None = None, max_dynamic: int = 3) -> str:
    """Render a compact ~8-10 line block for recall.py --boot."""
    lines: list[str] = []
    try:
        global_data = load_profile(get_global_profile_json())
    except (OSError, PermissionError):
        global_data = _empty_profile()

    project_data = load_profile(get_project_profile_json(project_dir))
    has_global = bool(global_data["static"] or global_data["dynamic"])
    has_project = bool(project_data["static"] or project_data["dynamic"])
    if not has_global and not has_project:
        return ""

    lines.append("=== USER & PROJECT PROFILE (share_tier=private) ===")
    for item in global_data["static"][:4]:
        rule = f" -> {item['rule']}" if item.get("rule") else ""
        lines.append(f"- [user/static] {item['text']}{rule}")
    for item in global_data["dynamic"][-max_dynamic:]:
        lines.append(f"- [user/dynamic] {item['text']}")
    for item in project_data["static"][:2]:
        lines.append(f"- [project/static] {item['text']}")
    for item in project_data["dynamic"][-2:]:
        lines.append(f"- [project/dynamic] {item['text']}")
    return "\n".join(lines) + "\n"


def _resolve_target(scope: str, project_dir: str | None) -> tuple[Path, Path | None]:
    if scope == "project":
        return get_project_profile_json(project_dir), None
    return get_global_profile_json(), get_global_profile_md()


def main() -> int:
    parser = argparse.ArgumentParser(description="Manage local Supermemory-style user & project profiles")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_show = sub.add_parser("show", help="Show user and project profile")
    p_show.add_argument("--project-dir", default=None)

    p_boot = sub.add_parser("render-boot", help="Print compact boot block")
    p_boot.add_argument("--project-dir", default=None)

    p_add = sub.add_parser("add", help="Add or update a preference")
    p_add.add_argument("--scope", choices=("user", "project"), default="user")
    p_add.add_argument("--bucket", choices=("static", "dynamic"), default="static")
    p_add.add_argument("--mode", choices=("confirmed", "auto", "suggested"), default="confirmed")
    p_add.add_argument("--id", default=None)
    p_add.add_argument("--text", required=True)
    p_add.add_argument("--rule", default=None)
    p_add.add_argument("--project-dir", default=None)

    p_suggest = sub.add_parser("suggest", help="Preview a HITL preference suggestion without saving")
    p_suggest.add_argument("--scope", choices=("user", "project"), default="user")
    p_suggest.add_argument("--bucket", choices=("static", "dynamic"), default="static")
    p_suggest.add_argument("--text", required=True)
    p_suggest.add_argument("--rule", default=None)

    p_rm = sub.add_parser("remove", help="Remove a preference by id")
    p_rm.add_argument("--scope", choices=("user", "project"), default="user")
    p_rm.add_argument("--id", required=True)
    p_rm.add_argument("--project-dir", default=None)

    args = parser.parse_args()

    if args.cmd == "render-boot":
        block = render_boot_block(args.project_dir)
        if block:
            print(block, end="")
        return 0

    if args.cmd == "suggest":
        print(f"Suggested [{args.scope}/{args.bucket}]: {args.text}")
        if args.rule:
            print(f"  Rule: {args.rule}")
        print("Reply yes to save, or run user_profile.py add.")
        return 0

    if args.cmd == "show":
        print("=== Global User Profile ===")
        print(json.dumps(load_profile(get_global_profile_json()), indent=2))
        print("=== Active Project Profile ===")
        print(json.dumps(load_profile(get_project_profile_json(args.project_dir)), indent=2))
        return 0

    json_path, md_path = _resolve_target(args.scope, args.project_dir)
    data = load_profile(json_path)

    if args.cmd == "add":
        entry = upsert_entry(data, args.bucket, args.text, args.rule, args.mode, args.id)
        save_profile(json_path, data, md_path)
        print(f"Saved [{args.scope}/{args.bucket}] {entry['id']} -> {json_path}")
        return 0

    if args.cmd == "remove":
        if remove_entry(data, args.id):
            save_profile(json_path, data, md_path)
            print(f"Removed {args.id} from {json_path}")
            return 0
        print(f"Entry not found: {args.id}")
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
