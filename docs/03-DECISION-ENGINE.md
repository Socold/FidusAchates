# 03 - Decision engine, confidence and calibration

> Covers requirements FR-20 to FR-46 of the [requirements](01-REQUIREMENTS.md).

---

## 1. Guiding principle

A single decision is weak. The state of the art gives an EER of the order of 3 % to 10 % for a one-off decision, depending on the modality. The system therefore **never** tries to settle on one observation: it **accumulates evidence** and raises an alarm as soon as the accumulated evidence crosses a threshold set from a target false alarm rate.

Three properties are wanted at once, and a single formulation delivers all three:

1. **Speed**: detect a takeover with the shortest possible delay, at a fixed false alarm rate.
2. **Cross-checking**: combine heterogeneous signals on a common scale.
3. **Explainability**: know exactly what moved the decision.

The formulation that satisfies all three is a **sum of log-likelihood ratios**, accumulated by a **CUSUM** change detector. Cross-checking becomes an addition, and the explanation is that addition read term by term.

An earlier version of this document used Wald's SPRT with exponential forgetting and an inconsistent evidence sign. Both were wrong; see [07-DESIGN-REVIEW.md](07-DESIGN-REVIEW.md) A1 and A2, and [ADR-0007](adr/0007-cusum-and-logistic-fusion.md).

## 2. Unit of evidence: the deciban

Evidence is always evidence **for the impostor hypothesis**. For each signal `i` observed at value `x_i`:

```
e_i = 10 · log10 [ P(x_i | impostor) / P(x_i | genuine) ]      (in decibans)
```

- `e_i > 0`: the observation points to someone, or something, other than the legitimate user.
- `e_i < 0`: it supports the legitimate user.
- `e_i = 0`: the signal contributes nothing.

One convention, used everywhere: **up means suspicious**. Thresholds, levels, the console gauge and the overlay all follow it.

The deciban is an additive and readable unit: "this typing burst contributed 12 dB of evidence against the legitimate user" is a sentence with a precise meaning, displayable as is in the console (FR-53).

### 2.1 Fusion

Evidence over a window is a **linear logistic-regression fusion** of the experts' LLRs:

```
E = b + Σ_i  w_i · q_i · e_i
```

- `w_i`: weight of the signal, **learned** on development data by logistic regression over the experts' outputs. Redundant signals end up with small weights, which is how correlation between signals is handled: per signal, not with one global damping factor.
- `b`: offset learned at the same time; together with the weights it calibrates the fused score.
- `q_i`: **quality** of the current observation, in `[0, 1]` (enough observations, acceptable estimator variance). Zero if the evidence is too thin (FR-11): the signal then does not vote at all.

**Within** a signal, the per-observation evidence of one window is not a plain sum. Each observation is clamped (6 dB), and a signal counts at most `n_eff_max` observations' worth: up to that, the sum; beyond, the mean per observation times `n_eff_max`. Observations of one signal in one window are strongly correlated (successive pointer motion events belong to one gesture), and the plain sum treated them as independent: pointer velocity, with one observation per motion event, reached hundreds of decibans per window and drowned every other signal, so a different typist who handled the pointer like the owner went unseen. The mean keeps the direction and strength of a signal; the cap bounds how many independent votes it gets. Measured on synthetic data (a different typist, same pointer): detected 8 times out of 8 in a median 26 s, against 7 out of 8 in 104 s before, with no false alarm on the owner either way. The cost, also measured: someone with the owner's exact typing and pointer speed who differs only by habits (directions, overshoot, shortcuts) is no longer caught on habits alone (0 out of 8, against 4 out of 8), because the keystroke signals now outvote them. Results committed before 2026-10-21 were computed with plain sums.

**Across** signals, each one is bounded in each window, on both sides:

- It accuses by at most **10 dB** (`accuse_cap`). The tails of the models are not exact, and the observations of one scroll or one gesture are one event: without the bound, one odd turn of the wheel reached 120 dB and raised the alarm alone.
- Without a population to compare with, it vouches by at most **1 dB** (`fallback_vouch_cap`). First set for the pointer ([research article](../research/articles/2026-11-14-mouse-vouching.md)), it now holds for typing, shortcuts and applications too: against a widened copy of the owner, everyone looks a little like the owner, and one typed line used to erase any suspicion.

