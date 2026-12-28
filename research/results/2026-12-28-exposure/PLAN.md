# Analysis plan: what input timing reveals about a person

Written before any score was computed. Only the file formats, the number of people, their ages and the number of keystrokes had been looked at. Deviations are listed in the README.

No analysis uses which key was pressed: only left hand, right hand or space, and times.

1. **How many people, and who.** neuroQWERTY, one model of laptop. Streams of 1 to 5 people cut in blocks of 150 keystrokes, grouped without labels. The threshold is set on half of the people, the result is given on the other half. Exact count, count within one, adjusted Rand index.
2. **Traits.** Aalto: gender, age, typing course, number of fingers, type of keyboard, English as native language. Linear model trained on some people, tested on others.
3. **Schedule.** Tappy: the hours of use alone, first half of the days against second half.
4. **Parkinson's disease.** Train on neuroQWERTY and test on Tappy, the reverse, and inside each corpus. Predictive value at a prevalence of 1 %.
5. **Affected side.** Tappy, people with the disease who report a left or right side.
6. **Follow-up of one person.** Tappy: ordinary change of a person from one week to another, against the gap between the group with the disease and the group without.

Intervals: 95 % bootstrap over people, 2,000 draws, fixed seed.

Not measured, because no open data was found that allows it: fatigue, stress, mood, hand used, content of messages. These come from the literature and are marked as such.
