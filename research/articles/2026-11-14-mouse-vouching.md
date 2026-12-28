# When a widened self-model vouches for a stranger

*Working paper, not peer reviewed. First published on 14 November 2026, revised on 28 December 2026. Numbers and code: [research/results/2026-11-14-mouse-vouching](../results/2026-11-14-mouse-vouching/README.md).*

## One-page summary

| 0 to 3 of 6 | 1.2 to 2.5 | 0.29 to 0.39 |
|---|---|---|
| guest sessions raising an alarm, without and with the cap | false alarms per hour: the price | session EER on Balabit: worse there |

### Question

In a single-participant pilot, a consenting guest used the owner's mouse and
never raised an alarm. Why?

### Method

The evidence given to the guest is decomposed signal by signal, and a cap on
favourable evidence is varied from none to 0 dB. It is checked by replaying the
pilot traces with simulated impostors, then on the Balabit corpus (10 people).

### Results

- With no other person recorded, the engine compares its user with a widened copy
  of the user's own model. Any ordinary hand then looks like the owner.
- Capping that evidence at 1 dB makes the guest raise an alarm in 3 of 6 sessions
  (95 % CI 12 to 88 %), the first after 46 s.
- False alarms double, and recognition of the owner takes 34 s instead of 14.
- On Balabit the same cap degrades the session EER from 0.29 to 0.39.

![False alarms, simulated impostors caught and guest sessions alarmed, for each cap](../figures/vouch-cap.svg)

*Figure 1. Below 2 dB the guest is seen; every step is paid for in false
alarms.*

### What it means

A reference that knows nobody else cannot tell a stranger from the owner. The
cap is a stopgap; the remedy is a reference built from several people on the
same hardware.

### Limits

One guest, one session, one usage, and a cap chosen on that session. Simulated
impostors are distorted copies of one person, not other people.

## 1. Observation

One guest used the test machine with consent, in guest mode, with mouse and
wheel only: fourteen minutes of activity. The engine raised no alarm, and its
evidence was firmly on the owner's side. On pointer speed alone the guest
scored about -60 dB per segment, closer to the owner's model than the owner's
own held-out data (about -51 dB).

## 2. Cause

Without guest data the pointer expert has no information on what other people
look like. It compares each observation with the owner's model and with a "wide"
reference: the same distribution, centred on the owner's median, three times as
spread. Anyone moving the same mouse on the same screen produces speeds, pauses
and click durations near the middle of that distribution, and near the middle
the narrow model beats the wide one every time. Every ordinary hand therefore
earns evidence for the owner. The keystroke expert has the same construction;
it could not be tested here because the guest did not type.

The only pointer signal that pointed the other way was the wheel interval,
positive for the guest and strongly negative for the owner.

## 3. Intervention

A signal compared with the wide fallback may still accuse in full, but it may
only vouch up to a cap, per signal and per segment. With a real population
reference, nothing changes. The cap applies to the pointer expert and to the
pointing habits (B06, B07, B08, B15, B25).

At 1 dB, the value retained, the guest raises an alarm in 3 of 6 replay
sessions, the first after 46 seconds, and the share of simulated impostors
caught goes from 15 % to 37 %. The owner's false alarms double (1.24 to 2.48 per
hour), and the owner is recognised in 87 % of sessions instead of all of them,
in 34 seconds instead of 14, because the mouse can no longer vouch on its own.

## 4. External check

On Balabit (10 people, mouse only), the same cap makes things worse: the
session-level EER goes from 0.29 to 0.39. There, impostors are other people on
other machines through RDP, and a genuine user's pointer is closer to their
own model than to anyone else's. The strong vouching carried the separation, and
capping it discards that.

The two results describe two different threats. When the intruder uses the
owner's mouse, vouching from an uninformative reference is a blind spot; when
the comparison is between machines, it is most of the signal. FidusAchates
addresses the first case, which is why the cap is on by default. It is a
stopgap: the remedy is a population reference built from several people
recorded on the same hardware.

## 5. Limits

One guest, one session, one usage, and a cap chosen on that session. Nothing
here says how a second person would fare. The simulated impostors are distorted
copies of the owner's data, not other people.

## 6. Further work

- Several guests, with typing as well as pointing.
- The same question for the keystroke fallback.
- A calibrated fallback instead of a cap: a reference whose expected evidence
  for a typical other person on the same hardware is zero, if such a thing can
  be estimated without other people.

## References

1. Balabit Mouse Dynamics Challenge data set:
   [github.com/balabit/Mouse-Dynamics-Challenge](https://github.com/balabit/Mouse-Dynamics-Challenge).
2. S. Eberz, K. B. Rasmussen, V. Lenders and I. Martinovic, *Evaluating Behavioral
   Biometrics for Continuous Authentication*, ASIA CCS 2017, pp. 386-399,
   [doi:10.1145/3052973.3053032](https://doi.org/10.1145/3052973.3053032).
3. C. J. Clopper and E. S. Pearson, *The Use of Confidence or Fiducial Limits
   Illustrated in the Case of the Binomial*, Biometrika 26(4), 1934, pp.
   404-413,
   [doi:10.1093/biomet/26.4.404](https://doi.org/10.1093/biomet/26.4.404).
