#!/usr/bin/env python3
"""Focused OWASP & Architecture Review (AR-01..AR-05) security test suite.

Exercises permitted and denied/negative cases strictly against disposable
temporary directories so live user stores under ~/.agents/ are never touched.
"""

from __future__ import annotations

import http.client
import json
import os
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[1]
TIP_SCRIPTS = REPO_ROOT / "engineering" / "collaboration" / "trustable-intelligent-partner" / "scripts"
TMP_SCRIPTS = REPO_ROOT / "engineering" / "collaboration" / "trustable-managing-partner" / "scripts"

sys.path.insert(0, str(TMP_SCRIPTS))
sys.path.insert(0, str(TIP_SCRIPTS))

import build_dashboard  # noqa: E402
import init_partner  # noqa: E402
import projects  # noqa: E402
import projects_db  # noqa: E402
import serve_dashboard  # noqa: E402
import storage_analyzer  # noqa: E402
import temporal_graph  # noqa: E402


class TestPartnerSecurityAndIntegrity(unittest.TestCase):
    """Verify AR-01 through AR-05 controls in isolated temp fixtures."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.home_dir = self.root / "home"
        self.home_dir.mkdir(parents=True, exist_ok=True)
        self.managing_dir = self.home_dir / ".agents" / "managing-partner"
        self.partner_dir = self.home_dir / ".agents" / "partner"
        self.managing_dir.mkdir(parents=True, exist_ok=True)
        self.partner_dir.mkdir(parents=True, exist_ok=True)

        self._orig_env_home = os.environ.get("HOME")
        os.environ["HOME"] = str(self.home_dir)

        self._orig_paths = (
            serve_dashboard.MANAGING_DIR,
            serve_dashboard.PROJECTS_DB_PATH,
            serve_dashboard.LATEST_SCAN_PATH,
            serve_dashboard.ANALYSIS_PATH,
            serve_dashboard.CONVERSATIONS_DB_PATH,
            build_dashboard.MANAGING_DIR,
            build_dashboard.PROJECTS_DB_PATH,
            build_dashboard.LATEST_SCAN_PATH,
            build_dashboard.PROJECTS_OUT_DIR,
            build_dashboard.SNAPSHOT_META_PATH,
            storage_analyzer.ANALYSIS_PATH,
            projects_db.PROJECTS_DB_PATH,
            temporal_graph.get_global_db_path,
        )

        self.projects_db_path = self.managing_dir / "projects.db"
        self.scan_path = self.managing_dir / "latest_scan.json"
        self.analysis_path = self.managing_dir / "storage_analysis.json"
        self.conv_db_path = self.managing_dir / "archives" / "conversations.db"
        self.graph_db_path = self.partner_dir / "registry.db"

        serve_dashboard.MANAGING_DIR = self.managing_dir
        serve_dashboard.PROJECTS_DB_PATH = self.projects_db_path
        serve_dashboard.LATEST_SCAN_PATH = self.scan_path
        serve_dashboard.ANALYSIS_PATH = self.analysis_path
        serve_dashboard.CONVERSATIONS_DB_PATH = self.conv_db_path
        build_dashboard.MANAGING_DIR = self.managing_dir
        build_dashboard.PROJECTS_DB_PATH = self.projects_db_path
        build_dashboard.LATEST_SCAN_PATH = self.scan_path
        build_dashboard.PROJECTS_OUT_DIR = self.managing_dir / "projects"
        build_dashboard.SNAPSHOT_META_PATH = self.managing_dir / "snapshot_meta.json"
        storage_analyzer.ANALYSIS_PATH = self.analysis_path
        projects_db.PROJECTS_DB_PATH = self.projects_db_path
        temporal_graph.get_global_db_path = lambda: self.graph_db_path

    def tearDown(self) -> None:
        (
            serve_dashboard.MANAGING_DIR,
            serve_dashboard.PROJECTS_DB_PATH,
            serve_dashboard.LATEST_SCAN_PATH,
            serve_dashboard.ANALYSIS_PATH,
            serve_dashboard.CONVERSATIONS_DB_PATH,
            build_dashboard.MANAGING_DIR,
            build_dashboard.PROJECTS_DB_PATH,
            build_dashboard.LATEST_SCAN_PATH,
            build_dashboard.PROJECTS_OUT_DIR,
            build_dashboard.SNAPSHOT_META_PATH,
            storage_analyzer.ANALYSIS_PATH,
            projects_db.PROJECTS_DB_PATH,
            temporal_graph.get_global_db_path,
        ) = self._orig_paths
        if self._orig_env_home is None:
            os.environ.pop("HOME", None)
        else:
            os.environ["HOME"] = self._orig_env_home
        self._tmp.cleanup()

    def _start_server(
        self,
        handler_cls: type[serve_dashboard.DashboardRequestHandler] = serve_dashboard.DashboardRequestHandler,
    ) -> tuple[serve_dashboard.ThreadingHTTPServer, int]:
        server = serve_dashboard.ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        return server, port

    def test_ar01_http_boundaries_headers_and_authorized_storage_paths(self) -> None:
        """AR-01: Static DB leak blocked, CSRF origin rejected, oversized body 413, authorized preview 200."""
        (self.managing_dir / "dashboard.html").write_text("<h1>Safe Dashboard</h1>", encoding="utf-8")

        allowed_root = self.home_dir / "Downloads"
        allowed_root.mkdir(parents=True, exist_ok=True)
        allowed_file = allowed_root / "clip.txt"
        allowed_file.write_text("safe preview content", encoding="utf-8")

        outside_secret = self.root / "outside_secret.txt"
        outside_secret.write_text("do not leak", encoding="utf-8")

        self.scan_path.write_text(
            json.dumps({"roots": [str(allowed_root)], "items": [{"path": str(allowed_file), "bytes": 20}]}),
            encoding="utf-8",
        )
        self.analysis_path.write_text(
            json.dumps({"roots": [str(allowed_root)], "duplicate_groups": [], "huge_files": [{"path": str(allowed_file)}]}),
            encoding="utf-8",
        )

        with projects_db.connect_projects_db(self.projects_db_path) as conn:
            conn.execute(
                "INSERT INTO projects (slug, name, path, updated_at) VALUES (?, ?, ?, ?)",
                ("demo", "Demo", str(allowed_root), "2026-12-26T00:00:00Z"),
            )
            conn.execute(
                "INSERT INTO project_milestones (id, project_slug, title, status) VALUES (1, 'demo', 'M1', 'planned')"
            )
            conn.commit()
        conn.close()

        server, port = self._start_server()
        try:
            # 1. Published asset succeeds + OWASP security headers present.
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/dashboard.html") as resp:
                self.assertEqual(resp.status, 200)
                self.assertEqual(resp.headers.get("X-Content-Type-Options"), "nosniff")
                self.assertEqual(resp.headers.get("X-Frame-Options"), "DENY")

            # The lifecycle panel receives inventory only, never store or backup paths.
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/lifecycle/status") as resp:
                inventory = json.load(resp)
                self.assertEqual(set(inventory), {"ok", "core_major", "partners"})
                self.assertEqual(inventory["core_major"], 5)
                self.assertEqual(set(inventory["partners"]), {"tip", "tmp"})

            # 2. Direct DB download over static handler is blocked (403).
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/projects.db")
            self.assertEqual(ctx.exception.code, 403)

            # 3. Prefix sibling escape & outside preview are forbidden (403).
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(
                    f"http://127.0.0.1:{port}/api/storage/preview?path={outside_secret}"
                )
            self.assertEqual(ctx.exception.code, 403)

            # 4. Approved scan item preview works (200).
            with urllib.request.urlopen(
                f"http://127.0.0.1:{port}/api/storage/preview?path={allowed_file}"
            ) as resp:
                self.assertEqual(resp.status, 200)
                self.assertEqual(resp.read().decode("utf-8"), "safe preview content")

            # 5. Cross-origin POST CSRF attempt is rejected (403).
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/storage/quarantine",
                data=json.dumps({"paths": [str(outside_secret)]}).encode("utf-8"),
                headers={"Content-Type": "application/json", "Origin": "https://evil.example"},
                method="POST",
            )
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(req)
            self.assertEqual(ctx.exception.code, 403)

            # 6. Same-origin unapproved quarantine target is blocked (403), file untouched.
            req2 = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/storage/quarantine",
                data=json.dumps({"paths": [str(outside_secret)]}).encode("utf-8"),
                headers={"Content-Type": "application/json", "Origin": f"http://127.0.0.1:{port}"},
                method="POST",
            )
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(req2)
            self.assertEqual(ctx.exception.code, 403)
            self.assertTrue(outside_secret.exists())

            # 7. Non-JSON Content-Type rejected (415) and oversized payload rejected (413).
            req3 = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/milestone/toggle",
                data=b'{"id":1,"status":"done"}',
                headers={"Content-Type": "text/plain"},
                method="POST",
            )
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(req3)
            self.assertEqual(ctx.exception.code, 415)

            req4 = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/milestone/toggle",
                # The handler rejects the declared size before consuming the body.
                # Streaming a full MiB here races the server closing the connection.
                data=b"",
                headers={"Content-Type": "application/json",
                         "Content-Length": str(serve_dashboard.MAX_JSON_BODY_BYTES + 8)},
                method="POST",
            )
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(req4, timeout=5.0)
            self.assertEqual(ctx.exception.code, 413)

            # Lying bounded Content-Length with empty body must NOT hang (times out cleanly to 413).
            req4_empty = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/milestone/toggle",
                data=b"",
                headers={
                    "Content-Type": "application/json",
                    "Content-Length": str(serve_dashboard.MAX_JSON_BODY_BYTES + 8),
                },
                method="POST",
            )
            t0 = time.monotonic()
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(req4_empty, timeout=5.0)
            self.assertEqual(ctx.exception.code, 413)
            self.assertEqual(ctx.exception.headers.get("Connection"), "close")
            self.assertLess(time.monotonic() - t0, 4.0)

            # Declared overflow above 2 MiB fast-rejects immediately without draining.
            req4_huge = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/milestone/toggle",
                data=b"",
                headers={
                    "Content-Type": "application/json",
                    "Content-Length": str(serve_dashboard.MAX_JSON_BODY_BYTES * 2 + 8),
                },
                method="POST",
            )
            t0 = time.monotonic()
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(req4_huge, timeout=5.0)
            self.assertEqual(ctx.exception.code, 413)
            self.assertEqual(ctx.exception.headers.get("Connection"), "close")
            self.assertLess(time.monotonic() - t0, 0.5)
        finally:
            server.shutdown()
            server.server_close()

    def test_ar01_http_timeouts_and_body_boundaries(self) -> None:
        """AR-01: Timeout guards stop stalled/slow-drip/fake-length/EOF/header hangs and bad framing."""
        with projects_db.connect_projects_db(self.projects_db_path) as conn:
            conn.execute(
                "INSERT INTO projects (slug, name, path, updated_at) VALUES (?, ?, ?, ?)",
                ("demo", "Demo", str(self.home_dir), "2026-12-26T00:00:00Z"),
            )
            conn.execute(
                "INSERT INTO project_milestones (id, project_slug, title, status) VALUES (1, 'demo', 'M1', 'planned')"
            )
            conn.commit()
        conn.close()

        class FastTimeoutHandler(serve_dashboard.DashboardRequestHandler):
            timeout = 0.35
            request_timeout = 0.35
            drain_timeout = 0.35

            def log_message(self, format: str, *args) -> None:  # noqa: A002
                return

        server, port = self._start_server(FastTimeoutHandler)
        try:
            def raw_exchange(raw_request: bytes, read_timeout: float = 3.0) -> bytes:
                with socket.create_connection(("127.0.0.1", port), timeout=read_timeout) as sock:
                    sock.sendall(raw_request)
                    chunks = []
                    while True:
                        chunk = sock.recv(4096)
                        if not chunk:
                            break
                        chunks.append(chunk)
                    return b"".join(chunks)

            # 1. Exact MAX_JSON_BODY_BYTES valid JSON object is accepted (not 413).
            prefix = b'{"id":1,"status":"done","pad":"'
            suffix = b'"}'
            pad_len = serve_dashboard.MAX_JSON_BODY_BYTES - len(prefix) - len(suffix)
            exact_body = prefix + (b"a" * pad_len) + suffix
            self.assertEqual(len(exact_body), serve_dashboard.MAX_JSON_BODY_BYTES)
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=3.0)
            conn.request(
                "POST",
                "/api/milestone/toggle",
                body=exact_body,
                headers={"Content-Type": "application/json", "Content-Length": str(len(exact_body))},
            )
            resp = conn.getresponse()
            result = json.load(resp)
            conn.close()
            self.assertEqual(resp.status, 200)
            self.assertTrue(result["rebuilt"])
            self.assertTrue((self.managing_dir / "projects" / "demo.html").is_file())

            # 2. Oversized non-JSON Content-Type triggers 413 before 415.
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=3.0)
            conn.request(
                "POST",
                "/api/milestone/toggle",
                body=b"",
                headers={
                    "Content-Type": "text/plain",
                    "Content-Length": str(serve_dashboard.MAX_JSON_BODY_BYTES * 2 + 16),
                },
            )
            resp = conn.getresponse()
            resp.read()
            conn.close()
            self.assertEqual(resp.status, 413)

            # 3. Valid Content-Length with stalled empty body returns 408 + Connection: close.
            raw = raw_exchange(
                f"POST /api/milestone/toggle HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n"
                "Content-Type: application/json\r\nContent-Length: 100\r\n\r\n".encode("ascii")
            )
            self.assertIn(b" 408 ", raw.split(b"\r\n", 1)[0])
            self.assertIn(b"Connection: close", raw)

            # 4. Slow-drip client (1 byte every 0.08s) still trips the total monotonic deadline (408).
            t0 = time.monotonic()
            with socket.create_connection(("127.0.0.1", port), timeout=3.0) as sock:
                sock.sendall(
                    f"POST /api/milestone/toggle HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n"
                    "Content-Type: application/json\r\nContent-Length: 100\r\n\r\n".encode("ascii")
                )
                for _ in range(12):
                    try:
                        sock.sendall(b"{")
                    except OSError:
                        break
                    time.sleep(0.08)
                chunks = []
                while True:
                    try:
                        chunk = sock.recv(4096)
                    except OSError:
                        break
                    if not chunk:
                        break
                    chunks.append(chunk)
                drip_resp = b"".join(chunks)
            self.assertIn(b" 408 ", drip_resp.split(b"\r\n", 1)[0])
            self.assertLess(time.monotonic() - t0, 2.0)

            # 5. Truncated body (early EOF) returns 400 Incomplete request body.
            with socket.create_connection(("127.0.0.1", port), timeout=3.0) as sock:
                sock.sendall(
                    f"POST /api/milestone/toggle HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n"
                    "Content-Type: application/json\r\nContent-Length: 100\r\n\r\n{\"id\":1".encode("ascii")
                )
                sock.shutdown(socket.SHUT_WR)
                eof_chunks = []
                while True:
                    chunk = sock.recv(4096)
                    if not chunk:
                        break
                    eof_chunks.append(chunk)
                eof_resp = b"".join(eof_chunks)
            self.assertIn(b" 400 ", eof_resp.split(b"\r\n", 1)[0])
            self.assertIn(b"Incomplete request body", eof_resp)

            # 6. Slowloris stalled headers drop cleanly without hanging the server.
            t0 = time.monotonic()
            hdr_resp = raw_exchange(b"GET /api/health HTTP/1.1\r\nHost: 127.0.0.1\r\n")
            self.assertEqual(hdr_resp, b"")
            self.assertLess(time.monotonic() - t0, 2.0)

            # 7. Bad framing, Content-Length, UTF-8, and JSON shape edge cases.
            bad_cases = [
                (
                    f"POST /api/milestone/toggle HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n"
                    "Content-Type: application/json\r\nTransfer-Encoding: chunked\r\n\r\n0\r\n\r\n".encode("ascii"),
                    b" 411 ",
                ),
                (
                    f"POST /api/milestone/toggle HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n"
                    "Content-Type: application/json\r\nContent-Length: abc\r\n\r\n".encode("ascii"),
                    b" 400 ",
                ),
                (
                    f"POST /api/milestone/toggle HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n"
                    "Content-Type: application/json\r\nContent-Length: -5\r\n\r\n".encode("ascii"),
                    b" 400 ",
                ),
                (
                    f"POST /api/milestone/toggle HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n"
                    "Content-Type: application/json\r\nContent-Length: 2\r\n\r\n".encode("ascii")
                    + b"\xff\xfe",
                    b" 400 ",
                ),
                (
                    f"POST /api/milestone/toggle HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n"
                    "Content-Type: application/json\r\nContent-Length: 4\r\n\r\n{bad".encode("ascii"),
                    b" 400 ",
                ),
                (
                    f"POST /api/milestone/toggle HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n"
                    "Content-Type: application/json\r\nContent-Length: 5\r\n\r\n[1,2]".encode("ascii"),
                    b" 400 ",
                ),
                (
                    f"POST /api/milestone/toggle HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n"
                    "Content-Type: application/json\r\nContent-Length: 0\r\n\r\n".encode("ascii"),
                    b" 400 ",
                ),
            ]
            for raw_req, expected_code in bad_cases:
                res = raw_exchange(raw_req)
                self.assertIn(expected_code, res.split(b"\r\n", 1)[0])

            # 8. Subprocess timeout on /api/conversations/remember returns 504.
            fake_remember = self.root / "remember.py"
            fake_remember.write_text("# stub\n", encoding="utf-8")
            with (
                mock.patch.object(serve_dashboard, "TIP_REMEMBER_SCRIPT", fake_remember),
                mock.patch.object(
                    serve_dashboard.subprocess,
                    "run",
                    side_effect=subprocess.TimeoutExpired(cmd=["python3"], timeout=15.0),
                ),
            ):
                req_rem = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/conversations/remember",
                    data=json.dumps({"summary": "timeout test"}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    urllib.request.urlopen(req_rem, timeout=3.0)
                self.assertEqual(ctx.exception.code, 504)

            # 9. Server stays completely healthy immediately after all timeout/abuse cases.
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=2.0) as resp:
                self.assertEqual(resp.status, 200)
                self.assertTrue(json.load(resp).get("ok"))
        finally:
            server.shutdown()
            server.server_close()

    def test_ar02_least_privilege_tip_policy_defaults(self) -> None:
        """AR-02: Default TIP agent tools omit blanket file-edit tools and wildcard scopes."""
        self.assertNotIn("write_file", init_partner.DEFAULT_TOOLS)
        self.assertNotIn("edit_file", init_partner.DEFAULT_TOOLS)
        self.assertIn("read_file", init_partner.DEFAULT_TOOLS)

        orig_get_global = init_partner.get_global_db_path
        init_partner.get_global_db_path = lambda: self.graph_db_path
        try:
            import governed_brain

            orig_gb_get = governed_brain.get_global_db_path
            governed_brain.get_global_db_path = lambda: self.graph_db_path
            try:
                agent_dir = self.root / "agent-install"
                written = init_partner.install_custom_agent(
                    ",".join(init_partner.DEFAULT_TOOLS),
                    agent_dir_override=str(agent_dir),
                    scm_mode="strict",
                )
                self.assertEqual(len(written), 1)
                md = written[0].read_text(encoding="utf-8")
                self.assertNotIn("- write_file", md)
                with sqlite3.connect(str(self.graph_db_path)) as conn:
                    row = conn.execute(
                        "SELECT allowed_scopes, allowed_skills FROM agent_policies WHERE agent_id = 'trustable-intelligent-partner'"
                    ).fetchone()
                scopes = json.loads(row[0])
                skills = json.loads(row[1])
                self.assertNotIn("*", scopes)
                self.assertNotIn("*", skills)
                self.assertIn("write:memory", scopes)
            finally:
                governed_brain.get_global_db_path = orig_gb_get
        finally:
            init_partner.get_global_db_path = orig_get_global

    def test_ar03_privacy_gates_in_mentor_brief_and_temporal_graph(self) -> None:
        """AR-03: Private parent blocks mentor-safe child milestones; mentor-safe graph filters before BFS."""
        orig_proj_db = projects.get_global_db_path
        projects.get_global_db_path = lambda: self.graph_db_path
        try:
            projects.cmd_register(
                SimpleNamespace(
                    slug="priv-proj",
                    name="Private Initiative",
                    path=str(self.home_dir / "priv"),
                    purpose="Secret personal pivot",
                    timeline="2026-12-31",
                    career_reward="Exit plan",
                    social_reward="Private family goal",
                    personal_motivation="Burnout recovery",
                    share_tier="private",
                    approved=True,
                )
            )
            projects.cmd_add_milestone(
                SimpleNamespace(
                    slug="priv-proj",
                    title="Public-looking child milestone",
                    due_date="2026-12-28",
                    benefit="Launch prototype",
                    share_tier="mentor-safe",
                    status="planned",
                )
            )
            rc = projects.cmd_mentor_brief(SimpleNamespace(slug="priv-proj"))
            self.assertEqual(rc, 1)

            # Now test temporal_graph --audience mentor-safe pre-filtering.
            temporal_graph.cmd_add(
                SimpleNamespace(
                    subject="priv-proj",
                    predicate="has_secret_risk",
                    object="Confidential Salary Issue",
                    subject_type="",
                    object_type="",
                    context_note="private burnout context",
                    valid_from="2026-12-01",
                    valid_to="",
                    source_id="ep_secret",
                    share_tier="private",
                )
            )
            temporal_graph.cmd_add(
                SimpleNamespace(
                    subject="pub-proj",
                    predicate="targets_timeline",
                    object="2026-12-31",
                    subject_type="",
                    object_type="",
                    context_note="public launch target",
                    valid_from="2026-12-01",
                    valid_to="",
                    source_id="ep_public",
                    share_tier="mentor-safe",
                )
            )
            import io
            from contextlib import redirect_stdout

            buf = io.StringIO()
            with redirect_stdout(buf):
                temporal_graph.cmd_hybrid_search(
                    SimpleNamespace(
                        query="Confidential Salary Issue priv-proj pub-proj",
                        at="2026-12-26",
                        depth=2,
                        limit=10,
                        audience="mentor-safe",
                        json=True,
                    )
                )
            out = json.loads(buf.getvalue())
            ids = [r["source_id"] for r in out["results"]]
            self.assertIn("ep_public", ids)
            self.assertNotIn("ep_secret", ids)
        finally:
            projects.get_global_db_path = orig_proj_db

    def test_ar04_template_tojson_neutralizes_script_breakout(self) -> None:
        """AR-04: Templates escape </script> payloads safely via Jinja2 tojson instead of raw | safe."""
        from jinja2 import Environment, FileSystemLoader, select_autoescape

        tpl_dir = REPO_ROOT / "engineering" / "collaboration" / "trustable-managing-partner" / "templates"
        env = Environment(loader=FileSystemLoader(str(tpl_dir)), autoescape=select_autoescape(["html", "xml"]))
        evil_title = "</script><script>alert('xss')</script>"
        html = env.get_template("conversations.html").render(
            initial_payload={"items": [{"id": "c1", "title": evil_title, "tags": []}], "total": 1, "topics": [], "projects": {}}
        )
        self.assertNotIn(evil_title, html)
        self.assertIn("\\u003c/script\\u003e", html)

    def test_ar05_legacy_migration_preserves_colliding_milestone_ids(self) -> None:
        """AR-05: Legacy import preserves colliding numeric milestone IDs across different projects."""
        legacy_db = self.partner_dir / "registry.db"
        with projects_db.connect_projects_db(self.projects_db_path) as dst:
            dst.execute(
                "INSERT INTO projects (slug, name, path, updated_at) VALUES ('birch', 'Birch', '/tmp/birch', '2026-12-26T00:00:00Z')"
            )
            dst.execute(
                "INSERT INTO project_milestones (id, project_slug, title, status) VALUES (7, 'birch', 'Birch Milestone 7', 'planned')"
            )
        with projects_db.connect_projects_db(legacy_db) as src:
            src.execute(
                "INSERT INTO projects (slug, name, path, updated_at) VALUES ('atlas', 'Atlas', '/tmp/atlas', '2026-12-26T00:00:00Z')"
            )
            src.execute(
                "INSERT INTO project_milestones (id, project_slug, title, status) VALUES (7, 'atlas', 'Atlas Milestone 7', 'in_progress')"
            )

        res = projects_db.migrate_from_legacy(legacy_path=legacy_db, target_path=self.projects_db_path)
        self.assertEqual(res["milestones_migrated"], 1)
        with projects_db.connect_projects_db(self.projects_db_path) as dst:
            titles = {r["title"] for r in dst.execute("SELECT title FROM project_milestones").fetchall()}
        dst.close()
        self.assertEqual(titles, {"Birch Milestone 7", "Atlas Milestone 7"})


if __name__ == "__main__":
    unittest.main()
