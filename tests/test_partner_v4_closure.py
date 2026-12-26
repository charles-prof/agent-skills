#!/usr/bin/env python3
"""V4 Stable Closure Test Suite (V4-01..V4-07).

Exercises every acceptance test in docs/partner/VERSION-PLAN.md against
disposable temporary directories so live ~/.agents/ stores are never touched.
"""

from __future__ import annotations

import http.client
import io
import json
import os
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace

REPO_ROOT = Path(__file__).resolve().parents[1]
TIP_SCRIPTS = REPO_ROOT / "engineering" / "collaboration" / "trustable-intelligent-partner" / "scripts"
TMP_SCRIPTS = REPO_ROOT / "engineering" / "collaboration" / "trustable-managing-partner" / "scripts"

sys.path.insert(0, str(TMP_SCRIPTS))
sys.path.insert(0, str(TIP_SCRIPTS))

import governed_brain  # noqa: E402
import init_partner  # noqa: E402
import projects_db  # noqa: E402


class TestPartnerV4Closure(unittest.TestCase):
    """Acceptance regression suite for v4 stable closure."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.home_dir = self.root / "home"
        self.home_dir.mkdir(parents=True, exist_ok=True)
        self.managing_dir = self.home_dir / ".agents" / "managing-partner"
        self.partner_dir = self.home_dir / ".agents" / "partner"
        self.managing_dir.mkdir(parents=True, exist_ok=True)
        self.partner_dir.mkdir(parents=True, exist_ok=True)

        self._orig_home = os.environ.get("HOME")
        os.environ["HOME"] = str(self.home_dir)

        self.projects_db_path = self.managing_dir / "projects.db"
        self.legacy_db_path = self.partner_dir / "registry.db"

        self._orig_proj = projects_db.PROJECTS_DB_PATH
        self._orig_legacy = projects_db.LEGACY_REGISTRY_PATH
        self._orig_brain_db = governed_brain.get_global_db_path
        self._orig_init_db = init_partner.get_global_db_path

        projects_db.PROJECTS_DB_PATH = self.projects_db_path
        projects_db.LEGACY_REGISTRY_PATH = self.legacy_db_path
        governed_brain.get_global_db_path = lambda: self.legacy_db_path
        init_partner.get_global_db_path = lambda: self.legacy_db_path

    def tearDown(self) -> None:
        projects_db.PROJECTS_DB_PATH = self._orig_proj
        projects_db.LEGACY_REGISTRY_PATH = self._orig_legacy
        governed_brain.get_global_db_path = self._orig_brain_db
        init_partner.get_global_db_path = self._orig_init_db
        if self._orig_home is None:
            os.environ.pop("HOME", None)
        else:
            os.environ["HOME"] = self._orig_home
        self._tmp.cleanup()

    def test_v4_01_same_title_different_dates_and_idempotent_rerun(self) -> None:
        """V4-01: Two same-title milestones on different dates + colliding IDs survive repeat imports."""
        with projects_db.connect_projects_db(self.projects_db_path) as dst:
            dst.execute(
                "INSERT INTO projects (slug, name, path, updated_at) VALUES ('birch', 'Birch', '/tmp/birch', '2026-12-26T00:00:00Z')"
            )
            dst.execute(
                "INSERT INTO project_milestones (id, project_slug, title, due_date, status) VALUES (7, 'birch', 'Preexisting 7', '2026-12-19', 'done')"
            )

        with projects_db.connect_projects_db(self.legacy_db_path) as src:
            src.execute(
                "INSERT INTO projects (slug, name, path, updated_at) VALUES ('atlas', 'Atlas', '/tmp/atlas', '2026-12-26T00:00:00Z')"
            )
            src.execute(
                "INSERT INTO project_milestones (id, project_slug, title, due_date, status) VALUES (7, 'atlas', 'Weekly Review', '2026-12-20', 'done')"
            )
            src.execute(
                "INSERT INTO project_milestones (id, project_slug, title, due_date, status) VALUES (8, 'atlas', 'Weekly Review', '2026-12-27', 'planned')"
            )

        first = projects_db.migrate_from_legacy(legacy_path=self.legacy_db_path, target_path=self.projects_db_path)
        self.assertEqual(first["projects_migrated"], 1)
        self.assertEqual(first["milestones_migrated"], 2)

        with projects_db.connect_projects_db(self.projects_db_path) as dst:
            atlas_rows = dst.execute(
                "SELECT id, title, due_date FROM project_milestones WHERE project_slug = 'atlas' ORDER BY due_date ASC"
            ).fetchall()
            self.assertEqual([(r["title"], r["due_date"]) for r in atlas_rows], [
                ("Weekly Review", "2026-12-20"),
                ("Weekly Review", "2026-12-27"),
            ])
            # Edit migrated milestone in TMP; repeat import must not duplicate or overwrite.
            dst.execute("UPDATE project_milestones SET due_date = '2026-12-29' WHERE id = ?", (atlas_rows[1]["id"],))
            dst.commit()

        second = projects_db.migrate_from_legacy(legacy_path=self.legacy_db_path, target_path=self.projects_db_path)
        self.assertEqual(second["milestones_migrated"], 0)
        with projects_db.connect_projects_db(self.projects_db_path) as dst:
            dates = [
                r["due_date"]
                for r in dst.execute(
                    "SELECT due_date FROM project_milestones WHERE project_slug = 'atlas' ORDER BY id ASC"
                ).fetchall()
            ]
            self.assertEqual(dates, ["2026-12-20", "2026-12-29"])

    def test_v4_02_prefix_scope_read_allowed_and_write_denied(self) -> None:
        """V4-02: Installed read:* policy permits read:projects queries while failing closed on writes & wildcards."""
        init_partner.init_global_db()
        init_partner._write_agent_policy(list(init_partner.DEFAULT_TOOLS), scm_mode="strict")

        brain_script = TIP_SCRIPTS / "governed_brain.py"
        env = dict(os.environ, HOME=str(self.home_dir))

        # Seed a read:projects fact directly using governed_brain add-fact.
        add_res = subprocess.run(
            [
                sys.executable,
                str(brain_script),
                "add-fact",
                "--scope",
                "read:projects",
                "--subject",
                "shortfilm",
                "--claim",
                "Timeline target is 2026-12-31",
                "--source-id",
                "src_proj_1",
                "--share-tier",
                "mentor-safe",
            ],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(add_res.returncode, 0, add_res.stderr)

        # Permitted read:projects query must succeed for default least-privilege TIP policy.
        ok_res = subprocess.run(
            [
                sys.executable,
                str(brain_script),
                "query",
                "--agent-id",
                "trustable-intelligent-partner",
                "--scope",
                "read:projects",
            ],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(ok_res.returncode, 0, ok_res.stderr)
        self.assertIn("Timeline target is 2026-12-31", ok_res.stdout)

        # Disallowed write:code or raw wildcard '*' query must fail closed (exit 2).
        for bad_scope in ("write:code", "*"):
            bad_res = subprocess.run(
                [
                    sys.executable,
                    str(brain_script),
                    "query",
                    "--agent-id",
                    "trustable-intelligent-partner",
                    "--scope",
                    bad_scope,
                ],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(bad_res.returncode, 2, f"Expected fail-closed exit 2 for {bad_scope}")

        # Unknown agent delegation must also fail closed.
        del_res = subprocess.run(
            [
                sys.executable,
                str(brain_script),
                "check-delegation",
                "--target-agent",
                "rogue-agent",
                "--scope",
                "write:code",
            ],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(del_res.returncode, 2)

    def _free_port(self) -> int:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.bind(("127.0.0.1", 0))
            return int(sock.getsockname()[1])

    def _isolated_env(self, project_dir: Path | None = None) -> dict[str, str]:
        env = {**os.environ, "HOME": str(self.home_dir), "PYTHONPATH": f"{TIP_SCRIPTS}:{TMP_SCRIPTS}"}
        if project_dir is not None:
            env["PWD"] = str(project_dir)
        return env

    def test_v4_03_privacy_and_http_routes(self) -> None:
        """V4-03: Private parents suppress mentor-safe children and local HTTP routes enforce OWASP controls."""
        proj_dir = self.root / "sample-project"
        proj_dir.mkdir(parents=True, exist_ok=True)
        env = self._isolated_env(proj_dir)

        projects_cli = TIP_SCRIPTS / "projects.py"
        graph_cli = TIP_SCRIPTS / "temporal_graph.py"

        # 1. Register a private parent with a mentor-safe child milestone, plus a public parent.
        subprocess.run(
            [
                sys.executable,
                str(projects_cli),
                "register",
                "--slug",
                "vault-proj",
                "--name",
                "Vault Proj",
                "--timeline",
                "2026-12-30",
                "--purpose",
                "Secret internal work",
                "--share-tier",
                "private",
                "--path",
                str(proj_dir),
                "--approved",
            ],
            env=env,
            check=True,
            capture_output=True,
            text=True,
        )
        subprocess.run(
            [
                sys.executable,
                str(projects_cli),
                "add-milestone",
                "--slug",
                "vault-proj",
                "--title",
                "Public Looking Child Title",
                "--due-date",
                "2026-12-28",
                "--benefit",
                "Hidden by private parent",
                "--share-tier",
                "mentor-safe",
            ],
            env=env,
            check=True,
            capture_output=True,
            text=True,
        )

        brief_res = subprocess.run(
            [sys.executable, str(projects_cli), "mentor-brief", "--slug", "vault-proj"],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertNotIn("Public Looking Child Title", brief_res.stdout)

        # 2. Seed projects.db + conversations.db inside isolated HOME for live HTTP Write-Mode verification.
        public_dir = self.root / "public-project"
        public_dir.mkdir(parents=True, exist_ok=True)
        with projects_db.connect_projects_db(self.projects_db_path) as conn:
            conn.execute(
                """
                INSERT INTO projects (slug, name, path, purpose, timeline_target, status_override, share_tier, approved_by_user, updated_at)
                VALUES ('public-proj', 'Public Project', ?, 'Open showcase', '2026-12-31', 'active', 'mentor-safe', 1, '2026-12-26T00:00:00Z')
                """,
                (str(public_dir),),
            )
            conn.execute(
                """
                INSERT INTO project_milestones (id, project_slug, title, due_date, matched_benefit, status, share_tier)
                VALUES (11, 'public-proj', 'Ship Release Proof', '2026-12-30', 'Clean CI proof', 'planned', 'mentor-safe')
                """
            )

        # Also check temporal_graph mentor-safe pre-filtering over isolated registry + graph DB.
        subprocess.run([sys.executable, str(graph_cli), "init"], cwd=str(proj_dir), env=env, check=True, capture_output=True)
        subprocess.run(
            [
                sys.executable,
                str(graph_cli),
                "add",
                "--subject",
                "vault-proj",
                "--predicate",
                "owns",
                "--object",
                "SecretSecretEntity",
                "--source-id",
                "vault-proj",
                "--share-tier",
                "mentor-safe",
            ],
            cwd=str(proj_dir),
            env=env,
            check=True,
            capture_output=True,
        )
        search_res = subprocess.run(
            [
                sys.executable,
                str(graph_cli),
                "hybrid-search",
                "--query",
                "SecretSecretEntity",
                "--audience",
                "mentor-safe",
                "--json",
            ],
            cwd=str(proj_dir),
            env=env,
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertEqual(json.loads(search_res.stdout)["results"], [])

        # 3. Boot serve_dashboard.py on an ephemeral port in isolated HOME and exercise GET + POST routes.
        port = self._free_port()
        proc = subprocess.Popen(
            [sys.executable, str(TMP_SCRIPTS / "serve_dashboard.py"), "--port", str(port)],
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            text=True,
        )
        try:
            ready = False
            for _ in range(40):
                try:
                    c = http.client.HTTPConnection("127.0.0.1", port, timeout=1.0)
                    c.request("GET", "/api/health")
                    r = c.getresponse()
                    r.read()
                    c.close()
                    if r.status == 200:
                        ready = True
                        break
                except OSError:
                    time.sleep(0.1)
            self.assertTrue(ready, "serve_dashboard.py did not become ready on loopback port")

            for route in ("/dashboard.html", "/storage.html", "/conversations.html", "/projects/public-proj.html"):
                c = http.client.HTTPConnection("127.0.0.1", port, timeout=2.0)
                c.request("GET", route)
                r = c.getresponse()
                body = r.read().decode("utf-8", errors="replace")
                self.assertEqual(r.status, 200, f"{route} returned HTTP {r.status}")
                self.assertEqual(r.getheader("X-Content-Type-Options"), "nosniff")
                self.assertEqual(r.getheader("X-Frame-Options"), "DENY")
                self.assertGreater(len(body), 100)
                c.close()

            # Authorized loopback POST flips milestone status in projects.db.
            c = http.client.HTTPConnection("127.0.0.1", port, timeout=2.0)
            payload = json.dumps({"id": 11, "status": "done"}).encode("utf-8")
            c.request(
                "POST",
                "/api/milestone/toggle",
                body=payload,
                headers={
                    "Host": f"127.0.0.1:{port}",
                    "Origin": f"http://127.0.0.1:{port}",
                    "Content-Type": "application/json",
                    "Content-Length": str(len(payload)),
                },
            )
            r = c.getresponse()
            resp_json = json.loads(r.read().decode("utf-8"))
            c.close()
            self.assertEqual(r.status, 200)
            self.assertTrue(resp_json.get("ok"))

            with projects_db.connect_projects_db(self.projects_db_path) as conn:
                status_val = conn.execute("SELECT status FROM project_milestones WHERE id = 11").fetchone()[0]
            self.assertEqual(status_val, "done")

            # Cross-origin CSRF POST must be rejected with 403.
            c = http.client.HTTPConnection("127.0.0.1", port, timeout=2.0)
            c.request(
                "POST",
                "/api/milestone/toggle",
                body=payload,
                headers={
                    "Host": f"127.0.0.1:{port}",
                    "Origin": "https://evil.example",
                    "Content-Type": "application/json",
                    "Content-Length": str(len(payload)),
                },
            )
            r = c.getresponse()
            r.read()
            c.close()
            self.assertEqual(r.status, 403)
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5)

    def test_v4_04_attention_profile_and_curation_rules(self) -> None:
        """V4-04: User profile persists across boot, disputes trigger re-strategize, and WP/dist safety holds."""
        proj_dir = self.root / "profile-proj"
        proj_dir.mkdir(parents=True, exist_ok=True)
        env = self._isolated_env(proj_dir)

        subprocess.run([sys.executable, str(TIP_SCRIPTS / "init_partner.py"), "--project-dir", str(proj_dir)], env=env, check=True, capture_output=True)
        subprocess.run(
            [
                sys.executable,
                str(TIP_SCRIPTS / "user_profile.py"),
                "add",
                "--scope",
                "user",
                "--bucket",
                "static",
                "--id",
                "two-mode",
                "--text",
                "Two-mode responses",
                "--rule",
                "Offer bullet scan and ASCII sensing",
            ],
            env=env,
            check=True,
            capture_output=True,
        )
        subprocess.run(
            [
                sys.executable,
                str(TIP_SCRIPTS / "remember.py"),
                "--project-dir",
                str(proj_dir),
                "--topic",
                "tdd-scar",
                "--memory-type",
                "procedural",
                "--emotion",
                "pride",
                "--valence",
                "2",
                "--summary",
                "Boot recall survived /compact",
                "--why",
                "Preserve attention anchor",
                "--intensity",
                "5",
            ],
            env=env,
            check=True,
            capture_output=True,
        )

        boot_res = subprocess.run(
            [sys.executable, str(TIP_SCRIPTS / "recall.py"), "--project-dir", str(proj_dir), "--boot", "--limit", "5"],
            env=env,
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertIn("Two-mode responses", boot_res.stdout)
        self.assertIn("Boot recall survived /compact", boot_res.stdout)

        subprocess.run(
            [sys.executable, str(TIP_SCRIPTS / "user_profile.py"), "remove", "--scope", "user", "--id", "two-mode"],
            env=env,
            check=True,
            capture_output=True,
        )
        boot_after = subprocess.run(
            [sys.executable, str(TIP_SCRIPTS / "recall.py"), "--project-dir", str(proj_dir), "--boot", "--limit", "5"],
            env=env,
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertNotIn("Two-mode responses", boot_after.stdout)

        # Storage profile dispute lowers accuracy < 75% and enters re_strategize state.
        import storage_profile  # noqa: E402
        import storage_analyzer  # noqa: E402
        import storage_scan  # noqa: E402

        prof_path = self.managing_dir / "storage_profile.json"
        updated = storage_profile.apply_profile_action("dispute", "dominant-media-type", path=prof_path)
        self.assertEqual(updated["feedback_score"]["strategy_state"], "re_strategize")
        self.assertLess(updated["feedback_score"]["accuracy_pct"], 75.0)
        self.assertTrue(any("wp-includes/" in rec and "dist/" in rec for rec in updated["strategy_recommendations"]))

        # WP core and dist/ safety checks in both storage_analyzer and storage_scan.
        scan_root = self.root / "workspace-scan"
        wp_dist = scan_root / "wp-site" / "wp-includes" / "js" / "dist"
        app_dist = scan_root / "web-app" / "dist"
        downloads = scan_root / "Downloads"
        desktop = scan_root / "Desktop"
        for d in (wp_dist, app_dist, downloads, desktop):
            d.mkdir(parents=True, exist_ok=True)

        wp_blob = b"W" * 8192
        user_blob = b"U" * 8192
        (wp_dist / "blocks.min.js").write_bytes(wp_blob)
        (app_dist / "blocks.min.js").write_bytes(wp_blob)
        (downloads / "hero_photo.jpg").write_bytes(user_blob)
        (desktop / "hero_photo_copy.jpg").write_bytes(user_blob)

        # Patch storage_analyzer.PROFILE_PATH during analysis so test writes only inside temp HOME.
        orig_sa_prof = storage_analyzer.PROFILE_PATH
        storage_analyzer.PROFILE_PATH = prof_path
        try:
            analysis = storage_analyzer.run_storage_analysis(roots=[str(scan_root)], min_size_mb=0.001, save=False)
        finally:
            storage_analyzer.PROFILE_PATH = orig_sa_prof

        dup_paths = [f["path"] for g in analysis["duplicates"] for f in g["files"]]
        self.assertTrue(any(p.endswith("hero_photo.jpg") for p in dup_paths))
        self.assertFalse(any("wp-includes" in p or "/dist/" in p for p in dup_paths))

        # WordPress wp-includes/js/dist must never be flagged as reclaimable `dist/`.
        reclaim = storage_scan.scan_reclaimable_folders(scan_root, min_mb=0)
        reclaim_paths = [str(item["path"]) for item in reclaim]
        self.assertFalse(any("wp-includes" in p for p in reclaim_paths))

    def test_v4_05_reader_rollup_and_progressive_ai_search(self) -> None:
        """V4-05: Sub-agents roll up under parent FTS5 and AI Search falls back deterministically."""
        env = self._isolated_env()

        # Synthetic Antigravity conversation_summaries.db + brain/ transcripts inside isolated HOME.
        agy_cli_dir = self.home_dir / ".gemini" / "antigravity-cli"
        brain_dir = agy_cli_dir / "brain"
        parent_id = "conv-parent-001"
        child_id = "conv-child-002"
        (brain_dir / parent_id / ".system_generated" / "logs").mkdir(parents=True, exist_ok=True)
        (brain_dir / child_id / ".system_generated" / "logs").mkdir(parents=True, exist_ok=True)

        summaries_db = agy_cli_dir / "conversation_summaries.db"
        with sqlite3.connect(str(summaries_db)) as conn:
            conn.execute(
                """
                CREATE TABLE conversation_summaries (
                    conversation_id TEXT PRIMARY KEY,
                    title TEXT,
                    preview TEXT,
                    workspace_uris TEXT,
                    parent_conversation_id TEXT,
                    agent_name TEXT,
                    non_top_level INTEGER
                )
                """
            )
            conn.execute(
                "INSERT INTO conversation_summaries VALUES (?, ?, ?, ?, ?, ?, ?)",
                (parent_id, "Checkout Validation Fix", "Cleaned currency validation", "[]", "", "default", 0),
            )
            conn.execute(
                "INSERT INTO conversation_summaries VALUES (?, ?, ?, ?, ?, ?, ?)",
                (child_id, "Subagent worker", "Deep token check", "[]", parent_id, "clean-code-craftsman", 1),
            )

        (brain_dir / parent_id / ".system_generated" / "logs" / "transcript.jsonl").write_text(
            "\n".join(
                [
                    json.dumps(
                        {
                            "timestamp": "2026-12-26T09:00:00+05:30",
                            "role": "user",
                            "content": "<USER_SETTINGS_CHANGE>ignore</USER_SETTINGS_CHANGE>Fix checkout validation rules",
                        }
                    ),
                    json.dumps(
                        {
                            "timestamp": "2026-12-26T09:01:00+05:30",
                            "role": "assistant",
                            "content": "Validated currency rounding on the server.",
                            "agent": "default",
                        }
                    ),
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        (brain_dir / child_id / ".system_generated" / "logs" / "transcript.jsonl").write_text(
            "\n".join(
                [
                    json.dumps(
                        {
                            "timestamp": "2026-12-26T09:00:30+05:30",
                            "role": "user",
                            "content": "Inspect hiddenSubagentTokenXYZ edge case",
                        }
                    ),
                    json.dumps(
                        {
                            "timestamp": "2026-12-26T09:00:45+05:30",
                            "role": "assistant",
                            "content": "Found hiddenSubagentTokenXYZ edge guard in validator.",
                            "agent": "clean-code-craftsman",
                        }
                    ),
                ]
            )
            + "\n",
            encoding="utf-8",
        )

        probe = """
