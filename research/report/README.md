# Recognising a person by their hands, locally: what two public corpora and one pilot support

*Research report, not peer reviewed. First published on 28 December 2026. Data and code: [research/results](../results), [lab](../../lab). Method: [evaluation protocol](../EVALUATION-PROTOCOL.md).*

## One-page summary

| 0.096 | 0.286 | 4.2 to 0.6 |
|---|---|---|
| EER on typing, CMU, equal to the published reference | EER on the pointer, Balabit, per session: weak | false alarms per 8 h in the pilot, once evidence is bounded |

### Question

Can one computer, on its own and without reading content, tell that its usual
user has been replaced, and how far can the answer be trusted?

### Method

Evidence from typing and pointing is summed as log-likelihood ratios and watched
by a sequential test. Error rates come from two public corpora, CMU (51 people,
typing) and Balabit (10 people, pointer), with bootstrap intervals over people.
Nuisance is measured on a single-participant pilot (n = 1, 79 hours of activity).

### Results

- Typing separates people as well as the literature says: EER 0.096 (95 % CI
  0.078 to 0.116). The pointer does so poorly: 0.286 (0.191 to 0.379).
- A typing rhythm is a credential: a forger is accepted 79 % of the time after
  observing 55 keystrokes.
- Bounding what one signal may say cuts false alarms by a factor of seven in the
  pilot, and lowers the share of impostors caught from 32 to 27 %.
- Habits after an unlock are not proven (EER 0.36).

![Mean equal error rate and 95 % interval of each detector, on CMU and Balabit](../figures/eer-intervals.svg)

*Figure 1. Typing is a usable signal; the pointer, as modelled here, is a weak one.*

### What it means

Typing carries usable evidence without content. The pointer model is weak, and a
system that knows only its owner cannot recognise a stranger. The next gain is in
other people recorded on the same hardware, not in more signals.

### Limits

No independent impostor has been measured on the pilot machine. Thresholds were
chosen on the days they are reported on. CMU is a single password.

## 1. Introduction

A password or a fingerprint verifies a person once. What happens afterwards, on a
session left open, is not verified. Continuous authentication addresses that gap
by watching how a person types and moves the pointer [1, 2, 3]. Two objections
come with it: such a tool could read everything, and its published error rates
rarely describe what a user would live with.

FidusAchates is a research prototype built around both objections. It runs on one
computer, opens no network connection, and drops key codes and text before
storage; typing is reduced to timings between classes of keys. Its decisions are
sums of evidence that can be read signal by signal. This report brings together
what its studies have measured between September and December 2026, including what
did not work.

### Research questions

| | Question | Section |
|---|---|---|
| RQ1 | How well do content-free typing and pointer signals separate people? | 5.1 |
| RQ2 | What is the nuisance for the legitimate user, and what reduces it? | 5.2 |
| RQ3 | What happens when no other person has been recorded? | 5.3 |
| RQ4 | Does a typing rhythm resist concealment, forgery and remote delivery? | 5.4 |
| RQ5 | Do habits (opening a session, reading) add usable evidence? | 5.5 |

## 2. Related work

**Typing.** Killourhy and Maxion compared fourteen detectors on 51 people typing
one password, and published both the data and the protocol [1]. Their scaled
Manhattan detector, with an EER of 0.096, is the reference used here. Free text is
harder to compare; Gunetti and Picardi laid its foundations [2]. A recent survey
covers the field [4].

**Pointer.** Ahmed and Traore introduced mouse dynamics as a biometric [3]. On the
Balabit data, Li, Devlen and Hou report mean EERs of 5.21 % and 12.70 % depending
on the protocol, and find a single sample of 125 events impractical on its own [5].
The figures in this report are far from that level, with a much simpler model.

**Sequential decision.** Wald's test decides between two hypotheses that hold from
the start [6]. Here the change happens at an unknown moment, which is the problem
addressed by Page's cumulative sum [7], shown to be asymptotically optimal by
Lorden [8] and optimal in Lorden's sense by Moustakides [9].

**Attacks.** Synthetic forgeries built from population or victim statistics have
long been known to weaken typing verification [10, 11], and generated trajectories
evade pointer models [12]. In the other direction, random delays were proposed to
protect typists from identification [13].

**Evaluation.** Eberz and colleagues reviewed the field and showed that common
practices, such as training on future data or on the impostors of the test,
underestimate errors [14]. TWOS offers sessions where one person really takes over
from another [15]; access to it requires an agreement, and it is not used here.

