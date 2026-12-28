# FidusAchates

**Implicit continuous authentication through behavioural biometrics, local and explainable.**

> *Fidus Achates*: the faithful companion of Aeneas. The one who walks alongside, who recognises, and who warns.

FidusAchates learns the way a person uses a device (typing rhythm, pointer gestures, sequence of applications, temporal rhythm), then continuously assesses two distinct questions:

1. **Is it still the same person?**
2. **Is it still a human?** (automaton, AI agent, HID injection, remote takeover)

All of it **without ever recording what is typed**, **with no network access at all**, and **explaining every decision**.

---

## Read this before installing

**This tool reads `/dev/input`. It therefore technically has the capabilities of a keylogger.** The project is designed never to use them that way, and that constraint is verified by blocking tests in continuous integration, but the power exists. Install it only if you are prepared to read the code, or to trust someone who has.

**Known limit, which cannot be worked around under Wayland:** there is no reliable way to detect that an input field is a password field. Protection rests on an application blocklist, immediate manual suspension (the Monitoring switch of the indicator), and the fact that no key code is ever kept. The live daemon also drops every key event typed at the lock screen and into the prompt that follows `sudo`, `passwd` or `ssh-keygen`, since even key classes would give a password's length and shape. See [docs/05-PRIVACY.md](docs/05-PRIVACY.md) section 5.

**Never observe another person without their explicit prior consent.** A behavioural template is biometric data in the sense of the GDPR (art. 4-14), falling under article 9. The conditions to meet before any use involving a third party are listed in [docs/05-PRIVACY.md](docs/05-PRIVACY.md) section 4.3.

---

## Status

The decision logic of the whole project is built and tested in Python (the lab),
the recorder is built in Rust and measured on a test machine, and the two
interfaces (the GNOME top-bar indicator and the local web console) exist. The
research build runs live (ADR-0013): it learns from its user's
activity and shows, in the console, how long it needs to know them and how fast it
catches someone else. It judges each window in the usage it was typed in
(playing, writing, browsing...), with its own templates per usage. Its signals
have been measured on public corpora of typing and of mouse use
([how the research is done](research/HOW.md)).

**Evidence so far.** In a single-participant pilot (79 hours, replayed), the
engine raises 0.6 false alarm per 8 hours (95 % interval 0.2 to 1.3) and catches
31 of 116 simulated impostors, with thresholds chosen on those same hours
([results](research/results/2026-12-28-false-alarms/README.md)). It did not hold
on the hours that followed: 1.2 per 8 hours over 82 hours, after one more
correction ([results](research/results/2026-12-28-calibration/README.md)). It is a
research instrument, not a protection to rely on. The methods, figures and
limits are in the [research report](research/report/README.md), published with
the articles at **<https://socold.github.io/FidusAchates/>**.

| WP | Purpose | Status |
|---|---|---|
| 0 | Analysis, specifications, architecture, licence | done |
| 1 | Recorder: capture, privacy reduction, reduced trace, self-confinement | done, measured on the test machine |
| 2 | Lab: trace reader, replay, evaluation bench, corpus ingestion | done; CMU baseline reproduced (EER 0.0960 against 0.096), Balabit ingested |
| 3 | Attribution channel, GNOME Shell extension, top-bar indicator | logic, extension and live wiring done; attack bench remains |
| 4 | Signal study in Python, about fifteen signals retained | machinery done; digraph classes measured on CMU (about 1.5 points of EER); real ranking needs same-machine recordings |
| 5 | Fusion, CUSUM, explainability, console | done (bimodal mixtures, per-signal explanation, usage-aware templates, recognition meter, live console with learning curves, day-by-day timeline and audit journal) |
| 6 | Enrolment, convergence criteria, anti-poisoning, modes | done (re-assurance remains) |
| 7 | Port of the retained signals to the Rust agent | to do (after signals are chosen on real data) |
| 8 | Multiple profiles and revision (counting users) | done |
| 9 | Action sensitivity wired into the malice policy | wired live through a shell hook that sends classes only (ADR-0014); attack bench remains |
| 10 | Porting to Windows, macOS, X11, other compositors | groundwork: OS-detecting install, onboarding, indicator scaffold; capture per OS remains |
| 11 | Mobile SDK | to do |
| 12 | Doubt resolution: challenge or session lock (long-term vision) | a question on each alarm, no coercion; the rest waits for its [conditions](docs/design/2026-12-28-lifting-a-doubt.md) |

