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
from urllib.parse import urlparse

from projects_db import MANAGING_DIR, PROJECTS_DB_PATH, connect_projects_db

SCRIPT_DIR = Path(__file__).resolve().parent
BUILD_SCRIPT = SCRIPT_DIR / "build_dashboard.py"
ALLOWED_MILESTONE_STATUSES = {"planned", "in_progress", "done", "blocked"}


def rebuild_static_dashboard() -> bool:
    """
    Re-run `build_dashboard.py` after a database mutation.

    Returns True when the static HTML regenerated cleanly so the browser
    can refresh with up-to-date counts, timeline bars, and charts.
    """
    if not BUILD_SCRIPT.exists():
        return False
    res = subprocess.run(
        [sys.executable, str(BUILD_SCRIPT)],
        capture_output=True,
        text=True,
        check=False,
    )
    return res.returncode == 0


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
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:  # noqa: N802
        """Handle health checks and static dashboard/project page requests."""
        path = urlparse(self.path).path
        if path == "/api/health":
            self._send_json(
                {
                    "ok": True,
                    "mode": "write",
                    "db": str(PROJECTS_DB_PATH),
                }
            )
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

        if path == "/api/project/update":
            slug = str(payload.get("slug", "")).strip()
            if not slug:
                self._send_json({"ok": False, "error": "Missing project 'slug'."}, status=400)
                return

            timeline_target = str(payload.get("timeline_target", "")).strip()
            now_iso = datetime.now(timezone.utc).isoformat(timespec="seconds")
            with connect_projects_db(PROJECTS_DB_PATH) as conn:
                cur = conn.execute(
                    "UPDATE projects SET timeline_target = ?, updated_at = ? WHERE slug = ?",
                    (timeline_target, now_iso, slug),
                )
                if cur.rowcount == 0:
                    self._send_json({"ok": False, "error": "Project not found"}, status=404)
                    return

            rebuilt = rebuild_static_dashboard()
            self._send_json(
                {
                    "ok": True,
                    "slug": slug,
                    "timeline_target": timeline_target,
                    "rebuilt": rebuilt,
                }
            )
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
