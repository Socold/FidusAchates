# Research

This directory holds the studies behind FidusAchates: the questions raised by
building a local, content-free continuous authentication engine, the
measurements that answer them, and the code to reproduce each figure. It is kept
separate from `docs/`, which describes what the tool does.

**Read online: <https://socold.github.io/FidusAchates/>.** The site is built
from the files of this directory.

Start with the **[research report](report/README.md)**, which brings the results
together with the related work, the confidence intervals and the threats to
validity. The [timeline](TIMELINE.md) follows the project from its first notes.

Two rules apply throughout:

- **A claim is a measurement or it is a note.** Every figure links to a results
  folder with the corpus, the seed and the script that produced it. The protocol
  is [EVALUATION-PROTOCOL.md](EVALUATION-PROTOCOL.md); the input format the lab
  replays is [TRACE-FORMAT.md](TRACE-FORMAT.md).
- **Statistical claims come from public corpora.** Error rates use the CMU
  keystroke benchmark and the Balabit mouse corpus, so they can be checked by
  anyone. Results from the single-participant pilot (n = 1) are case-study
  observations, labelled as such, and support no claim about other people.

## Articles

| Date of study | Article | Question | Main result |
|---|---|---|---|
| 2026-09-20 | [A model that forgives its owner forgives an impostor](articles/2026-09-20-synthetic-limits.md) | What if the owner does not follow the model? | A close impostor is never caught; two remedies recover part of it (synthetic data). |
| 2026-10-21 | [What content-free typing and pointer signals are worth on public data](articles/2026-10-21-public-corpora.md) | How well do the signals separate people? | Typing 0.096 to 0.129 of EER, pointer 0.286 per session. |
| 2026-10-21 | [One person, several rhythms](articles/2026-10-21-usage-aware.md) | Does it help to judge typing within its usage? | An impostor using the owner's other rhythm goes from 0 to 100 % caught (synthetic data). |
| 2026-11-04 | [Does kloak hide a typing rhythm?](articles/2026-11-04-kloak.md) | Does the standard keystroke anonymiser defeat recognition? | On 11 keys, yes (48 % to 22 % identification); after averaging 220 keys, no (68 %). |
| 2026-11-04 | [Decoupling keystroke timing from the typist](articles/2026-11-04-hiding-for-real.md) | What does it cost to hide a rhythm for good, and does it show? | Chance-level identification needs 1.4 s of mean lag per key; every defence that protects is itself detectable. |
| 2026-11-04 | [Key timing through a remote-desktop hop](articles/2026-11-04-remote-hand.md) | Can a remote operator be told from key timing? | Near-simultaneous bursts detect a long path with no enrolment (EER 0.035 on 11 keys); a LAN is nearly transparent. |
| 2026-11-04 | [A typing rhythm as a credential](articles/2026-11-04-stolen-rhythm.md) | What does a stolen or observed template allow? | 89 % of forgeries accepted with the template, 79 % after 55 observed keys. |
| 2026-11-04 | [Smoothed remote input, inline devices and a blinded recorder](articles/2026-11-04-delivery.md) | What is left when input-path signals are evaded? | A jitter buffer hides the path, not the person; an inline device is caught only on the wrong polling grid. |
| 2026-11-04 | [Right on average, wrong in texture](articles/2026-11-04-session-texture.md) | Does a forgery hold up over a session? | Correlations between keys expose a template forger (EER 0.01 over 50 attempts), not one holding the full covariance. |
| 2026-11-14 | [When a widened self-model vouches for a stranger](articles/2026-11-14-mouse-vouching.md) | Why did a consenting guest never raise an alarm? | Without a population, any hand on the same mouse resembles the owner; capping that evidence helps here and hurts on Balabit. |
| 2026-12-28 | [Bounding the evidence](articles/2026-12-28-false-alarms.md) | What raised the false alarms? | 8.0 to 0.6 per 8 hours in the pilot, with fewer impostors caught. |
| 2026-12-28 | [Opening and reading habits](articles/2026-12-28-habits.md) | Do habits identify a person? | Mostly not: opening routine not proven, reading signals weak. |

The input-path study that several of these draw on is
[docs/09-STUDY-INPUT-PATH.md](../docs/09-STUDY-INPUT-PATH.md).

## Open experiments

1. **Real impostors on the same hardware**, several people, typing and pointing.
   This is the measurement every identity result waits for.
2. **Texture in free text**: how much of the correlation structure survives
   pooling by digraph class.
3. **Device enrolment**: polling grid and identity of the keyboard, measured on
   real hardware rather than simulated on CMU.
4. **False positives of E23**: how often a touchscreen, a pen or a lock screen
   trips it.

## Open science

[OPEN-SCIENCE.md](OPEN-SCIENCE.md) is the data management plan, with the practices not yet
in place. [DATA-DICTIONARY.md](DATA-DICTIONARY.md) defines the fields of the results.

## Reproducing

Each results folder carries its own `README.md` with the exact command.

```bash
cd lab && python3 -m pytest              # the lab test suite
python3 research/figures/build.py        # redraw every figure from the committed results
python3 site/build.py --out _site        # build the web site
```

The figures and the site need the Python standard library only.

## Citing

See [CITATION.cff](../CITATION.cff).