Detailed roadmap with acceptance criteria and per-package status:
[docs/06-ROADMAP.md](docs/06-ROADMAP.md).

## Running and testing it

The recorder builds in a container, so Rust is not needed on the host:

```bash
make docker-test          # build and test the Rust recorder, offline, in Docker
```

The lab (the decision engine, attribution, enrolment, profiles, console) is pure
Python, standard library only:

```bash
cd lab && python3 -m pytest        # the full lab test suite
```

Analyse a reduced trace end to end (segments, actor labels, decisions, outcomes):

```bash
python3 -m fidus_lab <trace.fidustr>
```

Replay a trace through the console, which streams the analysis and drives the indicator:

```bash
python3 -m fidus_lab.console_main <trace.fidustr> --open
```

The indicator is a GNOME Shell extension. Install it, then **log out and back
in** (GNOME does not rescan the extensions directory live on Wayland) and enable
it:

```bash
cp -r shell-extension/fidusachates@socold.github.io ~/.local/share/gnome-shell/extensions/
# log out and back in
gnome-extensions enable fidusachates@socold.github.io
# turn the indicator red at 72% directly:
gdbus call --session -d org.fidusachates.Overlay -o /org/fidusachates/Overlay \
  -m org.fidusachates.Overlay.SetConfidence 72 Identity
```

A reduced trace is produced by a recorder built with the `research-trace`
feature: `fidus-agent record --trace out.fidustr --layout azerty` (`--trace -`
streams it to stdout).

### Running it live

One script installs the recorder, the extension and a systemd user service that
starts the live daemon with the graphical session (membership of the `input`
group is the only prerequisite, no root):

```bash
scripts/install-user.sh
# log out and back in once, so GNOME loads the extension
systemctl --user status fidusachates      # the daemon
systemctl --user disable --now fidusachates   # stop everything
```

What it costs: the daemon refits the model every five minutes while it is
still learning (every thirty once ready) and recomputes the learning curve
every three hours, but only when something was typed since the last fit, so an
idle machine pays nothing. A full refit on a month of data is about a minute of
one core, the curve two to three. `python3` at 100 % in `top` for
more than a few minutes is a bug, not the design.

The indicator sits right after the clock: grey while it is learning, with the
learning progress and how sure it is that its user is the one typing (`33% · 91%`),
green with that confidence once the enrolment criteria are met, red with the
probability when someone else is likely at the keyboard. Its menu has a
**Monitoring** switch (it stops the service for the session; it starts again at
the next login) and opens the console, which
shows the current session, a timeline of learning and recognition over the
last 30 days (it survives restarts), the learning curves, and the guest sessions: hand the
computer to someone who agrees to it for about 15 minutes, and their activity
serves to measure detection. From two sessions on, which should be of two different
people, it also serves as the reference the user is compared with. Everything is kept 30
days in `~/.local/share/fidusachates/`, then deleted, except the last fitted
model (`model.json`, parameters only): after a month away it stands in until
the fresh data is as good again.

Two options, off by default, are set up in the console, tab **Protection**. It
generates one passphrase and one recovery key, and starts only once both have been
typed back:

- the **audit journal**, a sealed record of doubts and alarms. The computer
  writes entries it cannot read back, and changing or removing one shows. The
  console draws it as a timeline and makes an extract for Timesketch, which says
  nothing of what the user was doing ([design](docs/design/2026-12-28-audit-timeline.md));
- the **fine mode**, which also records which ninth of the screen is clicked and
  a keyed fingerprint of the application. It has no say in the detection until
  guests show that it helps, which nothing shows yet
  ([design](docs/design/2026-12-28-fine-mode.md)).

Day-to-day use, tab by tab, is in the [user guide](docs/13-USER-GUIDE.md).

For action sensitivity (work package 9), add the line the install script prints
to `~/.bashrc`: each command run in an interactive bash is reduced to a class
(read, network, elevation, destructive...) inside the shell, and only the class
reaches the daemon (ADR-0014). Commands run by tools in non-interactive shells
are not seen.

