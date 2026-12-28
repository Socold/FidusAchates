# Key timing through a remote-desktop hop

*Working paper, not peer reviewed. First published on 4 November 2026, revised on 28 December 2026. Numbers and code: [research/results/2026-11-04-input-paths](../results/2026-11-04-input-paths/README.md), section 3.*

## One-page summary

| 0.035 | 0.001 | 0.29 |
|---|---|---|
| EER of detecting a 150 ms path, on 11 keys | the same on 55 keys | EER over a LAN on 11 keys, close to transparent |

### Question

Can a recorder on the target machine tell a remote operator from a local one,
from key timing alone and with no enrolment?

### Method

Remote-desktop delivery is simulated on the CMU benchmark (51 people): 16 ms
frames, ordered packets, log-normal delay, for a LAN, a WAN and a far path. The
statistic is the share of key events landing within 1 ms of the previous one.

### Results

- A late packet holds back the next, so distinct keys land together. Local typing
  almost never does that.
- Over a far path, this share detects the hop with an EER of 0.035 on 11 keys and
  0.001 on 55.
- Over a WAN, 55 keys are needed for 0.08. Over a LAN, the same number gives 0.11.
- The hop hides the person only from an observer unaware of it: 9 % identified at
  first, 63 % once the path is known and 220 keys are averaged.

![Error of two detectors of a remote hop, on 11 and 55 keys, for three network paths](../figures/remote-hop.svg)

*Figure 1. The longer the path, the clearer the bursts; a LAN is hard to see.*

### What it means

Bursts are a cheap first signal for a remote session, strongest for a distant
operator. They must be combined with what the desktop itself knows about open
sessions.

### Limits

A network model, not measured links; slow fixed-text typing; an operator who
smooths delivery erases the bursts, which is measured in a separate article.

## 1. Model

The person types on their own machine. The remote-desktop client batches input
events into frames of 16 ms and sends one packet per frame. Each packet
crosses the network with a random delay (log-normal; LAN 2 ± 1 ms, WAN
40 ± 10 ms, far 150 ± 40 ms), packets arrive in order, and the server injects
each packet's events back to back, 0.05 ms apart. That is roughly what an X11
or `uinput` injector does. The data is CMU: 51 people, one password, 400
repetitions each.

## 2. Detecting the hop

The tell is not the latency itself, which the recorder cannot see, but what
jitter does to it. When a packet is late, the next one cannot overtake it, so
key events that were apart at the source land within a millisecond of each
other.

| Path | Mean lag | Share of near-simultaneous events, EER on 1 / 5 repetitions | Hold spread, 5 repetitions | Against the owner's template, 1 repetition |
|---|---|---|---|---|
| LAN | 11 ms | 0.29 / 0.11 | 0.47 | 0.44 |
| WAN | 49 ms | 0.24 / 0.08 | 0.33 | 0.31 |
| Far | 162 ms | 0.035 / 0.001 | 0.014 | 0.058 |

Over a long path, a single repetition is enough, and five separate almost
perfectly. Over a LAN the hop is close to transparent, as expected. On a good
WAN, 55 keys already give 0.08.

## 3. Effect on identity

The hop hides the person a little, and only from an observer who does not know
about it. With a clean template taken locally, a far hop drops identification
from 48 % to 9 % on one repetition, because the jitter blurs holds the way kloak
does. An observer who knows the path and averages 20 repetitions is back at
63 %. As with kloak, network jitter is zero-mean noise on top of a stable
rhythm.

## 4. Implications for FidusAchates

The remote-session signal (E11) can use the near-simultaneous share as its
first statistic: it needs no enrolment, it is cheap, and it is strongest for a
distant operator. Two caveats apply. Under Wayland, remote-desktop input never
reaches `evdev`, so there the right signals are the shell's (E20, phantom
activity; E21, remote session active). And an operator who smooths delivery
erases the bursts; that case is measured in
[a separate article](2026-11-04-delivery.md).

## 5. Limits

One ordered stream with independent packet delays is a simplification: real
stacks retransmit, coalesce motion and run their own clocks. CMU is slow,
fixed-text typing, about one event per packet; faster typing packs more
events together and makes bursts more frequent, so these figures are on the
cautious side.

## References

1. K. S. Killourhy and R. A. Maxion, *Comparing Anomaly-Detection Algorithms for
   Keystroke Dynamics*, DSN 2009, pp. 125-134,
   [doi:10.1109/dsn.2009.5270346](https://doi.org/10.1109/dsn.2009.5270346).