Measured on 2026-12-28 (`research/results/2026-12-28-false-alarms`). The weights `w_i` are still all 1: learning them needs real people on the same machine.

The fusion is linear, so the contribution `w_i · q_i · e_i` of each signal is **exact**. That is the property the whole explainability argument rests on (ADR-0004), and it is untouched.

### 2.2 Displayed probability

A posterior probability needs a prior, and the prior is stated, not hidden:

```
posterior_dB = prior_dB + S
P(impostor)  = 1 / (1 + 10^(-posterior_dB / 10))
```

where `S` is the accumulated evidence of section 4. The prior is **-25 dB** (about one chance in three hundred that a given stretch of activity is not the owner's). With it, `P = 0.50` is reached at `S = 25 dB`, and `P = 0.91` at the alarm. It was -10 dB until 2026-12-28, and the bar was red during 15 % of the owner's windows in the pilot; replayed with the current settings, it is 2.5 %.

The displayed probability is an **aid to reading**. Alarms are not triggered by it but by the run-length thresholds of section 4; the two are specified separately on purpose.

Because the CUSUM stops at zero, `1 - P(impostor)` never rises above what the prior says, however strongly the owner is recognised. The confidence shown next to the learning progress therefore comes from a second, two-sided sum, the **recognition meter**: `R = clamp(R + E, -20 dB, +20 dB)`, read as `1 - P` with a prior of its own, -10 dB: 91 % before any evidence. It reaches 99.9 % when the owner is clearly recognised, and since it is bounded it needs at most 20 dB of contrary evidence to turn when someone else takes over. It resets with the session and never raises an alarm.

## 3. Reference densities

Each signal needs two densities: under the genuine hypothesis and under the impostor hypothesis.

- **Genuine**: estimated during enrolment, with robust statistics (median, median absolute deviation) rather than mean and standard deviation, to withstand outliers.
- **Latencies are modelled on a log scale.** Hold times, flight times and pointing times are right-skewed, close to log-normal. A Gaussian on the raw scale gives wrong likelihood ratios in the tails, which is exactly where the evidence is. Default model: Gaussian on the **log** value, or a **two-component mixture** when the distribution is clearly bimodal. The mixture is chosen only when it wins on BIC by a margin and its components are separated (pooled sigma), after trimming heavy-tail outliers, so a merely skewed sample is not split. A single log-normal over two regimes inflates its sigma and lets a close impostor through; the mixture keeps the density low in the valley (measured in `research/results/2026-09-20-off-model-remedies`).
- **The no-population reference is scaled from the within-regime spread**, never from a bimodal signal's envelope: the envelope is inflated by the distance between regimes, and a reference built on it was so wide that everything near the user looked genuine.
- **Impostor**: two sources, in order of preference:
  1. The other profiles observed **on the same machine**, from two people on. One person is not a population: with a single guest as reference, the owner's unusual windows looked more like the guest than like the owner, and false alarms doubled (3.7 to 8 per 8 hours). Checked on 414 people with the mouse ([research article](../research/articles/2026-12-28-long-run.md)): one person makes the detector worse in 4 draws out of 10, two help in 10 out of 10, and five help more. They must be different people. At the same threshold a reference also multiplies false alarms, so the learning curve counts both with the reference in service.
  2. A wide non-informative model centred on the genuine one.

Public corpora are **not** an impostor reference for a given machine: they were recorded on other hardware, and hardware differences dominate differences between people (design review B4). They serve within-corpus experiments only.

**Calibration is mandatory.** Raw expert scores are not probabilities. Each expert goes through calibration, validated with a reliability diagram (FR-30). Without this step the addition is wrong and the explanation misleading.

## 4. Sequential detection

### 4.1 Why CUSUM

The question is not "which of two hypotheses has held since the start?" but "has the user changed at some **unknown moment**?". That is change detection. The CUSUM statistic is optimal for it: it minimises the detection delay for a given rate of false alarms.

```
S_t = max(0, S_{t-1} + E_t)          alarm when S_t ≥ h
```

Each window's fused evidence `E_t` is added; the statistic never goes below zero.

What the reflecting barrier at zero buys:

- A long, clean morning cannot be "spent" by an impostor in the afternoon: genuine evidence does not pile up as credit.
- No half-life to tune. Forgetting is replaced by the barrier.
- `S_t` is still a plain sum of per-signal contributions since it last left zero, so the explanation stays exact.

### 4.2 Thresholds from run lengths

Thresholds are set from **average run lengths**, which are the primary metrics:

| Quantity | Meaning | Metric |
|---|---|---|
| `ARL0` | Mean time between false alarms under genuine use | ANGA |
| `ARL1` | Mean detection delay once an impostor is present | ANIA, TTD |

`h` is chosen so that the measured `ARL0` meets the false alarm budget (AC-4: fewer than one per 8 hours of use). The expected delay is then roughly `h` divided by the mean evidence per window under the impostor hypothesis. Both are **measured by replay** on recorded traces, not derived from a formula.

### 4.3 Levels

Levels are bands of the CUSUM statistic. With the prior of -25 dB:

| Level | Statistic `S` | P(impostor) | Meaning | Effect |
|---|---|---|---|---|
| **L0** | `S = 0` | 0.003 (the prior) | Conforming | None |
| **L1** | `0 < S < 15 dB` | 0.003 to 0.09 | Nominal fluctuation | None |
| **L2** | `15 ≤ S < 25 dB` | 0.09 to 0.50 | Weak signal | Logged, visible in the console |
| **L3** | `25 ≤ S < h` | 0.50 and above | Doubt | **Red overlay** (FR-60) |
| **L4** | `S ≥ h` | | Alarm | Alert, full decision event, statistic reset |

The probabilities in this table are computed from the formula of section 2.2, and a unit test recomputes them: the table can no longer drift from the formula. `h` is **35 dB**, from the run length measured in the single-participant pilot: 0.6 false alarm per 8 hours.

**Input from a virtual device does not count for identity**, neither learned nor judged: its timing is the program's. A mouse button that Solaar turned into a shortcut, held 0 ms, was accusing the user. The Attribution channel still sees it. That such a button is used is a habit all the same: it is described in the console (A19) and not counted, until guests show whether it helps. The run length was measured again with the rest of that day: 1.2 alarms per 8 hours, above the budget ([results](../research/results/2026-12-28-calibration/README.md)).

**Hysteresis** (FR-62): going down a level requires dropping 3 dB below the rising threshold.

**Clearing without a timer.** `S` only changes when there is input. If an impostor walks away, nothing would ever clear the overlay. The statistic is therefore reset on **session lock** and after **idle** beyond a set duration, both delivered as logind events, so the agent still never polls (INS-1).

### 4.4 Two channels, and why the second one only tags

The system maintains two distinct statistics, never blended:

| Channel | Question | Enrolment needed | What it drives |
|---|---|---|---|
| **Identity** | Is it the same person? | Yes | An alarm (CUSUM, budget 1 false alarm per 8 h) |
| **Attribution** | Who is acting: a human, or automation the user did or did not sanction? | No | A **label**, not an alarm |

The Identity channel is unchanged: it accumulates evidence that the person has changed and raises the overlay on its own.

The Attribution channel is the former "Humanity channel", but its meaning is corrected (ADR-0011). Non-human input is not the same as hostile input: a developer's AI coding assistant, or a user's MCP tools, produce automation that is wanted. So this channel does not conclude "compromise". It assigns each segment of activity an **actor label**, always computed and always shown, that by itself never raises the overlay:

| Label | Meaning |
|---|---|
| `human` | Consistent with a person typing and pointing |
| `automation_sanctioned` | Matches the sanctioned-actor registry (FR-39) |
| `automation_unsanctioned` | Automation with no matching sanction |
| `uncertain` | Not enough evidence yet |

**Malice is a policy, not the label.** An alert is raised only when:

- the Identity channel diverges (someone else), whether the actor is human or automated; **or**
- input is `automation_unsanctioned` **and** the context is sensitive (section 4.4b).

`automation_sanctioned` is never, on its own, an alert. `automation_unsanctioned` on its own is *noted*, a tag and a log line, until it coincides with one of the two conditions above. The tool under-reacts rather than cry wolf on the very people who run automation on purpose.

The overlay's `P(impostor)` is the Identity probability. The Attribution label is shown beside it, and the console always states which channel, and which label, is responsible.

### 4.4b Sensitivity

"Sensitive context" is what turns unsanctioned automation from a tag into a doubt. It is derived from the command-category signals already in the catalogue (C09 command classes, C10 elevation cadence) and from destructive-looking sequences: unsanctioned automation that only reads and navigates is low concern; unsanctioned automation that elevates privileges, rotates credentials or mass-deletes is what should lift or keep doubt. Since work package 9 the live daemon gets it from a shell hook that sends one class per command and nothing else (ADR-0014): elevation, destructive and credential actions make a window HIGH, network, package and container actions MEDIUM, everything else LOW. Only HIGH turns the tag into an alert.

This correlation is its own work package. Today the engine puts the seam in place, the label, the registry and the policy, so it can be added without reshaping anything. Until then, unsanctioned automation in a sensitive context is tagged and logged, not alarmed.

### 4.5 Deterministic indicators

Some facts need no statistics: a remote-desktop session is active, or the shell reports window activity while no hardware input arrives (design review A3). They are reported as **indicators** alongside the Humanity channel, with their own log entries, and can raise the overlay by themselves.

## 5. Calibration: when is the model ready?

The starting question: from what duration of use is there enough data to recognise someone reliably?

**Answer: `X` is not a duration, it is a statistical condition, and its value in hours depends on the machine and the user.** The system measures `X` instead of postulating it.

### 5.1 The four convergence criteria (FR-21)

The enrolment phase ends when all four criteria are satisfied simultaneously. Each is shown as a percentage in the console.

| Criterion | Definition | Proposed initial value |
|---|---|---|
| **C1 - Volume** | Minimum observations per modality | 10,000 keystrokes, 5,000 pointing events, 300 pointings with a target (for Fitts), 8 sessions, 5 distinct days |
| **C2 - Stability** | The template no longer moves: Jensen-Shannon divergence between the template at `t` and at `t-Δ` below threshold, over 3 consecutive windows | JS < 0.02 over 3 windows of 24 h |
| **C3 - Performance** | Self-consistency by temporal cross-validation: the template trained on the first `k` sessions must accept the next one. Measured as the false alarm rate on held-out genuine sessions at the operating threshold | Within the AC-4 budget on 3 consecutive held-out sessions |
| **C4 - Coverage** | Contextual diversity: number of application categories, time slots, input devices | ≥ 4 categories, ≥ 3 time slots, all usual devices |

The code asked for 90 % of *simulated* impostors caught as well until 2026-12-28. It no longer does; with real guests, it still asks for 90 % of them.

Once ready, the model stays ready and keeps following its user: a weaker curve no longer brings an older model back, only missing data does. A mouse model ages: on the same corpus the error goes from 0.113 in the first week to 0.185 within the month and 0.242 after three to six months. A restored model older than four weeks is therefore a fallback until fresh data replaces it, not a proof of identity.

C3 is the decisive criterion. It deliberately measures only what can be measured honestly on one machine: that the model **keeps recognising its user** on sessions it has not seen, compared with the guests when they serve as reference. It says nothing about rejecting impostors; an EER estimated against foreign hardware would be flattering and false (design review B4). Impostor rejection is measured separately, with real same-machine sessions, in the evaluation protocol. C1 prevents computing C3 on too little data, C2 guarantees that a transient regime has not been frozen, C4 that a single context has not been learned.

### 5.2 The convergence curve (FR-22)

The system produces and displays the curve of **held-out false alarm rate versus enrolment volume**, recomputed at each step. It gives:

- the empirical `X` for this machine and this user (the volume beyond which the curve flattens);
- an estimate of the time remaining before the end of enrolment, at the observed rate of use;
- a publishable result, since the same curve can be computed on the public corpora for comparison.

### 5.3 Phases

| Phase | Entry | What the system does | Exit |
|---|---|---|---|
| **Bootstrap** | First start | Observes, decides nothing, shows no alert. Only the Humanity channel is active (it requires no enrolment). | After C1 at 30 % |
| **Enrolment** | End of bootstrap | Builds the template, displays C1 to C4 progress, decides with widened thresholds and signals that reliability is partial | All four criteria at 100 % |
| **Operational** | End of enrolment | Nominal decision, nominal thresholds, anchor template frozen | Permanent |
| **Adaptation** | Continuous, from Operational onwards | Updates the template only with windows classified with high confidence, bounded rate | Permanent |

### 5.4 Protection against poisoning (FR-23, FR-24, threat M10)

Continuous adaptation is a way in: a patient impostor can make the template drift towards his own behaviour.

Three safeguards:

1. **Admission filter**: a window feeds the update only if the statistic has stayed at `S = 0` over the last several windows **and** its own fused evidence is clearly negative.
2. **Bounded rate**: the template cannot move by more than a fixed fraction per 24-hour period, whatever the amount of data.
3. **Frozen anchor**: the enrolment template is kept intact. A dedicated expert continuously compares the current template to the anchor; cumulative drift beyond a threshold triggers a drift alert, not a silent adjustment.

### 5.5 Re-assurance: telling the system "it is me"

A new keyboard, an injured hand or a new desk can make the legitimate user look foreign for good. Without a way out, the tool gets uninstalled.

The way out is **re-assurance through real system authentication** (the platform's own password or biometric prompt). On success, the current regime is labelled as a new **mode** of the authenticated identity and starts its own enrolment.

It must be real authentication. A plain "it's me" button would be precisely the poisoning vector of threat M10: the impostor would press it.

## 6. Counting and revising profiles

### 6.1 Hierarchical model

The trap identified in the analysis (section 3.6) is that one person produces several regimes. The model therefore has two tiers:

```
Identity (presumed person)
   └── Mode (contextual regime: external keyboard, trackpad, late session)
          └── Template of the mode
```

A new, well-separated regime that is **temporally interleaved** with a known regime (fast alternation between the two within a single session) is a **mode** of the same identity, not a new person. A regime that occupies disjoint time ranges and never coexists with the other is a candidate for being a distinct identity. This temporal interleaving criterion is the main discriminant between "mode" and "person".

**At enrolment**, segments are grouped into regimes by agglomeration on their per-segment templates (`fit_modes`) and one template is fitted per regime. **At decision time**, a segment is scored against its best-matching mode (the one with the least evidence for the impostor hypothesis), so a person on two keyboards is not their own impostor, while an impostor has to be far from every mode. What modes add over per-signal mixtures is **joint structure**: a mixture makes each signal bimodal on its own, so someone copying regime A's holds and regime B's rhythm is plausible signal by signal, and only modes reject the combination (measured: 0 % detected by mixtures alone, 100 % with modes). Modes only help when regimes are well separated on every signal involved; otherwise the impostor borrows the mode where its mismatch is mild.

**Usage is a known regime.** Some regimes have an observable cause: people type and point differently when they play, write or browse, and the focus category says which (FR-5, eight values). Each window carries the category in focus when it ended. Once a usage holds enough of the owner's data (30 windows, 1500 keystrokes; 3000 pointer moves for the pointer), it gets its own keystroke modes and pointer template, and a window of that usage is scored against them only; a usage without them falls back to the global modes. The best-matching rule then only chooses among the modes of the current usage, so an impostor cannot borrow the owner's gaming rhythm while writing a document (measured on synthetic typists: 0 % detected by global modes, 100 % at the first window with usage-aware ones, no false alarm on the owner in either usage nor when typing in a game's chat; `research/results/2026-10-21-usage-aware/`). Modes stay inside each usage for exactly that chat case.

### 6.2 Clustering

Representation: each activity window produces a vector of normalised signals. Clustering operates on those vectors with a **Dirichlet process mixture** (number of components unbounded a priori), or with an online approximation (BIRCH-style incremental aggregation, followed by a periodically recomputed Bayesian Gaussian mixture).

### 6.3 Revision (FR-41, FR-43)

This is the intended behaviour: start by believing in several users, then understand through cross-checking that there are fewer.

At regular intervals the system tests each pair of profiles:

- **Merge** if the distance between the two templates (Hellinger or Bhattacharyya) falls below a threshold **and** the likelihood ratio favours the single-component model **and** the occurrences are temporally interleaved.
- **Split** if a profile becomes clearly bimodal on several independent signals **and** the two subsets are temporally disjoint.

Each revision produces a permanent entry in `profile_revisions`, with the quantified statistical reason, rendered in the console as a timeline:

```
D+3   3 profiles   (a1b2, c3d4, e5f6)
D+9   merge c3d4 ← e5f6
      reason: Hellinger distance 0.08 < threshold 0.15
              likelihood ratio 1 component / 2 components = 4.2
              temporal interleaving 0.71 (the two regimes alternate in 14 sessions)
      conclusion: same person, two modes (internal keyboard / external keyboard)
D+9   2 profiles   (a1b2, c3d4)
```

### 6.4 Uncertainty (FR-44)

The number of profiles is never displayed as a certain integer. The Dirichlet process mixture naturally provides a posterior distribution over the number of components, rendered as: **"2 profiles, credible interval 2 to 3"**.

## 7. Explainability (FR-53, FR-56)

Explainability is not an after-the-fact reconstruction: it is the direct reading of the fusion formula.

For every decision, the console renders:

1. **The waterfall**: bar chart of the contributions `w_i · q_i · e_i` sorted by absolute value, whose sum is exactly the displayed evidence (FR-31).
2. **The five dominant pieces of evidence**, in natural language, generated from a sentence template per signal. Example: *"Mean digraph latency is 118 ms against a usual 164 ms (2.9 robust deviations below the reference): 7.2 dB against the legitimate user."*
3. **What pulled the other way**: the signals that supported the legitimate user, to avoid showing only the case for the prosecution.
4. **The responsible channel**: Identity or Humanity.
5. **The trajectory**: the cumulative evidence curve over the last hour, with the threshold crossing points.
6. **The simulator**: sliders to change the value of a signal and watch the evidence and the level move live. This is what makes the identification logic understandable rather than something to be put up with.

## 8. Parameters and initial values

All values below are **starting hypotheses to be calibrated**, not justified constants. They are gathered in a single versioned configuration file, so that every experiment is reproducible.

| Parameter | Initial value | Calibrated in |
|---|---|---|
| `prior_db` | -25 dB (recognition meter: -10 dB) | Measured 2026-12-28 |
| `cusum_h_identity` | 35 dB, for `ARL0` above 8 h of use | Measured 2026-12-28 |
| `accuse_cap` | 10 dB per signal and window | Measured 2026-12-28 |
| `fallback_vouch_cap` | 1 dB per signal and window, without a population | Measured 2026-12-28 |
| `cusum_h_humanity` | set from `ARL0` = 30 days of use | WP 3 |
| `fusion_weights` | learned by logistic regression | WP 5 |
| `n_eff_max` | 20 observations per signal and window | WP 4 |
| `observation_clamp` | 6 dB | WP 4 |
| `overlay_threshold` | P = 0.50, i.e. `S` = 25 dB at this prior | Fixed by the need |
| `hysteresis` | 3 dB | WP 3 |
| `idle_reset` | 10 min | WP 3 |
| `typing_window` | 50 keystrokes or 60 s | WP 4 |
| `mouse_window` | 30 gestures or 60 s | WP 4 |
| `hellinger_merge_threshold` | 0.15 | WP 8 |
| `max_adaptation_rate` | 2 % of the template per 24 h | WP 6 |