Measurements so far are in [research/results](research/results): the
synthetic validations, the usage-aware comparison, the public corpora
(`python3 -m fidus_lab.public_eval`, data kept out of the repository), and what
the kloak anonymiser does to them (`python3 -m fidus_lab.kloak_eval`), whether
re-timing buffers hide a typist and a remote hop can be seen
(`fidus_lab.input_paths_eval`), what a stolen or observed rhythm is worth
to a forger (`fidus_lab.mimicry_eval`), how many other people a detector needs and
how long a mouse model lasts (`fidus_lab.long_run_eval`), and where the false
alarms of the pilot come from (`fidus_lab.calibration_eval`), written up in
[research/articles](research/articles). See
[shell-extension/README.md](shell-extension/README.md) and
[research/TRACE-FORMAT.md](research/TRACE-FORMAT.md).

## Documentation

| Document | Content |
|---|---|
| [00 - Analysis](docs/00-ANALYSIS.md) | Problem restated, tensions, sourced state of the art, threat model |
| [01 - Requirements](docs/01-REQUIREMENTS.md) | Numbered, verifiable requirements (FR, NFR, INS, PR, SR), acceptance criteria |
| [02 - Architecture](docs/02-ARCHITECTURE.md) | Components, flows, storage, portability |
| [03 - Decision engine](docs/03-DECISION-ENGINE.md) | LLR fusion, CUSUM, levels, calibration, counting users |
| [04 - Signal catalogue](docs/04-SIGNAL-CATALOGUE.md) | About 120 candidate signals in 8 families, of which about fifteen are meant to survive measurement |
| [05 - Privacy](docs/05-PRIVACY.md) | Processing register, legal qualification, ethics, risk of misuse |
| [06 - Roadmap](docs/06-ROADMAP.md) | Work packages and acceptance criteria |
| [07 - Design review](docs/07-DESIGN-REVIEW.md) | Critical re-reading of the design: errors found, decisions reopened, gaps |
| [08 - Code review](docs/08-CODE-REVIEW.md) | Critical re-reading of the code: confirmed bugs, weaknesses, and the fix and test for each |
| [09 - Study: input paths](docs/09-STUDY-INPUT-PATH.md) | How the path input takes (local, re-timed, remote, automated) shows in the timing |
| [10 - Security review](docs/10-SECURITY-REVIEW.md) | Data-protection and security review: secrets, data at rest, attack surface, the position on EDR and antivirus |
| [11 - Porting (Windows, macOS)](docs/11-PORTING-WINDOWS-MACOS.md) | WP10 design: capture per platform, permissions, privacy and footprint parity, signing |
| [12 - Study: existing work](docs/12-STUDY-EXISTING-WORK.md) | What exists elsewhere, what was kept from it and what was refused |
| [13 - User guide](docs/13-USER-GUIDE.md) | Installing and using the live detector, tab by tab |
| [Design notes](docs/design/) | Openings and reading habits, lifting a doubt, audit timeline, fine mode |
| [Research and study](research/README.md) | What the project measured and found, with the articles and how to reproduce them |
| [Trace format](research/TRACE-FORMAT.md) | Binary format of the reduced research trace |
| [ADR](docs/adr/) | Architecture decisions and the alternatives ruled out |

Among the decisions, [ADR-0011](docs/adr/0011-attribution-not-malice.md) separates *attribution* (human or automated, sanctioned or not) from the judgment of *malice*.

## Code

| Path | What |
|---|---|
| [crates/fidus-core](crates/fidus-core) | Event model, privacy reduction and trace format (Rust, no dependency): the privacy boundary |
| [crates/fidus-agent](crates/fidus-agent) | The recorder: evdev capture, self-confinement, hot-plug (Rust, libc only) |
| [lab/fidus_lab](lab/fidus_lab) | Decision engine, attribution, enrolment, profiles, live daemon and console (Python, no network) |
| [shell-extension](shell-extension) | GNOME Shell extension: the top-bar indicator, its Monitoring switch, and content-free context |
| [contrib](contrib) | systemd user unit and the bash action-class hook |
| [research](research) | Trace format, evaluation protocol, results |

## Design principles

**Content-free.** No typed content, window title, URL, file name or clipboard is captured. A blocking test in continuous integration types canary words and checks that none ends up in the database.

**Identity-free.** No civil identifier, account or serial number. Profiles are opaque labels such as `profile-a1b2`.

