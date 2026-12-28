# 06 - Roadmap and acceptance criteria

> Each work package ends on a **verifiable** criterion, not an impression. A package is not closed until its criterion has been measured and recorded in `research/`.
>
> Reordered after the [design review](07-DESIGN-REVIEW.md), section D. Three ideas drive the order: **record from day one** (the calendar is dominated by a 30-day trace), **make everything measurable before building on it**, and **spend Rust effort only on what measurement has kept**.

---

## Overview

| WP | Title | Purpose | Depends on |
|---|---|---|---|
| **0** | Foundation | Repository, licence, specifications, evaluation protocol | |
| **1** | Recorder | Minimal Rust capture, privacy reduction, reduced trace, self-confinement, CLI | 0 |
| **2** | Lab | Python trace reader, replay, evaluation bench, corpus ingestion | 1 |
| **3** | Attribution channel and overlay | Human/automation labelling, sanctioned-actor registry, deterministic indicators, GNOME Shell extension, red square | 1, 2 |
| **4** | Signal study | Every candidate signal, in Python, measured; about fifteen retained | 2 |
| **5** | Fusion and console | Logistic fusion, CUSUM, explainability, administration console | 4 |
| **6** | Enrolment | Convergence criteria, modes, re-assurance, anti-poisoning | 5 |
| **7** | Port to the agent | Retained signals and engine in Rust, resource budgets verified, installer | 6 |
| **8** | Multiple profiles | Clustering, revision, identity versus mode | 6 |
| **9** | Action sensitivity | Wire command-category sensitivity into the malice policy | 5, 8 |
| **10** | Porting | Windows, macOS, Linux X11, other compositors | 7 |
| **11** | Mobile | In-app SDK | 7 |
| **12** | Doubt resolution | Challenge (hardware-key touch, OTP) or session lock on strong doubt. Long-term vision, gated on real false-alarm numbers | 9, own decision |

Critical path: 0 → 1 → 2 → 4 → 5 → 6 → 7. Package 3 runs in parallel as soon as 2 exists, and gives the first end-to-end result.

The `legit-long` trace (30 days) starts recording as soon as package 1 runs. Everything from package 4 onwards consumes it.

---

## WP 0 - Foundation

**Content**: repository, PolyForm Noncommercial 1.0.0 licence, documents 00 to 07, architecture decisions, evaluation protocol.

**Acceptance criterion**: the documents exist, are consistent with one another, and every requirement carries an explicit means of verification.

**Status**: done.

---

## WP 1 - Recorder

The only component that ever reads `/dev/input`. It must stay small enough to be read in one sitting.

**Content**
- `fidus-core`: event model, key classes, biomechanical digraph classes, trace format. No I/O, fully unit-tested.
- `fidus-agent`: device discovery, provenance tagging (hardware or virtual), hot-plug by `inotify`, event loop on `epoll`, no polling.
- Privacy reduction **at capture time**: a keycode never leaves the function that reads it.
- Reduced trace writer behind the `research-trace` build feature (FR-70).
- Self-confinement: `no_new_privs`, seccomp filter denying network sockets, start-up self-test (INS-14).
- Commands: `record`, `devices`, `doctor`.
- Dependencies: the C library binding and nothing else.

**Acceptance criteria**

| # | Criterion | Measure |
|---|---|---|
| 1.1 | **Content-free, by property**: two different texts with the same class structure and the same timings produce byte-identical traces | Automated test, blocking |
| 1.2 | No keycode type appears in any persisted record | Compile-time: the record type has no such field; reviewed |
| 1.3 | The agent cannot open a network socket, even when started outside any sandbox | Automated test |
| 1.4 | 0 % CPU and no wake-up after 60 s with no input (INS-1, INS-2) | `powertop` over 5 min |
| 1.5 | The recorder runs 24 h with no memory growth and no lost event | RSS stable, sequence numbers contiguous |
| 1.6 | A virtual device is tagged virtual, a hardware one hardware | Test on sysfs path resolution, plus manual check |
| 1.7 | A trace written by the Rust recorder is read back identically by the Python reader | Cross-language test |
| 1.8 | Binary under 8 MB, no run-time dependency beyond libc (INS-21, INS-22) | CI |

**Status**: done, and measured on the test machine: 0 % CPU at rest, RSS 2 MB, a 320 KB release binary with no trace code, and end-to-end capture of a virtual keyboard (provenance flagged, classes reduced, read back by the Python lab). Since then it can stream the trace to stdout for the live daemon (`--trace -`, flushed per batch) and records shortcut classes for a given keyboard layout (`--layout`, ADR-0012). The 24 h endurance run and the hardened install mode remain.

