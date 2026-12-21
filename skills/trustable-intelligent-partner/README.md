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

## Why It Says "No" Sometimes

Picture a Friday evening. You're trying to wrap up one small fix so you can finally close your laptop and have dinner. An over-eager AI jumps in, edits five files you didn't ask it to touch, and now your dinner is cold.

v3 stops that from happening.

- **It keeps its hands off your work unless you ask.** Need a quick check or a plan? It reads, thinks, and tells you what it sees. Need actual changes made? It writes down the exact steps and points you to the right specialist instead of improvising.
- **It won't hand your keys to a stranger.** Before passing a job to another helper, it checks your approved list. If someone isn't on it, the door stays shut. If they are about to change real files, it nudges you to watch them work with `/agents`.
- **Easy for everyday work, strict for scary stuff.** Updating a doc or fixing code in a tracked project? One quick yes adds your helper and keeps you moving—because anything tracked can be undone. Deleting files, going live, or touching secrets? It stops cold with a clear warning and asks you again every single time.
- **It notices when two promises collide.** Say you promised a client website by Friday, and a friend's launch breaks on Wednesday. Instead of pretending you have 40 hours in a day, it warns you what's about to slip so you can move one date while you still have room to breathe.
- **It keeps receipts.** Every note remembers *where* it came from and *when* it was true. If a plan changes next month, the old version stays in the drawer so you can always trace why you changed your mind.
- **It cleans up quietly in the background.** Five scattered notes from a busy week turn into one short takeaway. Nothing gets thrown away, and lessons you pinned stay right where you put them.
- **It asks before making up new labels.** Run into a new kind of problem it hasn't seen before—like a surprise outage risking your weekend? It parks the idea and waits for your okay before adding it to your notebook.

---

## A Simple Everyday Example

Imagine keeping a small pocket notebook on your desk.

At the end of a busy afternoon, you don't carry every scrap of paper home in your hands. You jot down three lines: *what you learned today, what to avoid tomorrow, and which milestone gets you closer to your Friday goal.* Then you close your desk and unwind.

Next morning, one glance at those three lines brings the whole picture back in seconds. That is what `remember.py`, `recall.py`, and `/compact` do together—without forcing you to pay for 45,000 tokens of yesterday's clutter.

Want more everyday examples for students, solo builders, or team leads? See [references/onboarding-eli5.md](./references/onboarding-eli5.md).

---

## Getting Started in 2 Minutes (Tech & Non-Tech)

Whether you prefer running terminal commands or just talking to your AI in plain English, every step works both ways.

### 1. Install the Skill & Its Two Helpers

- **Just tell your AI:**
  > *"Install `trustable-intelligent-partner` from `charles-prof/agent-skills`, along with `obra/superpowers` and `agent-memory-systems`."*
- **Or run in terminal:**
  ```bash
  npx skills add charles-prof/agent-skills --skill trustable-intelligent-partner
  npx skills add obra/superpowers -g
  npx skills add sickn33/agentic-awesome-skills --skill agent-memory-systems -g
  ```

### 2. Set Up Your Notebook

- **Just tell your AI:**
  > *"Set up my partner notebook. Explain it to me in plain English first, and ask where I want my memory stored."*
- **Or run in terminal:**
  ```bash
  python3 scripts/init_partner.py --backend sqlite --background "software-engineer" --eli5-confirmed
  ```

### 3. Add Your Current Project (Only With Your Approval)

- **Just tell your AI:**
  > *"Remember my project 'My App' — my deadline is Dec 30, my goal is launching smoothly, and finishing on time lets me enjoy a stress-free weekend."*
- **Or run in terminal:**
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

- **Just tell your AI:**
  - Before ending a session: *"Save the key lesson from today so we never repeat it, then I'll run `/compact`."*
  - After `/compact` or the next morning: *"Check my partner notebook and remind me where we left off."*
  - For a mentor or manager: *"Give me a mentor-safe progress update for My App."*
- **Or run in terminal:**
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
