---
trigger: model_decision
description: "Invariants for AI pair-programming: roster approval, /grill-me alignment, Background+Panel theming, atomic commits, and pre-flight verification."
---

# AI Pair-Programming Invariants

- **Roster & Tooling First:** Establish team roster and run `scripts/detect-team-topology.mjs` before modifying source files; ask before installing BMad tooling.
- **Align Before Coding:** For non-trivial changes, run `/grill-me` + `/plan` and wait for approval before editing.
- **Two Main Players Theming:** Always calibrate **Background** and **Panel** surfaces together (never accent alone), and verify light/dark contrast inversion.
- **Atomic Conventional Commits:** Keep commits focused, reversible, and conventional (`feat:`, `fix:`, `style:`, `test:`, `chore:`).
- **Pre-Flight Verification:** Never claim completion until typecheck, lint, tests, and build pass cleanly.