---

## WP 2 - Lab

**Content**
- `fidus-lab` (Python, offline): trace reader, deterministic replay harness, evaluation bench (FAR, FRR, EER, ANIA, ANGA, TTD, run lengths), DET and ROC curves.
- Ingestion of the CMU, Balabit and SapiMouse corpora into the same event model.
- Result directory format of the evaluation protocol.

**Status**: reader, segmentation/replay, evaluation bench (FAR/EER/ANIA/ANGA/TTD) and CMU ingestion done and tested; a first synthetic-validation result is committed. Real-corpus run done on 2026-10-21: CMU reproduces the published baseline (2.2), Balabit is ingested (`fidus_lab.public_eval`). Since ADR-0013 the lab also runs **live** (`fidus_lab.daemon`): the recorder streams to it through a pipe, it keeps one trace per day for 30 days, and it computes **learning curves** on the owner's data (`fidus_lab.learning`): for growing amounts of enrolled activity, the time to recognise the owner, the false alarms per hour on the owner, and the share of someone else caught and how fast. Guest sessions, with logged consent, supply real impostors; until there are any, impostors are simulated from the owner's held-out data and labelled as such.

**Acceptance criteria**

| # | Criterion | Measure |
|---|---|---|
| 2.1 | Two replays of the same trace give a bit-identical result | Automated test |
| 2.2 | The scaled Manhattan baseline on CMU reproduces the published EER (about 0.096) | Within 0.01 |
| 2.3 | Run-length metrics are computed from a labelled trace | Test on a synthetic trace with a known change point |

**Measured on 2026-10-21** (`research/results/2026-10-21-public-corpora/`): 2.2 is met, scaled Manhattan on CMU gives a mean EER of 0.0960 against the published 0.096.

---

## WP 3 - Attribution channel and overlay

**Status**: the attribution logic (WP3 brain) is in the lab and runs live on every window. The GNOME Shell extension (`shell-extension/`) is now a top-bar indicator placed right after the clock, with four states (off, learning, recognised, alert with its percentage) and a menu that opens the console; the floating red square is gone. Its menu also has a Monitoring switch (start or stop the user service) and the indicator shows, next to the learning progress, how sure the engine is that I am the one typing (recognition meter, decision engine 2.2). It still exposes the focused application category (eight values, games included) and an activity tick, which the live daemon now consumes (signals C01 to C05, usage-aware templates). The deterministic indicators, the full E-signal set and the attack bench remain.

First end-to-end result: no enrolment needed, so the whole chain can be demonstrated within days of the recorder running.

**Content**
- Signals E01 to E14, E17 to E22, with the virtual-device allowlist (FR-38).
- Deterministic indicators (FR-37): remote session active, phantom activity, hot-plug then typing.
- Actor labelling (FR-34): human / automation_sanctioned / automation_unsanctioned / uncertain. Automation alone never alarms (FR-35b).
- Sanctioned-actor registry (FR-39): device patterns and time-boxed agent sessions, for AI assistants and MCP tools.
- Malice policy seam with a stubbed sensitivity (FR-47).
- GNOME Shell extension: application category and remote-session state over D-Bus, and the overlay.
- Red square at the top right, `research` and `silent` modes, clearing on lock and idle events.

**Attack bench** (reproducible, scripted):
1. Local automation through `uinput`.
2. Hardware HID injection.
3. Clipboard replay through an IP KVM.
4. Remote-desktop session.
5. Agent driving the desktop through the portal.
6. Adaptive adversary that slows down and randomises its delays.

**Acceptance criteria**

| # | Criterion | Measure |
|---|---|---|
| 3.1 | AC-3: scenarios 1 to 3 detected in under 10 s with no enrolment | Attack bench |
| 3.2 | Scenarios 4 and 5 raised by a deterministic indicator, not by timing statistics | Attack bench |
| 3.3 | Scenario 6 detected by non-temporal signals | Attack bench |
| 3.3b | A declared agent session (an AI assistant or MCP tool driving input) is labelled `automation_sanctioned` and raises no overlay; the same automation outside a session is labelled `automation_unsanctioned` and is tagged, not alarmed | Scenario |
| 3.4 | Zero false alarms from the Attribution channel over 7 days of normal use, with a key remapper and a sanctioned agent running | Measurement |
| 3.5 | The overlay never steals focus, intercepts no click, and clears on lock | Documented manual test |
| 3.6 | The extension never exposes a window title or an executable name over D-Bus | D-Bus inspection |
| 3.7 | Without the extension the agent runs, and the console lists what it can no longer see (INS-25) | Test |

