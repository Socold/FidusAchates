# Design - Opening routine and reading habits

- **Status**: accepted
- **Date**: 2026-12-28
- **Scope**: step 1 of 4 (see "What comes after"). Strict mode only: no new kind of content is captured.

## Why

People do nearly the same things each time they unlock their session, and they read in their own way: some follow the line with the pointer, some highlight as they go, some scroll in bursts. Both should tell quickly whether the usual person is there, without waiting for minutes of typing.

The person to catch here is someone who gets past the lock screen: they know the password, or had it typed for them. Someone who sits down at a session left open has no opening to judge; reading habits and the existing signals cover that case.

## What exists today

- An unlock does not start a session. Only 30 minutes of idle time, or a daemon restart, does; after a shorter absence the confidence earned before the lock carries over.
- The opening sequence (C03) keeps the first three application categories. The first pointer movements and clicks are mixed with all the others.
- Unlock times are only in the service journal, not in the stored data. Since 2026-12-10 it holds 32 real unlocks, plus 3 "unlocked" lines printed at daemon start, which are not unlocks.
- On the 2026-12-28 trace, one of the two unlocks lines up with recorded input: 1,489 events in the following minute, and no application change. The other has no input within a minute.
- The same trace has 45 clicks, of which 5 are held movements. Highlighting may be too rare to be fast evidence; it has to be measured first.

## Goals

1. Give a first opinion within seconds of an unlock, updated at each gesture.
2. Learn reading habits from the trace already kept.
3. Say in the console what was usual or unusual, and why.

## Non-goals and anti-goals

- No application identity beyond the eight categories, no pointer position, no text, no title.
- Nothing typed or moved on the lock screen is used.
- An unusual opening alone never raises the alert. Changing habits is allowed.
- No measure of what is read, for how long, or how well (PR-9).

## Approaches

| Approach | Trade-off |
|---|---|
| **Separate opening model, and reading episodes that span segments (chosen)** | More code, but the opening is not drowned and each habit can be measured and switched off alone |
| More signals in the current habits expert | Smallest change, but it scores each segment alone, and a 2 s pause ends a segment: it would cut openings and reading into pieces |
| A learned sequence model | Could find patterns nobody named, but a few dozen openings are far too few, and it could not explain itself |

## Opening routine

**Start.** A lock followed by an unlock, or a login. The daemon stores the unlock time next to the focus context, with the same retention (30 days) and sealing, and the privacy register gets its line in the same commit.

**Window.** 60 seconds from the unlock, or until the next lock.

**Observed.**

- delay before the first input after the unlock;
- order in which pointer, click, wheel, keyboard and application change first appear;
- direction, length and speed of the first three movements;
- delay before each of the first three clicks, and their duration;
- the first three application categories, "no change" being a value of its own.

A movement already under way when the unlock arrives is skipped: it belongs to the lock screen.

**Variants.** Three, chosen by a rule and not by clustering, since there are too few openings to find groups: login, return after less than 30 minutes, return after longer. Each learns separately and says nothing before 10 openings of its own; its weight then grows with their number.

**Effect on the decision.**

- At unlock, displayed confidence goes back to 50 %. A plain reset would show 91 %, the engine's prior, before anything was observed.
- Suspicion already accumulated is **kept**. Otherwise an intruder who knows the password could lock and unlock to erase it.
- The opening adds at most 9 dB of suspicion. Both the alarm (25 dB, then 35 since the false alarms were reduced) and the red bar (10 dB, then 25) stay out of its reach alone.
- It adds at most 6 dB of trust while there is no guest reference. The mouse-only guest session showed that without one, a stranger can look more like the owner than the owner does.
- The running opinion is provisional and enters the total once, when the window closes. During the window, direction and opening-sequence signals are counted here and not a second time in the habits expert.
- An opening during which the engine raises an alarm is never learned.

## Reading habits

**Reading episode.** At least 15 seconds with pointer or wheel activity and no typing, whatever the category. It may span several segments, and closes on typing, a lock, a category change or 30 seconds without input. Reading is inferred, not known: the console says "reading-like activity".

