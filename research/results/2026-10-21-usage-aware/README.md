# Usage-aware identity: global templates versus one set per usage

**What this is.** A person types differently when writing and when playing. The first version of
the engine learnt both as modes of one global model and scored each window
against the best-matching mode. It now records which kind of application each
window was typed in (the focus category, content-free) and, once a usage holds
enough of the owner's data, scores the window against that usage's templates only,
with modes inside each usage. This artifact measures what that buys, on
synthetic typists, same enrolment and seeds for both engines.

Reproduce: `PYTHONPATH=lab python3 research/results/2026-10-21-usage-aware/run.py`.

## Setup

Enrolment: 40 windows of the synthetic owner writing in an office application, 40 playing
in a game, and 20 typing in the game's chat with the writing rhythm. The global model
recovers 2 modes; the usage-aware model fits 1 for office and 2 for game.
30 sessions of 15 windows per case. No impostor population: both engines use
the wide fallback reference.

## Results

Share of sessions with at least one alarm (false alarms for the owner, detection
otherwise), and the median window of the first alarm:

| Case | Global | Usage-aware |
|---|---|---|
| Owner writing | 0 % | 0 % |
| Owner playing | 0 % | 0 % |
| Owner chatting in a game | 0 % | 0 % |
| Impostor writing with the owner's playing rhythm | **0 %** | **100 %, window 1** |
| Impostor between the owner's two rhythms, writing | 100 %, window 1 | 100 %, window 1 |
| Cross impostor (longer holds, shorter gaps), writing | **3 %, window 6** | **100 %, window 1** |

## Reading

- The gain is exactly the case modes cannot cover: an impostor who matches
  one of the owner's usages, but in the other one. The global engine lets them borrow
  the mode where their mismatch is mild; the usage-aware one does not offer
  that mode.
- The cross impostor shows the same thing less obviously. Measured
  down-to-down latency is hold plus gap, so their long holds and short gaps
  land close to the owner's playing rhythm on that signal; against the writing
  template alone they are far.
- Modes inside a usage are needed. A first version with a single template
  per usage alarmed on the owner typing in a game's chat; with modes per usage it no
  longer does.

## Limits

- Synthetic, and the two usages are well separated here by construction. On
  real data the gain depends on how different the owner's usages really are, which has
  not been measured.
- A usage needs 30 windows, 1500 keystrokes (and 3000 pointer moves for the
  pointer template) before it gets its own templates; until then its windows
  are judged by the global ones, as before.
- It is only as good as the category. A game the extension does not recognise
  falls into "other", and a browser covers very different activities.
