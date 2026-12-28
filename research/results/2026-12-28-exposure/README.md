# What input timing reveals about a person (2026-12-28)

Command, from `lab/` (about two minutes):

    python -m fidus_lab.exposure_eval --neuroqwerty DIR --tappy DIR --aalto Keystrokes.zip --out metrics.json

The corpora are not redistributed: [neuroQWERTY MIT-CSXPD](https://physionet.org/content/nqmitcsxpd/1.0.0/) and [Tappy](https://physionet.org/content/tappy/1.0.0/) (ODC-By 1.0), [Aalto 136M Keystrokes](https://userinterfaces.aalto.fi/136Mkeystrokes/) (non-commercial research, with attribution). Fixed seed: 20261228. The analysis plan is in [PLAN.md](PLAN.md).

Two of these corpora contain health data of volunteers who agreed to research. Only totals over groups are published, never a line about one person.

## Deviations from the plan

- `same_person_two_days` was added after the first run: the count must not grow when one person comes back.
- `follow_up` uses the mean hold of a week. The median, computed first, moved by steps, because Tappy counts in steps of 7.8 ms. The conclusion is the same (3.9 ms with the median, 3.3 ms with the mean).
- `tappy_mild_without_levodopa` was added after the first run, to compare with the subgroup of the published study.

## Limits

The disease and the traits are self-reported, except in neuroQWERTY. In Tappy, the hardware changes with the person. Each block used for counting comes from one person. The linear model has a fixed penalty and was not tuned. Nothing here is a diagnosis.
