# The audit timeline

> 2026-12-28. Implemented in `fidus_lab.audit`, off until I start it. Follows sections 4 and 5 of the [study](../12-STUDY-EXISTING-WORK.md).

**Purpose.** Let someone check afterwards what the detector decided and how sure it was, for instance after an incident, without learning what the person was doing.

## Use

| Who | Command |
|---|---|
| Me, at home | `python -m fidus_lab.audit init`, then restart the detector. Makes my audit key, behind a passphrase |
| An auditor, on their own machine | `... audit keygen KEY.pem`, then hands over `KEY.pub` only |
| A company computer | `... audit init --company KEY.pub` |
| Opening it | `... audit extract --key KEY.pem --reason "..." --out DIR [--since D --until D]` |

The extract holds `timeline.jsonl`, which Timesketch imports as is, and `manifest.json`: period, reason, checksum, and whether the journal is intact.

## Two keys

| Key | Opens | Where it is |
|---|---|---|
| Keyring key | Model, traces | This computer |
| Audit key | The journal only | With whoever audits, behind a passphrase |

The computer has the public half only: it writes entries it cannot read back. The auditor cannot open the model or the traces.

## What tampering shows

Each entry carries a MAC, and its key is replaced by its own hash right after use. The first key is sealed to the auditor, who recomputes the others.

| Someone who takes over my session... | Seen by the auditor? |
|---|---|
| changes, removes, reorders or copies an earlier entry | Yes |
| deletes the most recent entries and lets the detector go on | Yes, numbers are missing |
| deletes the most recent entries and stops the detector | Only as a journal that ends early: days without a mark, and the date of the last entry in the manifest |
| writes false entries from then on | **No** |
| deletes everything and starts a new journal | By its id, if the one printed at the start was kept elsewhere |

An unplanned stop of the computer is not taken for tampering, nor is retention. A lost first week is reported with its possible innocent explanation, since the two look alike when nothing was written.

**Opening the journal is itself written in it**, with the reason. This holds only when it is opened on the computer it comes from: a copy opened elsewhere leaves no trace here.

## At work

- No start, no stop, no hourly confidence. The mark that the detector ran carries the day and no time. An extract must state its period.
- A doubt or an alarm keeps its time. That does say someone was there at that minute; without it the timeline would be useless.
- It is about one person: **pseudonymous, not anonymous**, and the extract says so. So does the reminder that an alarm is a statistic, not proof of who was there.
- Whether an employer may use this at all has to be established by them (impact assessment, information of the staff). This is a technical choice, not legal advice.

## Not done

- A command to send or centralise journals. The project refuses a central console; an extract is made by hand, one computer at a time.
- A trusted timestamp from outside. The time is the computer's own, which its administrator can change.
- Tying the key to the TPM.