**Local-first, structurally.** At start-up the agent installs a seccomp filter that denies network sockets, checks that opening one fails, and refuses to run otherwise. It has no network access to give, even if compromised, and does not rely on its unit file for that. No telemetry, no CDN, no remote font.

**Sealed at rest.** The behavioural templates and traces kept on disk are sealed (AES-256-GCM, key in the session keyring), and the daemon refuses to write them in clear silently: it wants a keyring, a passphrase, or an explicit opt-in. See [docs/10-SECURITY-REVIEW.md](docs/10-SECURITY-REVIEW.md).

**Explainable by construction.** The engine adds log-likelihood ratios expressed in decibans. The contribution of each signal to the decision is therefore **exact**, not estimated. The displayed explanation is the formula itself, read term by term.

**Observes, does not act.** The tool locks nothing, blocks nothing, logs nobody out. It flags. A long-term vision, work package 12, sketches a response (a challenge by hardware-key touch or OTP, a session lock on failure); it is gated on real false-alarm numbers and is out of scope until then.

## How it works, in short

The path of one event, from the keyboard to a decision. Everything happens on
the machine; nothing crosses the network, and the key code is dropped before
anything is kept.

```mermaid
flowchart TD
  K["Keyboard and pointer<br/>/dev/input"] --> R["fidus-agent (Rust)<br/>capture, no root, no network"]
  R --> P{"Privacy reduction<br/>in memory"}
  P -->|"key codes, typed content,<br/>lock-screen and sudo input"| X["dropped<br/>never stored"]
  P -->|"timings, key classes,<br/>pointer deltas"| B["Hot buffer<br/>10 s ring, not persisted"]
  B --> S["Signals<br/>rhythm, digraph classes, pointer,<br/>cadence, input-path timing"]
  S --> E["Experts<br/>one calibrated score each"]
  E --> F["LLR fusion<br/>evidence in decibans"]
  F --> C["CUSUM<br/>change detection"]
  C --> D1["Identity<br/>same person? alarm on takeover"]
  C --> D2["Attribution<br/>human or automation? a label"]
  D1 --> U["Console and top-bar indicator<br/>127.0.0.1, every decision explained"]
  D2 --> U
  D1 -.-> G[("Aggregates and templates<br/>sealed at rest, 0600")]
```

That is the target. The research build that runs today also keeps the **reduced
trace** for 30 days (timings, key classes, pointer movements, never a key code),
since a new signal can only be judged by replaying it. Closed days and templates
are sealed with a key held in the session keyring; today's files stay plain
until the day ends. The full list is in [docs/05-PRIVACY.md](docs/05-PRIVACY.md)
section 3.

```
Each signal contributes evidence for the impostor hypothesis, in decibans:

   e = 10 · log10 [ P(observation | impostor) / P(observation | genuine) ]

Evidence adds up, with weights learned by logistic regression.

A CUSUM detector accumulates it:   S = max(0, S + E)

and raises an alarm when S crosses a threshold set from the false alarm
budget. It answers "has the user changed at some unknown moment?" with the
shortest possible delay, and genuine use never piles up as credit.
```

Two things are tracked separately, never blended:

| Channel | Question | Enrolment | Output |
|---|---|---|---|
| **Identity** | Same person? | Required | An alarm on takeover |
| **Attribution** | A human, or automation the user did or did not sanction? | **None** | A label, not an alarm |

The Attribution channel matters because **automated is not the same as hostile**. A developer's AI coding assistant, or a user's MCP tools, produce automation that is wanted: the tool labels it `automation_sanctioned` and stays quiet. Unknown automation is tagged too, and only becomes an alert when it coincides with identity divergence or a sensitive action (privilege elevation, credential rotation, mass deletion). The tool under-reacts rather than cry wolf on the people most likely to run it. See [ADR-0011](docs/adr/0011-attribution-not-malice.md).

## Calibration

To the question "how long does it take for the tool to recognise its user?", the project does not answer with an arbitrary duration. The end of enrolment is triggered by four measured convergence criteria (volume, template stability, false alarm rate on held-out sessions, contextual coverage), and the system produces the convergence curve, which gives the real value for this machine and this user. Details in [docs/03-DECISION-ENGINE.md](docs/03-DECISION-ENGINE.md) section 5.

## Counting users

Clustering is done without knowing the number of people in advance, and it **revises itself**: two profiles judged indistinguishable are merged, with the statistical justification kept and displayed.