**Position of this work.** The components are known. The contribution is their
combination under strict constraints (local, content-free, additive, reproducible
from committed files), and the publication of negative results alongside the
others.

## 3. System under study

![From device events to two separate outputs](../figures/pipeline.svg)

*Figure 2. Processing chain. Identity and attribution are two separate answers.*

For each window of activity, each signal *i* contributes a log-likelihood ratio,
expressed in decibans:

```
E  =  Σ 10 · log10( p(x_i | someone else) / p(x_i | owner) )
S  =  max(0, S + E)          alarm when S ≥ 35 dB
```

Positive evidence accuses, negative evidence vouches. Since E is a sum, the
contribution of each signal to an alarm can be read directly. Two bounds were
added after the measurements of section 5.2: one signal may accuse by no more than
10 dB per window, and may vouch by no more than 1 dB when no other person is
available for comparison (section 5.3).

A second channel, attribution, looks for remote or automated input from
structural facts (virtual devices, near-simultaneous events, activity without
input). It needs no enrolment and is never merged with identity.

## 4. Material and method

### 4.1 Data

| Source | People | Content | Used for |
|---|---|---|---|
| CMU keystroke benchmark [1] | 51 | One password, 400 repetitions each | Typing, concealment, forgery, remote delivery |
| Balabit mouse challenge [16] | 10 | Remote administration sessions, 816 labelled test sessions | Pointer, reading habits, reference population |
| Single-participant pilot | 1, and 1 guest | Reduced traces: 79 clock hours with activity over 10 days for false alarms; one 14-minute guest session, pointer only | Nuisance, habits, case study |

Neither corpus is redistributed. The pilot traces are personal data and are not
published; only aggregates are ([data management plan](../OPEN-SCIENCE.md)).

### 4.2 Protocols

- **CMU.** The published protocol: train on the first 200 repetitions, test on the
  last 200, with the first 5 repetitions of each other person as impostors.
- **Balabit.** Template fitted on the training sessions of each user; test on the
  sessions with a public label.
- **Pilot.** Each day is scored by a model that has not seen it. Simulated
  impostors are the participant's own data distorted by 10 to 40 %.
- **Simulated attacks** (kloak, buffers, remote paths, forgeries) are applied to
  CMU with fixed seeds.

### 4.3 Statistics

- The equal error rate (EER) is computed per person, then averaged.
- **Intervals over people.** When results per person are available, 95 % intervals
  come from a percentile bootstrap of 10,000 draws over people, with a fixed seed.
  When only the mean and standard deviation were kept, a Student interval over the
  51 subjects is given.
- **Counts.** Proportions carry a Wilson [17] or Clopper-Pearson [18] interval, as
  stated; alarm rates, a Poisson interval.
- Identification and acceptance rates of section 5.4 are means over 51 people
  without an interval, because results per person were not kept. This departs from
  the project's own protocol.

## 5. Results

### 5.1 Separating people (RQ1)

| Corpus | Detector | Mean EER | 95 % CI | Worst person |
|---|---|---|---|---|
| CMU | Scaled Manhattan, 31 features | 0.096 | 0.078 to 0.116 | 0.325 |
| CMU | Keystroke expert, true digraphs | 0.115 | 0.094 to 0.138 | 0.300 |
| CMU | Keystroke expert, digraph classes | 0.129 | 0.105 to 0.153 | 0.336 |
| Balabit | Pointer expert, one segment | 0.377 | 0.307 to 0.438 | 0.494 |
| Balabit | Pointer expert, whole session | 0.286 | 0.191 to 0.379 | 0.514 |

**The measurement chain is valid.** The reference detector reproduces the published
0.096 [1].

**Privacy has a measurable price.** Replacing key pairs with biomechanical classes,
so that no text can be rebuilt, moves the mean EER from 0.115 to 0.129. The two
intervals overlap widely; the difference is an estimate, not a demonstrated effect.

**A mean hides people.** Individual errors range from 0.009 to 0.325 on the same
password (Figure 3). A deployment decision based on the mean would be wrong for a
part of its users.

![EER of each of the 51 CMU subjects, sorted](../figures/cmu-subjects.svg)

*Figure 3. The same detector is nearly perfect for some people and poor for others.*