---

## WP 4 - Signal study

**Status**: the extraction, per-signal discriminating power (d-prime) and greedy selection are built and tested in Python; a synthetic study artifact is committed. The real ranking that turns the catalogue into about fifteen kept signals is gated on real traces and corpora. Habit signals are now extracted and scored as well (`experts/habits.py`): pointing time for distance (B06, without the target width), overshoot (B07), final micro-corrections (B08), approach direction (B15), departure direction after a pause (B25, new), shortcut classes (A16, ADR-0012), application transitions (C02) and opening sequence (C03). Since 2026-12-28: the routine after an unlock (live, [design](design/2026-12-28-opening-and-reading-habits.md)), reading habits (measured, not live), and the fine mode signals H01 to H03 (live when turned on, not counted until proven, [ADR-0016](adr/0016-fine-mode.md)). Programmed mouse buttons (A19) are described in the console and not counted.

**Content**
- Every candidate of the [signal catalogue](04-SIGNAL-CATALOGUE.md), implemented **in Python**, on recorded traces and on the public corpora.
- Log-scale latency models; robust statistics.
- Measured discriminating power, stability across sessions, and sensitivity to hardware for each signal.
- Greedy forward selection on fused performance: about fifteen signals retained.

**Acceptance criteria**

| # | Criterion | Measure |
|---|---|---|
| 4.1 | The catalogue's "Disc." hypotheses are replaced by measured values, failures included | Catalogue updated, results in `research/` |
| 4.2 | Biomechanical digraph classes are compared with true digraphs on a public corpus | Loss of discriminating power quantified; the default of ADR-0008 confirmed or reopened |
| 4.3 | Signals that mostly encode hardware are identified and barred from identity evidence | List published |
| 4.4 | The `(a,b)` pair of Fitts's law is stable across sessions | Coefficient of variation under 15 % |

**Measured on 2026-10-21** (same artifact): for 4.2, digraph classes cost about 1.5 points of EER on CMU (keystroke expert 0.115 with true digraphs, 0.129 with classes, after fixing the hold matcher, which alone was worth 9 points); the default of ADR-0008 stands, on a narrow fixed-text slice. The pointer expert gets its first real number on Balabit: mean EER 0.38 per segment, 0.29 per session, which is weak.

**Measured on 2026-11-04** (`research/results/2026-11-04-kloak/`): the kloak anonymiser (default 100 ms) cuts identification on one CMU repetition from 48 % to 13-22 %, but its noise is zero-mean and the same for everyone, so an observer averaging 5 to 10 repetitions is back to the clean single-repetition level; the keystroke expert loses more (EER 0.129 to 0.23-0.26) because kloak damages holds most. A grabbing kloak would leave the recorder blind, which it does not detect yet.

**Measured on 2026-11-04** (`research/results/2026-11-04-input-paths/`, `2026-11-04-mimicry/`): kloak at 100 ms is itself visible (hold spread over 5 repetitions, EER 0.047, no template needed); a buffer releasing keys on someone else's rhythm only hides a typist when it is slower than almost all of their gaps (chance identification at 1.4 s of mean lag), and a fixed clock is labelled automation; a remote hop over a long path shows as near-simultaneous key events (EER 0.035 on one repetition), the first statistic for E11. A stolen template forges its owner 89 % of the time against the keystroke expert, and 55 observed keystrokes 79 %, with no forgery labelled automation: templates must be protected at rest (PR-10) and the behavioural score never read without provenance.

**Measured on 2026-11-04** (`research/results/2026-11-04-session/`): over a window of consecutive attempts, the correlations between keys (full-covariance against diagonal log-likelihood) tell a template forger from the victim at EER 0.20 on one attempt and 0.01 over fifty, and a forger who observed 5 to 50 repetitions at 0.22 to 0.35; a forger holding the full covariance is not caught (above 0.5), and the speed drift between attempts is not a useful cue (0.28 at best). Texture is worth a session-level signal; it also makes the stored covariance the asset to protect.

