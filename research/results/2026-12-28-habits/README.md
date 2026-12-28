# Opening routine, reading habits, public reference (2026-12-28)

Commands, from `lab/`:

    python -m fidus_lab.opening_eval --out opening.json
    python -m fidus_lab.reading_eval --balabit DIR --mine --out reading.json
    python -m fidus_lab.public_reference --balabit DIR --mine --jobs 5 --out public-reference.json

## Opening routine: not proven

Single-participant pilot: 32 unlocks, 28 with something to judge (8 short absences, 20 long).

- Compared with a uniform reference, no opening of the owner was called unusual, and neither were 48 ordinary minutes taken at random. That reference recognises the person, not a routine. It was dropped.
- Compared with ordinary returns (activity after two idle minutes, no lock), openings are told apart with an EER of 0.362, and 3 of 20 are called unusual. The bar is 0.25 and 10 %. **It is shown and does not count.**
- Judged forward in time, 3 of 10 are unusual (95 % interval 11 % to 60 %): too few openings to conclude.

## Reading habits: three signals of six

Balabit, ten users, own sessions only, ten episodes at a time. Reference users and impostors never mix.

| Signal | Mean EER | Worst user |
|---|---|---|
| B28 notches per burst | 0.323 | 0.499 |
| B28 pause between bursts | 0.361 | 0.503 |
| B29 pointer at rest | 0.381 | 0.575 |
| B26 line following | 0.408 | 0.613 |
| B27 highlighting | 0.438 | 0.592 |
| B28 scroll direction | 0.552 | 0.968 |
| Six together | 0.285 | 0.458 |
| The three under 0.40 | 0.340 | 0.534 |

The three were chosen on the same users they are reported on, so 0.340 is optimistic. The six together do better than the three: the weak ones carry something, to look at again on another corpus.

On the pilot days (970 episodes), line following shows in 20 % and highlighting in 13 %. All six hold on the newest 30 %.

Without other people the signals are worse than useless: against a uniform reference, Balabit users look more like the owner than the owner does (0.62, where 0.5 is chance). With Balabit as reference it is 0.31, but their mouse is not the same, so this figure flatters. **Not wired in the live engine.** The stored trace already holds what they need, so nothing is lost by waiting.

## Public pointer reference: helps there, not here

| | Mean EER per session | Worst user |
|---|---|---|
| Wide fallback (today) | 0.402 | 0.526 |
| Public reference, hardware-light signals | 0.280 | 0.428 |

Nine users of ten gain. On the test machine, using the pooled template of the single guest, the gap between the guest and the owner does not grow (1.65 dB per round of signals, 1.73 with the fallback; expected values from the fitted laws, not from replayed sessions). **Kept off** until real guests decide.

## What this says

The missing piece is other people on this machine, not more signals.
