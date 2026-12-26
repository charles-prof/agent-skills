"""Private, single-store SQLite snapshots. Never overwrite an existing store."""
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
from contextlib import closing
from pathlib import Path

from . import CORE_MAJOR

TABLES = {
    "registry": ("projects", "slug"),
    "projects": ("project_milestones", "project_slug"),
    "conversations": ("conversations", "id"),
    "episodes": ("episodes", "id"),
}


def locations(project=None):
    root = Path.home() / ".agents"
    tip = Path(os.environ.get("PARTNER_GLOBAL_DIR") or root / "partner").expanduser()
    tmp = root / "managing-partner"
    paths = {"registry": tip / "registry.db", "projects": tmp / "projects.db",
             "conversations": tmp / "archives/conversations.db"}
    if project:
        paths["episodes"] = project / ".agents/memory/episodes.db"
    return paths


def inspect_store(path: Path, key: str, *, copy_to=None) -> dict:
    if path.is_symlink() or not path.is_file() or not path.stat().st_size:
        raise ValueError(f"Missing, empty or linked {key} store")
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version != 0:
            raise ValueError(f"Unrecognized {key} schema version {version}")
        table, column = TABLES[key]
        # Some installations use registry.db for governance or graph data alone.
        names = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if key != "registry" or table in names:
            if table not in names or column not in {r[1] for r in db.execute(f"PRAGMA table_info({table})")}:
                raise ValueError(f"Unexpected {key} schema")
        elif not names.intersection({"temporal_triplets", "agent_policies", "partner_preferences"}):
            raise ValueError("Unknown registry schema")
        if db.execute("PRAGMA quick_check").fetchone() != ("ok",):
            raise ValueError(f"Integrity check failed for {key}")
        if db.execute("PRAGMA foreign_key_check").fetchone():
            raise ValueError(f"Broken references in {key}")
        if copy_to:
            with closing(sqlite3.connect(copy_to)) as out:
                db.backup(out)
                out.execute("PRAGMA journal_mode=DELETE")
        return {"schema": version, "integrity": "ok"}


def checksum(path):
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def check_bundle(bundle: Path, key: str) -> Path:
    data = bundle / "snapshot.db"
    manifest = bundle / "manifest.json"
    if bundle.is_symlink() or manifest.is_symlink() or data.is_symlink():
        raise ValueError("Linked backup rejected")
    meta = json.loads(manifest.read_text())
    if meta != {"core_major": CORE_MAJOR, "store": key, "sha256": checksum(data)}:
        raise ValueError("Invalid snapshot version, store or checksum")
    inspect_store(data, key)
    return data


def snapshot(path, key, bundle, apply, migration_script=None):
    """Prepare and verify the entire directory before making it visible."""
    if bundle.exists() or bundle.is_symlink():
        raise ValueError("Choose a new output directory")
    inspect_store(path, key)
    if apply:
        bundle.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with tempfile.TemporaryDirectory(dir=bundle.parent) as temp:
            staged = Path(temp) / "bundle"
            staged.mkdir(mode=0o700)
            data = staged / "snapshot.db"
            inspect_store(path, key, copy_to=data)
            if migration_script:
                rehearse_projects(data, migration_script, Path(temp))
            data.chmod(0o600)
            manifest = staged / "manifest.json"
            manifest.write_text(json.dumps({"core_major": CORE_MAJOR, "store": key,
                                            "sha256": checksum(data)}))
            manifest.chmod(0o600)
            check_bundle(staged, key)
            staged.rename(bundle)
    return {"store": key, "bundle": str(bundle), "verified": apply}


def rehearse_projects(data, script, temp):
    """Reuse TMP's additive schema initializer on a copy. Never run legacy import."""
    db = temp / ".agents/managing-partner/projects.db"
    db.parent.mkdir(parents=True)
    data.rename(db)

    def counts():
        with closing(sqlite3.connect(db)) as conn:
            return tuple(conn.execute(f"SELECT count(*) FROM {name}").fetchone()[0]
                         for name in ("projects", "project_milestones"))

    before = counts()
    result = subprocess.run([sys.executable, "-I", str(script), "init"], cwd=temp,
                            env={**os.environ, "HOME": str(temp), "USERPROFILE": str(temp)},
                            capture_output=True, timeout=60)
    if result.returncode or counts() != before:
        raise ValueError("Staged schema initialization failed verification")
    inspect_store(db, "projects", copy_to=data)


def recover(path, key, bundle, apply):
    """Create a verified database only at an unused location, even on a race."""
    data = check_bundle(bundle, key)
    for suffix in ("", "-wal", "-shm", "-journal"):
        if os.path.lexists(str(path) + suffix):
            raise ValueError("Destination or sidecar exists. Restore to an empty location.")
    if apply:
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with tempfile.TemporaryDirectory(dir=path.parent) as temp:
            staged = Path(temp) / "restore.db"
            inspect_store(data, key, copy_to=staged)
            staged.chmod(0o600)
            inspect_store(staged, key)
            os.link(staged, path)
    return {"store": key, "target": str(path), "restored": apply}
