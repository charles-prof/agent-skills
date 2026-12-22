---
trigger: model_decision
description: "Invariants for WordPress Core FSE block themes: zero inline layout styling, strict 8pt grid quantization, declarative SSOT data registries, and Block API v3 dynamic render.php blocks."
---

# WordPress Core FSE Invariants

- **Zero Inline Layout Styling:** Never inject layout styles (`display: flex`, `padding`, `margin`, `grid-template-columns`) directly into block markup or template parts; keep layout in SMACSS layers.
- **Strict 8pt Grid Quantization:** All `theme.json` `spacingSizes` and CSS layout rules must follow the 8pt scale (`8px`–`96px`); arbitrary one-off values (`13px`, `27px`, `55px`) are forbidden.
- **Declarative SSOT Data Registries:** Never hardcode multi-entity datasets into page post content; store them in PHP registries and inject via context resolvers.
- **Bespoke Dynamic Block Standard:** Custom blocks must use Block API v3 (`block.json`), server-side rendering (`"render": "file:./render.php"`), and semantic BEM markup (`.m-<block>__<element>--<modifier>`).
