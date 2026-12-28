# A typing rhythm as a credential: forging from a stolen or observed template

*Working paper, not peer reviewed. First published on 4 November 2026, revised on 28 December 2026. Numbers and code: [research/results/2026-11-04-mimicry](../results/2026-11-04-mimicry/README.md).*

## One-page summary

| 89 % | 79 % | 13 % |
|---|---|---|
| of forgeries accepted with the stolen template | accepted after observing 55 keystrokes | accepted for an ordinary impostor |

### Question

If a verifier recognises a person by typing rhythm, what does that rhythm become
in the hands of someone who holds a copy of it?

### Method

On the CMU benchmark (51 people), each person in turn is the victim. Thresholds
are set at the equal error rate against ordinary impostors. Forgers then try 200
times each, from the stored template or from observed repetitions, against
scaled Manhattan and the engine's keystroke expert.

### Results

- A stolen template passes 96 % of the time against scaled Manhattan and 89 %
  against the expert.
- Stealing it is not necessary: five observed repetitions give 91 % and 79 %.
- No forgery is labelled as automation, because each carries a human amount of
  variation.
- kloak stops only a forger unaware of it. An aware one still passes 78 % and 56 %
  of the time after 50 observations.

![Share of forged attempts accepted by each detector, for each forger](../figures/forgery.svg)

*Figure 1. Fifty-five observed keystrokes are almost as good as the stolen
template.*

### What it means

A behavioural template is a credential, and it leaks to every page that times
keys. It must be sealed at rest, and timing must never be the only defence:
where the input comes from matters as much.

### Limits

One fixed password, which makes forging easy; the forger emits perfect timings;
free text is not measured; figures are means over 51 victims.

## 1. Setup

On the CMU benchmark (51 people, one password, 400 repetitions each), each
person in turn is the victim. The verifier, either the scaled Manhattan
detector or the engine's keystroke expert, is trained on the victim's first 200
repetitions, and its threshold is set where it makes as many false accepts as
false rejects against ordinary impostors. Forgers then try 200 times each:

- **Zero effort**: other people simply typing, the usual impostor.
- **Stolen template**: the forger has the stored model and draws each
  attempt from it.
- **Observed**: the forger never saw the model, but recorded n of the
  victim's repetitions, as any web page measuring keystrokes can do, and builds
  a model from them. Once with the victim typing normally, once with the victim
  behind kloak.

## 2. Results

| Forger | Scaled Manhattan | Keystroke expert |
|---|---|---|
| Zero effort | 10 % | 13 % |
| Stolen template | 96 % | 89 % |
| 5 repetitions observed (55 keys) | 91 % | 79 % |
| 50 repetitions observed | 94 % | 79 % |
| 50 observed through kloak, forger unaware of kloak | 16 % | 2 % |
| 5 observed through kloak, forger aware of kloak | 52 % | 29 % |
| 50 observed through kloak, forger aware of kloak | 78 % | 56 % |

(Share of forged attempts accepted.)

**A stolen template is a stolen credential.** 89 to 96 % of forged attempts
pass. The forgeries are not crude: the attribution channel labels none of them
automation, because they carry a human amount of variation.

**Stealing the template is not necessary.** Fifty-five keystrokes recorded by a
page are enough to build a forgery that passes 79 % of the time against the
expert. More observations barely help, because five repetitions already pin the
means down. A behavioural template is not a secret in the way a password is:
copies of it are left on every site that times keys.

## 3. Does kloak help against forgers?

Against a naive one, completely: the spread seen through kloak is inflated,
so attempts drawn from it are far too noisy, and almost none pass (2 % against
the expert). That is the forger's mistake, not kloak's strength. kloak leaves
the means in place, and its variance is known (D^2 / 6 on each hold and gap), so
a forger who knows kloak was there removes it. With 50 repetitions observed
through kloak, that forger passes 78 % of the time against scaled Manhattan and
56 % against the expert. kloak costs the forger more observations; it does not
stop them.

## 4. Implications for FidusAchates

- **Timing alone cannot be the whole defence.** A forger still has to emit
  the timings: through a virtual input device, which the recorder marks as
  such (E01), through a microcontroller posing as a keyboard (E19 when it is
  plugged in during a session), or through a device between the keyboard and the
  machine, which is the hard case. The provenance signals carry real weight
  here, and the behavioural score must never be read alone.
- **The template needs protecting at rest.** This result is the measured reason
  for sealing templates with a key held outside the data folder, in the spirit
  of ISO/IEC 24745 ([docs/10](../../docs/10-SECURITY-REVIEW.md), section 2).
- **Consistency over time is the next test.** These forgeries are scored one
  repetition at a time. A forger also has to keep the right variance and the
  right correlations between keys over a whole session, which is examined in
  [the next article](2026-11-04-session-texture.md).

## 5. Limits

CMU is one fixed password, which makes forging easy: every attempt is the same
eleven keys, and five repetitions are a near-complete sample. In free text a
forger needs coverage of many key pairs, which the expert pools into classes,
and that pooling helps the forger. The forger here emits perfect timings; a
physical rig adds its own noise, which may help or hurt it.

## References

1. K. S. Killourhy and R. A. Maxion, *Comparing Anomaly-Detection Algorithms for
   Keystroke Dynamics*, DSN 2009, pp. 125-134,
   [doi:10.1109/dsn.2009.5270346](https://doi.org/10.1109/dsn.2009.5270346).
2. A. Serwadda and V. V. Phoha, *Examining a Large Keystroke Biometrics Dataset for
   Statistical-Attack Openings*, ACM TISSEC 16(2), 2013,
   [doi:10.1145/2516960](https://doi.org/10.1145/2516960).
3. D. Stefan, X. Shu and D. Yao, *Robustness of Keystroke-Dynamics Based Biometrics
   against Synthetic Forgeries*, Computers & Security 31(1), 2012, pp. 109-121,
   [doi:10.1016/j.cose.2011.10.001](https://doi.org/10.1016/j.cose.2011.10.001).
4. ISO/IEC 24745, *Biometric information protection*.
