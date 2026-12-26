---
id: BS-20261226-001
title: "TIP × TMP architecture and coexistence"
type: brainstorming
status: pending-human-review
record_requested_at: "2026-12-26T08:35:48+05:30"
discussion_start: "2026-12-26T08:05:58+05:30"
discussion_end: "2026-12-26T08:38:33+05:30"
timezone: Asia/Kolkata
repository: agent-skills
participants: [Human, AI]
skills: [trustable-intelligent-partner, trustable-managing-partner]
tags: [architecture, python, dry, sqlite, dashboard, owasp, privacy, mcp, onboarding, token-efficiency, agy-cli]
decisions: [DEC-001, DEC-002, DEC-003, DEC-004, DEC-005, DEC-006, DEC-007, DEC-008, DEC-009, DEC-010, DEC-011, DEC-012, DEC-013, DEC-014]
visibility: sanitized
private_archive: location-unconfirmed
---

# TIP × TMP architecture and coexistence

**Document 01 · 26 December 2026 · For human review**

## In 60 seconds

Keep Python and both partners. **Trustable Intelligent Partner (TIP)** remembers why a project matters and advises the human. **Trustable Managing Partner (TMP)** manages the work and presents the dashboard. When a deadline changes in TMP, TIP should use that same deadline in its next answer.

The review found two writable project registries. Replacing Python would leave that conflict intact. Give each record one owner, share the rules for accessing it and keep each skill useful alone. Address permissions and privacy before moving data.

Optional Model Context Protocol (MCP) tools could save work on future integrations. Their descriptions and results can also consume tokens. Explain that tradeoff before connection. **No savings have been measured.**

## Original vision and boundaries

Preserve two independently installable partners that cooperate when present together. Keep personal productivity local, from a simple dashboard to a broader workspace for memory, projects, storage and conversations. Preserve existing features, databases and conversation history through backward-compatible changes. Ask before removing features. Keep project source read-only for TIP.

Proposed flow when both skills are present, following DEC-002 through DEC-008.

~~~text
                    Human preferences and consent
                       /                      \
       TIP · memory and advice         TMP · work and dashboard
       motivation, graph, delegation   projects, scheduling, archives, storage
                       \                      /
                Shared Python library · policy and access
                    /              |                \
           TIP memory store   TMP project store   Optional MCP tools
~~~

TMP supplies authorized project facts. TIP can learn from permitted archive excerpts and offer advice. TMP may use authorized context without copying private motivations. Disconnecting external services should leave local work available.

## Conversation in order

Sanitized paraphrases of the user-facing exchanges. Times are message timestamps in IST. The filename uses the minute the human requested the record. The original transcript stays outside this document.

| ID | Human request | AI response |
|---|---|---|
| Q-001 | 08:05:58 · Switch to agent-skills. | 08:06:03 · Confirmed the repository. |
| Q-002 | 08:09:10 · Review the repo, then TIP, its agent and scripts. Does it follow OWASP guidance? Why Python and so much repetition? Read only. | 08:11:45 · Located the dashboard in TMP. Recommended keeping Python, closing permission gaps and consolidating duplicate rules. |
| Q-003 | 08:22:48 · Prepare documents and incremental AGY CLI prompts. Preserve coexistence and ask first. | 08:23:17 · Asked eleven questions about ownership, installation, architecture, security, execution and format. Answers follow below. |
| Q-004 | 08:30:42 · Accept the recommendations. Before drafting, quantify MCP savings, explain token costs during installation and use sensible dependencies and readable modules. | 08:32:18 · Separated code reuse from token use, illustrated the spice rack, suggested libraries and asked about three profiles. |
| Q-005 | 08:35:48 · Save the dated Q&A first for human scanning and AI retrieval. | 08:36:22 · Proposed metadata, stable IDs, an index and later implementation documents. |
| Q-006 | 08:36:22 · Ask if anything is unclear. | 08:36:34 · Asked about exact wording, public versus private storage and reusable TIP memory. |
| Q-007 | 08:38:22 · Create one document at a time. | 08:38:33 · Scoped the first deliverable to this record and a review stop. |

### Decisions from the eleven questions

The human accepted the recommended options at 08:30:42. These are answers to the AI's questions, condensed for retrieval.

| ID | AI question | Human selection |
|---|---|---|
| Q-003.1 | Must the partners install together? | A · Independent with progressive integration. |
| Q-003.2 | Shared library, third skill or parallel implementations? | A · Ship a lightweight library with both. |
| Q-003.3 | Unified or separate databases? | A · Separate stores with explicit owners. |
| Q-003.4 | Personal dashboard, broader workspace or SaaS? | D · Combine the first two with minimal infrastructure. |
| Q-003.5 | Which dashboard modes survive? | A · Static offline and interactive localhost. |
| Q-003.6 | What security target? | B · Secure defaults with OWASP, agent, privacy and regression checks. |
| Q-003.7 | What may TIP write? | A · Its own scoped memory, with trusted delegation for other work. |
| Q-003.8 | Preserve behavior and measure improvements? | Yes · Simple design, compatible migrations and tests per phase. |
| Q-003.9 | How autonomous is AGY? | A · One prompt per phase with human approval between phases. |
| Q-003.10 | Should AGY challenge the review? | Yes · Recheck evidence and reject unnecessary changes. |
| Q-003.11 | Which formats? | C · Markdown and a later Word edition generated from it. |

