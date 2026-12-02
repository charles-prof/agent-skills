---
name: production-gate-zero
description: >-
  Gate 0 operational reliability runbook for WordPress and transactional web modules.
  Enforces Backup-Before-Mutation, automated database integrity auditing (orphan FKs,
  indexes, constraints, ledger checksums), local-only concurrent stress testing with strict
  production host blocking, and financial idempotency before deploying sensitive modules
  such as project management or payroll.
---

# Gate 0: Operational Reliability & Data Integrity Runbook

Execute this runbook **before** shipping schema migrations, financial modules (payroll, billing, invoicing), or high-write features. Gate 0 ensures every change is reversible, every database invariant is continuously verified, and load testing never touches live customer infrastructure.

---

## 🛑 Non-Negotiable Hard-Gate Rules

1. **Backup-Before-Mutation (Verified Vault):**
   Never run schema changes (`ALTER TABLE`, `dbDelta`), migrations, or financial rollouts without first capturing a fresh, SHA-256 checksummed snapshot of both database and application files inside a gitignored `.backups/` directory. Raw SQL dumps must **never** be committed to Git.
2. **Strict Local-Only Stress Testing:**
   Load and concurrency tests must **never** target production domains. Every stress runner must enforce a strict host allowlist (`localhost`, `127.0.0.1`, `::1`, or `*.test`) and hard-abort on any external/live hostname.
3. **Zero-Trust Relational & Ledger Integrity:**
   Since WordPress/MyISAM/mixed schemas rarely enforce database-level foreign keys cleanly across `wp_users` and custom tables, run automated integrity checks regularly to catch orphaned child rows, invalid value bounds, missing performance indexes, and ledger sum mismatches (`SUM(line_items) == header_total`).
4. **Immutable Financial Snapshots & Idempotent Locks:**
   Once a financial/payroll run is finalized, line items must freeze historical values (`base_pay`, `net_amount`) rather than reading mutable rates later, and payout actions must enforce strict state transitions (`draft -> finalized -> processing -> paid`) to block double-payment under concurrent clicks.

---

## 🏛️ Gate 0 Verification Pillars

### Pillar 1: Backup Vault & Checksum Verification
- Capture database + critical config/plugin/theme snapshots with `sha256` verification.
- Store snapshots strictly inside `.backups/` (listed in `.gitignore`).
- Enforce rolling retention (keep at least the last 7–14 snapshots) and test restore readability on local staging.

### Pillar 2: Regular DB Integrity Auditor (`scripts/db_integrity_audit.py`)
Run on demand before migrations or on a recurring `/schedule` cron:
- **Table Health:** Execute `CHECK TABLE` across custom tables.
- **Orphan Foreign-Key Scan:** Detect child rows whose parent session/project/user no longer exists.
- **Invariant & Bounds Check:** Catch negative durations, out-of-range scores, unclosed stale sessions (`> 24h`), and ledger totals that drift from line items.
- **Index Verification:** Assert query-critical indexes (e.g., `started_at`, `user_id`, `week_start`) exist via `SHOW INDEX`.

### Pillar 3: Local Staging Concurrent Stress Harness (`scripts/local_stress_runner.py`)
- Verify local staging is active (`localhost` / `127.0.0.1`).
- Hammer read and write endpoints concurrently to surface race conditions (e.g., double clock-in, duplicate payroll finalization, slow unindexed range scans).
- Fail the gate if `5xx` errors exceed `0%` or `p95` latency breaches the target budget.

---

## 🚀 Quick Execution Checklist

- [ ] `.backups/` is present in `.gitignore` and verified by pre-commit audit
- [ ] Latest DB + code backup captured with matching SHA-256 manifest
- [ ] `db_integrity_audit.py` passes with `0` orphan rows and `0` missing indexes
- [ ] `local_stress_runner.py` executed against local staging (`localhost`/`127.0.0.1`) with `0` 5xx errors
- [ ] Sensitive admin/accountant capabilities separated from `manage_options` and user habit tracking
