# Limits of the decision engine on synthetic typists

*Study of 20 September 2026, written up on 28 December 2026. Data and code: [first validation](../results/2026-09-20-synthetic-validation/README.md), [off-model validation](../results/2026-09-20-off-model-validation/README.md), [remedies](../results/2026-09-20-off-model-remedies/README.md). Not peer reviewed.*

## Summary

### Question

The decision engine works on data drawn from the model it assumes. What happens when the owner does not follow that model?

### Method

Synthetic typists only. After a first check on log-normal typists, the owner is replaced by one built to break the assumptions: two hold regimes, bursts, long pauses, corrections, outliers. Two impostors are tested, one distinct and one close, over 60 sessions each, then two remedies on the same seeds.

### Results

- On data that follows the model, the error is 0.9% per segment. This checks the program, not its performance.
- Off the model, there is no false alarm (0 of 60), but the close impostor is never caught (0 of 60, 95% CI 0 to 6%).
- A two-component mixture per signal brings detection to 47% (35 to 59%).
- One template per regime catches every impostor who mixes the owner's two regimes, a case where mixtures alone catch none.

![Share of synthetic impostors caught before and after each remedy](../figures/synthetic-remedies.svg)

*Figure 1. Share of synthetic impostors caught before and after each remedy.*

### Conclusion

A model that is too wide raises no false alarm but lets impostors in. Closing the rest of the gap requires a reference built from other people.

### Limits

Synthetic data throughout. Real two-regime users and real close impostors may differ in kind. Intervals reflect the sampling of sessions, not of people.

## 1. First validation

Two synthetic typists with log-normal holds and gaps stand in for an owner and an impostor. Over 40 sessions of each, in segments of about 40 keystrokes, the equal error rate is 0.9% per segment and the impostor is detected after 1.1 segments on average, with no false alarm in 320 genuine segments.

These figures show that the parts work together. They do not measure performance, because the generator is the model that the engine assumes.

## 2. Leaving the model

The second owner has bimodal hold times, bursty gaps with long pauses, a share of corrections and heavy-tail outliers. No other person is enrolled, which is the situation of a real machine at first. The reference is then a widened copy of the owner's own model.

| | Result |
|---|---|
| False alarms, 60 genuine sessions | 0% |
| Distinct impostor, 60 sessions | 100%, after 1 segment |
| Close impostor, 60 sessions | 0% |

Two mechanisms add up. A bimodal owner inflates the fitted spread, so the accepted region swallows anyone near the centre. And the widened reference barely disagrees with the owner's model near that centre, so the evidence stays close to zero whoever is typing.

## 3. Two remedies

A mixture per signal, when the two regimes are mixed within a segment. It is kept only if it wins on the Bayesian information criterion and if its components are separated. The reference is scaled from the spread within a regime, no longer from the envelope. Detection of the close impostor goes from 0 to 47%, with a median delay of 6 segments. The rest is overlap that the data itself does not separate.

One template per regime, when a whole segment belongs to one regime, as with two keyboards. A mixture makes each signal bimodal on its own, so an impostor who has the holds of one regime and the rhythm of the other is plausible signal by signal. No single regime of the owner has that combination. Detection goes from 0 to 100%, after 1 segment.

## 4. Lessons

- The defect was invisible as long as synthetic owners had one regime and impostors were far away.
- Measured signals are not independent: the latency between two key presses is a hold plus a gap. A mixed impostor has to be built on the measured signals; a first attempt was detected for the wrong reason.
- Regimes help only when they are well separated. With 1.2 standard deviations between them on one signal, the impostor borrows the regime where the mismatch is mild.
- The widened reference is a stopgap. Its cost was measured later on a real guest, in [a separate article](2026-11-14-mouse-vouching.md).

## 5. Limits

Everything here is synthetic. Sessions of one condition share the same enrolment, so the intervals understate the uncertainty. The 47% is a number to beat with a real population of other people, not an expected performance.
