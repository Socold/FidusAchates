# Reference size and age of a mouse model (2026-12-28)

Command, from `lab/` (about ten minutes on seven cores):

    python -m fidus_lab.long_run_eval --events dataset.csv --work EMPTY_DIR --out metrics.json

The corpus is not redistributed: A. Popkov, [Mouse Dynamics Dataset for Behavioral User Substitution Detection in Electronic Testing](https://doi.org/10.17632/3rfsbcmgfw.1), Mendeley Data, 2026, CC BY 4.0. Fixed seed: 20261228. The analysis plan is in [PLAN.md](PLAN.md).

## Decisions, by the rules of the plan

| Rule | Result | Decision |
|---|---|---|
| Smallest reference that helps, in 9 draws out of 10 | One person: 6 draws out of 10. Two: 10 out of 10 | `MIN_GUESTS` stays at 2 |
| Settings change only if they catch more | The setting chosen on the tuning group catches less without a reference (0.140 against 0.309), and none reaches 1 false alarm per 8 hours with one | No change |
| Personal threshold only without more false alarms | It adds 2.6 per 8 hours | Not adopted |
| Maximum age written if the error rises by more than 0.03 | It rises by 0.16 | Written in the decision engine |

## Deviations from the plan

- 964 people instead of 968: four had too few windows after learning, or lost events to the plausibility bounds.
- One owner has too few windows for an error over 10 windows: 413 people instead of 414 for these figures.
- The second round was planned after the first results. It is marked as such in the plan.
- In the first round, "learned again" uses the last 2,000 events, which can themselves be old. The second round only uses the previous 30 days.

## Limits

One corpus, one task (online tests), the mouse only. Each person probably used their own computer, and may have changed it. Only finished movements are recorded, so the windows are not exactly those of the program. The thresholds compared at equal nuisance are nine steps, and the highest, 400 dB, is the one chosen with a reference: the real rates differ a little from one line to the next. Takeovers are simulated with other participants.
