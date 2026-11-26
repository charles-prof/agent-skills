---
name: responsive-layered-hero
description: >-
  Architectural procedure and responsive CSS pattern for 3D z-index interlocked
  layered hero compositions across desktop, ultrawide, tablet, and mobile screens.
  Uses container queries (cqw), aspect-ratio viewport switching (max-aspect-ratio: 1/1),
  100dvh viewport containment, pointer-events isolation, and optical prop scaling.
---

# Responsive 3D Layered Hero Composition Runbook 🎨📐

Follow this runbook when engineering multi-layered hero compositions where typography, background glows, transparent subject cutouts, and foreground props interlock in 3D depth across every viewport size.

---

## 🎯 Why Layered Heroes Break Across Screen Sizes

Standard viewport units (`vw` / `vh`) and pixel breakpoints fail on interlocked hero compositions:
1. **Layer Drift:** Subject cutouts scale by height while display words scale by `vw`, causing text to collide with faces on narrow laptops or drift miles apart on ultrawide monitors.
2. **Portrait Crushing:** A `16 / 10` landscape stage collapses on portrait phones and iPads, forcing text off-screen or shrinking the subject cutout to a postage stamp.
3. **Mobile Browser Chrome Clipping:** `100vh` ignores dynamic mobile address bars, pushing the primary CTA pill below the fold.
4. **Dead Clicks / Blocked Hovers:** Transparent full-width wrappers sit above lower z-index elements and swallow pointer events.

---

## 🛑 Non-Negotiable Hard-Gate Rules

1. **Gate 1: Container Query Stage (`container-type: inline-size` + `cqw`)**  
   Declare `container-type: inline-size` on the `.composition-box` stage and express **every** layered font size, glow diameter, prop width, and flex gap in `clamp(..., <N>cqw, ...)`. All layers then scale in exact mathematical lockstep with the stage width, never the raw browser window.

2. **Gate 2: Aspect-Ratio Switching (`@media (max-aspect-ratio: 1/1)`)**  
   Switch hero geometry by **aspect ratio** instead of brittle pixel widths alone:
   - **Landscape (`> 1/1`):** `aspect-ratio: 16 / 10; width: min(92vw, 1100px); height: min(74vh, 560px);`
   - **Portrait (`<= 1/1`):** `aspect-ratio: 1 / 1.18; width: min(92vw, calc(66vh * 0.85)); max-width: 480px; height: auto;`

3. **Gate 3: `100dvh` Containment & Inline CTA Flex Flow**  
   Use `height: 100dvh` on `.hero-viewport` (`display: flex; flex-direction: column; justify-content: space-between;`). Place `.hero-cta-inline` inside `.hero-stage-container` with `flex-shrink: 0` so the CTA always sits cleanly below the stage and never overlaps the foreground layer.

4. **Gate 4: Strict 5-Layer Z-Index Stack & Pointer-Events Isolation**  
   Maintain explicit z-index hierarchy and prevent invisible wrappers from blocking interaction:
   - `z-index: 1` — Radial ambient glow (`.hero-warm-glow`, `pointer-events: none`)
   - `z-index: 1` — Behind-subject display word (`.text-top-left`, `user-select: none`)
   - `z-index: 2` — Transparent subject cutout wrapper (`.photo-foreground-cutout`, `pointer-events: none`; set `pointer-events: auto` only on the inner `<img>`)
   - `z-index: 4` — Foreground display word + prop container (`.text-bottom-right`)
   - `z-index: 5` — Optical-scaled prop/icon (`.prop-icon-wrapper`)
   - `z-index: 20` — Inline CTA (`.hero-cta-inline`)

---

## 📐 Optical Scaling & Cutout Alignment Tips

- **Optical Prop Scaling:** Visual icons beside heavy serif display text (e.g., a camera next to `"Click"`) look tiny if matched to CSS `cap-height`. Scale the prop width to ~`1.85×` the display cap-height (`clamp(90px, 22cqw, 255px)`) and separate with a fluid container gap (`gap: clamp(14px, 2.5cqw, 32px)`).
- **Cutout Anchoring:** Anchor transparent subject cutouts at `bottom: 0%; left: 50%; transform: translateX(-50%); height: 94%;` with `object-fit: contain` and `filter: drop-shadow(...)` so the subject appears physically lit in front of the background word.
- **Modern `<picture>` Delivery:** Serve `.webp` with `.png` fallback and explicit `loading="eager"` + `fetchpriority="high"` since the hero cutout is the Largest Contentful Paint (LCP) element.

---

## 🧪 Automated Verification

Run the included verifier against your hero HTML/CSS files:

```bash
python3 scripts/verify_layered_hero.py --path .
```
