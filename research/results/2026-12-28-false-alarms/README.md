# What raised the false alarms

`python -m fidus_lab.alarm_eval --balabit ../.cache/corpora/balabit`, figures in `alarms.json`. Single-participant pilot: 79 clock hours with activity, each day scored by a model that never saw it. Aggregates only.

## Causes

The detector raised **8.0 alarms per 8 hours** as it ran, on the saved model with the guest reference. The replay finds the same rate as the live log.

| Cause | Evidence |
|---|---|
| One signal could accuse without limit: up to 120 dB in a window, for an alarm at 25 | 68 of 79 alarms rose without a single key typed, 19 in one window. Pointer velocity and wheel cadence bring almost all of it |
| The impostor reference was a single guest, who only used the mouse | Without it, 3.7 alarms per 8 hours instead of 8.0 |
| The model in use was an older saved one | With the corrections, 1.7 for the saved model, 0.6 for a fresh one |

## Result

| | Alarms per 8 h | Bar red | Simulated impostors caught |
|---|---|---|---|
| As it ran | 8.0 | 14.9 % of windows | 61 of 116 |
| Fresh model, no single-guest reference | 4.2 | 6.5 % | 37 |
| **Both bounds, alarm at 35 dB** | **0.6** | 2.5 % | 31 |

On Balabit, with real other people: 31 alarms per 8 active hours down to 1.9, and 58 % of the others' sessions caught down to 35 %.

## What this does not say

- **It catches fewer people.** Half as many simulated impostors as before, within 30 windows. Raising the old threshold alone would have cost far more: at 1 alarm per 8 hours it caught 7 % of them (exploratory run over nine days, not in `alarms.json`), against 27 % here at 0.6.
- **Six alarms in 79 hours is a small count.** The 95 % interval goes from 0.2 to 1.3 per 8 hours, so AC-4 (less than 1) is met on these days, not proven.
- **The bounds and the threshold were chosen on these same days.** Confirmation needs new days, with every alarm labelled.
- Simulated impostors are the participant's own data distorted by 10 to 40 %. Real guests on this machine remain the missing measurement, two at least.