**The pointer is weak.** Accumulating a session helps (0.377 to 0.286) without
rescuing the two users at chance level. The model describes speeds, pauses and
clicks, not the shape of movements, on which better results rely [5].

**One defect was worth more than any model choice.** Holds were paired with the
wrong key when two keys of the same class overlapped, which concerns 53.5 % of CMU
repetitions. The correction took the expert from 0.218 (0.183 to 0.254) to 0.129.
It was found only because a public corpus gave a point of comparison.

### 5.2 Nuisance to the legitimate user (RQ2)

As first deployed in the pilot, the detector raised 8.0 alarms per 8 hours. Among
its 79 alarms, 68 occurred without a single key typed, and 19 came from a single
window. Two causes explain most of it: one signal could accuse without limit, and
the impostor reference was a single guest.

![Share of impostor stretches caught against false alarms per 8 hours, for each threshold](../figures/false-alarms.svg)

*Figure 4. Bounding the evidence moves the operating point more than raising the threshold.*

| Configuration (fresh model, without the guest reference) | False alarms per 8 h | Simulated impostors caught |
|---|---|---|
| No bounds, 25 dB | 4.15 | 37 of 116, 32 % (24 to 41) |
| Both bounds, 25 dB | 1.62 | 43 of 116, 37 % (29 to 46) |
| Both bounds, 35 dB, retained | 0.61 | 31 of 116, 27 % (20 to 35) |

On Balabit, with real other people, the same change takes false alarms from 31.1 to
1.9 per 8 active hours, and the share of stretches caught from 58 to 35 %.

At the retained setting, six alarms in 79 hours give a 95 % interval of 0.2 to 1.3
per 8 hours. The target of fewer than one is **met on these days, not proven**: the
bounds and the threshold were chosen on the same days.

### 5.3 The missing population (RQ3)

A likelihood ratio needs a model of "someone else". Without one, the engine uses a
widened copy of the owner's model. Any ordinary hand then lies near the centre and
earns evidence in favour of the owner: a consenting guest was never reported
([article](../articles/2026-11-14-mouse-vouching.md)).

![False alarms, simulated impostors caught and guest sessions alarmed, for each cap](../figures/vouch-cap.svg)

*Figure 5. Limiting what an uninformative reference may say in favour of the owner.*

Capping this evidence at 1 dB makes the guest raise an alarm in 3 of 6 replayed
sessions (95 % CI 12 to 88 %), with twice as many false alarms.

The alternative is a reference built from other people. On Balabit, with signals
that depend little on hardware, it lowers the mean session EER from 0.402 to 0.280.
The mean difference is -0.121 (95 % CI -0.181 to -0.062), and nine users of ten
gain.

![Session EER of each Balabit user, with the widened self-model and with other people as reference](../figures/balabit-users.svg)

*Figure 6. Knowing other people helps nine users of ten.*

**The gain did not transfer.** On the pilot machine, the same public reference does
not widen the gap between the guest and the owner (1.65 dB per round of signals,
against 1.73 with the fallback). It is therefore switched off. The level of 0.402
is not comparable with the 0.286 of section 5.1: signals and scoring differ.

### 5.4 Concealing, forging and relaying a rhythm (RQ4)

**Random delays do not hide a session.** With kloak at its default 100 ms,
identification among 51 people falls from 48 to 22 % on 11 keys, and is back at
68 % after 220 keys. The corresponding EER is 0.062 (0.041 to 0.083), against 0.048
(0.029 to 0.067) without protection
([article](../articles/2026-11-04-kloak.md)).

![Identification against the number of repetitions averaged](../figures/kloak-averaging.svg)

*Figure 7. Averaging undoes zero-mean noise.*

**Real decoupling costs latency.** Chance level is reached at 1.4 s of mean lag per
key ([article](../articles/2026-11-04-hiding-for-real.md)).

**A rhythm can be stolen, or simply observed.** A forger holding the template is
accepted 89 % of the time by the keystroke expert, and 79 % after 55 observed
keystrokes, against 13 % for an ordinary impostor
([article](../articles/2026-11-04-stolen-rhythm.md)).

![Share of forged attempts accepted by each detector](../figures/forgery.svg)

*Figure 8. Observing 55 keystrokes is almost as good as stealing the template.*

**Texture exposes part of the forgers.** Correlations between timings, scored over
50 attempts, detect a template forger with an EER of 0.01, but not a forger holding
the full covariance (0.66)
([article](../articles/2026-11-04-session-texture.md)).