import json
import conversation_archiver as ca
import ai_search
import device_ai

ca.scan_antigravity_dir()
res_all = ca.query_conversations(q="")
res_sub = ca.query_conversations(q="hiddenSubagentTokenXYZ")
detail = ca.get_conversation_detail("agy_conv-parent-001")

# Disabled setting must surface explicit disabled reason even on conversational prompt.
device_ai.save_device_ai_profile({
    "assessment": {"tier_label": "Camp Stove", "cooking_badge": "Camp Stove"},
    "preferences": {
        "daily_token_budget": 15000,
        "ai_search": {"enabled": False, "provider": "auto", "token_budget": 450},
    },
    "runtimes": {"ollama_models": []},
})
disabled_out = ai_search.translate_natural_search(
    "conversations",
    "show checkout bugs before yesterday",
    context={"projects": [], "topics": []},
)

# Exhausted daily token budget with BYOK enabled falls back cleanly to Spice Rack.
device_ai.save_device_ai_profile({
    "assessment": {"tier_label": "Camp Stove", "cooking_badge": "Camp Stove"},
    "preferences": {
        "allow_cloud_byok": True,
        "daily_token_budget": 100,
        "ai_search": {"enabled": True, "provider": "cloud", "cloud_provider": "groq", "token_budget": 50},
    },
    "runtimes": {"ollama_models": []},
})
device_ai.save_byok_key("groq", "gsk_test_dummy_1234567890", enable_cloud=True)
ai_search.record_daily_usage(80)
budget_out = ai_search.translate_natural_search(
    "conversations",
    "show checkout bugs before yesterday",
    context={"projects": [], "topics": []},
)

