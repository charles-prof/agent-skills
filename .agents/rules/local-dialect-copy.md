---
trigger: model_decision
description: "Invariants for local-dialect website copy: location/region/language discovery first, local dialect research, mandatory client approval gate before editing templates, and zero corporate jargon/LLM slop/FOMO."
---

# Local Dialect Copy Invariants

- **Location & Language Discovery First:** Never draft copy until the client's physical office location, city/district, cultural region, and everyday customer languages are documented.
- **Local Dialect & Idiom Grounding:** Prefer short, active sentences, concrete nouns, and natural local cadence over textbook or Silicon Valley phrasing.
- **Mandatory Approval Gate Before Code:** Never write unapproved draft copy straight into production templates (`.php`, `.html`, `.tsx`, `.astro`); present a structured brief (`templates/copy-approval-brief.template.md`) and wait for explicit approval.
- **Zero Corporate Jargon, LLM Slop & FOMO:** Every client-facing template must pass `scripts/lint_local_copy.py` with zero banned corporate buzzwords, passive fillers, or manipulative urgency/FOMO phrasing.
