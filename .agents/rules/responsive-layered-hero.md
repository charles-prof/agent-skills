---
trigger: model_decision
description: "Invariants for responsive 3D layered hero compositions: container-type inline-size with cqw units, aspect-ratio switching, 100dvh containment with inline CTA flex flow, and strict 5-layer z-index stack with pointer-events isolation."
---

# Responsive Layered Hero Invariants

- **Container Query Stage:** Declare `container-type: inline-size` on `.composition-box` and express layered font sizes, glow diameters, prop widths, and flex gaps in `clamp(..., <N>cqw, ...)`.
- **Aspect-Ratio Switching:** Switch hero geometry via `@media (max-aspect-ratio: 1/1)` instead of brittle pixel widths alone (`16 / 10` landscape, `1 / 1.18` portrait).
- **`100dvh` Containment & Inline CTA:** Use `height: 100dvh` flex column on `.hero-viewport` and place `.hero-cta-inline` with `flex-shrink: 0` so the CTA never overlaps the foreground layer.
- **5-Layer Z-Index & Pointer-Events Isolation:** Keep explicit z-index hierarchy (`1` glow/back text, `2` cutout wrapper with `pointer-events: none` and `auto` on inner `<img>`, `4` front text, `5` prop icon, `20` CTA).
