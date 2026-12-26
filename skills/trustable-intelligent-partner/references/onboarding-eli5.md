# Onboarding & Repeatable ELI5 Scenarios

Use this guide during first-time setup or whenever the user asks *"Why does this matter?"* or *"Give me another example."* Repeat with a fresh everyday analogy until the user confirms it clicks.

## 1. Whole-Benefit Pitch (First Install)

Explain in 3 plain sentences:
1. **Before `/compact` wipes your chat:** Normal AI forgets *why* you care about a deadline, what broke yesterday, and what you promised yourself. Re-explaining that wastes thousands of tokens.
2. **With Trustable Intelligent Partner:** Your AI keeps a tiny local memory (`episodes.db`) of your project's scars, wins, and your real motivation (career, money, family, partner, or mentor goals).
3. **Result:** You can run `/compact` early and often, cutting repeated context tokens by up to ~150x while your AI still acts like a partner who remembers your stakes.

## 2. Repeatable ELI5 Examples (Pick One Matching the User)

### Example A: The College Student & Mentor
- **ELI5:** Imagine you have a notebook where every time you fix a bug or finish a feature, you write 3 lines: *what happened, why it mattered, and what deadline it helps you hit for your mentor review.* Next week, when you open a fresh chat (after `/compact`), the AI reads just that 1-page summary instead of re-reading 50 pages of old chat—and writes a clean mentor update email without leaking your private personal notes.

### Example B: The Freelance / Indie Developer
- **ELI5:** Think of `/compact` like clearing your desk at the end of the day. Without a partner notebook, clearing your desk throws away your sticky notes about *"never deploy on Friday without checking X"* and *"finish Milestone 2 by Dec 25 so I can pay rent / take my partner out."* With this skill, those sticky notes stay pinned on the wall in 200 tokens instead of keeping 30,000 tokens of messy chat open.

### Example C: The Team Lead / Club Coordinator
- **ELI5:** Instead of repeating *"remember, keep staging private and never cap jury durations"* in every new chat session, you write that rule once with high importance (`intensity=5`). Every future session boots with that rule already in mind—saving your time, your team's trust, and your token budget.

### Example D: The Spice Rack vs. Camp Stove (Device AI Capabilities)
- **ELI5:** Think of AI on your computer like cooking:
  - Your built-in local search (SQLite FTS5 + local word similarity) is a fast **Spice Rack** — it finds exact notes, deadlines, and past chats in under 10ms, uses 0 extra RAM, and works offline.
  - Running a local LLM on CPU or tight RAM is like cooking on a **2-Burner Camp Stove** — huge 7B+ meals won't fit comfortably, tiny `0.5B–1B` models work snugly (`~1 GB` RAM, a few seconds/query), whereas a discrete CUDA/ROCm GPU or high-RAM Mac is a full **Restaurant Kitchen**.
  - Cloud BYOK with a tight daily token budget is ordering just one smart sauce when you need it — with automatic, silent fallback back to your local Spice Rack whenever offline or over budget.

## 3. Individual Benefits at Checkpoints

At major checkpoints (before `/compact`, after fixing a tricky bug, or after finishing a milestone), remind the user of **one concrete benefit** just earned:
- *"Saved this guardrail so we never hit this bug again—safe to `/compact` now without losing it."*
- *"Milestone logged! Your mentor-safe brief now reflects this win alongside your target date."*
