# Plan - Opening routine and reading habits

Implements [the design](2026-12-28-opening-and-reading-habits.md). Order chosen so that measurement comes before anything votes.

## Constraints

- No new dependency, no new kind of content captured, English docs, one line in the privacy register per stored file.
- Opening evidence within [-6, +9] dB; no vote under 10 openings of the variant; three variants split at 30 minutes.
- Reading evidence: 6 dB clamp per signal, at most 1 dB of suspicion for a habit not seen.
- Everything new runs in shadow (shown, not counted) until its own measurement passes.

## Tasks

| # | Deliverable | Files | Proof |
|---|---|---|---|
| 1 | Unlock marks, stored sealed, pruned at 30 days, none for a guest | `storage.py`, `05-PRIVACY.md` | `test_opening.py`: round trip, prune, excluded windows |
| 2 | `Opening`, features, template per variant, bounded expert | `opening.py` | Bounds, no vote at 9, vote at 10, a movement under way at unlock is skipped |
| 3 | Past unlocks recovered from the journal; the false "unusual" rate on the last 30 % | `opening_eval.py` | A result file with counts and interval |
| 4 | Reading episodes across segments, signals B26 to B29 | `reading.py` | One synthetic trace that shows each habit, one that does not |
| 5 | Stability over the participant's days, separation between Balabit users, per signal | `reading_eval.py` | A result file; failing signals stay off |
| 6 | Public pointer reference, hardware-light signals only | `public_reference.py` | Balabit, with reference users and impostors disjoint; worst user reported |
| 7 | Live wiring: unlock resets confidence to 50 % and keeps suspicion, console line | `engine.py`, `daemon.py`, `console.py` | Lock then unlock opens a window, daemon start does not; most unusual opening leaves the bar unalarmed |

## Cases that could bite

1. Unlock, then nothing for a minute: no verdict, not "unusual".
2. Lock again within the window: the opening closes and is judged on what it has.
3. Lock state read at daemon start: not an opening.
4. A guest session in progress: neither learned nor marked.
5. Two boots on one day with overlapping clocks: the opening attaches to the run that has input.
