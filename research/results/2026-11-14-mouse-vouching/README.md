# How much the pointer may vouch for its owner without a population

**What this is.** A consenting guest recorded a mouse-only session on the test machine
and the engine never raised an alarm. This measures why (the wide fallback
reference) and what the cap on vouching added to the pointer and pointing-habit
experts does, on the pilot data and on Balabit. Written up in
[research/articles/2026-11-14-mouse-vouching.md](../../articles/2026-11-14-mouse-vouching.md).

## Reproducing

```
cd lab
python3 -m fidus_lab.vouch_eval --data ~/.local/share/fidusachates \
  --balabit ../.cache/corpora/balabit \
  --out ../research/results/2026-11-14-mouse-vouching
```

The pilot part needs the daemon's store and its keyring key, so it only runs
on the machine that holds them; it writes aggregates only (counts, rates, mean evidence per
signal), no trace, template or timing. The Balabit part takes about two minutes
per cap. Code in `fidus_lab.vouch_eval`, tested in `tests/test_pointer.py`.

## Protocol

Pilot data: the owner's last 4000 segments, the oldest 75 % enrolled, the newest 25 %
held out and cut into replay sessions (`split_sessions`). One guest session
(14 active minutes over 38, mouse and wheel only, no key press, recorded with
consent), cut the same way into 6 replay sessions. Impostors
simulated from the owner's held-out sessions as in the learning curve. No population
reference anywhere: this is the fallback being measured. Each cap is applied to
both the pointer expert and the B signals of the habits expert.

Balabit: the protocol of [2026-10-21-public-corpora](../2026-10-21-public-corpora/README.md),
pointer expert only, wide fallback, EER averaged over the 10 users.

## Results

Mean evidence per voting segment, no cap (negative = "the owner"):

| Signal | Owner (held out) | Guest |
|---|---|---|
| B01 velocity | -50.9 | -60.5 |
| B09 pause before click | -13.0 | -12.5 |
| B10 click duration | -14.8 | -14.4 |
| B06 pointing time | -14.6 | -10.2 |
| B13 wheel interval | -33.0 | +1.9 |
| B07, B08, B15, B25 | between -3.6 and -0.2 | between -1.3 and 0.0 |

Pilot data, per cap:

| Cap (dB) | Owner's false alarms / h | Owner recognised | Median time to recognise | Guest sessions alarmed | First guest alarm | Simulated detected |
|---|---|---|---|---|---|---|
| none | 1.24 | 100 % | 14 s | 0 / 6 | | 15 % |
| 6 | 1.49 | 100 % | 26 s | 0 / 6 | | 20 % |
| 3 | 1.49 | 96 % | 34 s | 0 / 6 | | 24 % |
| 2 | 1.98 | 93 % | 34 s | 1 / 6 | 177 s | 24 % |
| **1 (default)** | **2.48** | **87 %** | **34 s** | **3 / 6** | **46 s** | **37 %** |
| 0.5 | 3.22 | 87 % | 35 s | 4 / 6 | 46 s | 41 % |
| 0 | 5.21 | 87 % | 35 s | 6 / 6 | 20 s | 50 % |

Balabit, pointer only, mean EER over 10 users:

| Cap (dB) | 1 segment | 3 segments | 5 segments | Session |
|---|---|---|---|---|
| none | 0.377 | 0.328 | 0.310 | 0.286 |
| 2 | 0.452 | 0.436 | 0.417 | 0.377 |
| 1 | 0.453 | 0.436 | 0.425 | 0.391 |
| 0.5 | 0.453 | 0.439 | 0.425 | 0.385 |

## Caveats

- One guest, one session, one usage. The cap was chosen on this session; nothing here
  says how a second person would fare.
- The owner's held-out data and the guest's come from the same mouse, the same screen,
  different days. On Balabit the impostors are other people on other machines
  over RDP, which is the opposite case.
- False alarms are counted on the owner's held-out data with the same engine and
  thresholds as the learning curve; both rows are far from the 0.2 per hour
  target, with or without the cap.
