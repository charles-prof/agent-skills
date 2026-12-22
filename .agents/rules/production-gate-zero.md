---
trigger: model_decision
description: "Invariants for Gate 0 operational reliability: backup-before-mutation with SHA-256 vault, strict local-only stress testing, zero-trust relational/ledger integrity, and immutable financial snapshots with idempotent locks."
---

# Production Gate Zero Invariants

- **Backup-Before-Mutation:** Never run schema changes, migrations, or financial rollouts without a fresh SHA-256 checksummed DB + file snapshot inside gitignored `.backups/`. Never commit raw SQL dumps to Git.
- **Strict Local-Only Stress Testing:** Load and concurrency tests must never target production domains. Enforce a host allowlist (`localhost`, `127.0.0.1`, `::1`, `*.test`) and hard-abort on external/live hosts.
- **Zero-Trust Relational & Ledger Integrity:** Run automated integrity checks to catch orphaned rows, invalid bounds, missing indexes, and ledger mismatches (`SUM(line_items) == header_total`).
- **Immutable Financial Snapshots & Idempotent Locks:** Freeze historical values on finalized financial/payroll runs and enforce strict state transitions (`draft -> finalized -> processing -> paid`) to prevent double-payment.