**A distant path shows, unless it is smoothed.** Near-simultaneous events reveal a
150 ms path with an EER of 0.035 on 11 keys. A 250 ms jitter buffer erases this
trace, but leaves the impostor as exposed as a local one: 9.0 % accepted, against
9.6 %
([hop](../articles/2026-11-04-remote-hand.md),
[smoothing](../articles/2026-11-04-delivery.md)).

### 5.5 Habits (RQ5)

**Opening a session: not proven.** On 20 openings judged in the pilot, the first
actions after an unlock are told apart from ordinary returns with an EER of 0.362,
and 3 of 20 are wrongly called unusual (95 % CI 3 to 38 %, Clopper-Pearson). The
bar set beforehand was 0.25 and 10 %. The indication is displayed and does not
count in the decision.

**Reading: weak, but not empty.** Six signals were measured on Balabit over groups
of ten episodes.

![Mean and worst-user EER of each reading-habit signal](../figures/reading-signals.svg)

*Figure 9. No reading signal is sufficient alone; the direction of scrolling is worse than chance.*

Pointer rest and scrolling style do better than following the line or highlighting,
which agrees with eye-tracking studies where the pointer follows the text only 2.5 %
of the time [19]. The six together reach 0.285. The three best reach 0.340, a figure
that is optimistic, since they were chosen on the same users.

## 6. Discussion

**Bounding evidence matters more than adding signals.** The largest gain in nuisance
came from limiting what a single signal may say, which costs one line of arithmetic.
Log-likelihood ratios assume that models are right in their tails; they are not, and
an unbounded sum lets the worst-modelled signal decide.

**The binding constraint is people, not signals.** Three separate results point the
same way: the guest who was never seen, the public reference that did not transfer,
and reading signals that fail without other people. More signals compared with an
uninformative reference would add noise.

**A behavioural template is a secret.** It must be sealed at rest, and timing should
be read together with the origin of the input.

**What the results do not say.** They do not show that the prototype detects a real
intruder on a real workstation. No independent impostor has been measured there.

## 7. Threats to validity

- **External.** One password on CMU, ten people on Balabit, one participant in the
  pilot. Free text, other languages, touchpads and motor impairments are not covered.
- **Construct.** Simulated impostors are distorted copies of one person. They are not
  independent people and measure sensitivity, not detection. Simulated network paths
  and devices are models.
- **Internal.** The vouching cap was chosen on the guest's session, and the bounds and
  threshold on the days reported. Reading signals were selected on the users they are
  evaluated on.
- **Statistical.** Balabit intervals rest on ten people who also serve as impostors to
  one another, so they are probably too narrow. No correction for multiple comparisons
  is applied. Texture EERs are pooled over victims and carry no interval.
- **Researcher.** The author of the system is also its evaluator, and the studies were
  not preregistered. Committed results and code are the mitigation.

## 8. Ethics and privacy

The guest gave explicit consent, recorded before collection. Behavioural templates
are biometric data under article 4(14) of the GDPR; the project does not claim they
are anonymous. Published files contain aggregates only. The tool is not designed to
measure work, presence or performance ([privacy](../../docs/05-PRIVACY.md)).

Attack results are published because they concern known techniques on a public
benchmark, and because they justify protections already in place in the prototype.

## 9. Reproducibility

Every figure is drawn by [`research/figures/build.py`](../figures/build.py) from
files committed in [`research/results`](../results), with the Python standard
library. The test suite checks that the drawings match the data. Each results folder
gives its command, seeds and limits. Results on CMU and Balabit can be recomputed
after downloading the corpora; pilot results cannot, because the traces are private.

## 10. Conclusion and next steps

Typing carries usable evidence without content; the pointer, as modelled, carries
little; and a system that knows only its owner cannot recognise a stranger. In order
of priority:

1. Record at least two consenting guests on the same machine, typing and pointing.
2. Confirm the false-alarm rate on new days, with the setting frozen beforehand.
3. Model the shape of pointer movements.
4. Keep results per person in every study, so that each rate carries its interval.
5. Request access to TWOS for real takeover sessions.

## References

