# Decoupling keystroke timing from the typist: cost and visibility

*Working paper, not peer reviewed. First published on 4 November 2026, revised on 28 December 2026. Follows [Does kloak hide a typing rhythm?](2026-11-04-kloak.md).
Numbers and code: [research/results/2026-11-04-input-paths](../results/2026-11-04-input-paths/README.md).*

## One-page summary

| 1.4 s | 24 % | 0.047 |
|---|---|---|
| mean lag per key to reach chance level | identified behind a 150 ms clock, against 68 % behind kloak | EER of detecting kloak itself, on 55 keys |

### Question

Random jitter leaves a rhythm in place. What does it cost to detach the output
from the typist for good, and does the protection show?

### Method

Two re-timing buffers are simulated on the CMU benchmark (51 people): a fixed
clock, and the rhythm of another subject. A buffer cannot release a key before
it is typed. Identification is measured for an observer who knows the buffer and
averages up to 20 repetitions.

### Results

- Buffers resist averaging: 24 % identified after 220 keys with a 150 ms clock, 14 % 
  with a median donor.
- What remains is a leak: every key typed slower than the plan carries its own
  gap.
- Chance is reached only with a schedule slower than nearly every gap, at 1.4 s of
  mean lag.
- Protection is visible: a fixed clock is detected without error, kloak at 100 ms
  with an EER of 0.047.

![Identification after 20 repetitions against the mean lag of each defence](../figures/buffers.svg)

*Figure 1. Only a buffer slower than nearly every gap brings identification down
to chance.*

### What it means

Hiding a rhythm is a matter of latency, not of noise. It is affordable for text
composed offline, not for live typing. For a verifier, re-timed input deserves
its own cue, distinct from automation.

### Limits

One fixed password, so the leak depends on how fast it is typed; a single donor
per schedule; simple detectors, which make visibility a lower bound.

## 1. Can the use of kloak be seen?

The observer does not need to know who is typing. kloak adds a triangular noise
of standard deviation D / sqrt(6) to every hold, and human holds are tight
(29 ms of spread between repetitions on CMU), so the spread of holds is a tell.
At the default 100 ms, the standard deviation of the holds in one 11-key
repetition separates kloak from no kloak with an EER of 0.11, and five
repetitions (55 keys) bring it to 0.047. The share of holds under 30 ms works
too, a little less well. An observer who already holds a clean template of the
person gets 0.09 on a single repetition from the distance to it.

At 25 ms, detection is near chance (0.42 to 0.48), but that is also the setting
that hides nothing once a few repetitions are averaged. kloak strong enough to
blur a sample is visible; kloak weak enough to pass does not protect.

The engine's attribution channel does not call kloak automation (0 % of
repetitions): its timing cue looks for metronomic regularity, and kloak is the
opposite. That is the right outcome for a privacy tool, and it shows that a
"human or machine" test is not a "re-timed or not" test.

## 2. Re-timing with a buffer

A buffer holds the keys and releases them on its own schedule. One physical
constraint shapes everything: it cannot release a key before it is typed. If
the typist's gap is shorter than the planned one, the key waits; if it is
longer, the key goes out when it is typed, and the typist's own gap leaks into
the output.

Two schedules are tried. A fixed clock releases one key every P ms, each held
90 ms. A donor rhythm copies the gaps and holds of a random repetition of
another subject, either the median-speed subject of the corpus or the slowest.

| Path | Mean lag | Keys leaking the true gap | Identification, k = 1 / 20 | Labelled automation |
|---|---|---|---|---|
| Nothing | 0 | | 48 % / 75 % | 0 % |
| kloak 100 ms | 53 ms | | 22 % / 68 % | 0 % |
| Clock, 150 ms | 29 ms | 55 % | 13 % / 24 % | 6 % |
| Clock, 400 ms | 0.84 s | 5 % | 3.5 % / 8.6 % | 82 % |
| Median donor | 0.19 s | 38 % | 7 % / 14 % | 0 % |
| Slowest donor | 1.4 s | 3 % | 2.0 % / 1.4 % | 0 % |

(Identification among 51 subjects, chance is 2 %, by an observer who knows
the buffer and averages k repetitions.)

**Buffers work where jitter does not.** Even the 150 ms clock holds
identification at 24 % after 20 repetitions, where kloak lets it climb back
to 68 %. Averaging no longer helps much, because the output is not the rhythm
plus noise; it is mostly the schedule.

**What is left is the leak.** Every key typed slower than the plan carries the
typist's own gap. With the median donor, 38 % of key pairs leak, enough to keep
identification at 14 %, seven times chance. Only a schedule slower than almost
everything typed closes the leak: the slowest donor brings identification to
chance, at a mean lag of 1.4 seconds per key and up to 13 seconds. At that
point the device is no longer a keyboard but a message queue.

**The defence is visible.** A fixed clock gives constant holds, which no human
produces: separation is perfect. The engine labels the 400 ms clock automation
82 % of the time, through the same regularity cue. The donor schedules pass as
human, but everyone behind the same donor shares the donor's rhythm, and that
rhythm can be told from the crowd (EER 0.05 to 0.07 on 5 repetitions).

## 3. Discussion

- Random jitter is the wrong tool for anything longer than a password: it is
  detectable at the settings where it helps, and averaging defeats it.
- Decoupling the output from the typist works, at a latency set by the slowest
  gaps to be covered. For composing a message offline and sending it as one
  block that cost is acceptable; for live typing it is not. Writing elsewhere
  and pasting is the extreme case of a buffer: one release, no rhythm at all,
  and the paste event as the only tell.
- A shared rhythm needs a large population of users to hide in, and a
  generative model rather than one donor's recordings.

## 4. Implications for FidusAchates

FidusAchates asks the reverse question: is it still the same person, and is it
still a human? Two lessons follow. First, "re-timed input" deserves its own cue,
distinct from "automated input": the distance to the owner's template catches
kloak at 100 ms on one repetition (EER 0.09), mostly through the holds, while
the regularity cue never will. Second, a buffer replaying another rhythm is the
textbook way to defeat behavioural verification, and it looks human by
construction; what betrays it is the lag structure (keys held back, then
released on a schedule unrelated to the owner's).

## 5. Limits

One fixed password typed 400 times, so leak shares depend on how fast people
type that password; free text is faster on average, which helps buffers. The
donor is one real subject's recordings. The detectors are deliberately simple;
better ones only make visibility more likely.

## References

1. K. S. Killourhy and R. A. Maxion, *Comparing Anomaly-Detection Algorithms for
   Keystroke Dynamics*, DSN 2009, pp. 125-134,
   [doi:10.1109/dsn.2009.5270346](https://doi.org/10.1109/dsn.2009.5270346).
2. J. V. Monaco and C. C. Tappert, *Obfuscating Keystroke Time Intervals to Avoid
   Identification and Impersonation*, 2016,
   [arXiv:1609.07612](https://arxiv.org/abs/1609.07612).
3. kloak, source code:
   [github.com/vmonaco/kloak](https://github.com/vmonaco/kloak),
   [github.com/Whonix/kloak](https://github.com/Whonix/kloak).
