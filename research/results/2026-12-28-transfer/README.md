# Content and hardware transfer (2026-12-28)

Command, from `lab/` (about two minutes):

    python -m fidus_lab.transfer_eval --aalto Keystrokes.zip --neuroqwerty DIR --sapimouse DIR --balabit DIR --out metrics.json

The corpora are not redistributed: [Aalto 136M Keystrokes](https://userinterfaces.aalto.fi/136Mkeystrokes/) (non-commercial research, with attribution), [neuroQWERTY MIT-CSXPD](https://physionet.org/content/nqmitcsxpd/1.0.0/) (ODC-By 1.0), [SapiMouse](https://www.ms.sapientia.ro/~manyi/sapimouse/sapimouse.html), [Balabit](https://github.com/balabit/Mouse-Dynamics-Challenge). Fixed seed: 20261228. The analysis plan is in [PLAN.md](PLAN.md).

## Deviations from the plan

- `sides_and_keys` was added after the first run. The keys alone did worse than the hand, because a few sentences give too few examples of each pair of keys. The combined score is the fair test of what the content adds.
- This study mixes corpora, which the protocol forbids for measuring a detector. The size of the distortion is the subject.
- The expected effect of the type of keyboard was not observed. It is reported as such.

## Limits

One session per person in Aalto, and copied sentences. The two mouse corpora differ by hardware, software and task at once. SapiMouse gives no licence on its page: only totals are published here. Impostors are other participants, not takeovers.
