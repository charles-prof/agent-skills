---
name: local-dialect-copy
description: >-
  Workflow and verification runbook for writing authentic, location-researched
  website copy that connects with local people. Enforces client office location,
  region, and common dialect research, a mandatory client copy approval gate
  before editing templates, and an automated anti-jargon/anti-LLM-slop linter.
---

# Local Dialect & Anti-Jargon Copy Runbook 🌿✍️

Follow this runbook whenever writing, auditing, or replacing client-facing website copy (hero headlines, service descriptions, CTAs, FAQs, and meta descriptions).

**Why this exists:** Letting an LLM invent website copy from scratch backfires with real clients. Generic corporate phrases (*"We offer comprehensive solutions..."*, *"Empowering B2B authority..."*) and anxious FOMO hooks feel hollow to real customers. Local people respond to concrete, warm, everyday language grounded in their city, region, and spoken dialect.

---

## Invariants

All invariants live in `.agents/rules/local-dialect-copy.md` (location/language discovery first, local dialect grounding, approval gate before code, and zero jargon/LLM slop/FOMO).

---

## 🏛️ Phase 1: Location, Region & Dialect Discovery

Before writing copy, answer these four questions in a brief:
1. **Where is the business physically located?** (Neighborhood, city, district, state)
2. **Who walks through the door or calls on the phone?** (Local families, regional business owners, factory founders, students, tourists)
3. **What languages and dialect mix do they use daily?** (Pure local language, bilingual code-switching, conversational regional English)
4. **What words feel alien or "too corporate" in this town?** (Flag phrases locals never say out loud)

---

## ✍️ Phase 2: Human Voice Transformation Rules

| Context | Generic LLM / Corporate Slop (BANNED) | Local Human Voice (MANDATORY) |
|---|---|---|
| **Value Prop** | *"We deliver comprehensive, end-to-end solutions tailored to your needs."* | *"Products, spaces, food, fashion. We shoot what you're selling and make people actually want it."* |
| **Authority / B2B** | *"Empowering executive visual authority for modern enterprises."* | *"We photograph the people behind your brand — so your audience sees what makes you credible."* |
| **Emotional / Life** | *"Before everything changes. Book before it's too late."* (FOMO) | *"The first chapter of a new life. Unhurried portraits in soft light."* |
| **Action CTAs** | `EXPLORE` / `SUBMIT` / `CONTACT US` / `LEARN MORE` | `Let's make something.` / `Tell us about your day.` / `Bring us the story. →` |

### Core Writing Rules (Eleanor & Chloe Standard)
- **Short sentences & strong verbs:** Say what you do in plain words.
- **Concrete human observations:** Reference real rooms, real moments, and real outcomes.
- **Zero FOMO:** Never manufacture fake scarcity or anxious countdowns for personal/family milestones.
- **Respectful Title Case for UI labels:** Avoid aggressive ALL-CAPS shouting on navigation and section tags.

---

## ✅ Phase 3: Mandatory Client Approval Gate

Use `templates/copy-approval-brief.template.md` to present:
1. **Location & Dialect Notes** (who we're speaking to and why)
2. **Before -> After Copy Table** (Hero H1, Subheadline, Pillar Cards, CTAs, SEO Meta Description)
3. **Explicit Approval Prompt:** Do not modify templates until the user/client approves or refines the exact wording.

---

## 🧪 Phase 4: Automated Anti-Jargon Linter

Run the linter against templates and copy directories before committing:

```bash
python3 scripts/lint_local_copy.py --path .
```

The linter scans `.php`, `.html`, `.jsx`, `.tsx`, `.vue`, `.astro`, and `.md` content files for banned LLM slop and corporate jargon, reporting exact file paths and line numbers.
