# ADR-0016 - A fine mode, opt-in, sealed to a key the computer does not hold

- **Status**: accepted
- **Date**: 2026-12

## Context

The strict mode records categories and movements, never where on the screen or in which application. The [study](../12-STUDY-EXISTING-WORK.md) (section 6, item 8) names two finer observations that could tell people apart better: a coarse pointer zone and an encrypted application fingerprint. Both say more about what I do, so they need a stronger protection than the rest, and a reason to exist that is measured and not assumed.

## Decision

1. **One codebase, two modes.** The fine mode is off until its owner turns it on, in the console or with `python -m fidus_lab.fine init`. Without it nothing below runs or is stored.
2. **Two observations, no more**: which ninth of its monitor a click lands in, and a keyed fingerprint of the application in focus, computed inside the shell extension. No position, title, name, site or path.
3. **Sealed to a public key.** The daemon writes at any time and cannot read back. The private key opens with a passphrase, or with a recovery key shown once. The keyring key that protects the strict data does not open it. At home the same key opens the audit journal: one passphrase to keep is one that gets kept. At work the journal goes to the auditor's key, and this one stays with the employee: neither the auditor nor the employer gets it.
4. **What it teaches stays in memory**, and goes when it is locked or the daemon stops.
5. **No say without proof.** Its evidence reaches the engine only when, on at least five days of the owner and two guests who agreed to it, it catches at least 10 % more of the guests' stretches and raises no more alarms on the owner. Otherwise it is shown and not counted.

## Consequences

- After each start of the daemon, the fine mode records but does not help until it is unlocked. That is the price of a key the computer does not keep.
- The extension answers one more D-Bus method, `GetFine`, in a file of its own (`fine.js`) to stay readable in one sitting.
- While the mode is on, any program of the session can ask for the zone and the fingerprint, and read the fingerprint key in the user's runtime directory. It could already ask for the category. With that key, the fingerprint of a well-known application can be found by trying names.
- Someone who controls the session while it is unlocked can read the daemon's memory. Sealing protects a stolen disk, a backup and a locked mode, not a compromised live session.
- Losing both the passphrase and the recovery key loses these data. The strict mode is not affected.
- If the proof never comes, the right decision is to remove the mode.