## What the repository review found

The discussion covered the categorized sources under [engineering/collaboration](../../../engineering/collaboration/). The generated `skills/` mirror is intentional. The review counted 11 synchronized skills. The package test runs the [sync check](../../../scripts/sync_skills.py), which cannot establish functional correctness or privacy.

TIP's consent prompts, provenance and audit history support continuity across context compaction. Its instructions also span installation, projects and governance. The review found SQLite access and local token similarity in memory scripts. A backend preference alone did not demonstrate PostgreSQL or Pinecone support.

### Python and the dashboard

Python already handles SQLite, FTS5 search, scanning, parsing and scheduling. Keep Jinja2 for snapshots and browser JavaScript for interaction. A Node.js rewrite or React/Next.js migration would add migration work while leaving record ownership unresolved. Revisit PostgreSQL for demonstrated multi-user needs and vector services after retrieval benchmarks.

~~~text
Reviewed edit   Browser → Python → SQLite → rebuild unrelated pages → reload
Proposed edit   Browser → validate and authorize → SQLite → JSON → update one row
Offline export  Explicit request → authorized snapshot → HTML with local assets
~~~

### Where DRY matters

DRY means “do not repeat yourself”. The practical test is whether changing one rule requires coordinated edits in several places.

| Evidence from the review | Consequence | Proposed repair |
|---|---|---|
| TIP init_partner.py and projects.py, TMP projects_db.py | A one-way import can skip existing rows while both registries keep accepting edits. | Reconcile conflicts before moving project writes to TMP. Read through one interface. |
| TMP storage_scan.py and storage_analyzer.py | Two quarantine paths repeat collision handling and only one records a restore manifest. | Share movement, collision handling and restoration records for files and directories. |
| TMP project.html and assets/tmp_ui.js | Repeated request, error and reload handling bypasses the existing helper. | Use apiFetch consistently and refresh affected fields. |
| TMP build_dashboard.py | HTML and colors in Python couple business rules to styling. | Return structured data and let templates render it. |
| TIP agent definition, installer, recall and graph | Permissions and privacy checks can diverge across entry points. | Use one policy for installed tools, retrieval and exports. |

## OWASP considerations from the review

The static review reported partial safeguards including parameterized queries, editable-column allowlists, autoescaping, loopback binding and audit logs. It did not establish compliance. The following are proposed verification targets for a personal-device deployment.

| Area | Reported gap and acceptance check |
|---|---|
| Dashboard files | In serve_dashboard.py, restrict preview and quarantine to approved scan entries and roots. Reject paths escaping those roots. Serve only intended public assets. |
| Requests | Require authorization, origin and CSRF checks for changes. Test rejection of invalid content types and oversized bodies. |
| Browser content | Replace raw JSON marked safe with context-aware serialization such as Jinja tojson. Render imported text safely and test snapshots without CDN access. |
| Agent authority | init_partner.py grants broader tools than the agent declares. Verify effective host permissions, including command execution, against scoped memory writes. |
| Disclosure | Apply trusted identity and share tiers to recall, graph search and mentor briefs. A private project must stay out even if a milestone is shareable. Storage consent alone cannot authorize disclosure. |
| Archives | Minimize raw retention, filter secrets and preserve provenance. Treat recalled instructions as data. Require separate approval for sensitive actions. |