```
D+3   3 profiles
D+9   merge c3d4 ← e5f6
      Hellinger distance 0.08 < threshold 0.15
      likelihood ratio 1 component / 2 components = 4.2
      temporal interleaving 0.71 (the two regimes alternate in 14 sessions)
      conclusion: same person, two modes (internal keyboard / external keyboard)
D+9   2 profiles (credible interval 2 to 3)
```

The distinction between **mode** (one individual has several regimes) and **identity** is central: without it, the system systematically counts too many users.

## Footprint, installation and permissions

The tool is made to be installed once and forgotten. Its cost is measured **at rest**, the state in which it spends almost all of its time.

**Execution.** The agent is event-driven: it stays blocked on `epoll` waiting on the input descriptors. With no typing and no movement it does not run at all, and does not wake the processor. No polling loop, anywhere. The console does not exist until it is opened: it is started by socket activation.

These are **budgets, not measurements**. They become measurements as work packages close, and the numbers will be published either way.

| Budget | At rest | Active |
|---|---|---|
| CPU | 0 %, no wake-up | under 1 % on average |
| Resident memory | under 40 MB | under 40 MB |
| Storage | | under 2 MB per day of heavy use |
| Binary | under 8 MB, installed footprint under 15 MB | |

**Permissions requested, in full.** Two installation modes, because the cheapest permission is not the safest one:

| Mode | Privileged step, once | Who can read `/dev/input` afterwards |
|---|---|---|
| **Simple** | You join the `input` group (`sudo gpasswd -d $USER input` reverts it) | **Every process running as you** |
| **Hardened** | A minimal capture helper is installed as a system service under a dedicated account | The helper only |

Simple mode is the lightest, and it removes a system-wide protection against keyloggers for your whole session. It is acceptable on a personal research machine; anywhere else, use hardened mode. Nothing else is requested in either mode: **no root at run time**, no setuid, no capability, no kernel module, no network access, no accessibility permission, no browser extension. See [ADR-0009](docs/adr/0009-capture-helper-install-modes.md).

**Installation.** One command, prebuilt binary, no toolchain required, under 60 seconds to the first processed event. Complete uninstallation in one command, data purge included.

The GNOME Shell extension is **optional to install, not optional for coverage**: without it the agent works, but loses application context, the overlay, and all detection of remote-desktop sessions and portal-driven agents, whose input never reaches `evdev` under Wayland. Installation never fails for lack of the extension, and the console lists the blind spots.

**Prerequisites (from work package 1)**

- Linux, Wayland or X11 session (reference platform: Fedora, GNOME, Wayland)
- Membership of the `input` group
- Optional: GNOME Shell, for application context and the overlay
- To build: stable Rust, or Docker (`make docker-test` needs nothing else); for `fidus-lab`, Python 3.12 or later; for the live daemon, also `cryptography` and PyGObject

## Out of scope

Explicitly excluded, and refused in review: content recording, telemetry, productivity or presence measurement, coercive action on the machine, face recognition, audio or video capture, geolocation, substitute IME keyboard, Android accessibility service, centralised console, fleet deployment.

These items are not "planned for later": they are outside the project.

## Licence

**PolyForm Noncommercial 1.0.0.** Reading, modifying, redistributing and using the project are permitted for **research, study and teaching**. **Commercial use is prohibited.** All commercial rights are reserved to the author, who keeps the option of relicensing later.

The texts, figures and results of [research](research) are under **CC BY-NC-SA 4.0**: they can be quoted, shared and adapted for research and teaching, with attribution, without commercial use, under the same licence ([details](research/LICENSE.md)).

The term "open source" in the sense of the Open Source Initiative does not apply, a field-of-use restriction being incompatible with criterion 6 of the OSI definition. The project therefore describes itself as **source-available** and as an **open research project**. See [ADR-0002](docs/adr/0002-noncommercial-licence.md).

## Sources and prior work

The project builds on a documented, sourced state of the art in [docs/00-ANALYSIS.md](docs/00-ANALYSIS.md) section 3: reference corpora (CMU, Balabit, SapiMouse, HMOG, Clarkson II), work on HID injection detection, literature on biometric fusion and sequential decision, overview of open and commercial UEBA tools, and standards ISO/IEC 19795, 24745, 30107 as well as NIST SP 800-63B.
