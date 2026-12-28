# Timeline

How the project progressed, from the first notes to the current studies. Every date
is that of the corresponding commit or study, never an estimate.

## Design notes, 2018 to 2024

Dates come from the [commit history](https://github.com/Socold/FidusAchates/commits/main).
The repository has been hosted on GitHub since 20 September 2026: earlier dates are
those recorded by the author's own copy, and no third party attests them. The notes were
written in French. They contain ideas and choices, no measurement.

| Date | Step |
|---|---|
| [10 February 2018](https://github.com/Socold/FidusAchates/commit/41c04fc78cfcf00ace8c6ac5e61c84e644b74070) | Starting point: authentication is an event, not a state. Limits set at once: no content, nothing leaves the machine, observe without acting |
| [21 April 2018](https://github.com/Socold/FidusAchates/commit/7a5fd33289dcd16d85624fa68333ebfd4d393c5e) | Survey of typing dynamics; accumulating decisions makes a 10 % error usable |
| [14 July 2018](https://github.com/Socold/FidusAchates/commit/ddcdfaf3ea776b0cb0ae03c33609a4af307a9b3e) | Survey of pointer dynamics |
| [10 November 2018](https://github.com/Socold/FidusAchates/commit/74d598a810a46479de04e927a620d69ba0914ac4) | Threat model |
| [16 March 2019](https://github.com/Socold/FidusAchates/commit/79311412df4b37db1d5d8e8908d3d284b445455d) | First catalogue of signals |
| [22 June 2019](https://github.com/Socold/FidusAchates/commit/d3893b7baaa1bf8abec8c114b89173f311a584e3) | Counting users without knowing their number; one person has several regimes |
| [16 November 2019](https://github.com/Socold/FidusAchates/commit/5b6d88fc4186de71b80164ae2bb7f3bc08188898) | First fusion: a weighted sum of deviations, with three defects |
| [22 February 2020](https://github.com/Socold/FidusAchates/commit/19f529ba4f261969fd2136c81025bcc9b6c162f9) | The weighted sum is dropped for likelihood ratios, which add up and explain themselves |
| [20 June 2020](https://github.com/Socold/FidusAchates/commit/bb2aa1d79ae6ad104c38f587594a5a924b51c0da) | Sequential decision with Wald's test; identity and automation kept apart |
| [17 October 2020](https://github.com/Socold/FidusAchates/commit/38ff2dadf87c5d1172176745900de478b2b642a7) | Privacy and legal framework |
| [20 March 2021](https://github.com/Socold/FidusAchates/commit/ebaa70e0048eed0b440c0732307f6c50db689688) | Constraints set by Wayland |
| [18 September 2021](https://github.com/Socold/FidusAchates/commit/819258d0fb61f91444c68b66db71fd6627b2c383) | Architecture |
| [19 February 2022](https://github.com/Socold/FidusAchates/commit/3fe53b886a3a3c9a3827de24f213aa30328dbd92) | Detecting what is not human |
| [18 June 2022](https://github.com/Socold/FidusAchates/commit/6579ad231d17649fec7609bcda5cbc11f5c9dab5) | Key pairs reduced to what the model needs |
| [19 November 2022](https://github.com/Socold/FidusAchates/commit/7096295bc57b993003086bc576564547fd63baaa) | Evaluation protocol |
| [18 March 2023](https://github.com/Socold/FidusAchates/commit/2e3296cec6ef0eb7fb8c46b344b65776ad7a7ea9) | Enrolment: four convergence criteria instead of a duration |
| [16 September 2023](https://github.com/Socold/FidusAchates/commit/55766fed5e562c54189a81fcdb769c079263e620) | Telling a regime from an identity |
| [15 June 2024](https://github.com/Socold/FidusAchates/commit/b788de5310b785f7bfa6fff6a4042c77fe6ccdbb) | Requirements |
| [16 November 2024](https://github.com/Socold/FidusAchates/commit/4b2dbd3442606c8383969bab09b15cb5fbcc0521) | Architecture decisions recorded |

## Studies, since September 2026

| Date | Study | What it changed |
|---|---|---|
| 20 September 2026 | [A model that forgives its owner forgives an impostor](articles/2026-09-20-synthetic-limits.md) | Mixtures and one template per regime |
| 20 September 2026 | [Signal study on synthetic typists](results/2026-09-26-signal-study-synthetic/README.md) | The ranking and selection of signals are tested before real data |
| 21 October 2026 | [What content-free typing and pointer signals are worth on public data](articles/2026-10-21-public-corpora.md) | First measurement on real people; a pairing defect corrected |
| 21 October 2026 | [One person, several rhythms](articles/2026-10-21-usage-aware.md) | One model per category of application |
| 4 November 2026 | [Does kloak hide a typing rhythm?](articles/2026-11-04-kloak.md) | Averaging defeats random delays |
| 4 November 2026 | [Decoupling keystroke timing from the typist](articles/2026-11-04-hiding-for-real.md) | Re-timed input is not automation |
| 4 November 2026 | [Key timing through a remote-desktop hop](articles/2026-11-04-remote-hand.md) | Signal on near-simultaneous events |
| 4 November 2026 | [A typing rhythm as a credential](articles/2026-11-04-stolen-rhythm.md) | Templates sealed at rest |
| 4 November 2026 | [Right on average, wrong in texture](articles/2026-11-04-session-texture.md) | Correlations are worth scoring over a session |
| 4 November 2026 | [Smoothed remote input, inline devices and a blinded recorder](articles/2026-11-04-delivery.md) | Signal on a recorder gone blind |
| 14 November 2026 | [When a widened self-model vouches for a stranger](articles/2026-11-14-mouse-vouching.md) | Favourable evidence capped |
| 28 December 2026 | [Bounding the evidence](articles/2026-12-28-false-alarms.md) | Accusing evidence bounded, alarm at 35 dB |
| 28 December 2026 | [Opening and reading habits](articles/2026-12-28-habits.md) | Shown, not counted |
| 28 December 2026 | [Research report](report/README.md) | Synthesis |

The studies of September and October existed as results folders from those dates. Their
articles were written up on 28 December 2026, as each one states. The articles of
November were published in the repository on the dates shown, and revised on 28 December
2026: wording, one-page summary, figures and references, without a change to the results.
