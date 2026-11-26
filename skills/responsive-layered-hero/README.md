# Responsive 3D Layered Hero Composition 🎨📐

Production CSS & HTML pattern for building 3D z-index interlocked hero compositions that stay pixel-locked across mobile phones, portrait tablets, laptops, and ultrawide monitors.

---

## ⚡ Quick Start

```bash
npx skills add charles-prof/agent-skills --skill responsive-layered-hero
```

---

## 🌟 What This Solves

- **Zero layer drift** using `container-type: inline-size` and `cqw` fluid scaling.
- **Zero portrait squishing** via `@media (max-aspect-ratio: 1/1)` switching from `16/10` to `1/1.18`.
- **Zero mobile address-bar clipping** with `100dvh` and `flex-shrink: 0` inline CTAs.
- **Zero dead hover/click zones** via `pointer-events: none` wrapper isolation.

---

## 🧪 Automated Hero Verifier

```bash
python3 scripts/verify_layered_hero.py --path /path/to/project
```

---

## 📄 License
This skill is licensed under the [MIT License](../../../LICENSE).
