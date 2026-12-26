"""Lifecycle tests use disposable homes and never invoke installed user skills."""
import io
import json
import os
import shutil
import sqlite3
import tempfile
import unittest
from contextlib import closing, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from partner_core.cli import main, wizard
from partner_core.lifecycle import Lifecycle
from partner_core.releases import NAMES

ROOT = Path(__file__).resolve().parents[1]


class LifecycleTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        env = patch.dict(os.environ, HOME=temp.name, USERPROFILE=temp.name, PARTNER_GLOBAL_DIR="")
        env.start()
        self.addCleanup(env.stop)
        self.core = Lifecycle()
        self.run_task = self.core.run

    def install(self, key):
        self.run_task("install", key, source=ROOT, apply=True)

    def projects(self):
        path = self.core.paths["projects"]
        path.parent.mkdir(parents=True)
        with closing(sqlite3.connect(path)) as db:
            db.executescript("""
                CREATE TABLE projects(slug TEXT PRIMARY KEY);
                CREATE TABLE project_milestones(id INTEGER PRIMARY KEY, project_slug TEXT,
                   title TEXT, FOREIGN KEY(project_slug) REFERENCES projects(slug));
                INSERT INTO projects VALUES('private-demo');
                INSERT INTO project_milestones VALUES(7,'private-demo','Review'),(8,'private-demo','Review');
            """)
        return path

    def test_read_only_and_cli(self):
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(main(["--json", "status"]), 0)
        self.assertEqual(json.loads(out.getvalue())["partners"]["tip"], "absent")
        self.run_task("doctor")
        self.run_task("install", "tip", source=ROOT)
        self.assertFalse(self.run_task("tick", apply=True)["ran"])
        self.assertFalse((self.home / ".agents").exists())

    def test_independent_install_upgrade_rollback_and_uninstall(self):
        self.install("tmp")
        self.install("tip")
        data = self.projects().read_bytes()
        source = self.home / "new"
        relative = Path("engineering/collaboration") / NAMES["tip"]
        shutil.copytree(ROOT / relative, source / relative)
        (source / relative / "SKILL.md").write_text("Updated")
        target = self.core.releases.skills / NAMES["tip"] / "SKILL.md"
        original = target.read_bytes()
        self.run_task("upgrade", "tip", source=source, apply=True)
        self.assertEqual(target.read_text(), "Updated")
        self.run_task("rollback", "tip", apply=True)
        self.assertEqual(target.read_bytes(), original)
        self.run_task("uninstall", "tip", apply=True)
        self.assertFalse(target.exists())
        self.assertEqual(self.core.status()["partners"]["tmp"], "managed")
        self.assertEqual(self.core.paths["projects"].read_bytes(), data)
        self.run_task("rollback", "tip", apply=True)
        self.assertEqual(target.read_bytes(), original)

    def test_tip_first_and_modified_release(self):
        self.install("tip")
        self.assertEqual(self.core.status()["partners"]["tmp"], "absent")
        self.install("tmp")
        path = self.core.releases.skills / NAMES["tip"] / "SKILL.md"
        path.write_text("manual change")
        with self.assertRaises(ValueError):
            self.run_task("upgrade", "tip", source=ROOT, apply=True)
        self.assertEqual(path.read_text(), "manual change")
        self.assertFalse(self.core.status()["ok"])

    def test_failed_activation_restores_old_release(self):
        self.install("tip")
        source = self.home / "new"
        relative = Path("engineering/collaboration") / NAMES["tip"]
        shutil.copytree(ROOT / relative, source / relative)
        (source / relative / "SKILL.md").write_text("updated")
        rename = Path.rename

        def interrupt(path, target):
            if path.name == "new":
                raise OSError("simulated activation failure")
            return rename(path, target)

        with patch.object(Path, "rename", interrupt), self.assertRaises(OSError):
            self.run_task("upgrade", "tip", source=source, apply=True)
        active = self.core.releases.skills / NAMES["tip"]
        self.assertEqual((active / "SKILL.md").read_bytes(), (ROOT / relative / "SKILL.md").read_bytes())

    def test_unmanaged_and_incompatible(self):
        target = self.core.releases.skills / NAMES["tip"]
        target.mkdir(parents=True)
        (target / "private").write_text("user content")
        with self.assertRaises(ValueError):
            self.run_task("uninstall", "tip", apply=True)
        self.assertEqual((target / "private").read_text(), "user content")
        relative = Path("engineering/collaboration") / NAMES["tmp"]
        shutil.copytree(ROOT / relative, self.home / relative)
        (self.home / relative / "partner.json").write_text('{"partner":"tmp","core_major":99}')
        with self.assertRaises(ValueError):
            self.run_task("install", "tmp", source=self.home, apply=True)

    def test_wizard_and_lock(self):
        with patch("builtins.input", side_effect=["schedule", "24", "n"]), redirect_stdout(io.StringIO()):
            self.assertEqual(wizard(self.core)["mode"], "preview")
        self.assertFalse(self.core.state.exists())
        with self.core.locked(), self.assertRaises(sqlite3.OperationalError):
            self.run_task("schedule", hours=24, apply=True)
        self.run_task("schedule", hours=24, apply=True)
        self.assertTrue(self.run_task("tick", apply=True)["ran"])
        self.assertFalse(self.run_task("tick", apply=True)["ran"])
        self.run_task("schedule", hours=0, apply=True)
        self.assertFalse(self.run_task("tick", apply=True)["scheduled"])

    def test_backup_restore_and_audit(self):
        original = self.projects()
        bundle = self.home / "snapshot"
        with closing(sqlite3.connect(original)) as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("INSERT INTO projects VALUES ('fresh')")
            db.commit()
            self.run_task("backup", "projects", bundle=bundle, apply=True)
        with self.assertRaises(ValueError):
            self.run_task("restore", "projects", bundle=bundle, apply=True)
        copy = self.home / "restored.db"
        self.run_task("import", "projects", bundle=bundle, destination=copy, apply=True)
        with closing(sqlite3.connect(copy)) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM projects").fetchone()[0], 2)
        audit = (self.core.state / "events.jsonl").read_text()
        self.assertIn('"failed"', audit)
        self.assertNotIn("private-demo", audit)
        (bundle / "snapshot.db").write_bytes(b"damaged")
        with self.assertRaises(ValueError):
            self.run_task("restore", "projects", bundle=bundle, destination=self.home / "lost", apply=True)
        self.assertFalse((self.home / "lost").exists())

    def test_doctor_checks_default_backup(self):
        self.projects()
        report = self.run_task("backup", "projects", apply=True)
        self.assertEqual(self.run_task("doctor")["latest_local_backup"]["projects"], "verified")
        (Path(report["bundle"]) / "manifest.json").write_text("{}")
        self.assertFalse(self.run_task("doctor")["ok"])

    def test_staged_migration(self):
        self.install("tmp")
        source = self.projects()
        original = source.read_bytes()
        bundle = self.home / "rehearsal"
        self.run_task("migrate", "projects", bundle=bundle, apply=True)
        self.assertEqual(source.read_bytes(), original)
        with closing(sqlite3.connect(bundle / "snapshot.db")) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM project_milestones").fetchone()[0], 2)
            self.assertIn("estimated_hours", {r[1] for r in db.execute("PRAGMA table_info(projects)")})

    def test_future_store_and_broken_database(self):
        path = self.projects()
        with closing(sqlite3.connect(path)) as db:
            db.execute("PRAGMA user_version=99")
        self.assertFalse(self.run_task("doctor")["ok"])
        with self.assertRaises(ValueError):
            self.run_task("export", "projects", bundle=self.home / "new", apply=True)
        with self.assertRaises(ValueError):
            self.install("tmp")
        path.write_bytes(b"invalid")
        self.assertEqual(self.run_task("doctor")["stores"]["projects"], "check-failed")
