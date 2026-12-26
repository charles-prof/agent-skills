---
id: RM-20261226-001
title: "TIP × TMP implementation roadmap"
document: 5
date: "2026-12-26"
status: proposed
repository: agent-skills
review_baseline: "842d1c4"
sources: [BS-20261226-001, AR-20261226-001, PP-20261226-001, TA-20261226-001]
skills: [trustable-intelligent-partner, trustable-managing-partner]
tags: [roadmap, agy-cli, security, migration, rollback, testing, onboarding]
accepted_decisions: [DEC-001, DEC-002, DEC-003, DEC-004, DEC-005, DEC-006, DEC-007, DEC-008, DEC-010, DEC-011, DEC-012, DEC-013]
pending_at_initial_draft: [DEC-009, DEC-014, TA-01, TA-02, TA-03, TA-04]
---

# TIP × TMP implementation roadmap

**Document 05 · 26 December 2026 · Proposed for human review**

[Decision register](brainstorming/2026-12-26-0835-IST-tip-tmp-architecture.md#decision-register) · [Architecture review](01-architecture-review.md) · [Partner philosophy](02-partner-philosophy.md) · [Target architecture](03-target-architecture.md)

> **Later decisions.** The pending choices and phase dependencies below reflect the original proposal. See [BS-20261226-002](brainstorming/2026-12-26-0852-IST-partner-core-and-governance.md#what-earlier-documents-now-mean) for the human decisions that supersede them.

The [partner version plan](VERSION-PLAN.md) governs current release scope and acceptance. These phases cover the broader upgrade program.

## Delivery strategy

Start by reproducing the review findings with synthetic data. Protect access to local files and private memory before changing where projects live. Rehearse the migration separately from switching users to the new store. Preserve Trustable Intelligent Partner (TIP) and Trustable Managing Partner (TMP) as independently useful skills throughout.

Each row is one proposed implementation task with its own human checkpoint under DEC-013. Read down the table for the suggested order. The prerequisite column shows which work can continue if a decision is deferred. No phase has started.

| Phase | Outcome | Prerequisites | Review coverage |
|---|---|---|---|
| P00 | Reproducible baseline | Approval to begin | AR-01 through AR-07 |
| P01 | Restricted dashboard and agent access | P00 | AR-01, AR-02, AR-04 |
| P02 | Consistent disclosure rules | P01, audience policy decision | AR-03, TA-03 |
| P03 | Independently installable shared library | P02, packaging decision | TA-01 |
| P04 | Recoverable storage cleanup | P01 | AR-06 |
| P05 | Rehearsed project reconciliation | P03, ownership decision | AR-05, TA-02 |
| P06 | One authoritative project writer | P05, separate cutover approval | AR-05 |
| P07 | Live edits and reliable offline snapshots | P06, publication decision | AR-04, AR-07, TA-04 |
| P08 | Local onboarding and release evidence | P04, P07 | DEC-003, DEC-006, DEC-010 |
| P09 | Optional integration pilot | P08, specific opt-in | DEC-009, DEC-014 |

The core release ends at P08. P04 can proceed while architecture decisions are under review. A decision to revise a proposal should update the affected task and its tests before work resumes.

## Decisions to settle before dependent work

| Pending choice | Recommendation to review | If deferred |
|---|---|---|
| TA-03 · P02 | Require permission for the project, milestone and disclosed fields. | Withhold ambiguous content and report the missing policy decision. |
| TA-01 · P03 | Generate identical versioned library copies from one maintained source for both skills. | Keep existing distribution intact and test the interfaces in isolation. |
| TA-02 · P05 | Use one project store from first installation, with a trusted human command for standalone edits. | Keep each existing store intact. Do not switch writers. |
| TA-04 · P07 | Publish snapshots explicitly and display their age separately from live save status. | Preserve the existing publication workflow. |
| DEC-009 and DEC-014 · P09 | Evaluate one optional MCP connection and separately decide whether named installation profiles help. | Keep the local workflow available without either feature. |

## Working agreement for every phase

- Recheck the relevant finding against the current revision. If behavior has changed, show the evidence and revise the scope. Record the starting revision and existing local changes.
- Edit categorized skill sources. Regenerate the distribution mirror with `npm run sync` after skill changes and inspect the diff for unrelated files. Run `npm run verify` and syntax checks for changed scripts. The current [package test](../../package.json) checks synchronization only.
- Run the phase checks and repeat earlier security and regression checks affected by the change. Use temporary homes, synthetic records and disposable directories. Keep personal data and secrets out of reports.
- Keep Python modules focused and document business constraints. Justify new dependencies by naming the code they replace, installation impact and maintenance burden (DEC-001, DEC-011, DEC-012).
- Report the exact commands, observed results, skipped checks, residual risks and rollback evidence. Stop for human review. Record which phase the human authorizes next. A failed or skipped required check leaves the phase open.

## Phase instructions

### P00 · Establish the baseline

**Work.** Inventory entry points, stores, installed tool defaults and export paths. Build fixtures for TIP alone, TMP alone and both together. Include private and mentor-safe records, two different milestones numbered 7, conflicting deadlines and files with duplicate names.

**Acceptance.** Record an expected and observed result for each AR finding. Preserve working scenarios as regression tests. Mark known failures explicitly. Measure edit latency, unrelated pages written, export duration and fixture size on the same machine. Record the number of runs.

**Rollback.** Discard only the temporary environment and phase-owned test changes. Verify that installed skills and user stores remain untouched.

**Review.** Agree on reproduced findings, baseline measurements and any corrections to the review.

### P01 · Restrict dashboard access and agent authority

**Work.** Enforce local session authorization, request origin and CSRF checks, bounded JSON input and an explicit asset list. Limit previews and moves to approved scan items. Render untrusted content safely. Align installer grants with the effective host restrictions on TIP (DEC-007, DEC-008).

**Acceptance.** Demonstrate a valid edit and scoped memory write. Reject unauthorized requests, an out-of-scope file, a changed link and attempts to edit source through file or command tools. Verify that rejected actions leave fixtures unchanged and markup-like titles display as text.

**Rollback.** Disable affected write, preview or delegation paths if controls fail. Retain safe local read access where verified. Avoid restoring broad grants.

**Review.** Inspect effective permissions and denial evidence before widening access.

### P02 · Apply disclosure policy consistently

**Work.** Implement the agreed audience rules across recall, graph retrieval, briefs and exports. Filter before ranking or traversal. Treat retrieved content as data and separate permission to retain a fact from permission to share it.

**Acceptance.** Under TA-03, a shareable milestone under a private project yields no mentor content. A fully authorized case returns the permitted fields. Check that restricted facts do not surface through related records, logs or cached results after permission changes.

**Rollback.** Suspend affected sharing paths and invalidate derived results that cannot be trusted. Preserve original records and consent history.

**Review.** Compare synthetic inputs with the exact output visible to each audience.

### P03 · Package shared behavior once

**Work.** Extract authorization, validation and database compatibility checks behind small Python interfaces. Keep existing commands usable. Apply the approved packaging approach and extend the [mirror checks](../../scripts/sync_skills.py) to detect distribution drift where needed (DEC-002 through DEC-005).

**Acceptance.** Install each distribution in isolation without the repository checkout, then both in either order. Exercise mixed versions. A read-compatible older client must refuse incompatible writes. A fully incompatible client must leave the store untouched. Repeat P01 and P02.

**Rollback.** Restore the last verified compatible packages together. If no compatible version is available, disable affected access until compatibility is restored.

**Review.** Inspect the installation matrix and evidence that one source owns each shared rule.

### P04 · Make cleanup recoverable

**Work.** Give the scanner and analyzer one quarantine implementation. Show the dry run, confirm selections, record intent before each move and persist the outcome. Keep permanent deletion outside this phase.

**Acceptance.** Interrupt a batch between move and confirmation. Reconcile the journal, restore selected files and directories, and compare contents with originals. Verify that duplicate names and occupied restore destinations never overwrite data.

**Rollback.** Stop further moves, preserve the journal and reconcile each affected path before restoring approved items. Leave unresolved collisions visible for the owner.

**Review.** Inspect the recovery report and confirm every selected item is accounted for.

### P05 · Rehearse reconciliation on copies

**Work.** Implement a dry-run comparison, stable source-to-destination mapping and conflict report. Use disposable stores only. Preserve parent relationships, visibility, legacy motivations and TMP scheduling fields. Keep unresolved personal data protected.

**Acceptance.** Account for each source row as matched, added or unresolved. Preserve both unrelated milestones numbered 7. Show conflicting dates to the owner. After simulated resolution, repeat the import and prove there are no duplicates, lost edits or broader permissions. Restore both original fixtures and verify the old readers.

**Rollback.** Discard staging copies after retaining sanitized results. Confirm original fixtures are unchanged.

**Review.** Approve the reconciliation rules and restoration evidence. This checkpoint covers rehearsal only.

### P06 · Switch project ownership

**Work.** Prepare compatible readers and writers. Before touching live data, obtain separate approval for the specific installation and cutover window. Pause old writers, take consistent backups, verify restoration in isolation and rerun reconciliation against the frozen sources. Stop if conflicts remain or the inputs change.

**Acceptance.** With zero unresolved records, activate the approved store. Confirm one authorized writer, matching dates in TIP and TMP, intact historical reasons and no remaining legacy writes. Verify that removing TMP preserves permitted standalone access. If the store is unavailable, TIP identifies remembered dates as historical.

**Rollback.** Before new writes, restore previous routing and verified backups. After any new write, pause writers and retain both states. Reconcile the newer changes before restoring service. Never replace newer work with an older backup.

**Review.** The data owner checks reconciliation totals, sampled relationships, privacy and current deadlines before normal writes resume.

### P07 · Separate editing and publication

**Work.** Compare the expected revision in the write transaction. Return the saved record and update affected totals. Apply the approved publication model with local assets, safe serialization and staged snapshot replacement (DEC-006).

**Acceptance.** A competing edit must trigger review without losing the first save. Under TA-04, an ordinary edit writes zero unrelated HTML pages. Force an export failure and verify that the previous snapshot opens offline with an empty cache. Show its age and the successful live save separately. Repeat the P00 measurements and report actual differences.

**Rollback.** Restore the last verified viewer and published snapshot. Keep committed project changes. If necessary, pause publication until it can read the current schema safely.

**Review.** Inspect the offline copy, conflict handling and measured edit costs.

### P08 · Verify the local release

**Work.** Explain local capabilities, memory consent and token use during installation. Offer the spice rack example, a different explanation, a demonstration or skip. Preserve a path without personalization or external services.

**Acceptance.** Walk through fresh installs, upgrades, removal and reinstallation in all three partner configurations. Declining personalization must leave no motivation stored. Repeat P01–P07 checks on the release artifacts and show that local work continues offline.

**Rollback.** Restore the compatible installer and prior preferences without reinstating revoked permissions. Preserve user records. Use P06 recovery rules for any affected project data.

**Review.** Decide whether the local release is ready. Publishing or deploying it requires separate authorization.

### P09 · Evaluate optional connections

**Work.** If DEC-009 is approved, choose one relevant MCP capability. Explain access, writes, network use, cost and disconnection before opt-in. Use a simulated provider first. Evaluate profiles only if DEC-014 is independently approved.

**Acceptance.** Compare the same task with and without the adapter. Record custom code, test effort, tool descriptions, returned tokens where observable and failures. Verify denial, disconnection and local fallback. If profiles are included, change profiles without losing records or silently granting permissions.

**Rollback.** Disable the adapter, revoke pilot grants and restore prior preferences. Verify that the P08 workflow still works.

**Review.** Decide whether to retain, revise or drop each option using measured evidence. Keep unmeasured savings labeled as estimates.

## CharNithi's Composable Prompts

Use stable project, phase, milestone and prompt IDs. For each prompt, estimate time and tokens and recommend a model for each environment (Codex, Claude, AGY and open source). Give every milestone, every phase and the full project its own time and token budget. See [DEC-035](brainstorming/2026-12-26-0852-IST-partner-core-and-governance.md#charnithis-composable-prompts) for counting assumptions.

Reconcile this proposed phase list with [the later decisions](brainstorming/2026-12-26-0852-IST-partner-core-and-governance.md#what-earlier-documents-now-mean) before estimating work. Each handoff should identify the authorized phase, approved decisions, evidence from prerequisites, allowed changes, stop conditions and recovery steps. The first proposed task is P00. Implementation begins only after human review.
