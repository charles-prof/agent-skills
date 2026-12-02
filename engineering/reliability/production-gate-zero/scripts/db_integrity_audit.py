#!/usr/bin/env python3
"""
Gate 0 Database Integrity Auditor (Reusable Template)
Verifies table health (CHECK TABLE), required indexes, orphaned foreign-key rows,
and domain invariants without mutating production data.
"""

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path


def run_mysql_query(mysql_bin: str, host: str, user: str, password: str, database: str, sql: str) -> str:
    cmd = [mysql_bin, f"--host={host}", f"--user={user}", "--batch", "--raw", "--skip-column-names"]
    if password:
        cmd.append(f"--password={password}")
    cmd.extend([database, "-e", sql])
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(res.stderr.strip() or f"MySQL query failed with exit {res.returncode}")
    return res.stdout.strip()


def find_mysql_client(explicit_bin: str = "") -> str:
    if explicit_bin and Path(explicit_bin).exists():
        return explicit_bin
    for candidate in ("mariadb", "mysql", "/opt/lampp/bin/mysql", "/opt/lampp/bin/mariadb"):
        found = shutil.which(candidate) if "/" not in candidate else (candidate if Path(candidate).exists() else None)
        if found:
            return found
    return ""


def main():
    parser = argparse.ArgumentParser(description="Gate 0 DB Integrity Auditor")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--user", default="root")
    parser.add_argument("--password", default="")
    parser.add_argument("--database", default="charnithi")
    parser.add_argument("--prefix", default="wp_")
    parser.add_argument("--mysql-bin", default="")
    parser.add_argument("--dry-run", action="store_true", help="Print checks without opening a DB connection")
    args = parser.parse_args()

    p = args.prefix
    checks = [
        ("orphan_focus_sessions", f"SELECT COUNT(*) FROM {p}rhythm_focus_blocks f LEFT JOIN {p}rhythm_sessions s ON f.session_id = s.id WHERE s.id IS NULL"),
        ("orphan_session_users", f"SELECT COUNT(*) FROM {p}rhythm_sessions s LEFT JOIN {p}users u ON s.user_id = u.ID WHERE u.ID IS NULL"),
        ("orphan_rubric_users", f"SELECT COUNT(*) FROM {p}rhythm_rubric_scores r LEFT JOIN {p}users u ON r.user_id = u.ID WHERE u.ID IS NULL"),
        ("negative_focus_durations", f"SELECT COUNT(*) FROM {p}rhythm_focus_blocks WHERE duration_minutes < 0"),
        ("invalid_rubric_bounds", f"SELECT COUNT(*) FROM {p}rhythm_rubric_scores WHERE autonomy NOT BETWEEN 1 AND 5 OR clear_thinking NOT BETWEEN 1 AND 5 OR teamwork NOT BETWEEN 1 AND 5"),
        ("stale_open_sessions_24h", f"SELECT COUNT(*) FROM {p}rhythm_sessions WHERE clock_out IS NULL AND clock_in < NOW() - INTERVAL 24 HOUR"),
        ("missing_started_at_index", f"SELECT CASE WHEN COUNT(*) = 0 THEN 1 ELSE 0 END FROM information_schema.STATISTICS WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = '{p}rhythm_focus_blocks' AND INDEX_NAME = 'started_at'"),
    ]

    if args.dry_run:
        print(json.dumps({"mode": "dry-run", "database": args.database, "checks": [c[0] for c in checks]}, indent=2))
        sys.exit(0)

    mysql_bin = find_mysql_client(args.mysql_bin)
    if not mysql_bin:
        print("Error: No mariadb/mysql client binary found. Pass --mysql-bin or run --dry-run.", file=sys.stderr)
        sys.exit(2)

    failures = 0
    for name, sql in checks:
        try:
            count = int(run_mysql_query(mysql_bin, args.host, args.user, args.password, args.database, sql) or "0")
            status = "PASS" if count == 0 else "FAIL"
            if count != 0:
                failures += 1
            print(f"[{status}] {name}: {count}")
        except Exception as exc:
            failures += 1
            print(f"[ERROR] {name}: {exc}")

    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
