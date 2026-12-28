# 09 - Study: the input path, from the hands to the recorder

*3 to 4 November 2026. Sections 3 to 5 summarise the published results; the figures are in `research/results/2026-11-04-*`.*

FidusAchates recognises a person by how they type and move the pointer. That
only means something if what the recorder reads is that person's hands,
unaltered, and if what it keeps about them stays theirs. The literature on
keystroke de-anonymisation raises, from the outside, the questions that matter
from the inside: can the rhythm be hidden, can hiding be seen, can a remote hand
be told from a local one, and what is a rhythm worth to someone who copies it.

Six write-ups go with this study:
[Does kloak hide a typing rhythm?](../research/articles/2026-11-04-kloak.md),
[Cost and visibility of hiding a typing rhythm](../research/articles/2026-11-04-hiding-for-real.md),
[Detecting a remote desktop session from key timing](../research/articles/2026-11-04-remote-hand.md),
[Forging a typing rhythm from a stolen or observed template](../research/articles/2026-11-04-stolen-rhythm.md),
[Detecting a forged typing rhythm over a session](../research/articles/2026-11-04-session-texture.md),
[Three ways to evade input path signals](../research/articles/2026-11-04-delivery.md).

---

## 1. Questions

| # | Question | Why it matters here |
|---|---|---|
| Q1 | Does random jitter (kloak) hide a typist? | A legitimate privacy tool on the same machine would also blind the verifier. |
| Q2 | Can such a tool be seen in the timing? | If it can, it is a signal; if it cannot, it is a blind spot. |
| Q3 | Does re-timing keys on a schedule hide a typist, and at what cost? | The serious version of Q1, and the textbook way to defeat behavioural verification. |
| Q4 | Does a remote-desktop hop show in the timing (E11)? | Remote takeover is in the threat model. |
| Q5 | What does a forger gain from the template, or from observing its owner? | The rhythm is a credential. |
| Q6 | Can a forgery be caught by its texture over a session? | The obvious defence against Q5. |
| Q7 | Does what the recorder reads, and keeps, belong to its owner only? | Raised by deploying the answers. |

## 2. Method

**Data.** The CMU keystroke benchmark (Killourhy and Maxion 2009: 51 people,
one password, 400 repetitions each, hold and latency columns) for everything
that needs many people, under the published protocol (first 200 repetitions to
train, last 200 as genuine, first 5 of each other person as zero-effort
impostors). Reduced traces from the single-participant pilot, 12 days, 614
segments with at least 15 holds, for the thresholds the live daemon uses: a
figure that only holds on CMU is not allowed to raise an alert on a real
machine.

**Models of the input path.** kloak's published schedule; a buffer releasing
keys on a fixed clock or on a donor's rhythm, never before a key is typed; a
remote hop (16 ms frames, ordered packets, log-normal delay); a jitter buffer;
an inline device on a 1 ms or 8 ms polling grid. All are simulated and seeded
(`fidus_lab.kloak`, `fidus_lab.input_paths`, `fidus_lab.delivery_eval`).

## 3. Findings

| # | Answer | Key figure |
|---|---|---|
| Q1 | On a short sample only; averaging removes the noise | Identification at 100 ms: 22 % on 11 keys, 68 % on 220 |
| Q2 | Yes at the delays that protect, no at those that do not | EER 0.047 on 55 keys at 100 ms, 0.42 at 25 ms |
| Q3 | Yes, if the schedule is slower than nearly every gap | Chance identification at 1.4 s of mean lag |
| Q4 | Yes over a long path, hardly over a LAN, no if delivery is smoothed | EER 0.035, 0.29 and 0.47 on 11 keys |
| Q5 | Nearly everything, on a fixed password | 89 % accepted with the template, 79 % after 55 observed keys |
| Q6 | Yes against a template of spreads, not against the full covariance | EER 0.01 and 0.66 over 50 attempts |
| Q7 | Only if templates are sealed and secret input is dropped | [10-SECURITY-REVIEW](10-SECURITY-REVIEW.md), section 2 |

## 4. What changed in the tool

- Templates and closed traces are sealed at rest, with the key held in the
  session keyring ([10-SECURITY-REVIEW](10-SECURITY-REVIEW.md)).
- E11 watches the share of near-simultaneous key events over eight segments. Its
  threshold, 0.08, sits above the highest rolling mean of the pilot traces
  (0.058). In simulation it flags a 150 ms path in 80 % of windows, a 40 ms path
  in 4 %, and a LAN never.
- E23 reports a blinded recorder from the compositor's idle time.
- The re-timing cue is not used for alerts: on free text the spread of an
  ordinary user's holds overlaps the one kloak produces.

## 5. Residual risks

- A remote operator behind a jitter buffer leaves no usable timing trace on a
  short sample; only identity and the shell's signals (E20, E21) remain.
- An inline device on the keyboard's own polling grid is invisible.
- A forger holding the full covariance passes the texture test.
- Everything about forgery is measured on one fixed password; free text is not
  measured.
