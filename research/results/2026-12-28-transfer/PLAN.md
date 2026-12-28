# Analysis plan: content and hardware transfer

Written before any score was computed. Only the file formats, the number of people and the number of keystrokes had been looked at. Deviations are listed in the README.

Four descriptions of the same typing, from the most to the least revealing:

| Level | What is kept for each keystroke |
|---|---|
| keys | the key, the pair of keys, the times |
| classes | the kind of key and the relation between two keys (project recorder), the times |
| sides | left hand, right hand or space, the times |
| times | the times only |

A person is described by the quartiles of the log hold and log latency for each symbol. Distance: mean absolute difference, scaled by the spread between people of a development group that is never tested.

1. **Content.** Aalto, physical QWERTY keyboards, 15 sentences. Enrolment on the first 10, test on the last 5. EER and rank-1 identification for each level.
2. **Keyboard.** Same people. Impostors with the same type of keyboard, then with the other type (laptop, full size). Then a cohort of reference people from the same type or the other, with impostors always of the same type.
3. **Same laptop.** neuroQWERTY, first visit against second visit (31 people), one model of laptop for everybody.
4. **Pointer.** SapiMouse (3 minute session against 1 minute session) and Balabit (training against genuine test sessions). Impostors and cohort from the same corpus or from the other.

Intervals: 95 % bootstrap over people, 2,000 draws, fixed seed.

Expected: transfer hurts. If it does not, that is reported too.
