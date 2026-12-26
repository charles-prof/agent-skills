---
id: BS-20261226-002
title: "TIP × TMP — Partner Core, memory, stakeholder agreements and composable prompts"
type: brainstorming
status: pending-human-review
discussion_start: "2026-12-26T08:52:10+05:30"
discussion_end: "2026-12-26T09:59:34+05:30"
timezone: Asia/Kolkata
repository: agent-skills
previous: BS-20261226-001
related: [AR-20261226-001, PP-20261226-001, TA-20261226-001, RM-20261226-001]
participants: [Human, AI]
skills: [trustable-intelligent-partner, trustable-managing-partner]
tags: [partner-core, authority, autonomy, privacy, mcp, onboarding, graphiti, temporal-memory, emotional-memory, archival, git, accounting, auditing, reconciliation, consent, stakeholder-agreements, composable-prompts, token-budget, time-budget]
visibility: sanitized
private_records: [BS-20261226-001, BS-20261226-002]
updates: [DEC-003, DEC-004, DEC-005, DEC-006, DEC-009, DEC-013, DEC-014, TA-01, TA-02, TA-03, TA-04]
decisions: [DEC-015, DEC-016, DEC-017, DEC-018, DEC-019, DEC-020, DEC-021, DEC-022, DEC-023, DEC-024, DEC-025, DEC-026, DEC-027, DEC-028, DEC-029, DEC-030, DEC-031, DEC-032, DEC-033, DEC-034, DEC-035]
---

# TIP × TMP brainstorming 02

**26 December 2026 · 08:52–09:59 IST · Human decisions recorded for review**

