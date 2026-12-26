---
id: TIP-TMP-VERSION-PLAN
title: "CharNithi · TIP × TMP version plan"
authority: project-version-planning
updated: "2026-12-26"
timezone: Asia/Kolkata
owner: project-owner
scope: [trustable-intelligent-partner, trustable-managing-partner, partner-core]
current: v5-lifecycle-integrated
stable_baseline: v4-stable
next_action: evaluate-v5-release
stable_signoff: accepted
reviewed_main: "0ad2b0969c0e68014fad3cc6bf98580d026944bb"
v5_branch: feature/v5-lifecycle
v5_checkpoint: "9b2d006"
v5_merge: integrated-locally
program: TIP-TMP-RC1
tags: [vision, faith, duty, version-history, references, release-planning, acceptance, ssot]
---

# CharNithi · TIP × TMP version plan

**Single source of truth for the partner project** · 26 December 2026

**v4 stable** · The accepted baseline is `0ad2b09`. v5 lifecycle management is integrated locally. Release acceptance remains open.

[Vision and faith](#original-vision-and-faith) · [Version history](#why-each-version-exists) · [v4 acceptance](#v4-acceptance) · [v5 handoff](#v5-handoff) · [Roadmap](#where-the-larger-roadmap-fits) · [Updating this plan](#how-to-maintain-this-record)

## Original vision and faith

The [project mission](../../engineering/collaboration/trustable-managing-partner/README.md#join-the-mission) puts it simply. **“Build AI partners people can actually trust.”**

The founder described the relationship in the second brainstorming session.

> intelligence is the foundation for managing. management has operational responsibilities, intelligence has harmonious integration responsibility

The following is a synthesis of that vision and the faith behind it, drawn from the discussions and the [partner philosophy](02-partner-philosophy.md).

A person should be able to put work down, return years later and still understand what mattered, what went wrong and why a decision made sense at the time. They should also be free to change their mind. A good partner remembers enough to help, admits what it cannot verify and gives the person room to think before acting.

Trust grows when people can inspect a recommendation, correct a misunderstanding, decline a suggestion and recover from mistakes. The practical test is what happens when the AI is wrong, the human is tired, the network is unavailable or a tool changes hands.

| Responsibility | Promise to the person using the system |
|---|---|
| Human | Own the knowledge, define authority and decide whose interests a representative may act for. Consent to remember something does not imply consent to share it. |
| Trustable Intelligent Partner (TIP) | Remember permitted context, distinguish observation from inference, connect present work to the person's reasons and explain uncertainty. |
| Trustable Managing Partner (TMP) | Turn commitments into feasible work, surface conflicts, manage the workspace and act within the approved scope. |
| Partner Core, target design | Keep one authoritative project record, enforce policy, preserve evidence and support recovery. Its current lifecycle prototype covers only part of this role. |

**Example.** Someone wants Wednesday free before a Friday demo. TMP calculates the hours available. TIP remembers the audience cared most about the import workflow and asks whether that still holds. The human chooses what to defer. TMP verifies the revised plan. The reason for keeping Wednesday free can stay private. If the write failed, both partners must say so.

### Principles that survive every version

1. **Duty comes first.** Report incomplete work, mistakes and skipped checks promptly. Distinguish preparing a message, sending it and confirming delivery.
2. **Protect attention.** Retrieve the smallest useful context. Explain unfamiliar choices in plain language and try another example when asked.
3. **Respect human agency.** User-led, shared and AI-led describe initiative. Permissions define executable actions. Confidence, familiarity and urgency grant no additional authority.
4. **Remember with permission.** Keep facts linked to sources and dates. Preserve corrections. Let people control inference, archival, disclosure and deletion.
5. **Keep the partners useful independently.** Local work should remain possible without a paid model or active connection. Connect services progressively with informed consent.
6. **Make change recoverable.** Share repeated rules, preserve evidence, verify outcomes and measure claims before publishing them. Keep the implementation understandable to the next human maintainer.

## Reading the version labels

| Label | Meaning | Evidence and status |
|---|---|---|
| v1–v3 | Historical generations of the partner design | Reconstructed from Git. TIP and TMP evolved in parallel. No simultaneous pair of release tags is implied. |
| v4-alpha | Attention, curation, conversation reading and progressive search | Historical implementation through `5680733`, followed by the closure work below. |
| v4 stable | Owner-accepted baseline for existing functionality | DEC-040 · `0ad2b09`, including AR-06, AR-07 and the HTTP timeout fixes. |
| v5 | Progressive lifecycle management and shared infrastructure | DEC-041 · Integrated `9b2d006` on local main from `99fe171`. See the [lifecycle guide](v5-lifecycle.md). |
| TIP-TMP-RC1 | Planning identifier for the broader upgrade program | No evidence assigns the entire eight-phase program to v4. Future phase allocations remain open. |
| agent-skills 1.4.0 | Version of the surrounding [skills catalog](../../package.json) | Independent of partner generations and the v5 Python package version. |

## Why each version exists

The dates below are development dates. Commit references establish what entered the repository. The founder's account supplies the motivation. Book and design credits identify influences, without claiming that an author endorsed this project.

### v1 · Remember what mattered and tell the truth

**20 December 2026** · TIP `25a7927`, memory compatibility `cd07766`, TMP `c6817c6`

**The experience.** After context compaction, an agent could lose a hard-won lesson and ask the human to repeat it. A live-event workflow also exposed the cost of confusing an intended action with a completed one. Personal reasons for meeting a deadline could slip into a professional update.

**The response.** TIP stored local episodes, guardrails, project motivations and source references. Boot recall reintroduced selected context after `/compact`. The skill distinguished episodic, semantic, procedural, working, short-term and long-term memory. TMP gave projects and storage their own operational home through a static dashboard and dry-run scans.

**Influences.** The [original TIP skill](https://github.com/charles-prof/agent-skills/blob/25a7927/engineering/collaboration/trustable-intelligent-partner/SKILL.md) credits **Dale Carnegie**. The connection to [*How to Win Friends and Influence People*](https://www.simonandschuster.com/books/How-to-Win-Friends-and-Influence-People/Dale-Carnegie/Dale-Carnegie-Books/9781982171452/) is the habit of understanding what the other person genuinely wants. A deadline reminder should serve that person's reasons without applying pressure. The project also drew on Superpowers verification, agent-memory-systems and npkill-style cleanup.

The [sleep and unwinding analogy](../../engineering/collaboration/trustable-intelligent-partner/README.md) explains why working context can shrink while lessons survive. The six labels are the project's working taxonomy. The familiar 45,000-to-300-token comparison illustrates a ratio. It has no verified end-to-end benchmark here.

**What drove v2.** Once memory persists, who may write a fact, who may see it and when does it stop being true?

### v2 · Govern memory and make work manageable

**20–21 December 2026** · TIP `8a50dd3`, TMP `e1c8c39`, `7e3cd41`, `bdc0c83`, `6a70c86`

**The experience.** An outage can reveal a new kind of risk. Letting every observation silently create a permanent category makes a growing knowledge base hard to trust. Static reports also gave people no direct way to adjust a milestone or compare files before cleanup.

**The response.** TIP added governed facts, human review of proposed categories, dated relationships, slippage analysis, cross-host setup and a separate consolidation cycle. TMP added local write mode, milestone editors, a timeline, effort and weekend controls, Kanban and visual storage analysis.

**Influences.** The [v2 graph source](https://github.com/charles-prof/agent-skills/blob/8a50dd3/engineering/collaboration/trustable-intelligent-partner/scripts/temporal_graph.py) explicitly credits Graphiti-style relationships. SQLite records when a relationship applies. [Zep's two timelines](https://help.getzep.com/v4/facts) also distinguish when the system learned it. That fuller distinction remains a target. The [TMP guide](../../engineering/collaboration/trustable-managing-partner/README.md) credits Adobe Lightroom for keyboard curation and side-by-side comparison, WizTree for largest-first exploration, and Laravel-style comments and SOLID principles for readability.

**What drove v3.** Useful facts could be hard to find by exact words alone. Rigid delegation also made ordinary, reversible work awkward.

### v3 · Find related knowledge and exercise restraint

**21 December 2026** · TIP `6e6ab69`, `77e4f07`

**The experience.** A person may remember the consequences of an incident without remembering its wording. They may also trust a partner to coordinate a reversible documentation edit while reserving deployments and destructive changes for explicit review.

**The response.** [Hybrid search](../../engineering/collaboration/trustable-intelligent-partner/scripts/temporal_graph.py) combines SQLite FTS5, local token-vector cosine similarity and bounded graph traversal. The [agent policy](../../engineering/collaboration/trustable-intelligent-partner/agents/trustable-intelligent-partner.md) and installer introduced restrained delegation, strict and Git-aware preferences, and plain-language explanations for refusals. Host enforcement still needs evidence.

**Research credit.** Gordon V. Cormack, Charles L. A. Clarke and Stefan Büttcher, [*Reciprocal Rank Fusion Outperforms Condorcet and Individual Rank Learning Methods*](https://cormack.uwaterloo.ca/cormack/cormacksigir09-rrf.pdf), SIGIR 2009. The project adapts the idea by combining ranked keyword and cosine results with a graph-distance contribution. Local token similarity has limits when two descriptions share no useful vocabulary.

**What drove v4.** Better retrieval still leaves a human to interpret noise, recognize a risky impulse and correct an AI's mistaken assumption.

### v4-alpha · Protect attention and make correction easy

**21–26 December 2026** · Bridge `5d46fdf`, curation `d21d9ad`, reader `673997a`, search brief `842d1c4`, planning `130dcdb`, hardening `5680733`

| Friction | Design response | Basis and evidence |
|---|---|---|
| Repeating preferences after every restart | Separate durable preferences from changing project context. Suggest sensitive changes and allow correction. | [Supermemory profiles](https://supermemory.ai/blog/ais-next-big-thing-personalization-and-super-memory/) inspired the local [profile bridge](../../engineering/collaboration/trustable-intelligent-partner/scripts/user_profile.py). |
| A hurried or tired person may react before considering consequences | Pause at consequential decisions. Ask what is reversible and what requires fresh consent. | **Shane Parrish**, [*Clear Thinking: Turning Ordinary Moments into Extraordinary Results*](https://fs.blog/clear/). The installed TIP README credits the four defaults of emotion, ego, social pressure and inertia. This credit was absent from main's README at review. The intended React vs. Respond behavior still requires verification. |
| One presentation cannot serve every moment | Quick Scan uses bullets for coverage. Quick Sensing uses a dependency diagram, timeline or Eisenhower matrix for tradeoffs. | [TIP reading modes](../../engineering/collaboration/trustable-intelligent-partner/README.md). The same verified facts should survive the change of format. |
| Generated build artifacts overwhelmed personal-file curation | Separate rebuildable folders from human review. Protect WordPress core and let users dispute inferred habits. | [Storage feedback loop](../../engineering/collaboration/trustable-managing-partner/DEVELOPER_GUIDE.md). A dispute should change the next recommendation. |
| Subagent activity obscured the human conversation | Group child activity under the initiating conversation, preserve searchable details and share the dashboard shell. | [Conversation archiver](../../engineering/collaboration/trustable-managing-partner/scripts/conversation_archiver.py). Counts from one private corpus are unsuitable as universal acceptance thresholds. |
| Hardware, connectivity and AI budgets differ | Keep manual filters and local retrieval available. Add optional, budget-aware interpretation and explain matches. | **Herry Makker**, [Spaces Homes](https://www.herrymakker.com/work/spaces-homes), credited in the [search brief](../../TODO.md). The [spice rack and camp stove](../../engineering/collaboration/trustable-intelligent-partner/references/onboarding-eli5.md) explain tool selection and device constraints. |
| A successful sync check gave too little evidence about privacy and data integrity | Add HTTP checks, narrower agent defaults, audience filters, safer JSON rendering and migration regression tests. | [Architecture review and OWASP references](01-architecture-review.md) and [current regression suite](../../tests/test_owasp_and_partner_security.py). The suite exercises selected controls. Formal compliance assessment remains outside its scope. |

## v4 acceptance

**DEC-040 · 26 December 2026.** The owner agreed to graduate v4 and proceed step by step. The baseline includes AR-01 through AR-07. The broader RC1 roadmap and v5 merge have separate decisions.

| ID | Acceptance criterion | Current disposition |
|---|---|---|
| V4-01 · Migration | Reconcile two same-title milestones with different dates, unrelated colliding IDs, parent links and a repeat import. Account for every source row and preserve edits. | **Verified in `test_partner_v4_closure.py`.** `projects_db.py` uses `legacy_source_map` + `(project_slug, title, due_date)` fallback; preserves edits on repeat runs. |
| V4-02 · Authority | Install in a disposable host. Prove an allowed project read works and an unauthorized write or delegation fails. Compare stored policy and effective tools. | **CLI installation and policy checks passed.** Effective permissions across live hosts still need verification. `governed_brain.py` supports prefix `ns:*` patterns (`read:projects` allowed; `write:code` / `*` / unknown agent denied). |
| V4-03 · Privacy and HTTP | Exercise permitted and denied dashboard actions, selected file scope, private parent and child combinations, recall, graph results and all rendered pages. | **Verified in `test_partner_v4_closure.py` + `test_owasp_and_partner_security.py`.** `temporal_graph.py` now blocks private-parent leaks (`_filter_mentor_safe_triplets`); live loopback HTTP + OWASP checks pass. |
| V4-04 · Attention and curation | Show corrected preferences after compaction, a consequential-action pause, consistent reading modes, protected core folders and behavior after a dispute. | **Profile and curation checks passed.** Live compaction, consequential-action pauses and reading-mode parity still need verification. User profile persists across `recall.py --boot`, storage dispute triggers `re_strategize` (`<75%`), `wp-includes/` & `dist/` stay protected. |
| V4-05 · Reader and AI search | With synthetic parent and child sessions, verify grouping and child retrieval. Test disabled AI, offline fallback, exhausted budget, consent and explanations. | **Verified in `test_partner_v4_closure.py`.** Sub-agents roll up under parent FTS5; `ai_search.py` emits `AI Search disabled in Settings`, falls back on budget/offline with `"why_matched"` chips. |
| V4-06 · Storage and publishing | Test interrupted quarantine recovery, restore collisions, single-edit rebuild cost and snapshot freshness. Record which AR-06/07 work must land and which can be deferred with rationale. | **Verified in `test_partner_v4_closure.py` (`AR-06` + `AR-07` complete).** Unified crash-safe quarantine journal & collision-safe restore; single-page live edits keep unrelated pages untouched until explicit staged offline snapshot publish (`snapshot_meta.json` freshness UI). |
| V4-07 · Release proof | Repeated clean checkouts, synchronized mirrors, behavioral CI, recovery evidence, revision and owner decision. | Two independent clean local checkouts of `0ad2b09` passed `npm test` including mirror verification and 15 tests (6 security and integrity, 9 closure). Both working trees stayed clean. The CI workflow runs the suite. Hosted CI status remains unverified here. |

**Additional UI evidence.** V4-08 checks JavaScript syntax across four rendered pages and exercises the shared UI in a simulated DOM. Full browser workflows remain open. Keep private histories outside public evidence and publish performance claims only with verified measurements.

## v5 handoff

**Why a lifecycle manager?** The founder's house renovation analogy applies to preserving an occupied home through change. A renovation plan describes structural work. An inventory checks that belongings survive. The owner decides when to proceed. The metaphor explains migration and continuity across versions, without assigning a different utility to each release.

| Decision | Confirmed direction | Actual boundary |
|---|---|---|
| DEC-036 | SQL-first versioned schema changes, framework-managed history, CI drift checks and separate record reconciliation | Evaluate Yoyo, dbmate, Atlas and Alembic. Laravel migrations, Flyway and Liquibase informed the discussion. No framework has been selected. |
| DEC-037 | Local SQLite first, portable data contracts and PostgreSQL when justified | Preserve identities, permissions, consent and history. Profiles ordinarily change configuration. Verify data transfer before claiming portability. |
| DEC-038 | Unified lifecycle services for both partners | One implementation behind CLI, wizard, status panel, automation and TIP guidance. The human controls consequential changes. |
| DEC-039 | Adaptive execution | Run on demand by default. Enable scheduled or background work only for a chosen capability. |

The local branch contains checkpoint `945c6cf` and follow-up `9b2d006`. Its ten lifecycle tests and five existing tests passed together at checkpoint review. It provides managed skill operations, a read-only dashboard panel, opt-in health checks, single-store SQLite snapshots and migration rehearsal on a copy. A passing rehearsal does not authorize a live import, establish one project writer or complete DEC-036.

Inspect the original feature checkpoint and its history.

~~~sh
git show feature/v5-lifecycle:docs/partner/v5-merge.md
git show feature/v5-lifecycle:docs/partner/v5-lifecycle.md
git log --oneline 99fe171..9b2d006
~~~

**Integration rehearsal · 26 December 2026.** A disposable checkout combined `0ad2b09` and `9b2d006` using Node 22 in CI, the TMP package extra and the matching workflow assertion. All 25 tests passed locally, along with `node --check` on `tmp_ui.js` and `git diff --cached --check`.

**DEC-041 · Local integration approved on 26 December 2026.** The review branch combined main `99fe171` with lifecycle `9b2d006`. The dashboard now uses the configured project database for incremental rendering. The HTTP test verifies the rebuilt page. All 25 tests passed with a disposable home, including recovery drills. The installed CLI reported core major 5 and previewed TIP installation without writing partner data. Publication and live data cutover require separate decisions.

## Where the larger roadmap fits

The [execution prompts](05-charnithis-composable-prompts.md) and [implementation roadmap](04-implementation-roadmap.md) describe work packages. Their sequence and estimates do not establish release numbers.

| Work | Planning position |
|---|---|
| A–B · Evidence, permissions and disclosure | Reuse relevant checks for v4 closure. Verify existing work before counting it again. |
| C · Shared core and migration | Coordinate with v5. V4 records legacy milestone mappings. Cross-store reconciliation and the authoritative writer remain open. |
| D · Recovery and dashboard publication | Assess against V4-06. Preferred intervals mean reminders only. |
| E · Memory | Searchable private brainstorming, configurable emotional inference, archival labels, contextual rediscovery and a measured Graphiti comparison. Release allocation open. |
| F–G · Accountability and collaboration | Track facts, consent, represented parties and approved revisions. Reconcile offline proposals and notify authorized stakeholders. Release allocation open. |
| H · Onboarding and release evidence | Adaptive profiles and optional MCP recommendations. Apply relevant release checks to each candidate. |

The [forecast](2026-12-26-upgrade-forecast.md) covers the broader program. Its 400 agent hours and 80 human hours are planning assumptions. Re-estimate the remaining work after scope and evidence review. No v4 deadline or spending ceiling is established by that forecast.

## How to maintain this record

This file owns the partner project's version names, rationale, current priority, release boundaries, acceptance status and handoff. The [brainstorming index](brainstorming/INDEX.md) leads to DEC-001–035 and the reasons behind them. DEC-036–039 above capture the later migration and lifecycle discussion. Keep historical records intact. The [target architecture](03-target-architecture.md) describes proposed design, while Git and verified tests establish what exists.

When an approved decision changes scope, update the header, affected version row and acceptance evidence here together. Link the superseded decision and explain why it changed. Use the next unused decision ID. Other documents should link here for release status. If a prompt conflicts with the approved scope, resolve the discrepancy before acting.

| Date (IST) | Recorded change | Evidence |
|---|---|---|
| 26 Dec 2026 | Established the version plan. v4-alpha remains under review and the v5 checkpoint stays separate. | Main `5680733`, local v5 `9b2d006`, owner discussion and linked records |
| 26 Dec 2026 | DEC-040 supersedes the initial v4 review status. Accepted v4 stable and rehearsed v5 separately. | Main `0ad2b09`, lifecycle `9b2d006`, local verification above and owner direction |
| 26 Dec 2026 | DEC-041 supersedes the v5 merge hold. Integrated the first lifecycle increment locally. | Owner approval, main `99fe171`, feature `9b2d006`, 25 passing tests |
