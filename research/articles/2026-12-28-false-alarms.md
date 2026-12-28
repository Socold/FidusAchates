# Causes and reduction of false alarms

*28 December 2026. [Data and code](../results/2026-12-28-false-alarms/README.md). Not peer reviewed.*

## Summary

### Question

What raised the false alarms in the pilot, and what does it cost to remove them?

### Method

Ten days of a single-participant pilot (79 clock hours with activity) are replayed, each day scored by a model that has not seen it. Impostors are the participant's data distorted by 10 to 40%. The same settings are applied to Balabit, with ten real people.

### Results

- One signal could accuse without limit, up to 120 dB in a window for an alarm at 25. Of 79 alarms, 68 rose without a key being typed.
- Bounding each signal to 10 dB against the owner and 1 dB in favour, with an alarm at 35 dB, takes a fresh model from 4.2 to 0.6 alarms per 8 hours (95% CI 0.2 to 1.3), and detection from 32 to 27%.
- On Balabit, alarms fall from 31.1 to 1.9 per 8 active hours, and detection from 58 to 35%.

![Share of impostor stretches caught against false alarms per 8 hours, for each threshold](../figures/false-alarms.svg)

*Figure 1. Share of impostor stretches caught against false alarms per 8 hours, for each alarm threshold.*

### Conclusion

A sum of log-likelihood ratios depends on the tails of each model, where the model is least accurate. Bounding each term reduces false alarms more than raising the threshold.

### Limits

Bounds and threshold were chosen on the days reported. Six alarms are a small count. Simulated impostors are not other people. Replayed with the rest of the last day, the rate rises to 1.7 (section 6).

## 1. Observation

As deployed, the detector raised 8.0 alarms per 8 hours, 79 in 79 hours, with a saved model and a reference built from a single guest. The replay finds the rate of the live log, which makes the causes open to study.

## 2. Causes

| Cause | Evidence |
|---|---|
| A signal could accuse without limit | 68 of 79 alarms without a key typed, 19 in a single window; pointer speed and wheel rhythm bring nearly all of it |
| A single guest served as reference | Without it, 3.7 alarms per 8 hours instead of 8.0 |
| The model in use was an old one | With the corrections, 1.7 with the saved model, 0.6 with a fresh one |

## 3. Correction

As deployed, 61 simulated impostors of 116 were caught (53%). With a fresh model and without the guest reference:

| Fresh model, no guest reference | False alarms per 8 h | Simulated impostors caught (95% CI) |
|---|---|---|
| No bounds, 25 dB | 4.15 | 37 of 116 (24 to 41%) |
| Both bounds, 25 dB | 1.62 | 43 of 116 (29 to 46%) |
| Both bounds, 30 dB | 1.11 | 38 of 116 (25 to 42%) |
| Both bounds, 35 dB, retained | 0.61 | 31 of 116 (20 to 35%) |
| Both bounds, 40 dB | 0.41 | 25 of 116 (15 to 30%) |

At the same threshold of 25 dB, bounds alone divide alarms by more than two without lowering detection. The threshold then trades one for the other. Bounding only what accuses, and leaving what vouches unbounded, gives the same 0.61 alarms but catches 8 impostors of 116: favourable evidence must be bounded too.

## 4. External check

On Balabit, the setting retained in the pilot is applied unchanged. Alarms fall from 31.1 to 1.9 per 8 active hours, 66 to 4 alarms in 17 hours. The share of stretches caught falls from 58 to 35%. The direction is the same with real people; the loss of detection is larger.

## 5. Discussion

The bound on what accuses is close in spirit to robust statistics: no observation may weigh more than a fixed amount. It has a cost, since a signal that is really decisive is bounded too. It is accepted here because the error of a false alarm is certain and frequent, whereas the models are not reliable enough to deserve unlimited trust.

The project's target is fewer than one alarm per 8 hours. It is met on these days, not proven: the interval goes up to 1.3. Confirmation requires new days, a setting frozen beforehand and a label on each alarm.

## 6. Follow-up: the result did not hold on the rest of the day

The same evening, the rest of the day was added and everything was replayed: 17 alarms in 82 clock hours, or 1.7 per 8 hours, 14 of them on that single day. The target of less than one is therefore not met ([data](../results/2026-12-28-calibration/README.md)).

Two causes were found. A mouse button was set up to send a shortcut through a virtual keyboard, with keys held for 0 ms: the engine took this for another hand. Such input is now left out, which gives 1.2 per 8 hours. The other cause remains: a signal can accuse by 10 dB but confirm by 1 dB only, so a normal but less frequent gesture, such as slow scrolling, adds up against the owner. About a third of the windows with scrolling were in this case.

Giving less weight to the signals that accuse their owner was tested. It leaves 1 alarm, but only 9 simulated impostors out of 140 are caught instead of 44. At a similar number of alarms it does no better, so it is not adopted.

## 7. Limits

One participant. The bounds and the threshold were chosen on the days they are measured on. The intervals on detection treat stretches as independent, which they are not entirely. The simulated impostors are distortions of one person and measure sensitivity, not detection of others.

## References

1. E. S. Page, *Continuous Inspection Schemes*, Biometrika 41(1-2), 1954, pp. 100-115, [doi:10.1093/biomet/41.1-2.100](https://doi.org/10.1093/biomet/41.1-2.100).
2. G. V. Moustakides, *Optimal Stopping Times for Detecting Changes in Distributions*, Annals of Statistics 14(4), 1986, pp. 1379-1387, [doi:10.1214/aos/1176350164](https://doi.org/10.1214/aos/1176350164).
3. E. B. Wilson, *Probable Inference, the Law of Succession, and Statistical Inference*, JASA 22(158), 1927, pp. 209-212, [doi:10.1080/01621459.1927.10502953](https://doi.org/10.1080/01621459.1927.10502953).
