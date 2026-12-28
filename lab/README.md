# fidus-lab

The decision engine of FidusAchates, in Python. It began as the offline half of
the project (ADR-0010); since ADR-0013 it also runs live, as the daemon behind
the indicator and the console. It never touches `/dev/input`: the recorder
streams reduced events to it.

Python 3.12 or later. The analysis uses the standard library only. The live
daemon also uses `cryptography` (sealing) and PyGObject (keyring, notifications,
D-Bus), both packaged by the distribution.

    cd lab && python3 -m pytest

| Modules | What |
|---|---|
| `trace`, `segment`, `synth` | Reading reduced traces, cutting them into windows, synthetic data |
| `experts/`, `signals`, `stats`, `evidence`, `engine` | From a window to evidence in decibans, then to a decision |
| `context`, `opening`, `opening_learning`, `reading`, `programmed` | Habits: applications, what follows an unlock, reading (measured, not live), programmed mouse buttons (shown, not counted) |
| `attribution`, `input_paths`, `policy`, `registry`, `sensitivity` | Human or automation, and what it was doing, as classes |
| `enrolment`, `learning`, `drift`, `modes`, `profiles`, `poisoning` | Knowing when the model is ready, and staying so |
| `daemon`, `live`, `console`, `overlay`, `history`, `doubt` | The live detector and its interfaces |
| `vault`, `storage`, `saved_model`, `privacy` | What is kept, sealed with the keyring key, and what is dropped before that |
| `owner_key`, `sealbox`, `fine`, `audit` | The owner's key, the fine mode and the audit journal |
| `*_eval`, `bench`, `metrics`, `corpus` | Measurements, each behind a folder of `research/results` |

The reader is tested against the same fixtures as the Rust writer, so the two
languages cannot drift on the trace format.

How to use the live detector: [docs/13-USER-GUIDE.md](../docs/13-USER-GUIDE.md).
