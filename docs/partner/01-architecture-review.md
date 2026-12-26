---
id: AR-20261226-001
title: "TIP × TMP architecture review"
document: 2
date: "2026-12-26"
status: pending-human-review
repository: agent-skills
revision: "842d1c4"
source_record: BS-20261226-001
skills: [trustable-intelligent-partner, trustable-managing-partner]
tags: [architecture, dry, python, sqlite, migration, dashboard, privacy, owasp, agent-permissions]
decisions: [DEC-001, DEC-002, DEC-003, DEC-004, DEC-005, DEC-006, DEC-007, DEC-008, DEC-009, DEC-011, DEC-012, DEC-013]
---

# TIP × TMP architecture review

**Document 02 · 26 December 2026 · For human review**

[Previous document and decision register](brainstorming/2026-12-26-0835-IST-tip-tmp-architecture.md#decision-register)

## Executive assessment

**Keep Python and preserve both partners.** Trustable Intelligent Partner (TIP) helps people remember why a project matters. Trustable Managing Partner (TMP) tracks the work and presents the dashboard. Today a person can change a deadline in TMP and still hear the previous date from TIP. Both answers can accurately reflect the database each partner reads.

Three changes deserve priority.

1. **Protect local data first.** Restrict dashboard access, installed agent permissions and disclosure of private information before connecting more services.
2. **Establish one writer for each project fact.** Reconcile both databases before switching readers. A successful import count cannot tell us whether every milestone survived.
3. **Separate interactive edits from offline export.** A single status change currently triggers generation of unrelated pages. Keep snapshots available and make their freshness visible.

These priorities are recommendations. The accepted design principles are recorded in BS-20261226-001. The review does not authorize migrations, tool installation or application changes.

## Evidence and limits

Static review of the categorized sources at `842d1c4`. Links point to the reviewed functions and templates. The examples below illustrate possible outcomes. No live dashboard, installed agent, private archive or user database was exercised. Severity depends on host permissions and deployment. This review provides no OWASP certification or performance measurements.

The [package scripts](../../package.json) route `npm test` to `npm run verify`. That [synchronization check](../../scripts/sync_skills.py) passed. It compares the categorized sources with the distribution mirror under `skills/`. Keep the mirror generated. Add separate tests for permissions, migrations and user workflows.

## How the partners work today

~~~text
TIP register / add milestone ──→ registry.db ──→ TIP recall and mentor brief
                                    │
                             explicit legacy import
                                    ↓
TMP dashboard edits ──────────→ projects.db ──→ dashboard generation
                                                       ↓
                                      overview, storage, conversations,
                                      individual project pages
~~~

The arrow between stores represents a one-way copy. After import, either partner can change its own copy. Regenerating HTML reads TMP's state and leaves TIP's registry untouched.

| Responsibility | Evidence in the current implementation | Recommended boundary |
|---|---|---|
| Project facts | [TIP commands](../../engineering/collaboration/trustable-intelligent-partner/scripts/projects.py#L55) and [TMP database](../../engineering/collaboration/trustable-managing-partner/scripts/projects_db.py#L20) both maintain project and milestone records. | TMP owns shared project facts when installed together. TIP reads permitted facts through a shared interface. |
| Advice and recall | [Project anchor](../../engineering/collaboration/trustable-intelligent-partner/scripts/recall.py#L20) reads an approved registry entry by path. | TIP owns memory and advice. Resolve current dates when answering and label historical observations. |
| Agent authority | [Agent declaration](../../engineering/collaboration/trustable-intelligent-partner/agents/trustable-intelligent-partner.md) and [installer defaults](../../engineering/collaboration/trustable-intelligent-partner/scripts/init_partner.py#L189) describe different tool sets. | Apply one permission policy during installation and execution. |
| Dashboard | [Request handler](../../engineering/collaboration/trustable-managing-partner/scripts/serve_dashboard.py#L182) validates, writes SQL and triggers [page generation](../../engineering/collaboration/trustable-managing-partner/scripts/build_dashboard.py#L583). | TMP owns presentation. Reuse project validation and persistence across entry points. |

## P0 · Protect local data and agent boundaries

The code already uses parameterized milestone updates, allowed status values and loopback serving. Preserve these controls. They answer different questions from who may perform an operation and what data that person may see.

### AR-01 · Dashboard requests and files

The [static handler](../../engineering/collaboration/trustable-managing-partner/scripts/serve_dashboard.py#L85) serves from the managing directory using a string prefix check. The [preview handler](../../engineering/collaboration/trustable-managing-partner/scripts/serve_dashboard.py#L164) checks that a resolved file exists. The [quarantine handler](../../engineering/collaboration/trustable-managing-partner/scripts/serve_dashboard.py#L334) forwards a list of paths. These checks do not establish that the user approved the selected files for that operation.

The [JSON reader](../../engineering/collaboration/trustable-managing-partner/scripts/serve_dashboard.py#L77) reads the declared length without an application limit. The reviewed POST entry point lacks a common authorization, origin or cross-site request forgery check.

**Proposed acceptance checks**

- Serve only published assets. Verify that databases, private archives and unapproved files remain inaccessible.
- Authorize each preview and move against approved scan results. Recheck resolved paths at use time. Test changed links and revoked selections with temporary files.
- Reject unauthorized requests, invalid origins, missing request protection, incorrect media types and oversized bodies before any mutation. Confirm valid local edits still work.

### AR-02 · Installed TIP permissions

The agent lists reading, command execution and web search. Installer defaults add writing, editing and subagent invocation. The [policy writer](../../engineering/collaboration/trustable-intelligent-partner/scripts/init_partner.py#L251) assigns wildcard scopes and skills and permits both private and mentor-safe data. Actual access also depends on the host.

**Proposed acceptance check.** In an isolated installation, compare the declared tools, generated configuration and effective host grants. Permit a scoped memory write. Deny source edits through both file tools and commands. Verify that delegation cannot expand the caller's authority. This preserves TIP's memory role under DEC-008.

### AR-03 · Storage consent and disclosure

The [mentor brief](../../engineering/collaboration/trustable-intelligent-partner/scripts/projects.py#L165) selects an approved project and prints its purpose and career outcome. Only the milestone query requires the mentor-safe tier. An approved private project can therefore contribute text to a sharing workflow. [Hybrid search](../../engineering/collaboration/trustable-intelligent-partner/scripts/temporal_graph.py#L451) loads time-valid facts without a caller-specific tier filter at that step.

**Proposed acceptance check.** Use synthetic private and shareable projects, including a private parent with a shareable milestone. Apply caller and purpose checks before retrieval, ranking, graph traversal and export. Verify that restricted fields and relationships stay out of results and generated briefs. Include a permitted case so an empty response cannot pass every test.

### AR-04 · Browser rendering and offline use

[Conversation data](../../engineering/collaboration/trustable-managing-partner/templates/conversations.html#L55) and [storage data](../../engineering/collaboration/trustable-managing-partner/templates/storage.html#L128) enter script elements through the template's safe filter. This bypasses normal escaping. The [base page](../../engineering/collaboration/trustable-managing-partner/templates/base.html#L7) and [project timeline](../../engineering/collaboration/trustable-managing-partner/templates/project.html#L9) also rely on external assets.

**Proposed acceptance check.** Pass structured values to a context-aware serializer such as Jinja's `tojson` and render user text as text. Verify that markup-like titles round-trip unchanged. Open a fresh snapshot with an empty cache and networking disabled. Check layout, timelines and charts without external requests.

## P1 · Remove competing sources of truth

### AR-05 · Reconcile projects and milestones

The [legacy importer](../../engineering/collaboration/trustable-managing-partner/scripts/projects_db.py#L89) uses `INSERT OR IGNORE`. It preserves the source milestone's numeric ID in the destination. The [destination schema](../../engineering/collaboration/trustable-managing-partner/scripts/projects_db.py#L41) makes that ID unique across all projects.

| Synthetic example | Current consequence | Evidence required before switching |
|---|---|---|
| The same project has different target dates in TIP and TMP. | An existing destination row can retain its date. TIP continues reading its own date. | Report the conflict and record the owner's choice. Both readers must then agree. |
| TIP milestone 7 belongs to Atlas. TMP milestone 7 belongs to Birch. | The destination key is already occupied. Import can skip the Atlas milestone even though the work is unrelated. | Preserve both records and their project links. Retain a repeatable source-to-destination mapping. |
| An import runs twice after a dashboard edit. | Skipping an existing key protects the edit but gives no explanation for differing values. | Repeat the import without duplicates, lost edits or silent omissions. |

**Recommended migration rehearsal.** Use disposable copies with known expected records. Inventory projects, milestones, approval flags and share tiers. Classify every source row as matched, added or unresolved. Stop on unresolved conflicts. Compare field values and parent relationships as well as counts. Rehearse restoring both stores and verify that the previous readers still work before proposing a cutover.

DEC-003 requires each partner to remain useful alone. The decision to use separate stores under DEC-005 leaves one question open. Should TIP alone keep a local project registry until TMP joins, or use the same project library and store from first installation? Resolve this before designing migration behavior for install, upgrade and removal.

### AR-06 · Make quarantine reversible across entry points

[The scanner](../../engineering/collaboration/trustable-managing-partner/scripts/storage_scan.py#L196) moves paths and returns a list. [The analyzer](../../engineering/collaboration/trustable-managing-partner/scripts/storage_analyzer.py#L400) accepts files and writes a batch manifest after moves. Both implement timestamped directories, name collision handling and movement. A failure after a move but before recording it can leave an incomplete recovery trail.

**Proposed acceptance check.** Share movement and recovery logic while keeping file and directory permissions explicit. With disposable fixtures, exercise duplicate names, missing entries and interrupted batches. Restore every moved item to its original location without overwriting later changes.

## P2 · Reduce dashboard work

### AR-07 · Separate a saved edit from a published snapshot

A [milestone toggle](../../engineering/collaboration/trustable-managing-partner/scripts/serve_dashboard.py#L193) commits its update before calling [the rebuild helper](../../engineering/collaboration/trustable-managing-partner/scripts/serve_dashboard.py#L50). The helper can return false after the database write succeeds. The user needs to know which state changed.

| Mode | Recommended behavior | How to verify |
|---|---|---|
| Interactive localhost | Return the saved record and refresh affected views and totals. | Edit one milestone, reload and confirm the new state. Count unrelated pages written during the edit. Target zero. |
| Offline snapshot | Export authorized data explicitly and display generation time. | Verify the previous export stays readable after a failed export. Show that a newer live edit is pending publication. |

Measure edit latency, generated file count and export time on the same fixture before and after changes. Report results separately. The brainstorming estimates provide no measured baseline.

## Technology and maintainability

Keep Python for local storage, filesystem operations, scheduling and search. Keep browser interaction in JavaScript and snapshot layout in templates. A switch to Node.js would still require a project owner and a disclosure policy. React or Next.js would still need a way to distinguish saved edits from published snapshots.

Apply DEC-004, DEC-011 and DEC-012 by sharing a small library for repeated policy and data access. Keep modules focused on one responsibility. Document why a privacy or migration rule exists and test it at each entry point. Evaluate a framework only against work it would remove, installation cost and offline compatibility.

Optional MCP connectivity remains a proposal under DEC-009. It could replace some external adapters. It cannot decide which local milestone is authoritative or whether a mentor may see a project.

## Human review checkpoint

Before drafting the target design, confirm the standalone project storage choice in AR-05 and who may resolve conflicts. Review whether explicit publication in AR-07 meets expectations for offline freshness. Preserve both dashboard modes under DEC-006.

For later AGY CLI phases, reference each finding by ID, recheck it against the then-current source and attach a regression test and rollback procedure. Pause for human review between phases under DEC-013.
