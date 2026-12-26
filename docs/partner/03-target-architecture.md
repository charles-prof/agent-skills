---
id: TA-20261226-001
title: "TIP × TMP target architecture"
document: 4
date: "2026-12-26"
status: proposed
repository: agent-skills
baseline: "842d1c4"
sources: [BS-20261226-001, AR-20261226-001, PP-20261226-001]
skills: [trustable-intelligent-partner, trustable-managing-partner]
tags: [architecture, python, sqlite, ownership, migration, authorization, dashboard, offline, mcp]
accepted_decisions: [DEC-001, DEC-002, DEC-003, DEC-004, DEC-005, DEC-006, DEC-007, DEC-008, DEC-010, DEC-011, DEC-012, DEC-013]
proposed_decisions: [DEC-009, DEC-014]
---

# TIP × TMP target architecture

**Document 04 · 26 December 2026 · Proposed for human review**

[Decision register](brainstorming/2026-12-26-0835-IST-tip-tmp-architecture.md#decision-register) · [Architecture review](01-architecture-review.md) · [Partner philosophy](02-partner-philosophy.md)

## The design in one minute

When a person moves a deadline in Trustable Managing Partner (TMP), Trustable Intelligent Partner (TIP) should use the new date in its next answer. TIP can still explain why the original deadline mattered. **Read current commitments from one project store and preserve historical reasoning in memory.**

The accepted direction keeps both skills independently installable, uses a shared Python library with separate stores, limits TIP's writes to approved memory and preserves live and offline dashboards. The proposals below describe how to meet those commitments. They have not been implemented.

| Proposal | Recommendation | Tradeoff |
|---|---|---|
| TA-01 | Bundle one versioned library with each skill. | Standalone installs work offline. Releases must check compatibility. |
| TA-02 | Use the same project store from first installation, even with TIP alone. | Avoid a second registry. A standalone user needs an explicit way to authorize project edits. |
| TA-03 | Check the project, milestone and selected fields before disclosure. | Some previously generated briefs will omit details until permissions are clear. |
| TA-04 | Save interactive edits immediately and publish offline snapshots explicitly. | Faster edits are plausible. A snapshot can be older than the live plan. |

## Component boundaries

```mermaid
flowchart TD
    H[Human] --> T[TIP advice and recall]
    H --> M[TMP dashboard and CLI]
    H --> C[Explicit project commands]
    T --> A[Shared authorization and validation]
    M --> A
    C --> A
    A --> R[Permitted project reads]
    A --> W[Authorized project writes]
    R --> P[(Projects and milestones)]
    W --> P
    A --> I[TIP memory and graph]
    I --> D[(Memory stores)]
    A --> S[TMP storage and archives]
    S --> F[(Archive and recovery records)]
    A -.-> X[Optional MCP adapters]
```

Arrows show calls. The policy check considers the caller and operation on every path. The shared boxes are Python functions loaded by each entry point. Only interactive dashboard mode needs a local HTTP server.

| Owner | Authoritative data | Contract for other consumers |
|---|---|---|
| TMP project module | Project identity, timeline, effort, milestones and their visibility | Return permitted fields plus a revision. Accept a change only from an authorized writer. |
| TIP | Approved memory, motivation, provenance and historical graph facts | Return relevant, permitted excerpts. Label historical dates and link to the project identity. |
| TMP archives and storage | Conversation records, scan selections and recovery manifests | Supply scoped excerpts or approved item references. Keep raw archives out of default recall. |
| Shared library | Rules for validating inputs, checking policy and opening compatible stores | Expose typed operations. Keep SQL and disclosure decisions out of templates and command handlers. |

A current project purpose and a private reason for pursuing it can differ. Keep the operational purpose with the project. Transfer legacy motivation fields to private memory only with consent. Preserve unresolved private data in protected legacy storage during migration.

## TA-01 · Ship the partners independently

The existing [sync script](../../scripts/sync_skills.py) mirrors individual skill directories. A sibling library in a repository checkout may be absent after installation. Maintain one editable Python package outside the skill directories. During release preparation, generate an identical versioned copy inside each categorized skill before running the normal mirror sync. Verify both copies against the package source and fail verification on drift.

Keep the package small. Put project queries and updates in the project module, caller checks in the policy module, audience filtering in the disclosure module and compatibility checks in the database module. TIP retains recall and graph algorithms. TMP retains scheduling, rendering and storage workflows. Keep the current CLI entry points as thin adapters so existing commands remain usable.

Each release declares readable and writable schema versions. Check compatibility before opening a store for changes. If a version supports reads alone, show a read-only state. If even reads are incompatible, identify the required upgrade and leave the store untouched. Test each distribution by itself, then install both in either order and test mixed versions.

## TA-02 · One project store across installation modes

Use TMP's existing [projects.db schema](../../engineering/collaboration/trustable-managing-partner/scripts/projects_db.py#L20) as the starting point. The project module ships with both partners. TMP owns its behavior even when only the library and TIP are installed.

| Installed | Read path | Who can change a project? |
|---|---|---|
| TIP only | TIP reads approved facts from the local project module. | The human invokes an explicit project command. TIP can prepare a suggestion. |
| TMP only | Dashboard and CLI use the same module. | Authorized dashboard and CLI users. |
| Both | TIP and TMP read the same project revision. | The same authorized commands and TMP operations. TIP may request a scoped handoff. |
| TMP removed | TIP continues using the compatible library and retained store. | Explicit human commands remain available. Removal preserves data. |

A human command must run through a trusted entry point that the agent cannot impersonate. Derive identity from the host and verified session. A command-line flag claiming human status grants no authority. Where the host cannot isolate a writer from TIP, disable that write path for the agent and offer the human a reviewable proposal.

### Reconcile existing installations before switching readers

The [legacy importer](../../engineering/collaboration/trustable-managing-partner/scripts/projects_db.py#L89) copies numeric milestone IDs. Two unrelated milestones can both be number 7. An ignored insert can therefore hide missing work (AR-05).

1. **Inventory.** Pause old writers, back up both stores consistently and rehearse restoration on copies. Capture project links, milestones, consent, share tiers and existing TMP scheduling fields.
2. **Compare.** Stage the migration separately. Match projects using the source identity, slug and path. Send disagreements to the owner. Keep both versions visible during review and restrict ambiguous sharing.
3. **Map.** Record each source store, entity type and original key against a stable destination identity. Resolve the parent first. Allocate a distinct ID for an unrelated milestone collision. Reuse the mapping on retries.
4. **Verify.** Account for every source record as matched, added or unresolved. Compare fields, parent links and visibility. Rerun the migration and verify that it introduces no duplicates or lost edits.
5. **Switch.** Require zero unresolved conflicts and human approval. Verify the sources have not changed, activate the staged store and direct all supported readers and writers to it. Retire legacy project writes while preserving historical evidence.
6. **Recover.** Before new writes, restore the prior routing and backups if verification fails. After new writes, pause changes and preserve the newer store for reconciliation before any rollback. Never overwrite post-switch work with an older backup.

If the project store becomes unavailable, TIP may quote a dated observation as historical. It must say that the current date is unknown and avoid creating a substitute writable registry.

## TA-03 · Authorize the action and the audience

Apply the same rules to CLI, dashboard, recall, graph traversal, exports and delegated tools. Enforce effective tool and filesystem limits at the host as well as checking policy in Python. This addresses AR-01 through AR-04.

| Boundary | Decision and failure behavior |
|---|---|
| TIP tools | Permit scoped memory writes. Deny source changes and deployments through file tools or shell access. Check target, operation and scope through the [delegation gate](../../engineering/collaboration/trustable-intelligent-partner/scripts/governed_brain.py#L441). Stop on missing or denied authority. |
| Memory retrieval | Restrict candidates before ranking and traversal. Treat retrieved text as untrusted context. Return only authorized fields with provenance. |
| Mentor brief | Require an approved, mentor-safe project. Include only mentor-safe milestones and audience-approved fields. Exclude private motivations and social rewards by default. Missing permission means omission. |
| Local dashboard | Bind to loopback, authenticate reads and writes, validate request origin and CSRF protection for changes, and enforce JSON type and size limits. Serve only published assets. |
| Storage | Preview only authorized scan items. Recheck actual location and identity before moving selected items. Require a dry run and use reversible quarantine by default. |
| Audit | Record actor, operation, reference, decision and outcome. Keep raw transcripts, credentials and private field values out of logs. |

**Example.** An approved private project contains a mentor-safe milestone. The brief omits both. If the project later becomes mentor-safe, only permitted fields appear. Preparing a draft grants no permission to send it.

For AR-06, use one recovery process for files and directories. Record the intended move durably before touching the item, then record the outcome. On interruption, inspect both locations and reconcile the incomplete entry. Restore without overwriting a newer item. Permanent deletion requires explicit confirmation per folder.

## TA-04 · Separate live edits from offline publication

```mermaid
sequenceDiagram
    participant U as Human
    participant D as TMP dashboard
    participant P as Project module
    participant T as TIP
    U->>D: Change deadline at revision 12
    D->>P: Submit authorized edit with expected revision 12
    alt Revision still current
        P-->>D: Committed revision 13 and updated fields
        D-->>U: Saved, offline copy still at revision 12
        T->>P: Read current permitted deadline
        P-->>T: New date at revision 13
    else Another edit already committed
        P-->>D: Conflict and permitted current values
        D-->>U: Review changes before retrying
    end
```

**Live mode.** Validate and compare the expected revision within the write transaction. Return success only after commit. Update the affected row and dependent totals. A stale edit must leave the newer record intact. Measure latency and confirm that an ordinary edit writes zero unrelated HTML pages (AR-07).

**Offline mode.** Render an authorized, consistent snapshot into a staging directory. Include its generation time and source revisions, local assets and context-safe JSON. Validate the result before publishing it as a unit. If publication fails, retain the last good copy and report the saved live state separately. An offline viewer can see when the copy was made. Only a connected view can compare it with the current store.

A downloaded copy may survive a later permission change. Show the intended audience and included fields before export. Apply current permissions on every new export.

## Optional connections and engineering choices

Keep Python, SQLite, FTS5, Jinja2 and browser JavaScript as the starting point. Adopt a framework only when it removes measurable maintenance work and preserves standalone installation. No migration to a hosted service is required.

MCP adapters and installation profiles remain proposals (DEC-009, DEC-014). Explain relevant tools, data access, costs and disconnection before opt-in. Use the spice rack example from the [brainstorming record](brainstorming/2026-12-26-0835-IST-tip-tmp-architecture.md#installation-wizard-and-mcp) to explain selective tool loading. A disconnected provider should leave local work available. Treat remote results as untrusted input and pass proposed changes through the same authorization and revision checks.

## Evidence required before implementation phases close

| Review finding | Demonstration with synthetic data |
|---|---|
| AR-01, AR-02 | Reject unauthorized file access and changes. Verify effective TIP permissions in an isolated host, including command execution. |
| AR-03, AR-04 | Exercise private and permitted records through recall, graph and brief generation. Open the exported dashboard offline with an empty cache and markup-like titles. |
| AR-05 | Reconcile colliding IDs, preserve parent links, repeat the migration and rehearse rollback. Verify one deadline across both partners. |
| AR-06 | Interrupt a quarantine batch, recover it and restore items safely when names collide. |
| AR-07 | Exercise competing edits and a failed export. Verify live state, last good snapshot and visible freshness separately. |

**Review checkpoint.** Confirm or amend TA-01 through TA-04 before treating them as implementation decisions. The roadmap should sequence these checks with rollback evidence and a human review between AGY CLI phases (DEC-013).
