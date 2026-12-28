# 13 - User guide: the live detector on one computer

> For a personal test installation on Linux with GNOME, which is what runs today. Company use is designed for, not tested.

## 1. Install

```bash
scripts/install-user.sh
```

Then log out and back in, once, so that GNOME loads the extension. The same is needed after an update that touches the extension.

Open the console from the indicator, right of the clock: **Open console**. The link works once; the indicator always has a new one.

## 2. The console

| Tab | What it is for |
|---|---|
| Now | Who the detector thinks is typing, window by window, and why |
| Timeline | The last 30 days: hours of use, alarms, how the model evolves, and the audit journal |
| Questions | Each alarm asks "is it you?". The answers measure how often it is wrong. A wrong answer can be corrected here |
| Learning | How much activity it needs to know me, and how fast it would catch someone else. It also says how often the programmed mouse buttons are used, which has no say in the detection |
| Guests | Lend the computer to someone who agrees: the only real measure of detection |
| Protection | My key, the audit journal and the fine mode |

## 3. Set up the protection

Two options, both off by default, share one key:

- the **audit journal**, a sealed record of doubts and alarms;
- the **fine mode**, which also learns where on the screen I click and which application I use.

In **Protection**:

1. Choose one or both. The console generates a passphrase and a recovery key.
2. Save them: the passphrase in a password manager, the recovery key on paper, away from the computer. They are not kept and cannot be shown again.
3. Type the passphrase and the last 4 characters of the recovery key, from where they were saved. Only then does anything start.

Nothing has to be restarted. The option left out can be turned on later without a new passphrase.

**Why unlock?** The computer writes these data without being able to read them back. To learn from the fine mode, or to show the journal, it needs the passphrase, once after each start of the detector (so at each login). Locked, it goes on recording, and the ordinary detection works as usual.

If both secrets are lost, what was sealed is lost. The rest is not affected: turn the options off, which deletes their data, and set them up again.

## 4. Look for someone else in the timeline

**Day by day** draws one line per day. Green is use. A mark is an alarm, as long as the suspicion had been rising:

| Mark | Meaning |
|---|---|
| Red | I answered "not me" |
| Orange | An alarm nobody answered: the one to look at |
| Grey | It was me: a false alarm |

Alarms close to one another are asked about only once, so this map can miss some; pointing at an hour gives their number. Alarms from before 28 December 2026 show without a duration.

The **audit journal**, once unlocked, is more complete: doubts that went away, unusual openings, guest sessions, pauses. It also says whether an entry was changed or removed. An alarm is a statistic about behaviour, not proof of who was there.

## 5. Take an extract

Timeline, **Audit journal**, give a reason and if needed a period, **Download**. The zip holds `timeline.jsonl`, in the format Timesketch reads, and `manifest.json`, which says whether the journal is intact. The reason is written in the journal. The zip itself is not encrypted.

## 6. Record guests

Without other people to compare with, the detector knows that something is unusual, not that it is someone else. Guests are what improves it most.

1. In **Guests**, give a label, read them what is recorded, tick their agreement, then **Start guest session**.
2. Let them type **and** use the mouse for about 15 minutes, on this keyboard and this mouse.
3. **Stop**, before taking the computer back.

Record at least **two different people**, five if possible. The console counts sessions, not people: two sessions of the same person would switch the comparison on with a single person, which can make the detector worse. With a reference, more strangers are caught, but false alarms may rise too: look at the learning curve afterwards.

## 7. Stop, delete

| To | Do |
|---|---|
| Pause until the next login | **Monitoring** switch of the indicator |
| Delete the fine mode's data or the journal | Protection, **turn off and delete** |
| Delete a guest | Guests, delete |
| Stop for good | `systemctl --user disable --now fidusachates` |
| Delete everything | After stopping: delete `~/.local/share/fidusachates/` |

Everything else is deleted after 30 days, except the last fitted model and the pooled guest reference.

## 8. From a terminal

The console covers everyday use. These remain, for a passphrase of my own choosing or an auditor's key:

```bash
cd lab
python3 -m fidus_lab.fine init | status | passwd | forget
python3 -m fidus_lab.audit init | status
python3 -m fidus_lab.audit extract --reason "..." --out DIR
python3 -m fidus_lab.audit keygen KEY.pem          # an auditor, on their computer
python3 -m fidus_lab.audit init --company KEY.pub  # then on the company computer
```

After one of these changes something, restart the detector: `systemctl --user restart fidusachates`.

## 9. When something looks wrong

| Sign | Likely cause |
|---|---|
| "The shell extension does not answer" | The new version is not loaded: log out and in |
| The indicator is grey without text | The detector is not running: `systemctl --user status fidusachates` |
| "this setup was interrupted" | The detector restarted during the setup: begin again, with new secrets |
| Several false alarms in a day | It happens: 1.2 per 8 hours in the pilot, more on some days. Answer "It is me" to each question, and record guests |
| No confidence for a minute or two after a start | The first fit is being computed |
