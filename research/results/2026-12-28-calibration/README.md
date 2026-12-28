# Signals that accuse their owner (2026-12-28)

Commands, from `lab/` (about four and ten minutes on seven cores):

    python -m fidus_lab.calibration_eval pilot --out pilot.json
    python -m fidus_lab.calibration_eval corpus --events dataset.csv --work EMPTY_DIR --out corpus.json

The pilot part needs the private traces of the participant. The corpus is the one of [the long-run study](../2026-12-28-long-run/README.md) (Popkov, CC BY 4.0). The plan is in [PLAN.md](PLAN.md). Only totals are published.

## Results on the pilot

| | Alarms | Per 8 clock hours | Simulated impostors caught |
|---|---|---|---|
| Before | 17 | 1.66 | 44 of 138 |
| Without input from virtual devices | 12 | 1.17 | 44 of 140 |
| With weights as well | 1 | 0.10 | 9 of 140 |

14 of the 17 alarms fall on 28 December. The setting chosen earlier that day had given 0.6 per 8 hours on the data available then: it did not hold for the rest of the day.

At a similar number of alarms, weights do not catch more: 38 for 17 alarms, against 43 for 18 without them. They mostly make the engine less sensitive.

The wheel shows the cause. With the model of 28 December, it accuses by 3 dB or more in 185 of the 463 windows with scrolling that day, and in 97 of 290 on 9 December, which the model had learned from. With the model of 9 December, these figures are 20 and 19. This count was made while looking for the cause and is not in `pilot.json`.

## Results on the corpus, at about 1 false alarm per 8 hours

| Reference | Without weights | With weights | Difference (95 % CI) |
|---|---|---|---|
| None | 0.192 | 0.190 | -0.002 (-0.011 to 0.008) |
| 2 people | 0.243 | 0.301 | 0.058 (0.044 to 0.072) |
| 5 people | 0.293 | 0.238 | -0.054 (-0.067 to -0.043) |
| 150 people | 0.266 | 0.288 | 0.022 (0.010 to 0.034) |

## Decision

- Remedy 1 is kept: input from a virtual device no longer counts for or against the user.
- Remedy 2 is **not adopted**, although the rule of the plan was met to the letter (gain with two people, no loss without reference, fewer alarms on the pilot). The rule had not foreseen that the fall in alarms would be paid by the detection, nor asked about five people, where weights do worse. Refusing it is a deviation from the plan, on the cautious side.

## Deviations and limits

- The comparison at each threshold on the pilot was added after the first run. `before_fix` was measured before the engine was changed; the current code gives the other lines.
- `virtual_removed_first` removes the same input before cutting the windows into samples. It gives 18 alarms instead of 12: which windows are drawn for learning changes the result that much, so differences of a few alarms mean nothing here.
- The thresholds are steps, so the nuisance compared is close, not equal. This can explain part of the opposite signs with 2 and 5 people.
- One participant, and impostors simulated from their own data.
