# 12 - Study: existing work, and what is worth adding

> 2026-12-28. Extends [00-ANALYSIS.md](00-ANALYSIS.md) section 3 with user and entity behaviour analytics (UEBA), habits, audit logs and the workplace. Section 6 is a proposal; items 1 to 3 were done the same day.

Each claim is marked with its provenance: **[read]** in the source itself, **[summary]** from an abstract, a search summary or a secondary page, **[project]** measured or already stated in this repository.

## 1. In short

1. UEBA products and FidusAchates answer different questions. UEBA reads server and application logs to find an unusual account. FidusAchates reads the hand, to say whether it is the same person. Their methods transfer; their code and data mostly do not.
2. The largest gap in the project is not a missing signal. It is that **without other people's data, the engine has nothing to compare its user with** [project].
3. For reading habits, how long the pointer stays still looks more promising than following the line.
4. An audit key and a template key must not be the same key, above all in a company.

## 2. The starting list, checked

| Source | Finding | Use here |
|---|---|---|
| [OpenUBA](https://github.com/GACWR/OpenUBA) | Active (last push 2026-10-17), Apache-2.0, 535 stars. Kubernetes, PostgreSQL, Spark, Elasticsearch [read] | Ideas only: cases, analyst feedback, model versions. Far too heavy for one computer |
| [variationalkk/UEBA](https://github.com/variationalkk/User-and-Entity-Behavior-Analytics-UEBA) | Last push 2021, TensorFlow 1.8, CERT r4.2. The authors call their features and models "very simple samples" [read] | None directly |
| [prajwalnayaka/UEBA](https://github.com/prajwalnayaka/UEBA) | 5 synthetic administrators over 30 days, precision 0.67 to 0.95 on data the author generated and tuned [read] | None: it measures its own generator |
| [CERT insider threat data](https://kilthub.cmu.edu/articles/dataset/Insider_Threat_Test_Dataset/12841247) | A review of 131 studies finds that most use r4.2, which inflates results; features matter more than model complexity [[summary](https://fvv.um.si/rV/arhiv/2026/2026-02-Jurisic-Tomicic-E.html)] | Not a benchmark for this project: no pointer or keystroke timing |
| [Autoencoder with Doc2Vec](https://arxiv.org/html/2505.11542v2) | Real logs of a financial institution. Threshold at the 95th percentile, so about 5 % of normal activity is flagged by construction; no false positive rate given [read] | Not kept: opaque next to additive evidence, and it needs process names |
| [Sigma](https://github.com/SigmaHQ/sigma) | Very active [read] | Kept, for correlation (section 6, item 7) |

On imbalance, the starting list gives about 0.02 % of abnormal events for CERT r4; another paper gives about 0.03 % of instances [[summary](https://arxiv.org/pdf/2211.14437)]. Same order, same lesson: a global score means nothing, false alarms per person and per day do.

## 3. Closer work

### 3.1 Impostors at a real desk

- **[TWOS](https://github.com/ivan-homoliak-sutd/twos)**: 24 people over 5 days, with mouse, keystrokes, processes and logons, and **12 masquerader sessions of 90 minutes** [read]. The closest public match to "someone else takes over". Access needs a signed agreement sent by e-mail, research use only, and a supervisor's confirmation for students and research assistants [read].
- **WUIL**: masquerade detection from the way people move through their folders. Intrusions were scripted [[summary](https://arxiv.org/pdf/1805.01612)]. Useful as an idea for the fine mode only.
- **[Computer usage profiles](https://arxiv.org/pdf/2105.09900v2)**: 31 people on Windows 10 for 8 weeks [read].
  - 83.9 % repeat their habits daily, which supports the opening-routine idea.
  - The best score (F 99.90 %) must not be quoted alone: 95.69 % of the top features are network-related. It mostly recognises which sites and services a person uses.
  - The best window was 10 minutes. That is not "within seconds".
  - Models that see other people's data beat models that see one person's only.

No study was found of the first actions after an unlock. That is a gap to measure, not proof that it works.

### 3.2 Pointer

- [Li, Devlen and Hou, 2026](https://arxiv.org/pdf/2611.23859) [read]: mean EER 5.21 % and 12.70 % on the two Balabit protocols, 4.94 % on TWOS. A single sample of 125 events was "impractical for authentication"; scores had to be accumulated. Speed along the path helps, and so does **absolute position**, which the strict trace does not keep.
- The project's pointer expert is at 0.29 per session on Balabit [project]. There is room for better signals before asking for more intrusive data. The protocols differ, so the figures are not directly comparable.
- [Tan et al.](https://arxiv.org/pdf/1905.11831) [read]: generated trajectories evade mouse models even when the attacker does not have the model, only recorded user data. The pointer must never decide alone.

### 3.3 Reading

- [Huang et al., 2012](https://microsoft.com/en-us/research/wp-content/uploads/2012/01/Final_GazeCursor_CHI12.pdf) [read], 36 people on search result pages:
  - the pointer was still 58.8 % of the time overall, **from 29 % to 79 % depending on the person**;
  - it followed the text 2.5 % of the time; 22 people of 36 were at 2 % or less, the highest at 8 %.
- [Rodden et al., 2008](https://research.google.com/pubs/archive/34367.pdf) [read] describe three patterns: following horizontally, following vertically, marking a result. They say that recognising them from mouse data alone needs further work.
- Kirsh and Joy call pointer-assisted reading uncommon, and note that people also select text to mark what they read [summary].

So line following and highlighting are likely to be **rare but telling**: useful when seen, silent most of the time. Pointer rest and scroll style should come first. These studies compare people with each other; none I read shows that the habit is stable from day to day in one person. That is what step 1 has to measure.

### 3.4 Judging honestly

[Eberz et al.](https://www.cs.ox.ac.uk/publications/publication10952-abstract.html) [summary]: 13 of 25 papers reviewed put impostor data in training or pick training data at random across time. Errors are then underestimated by 63 % and 81 %. A mean EER also hides the few impostors who are never caught.

### 3.5 Commercial products

Plurilock claims to confirm identity [every 3 to 5 seconds](https://plurilock.com/glossary/continuous-authentication/) after 20 to 30 minutes of learning. I found no independent evaluation [summary].

### 3.6 AI agents

Two 2026 papers find that browser agents betray themselves by pointer events that exist only at the click [summary: [2607.26935](https://arxiv.org/html/2607.26935), [FP-Agent](https://www.researchgate.net/publication/404441375_FP-Agent_Fingerprinting_AI_Browsing_Agents)]. "A click with no approach movement" is a cheap attribution signal, to be tested on desktop agents, which these papers do not cover.

## 4. Audit logs

- The journal's own sealing had flaws from 2012, among them unnoticed truncation; a corrected scheme is used since systemd 255 [[summary](https://publikationen.bibliothek.kit.edu/1000178591/156737681)]. The lesson: sealing entries is not enough. **Quiet periods must be sealed too**, or the end of a log can be cut off unseen.
- [Timesketch](https://github.com/google/timesketch) is an open forensic timeline tool. Its import needs three fields: `message`, `datetime`, `timestamp_desc` [summary]. Exporting them costs almost nothing.
- The [CNIL recommendation on logging](https://www.cnil.fr/sites/cnil/files/atoms/files/recommandation_-_journalisation.pdf) [read]: keep logs six months to one year in most cases, timestamp and sign them when created, inform users, and treat reuse for another purpose as misuse. The project keeps 30 days today.

## 5. Workplace

This is a technical reading, not legal advice.

- For workplace biometric access control, the [CNIL](https://cnil.fr/fr/question-reponses-sur-le-reglement-type-biometrie) prefers a **template under the person's exclusive control**. Shared or employer-only control must remain exceptional, an impact assessment is mandatory, and employee consent is rarely a valid basis [read]. The text names neither keystroke, nor mouse, nor continuous authentication: whether it applies here has to be asked.
- A company was fined 40,000 euros in December 2024 over software that, among other things, counted periods without mouse or keyboard activity as inactivity [[summary](https://www.cnil.fr/fr/surveillance-excessive-des-salaries-sanction-de-40-000-euros-entreprise-secteur-immobilier)]. **A company extract must therefore never show inactivity.**
- The [AI Act, annex III](https://artificialintelligenceact.eu/annex/3/) excludes systems whose sole purpose is to verify identity from its biometric point 1(a), but point 4(b) covers systems meant to monitor and evaluate the behaviour of workers [read]. The boundary needs a lawyer.

**Consequence for the design.** "Everything opens with the administrator's key" should become two keys:

| Data | Person at home | Company |
|---|---|---|
| Template and detailed traces | Their own key | The employee's computer only; the auditor cannot open them |
| Audit timeline | Their own key | The auditor's key |
| Opening the timeline | Free | Logged, limited to a period, with a reason |

## 6. Proposed additions, in order

| # | Addition | Why | Mode | When |
|---|---|---|---|---|
| 1 | **Reference population built from public data**, limited to signals that depend little on hardware | Gives a comparison point to someone with no guests. Can mislead if it only recognises foreign mice, so it is judged against real guests and dropped if it does not help | Strict | Measured, kept off until real guests decide ([results](../research/results/2026-12-28-habits/README.md)) |
| 2 | **Stricter evaluation**: split in time, impostors never seen in training, false alarms per day, worst impostor and not only the mean | Every later choice depends on it | Strict | With step 1 |
| 3 | **Pointer rest and scroll style first**, line following and highlighting second | Section 3.3 | Strict | Measured, not live: weak without other people ([results](../research/results/2026-12-28-habits/README.md)) |
| 4 | **Path shape**: speed profile, curvature, straightness | Weakest expert today, no new data needed | Strict | After step 1 |
| 5 | **Click with no approach movement**, for attribution | Cheap signal against agents | Strict | After step 1 |
| 6 | **Audit log**: signed entries, sealed quiet periods, two keys, Timesketch export, configurable retention | Sections 4 and 5 | Both | Done ([design](design/2026-12-28-audit-timeline.md)) |
| 7 | **Correlation**: unusual opening followed by an elevation, mapped to ATT&CK, exportable as Sigma rules | Two weak facts together are worth more than one strong score. Command classes already exist (ADR-0014) | Both | After step 2 |
| 8 | **Coarse pointer zone** (for example a 3 by 3 grid), **encrypted application fingerprint** | First candidates for the fine mode; gain to be measured against strict | Fine | Built, gain not measured yet ([design](design/2026-12-28-fine-mode.md)) |

For step 3, [age](https://github.com/FiloSottile/age) can seal data to a public key, so the computer writes what it cannot read back. A TPM can tie the running key to the machine.

## 7. Not kept

- **A UEBA platform**: built for a fleet and a server.
- **Autoencoders and recurrent networks**: too little data per person, and they lose the exact explanation.
- **Sites, domains, process names and paths**: they identify people well, precisely because they tell what people do. This breaks the first rule of [05-PRIVACY.md](05-PRIVACY.md), even in the fine mode, unless a measured gain and a separate decision justify it.
- **CERT as a benchmark**: wrong kind of data.

## 8. Limits of this study

Several sources were only reached through summaries, as marked. The SOUPS 2014 paper on window and launch habits, the closest to the opening routine, could not be downloaded. Step 1 was coded without it, so it is still to be read: <https://cups.cs.cmu.edu/soups/2014/workshops/papers/syntropic_chari_8.pdf>. Nothing was measured for this document; what step 1 measured afterwards is in `research/results/2026-12-28-habits/`.
