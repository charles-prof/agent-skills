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
import os
import subprocess
import sys
import time
import webbrowser
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from ai_search import get_ai_search_status, translate_natural_search
from build_dashboard import (
    generate_dashboard,
    get_shared_device_ai,
    get_snapshot_freshness,
    publish_offline_snapshot,
    rebuild_single_project_page,
    rebuild_storage_page,
    save_shared_device_ai_preferences,
)
from projects_db import MANAGING_DIR, PROJECTS_DB_PATH, connect_projects_db
from storage_analyzer import ANALYSIS_PATH, load_storage_analysis, quarantine_files, run_storage_analysis
from storage_profile import apply_profile_action
from storage_scan import LATEST_SCAN_PATH, list_quarantine_batches, restore_quarantine_batch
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
MAX_JSON_BODY_BYTES = 1_048_576
MAX_PREVIEW_BYTES = 25 * 1024 * 1024
REQUEST_TIMEOUT_SECONDS = 10.0
DRAIN_TIMEOUT_SECONDS = 1.5
REMEMBER_SUBPROCESS_TIMEOUT_SECONDS = 15.0
ALLOWED_STATIC_EXTS = frozenset({".html", ".js", ".css", ".svg", ".png", ".jpg", ".jpeg", ".webp", ".ico"})
LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1", "[::1]"})


