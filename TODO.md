## Progressive Spaces-Homes AI Search (DRY & Restraint)

This is the original search brief. Use the [partner version plan](docs/partner/VERSION-PLAN.md#v4-acceptance) for current acceptance and release status.

Reference: https://www.herrymakker.com/work/spaces-homes

Principles:
- **No replacement & no over-engineering:** Deterministic SQLite/FTS5 queries, manual filter controls, and database constraints remain the non-negotiable foundation.
- **Progressive enhancement only:** Instant keyword/topic filtering runs locally first; natural-language LLM query interpretation activates progressively when the user submits conversational intent from the search bar (across Conversations, Projects, and Storage).
- **Settings-governed token & latency budget:**
  - Respect an explicit per-query / daily token budget configured in Settings (zero surprise spend).
  - Route by AI availability: local-device AI (latency/VRAM aware) or cloud BYOK tokens, failing back silently to deterministic FTS5 when offline, unconfigured, or over budget.
- **Minimal surface:** Translate natural-language intent into structured filter parameters + concise "why it matched" signals — never expose bloated 60-factor weights or replace core DB filters.

### Implementation Checklist
- [ ] Add AI search settings schema (`enabled`, `provider: local|cloud|auto`, `token_budget`, `max_latency_ms`) in TMP / Partner config
- [ ] Build lightweight natural-language -> structured FTS5/filter translator (uses local device model or BYOK cloud endpoint only on explicit submit when within budget)
- [ ] Surface compact "why it matched" signal chips alongside manual filters with automatic fallback to plain SQLite FTS5
