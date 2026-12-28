# Analysis plan: how many other people, and for how long

Written before any score was computed. Only the format, the number of people, of events and of days had been looked at.

Corpus: mouse events of online tests, 2015 to 2018, 1,755 people (Popkov, Mendeley Data, doi:10.17632/3rfsbcmgfw.1). Each event is a finished movement (length, mean speed, angle) or a click (duration), with its time. People kept: at least 3,000 events, 200 clicks and 5 days, that is 968.

The arithmetic is the engine's own: fitted laws, bounded evidence, pooling, CUSUM. Four signals: click duration, movement speed, movement length, delay between events. Windows of 60 s at most, cut after 30 s without an event, at least 4 observations. The 2 s cut of the engine cannot be used: only the end of each movement is dated.

People are drawn once into groups that never overlap: 150 for reference, 200 for impostors, 200 for tuning, the others for the test. An owner's model is learned on the first 2,000 events, and everything later is test.

1. **Reference size.** No reference (widened self-model, as today without guests), then 1, 2, 3, 5, 10, 20, 50 and 150 people. Ten draws of people for each size. EER per window and over 10 windows, false alarms per 8 active hours, takeovers caught within 30 windows.
2. **Settings.** Alarm threshold (25, 35, 50, 70, 100 dB), bound on what a signal may accuse (5, 10, 20 dB), pooled observations (5, 10, 20). Chosen on the tuning group, then measured once on the test group.
3. **Ageing.** EER over 10 windows by delay since learning: under 1 week, 1 to 4 weeks, 1 to 3 months, 3 to 6 months, 6 to 12 months, over 12 months. The same with a model learned again on the 2,000 events that precede.
4. **Signals.** EER of each signal alone.
5. **Recognition.** The right person named first among the test group, from the mouse alone, soon and long after.

## Decisions fixed in advance

- `MIN_GUESTS` becomes the smallest size for which the EER over 10 windows is better than without a reference, with a 95 % interval of the paired difference that excludes zero, and for which at least 9 draws out of 10 are better.
- A setting of the engine changes only if the choice made on the tuning group catches more takeovers on the test group, with an interval that excludes zero, and stays under 1 false alarm per 8 hours there. The engine also has typing and the wheel, which this corpus does not: a better setting here is a proposal to check on the pilot, not a change of default.
- If the EER rises by more than 0.03 with age, the maximum age of a model is written in the documentation.

A takeover is simulated: windows of another person after the owner's. Each person probably used their own computer, so part of what is recognised is the hardware.