class RequestValidationError(Exception):
    """Structured HTTP input/authorization validation failure."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.message = message


def _blocked_sensitive_roots() -> tuple[Path, ...]:
    """Return sensitive credential, partner state, and OS directories off-limits to storage web routes."""
    home = Path.home()
    candidates = [
        home / ".ssh",
        home / ".gnupg",
        home / ".agents",
        home / ".gemini",
        Path("/etc"),
        Path("/usr"),
        Path("/bin"),
        Path("/sbin"),
        Path("/var"),
        Path("/boot"),
        Path("/root"),
        Path("/proc"),
        Path("/sys"),
    ]
    return tuple(p.resolve() for p in candidates)


def _collect_authorized_storage_targets() -> tuple[set[Path], list[Path]]:
    """Collect approved item paths and scan roots from saved scan/analysis reports."""
    exact_paths: set[Path] = set()
    allowed_roots: list[Path] = []

    if LATEST_SCAN_PATH.exists():
        try:
            scan = json.loads(LATEST_SCAN_PATH.read_text(encoding="utf-8"))
            for r in scan.get("roots") or []:
                if r:
                    allowed_roots.append(Path(str(r)).expanduser().resolve())
            for it in scan.get("items") or []:
                p = it.get("path")
                if p:
                    exact_paths.add(Path(str(p)).expanduser().resolve())
        except (OSError, json.JSONDecodeError):
            pass

    if ANALYSIS_PATH.exists():
        try:
            analysis = json.loads(ANALYSIS_PATH.read_text(encoding="utf-8"))
            for r in analysis.get("roots") or []:
                if r:
                    allowed_roots.append(Path(str(r)).expanduser().resolve())
            for grp in analysis.get("duplicate_groups") or []:
                for it in grp.get("items") or []:
                    p = it.get("path")
                    if p:
                        exact_paths.add(Path(str(p)).expanduser().resolve())
            for it in analysis.get("huge_files") or []:
                p = it.get("path")
                if p:
                    exact_paths.add(Path(str(p)).expanduser().resolve())
        except (OSError, json.JSONDecodeError):
            pass

    dedup_roots = list(dict.fromkeys(allowed_roots))
    return exact_paths, dedup_roots


def _authorize_storage_path(raw_path: str) -> tuple[bool, Path | None, str]:
    """Validate that a preview/quarantine path is a non-escaping, approved user scan target."""
    if not raw_path or "\x00" in raw_path:
        return False, None, "Invalid file path."
    candidate = Path(raw_path).expanduser()
    try:
        resolved = Path(os.path.realpath(str(candidate)))
    except OSError:
        return False, None, "Unable to resolve path."

    for sensitive in _blocked_sensitive_roots():
        if resolved == sensitive or resolved.is_relative_to(sensitive):
            return False, None, "Access to protected system or credential paths is forbidden."

    if candidate.is_symlink():
        parent_real = Path(os.path.realpath(str(candidate.parent)))
        if not resolved.is_relative_to(parent_real):
            return False, None, "Symlinks escaping their directory are not permitted."

    exact_paths, allowed_roots = _collect_authorized_storage_targets()
    if resolved in exact_paths:
        return True, resolved, ""
    for root in allowed_roots:
        if resolved.is_relative_to(root) and resolved != root:
            return True, resolved, ""
    return False, None, "Path is not within approved storage scan items or roots."


def rebuild_static_dashboard() -> bool:
    """
    Publish the full staged offline snapshot directly in-process.

    Avoids spawning a subprocess so updates finish cleanly and any error is
    printed clearly in the Write Mode server console.
    """
    try:
        generate_dashboard()
        return True
    except Exception as exc:  # noqa: BLE001
        print(f"[write-mode] rebuild failed: {exc}", flush=True)
        return False


def rebuild_project_surface(slug: str) -> bool:
    """
    Incrementally rebuild ONLY the edited project's static page (`projects/<slug>.html`).

    Avoids re-rendering unrelated projects, storage scans, or conversation archives
    while updating `snapshot_meta.json` to flag pending full publication.
    """
    try:
        rebuild_single_project_page(slug)
        return True
    except Exception as exc:  # noqa: BLE001
        print(f"[write-mode] incremental rebuild failed for {slug}: {exc}", flush=True)
        return False


def rebuild_storage_surface() -> bool:
    """Incrementally rebuild ONLY `storage.html` after storage or Device AI changes."""
    try:
        rebuild_storage_page()
        return True
    except Exception as exc:  # noqa: BLE001
        print(f"[write-mode] storage rebuild failed: {exc}", flush=True)
        return False


class DashboardRequestHandler(BaseHTTPRequestHandler):
    """HTTP handler serving static dashboard assets and local SQLite write APIs."""

    timeout = REQUEST_TIMEOUT_SECONDS
    request_timeout = REQUEST_TIMEOUT_SECONDS
    drain_timeout = DRAIN_TIMEOUT_SECONDS

    def _send_security_headers(self) -> None:
        """Apply baseline OWASP browser protection headers on local dashboard responses."""
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "same-origin")

    def _send_json(self, payload: dict, status: int = 200) -> None:
        """Send a UTF-8 JSON response with explicit content length and security headers."""
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        if self.close_connection:
            self.send_header("Connection", "close")
        self._send_security_headers()
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            self.close_connection = True

    def _verify_loopback_origin(self) -> tuple[bool, str]:
        """Block cross-origin CSRF POST requests and non-loopback Host headers."""
        raw_host = (self.headers.get("Host") or "").strip()
        if raw_host:
            host_only = urlparse(f"http://{raw_host}").hostname or ""
            if host_only.lower() not in LOOPBACK_HOSTS:
                return False, f"Non-loopback Host '{host_only}' rejected."

        fetch_site = (self.headers.get("Sec-Fetch-Site") or "").strip().lower()
        if fetch_site == "cross-site":
            return False, "Cross-site state-changing request rejected."

        for header_name in ("Origin", "Referer"):
            header_val = (self.headers.get(header_name) or "").strip()
            if not header_val:
                continue
            parsed = urlparse(header_val)
            origin_host = (parsed.hostname or "").lower()
            if origin_host not in LOOPBACK_HOSTS:
                return False, f"Unauthorized {header_name} host rejected."
            if raw_host:
                host_port = urlparse(f"http://{raw_host}").port
                if host_port and parsed.port and parsed.port != host_port:
                    return False, f"Mismatched {header_name} port rejected."
        return True, ""

    def _read_chunk_before_deadline(self, size: int, deadline: float) -> bytes:
        """
        Read up to `size` raw bytes from the client socket before `deadline`.

        Uses `read1()` and temporarily clamps the socket timeout so a slow-drip
        client cannot reset the timer forever by sending one byte per interval.
        """
        remaining_time = deadline - time.monotonic()
        if remaining_time <= 0:
            raise TimeoutError("Request body deadline exceeded.")
        if self.connection is None:
            return self.rfile.read1(size)
        previous_timeout = self.connection.gettimeout()
        self.connection.settimeout(max(0.05, remaining_time))
        try:
            return self.rfile.read1(size)
        finally:
            self.connection.settimeout(previous_timeout)

    def _drain_bounded_body(self, length: int, deadline: float) -> bool:
        """
        Discard an oversized request body up to `length` bytes before `deadline`.

        Keeps loopback clients from hitting a BrokenPipe race on small overflows
        while capping wait time if the client stalls or declares a fake length.
        """
        remaining = length
        while remaining > 0:
            try:
                chunk = self._read_chunk_before_deadline(min(remaining, 65536), deadline)
            except TimeoutError:
                return False
            if not chunk:
                return False
            remaining -= len(chunk)
        return True

    def _read_exact_body(self, length: int, deadline: float) -> bytes:
        """
        Read exactly `length` bytes from the request body before `deadline`.

        Rejects truncated uploads explicitly so callers never parse partial JSON.
        """
        chunks: list[bytes] = []
        received = 0
        while received < length:
            chunk = self._read_chunk_before_deadline(min(length - received, 65536), deadline)
            if not chunk:
                self.close_connection = True
                raise RequestValidationError(400, "Incomplete request body.")
            chunks.append(chunk)
            received += len(chunk)
        return b"".join(chunks)

    def _read_json(self) -> dict:
        """Parse the incoming JSON request body with strict size, timeout, and content-type limits."""
        transfer_encoding = (self.headers.get("Transfer-Encoding") or "").strip().lower()
        if transfer_encoding and transfer_encoding != "identity":
            self.close_connection = True
            raise RequestValidationError(411, "Transfer-Encoding is not supported; send Content-Length.")

        raw_len = (self.headers.get("Content-Length") or "0").strip()
        try:
            length = int(raw_len)
        except ValueError as exc:
            raise RequestValidationError(400, "Invalid Content-Length header.") from exc
        if length < 0:
            raise RequestValidationError(400, "Negative Content-Length header.")
        if length == 0:
            return {}
        if length > MAX_JSON_BODY_BYTES:
            # Drain a small bounded overflow (<= 2 MiB) within drain_timeout so
            # loopback HTTP clients receive the 413 status cleanly instead of a
            # BrokenPipe race, while stalled or multi-MB payloads close immediately.
            if length <= MAX_JSON_BODY_BYTES * 2:
                deadline = time.monotonic() + self.drain_timeout
                if not self._drain_bounded_body(length, deadline):
                    self.close_connection = True
            else:
                self.close_connection = True
            raise RequestValidationError(413, "Request payload exceeds 1 MiB limit.")

        ctype = (self.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()
        if ctype not in ("application/json", "application/problem+json", "text/json"):
            raise RequestValidationError(415, "Content-Type must be application/json.")

        deadline = time.monotonic() + self.request_timeout
        try:
            raw_bytes = self._read_exact_body(length, deadline)
        except TimeoutError as exc:
            self.close_connection = True
            raise RequestValidationError(408, "Request body timed out.") from exc

        raw = raw_bytes.decode("utf-8", errors="strict")
        if not raw:
            return {}
        parsed = json.loads(raw)
        if not isinstance(parsed, dict):
            raise RequestValidationError(400, "JSON body must be an object.")
        return parsed

    def _serve_static(self, rel_path: str) -> None:
        """Serve only published web assets under MANAGING_DIR, blocking DBs and traversals."""
        cleaned = (rel_path or "/").lstrip("/") or "dashboard.html"
        if "\x00" in cleaned or cleaned.startswith(".") or "/." in cleaned:
            self._send_json({"ok": False, "error": "Not found"}, status=404)
            return
        root = MANAGING_DIR.resolve()
        candidate = root / cleaned
        target = candidate.resolve()
        if not target.is_relative_to(root) or not target.is_file():
            self._send_json({"ok": False, "error": "Not found"}, status=404)
            return
        if target.suffix.lower() not in ALLOWED_STATIC_EXTS:
            self._send_json({"ok": False, "error": "Asset type forbidden"}, status=403)
            return

        content_type, _ = mimetypes.guess_type(str(target))
        data = target.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type or "application/octet-stream")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store, must-revalidate")
        self._send_security_headers()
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
        if path == "/api/lifecycle/status":
            # Display limited inventory only. No browser endpoint may change installations.
            try:
                from partner_core.lifecycle import Lifecycle, ERRORS
            except ImportError:
                self._send_json({"ok": False, "state": "unavailable"})
                return
            try:
                report = Lifecycle(skills=Path(__file__).resolve().parents[2]).status()
                self._send_json({"ok": report["ok"], "core_major": report["core_major"],
                                 "partners": report["partners"]})
            except ERRORS:
                self._send_json({"ok": False, "state": "unknown"})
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
        if path == "/api/storage/quarantine/batches":
            self._send_json({"ok": True, "batches": list_quarantine_batches()})
            return
        if path == "/api/device-ai":
            self._send_json(
                {
                    "ok": True,
                    "device_ai": get_shared_device_ai(force_rescan=False),
                    "ai_search": get_ai_search_status(),
                }
            )
            return
        if path == "/api/snapshot/status":
            self._send_json({"ok": True, "snapshot": get_snapshot_freshness()})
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
            allowed, target, reason = _authorize_storage_path(raw_path)
            if not allowed or not target:
                self._send_json({"ok": False, "error": reason or "Forbidden preview path"}, status=403)
                return
            if not target.exists() or not target.is_file():
                self._send_json({"ok": False, "error": "Preview file not found"}, status=404)
                return
            size = target.stat().st_size
            if size > MAX_PREVIEW_BYTES:
                self._send_json({"ok": False, "error": "Preview file exceeds 25 MiB limit"}, status=413)
                return
            content_type, _ = mimetypes.guess_type(str(target))
            data = target.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", content_type or "application/octet-stream")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Disposition", "inline")
            self._send_security_headers()
            self.end_headers()
            self.wfile.write(data)
            return
        self._serve_static(path)

    def do_POST(self) -> None:  # noqa: N802
        """Handle milestone status toggles and project timeline updates."""
        origin_ok, origin_err = self._verify_loopback_origin()
        if not origin_ok:
            self._send_json({"ok": False, "error": origin_err}, status=403)
            return

        path = urlparse(self.path).path
        try:
            payload = self._read_json()
        except RequestValidationError as exc:
            self._send_json({"ok": False, "error": exc.message}, status=exc.status)
            return
        except (json.JSONDecodeError, UnicodeDecodeError):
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
                row = conn.execute(
                    "SELECT project_slug FROM project_milestones WHERE id = ?",
                    (milestone_id,),
                ).fetchone()
                if not row:
                    self._send_json({"ok": False, "error": "Milestone not found"}, status=404)
                    return
                project_slug = str(row["project_slug"])
                conn.execute(
                    "UPDATE project_milestones SET status = ? WHERE id = ?",
                    (new_status, milestone_id),
                )

            rebuilt = rebuild_project_surface(project_slug)
            self._send_json(
                {
                    "ok": True,
                    "id": milestone_id,
                    "status": new_status,
                    "project_slug": project_slug,
                    "rebuilt": rebuilt,
                    "rebuilt_scope": "single_page",
                    "snapshot": get_snapshot_freshness(),
                }
            )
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

            rebuilt = rebuild_project_surface(project_slug)
            self._send_json(
                {
                    "ok": True,
                    "id": milestone_id,
                    "project_slug": project_slug,
                    "title": title,
                    "rebuilt": rebuilt,
                    "rebuilt_scope": "single_page",
                    "snapshot": get_snapshot_freshness(),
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

            rebuilt = rebuild_project_surface(slug)
            self._send_json(
                {
                    "ok": True,
                    "slug": slug,
                    "rebuilt": rebuilt,
                    "rebuilt_scope": "single_page",
                    "snapshot": get_snapshot_freshness(),
                }
            )
            return

        if path == "/api/snapshot/publish":
            summary = publish_offline_snapshot()
            self._send_json(summary)
            return

        if path == "/api/storage/scan":
            roots = payload.get("roots")
            min_size_mb = float(payload.get("min_size_mb", 1.0))
            analysis = run_storage_analysis(roots=roots if isinstance(roots, list) else None, min_size_mb=min_size_mb, save=True)
            rebuild_storage_surface()
            self._send_json({"ok": True, "analysis": analysis, "snapshot": get_snapshot_freshness()})
            return

        if path == "/api/storage/profile":
            action = str(payload.get("action", "")).strip()
            trait_id = payload.get("trait_id")
            profile = apply_profile_action(action, str(trait_id) if trait_id else None)
            rebuild_storage_surface()
            self._send_json({"ok": True, "profile": profile, "snapshot": get_snapshot_freshness()})
            return

        if path == "/api/device-ai/rescan":
            profile = get_shared_device_ai(force_rescan=True)
            rebuild_storage_surface()
            self._send_json({"ok": True, "device_ai": profile, "snapshot": get_snapshot_freshness()})
            return

        if path == "/api/device-ai/preferences":
            profile = save_shared_device_ai_preferences(payload if isinstance(payload, dict) else {})
            rebuild_storage_surface()
            self._send_json({"ok": True, "device_ai": profile, "ai_search": get_ai_search_status(), "snapshot": get_snapshot_freshness()})
            return

        if path == "/api/ai-search":
            scope = str(payload.get("scope", "conversations")).strip()
            query = str(payload.get("query", "")).strip()
            force_ai = bool(payload.get("force_ai", False))
            with connect_projects_db(PROJECTS_DB_PATH) as conn:
                proj_rows = conn.execute(
                    "SELECT slug, name FROM projects ORDER BY name ASC"
                ).fetchall()
            projects_ctx = [{"slug": r["slug"], "name": r["name"]} for r in proj_rows]
            topics_ctx: list[str] = []
            if scope == "conversations" and CONVERSATIONS_DB_PATH.exists():
                try:
                    convs = query_conversations(CONVERSATIONS_DB_PATH, limit=1, offset=0)
                    topics_ctx = [
                        str(t.get("name") if isinstance(t, dict) else t)
                        for t in (convs.get("topics") or [])
                        if t
                    ]
                except Exception:
                    topics_ctx = []
            result = translate_natural_search(
                scope,
                query,
                context={"projects": projects_ctx, "topics": topics_ctx},
                force_ai=force_ai,
            )
            self._send_json(result)
            return

        if path == "/api/storage/quarantine":
            paths = payload.get("paths")
            if not isinstance(paths, list) or not paths:
                self._send_json({"ok": False, "error": "Provide a non-empty 'paths' list."}, status=400)
                return
            verified_paths: list[str] = []
            for raw_item in paths:
                allowed, target, reason = _authorize_storage_path(str(raw_item))
                if not allowed or not target:
                    self._send_json(
                        {"ok": False, "error": f"Quarantine rejected for '{raw_item}': {reason}"},
                        status=403,
                    )
                    return
                verified_paths.append(str(target))
            result = quarantine_files(verified_paths)
            self._send_json(result)
            return

        if path == "/api/storage/restore":
            batch_id = str(payload.get("batch_id") or "").strip()
            if not batch_id or "/" in batch_id or "\\" in batch_id or Path(batch_id).is_absolute():
                self._send_json({"ok": False, "error": "Provide a single safe batch_id."}, status=403)
                return
            conflict_policy = str(payload.get("conflict_policy") or "rename").strip().lower()
            if conflict_policy not in ("rename", "skip"):
                self._send_json({"ok": False, "error": "conflict_policy must be 'rename' or 'skip'."}, status=400)
                return
            try:
                summary = restore_quarantine_batch(batch_id, conflict_policy=conflict_policy)
            except ValueError as exc:
                self._send_json({"ok": False, "error": str(exc)}, status=403)
                return
            except FileNotFoundError as exc:
                self._send_json({"ok": False, "error": str(exc)}, status=404)
                return
            self._send_json(summary)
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
            try:
                proc = subprocess.run(
                    cmd,
                    capture_output=True,
                    text=True,
                    check=False,
                    timeout=REMEMBER_SUBPROCESS_TIMEOUT_SECONDS,
                )
            except subprocess.TimeoutExpired:
                self._send_json({"ok": False, "error": "Memory checkpoint timed out."}, status=504)
                return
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