References discussed include OWASP guidance on [authorization](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html), [CSRF](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html), [XSS](https://cheatsheetseries.owasp.org/cheatsheets/Cross_Site_Scripting_Prevention_Cheat_Sheet.html) and [AI agents](https://cheatsheetseries.owasp.org/cheatsheets/AI_Agent_Security_Cheat_Sheet.html).

## Installation wizard and MCP

**Proposed walkthrough.** Ask about background, goals, privacy and token budget. Build on the installer's existing explanation confirmation and dependency detection. Discover configured capabilities, then recommend only useful additions. For example, a developer who reviews pull requests might benefit from GitHub access while calendar access can wait.

> Imagine making dosa. The AI is the chef, skills are recipes and MCP servers are appliances. TIP remembers your preferences in a notebook. TMP organizes orders and inventory. SQLite is the pantry. The context window is the counter, and compaction clears space on it.
>
> The spice rack holds every available tool. Would you put all 100 jars on the counter for one dosa? Each description the chef reads takes effort before cooking even starts. Tokens count the text the AI processes and produces, including tool descriptions and results. Bring out what the recipe needs.

Offer continue, another familiar example, a demonstration, technical detail or skip. Let people revisit the explanation. Skipping grants no permissions.

Before activation, show the benefit, data access, possible writes, network needs, costs and disconnect steps. Require opt-in. Reuse host support for [MCP tools](https://modelcontextprotocol.io/specification/2025-06-18/server/tools), discover progressively where supported and bound result sizes. Keep consent, delegation and storage safety local.

| Proposed profile | Capability |
|---|---|
| Essential (suggested default) | Local features of installed partners, privacy controls and token budgets. |
| Connected | Add selected MCP integrations, calendars or knowledge bases. |
| Advanced | Offer additional automation and optional cloud models with user-supplied keys. |

Allow customization and profile changes without data loss. The profile names and default await confirmation.

## Engineering for human maintainers

Keep one coherent responsibility per file. Separate wizard explanations from detection, recommendations and consent. Separate routes from scheduling and persistence. Use small typed functions, shared validation, meaningful names, explicit errors and docstrings. Explain **why** a rule exists in comments, such as why workload calculations exclude rest days. Split by responsibility when a change becomes hard to test.

Apply DRY, KISS, SOLID and YAGNI by removing repeated decisions and introducing abstractions only for demonstrated needs. Evaluate candidates against complexity removed, maintenance, security and installation cost.

| Need | Candidates discussed, pending evaluation |
|---|---|
| API and validation | FastAPI with Pydantic |
| CLI and wizard | Typer, Questionary, Rich |
| Browser and assets | Vanilla JS first, Alpine.js or HTMX if justified, locally built Tailwind and local Chart.js |
| Infrastructure | Alembic for complex migrations, psutil for metrics, MCP Python SDK if host support falls short |
| Quality and reproducibility | pytest, Ruff, uv, pip-audit, Bandit |

## Decision register

Accepted means agreed direction. Proposed means the human has yet to confirm the specific recommendation. IDs are permanent. Record later changes under new IDs and link back.

| ID | Status | Choice and reason |
|---|---|---|
| DEC-001 | Accepted | Retain Python for local services and existing integrations. |
| DEC-002 | Accepted | Preserve both identities so advice and management remain distinct. |
| DEC-003 | Accepted | Install independently and integrate progressively to avoid mandatory coupling. |
| DEC-004 | Accepted | Distribute a shared Python library to prevent rule drift. |
| DEC-005 | Accepted | Keep separate stores with clear ownership so deadlines stay consistent. |
| DEC-006 | Accepted | Preserve static and interactive modes for offline reading and live edits. |
| DEC-007 | Accepted | Target OWASP-aligned defaults and test privacy at every boundary. |
| DEC-008 | Accepted | Limit TIP writes to memory and use trusted delegation to protect source code. |
| DEC-009 | Proposed | Reuse optional MCP tools for external connectivity where they save work. |
| DEC-010 | Accepted | Repeat the spice rack explanation as needed for informed token choices. |
| DEC-011 | Accepted | Adopt justified dependencies to reduce custom maintenance. |
| DEC-012 | Accepted | Write modular, documented code that humans can review and test. |
| DEC-013 | Accepted | Use phased AGY CLI prompts with independent verification and review stops. |
| DEC-014 | Proposed | Offer three reversible profiles to simplify first use. |

The preliminary outline marked DEC-009 and DEC-014 accepted. The human asked for MCP recommendations and then requested documentation. The specific integration design and profile question received no explicit confirmation.

## Estimates and open questions

The AI offered independent planning ranges, assuming suitable maintained servers. **Do not add them together.**

| Scope | Unverified reduction |
|---|---:|
| Existing code through ordinary refactoring | 15–25% |
| Existing code through MCP alone | 0–10% |
| Future external integration development | 40–70% |
| Future maintenance effort | 20–35% |

The highest adapter estimates were for calendar and documentation access (60–80%). Dashboard estimates were 0–10%. Compare equivalent workflows with and without an adapter, counting custom code, tests, maintenance time and failures.

At an illustrative 150 tokens per description, loading 100, 10 or 3 tools costs 15,000, 1,500 or 450 tokens before results. Measure actual host discovery, caching and output on identical tasks. The earlier 150× token-saving claim lacks a benchmark.

- How should TIP alone access projects, and who resolves conflicts when TMP joins?
- Which hosts support selective discovery, and which connectors merit their permissions?
- Should Essential be the default? Which profile changes need migration tests?
- Where should complete original exchanges be archived privately, with what access and retention? No separate copy was created pending confirmation.

## Future implementation references

After review, use BS-20261226-001 and the relevant decision IDs in the architecture review, partner philosophy, target design and roadmap. Prepare security and regression checklists, wizard, MCP, dependency and engineering guidance, then AGY master and phase prompts. Generate Word from reviewed Markdown.

AGY should first recheck the findings, secure access and privacy, reconcile project ownership, consolidate shared operations, then measure dashboard and onboarding improvements. Each phase should include acceptance tests, migration and rollback instructions, evidence and a human checkpoint.

**Proposed TIP capability.** With consent, capture a discussion, extract decisions and reasons, ask the human to confirm them, then index approved timestamped Markdown in SQLite FTS5. A question such as “Why did we keep Python?” should retrieve DEC-001 and its supporting discussion within the caller's permissions. Keep private originals outside the repository and its public index.

**Review stop.** This record is the only deliverable in this phase.
