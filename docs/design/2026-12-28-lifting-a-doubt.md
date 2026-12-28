# Lifting a doubt: ask first, lock later

> 2026-12-28. Part 1 is implemented. Part 2 is the plan for work package 12 of the [roadmap](../06-ROADMAP.md) and is not.

## Why not lock now

In the single-participant pilot, the engine with its first settings raised about **8 alarms per 8 hours** of clock time with activity. AC-4 wants less than one. None was labelled at the time, so the share of false ones is not known; part 1 is there to measure it. A lock at that rate would shut a legitimate user out several times a day.

## Part 1: the question (test period)

On an alarm, a notification asks "Is it you at the keyboard?", with two buttons.

| Answer | Effect |
|---|---|
| **It is me** | A false alarm, counted. The flagged windows of that moment go back to learning |
| **Not me** | A real detection. The whole rise in suspicion is kept out of learning, not only its last window, and **nothing more is recorded until the next unlock** |
| None within 2 minutes, dismissed, or screen locked | Nothing is learned. The alarm counts as false |

- A notification, not a modal window: a modal takes the keyboard and swallows what is being typed.
- At most one question per 15 minutes. Later alarms in that time are flagged as before.
- Never while still learning, nor during a guest session.
- The question does not say what looked unusual: that would teach an intruder. The console does.
- Any answer can be corrected in the console, tab Questions, which also shows the false alarm rate and the signals that most often accuse the owner wrongly.
- `--no-questions` turns it off.

**Known weakness, accepted for the test.** An intruder can click "It is me" and have a few windows learned as the owner's (threat M10). FR-45 forbids a plain button for that reason. The exception holds only while nothing is protected by the answer, and ends with part 2.

"Not me" does not erase what was recorded before the answer. It stays in that day's trace, never learned, until the retention purges it.

### What the answers can and cannot improve yet

They measure. They do not make the detector better by themselves yet, for two reasons found in the pilot:

- **The live model was an older saved one.** The fresh fit no longer meets the performance criterion, so the saved model stands in for it, and windows given back to learning do not reach the engine.
- **Lifting that would not help on its own.** Over nine days, each scored by a model fitted on the days before, the fresh model raises as many alarms as the saved one (59 against 56 per 8 hours of hands moving) and catches as many simulated impostors (37 against 38 of 51). The rule is left as it is.

So false alarms did not come from an old model. They came from the evidence itself.

### Fixed the same day

The cause was one signal accusing without limit, and a reference made of a single guest ([results](../../research/results/2026-12-28-false-alarms/README.md)). Replayed on the same days, the detector goes from 8 alarms per 8 hours to **0.6**. Both reasons above are gone: the fresh model is now the better one (0.6 against 1.7), and it is the one in use, so windows given back by "It is me" reach the engine at the next refit.

The rate of 0.6 did not hold once the rest of that day was added: 1.7, then 1.2 after one more correction ([results](../../research/results/2026-12-28-calibration/README.md)). Condition 1 of part 2 is therefore not met.

## Part 2: the hardened mode (not implemented)

| Step | What happens |
|---|---|
| 1. Alarm | A prompt asks for a proof. The session stays open, so a false alarm costs seconds |
| 2. No proof within 60 seconds, or three wrong ones | The screen locks. Nothing is lost |
| 3. Proof given, and a new alarm soon after | The screen locks once, and asks for a proof again after the unlock |
| 4. Proof given again | It is the owner, changed: new keyboard, injured hand. A new mode is learned (FR-45) and the alarms stop for this session. Without this step the owner would be locked out in a loop |

**The proof must not be the session password alone.** The intruder this project looks for already got past the lock screen, so they may know it. In order of preference: a touch on a security key, a code from the phone, and the password only when nothing else is set up.

**Before it can be switched on**

1. Less than 1 false alarm per 8 hours for step 1, measured by part 1 over at least 40 hours.
2. No false lock over 30 days, measured by simulating the lock without doing it.
3. Real people caught: at least three consenting guests.
4. Sanctioned automation never triggers a prompt.
5. The normal unlock always works, so a lost phone never locks the owner out for good.
