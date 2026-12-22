---
trigger: always_on
description: "Strict separation between Rules (constraints/invariants) and Skills (multi-step workflows)."
---

# Rule vs. Skill Invariant

- **Write a Rule** (`AGENTS.md` or `.agents/rules/*.md`) for **constraints and invariants** — short "Always / Never" statements that apply regardless of procedure (e.g., *"Never hardcode off-palette hex"*, *"Never commit secrets"*).
- **Write a Skill** (`SKILL.md`) for **multi-step workflows** — ordered steps, decision trees, templates, and scripts (e.g., *"How to run a dry-run storage scan and quarantine approved paths"*).
- **Do not duplicate** long "Non-Negotiable Hard-Gate Rules" lists across multiple `SKILL.md` files; reference or extract shared invariants into `.agents/rules/`.
- Keep `AGENTS.md` lean and actionable; use YAML frontmatter (`trigger: glob | model_decision | always_on | manual`) in `.agents/rules/*.md` to save context tokens.
