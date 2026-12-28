# Analysis plan: signals that accuse their owner

Written after finding the causes of the false alarms of 28 December, before measuring any remedy.

## Causes found on the pilot

1. A mouse button set up in Solaar sends a shortcut through a virtual keyboard, held 0 ms. The engine judged this timing as the owner's.
2. A signal may accuse by 10 dB per window and vouch by 1 dB only. The model of the wheel moved to a mixture in mid-December, and since then about a third of the owner's own windows are accused by it, on the days it learned from as well.

## Remedies

1. Events from a virtual device are left out of the identity signals, when learning and when judging. The Humanity channel still sees them.
2. Each signal receives a weight between 0 and 1. A likelihood ratio of impostor over owner has a mean of 1 on the owner's data. The weight is the largest for which the mean of 10^(weight x evidence / 10), over the owner's own learning windows, does not exceed 1.

## Measurement

- Pilot, each day from 9 December scored by a model of the days before it: alarms, simulated impostors caught, for the engine as it is, with remedy 1, with both.
- Corpus of online tests (Popkov), same groups, days and takeovers as the second round of the long-run study: false alarms and takeovers caught with weights, at 35 dB and at the threshold chosen on the tuning group for 1 false alarm per 8 hours, against no weights at equal nuisance.

## Rule

Remedy 1 corrects a fault and is kept if the tests pass. Remedy 2 is adopted if, on the test group and at equal nuisance, it catches more takeovers than no weights with two reference people or without any, with a 95 % interval that excludes zero, and is not significantly worse in the other case; and if it lowers the alarms of the pilot. Otherwise it is reported and not adopted.