[Original discussion](2026-12-26-0835-IST-tip-tmp-architecture.md) · [Chronology](#chronology-and-decision-register) · [Agreements](#stakeholders-and-agreements) · [Prompt budgets](#charnithis-composable-prompts)

## What changed

The human chose a **managed shared Partner Core**. A person can install either partner first. Trustable Intelligent Partner (TIP) brings intelligence and keeps recommendations aligned with human intent. Trustable Managing Partner (TMP) manages operations under delegated authority. Partner Core maintains authoritative project records, enforces user-defined business rules and accounts for consequential actions.

The conversation expanded from personal productivity to collaboration. A project manager may act for a client. The system must remember who agreed, whom they represented, which version they saw and what changed afterward. Connected stakeholders should see authorized changes promptly, including the distinction between a proposal and an effective agreement.

The human also made brainstorming a product capability. People should be able to rediscover decisions through time, experience, skills and optional emotional context. Archiving changes a label. Old knowledge can become useful again.

The next prompt collection is **CharNithi's Composable Prompts**. Every prompt needs model recommendations and estimates. Every milestone, phase and project needs its own time and token budget.

**Record scope.** This sanitized record preserves choices and rationale. The private originals preserve the complete user messages and AI answers for both discussions. The second has 43 messages, numbered 01–43. Internal tool output and progress notices are excluded. The final message specifies documentation and planning requirements. No implementation, model selection or budget approval occurred here.

## Chronology and decision register

Times are IST on 26 December. Each pair gives the human message time and AI reply time. The reply often introduced the following question. Question numbers preserve the conversation's numbering. Permanent DEC identifiers continue the [first register](2026-12-26-0835-IST-tip-tmp-architecture.md#decision-register). Selections refer to the options as worded at the time, including the revised Git question.

| Private messages | Human → AI | Question or turning point | Answer and reasoning |
|---|---|---|---|
| 01–02 | 08:52:10 → 08:52:28 | How should we settle open questions? | Pause prompt writing. Use one plain-language example at a time and keep explaining until the human understands. The initial recommendation was to bundle copies. |
| 03–04 | 08:54:59 → 08:55:42 | Q1 · What happens after years of uneven updates? | A bundled copy can drift. A shared dependency can break older consumers. The AI introduced installer-managed compatibility as option D. |
| 05–06 | 09:00:25 → 09:01:14 | Q1 and Q1.1 · D architecture, C coexistence | **DEC-015** Managed shared core. **DEC-016** Standalone partners that grow into a unified ecosystem. TIP harmonizes intent, TMP runs operations. Compatibility and autonomy need separate controls. |
| 07–08 | 09:03:26 → 09:03:56 | Q2 · D, configurable | **DEC-017** Hybrid autonomy. People control who leads and how much action the partners can take. |
| 09–10 | 09:05:54 → 09:06:26 | Q3 · C, foreign key analogy | **DEC-018** Partner Core owns authoritative project records. Relationships preserve consistency. Human business rules govern access. |
| 11–12 | 09:08:00 → 09:08:20 | Q4 · D | **DEC-019** Hierarchical privacy with understandable presets and narrower permissions at lower levels. |
| 13–14 | 09:09:59 → 09:10:22 | Q5 · D with a specific limit on C | **DEC-020** Live dashboard with manual exports. The preferred interval triggers a suggestion only. |
| 15–16 | 09:12:48 → 09:13:08 | Q6 · D | **DEC-021** Recommend relevant MCP capabilities at setup and over time. Reuse existing integrations, explain costs and obtain consent. |
| 17–18 | 09:14:32 → 09:14:53 | Q7 · D | **DEC-022** Adaptive, customizable starting profiles. People can grow or simplify their setup without losing history. |
| 19–20 | 09:16:50 → 09:17:24 | Q8 and Q9 · D plus product capability | **DEC-023** Configurable centralized private archive. **DEC-024** Give every user searchable project brainstorming, including temporal and optional emotional recall. |
| 21–22 | 09:20:52 → 09:21:19 | Q10 · D, room for error | **DEC-025** Label inference so partners can act proportionately under uncertainty and people can correct mistakes. |
| 23–24 | 09:24:24 → 09:25:20 | Q11 · D, explain Graphiti | **DEC-026** Configurable temporal relevance. Preserve historical context and distinguish when something happened from when the system learned it. |
| 25–26 | 09:31:19 → 09:31:43 | Q12 · D | **DEC-027** Evaluate Graphiti progressively against the local implementation before adopting any replacement. |
| 27–28 | 09:34:53 → 09:35:22 | Q13 · D with archive-first correction | **DEC-028** Layered retrieval. Treat ordinary aging as reclassification. Storage pressure need not dictate historical relevance. |
| 29–30 | 09:37:35 → 09:38:08 | Q14 · D, microfilm example | **DEC-029** Resurface relevant experience when skills, technologies, values or constraints change. |
| 31–32 | 09:40:11 → 09:40:34 | Q15 · D | **DEC-030** Reassess on demand, on a schedule or when circumstances change. Let people control interruptions. |
| 33–34 | 09:41:53 → 09:42:34 | Q16 · Who resolves conflicting records? | The human introduced accounting and auditing. The AI separated recording events from verifying authorization and reconciling outcomes. |
| 35–36 | 09:44:49 → 09:45:38 | Q16.1 · D, tailored to stakeholders | **DEC-031** Modular accounting and auditing based on profile, profession and project. **DEC-032** Track represented parties, consent and versioned agreements. Propagate changes to affected stakeholders. |
| 37–38 | 09:48:45 → 09:50:04 | Q16.2 · E, explain through Git | The human recognized a parallel with Git. The AI compared Git storage, database workflows and hybrid collaboration, then restated the options. |
| 39–40 | 09:55:39 → 09:56:06 | Q16.2 · D in the revised question | **DEC-033** Use Git where suitable, structured records for business workflows and progressive local-first collaboration with offline reconciliation. |
| 41–42 | 09:56:47 → 09:57:03 | Q16.3 · D, also settles Q16 | **DEC-034** Resolve conflicts and amendments using dependencies, verified delegation, business rules and intelligent assistance. |
| 43 | 09:59:34 | Documentation first | **DEC-035** Rename the prompt deliverable, support four model environments and plan time and tokens from each prompt through the whole project. |

## What earlier documents now mean

Keep earlier records dated and intact. Use the following changes when reconciling the [review](../01-architecture-review.md), [philosophy](../02-partner-philosophy.md), [architecture](../03-target-architecture.md) and [roadmap](../04-implementation-roadmap.md).

| Earlier reference | Later direction |
|---|---|
| DEC-003, DEC-004, TA-01 | Retain independent installation and shared Python logic. Replace the two bundled copies proposed in TA-01 with a managed common dependency. Evaluate established package tooling first. |
| DEC-005, TA-02, AR-05 | Keep memory and project responsibilities separate. Move project persistence authority from the proposed TMP-owned module to Partner Core. TMP remains operational owner. Preserve reconciliation and recovery requirements. |
| DEC-007, DEC-008, TA-03 | Enforce hierarchical disclosure across all outputs. Human policy caps autonomy. Keep TIP's scoped memory writes and delegation safeguards. |
| DEC-006, TA-04, AR-07 | Retain both dashboard modes. Publish on request and offer reminders. Scheduled generation was explicitly narrowed to reminders. |
| DEC-009, DEC-014, P09 | Hybrid recommendations and adaptive profiles are accepted directions. Specific services, activation and profile defaults still require appropriate choices. |
| DEC-013, P00–P09 | Preserve phased verification and human review. Expand beyond AGY, add budgets and revisit phase boundaries for the added work. The old phase list has no approved estimates. |

## Partner Core over years of use

A restaurant manager can run today's service within the owner's instructions. A strategic advisor understands why the owner made those choices. The shared procedures keep both accountable. If a new record has fields an older application cannot read, granting the manager more authority cannot fix that technical mismatch.

| Situation | Intended behavior |
|---|---|
| Install TIP or TMP first | Install a compatible core and initialize only necessary capabilities. |
| Add the other partner years later | Detect the existing core, check data and package compatibility and preserve preferences. |
| Upgrade one partner while the other lags | Explain conflicts. Offer a compatible upgrade path or keep working versions. Restrict incompatible operations before data changes. |
| Remove a partner or change assistants | Preserve the core when still needed. Keep knowledge and preferences independent of replaceable skill files. Rehearse backup and recovery before migration. |
| TIP unavailable | TMP follows established policy, identifies missing context and refers out-of-scope decisions to the human. |

**Two controls.** The driving analogy separates choosing the route from authorizing the driver to act. User-led, shared and AI-led describe initiative. Low, medium, high and custom describe operational freedom. These labels illustrate configuration. No default level was selected. TIP can recommend changes. Neither partner may silently expand authority.

**Ownership and access.** The human owns the data. Partner Core validates authoritative records and enforces policy. Foreign keys help keep related records consistent within a database. They cannot decide whether a particular person may disclose a field. A private project blocks a mentor-safe child. A shareable project can still contain private milestones and private motivations. Preview the recipient's view before disclosure. Remembering, drafting and sending are separate permissions.

**Dashboard.** Updating an order on a kitchen display should not reprint every order sheet. Show live changes and the age of offline copies separately. At the chosen interval, offer generate now, remind later, skip or change frequency. An ignored reminder produces no snapshot.

**Installation.** Essential, Connected and Advanced are starting profiles. Ask about goals, background and privacy with a skip path. Explain capabilities at the person's level. Revisit recommendations only as configured. The spice rack analogy applies to MCP tools and memory alike. Retrieve what the task needs. Before connecting anything, explain permissions, network use, costs, likely token impact and disconnection. Discovery and recommendation confer no authority to activate a service.

## A searchable history for every project

The diary and published book analogy separates private original exchanges from sanitized material suitable for a repository. A user can choose a local archive location, change it through verified migration or disable it. Apply consent before retaining personal context. Keep secrets out of records, summaries and indexes.

1. Capture authorized source material with project identity, timestamps and provenance.
2. Extract decisions, alternatives, objections, outcomes and reasons. Link them to the original and subsequent corrections. Offer human review.
3. Search confirmed decisions first, then supporting reasoning, related events and authorized original exchanges as needed. Identify when the original is unavailable.
4. Let people review, correct, export, reclassify or delete their information. Apply permissions again at retrieval. Explain how withdrawal affects derived records and indexes.

### Emotion, uncertainty and time

A person working late might be tired, excited or simply in a different time zone. A recorded late session is an observation. Exhaustion is an inference unless the person says so. The human valued labeling because it leaves room for error during autonomous work.

| Dimension | Examples discussed |
|---|---|
| Emotional capture | Disabled, explicit statements only, suggested labels with confirmation, or automatic inference with prior consent. Off by default was recommended. |
| Provenance | Human-stated, human-confirmed, AI-inferred, system-observed, human-corrected. Retain source and applicable time. |
| Current standing | A correction or superseding decision changes current guidance. Historical searches can still explain earlier behavior where retention permits. |
| Permitted use | Independently control retrieval, communication style, workload and scheduling recommendations. Confidence never increases permission. |
| Search dimensions | Temporal, emotional, episodic, factual, procedural, motivational, decisional and relational. Reuse existing memory structures where appropriate. |

**Two timelines.** On 15 June a person reports that weekend work ended on 1 April. A historical query about April should distinguish the actual change from what the partner knew in April. This also helps audit autonomous recommendations. The discussion referenced [Zep's fact timestamps](https://help.getzep.com/v4/facts) and TIP's [local graph implementation](../../../engineering/collaboration/trustable-intelligent-partner/scripts/temporal_graph.py). A listed backend name does not establish a working Graphiti integration.

**Evaluation before adoption.** Explain Graphiti in plain language. Compare current SQLite, FTS5, local similarity and graph traversal against a candidate on the same synthetic histories. Check dated recall, corrections, contradictory evidence, privacy, offline operation, tokens, storage, latency, installation, maintenance and duplicated code. Demonstrate migration and rollback before replacement. No winner or savings percentage was established.

### Archive and rediscovery

Active, dormant, archived and deep archived were proposed as labels controlling routine retrieval. Pinned, sensitive, corrected and superseded describe independent properties. Aging alone should not trigger deletion or require moving a file. Respect explicit deletion, retention limits and revoked consent. Monitor storage and offer compression, relocation or backup reminders where authorized.

Opening a project after four years can bring up a brief, past decisions, lessons and unfinished milestones. Reading them leaves the archive label intact unless a permitted reclassification follows. An old emotional state carries its historical date.

The human cited microfilm and renewed interest in older techniques. A new preservation requirement may make a once-rejected technique worth evaluating. Changes in skills, cost, security constraints, values or previous failures may do the same. Verify the current evidence. Offer a review when relevant, on a preferred interval or on demand, with digest and quiet options. Explain what changed and why the original reasoning may still hold.

## Stakeholders and agreements

### Accounting and auditing

Accounting captures movements, balances and resource consumption. Auditing asks who authorized the event, which rule applied and whether the result can be verified. Reconciliation compares expected and actual outcomes.

A student might track study hours. A developer might track model usage, API costs and deployments. A freelancer might reconcile billable hours and client scope. A construction project might require design approvals and budget authority. One person may have several roles. Configure each project separately and let the person review suggested settings.

A baseline journal, audit trail and reconciliation were proposed alongside configurable time, token, storage and resource accounting. Formal financial bookkeeping is a distinct optional capability. Evaluate existing accounting tools before building financial ledgers. Distinguish estimates, observed values and unavailable data.

A consequential event should identify the actor, represented party, authority and scope, prior and proposed values, applicable policy, evidence reference, time, result and recovery options. Keep sensitive evidence behind permission checks. Preserve authorized correction history and prevent silent rewriting. Where accountability is mandatory, pause consequential operations if the audit cannot be recorded.

### Agreement changes in practice

A **fact** records an observation. A **proposal** requests a change. **Consent** permits a specified use. An **agreement** binds the approved version within verified authority. **Execution** records what actually happened. Delivery of a notification, acknowledgement and approval are separate events.

For example, a wedding order grows from 500 guests to 750. The original budget was ₹2,50,000 with ₹50,000 advanced. Guest count affects supplies, staffing, transport, cost, payment and delivery feasibility. Menu and venue approvals can stand if unaffected and the agreement permits it. The example supplies no revised price.

~~~text
Propose a change against the current version
  → TIP explains context and dependencies
  → TMP calculates operational effects
  → Partner Core checks authority and required approvals
  → Authorized parties review the same amendment
  → Apply when approved and effective
  → Notify, reconcile and preserve the prior version
~~~

A project manager acting for a client needs verifiable authority for that operation. Record who agreed for whom, when, under what delegation, to which version and when it takes effect. Reassess affected approvals if the proposal changes. Keep the current agreement visible until the amendment takes effect. Promptly reflect proposals, decisions and effective changes in each authorized connected view. Queue permitted updates for offline participants and track delivery failures.

| Conflict | Response discussed |
|---|---|
| Exact duplicates or harmless formatting | Reconcile automatically within authorized rules and keep evidence. |
| Two different milestones with the same numeric ID | Preserve both identities and parent links. |
| Human correction versus inferred preference | Prefer the correction for current guidance. |
| Private and shareable classifications disagree | Restrict disclosure pending resolution. |
| Client and developer propose different deadlines | Show both proposals, capacity and alternatives. Obtain the required decision. |
| Conflicting memories | Preserve provenance and uncertainty where permitted. A newer timestamp alone cannot settle the dispute. |

### What Git contributes

Like authors working on separate book revisions, stakeholders can propose changes independently. A branch illustrates an alternative, a diff shows consequences, a pull request illustrates review, a merge incorporates an approved revision and a revert suggests a compensating change. Pull-request approval rules belong to the collaboration layer.

Use actual Git for suitable artifacts and structured database workflows for business records. A project participant should receive only permitted data and history. Avoid cloning private archives to every stakeholder. Evaluate existing synchronization technology first. A transactional change journal was suggested as a starting point. Full event sourcing remains an option for domains that justify reconstruction costs.

| Collaboration level | Intended scope |
|---|---|
| Personal | One person works locally with their chosen partners. |
| Connected | External tools retain authority over designated records. |
| Collaborative | A shared service coordinates approved state and stakeholder notifications. |
| Distributed | Authorized local work continues offline. Recheck permissions, versions and conflicts on reconnect. Defer actions requiring live authority. |

These levels describe an incremental direction. They do not promise instantaneous updates to disconnected devices or mandate a particular database vendor.

## CharNithi's Composable Prompts

**DEC-035 · Human instruction at 09:59:34 IST.** Replace the working title “AGY CLI Master Prompt” with **CharNithi's Composable Prompts**. Complete the brainstorming record first. Future prompts must work as reviewable units across the requested environments.

| Planning level | Required information |
|---|---|
| Each prompt | Estimated time and token budget. Recommend a model for each of Codex, Claude, AGY and open-source environments. Document relevant assumptions for each choice. |
| Each milestone | Overall time and token budget covering constituent prompts and milestone verification. |
| Each phase | Overall time and token budget covering milestones and phase-level work. |
| Entire project | Its own end-to-end time and token budget with scope, assumptions and optional work shown separately. |

**Proposed estimation method for later review**

- Assign stable IDs and parent IDs. Record task scope, prerequisites, input context, output, verification, expected retries and confidence. Record model name, version, selection date and rationale for each environment. Include local hardware assumptions for open-source recommendations.
- Estimate input and output tokens separately where possible. Track tool context and repeated calls once. State how cached or reasoning tokens are counted for the selected provider. Use estimates when counters are unavailable and label them.
- For a chosen execution plan, sum selected prompt runs and additional work charged only at that level. Treat the four model recommendations as alternatives unless a workflow explicitly runs more than one. Count repeated executions of a reusable prompt each time.
- Roll up milestone totals to phases and phase totals to the project. Show shared setup, integration, contingency and optional scope explicitly. Avoid adding parent totals back into their own children.
- Show active effort separately from elapsed time. For elapsed estimates, account for parallel work, dependencies, waiting and human approvals. Track actual usage and revise remaining forecasts while retaining the original baseline.

**Illustrative arithmetic only.** Two sequential prompt runs of 8,000 and 12,000 tokens taking 10 and 15 minutes, plus a separate 2,000-token, five-minute check, give a milestone of 22,000 tokens and 30 minutes. A second milestone of 18,000 tokens and 20 minutes gives a sequential phase of 40,000 tokens and 50 minutes. A second phase of 60,000 tokens and 70 minutes gives a project of 100,000 tokens and two hours, assuming no other work or waits. These numbers demonstrate counting only.

## Review handoff

The human selected the directions above. Specific package managers, database vendors, model versions, thresholds, default settings, synchronization protocols and numeric budgets remain unselected. The restaurant, construction, software and memory examples are illustrations.

Before producing executable prompts, reconcile the design and roadmap against this record. Include managed upgrades, consent and delegation, temporal retrieval, Graphiti evaluation, archival controls, audit recovery, stakeholder reconciliation and budget reporting. Keep human checkpoints and rollback evidence. Preserve the earlier documents as historical context when recording revisions.
