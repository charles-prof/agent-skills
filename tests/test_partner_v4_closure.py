#!/usr/bin/env python3
"""V4 Stable Closure Test Suite (V4-01..V4-07).

Exercises every acceptance test in docs/partner/VERSION-PLAN.md against
disposable temporary directories so live ~/.agents/ stores are never touched.
"""

from __future__ import annotations

import io
import os
import subprocess
import sys
import tempfile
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


if __name__ == "__main__":
    unittest.main()
