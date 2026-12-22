---
trigger: model_decision
description: "Invariants for production SEO and web performance: staging noindex guard, 100% self-hosted fonts, CLS < 0.1 dimension reservation, and pre-release audit gate."
---

# Production SEO & Performance Invariants

- **Priority-0 Staging Guard:** Non-production domains (staging, preview, dev, test) must inject `noindex, nofollow, noarchive, nosnippet` and bail out of Schema.org structured data injection.
- **100% Self-Hosted Fonts:** External font CDNs (`fonts.googleapis.com`, `fonts.gstatic.com`, Typekit) and remote `@import url("http...")` are forbidden in production builds; serve local `.woff2` with `font-display: swap`.
- **Zero Layout Shift (CLS < 0.1):** Every image, video, SVG, and embed must declare explicit `width`/`height` or CSS `aspect-ratio`. Apply `loading="lazy"` and `decoding="async"` to below-the-fold media.
- **Pre-Release Audit Gate:** Run `scripts/audit_production_readiness.py` before release and pass with zero errors (canonical tags, titles, meta descriptions, valid Schema.org `@graph`, zero font leaks, image dimensions).
