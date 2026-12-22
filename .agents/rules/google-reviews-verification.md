---
trigger: model_decision
description: "Invariants for Google Reviews scraping and verification: HITL confirmation gate, zero AI/stock avatars, verbatim quotes, no anti-bot/CAPTCHA bypasses, truncation flagging, and trust metadata."
---

# Google Reviews Verification Invariants

- **Strict HITL Confirmation:** Never write, save, or commit scraped reviews into code, databases, or content registries without presenting candidate quotes and receiving explicit user confirmation.
- **Zero AI / Stock Avatars:** Never substitute a real reviewer's avatar with AI-generated portraits or stock photography. Preserve authentic Google profile photos or use a First-Letter Avatar Fallback in the brand palette.
- **Verbatim Integrity:** Quotes must be verbatim from real users. Never summarize, polish grammar, or alter meaning without explicit user directive.
- **No Anti-Bot / CAPTCHA Bypasses:** Never attempt to bypass, automate, or defeat Google CAPTCHAs, Cloudflare checks, or bot detection. Transition immediately to the hybrid protocol (user-provided screenshot or Maps link).
- **Truncation Flagging (`...More`):** Explicitly flag truncated quotes; never invent missing text.
- **Trust Metadata:** Always capture anchor rating, total review count, physical address, and a direct Google Maps URL alongside individual review cards.