print(json.dumps({
    "top_ids": [c["id"] for c in res_all["items"]],
    "sub_hits": [c["id"] for c in res_sub["items"]],
    "child_count": detail["ai_audit"]["spawned_subagents"],
    "first_prompt": detail["turns"][0]["user_prompt"],
    "disabled": disabled_out,
    "budget": budget_out,
}))
"""
        run_res = subprocess.run([sys.executable, "-c", probe], env=env, capture_output=True, text=True, check=True)
        out = json.loads(run_res.stdout)

        self.assertEqual(out["top_ids"], ["agy_conv-parent-001"])
        self.assertEqual(out["sub_hits"], ["agy_conv-parent-001"])
        self.assertEqual(out["child_count"], 1)
        self.assertNotIn("USER_SETTINGS_CHANGE", out["first_prompt"])
        self.assertIn("Fix checkout validation rules", out["first_prompt"])

        self.assertEqual(out["disabled"]["engine_used"], "spice_rack_fts5")
        self.assertEqual(out["disabled"]["fallback_reason"], "AI Search disabled in Settings")
        self.assertEqual(out["budget"]["engine_used"], "spice_rack_fts5")
        self.assertIn("Daily token budget reached", out["budget"]["fallback_reason"])
        self.assertTrue(len(out["budget"]["why_matched"]) >= 1)

    def test_v4_06_ar06_unified_crash_safe_quarantine_and_restore(self) -> None:
        """AR-06: Both storage modules use one crash-safe intent journal and collision-safe restore."""
        import shutil as std_shutil  # noqa: E402
        import storage_analyzer  # noqa: E402
        import storage_scan  # noqa: E402

        trash_root = self.managing_dir / "trash"
        work_dir = self.root / "quarantine-work"
        work_dir.mkdir(parents=True, exist_ok=True)

        # 1. Folder quarantine via storage_scan.quarantine_paths now writes unified manifest.json.
        stale_nm = work_dir / "old-app" / "node_modules"
        stale_nm.mkdir(parents=True, exist_ok=True)
        (stale_nm / "pkg.js").write_text("console.log('stale');\n", encoding="utf-8")

        orig_scan_trash = storage_scan.TRASH_ROOT
        storage_scan.TRASH_ROOT = trash_root
        try:
            moved_dirs = storage_scan.quarantine_paths([str(stale_nm)])
            self.assertEqual(len(moved_dirs), 1)
            dir_batch = Path(moved_dirs[0]["to"]).parent
            self.assertTrue((dir_batch / "manifest.json").exists())

            # 2. Simulate crash mid-batch on item #2 via storage_analyzer.quarantine_files.
            f1 = work_dir / "clip_one.mp4"
            f2 = work_dir / "clip_two.mp4"
            f1.write_bytes(b"ORIGINAL_CLIP_ONE")
            f2.write_bytes(b"ORIGINAL_CLIP_TWO")

            real_move = std_shutil.move
            calls = {"n": 0}

            def flaky_move(src: str, dst: str, *args, **kwargs):
                calls["n"] += 1
                if calls["n"] == 2:
                    raise RuntimeError("Simulated mid-batch crash")
                return real_move(src, dst, *args, **kwargs)

            storage_scan.shutil.move = flaky_move
            try:
                with self.assertRaises(RuntimeError):
                    storage_analyzer.quarantine_files([str(f1), str(f2)], trash_root=trash_root)
            finally:
                storage_scan.shutil.move = real_move

            # Journal must exist BEFORE/DURING failure and reflect partial state cleanly.
            batches = storage_scan.list_quarantine_batches(trash_root=trash_root)
            incomplete = [b for b in batches if b["status"] in ("in_progress", "partial")]
            self.assertEqual(len(incomplete), 1)
            partial_dir = Path(incomplete[0]["batch_dir"])
            reconciled = storage_scan.recover_interrupted_batch(partial_dir)
            self.assertEqual(reconciled["status"], "partial")
            self.assertFalse(f1.exists())
            self.assertTrue(f2.exists())

            # 3. Create newer replacement at f1 before restore -> restore must NOT clobber newer file.
            f1.write_bytes(b"NEWER_EDITED_CLIP_ONE")
            restored = storage_scan.restore_quarantine_batch(str(partial_dir), trash_root=trash_root, conflict_policy="rename")
            self.assertEqual(restored["restored_count"], 1)
            self.assertEqual(restored["collision_count"], 1)
            self.assertEqual(f1.read_bytes(), b"NEWER_EDITED_CLIP_ONE")
            restored_copy = Path(restored["restored"][0]["restored_to"])
            self.assertTrue(restored_copy.exists())
            self.assertEqual(restored_copy.read_bytes(), b"ORIGINAL_CLIP_ONE")
            self.assertNotEqual(restored_copy.resolve(), f1.resolve())

            # 4. Verify live HTTP quarantine -> list batches -> collision-safe restore + traversal block.
            dl_dir = self.home_dir / "Downloads"
            dl_dir.mkdir(parents=True, exist_ok=True)
            clip = dl_dir / "http_demo.txt"
            clip.write_text("HTTP_QUARANTINE_PAYLOAD", encoding="utf-8")

            port = self._free_port()
            proc = subprocess.Popen(
                [sys.executable, str(TMP_SCRIPTS / "serve_dashboard.py"), "--port", str(port)],
                env=self._isolated_env(),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                text=True,
            )
            try:
                ready = False
                for _ in range(40):
                    try:
                        hc = http.client.HTTPConnection("127.0.0.1", port, timeout=1.0)
                        hc.request("GET", "/api/health")
                        hr = hc.getresponse()
                        hr.read()
                        hc.close()
                        if hr.status == 200:
                            ready = True
                            break
                    except OSError:
                        time.sleep(0.1)
                self.assertTrue(ready)

                headers = {
                    "Host": f"127.0.0.1:{port}",
                    "Origin": f"http://127.0.0.1:{port}",
                    "Content-Type": "application/json",
                }
                # Authorize Downloads root via /api/storage/scan first (AR-01 fail-closed path policy).
                ana_body = json.dumps({"roots": [str(dl_dir)], "min_size_mb": 0.001}).encode("utf-8")
                c = http.client.HTTPConnection("127.0.0.1", port, timeout=2.0)
                c.request("POST", "/api/storage/scan", body=ana_body, headers={**headers, "Content-Length": str(len(ana_body))})
                ar = c.getresponse()
                ar.read()
                c.close()
                self.assertEqual(ar.status, 200)

                q_body = json.dumps({"paths": [str(clip)]}).encode("utf-8")
                c = http.client.HTTPConnection("127.0.0.1", port, timeout=2.0)
                c.request("POST", "/api/storage/quarantine", body=q_body, headers={**headers, "Content-Length": str(len(q_body))})
                r = c.getresponse()
                q_res = json.loads(r.read().decode("utf-8"))
                c.close()
                self.assertEqual(r.status, 200)
                batch_id = q_res["batch_id"]
                self.assertFalse(clip.exists())

                c = http.client.HTTPConnection("127.0.0.1", port, timeout=2.0)
                c.request("GET", "/api/storage/quarantine/batches")
                r = c.getresponse()
                batches_res = json.loads(r.read().decode("utf-8"))
                c.close()
                self.assertEqual(r.status, 200)
                self.assertTrue(any(b["batch_id"] == batch_id for b in batches_res["batches"]))

                # Traversal attempt must be rejected with 403.
                bad_body = json.dumps({"batch_id": "../secret"}).encode("utf-8")
                c = http.client.HTTPConnection("127.0.0.1", port, timeout=2.0)
                c.request("POST", "/api/storage/restore", body=bad_body, headers={**headers, "Content-Length": str(len(bad_body))})
                r = c.getresponse()
                r.read()
                c.close()
                self.assertEqual(r.status, 403)

                # Valid restore brings payload back.
                ok_body = json.dumps({"batch_id": batch_id, "conflict_policy": "rename"}).encode("utf-8")
                c = http.client.HTTPConnection("127.0.0.1", port, timeout=2.0)
                c.request("POST", "/api/storage/restore", body=ok_body, headers={**headers, "Content-Length": str(len(ok_body))})
                r = c.getresponse()
                rest_res = json.loads(r.read().decode("utf-8"))
                c.close()
                self.assertEqual(r.status, 200)
                self.assertEqual(rest_res["restored_count"], 1)
                self.assertEqual(clip.read_text(encoding="utf-8"), "HTTP_QUARANTINE_PAYLOAD")
            finally:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=5)
        finally:
            storage_scan.TRASH_ROOT = orig_scan_trash

    def test_v4_06_ar07_incremental_live_save_and_staged_snapshot_freshness(self) -> None:
        """AR-07: Single-project live edits avoid full rebuilds; staged offline publish restores freshness."""
        env = self._isolated_env()
        alpha_dir = self.root / "proj-alpha"
        beta_dir = self.root / "proj-beta"
        alpha_dir.mkdir(parents=True, exist_ok=True)
        beta_dir.mkdir(parents=True, exist_ok=True)

        with projects_db.connect_projects_db(self.projects_db_path) as conn:
            conn.execute(
                """
                INSERT INTO projects (slug, name, path, purpose, timeline_target, share_tier, approved_by_user, updated_at)
                VALUES
                  ('proj-alpha', 'Project Alpha', ?, 'Alpha goal', '2026-12-30', 'private', 1, '2026-12-26T00:00:00Z'),
                  ('proj-beta',  'Project Beta',  ?, 'Beta goal',  '2026-12-31', 'private', 1, '2026-12-26T00:00:00Z')
                """,
                (str(alpha_dir), str(beta_dir)),
            )
            conn.execute(
                """
                INSERT INTO project_milestones (id, project_slug, title, due_date, matched_benefit, status)
                VALUES
                  (21, 'proj-alpha', 'Alpha Ship Gate', '2026-12-29', 'Fast check', 'planned'),
                  (22, 'proj-beta',  'Beta Ship Gate',  '2026-12-30', 'Clean build', 'planned')
                """
            )

        # Initial staged offline publish must succeed and report fresh state.
        pub_probe = """
