#!/usr/bin/env python3
"""
Trustable Managing Partner — Local Write-Mode Dashboard Server (`serve_dashboard.py`).

Serves `~/.agents/managing-partner/dashboard.html` and `projects/<slug>.html`
over `127.0.0.1` only, exposing lightweight JSON endpoints to toggle milestones
and update project status/timelines directly in `projects.db`.

Every mutation immediately regenerates the static HTML via `build_dashboard.py`
so Read Mode (`file://`) and Write Mode (`http://127.0.0.1:<port>/`) never drift.
"""

from __future__ import annotations

import argparse
import json
import mimetypes
import subprocess
import sys
import webbrowser
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from build_dashboard import generate_dashboard
from projects_db import MANAGING_DIR, PROJECTS_DB_PATH, connect_projects_db
from storage_analyzer import load_storage_analysis, quarantine_files, run_storage_analysis
from storage_profile import apply_profile_action
from conversation_archiver import (
    DEFAULT_DB_PATH as CONVERSATIONS_DB_PATH,
    archive_conversation,
    get_conversation_detail,
    list_conversations,
    query_conversations,
    restore_conversation,
    search_conversations,
)

TIP_REMEMBER_SCRIPT = (
    Path(__file__).resolve().parents[2]
    / "trustable-intelligent-partner"
    / "scripts"
    / "remember.py"
)

ALLOWED_MILESTONE_STATUSES = {"planned", "in_progress", "done", "blocked"}


def rebuild_static_dashboard() -> bool:
    """
    Regenerate the static dashboard HTML directly in-process after a mutation.

    Avoids spawning a subprocess so updates finish instantly and any error is
    printed clearly in the Write Mode server console.
    """
    try:
        generate_dashboard()
        return True
    except Exception as exc:  # noqa: BLE001
        print(f"[write-mode] rebuild failed: {exc}", flush=True)
        return False


