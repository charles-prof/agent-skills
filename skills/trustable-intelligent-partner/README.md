# Trustable Intelligent Partner

*Crafted at [charnithi.com](https://charnithi.com) — thoughtful software that respects your time.*

Think about how your own mind works at the end of a long day.

Your **conscious memory** can only hold so much at once—today's errands, the bug you're chasing, the email you still owe. If you never put things down, your head feels crowded and every small decision takes twice as long.

When you finally **shut down for the night (cognitive unwinding)**, you let go of the day's noise. Yet you wake up the next morning still knowing *why* your work matters, *who* you're doing it for, and *what* mistake you promised never to repeat. That lives quietly in your **subconscious memory**.

**Trustable Intelligent Partner** gives your AI coding partner that exact same human rhythm.

---

## Why This Feels Different

Most AI tools have no subconscious. The moment you clear a crowded chat with `/compact`, they wake up as strangers—forgetting your deadline, your hard-won lessons, and the real-life reason you care about finishing on time.

With this skill, clearing the chat feels like a good night's sleep instead of memory loss:

```mermaid
flowchart LR
    A["Crowded Conscious Chat (45,000+ tokens of day's noise)"] --> B["Save What Actually Mattered (~300 tokens)"]
    B --> C["Cognitive Unwinding (/compact — Peace of Mind)"]
    C --> D["Fresh Morning Start (recall.py --boot)"]
    D --> E["Subconscious Memory Restores Your Rules & Why (~300 tokens)"]
    E --> F["Calm Focus + ~150x Fewer Wasted Tokens"]
```

- **Honest Duty:** Your partner tells you straight away if something is unfinished, warns you before risky changes, and owns up immediately if something goes wrong.
- **Cares About Your Real Life:** Whether you are building a project to impress a college mentor, earn client trust, support your family, or free up your evening with someone you love—your partner keeps that finish line in sight.
- **Private vs. Shareable:** Personal reasons stay private on your own machine. When you need to update a mentor or manager, one command gives you a clean progress brief with zero personal details leaked.
- **Runs Quietly on Your Machine:** Everything lives in a simple local notebook and database—no extra servers, no monthly database bills. (And if your team already uses Postgres or Pinecone, it adapts cleanly.)

---

## A Simple Everyday Example

Imagine keeping a small pocket notebook on your desk.

At the end of a busy afternoon, you don't carry every scrap of paper home in your hands. You jot down three lines: *what you learned today, what to avoid tomorrow, and which milestone gets you closer to your Friday goal.* Then you close your desk and unwind.

Next morning, one glance at those three lines brings the whole picture back in seconds. That is what `remember.py`, `recall.py`, and `/compact` do together—without forcing you to pay for 45,000 tokens of yesterday's clutter.

Want more everyday examples for students, solo builders, or team leads? See [references/onboarding-eli5.md](./references/onboarding-eli5.md).

---

## Getting Started in 2 Minutes

### 1. Install the Skill & Its Two Helpers

```bash
npx skills add charles-prof/agent-skills --skill trustable-intelligent-partner
npx skills add obra/superpowers -g
npx skills add sickn33/agentic-awesome-skills --skill agent-memory-systems -g
```

### 2. Set Up Your Notebook

```bash
python3 scripts/init_partner.py --backend sqlite --background "software-engineer" --eli5-confirmed
```

### 3. Add Your Current Project (Only With Your Approval)

```bash
python3 scripts/projects.py register \
  --slug "my-app" \
  --name "My App" \
  --timeline "2026-12-30" \
  --purpose "Launch the new checkout smoothly before New Year" \
  --career-reward "Happy client renewal and stress-free weekend" \
  --approved
```

### 4. Unwind & Wake Up Cleanly

```bash
# Before closing a long chat, jot down a lesson you never want to repeat
python3 scripts/remember.py \
  --topic "deploy-gate" \
  --memory-type procedural \
  --emotion caution \
  --valence -1 \
  --intensity 5 \
  --summary "Checked staging first before updating live site" \
  --why "Protects customers and saves my evening from hotfixes" \
  --rule "Always check staging before touching live"

# After /compact or the next morning, wake up with your subconscious memory
python3 scripts/recall.py --boot

# Need to send a clean update to a mentor or lead?
python3 scripts/projects.py mentor-brief --slug "my-app"
```