| New signal | Definition |
|---|---|
| B26 Line following | Slow, mostly horizontal movements followed by a quick return, per minute of episode |
| B27 Highlighting | Mostly horizontal movements with the button held, per minute, and whether a copy shortcut follows |
| B28 Scroll bursts | Notches per burst, pause between bursts, share of upward returns |
| B29 Pointer at rest | Share of the episode in which the pointer stays still |

A held movement can also be a window or a scroll bar being dragged. The strict trace cannot always tell, and B27 is documented with that limit.

Not seeing a habit is weak evidence: it adds at most 1 dB of suspicion per episode. A different habit counts in full, within the same 6 dB clamp as the other habits.

## Console

- At the opening: "Opening: checking", then "usual" or "unusual", with the two strongest reasons.
- While a variant is learning: "Opening: learning, 6 of 10".
- Reading signals join the existing explanation, in plain words.

## Measure before switching on

1. Recover past unlocks from the journal, line them up with the stored traces, and report how many are usable. If too few are, learning starts from new unlocks.
2. Learn on the first 70 % of openings in time, test on the last 30 %.
3. Switch on only if at most 1 of the owner's openings in 10 is called unusual, and the owner's false alarms per hour do not increase. With so few openings the figure is published with its interval.
4. Judge B26 to B29 one by one: how often each is seen, how stable it is from day to day, what it adds. A signal that fails stays off, and its result is published.
5. No detection rate is claimed without real guests. There are none stored now; the target is two or three, with logged consent, who take over right after an unlock.

## Added after the study of existing work

From [12-STUDY-EXISTING-WORK.md](../12-STUDY-EXISTING-WORK.md), accepted on 2026-12-28:

- **Public reference population.** Built from public pointer data, limited to signals that depend little on hardware, and used only when there is no guest reference. It is marked as such in the console, never lifts the cap on trust, and is dropped if it does not help against real guests.
- **Stricter evaluation.** Split in time, impostors never seen in training, false alarms per day, and the worst impostor next to the mean.
- **Order of the reading signals.** B29 (pointer at rest) and B28 (scroll bursts) first; B26 and B27 are expected to be rare.
- **Two keys, from step 2 on.** The audit key opens the timeline, never the template nor the traces.

## Tests

- Lock then unlock starts an opening; the state read at daemon start does not.
- Unlocking resets displayed confidence and keeps accumulated suspicion.
- Lock-screen input never reaches an opening.
- The most unusual opening possible raises no alarm by itself.
- Fewer than 10 openings: no vote.
- Each reading signal on a synthetic trace that shows it, and on one that does not.
- Live scoring and replay give the same result.

## Left to the builder

Bin boundaries, the speed that counts as "slow", the exact weight curve, and file layout, following the existing experts.

## What comes after

Each step gets its own design.

2. **Audit timeline and extract**: per-minute scores, locks, service stops and collection gaps, tamper-evident, exportable for a chosen period. Without content, but not called anonymous: it shows when someone was active.
3. **Encrypted base of the fine mode**: one code base, two modes, the intrusive code absent from strict builds.
4. **Fine signals**, one by one, each kept only if its measured gain justifies it. Encrypted application fingerprints belong here.

The target is both a person on their own computer and a company. That does not change step 1. From step 2 on it means two ways of holding the key: the person themselves, or a designated auditor whom the observed user cannot replace. Workplace use is out of scope in [05-PRIVACY.md](../05-PRIVACY.md) section 4.3 today, so that decision, the impact assessment, employee information and the licence terms must be settled before any company deployment.

## Outcome of step 1 (2026-12-28)

Figures in `research/results/2026-12-28-habits/`.

- The opening is live in the console. It counts on its own once it passes: EER of 0.25 or less against ordinary returns, and at most 1 opening in 10 called unusual. Today it is at 0.362 and 3 in 20.
- The reference is the owner's ordinary returns, not a uniform law, which accepted any minute of theirs.
- Reading signals and the public reference are measured and stay out of the live engine until real guests exist.
- Suspicion is kept across an unlock even after 30 idle minutes, which used to erase it.