class DashboardRequestHandler(BaseHTTPRequestHandler):
    """HTTP handler serving static dashboard assets and local SQLite write APIs."""

    def _send_json(self, payload: dict, status: int = 200) -> None:
        """Send a UTF-8 JSON response with explicit content length."""
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> dict:
        """Parse the incoming JSON request body safely."""
        length = int(self.headers.get("Content-Length", "0") or 0)
        if length <= 0:
            return {}
        raw = self.rfile.read(length).decode("utf-8")
        return json.loads(raw) if raw else {}

    def _serve_static(self, rel_path: str) -> None:
        """Serve a file from `MANAGING_DIR` while blocking path traversal."""
        cleaned = rel_path.lstrip("/") or "dashboard.html"
        target = (MANAGING_DIR / cleaned).resolve()
        if not str(target).startswith(str(MANAGING_DIR.resolve())) or not target.is_file():
            self._send_json({"ok": False, "error": "Not found"}, status=404)
            return

        content_type, _ = mimetypes.guess_type(str(target))
        data = target.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type or "application/octet-stream")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store, must-revalidate")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:  # noqa: N802
        """Handle health checks, storage preview streaming, and static dashboard pages."""
        parsed = urlparse(self.path)
        path = parsed.path
        if path == "/favicon.ico":
            self.send_response(204)
            self.end_headers()
            return
        if path == "/api/health":
            self._send_json(
                {
                    "ok": True,
                    "mode": "write",
                    "db": str(PROJECTS_DB_PATH),
                }
            )
            return
        if path == "/api/storage/analysis":
            self._send_json({"ok": True, "analysis": load_storage_analysis()})
            return
        if path == "/api/conversations":
            qs = parse_qs(parsed.query)
            q = (qs.get("q") or [""])[0].strip()
            project = (qs.get("project") or [""])[0].strip() or None
            topic = (qs.get("topic") or [""])[0].strip() or None
            status = (qs.get("status") or [""])[0].strip() or None
            source = (qs.get("source") or [""])[0].strip() or None
            limit = int((qs.get("limit") or ["30"])[0] or 30)
            offset = int((qs.get("offset") or ["0"])[0] or 0)
            res = query_conversations(
                CONVERSATIONS_DB_PATH,
                q=q,
                project=project,
                topic=topic,
                status=status,
                source=source,
                limit=limit,
                offset=offset,
            )
            self._send_json({"ok": True, "conversations": res["items"], **res})
            return
        if path == "/api/conversations/detail":
            qs = parse_qs(parsed.query)
            cid = (qs.get("id") or [""])[0].strip()
            if not cid:
                self._send_json({"ok": False, "error": "Missing id"}, status=400)
                return
            turn_offset = int((qs.get("turn_offset") or ["0"])[0] or 0)
            turn_limit = int((qs.get("turn_limit") or ["25"])[0] or 25)
            match_q = (qs.get("q") or [""])[0].strip()
            detail = get_conversation_detail(
                cid,
                db_path=CONVERSATIONS_DB_PATH,
                turn_offset=turn_offset,
                turn_limit=turn_limit,
                match_query=match_q,
            )
            if not detail:
                self._send_json({"ok": False, "error": "Conversation not found"}, status=404)
                return
            self._send_json({"ok": True, "conversation": detail})
            return
        if path == "/api/storage/preview":
            qs = parse_qs(parsed.query)
            raw_path = (qs.get("path") or [""])[0]
            target = Path(raw_path).expanduser().resolve() if raw_path else None
            if not target or not target.exists() or not target.is_file():
                self._send_json({"ok": False, "error": "Preview file not found"}, status=404)
                return
            content_type, _ = mimetypes.guess_type(str(target))
            data = target.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", content_type or "application/octet-stream")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)
            return
        self._serve_static(path)

    def do_POST(self) -> None:  # noqa: N802
        """Handle milestone status toggles and project timeline updates."""
        path = urlparse(self.path).path
        try:
            payload = self._read_json()
        except json.JSONDecodeError:
            self._send_json({"ok": False, "error": "Invalid JSON body"}, status=400)
            return

        if path == "/api/milestone/toggle":
            milestone_id = payload.get("id")
            new_status = str(payload.get("status", "")).strip()
            if not isinstance(milestone_id, int) or new_status not in ALLOWED_MILESTONE_STATUSES:
                self._send_json(
                    {"ok": False, "error": "Provide integer 'id' and valid 'status'."},
                    status=400,
                )
                return

            with connect_projects_db(PROJECTS_DB_PATH) as conn:
                cur = conn.execute(
                    "UPDATE project_milestones SET status = ? WHERE id = ?",
                    (new_status, milestone_id),
                )
                if cur.rowcount == 0:
                    self._send_json({"ok": False, "error": "Milestone not found"}, status=404)
                    return

            rebuilt = rebuild_static_dashboard()
            self._send_json({"ok": True, "id": milestone_id, "status": new_status, "rebuilt": rebuilt})
            return

        if path == "/api/milestone/add":
            project_slug = str(payload.get("project_slug", "")).strip()
            title = str(payload.get("title", "")).strip()
            due_date = str(payload.get("due_date", "")).strip()
            matched_benefit = str(payload.get("matched_benefit", "")).strip()
            if not project_slug or not title:
                self._send_json(
                    {"ok": False, "error": "Provide 'project_slug' and milestone 'title'."},
                    status=400,
                )
                return

            with connect_projects_db(PROJECTS_DB_PATH) as conn:
                exists = conn.execute(
                    "SELECT 1 FROM projects WHERE slug = ?",
                    (project_slug,),
                ).fetchone()
                if not exists:
                    self._send_json({"ok": False, "error": "Project not found"}, status=404)
                    return
                cur = conn.execute(
                    """
                    INSERT INTO project_milestones (project_slug, title, due_date, matched_benefit, status)
                    VALUES (?, ?, ?, ?, 'planned')
                    """,
                    (project_slug, title, due_date, matched_benefit),
                )
                milestone_id = cur.lastrowid

            rebuilt = rebuild_static_dashboard()
            self._send_json(
                {
                    "ok": True,
                    "id": milestone_id,
                    "project_slug": project_slug,
                    "title": title,
                    "rebuilt": rebuilt,
                }
            )
            return

        if path == "/api/project/update":
            slug = str(payload.get("slug", "")).strip()
            if not slug:
                self._send_json({"ok": False, "error": "Missing project 'slug'."}, status=400)
                return

            allowed_fields = (
                "start_date",
                "timeline_target",
                "estimated_hours",
                "include_weekends",
                "hours_per_day",
                "status_override",
                "purpose",
                "career_reward",
                "social_reward",
                "personal_motivation",
            )
            updates = []
            values = []
            for field in allowed_fields:
                if field not in payload:
                    continue
                raw_val = payload[field]
                if field == "estimated_hours":
                    if raw_val in ("", None):
                        updates.append(f"{field} = ?")
                        values.append(None)
                    else:
                        updates.append(f"{field} = ?")
                        values.append(max(0.0, float(raw_val)))
                elif field == "hours_per_day":
                    val = float(raw_val) if raw_val not in ("", None) else 8.0
                    updates.append(f"{field} = ?")
                    values.append(max(0.5, val))
                elif field == "include_weekends":
                    updates.append(f"{field} = ?")
                    values.append(1 if raw_val in (True, 1, "1", "true", "on") else 0)
                else:
                    updates.append(f"{field} = ?")
                    values.append(str(raw_val).strip())

            if not updates:
                self._send_json({"ok": False, "error": "No editable fields provided."}, status=400)
                return

            now_iso = datetime.now(timezone.utc).isoformat(timespec="seconds")
            updates.append("updated_at = ?")
            values.extend([now_iso, slug])

            with connect_projects_db(PROJECTS_DB_PATH) as conn:
                cur = conn.execute(
                    f"UPDATE projects SET {', '.join(updates)} WHERE slug = ?",
                    tuple(values),
                )
                if cur.rowcount == 0:
                    self._send_json({"ok": False, "error": "Project not found"}, status=404)
                    return

            rebuilt = rebuild_static_dashboard()
            self._send_json({"ok": True, "slug": slug, "rebuilt": rebuilt})
            return

        if path == "/api/storage/scan":
            roots = payload.get("roots")
            min_size_mb = float(payload.get("min_size_mb", 1.0))
            analysis = run_storage_analysis(roots=roots if isinstance(roots, list) else None, min_size_mb=min_size_mb, save=True)
            rebuild_static_dashboard()
            self._send_json({"ok": True, "analysis": analysis})
            return

        if path == "/api/storage/profile":
            action = str(payload.get("action", "")).strip()
            trait_id = payload.get("trait_id")
            profile = apply_profile_action(action, str(trait_id) if trait_id else None)
            rebuild_static_dashboard()
            self._send_json({"ok": True, "profile": profile})
            return

        if path == "/api/storage/quarantine":
            paths = payload.get("paths")
            if not isinstance(paths, list) or not paths:
                self._send_json({"ok": False, "error": "Provide a non-empty 'paths' list."}, status=400)
                return
            result = quarantine_files([str(p) for p in paths])
            self._send_json(result)
            return

        if path == "/api/conversations/archive":
            cid = str(payload.get("id", "")).strip()
            if not cid:
                self._send_json({"ok": False, "error": "Missing conversation id"}, status=400)
                return
            res = archive_conversation(cid, CONVERSATIONS_DB_PATH)
            self._send_json({"ok": True, **res})
            return

        if path == "/api/conversations/restore":
            cid = str(payload.get("id", "")).strip()
            if not cid:
                self._send_json({"ok": False, "error": "Missing conversation id"}, status=400)
                return
            res = restore_conversation(cid, CONVERSATIONS_DB_PATH)
            self._send_json({"ok": True, **res})
            return

        if path == "/api/conversations/remember":
            if not TIP_REMEMBER_SCRIPT.exists():
                self._send_json({"ok": False, "error": "Partner remember.py not found"}, status=404)
                return
            topic = str(payload.get("topic") or "conversation-insight").strip()[:60]
            emotion = str(payload.get("emotion") or "trust").strip()
            summary = str(payload.get("summary") or "").strip()[:500]
            why = str(payload.get("why") or "Promoted from TMP Conversations Reader").strip()[:300]
            rule = str(payload.get("rule") or "").strip()[:300]
            project_path = str(payload.get("project_path") or "").strip()
            if not summary:
                self._send_json({"ok": False, "error": "Missing summary text"}, status=400)
                return
            cmd = [
                sys.executable,
                str(TIP_REMEMBER_SCRIPT),
                "--topic",
                topic,
                "--emotion",
                emotion,
                "--valence",
                "1",
                "--intensity",
                "4",
                "--summary",
                summary,
                "--why",
                why,
            ]
            if project_path and Path(project_path).is_dir():
                cmd.extend(["--project-dir", project_path])
            if rule:
                cmd.extend(["--rule", rule])
            proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
            if proc.returncode != 0:
                self._send_json({"ok": False, "error": proc.stderr or proc.stdout}, status=500)
                return
            self._send_json({"ok": True, "message": proc.stdout.strip()})
            return

        self._send_json({"ok": False, "error": "Unknown endpoint"}, status=404)

    def log_message(self, format: str, *args) -> None:  # noqa: A002
        """Keep console output quiet and readable for non-technical users."""
        print(f"[write-mode] {self.address_string()} - {format % args}")


def main() -> None:
    """Parse CLI flags and start the localhost-only Write Mode HTTP server."""
    parser = argparse.ArgumentParser(description="Start the local Write-Mode dashboard server.")
    parser.add_argument("--port", type=int, default=8765, help="Localhost port (default: 8765).")
    parser.add_argument("--open", action="store_true", help="Open the dashboard in the default browser.")
    args = parser.parse_args()

    rebuild_static_dashboard()
    url = f"http://127.0.0.1:{args.port}/"
    server = ThreadingHTTPServer(("127.0.0.1", args.port), DashboardRequestHandler)
    print(f"Trustable Managing Partner Write Mode running at {url}")
    print("Press Ctrl+C to stop.")
    if args.open:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping Write Mode server.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
