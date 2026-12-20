#!/usr/bin/env python3
"""Shared helpers for Trustable Intelligent Partner memory & registry scripts."""

from __future__ import annotations

import os
import re
import sqlite3
from pathlib import Path

EMOTIONS = {
    "frustration": (-2, -1),
    "urgency": (-2, -1),
    "caution": (-1, -1),
    "duty": (-1, 2),
    "trust": (1, 2),
    "delight": (1, 2),
    "pride": (2, 2),
}

MEMORY_TYPES = (
    "episodic",
    "semantic",
    "procedural",
    "working",
    "short-term",
    "long-term",
)

SHARE_TIERS = ("private", "mentor-safe")

BACKENDS = ("sqlite", "postgres", "pinecone")

SECRET_PATTERNS = [
    re.compile(r"(?i)(ftp_pass|password|api_key|secret_key|access_token|private_key)\s*[:=]\s*\S+"),
    re.compile(r"\bsk-[A-Za-z0-9]{16,}\b"),
    re.compile(r"\bghp_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bAIza[0-9A-Za-z\-_]{20,}\b"),
    re.compile(r"-----BEGIN [A-Z ]+ PRIVATE KEY-----"),
]


def contains_secret(text: str) -> bool:
    """Return True if text appears to contain raw credentials or private keys."""
    if not text:
        return False
    return any(pattern.search(text) for pattern in SECRET_PATTERNS)


def ensure_no_secrets(*fields: str) -> None:
    """Raise ValueError if any field contains a suspected secret."""
    for field in fields:
        if contains_secret(field):
            raise ValueError(
                "Refusing to store suspected secret/credential in memory. "
                "Store credentials in .env or secret manager, never in memory logs."
            )


def get_project_root(project_dir: str | None = None) -> Path:
    """Resolve the target project root directory."""
    if project_dir:
        return Path(project_dir).expanduser().resolve()
    return Path.cwd().resolve()


def get_local_memory_dir(project_dir: str | None = None) -> Path:
    """Return <project>/.agents/memory directory, creating it if needed."""
    mem_dir = get_project_root(project_dir) / ".agents" / "memory"
    mem_dir.mkdir(parents=True, exist_ok=True)
    return mem_dir


def get_local_db_path(project_dir: str | None = None) -> Path:
    """Return path to local episodes.db."""
    return get_local_memory_dir(project_dir) / "episodes.db"


def get_global_partner_dir() -> Path:
    """Return ~/.agents/partner directory (outside any project git repo)."""
    override = os.environ.get("PARTNER_GLOBAL_DIR")
    base = Path(override).expanduser() if override else Path.home() / ".agents" / "partner"
    base.mkdir(parents=True, exist_ok=True)
    return base


def get_global_db_path() -> Path:
    """Return path to global registry.db."""
    return get_global_partner_dir() / "registry.db"


def connect_sqlite(db_path: Path) -> sqlite3.Connection:
    """Open SQLite connection with foreign keys and Row factory."""
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn
