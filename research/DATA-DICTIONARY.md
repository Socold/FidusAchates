# Data dictionary

Vocabulary of the files in [`results/`](results) and [`figures/data.json`](figures/data.json).
Each results folder holds a `README.md` (conditions, command, limits) and one or
several JSON files (UTF-8, decimal point, rates between 0 and 1 unless stated).

## Common fields

| Field | Unit | Meaning |
|---|---|---|
| `eer`, `mean`, `eer_mean` | rate | Equal error rate, averaged over people. 0.5 is chance |
| `std`, `eer_std` | rate | Standard deviation between people |
| `per_unit`, `per_user` | rate | Value for each person, by the identifier of the corpus |
| `worst` | rate | Highest value among people |
| `k1`, `k5`, `k20`, `k50` | | Decision taken over that many consecutive samples |
| `identification` | rate | Share of samples attributed to the right person among all |
| `n_genuine_windows` | count | Genuine decisions tested, not independent within a person |
| `seed` | | Seed of the random generator |
| `*_ms` | ms | Duration |
| `*_db` | dB | Evidence in decibans: 10 · log10 of a likelihood ratio |

## Per study

| Folder | Field | Meaning |
|---|---|---|
| `2026-10-21-public-corpora` | `cmu`, `balabit` | Corpus. `wide_*`: reference is a widened self-model. `population_*`: other people |
| | `combined`, `split` | Both axes of a movement in one record, or in two |
| | `before_the_hold_matcher_fix` | Results before the correction of hold pairing |
| `2026-11-04-kloak` | `delays.<D>` | Maximum delay of kloak |
| | `aware` | The observer trains on protected samples |
| `2026-11-04-input-paths` | `buffers`, `remote` | Re-timing schedule, network path |
| | `blind_detection` | Detection without knowing the person: `bursts` (share of events within 1 ms), `hold_spread`, `short_holds` |
| | `aware_of_typist` | Detection by distance to the owner's template |
| `2026-11-04-delivery` | `careful_remote` | Delivery `raw`, `spread` over a frame, or behind a jitter buffer |
| | `rig` | Inline device; `grid_1ms`, `grid_8ms`: USB polling grid |
| | `my_template_notices` | Same as `aware_of_typist` |
| `2026-11-04-mimicry` | `acceptance.<detector>.<forger>` | Share of 200 forged attempts accepted per victim |
| | `victims_over_half` | Victims forged more than half the time |
| `2026-11-04-session` | `eer.<forger>.<k>.texture` | Detection EER from correlations, pooled over victims |
| `2026-11-14-mouse-vouching` | `own.caps` | Pilot results for each cap on favourable evidence (`null`: no cap) |
| | `simulated_detected_share` | Simulated impostors detected |
| `2026-12-28-false-alarms` | `mine`, `balabit` | Pilot, public corpus |
| | `before`, `after`, `both_bounds_h*` | Without bounds, retained setting, other thresholds in dB |
| | `per_8h`, `caught`, `of` | False alarms per 8 hours, impostor stretches caught, out of |
| `2026-12-28-habits` | `fallback`, `public` | Widened self-model, reference built from other people |
| `2026-12-28-transfer` | `keys`, `classes`, `sides`, `times` | What is kept of each keystroke: the key, its kind, the hand, nothing but the times |
| | `impostors_other`, `cohort_other` | Impostors, reference people, from another type of keyboard or another corpus |
| | `rank1` | Share of people named first, by number of candidates |
| `2026-12-28-exposure` | `by_count`, `within_one` | Number of people in the mix, count wrong by at most one |
| | `*_rescaled` | Same model, after centring on the tested corpus |
| | `at_1_percent` | Value of an alert when 1% of people have the disease |
| `2026-12-28-calibration` | `after_fix`, `weighted` | Pilot without virtual input, then with a weight per signal |
| | `plain`, `weighted` | Corpus without and with weights, by number of reference people |
| `2026-12-28-long-run` | `reference_size` | Error by number of reference people; `draws_better_than_none` out of 10 random groups |
| | `age` | Error by time since learning: `fixed` model, or `learned_again` on the 2,000 events before |
| | `second_round.again`, `.fixed` | Model learned again each day from the previous 30 days, or never |
| | `at_35`, `equal_nuisance` | At the threshold in use, at the threshold giving about 1 false alarm per 8 hours |
| | `personal_threshold` | Threshold chosen on the first half of the days of each person |

`mine` and `my_*` date from the first runs and designate the pilot participant.

`figures/data.json` holds, for each figure, the table of the values drawn, header
row first.
