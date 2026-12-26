"""One entry point for the CLI, wizard, scheduled runs and local integrations."""
import json
import os
import sqlite3
import shutil
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from . import CORE_MAJOR
from . import stores
from .releases import NAMES, Releases

ACTIONS = ("status", "doctor", "install", "upgrade", "rollback", "uninstall",
           "backup", "export", "restore", "import", "migrate", "schedule", "tick")
ERRORS = (OSError, ValueError, sqlite3.Error, RuntimeError)


def now():
    return datetime.now(timezone.utc)


class Lifecycle:
    def __init__(self, *, skills=None, project=None):
        root = Path.home() / ".agents"
        self.state = root / "partner-core"
        self.releases = Releases(self.state, (skills or root / "skills").absolute())
        self.paths = stores.locations(project)

    def status(self, deep=False):
        """Do not initialize stores, load conversations or expose personal paths."""
        result = {"core_major": CORE_MAJOR, "partners": {}, "stores": {}, "ok": True}
        for key in NAMES:
            try:
                state, _ = self.releases.current(key)
            except ERRORS:
                state = "incompatible"
            result["partners"][key] = state
            if state not in ("managed", "absent"):
                result["ok"] = False
        for key, path in self.paths.items():
            state = "absent"
            if path.exists() or path.is_symlink():
                state = "present"
                if deep:
                    try:
                        stores.inspect_store(path, key)
                        state = "checked"
                    except ERRORS:
                        state = "check-failed"
                        result["ok"] = False
            result["stores"][key] = state
        if deep:
            result["free_bytes"] = shutil.disk_usage(Path.home()).free
            result["latest_local_backup"] = {}
            for key in self.paths:
                candidates = (self.state / "backups").glob(f"{key}-*")
                latest = max(candidates, key=lambda p: p.lstat().st_mtime_ns, default=None)
                status = "unavailable"
                if latest:
                    try:
                        stores.check_bundle(latest, key)
                        status = "verified"
                    except ERRORS:
                        status = "check-failed"
                        result["ok"] = False
                result["latest_local_backup"][key] = status
        result["schedule"] = self.schedule()
        return result

    @contextmanager
    def locked(self):
        # SQLite coordinates independent lifecycle processes and releases on crash.
        self.state.mkdir(parents=True, mode=0o700, exist_ok=True)
        if self.state.is_symlink():
            raise ValueError("Linked state directory rejected")
        lock = sqlite3.connect(self.state / "lock.db", timeout=0)
        try:
            lock.execute("BEGIN IMMEDIATE")
            yield
        finally:
            lock.close()

    def audit(self, run, action, subject, outcome):
        event = {"at": now().isoformat(), "run": run, "action": action,
                 "subject": subject, "outcome": outcome}
        with (self.state / "events.jsonl").open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(event) + "\n")
            stream.flush()
            os.fsync(stream.fileno())

    def schedule(self):
        file = self.state / "schedule.json"
        if not file.exists():
            return {"hours": 0, "last": None}
        config = json.loads(file.read_text())
        if not isinstance(config, dict) or type(config.get("hours")) is not int or config["hours"] < 0:
            raise ValueError("Invalid schedule")
        last = config.get("last")
        if last is not None and (not isinstance(last, str) or not datetime.fromisoformat(last).tzinfo):
            raise ValueError("Invalid last check")
        return {"hours": config["hours"], "last": last}

    @staticmethod
    def due(config):
        last = config["last"]
        return bool(config["hours"]) and (
            not last or (now() - datetime.fromisoformat(last)).total_seconds() >= config["hours"] * 3600
        )

    def save_schedule(self, config):
        temp = self.state / "schedule.tmp"
        temp.write_text(json.dumps(config))
        temp.replace(self.state / "schedule.json")

    def run(self, action, subject=None, *, apply=False, source=None, bundle=None,
            destination=None, hours=None):
        if action not in ACTIONS:
            raise ValueError("Unknown action")
        if action in ("doctor", "status"):
            return self.status(deep=action == "doctor")
        if action in ("install", "upgrade", "rollback", "uninstall"):
            if subject not in NAMES:
                raise ValueError("Select tip or tmp")
        elif action in ("schedule", "tick"):
            subject = "doctor"
        elif subject not in self.paths:
            raise ValueError("Select a configured store. Episodes require --project.")
        if action == "tick":
            # Polling frequently must not fill the audit log with idle checks.
            config = self.schedule()
            if not config["hours"]:
                return {"scheduled": False, "ran": False}
            if not self.due(config):
                return {"due": False, "ran": False}
        options = (action, subject, apply, source, bundle, destination, hours)
        if not apply:
            return {"mode": "preview", **self._execute(*options)}
        with self.locked():
            run = uuid4().hex
            self.audit(run, action, subject, "started")
            try:
                result = self._execute(*options)
            except Exception:
                self.audit(run, action, subject, "failed")
                raise
            self.audit(run, action, subject, "completed" if result.get("ok", True) else "unhealthy")
            return {"mode": "applied", "run": run, **result}

    def _execute(self, action, subject, apply, source, bundle, destination, hours):
        if action == "schedule":
            if type(hours) is not int or hours < 0:
                raise ValueError("Choose a nonnegative interval in hours")
            config = {"hours": hours, "last": None}
            if apply:
                self.save_schedule(config)
            return config
        if action == "tick":
            config = self.schedule()
            due = self.due(config)
            if not due or not apply:
                return {"due": due, "ran": False}
            result = self.status(deep=True)
            config["last"] = now().isoformat()
            self.save_schedule(config)
            return {**result, "schedule": config, "ran": True}
        if subject in NAMES:
            # Do not activate a reader against a corrupt or unknown version.
            # Uninstall must remain available even when a store is damaged.
            if action != "uninstall":
                keys = ("registry", "episodes") if subject == "tip" else ("projects", "conversations")
                for key in keys:
                    path = self.paths.get(key)
                    if path and (path.exists() or path.is_symlink()):
                        stores.inspect_store(path, key)
            return self.releases.change(action, subject, source or Path.cwd(), apply)
        path = self.paths[subject]
        if action in ("restore", "import"):
            if not bundle:
                raise ValueError("Supply a trusted snapshot directory")
            return stores.recover(destination or path, subject, bundle, apply)
        script = None
        if action == "migrate":
            if subject != "projects" or self.releases.current("tmp")[0] != "managed":
                raise ValueError("Staged project migration needs managed TMP")
            script = self.releases.skills / NAMES["tmp"] / "scripts/projects_db.py"
        category = "rehearsals" if script else "backups"
        output = bundle or self.state / category / f"{subject}-{uuid4().hex}"
        return stores.snapshot(path, subject, output, apply, script)