import json
import build_dashboard as bd
res = bd.publish_offline_snapshot()
fresh = bd.get_snapshot_freshness()
print(json.dumps({"pub": res, "fresh": fresh}))
"""
        pub_run = subprocess.run([sys.executable, "-c", pub_probe], env=env, capture_output=True, text=True, check=True)
        pub_out = json.loads(pub_run.stdout)
        self.assertEqual(pub_out["fresh"]["state"], "fresh")
        self.assertFalse(pub_out["fresh"]["dirty_after_live_edit"])

        beta_html = self.managing_dir / "projects" / "proj-beta.html"
        storage_html = self.managing_dir / "storage.html"
        conv_html = self.managing_dir / "conversations.html"
        alpha_html = self.managing_dir / "projects" / "proj-alpha.html"
        dash_html = self.managing_dir / "dashboard.html"

        port = self._free_port()
        proc = subprocess.Popen(
            [sys.executable, str(TMP_SCRIPTS / "serve_dashboard.py"), "--port", str(port)],
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            text=True,
        )
        try:
            ready = False
            for _ in range(40):
                try:
                    hc = http.client.HTTPConnection("127.0.0.1", port, timeout=1.0)
                    hc.request("GET", "/api/health")
                    hr = hc.getresponse()
                    hr.read()
                    hc.close()
                    if hr.status == 200:
                        ready = True
                        break
                except OSError:
                    time.sleep(0.1)
            self.assertTrue(ready)

            before_inodes = {
                "beta": (beta_html.stat().st_ino, beta_html.stat().st_mtime_ns),
                "storage": (storage_html.stat().st_ino, storage_html.stat().st_mtime_ns),
                "conv": (conv_html.stat().st_ino, conv_html.stat().st_mtime_ns),
                "dash": (dash_html.stat().st_ino, dash_html.stat().st_mtime_ns),
            }

            headers = {
                "Host": f"127.0.0.1:{port}",
                "Origin": f"http://127.0.0.1:{port}",
                "Content-Type": "application/json",
            }
            body = json.dumps({"id": 21, "status": "done"}).encode("utf-8")
            c = http.client.HTTPConnection("127.0.0.1", port, timeout=2.0)
            c.request("POST", "/api/milestone/toggle", body=body, headers={**headers, "Content-Length": str(len(body))})
            r = c.getresponse()
            toggle_res = json.loads(r.read().decode("utf-8"))
            c.close()

            self.assertEqual(r.status, 200)
            self.assertEqual(toggle_res.get("rebuilt_scope"), "single_page")
            self.assertEqual(toggle_res.get("project_slug"), "proj-alpha")

            # Alpha page reflects live edit immediately; unrelated pages remain untouched!
            self.assertIn("bg-emerald", alpha_html.read_text(encoding="utf-8"))
            self.assertEqual((beta_html.stat().st_ino, beta_html.stat().st_mtime_ns), before_inodes["beta"])
            self.assertEqual((storage_html.stat().st_ino, storage_html.stat().st_mtime_ns), before_inodes["storage"])
            self.assertEqual((conv_html.stat().st_ino, conv_html.stat().st_mtime_ns), before_inodes["conv"])
            self.assertEqual((dash_html.stat().st_ino, dash_html.stat().st_mtime_ns), before_inodes["dash"])

            # Freshness endpoint reports stale offline snapshot awaiting publish.
            c = http.client.HTTPConnection("127.0.0.1", port, timeout=2.0)
            c.request("GET", "/api/snapshot/status")
            r = c.getresponse()
            status_res = json.loads(r.read().decode("utf-8"))
            c.close()
            self.assertEqual(r.status, 200)
            self.assertEqual(status_res["snapshot"]["state"], "stale")
            self.assertTrue(status_res["snapshot"]["dirty_after_live_edit"])

            # Explicit offline snapshot publish updates all pages cleanly & marks fresh again.
            c = http.client.HTTPConnection("127.0.0.1", port, timeout=3.0)
            c.request("POST", "/api/snapshot/publish", body=b"{}", headers={**headers, "Content-Length": "2"})
            r = c.getresponse()
            pub_http = json.loads(r.read().decode("utf-8"))
            c.close()
            self.assertEqual(r.status, 200)
            self.assertEqual(pub_http["snapshot"]["state"], "fresh")
            self.assertFalse(pub_http["snapshot"]["dirty_after_live_edit"])
            self.assertIn("1/1 steps", dash_html.read_text(encoding="utf-8"))
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5)

    def test_v4_07_behavioral_ci_contract(self) -> None:
        """V4-07: Main CI workflow enforces both sync parity and behavioral test suite."""
        workflow_path = REPO_ROOT / ".github" / "workflows" / "verify-sync.yml"
        self.assertTrue(workflow_path.exists(), "verify-sync.yml must exist")
        wf_text = workflow_path.read_text(encoding="utf-8")
        self.assertIn("branches: [ main ]", wf_text)
        self.assertIn("pip install --quiet jinja2", wf_text)
        self.assertIn("npm test", wf_text)
        self.assertIn("git diff --check", wf_text)


if __name__ == "__main__":
    unittest.main()
