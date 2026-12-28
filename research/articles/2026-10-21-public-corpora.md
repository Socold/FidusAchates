# What content-free typing and pointer signals are worth on public data

*Working paper, not peer reviewed. Study of 21 October 2026, written up on 28 December 2026. Numbers and code: [research/results/2026-10-21-public-corpora](../results/2026-10-21-public-corpora/README.md).*

## One-page summary

| 0.096 | 0.129 | 0.286 |
|---|---|---|
| EER of the reference detector, as published | EER of the content-free typing model | EER of the pointer model, per session |

### Question

Once text and key codes are dropped, how well do typing and pointer movements still
separate people, on data that anyone can download?

### Method

The engine's code is run on the CMU keystroke benchmark (51 people, one password)
with the published protocol, and on the Balabit mouse corpus (10 people, 816
labelled test sessions). Intervals are 95 % bootstraps over people. No parameter is
tuned on the test data.

### Results

- The reference detector gives 0.096 (0.078 to 0.116), the published value: the
  measurement chain is valid.
- The typing model gives 0.115 with true key pairs and 0.129 (0.105 to 0.153) with
  classes from which text cannot be rebuilt.
- The pointer model is weak: 0.377 per segment, 0.286 (0.191 to 0.379) per session.
  Two users of ten are at chance level.
- A defect in the pairing of key presses and releases was worth 9 points of EER.

![Mean equal error rate and 95 % interval of each detector, on CMU and Balabit](../figures/eer-intervals.svg)

*Figure 1. Typing is a usable signal without content; the pointer, as modelled here, is a weak one.*

### What it means

Dropping content costs little on typing. The pointer needs a model of the shape of
movements, not more data of the same kind.

### Limits

One password typed 400 times is not free text. Balabit sessions go through a remote
desktop, and only half of its labels are public.

## 1. Typing

The protocol is that of Killourhy and Maxion [1]: for each of the 51 people, 200
repetitions to train, the next 200 as genuine, and 5 repetitions of each of the 50
others as impostors.

| Detector and representation | Features | Mean EER | Standard deviation |
|---|---|---|---|
| Scaled Manhattan, all timings | 31 | 0.0960 | 0.069 |
| Published [1] | 31 | 0.096 | 0.069 |
| Scaled Manhattan, holds and classed pairs | 20 | 0.0941 | 0.074 |
| Scaled Manhattan, means per class | 10 | 0.1223 | 0.083 |
| Keystroke expert, digraph classes | | 0.1287 | 0.088 |
| Keystroke expert, true digraphs | | 0.1152 | 0.079 |

**The price of privacy.** The engine never sees which keys are pressed, only a
biomechanical class of the pair: same finger, alternating hands, change of row.
Within the expert, true pairs gain 1.4 points. That is moderate, and most of the gap
with the reference detector comes from pooling holds.

**A mean hides people.** Errors range from 0.009 to 0.325 on the same password.

![EER of each of the 51 CMU subjects, sorted](../figures/cmu-subjects.svg)

*Figure 2. The same detector is nearly perfect for some people and poor for others.*

## 2. A defect found by comparison

The expert paired a key release with the last key press of the same class. When a
letter goes down before the previous one is up, the first press was overwritten and
two holds were wrong. This concerns 53.5 % of CMU repetitions.

| Keystroke expert | Before | After |
|---|---|---|
| Digraph classes | 0.2185 | 0.1287 |
| True digraphs | 0.1968 | 0.1152 |

No synthetic test had shown it. A reference value obtained by others did.

## 3. Pointer

Each user's template is fitted on their training sessions. Four signals are used:
speed, pause before a click, duration of a click, interval between wheel notches.

| Mean EER over 10 users | 1 segment | 5 segments | Session |
|---|---|---|---|
| Widened self-model as reference | 0.377 | 0.310 | 0.286 |
| Other users as reference | 0.379 | 0.311 | 0.289 |

Accumulating evidence helps, without rescuing the weakest users. Building the
reference from other users changes nothing here, which points to the signals
themselves. None describes the shape, curvature or acceleration of movements, on
which published detectors rely [2].

## 4. Implications

- Digraph classes stay the default: they cost little and carry no content.
- Typing carries the identity decision. The pointer must not decide alone.
- The shape of movements is the first candidate among new pointer signals.

## 5. Limits

CMU covers 9 key pairs in 6 classes, a narrow slice of the class space. Balabit
movements are grouped by the remote desktop and expressed in screen pixels, so
speeds are not comparable with a local recording. Its impostors are other users' data
placed in each user's folder. No alarm rate is reported, because setting a threshold
on the test sessions would be tuning on the test set.

## References

1. K. S. Killourhy and R. A. Maxion, *Comparing Anomaly-Detection Algorithms for Keystroke Dynamics*, DSN 2009, pp. 125-134, [doi:10.1109/dsn.2009.5270346](https://doi.org/10.1109/dsn.2009.5270346).
2. Li, Devlen and Hou, 2026, [arXiv:2611.23859](https://arxiv.org/abs/2611.23859).
3. Balabit Mouse Dynamics Challenge data set: [github.com/balabit/Mouse-Dynamics-Challenge](https://github.com/balabit/Mouse-Dynamics-Challenge).