1. K. S. Killourhy and R. A. Maxion, *Comparing Anomaly-Detection Algorithms for Keystroke Dynamics*, DSN 2009, pp. 125-134. [doi:10.1109/dsn.2009.5270346](https://doi.org/10.1109/dsn.2009.5270346)
2. D. Gunetti and C. Picardi, *Keystroke Analysis of Free Text*, ACM TISSEC 8(3), 2005, pp. 312-347. [doi:10.1145/1085126.1085129](https://doi.org/10.1145/1085126.1085129)
3. A. A. E. Ahmed and I. Traore, *A New Biometric Technology Based on Mouse Dynamics*, IEEE TDSC 4(3), 2007, pp. 165-179. [doi:10.1109/tdsc.2007.70207](https://doi.org/10.1109/tdsc.2007.70207)
4. Shadman et al., *Keystroke Dynamics: Concepts, Techniques, and Applications*, ACM Computing Surveys 57(11), 2025. [doi:10.1145/3733103](https://doi.org/10.1145/3733103)
5. Li, Devlen and Hou, 2026. [arXiv:2611.23859](https://arxiv.org/abs/2611.23859)
6. A. Wald, *Sequential Tests of Statistical Hypotheses*, Annals of Mathematical Statistics 16(2), 1945, pp. 117-186. [doi:10.1214/aoms/1177731118](https://doi.org/10.1214/aoms/1177731118)
7. E. S. Page, *Continuous Inspection Schemes*, Biometrika 41(1-2), 1954, pp. 100-115. [doi:10.1093/biomet/41.1-2.100](https://doi.org/10.1093/biomet/41.1-2.100)
8. G. Lorden, *Procedures for Reacting to a Change in Distribution*, Annals of Mathematical Statistics 42(6), 1971, pp. 1897-1908. [doi:10.1214/aoms/1177693055](https://doi.org/10.1214/aoms/1177693055)
9. G. V. Moustakides, *Optimal Stopping Times for Detecting Changes in Distributions*, Annals of Statistics 14(4), 1986, pp. 1379-1387. [doi:10.1214/aos/1176350164](https://doi.org/10.1214/aos/1176350164)
10. D. Stefan, X. Shu and D. Yao, *Robustness of Keystroke-Dynamics Based Biometrics against Synthetic Forgeries*, Computers & Security 31(1), 2012, pp. 109-121. [doi:10.1016/j.cose.2011.10.001](https://doi.org/10.1016/j.cose.2011.10.001)
11. A. Serwadda and V. V. Phoha, *Examining a Large Keystroke Biometrics Dataset for Statistical-Attack Openings*, ACM TISSEC 16(2), 2013. [doi:10.1145/2516960](https://doi.org/10.1145/2516960)
12. Tan, Iacovazzi, Homoliak, Elovici and Binder, 2019. [arXiv:1905.11831](https://arxiv.org/abs/1905.11831)
13. J. V. Monaco and C. C. Tappert, *Obfuscating Keystroke Time Intervals to Avoid Identification and Impersonation*, 2016. [arXiv:1609.07612](https://arxiv.org/abs/1609.07612)
14. S. Eberz, K. B. Rasmussen, V. Lenders and I. Martinovic, *Evaluating Behavioral Biometrics for Continuous Authentication*, ASIA CCS 2017, pp. 386-399. [doi:10.1145/3052973.3053032](https://doi.org/10.1145/3052973.3053032)
15. Harilal et al., *TWOS*, International Workshop on Managing Insider Security Threats, 2017, pp. 45-56. [doi:10.1145/3139923.3139929](https://doi.org/10.1145/3139923.3139929)
16. Balabit, *Mouse Dynamics Challenge* data set. [github.com/balabit/Mouse-Dynamics-Challenge](https://github.com/balabit/Mouse-Dynamics-Challenge)
17. E. B. Wilson, *Probable Inference, the Law of Succession, and Statistical Inference*, JASA 22(158), 1927, pp. 209-212. [doi:10.1080/01621459.1927.10502953](https://doi.org/10.1080/01621459.1927.10502953)
18. C. J. Clopper and E. S. Pearson, *The Use of Confidence or Fiducial Limits Illustrated in the Case of the Binomial*, Biometrika 26(4), 1934, pp. 404-413. [doi:10.1093/biomet/26.4.404](https://doi.org/10.1093/biomet/26.4.404)
19. J. Huang, R. W. White and G. Buscher, *User See, User Point: Gaze and Cursor Alignment in Web Search*, CHI 2012, pp. 1341-1350. [doi:10.1145/2207676.2208591](https://doi.org/10.1145/2207676.2208591)