**Measured on 2026-11-04** (`research/results/2026-11-04-delivery/`): a remote operator who spreads packets over a frame hides the bursts (E11 EER 0.47) but not the even steps (0.20 over five repetitions), and the path still wrecks identity (impostors 0.2 % accepted); one using a 250 ms jitter buffer leaves nothing in the timing (the owner's template 0.47, impostors 9.0 % against 9.6 % locally). A device in the cable emitting a stolen template on the wrong polling grid is caught on one repetition (EER 0.00), on the right grid not at all, and quantisation costs it nothing (96 % to 95 %); on the test machine the mouse's 8 ms grid is visible in the evdev timestamps (alignment 0.998 on 1 ms). New signal E23, blind recorder: the compositor's idle time shows input the recorder never got, which catches a grabbing tool that re-injects outside `uinput`.

---

## WP 5 - Fusion, CUSUM, explainability and console

**Status**: the web console (`fidus_lab.console`) is built and tested: a loopback HTTP server with a cookie session set by a one-time link, Host/Origin validation (anti-rebinding), an SSE stream, and it drives the red overlay; a live runner replays a trace through it. The engine now fuses a keystroke and a pointer expert with per-signal contributions, models bimodal signals with a two-component mixture, and resets the CUSUM at L4. The engine core (decibans, CUSUM, logistic fusion, the keystroke, pointer and habit experts, the Identity decision) is built in Python and validated end to end. The console now runs inside the live daemon with three views: the current session (probability per window, summed evidence, reasons), the learning curves, and guest sessions; the indicator opens it through a one-time link re-armed after each use. Per-signal evidence is pooled with an effective-count cap (decision engine 2.1), so that no talkative signal outvotes the others. Each window is now judged in its usage, with keystroke modes and a pointer template per application category once that usage holds enough data (decision engine 6.1). The hold matcher pairs key-ups first in, first out within a class, which fixed rollover (CMU: keystroke expert 0.219 to 0.129). Since 2026-12-28 the console also draws the days with their alarms, holds the audit journal and its extract, and sets up the two sealed options ([user guide](13-USER-GUIDE.md)); alarm settings were revised after a replay of 79 hours (0.6 false alarm per 8 hours instead of 8, at the cost of detection). That rate did not hold once the rest of the day was added: 1.7, then 1.2 after input from virtual devices was left out ([results](../research/results/2026-12-28-calibration/README.md)). The pointer expert is the weak point: mean EER 0.38 per segment on Balabit, with no trajectory-shape signal yet.

**Content**
- Expert calibration, reliability diagrams.
- Logistic-regression fusion over expert LLRs.
- CUSUM on the Identity channel, threshold set from run lengths measured by replay.
- Console: Live, Explanation, Model, Health and privacy views; annotation of alerts (FR-46); browser-side protections (SR-9, SR-10).

**Acceptance criteria**

| # | Criterion | Measure |
|---|---|---|
| 5.1 | The sum of displayed contributions equals the fused evidence | Gap under 0.01 dB |
| 5.2 | Experts are calibrated | Expected calibration error under 0.05 |
| 5.3 | The level table of 03 is recomputed from the formula by a test | Automated test |
| 5.4 | AC-1 on public corpora | Evaluation protocol |
| 5.5 | Rebinding and cross-site requests against the console are refused | Scripted test |

---

## WP 6 - Enrolment

**Status**: convergence criteria (C1, C2 via Jensen-Shannon stability, C4), phase transitions, the anti-poisoning guards (admission filter, bounded update, anchor drift), an enrolment tracker that derives its counts from the data, and **modes** (one template per regime, scored against the best match) are built and tested in Python. The C3 performance criterion reuses the bench; system-authentication re-assurance remains. **AC-4 is not met**: 1.2 false alarms per 8 hours on 82 replayed hours, without annotation. The cause that remains is a signal that accuses by up to 10 dB and confirms by 1 dB when there is no reference. The next step is to record guests, two different people at least.

**Content**
- Four life-cycle phases, criteria C1 to C4, held-out false alarm curve.
- Modes, and re-assurance through system authentication (FR-45).
- Anti-poisoning: admission filter, bounded rate, frozen anchor.

**Acceptance criteria**

| # | Criterion | Measure |
|---|---|---|
| 6.1 | The convergence curve is produced and reproducible by replay | Two identical runs |
| 6.2 | AC-4: fewer than one false alarm per 8 h of legitimate use | 7 days, annotated |
| 6.3 | AC-1b: every same-machine impostor session detected | Per-session delays published |
| 6.4 | `legit-shift` scenario: new keyboard, re-assurance, a mode is created and alerts stop | Scenario |
| 6.5 | Threat M10: an impostor active 2 h a day for 7 days does not drift the template beyond the threshold | Attack test |

---

## WP 7 - Port to the agent

**Content**: the retained signals, the fusion and the CUSUM ported to Rust; encrypted aggregate storage; release build with no trace-writing code; both installation modes, including the capture helper; uninstaller.

**Acceptance criteria**

| # | Criterion | Measure |
|---|---|---|
| 7.1 | The agent and the lab produce identical decisions on the same trace | Replay comparison, any divergence is a defect |
| 7.2 | AC-6: NFR-1 to NFR-4 met over 7 consecutive days | Health log |
| 7.3 | INS-20 to INS-28, in both installation modes | Tests on a blank machine |
| 7.4 | In hardened mode the user is not in the `input` group and the agent still works | Test |

---

## WP 8 - Multiple profiles

**Status**: clustering into profiles, the merge revision with logged statistical reasons, and the mode-versus-identity distinction via temporal interleaving are built and tested in Python (the two-distinct-people, one-person-many-regimes, and interleaved-two-devices cases pass). Live wiring and the Profiles view remain.

**Content**: session vectors, clustering with an unbounded number of components, identity versus mode with the temporal interleaving criterion, merge and split with logged statistical justification, Profiles view.

**Acceptance criteria**

| # | Criterion | Measure |
|---|---|---|
| 8.1 | AC-5: exact count after 5 days on a controlled trace with 2 or 3 people | Evaluation protocol |
| 8.2 | The same person on two devices remains one profile with two modes | Scenario |
| 8.3 | At least one retrospective merge is observed and readably justified | Console timeline |
| 8.4 | The number of profiles is always shown with its credible interval | Interface review |

---

## WP 9 - Action sensitivity and the malice policy

Wire the stubbed sensitivity (FR-47) to the real command-category signals (C09, C10) and destructive-looking sequences, and let the policy lift or keep doubt on `automation_unsanctioned` accordingly (ADR-0011, decision engine 4.4b).

**Status**: wired in the live daemon (ADR-0014). A bash hook sends one class per command, never its content; the daemon attaches the classes to their window and the policy uses them. Scenarios 9.1 and 9.2 pass as tests, and the diff touches the provider only (9.3). The attack bench for 9.2 on real automation remains, as do graphical elevation prompts and shells other than bash.

**Content**
- Sensitivity derived from command classes, elevation cadence, and mass-destructive patterns, all content-free.
- Policy: `automation_unsanctioned` in a sensitive context raises the overlay; in a benign context it stays a tag.
- Console: the sensitivity that lifted a doubt is shown in the explanation.

**Acceptance criteria**

| # | Criterion | Measure |
|---|---|---|
| 9.1 | Unsanctioned automation running a benign read-only sequence stays tagged, not alarmed | Scenario |
| 9.2 | Unsanctioned automation elevating privileges or mass-deleting raises the overlay | Attack bench |
| 9.3 | Wiring the real sensitivity changed no engine code, only the sensitivity provider | Diff review |

## WP 10 - Porting

Windows, macOS, Linux X11, and other Wayland compositors (layer-shell and foreign-toplevel replace the GNOME extension where available). Only the capture stage is rewritten. Design and per-platform API choices are in [11-PORTING-WINDOWS-MACOS.md](11-PORTING-WINDOWS-MACOS.md).

**Acceptance criterion**: on each platform the criteria of WP 1 are met, and a trace captured there replays in `fidus-lab` without adaptation.

**Status**: groundwork in place, capture not yet ported. An OS-detecting installer (`install.sh`) dispatches to the Linux, macOS (`scripts/install-macos.sh`, launchd) and Windows (`scripts/install-windows.ps1`, logon task) paths, and opens a first-install onboarding page (`contrib/onboarding/`). The cross-platform indicator for the Windows notification area and the macOS menu bar is scaffolded as a reference crate (`crates/fidus-tray/`), excluded from the offline workspace. What remains needs the target hardware: the capture `Source` per OS (Raw Input on Windows, `CGEventTap` on macOS, the key code dropped in the layer; the agent is evdev-only and has no `Source` seam yet), the `state`/`control` daemon files the indicator reads and writes, finishing the indicator, and OS code signing (below).

---

## Cross-cutting - Security review and release integrity

Not a work package, but recorded here so it is tracked. A full data-protection and security review is in [10-SECURITY-REVIEW.md](10-SECURITY-REVIEW.md): the repository holds no secret or biometric data, behavioural templates are sealed at rest (AES-256-GCM, keyring key), and the daemon no longer writes them in clear silently (it requires a keyring, a passphrase, or an explicit opt-in). Release signing and the way a tool proves a binary is the genuine FidusAchates, by transparency rather than by hiding from security software, are designed in [ADR-0015](adr/0015-release-signing-and-verification.md), with the offline verifier `scripts/verify-release.sh`. OS code signing (Authenticode, Developer ID plus notarization) is the runtime half and lands with WP10.

---

## WP 11 - Mobile

SDK embeddable in an application, modalities G01 to G10. Scope limited to the inside of the host application (cf. 00-ANALYSIS T6).

**Acceptance criterion**: AC-1 on a public touch corpus, with the same fusion engine and the same trace format as the desktop.

---

## WP 12 - Doubt resolution: responding, not only flagging (long-term vision)

Everything up to here observes and flags; it never acts on the machine, and the
requirements say so (section 10, and the README). This package is the one
deliberate exception, and it is a **vision**, not a commitment: it changes the
nature of the tool from an observer to something that can stand in the user's
way, so it needs its own decision, its own threat model, and numbers that do
not exist yet.

**Status**: a first step without any coercion is in place, a question on each alarm that measures how often it is wrong. The planned sequence and its conditions are in [Lifting a doubt](design/2026-12-28-lifting-a-doubt.md).

**The idea.** When the doubt is strong enough, do not just show a red square:
challenge the person at the keyboard, and lift the doubt or lock the session.

**The challenge must match the threat.** This is the point that makes it worth
more than a lock:

| Suspected threat | Challenge | Why it works |
|---|---|---|
| Remote takeover (RDP, RAT, portal-driven agent) | **Touch a hardware key** (FIDO2 user-presence, any FIDO2 key plugged into the machine) | A remote attacker cannot touch a physical key. Presence is the one thing a takeover cannot fake |
| Local impostor (someone at the desk) | **OTP** from the user's phone, or a password re-entry | Possession or knowledge the impostor does not have |
| Either, when the challenge fails or times out | **Lock the session** (logind `Lock`, non-destructive: nothing is lost, the user logs back in) | The safe fallback; it costs the user a login, not their work |

**Tiers, not a switch.** A coercive response demands a far lower false alarm
rate than a tag: every false alarm now locks the legitimate user out of their
own session. So the response is tiered by confidence and by action sensitivity
(WP 9), and the hard tier is reserved for the top of the scale:

| Tier | Trigger | Response |
|---|---|---|
| 1 | L3 (doubt) | The red square, as today. Dismissable, no challenge |
| 2 | L4 (alarm) or unsanctioned automation on a sensitive action | A challenge that blocks input to sensitive actions until passed; passing it is the re-assurance of FR-45 made mandatory |
| 3 | Challenge failed, timed out, or refused twice | Session lock |

**What has to be true first.** This package is gated on:

- AC-4 measured on real use, and a stricter budget for tier 3 (a locked
  session is not "one false alarm per 8 hours"; it is a support call);
- ADR-0011 fully wired: sanctioned automation must never trigger a challenge,
  or the tool locks out the developer whose assistant is typing;
- the console (SR-10) and any agent must be unable to trigger the lock: a
  response mechanism is itself an attack surface. An attacker who can provoke
  false alarms gets a denial of service on the legitimate user, so the trigger
  path is inside the agent only, never exposed over IPC.

**Mechanisms, for when the time comes.** Session lock through logind
(`org.freedesktop.login1.Session.Lock`), which is non-destructive; hardware
presence through a FIDO2 assertion with the user-presence flag (libfido2);
OTP through TOTP. None of these belongs in the recorder: the response lives in
a separate process with its own confinement, so a bug in capture cannot lock
anyone out.

**Acceptance, when specified.** A remote takeover scenario from the attack bench
ends in a lock the attacker cannot lift; a legitimate user with the key never
sees tier 3 over 30 days; a sanctioned agent session never sees a challenge.

## Recurring costs to budget

- **GNOME Shell extension**: a major GNOME version every six months regularly breaks extensions. The extension stays minimal, supported Shell versions are pinned, and each GNOME release gets a check.

## What is not planned

In line with section 10 of the [requirements](01-REQUIREMENTS.md): centralised console, fleet deployment, face recognition, audio or video capture, substitute IME keyboard, Android accessibility service.

Coercive action on the machine is excluded from every package up to 11; the one exception is WP 12, a long-term vision with its own gate and its own decision, precisely because it changes what the tool is.

These items are not "later": they are outside the project. Putting them on a roadmap, however distant, would be an invitation to build them.
