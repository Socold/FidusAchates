# Right on average, wrong in texture: catching a forgery over a session

*Working paper, not peer reviewed. First published on 4 November 2026, revised on 28 December 2026. Numbers and code: [research/results/2026-11-04-session](../results/2026-11-04-session/README.md).*

## One-page summary

| 0.20 to 0.01 | 0.35 | 0.66 |
|---|---|---|
| EER against a template forger, from 1 to 50 attempts | against a forger who observed 50 repetitions | against one holding the full covariance: not caught |

### Question

A forged rhythm passes attempt by attempt. Does it still hold up when a whole
session is examined?

### Method

For each of 51 CMU subjects, a model with the full covariance between the 21
timings of the password is compared with one holding the spreads alone. The
difference, called texture, is averaged over windows of 1 to 50 attempts, for
five forgers of increasing knowledge.

### Results

- A usual template holds centres and spreads, not the way timings move together.
  Its forger falls from an EER of 0.20 to 0.01 over 50 attempts.
- A forger who observed the victim is caught less well: 0.22 after 5 observed
  repetitions, 0.35 after 50.
- A forger holding the full covariance is past the test (0.66, worse than chance).

![Detection error against window length, one line per forger](../figures/texture.svg)

*Figure 1. Length exposes a forger who lacks the correlations, and no other.*

### What it means

Texture is worth scoring at session level. The covariance it needs then becomes
the most valuable thing to steal, so the defence depends on sealing the
template.

### Limits

The same eleven keys every time; how much texture survives in free text is not
measured; EERs are pooled over victims and carry no confidence interval.

## 1. Texture

Each repetition of the CMU password is 21 timings: how long each key is held,
and the gap from one key going down to the next. A usual template stores, for
each timing, a centre and a spread. What it does not hold is how the timings
move together. A slow repetition is slow almost everywhere, not on three keys at
random, and some pairs are tied because the same finger or the same hand does
both. A forger drawing each timing on its own gets every one of them right and
the way they move together wrong.

For each of the 51 people, a model with the full covariance between timings is
fitted next to one with the spreads alone. The texture of one attempt is how
much more likely it is under the first than under the second: positive when the
attempt carries the person's correlations. A second cue tracks how the overall
speed of one attempt follows the previous one, since a real sitting drifts.

## 2. Results

Detection error (EER) between the victim's own later repetitions and the
forger's, over windows of consecutive attempts. 0.5 is a coin toss.

| Forger | 1 attempt | 10 attempts | 50 attempts |
|---|---|---|---|
| Template of centres and spreads | 0.20 | 0.05 | 0.01 |
| The victim's own spreads, drawn independently | 0.22 | 0.10 | 0.04 |
| Observed 5 repetitions | 0.33 | 0.27 | 0.22 |
| Observed 50 repetitions | 0.38 | 0.35 | 0.35 |
| Holds the full covariance | 0.48 | 0.61 | 0.66 |

**A forgery that passes attempt by attempt is easy to catch over a session.**
The template forger's texture is flat, and averaging makes that clearer. Nothing
in the template helps: the correlations are not there to steal.

**A forger who observed the victim is caught less well.** Five observed
repetitions are too few to estimate 21 by 21 correlations, so that forger falls
back on spreads and is caught at 0.22 over fifty attempts. Fifty are enough to
recover part of the structure, and the error rises to 0.35. A page that times
keys for long enough collects the texture along with the rhythm.

**A forger holding the full model is past this test.** Above 0.5, the forgery
looks more like the model than the victim does a few days later: a person drifts
from their own training, a sample drawn from the model does not. Copying the
speed drift as well is trivial for such a forger, and the speed cue on its own
never did better than 0.28 against anyone.

## 3. Implications for FidusAchates

- **Store the covariance, score the texture.** It costs 21 by 21 numbers per
  template and catches the plain template forger. It belongs next to the
  keystroke expert as a session-level signal, read over a window.
- **That covariance is then the most valuable thing to steal.** A template
  with correlations is a better forging kit than one without, so the texture
  defence depends on sealing at rest.
- **Speed drift is not worth a signal.** A real sitting drifts, but not enough
  to tell from independent draws, and a forger reproduces it easily.
- **Provenance still carries the weight against the strongest forger**, who is
  limited only by how the timings are emitted.

## 4. Limits

CMU is one password, so the correlations are between the same eleven keys
every time. In free text they have to be pooled by digraph class, and how much
of the texture survives that pooling is not measured here. The genuine windows
are CMU's last two sessions, days after the four used for training, so
day-to-day drift is already in the numbers; months of it are not. The EERs are
pooled over victims and carry no confidence interval.

## References

1. K. S. Killourhy and R. A. Maxion, *Comparing Anomaly-Detection Algorithms for
   Keystroke Dynamics*, DSN 2009, pp. 125-134,
   [doi:10.1109/dsn.2009.5270346](https://doi.org/10.1109/dsn.2009.5270346).
2. D. Stefan, X. Shu and D. Yao, *Robustness of Keystroke-Dynamics Based Biometrics
   against Synthetic Forgeries*, Computers & Security 31(1), 2012, pp. 109-121,
   [doi:10.1016/j.cose.2011.10.001](https://doi.org/10.1016/j.cose.2011.10.001).
