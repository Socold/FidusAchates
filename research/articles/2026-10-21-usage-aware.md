# One person, several rhythms: judging typing within its usage

*Working paper, not peer reviewed. Study of 21 October 2026, written up on 28 December 2026. Numbers and code: [research/results/2026-10-21-usage-aware](../results/2026-10-21-usage-aware/README.md).*

## One-page summary

| 0 to 100 % | 3 to 100 % | 0 % |
|---|---|---|
| caught: an impostor with the owner's playing rhythm, while writing | caught: an impostor mixing both rhythms | false alarms, before and after |

### Question

A person does not type the same way when writing and when playing. Does it help to
judge each window against the habits of the same usage only?

### Method

Synthetic typists. The owner has a writing rhythm and a playing rhythm. A single
model with two modes is compared with one model per category of application, over 30
sessions of 15 windows per case, with the same enrolment and seeds.

### Results

- With one model for everything, an impostor who writes with the owner's playing
  rhythm is never caught (0 of 30, 95 % CI 0 to 11 %).
- With one model per usage, that impostor is caught in the first window, in every
  session (30 of 30, 89 to 100 %).
- An impostor mixing the two rhythms goes from 3 to 100 %.
- The owner raises no alarm in either case, including when chatting in a game.

![Share of synthetic impostor sessions caught, with one model for all usages and one per usage](../figures/usage-aware.svg)

*Figure 1. A model that knows every rhythm of its owner lends them to an impostor.*

### What it means

Knowing the category of the application, and nothing else about it, removes a blind
spot. The recorder therefore keeps one of eight categories, never a name or a title.

### Limits

Synthetic, with two usages well separated by construction. The gain on real data
depends on how different a person's usages are, which has not been measured.

## 1. Problem

A person has several typing regimes. A model that holds them all as interchangeable
modes scores each window against the closest one. An impostor then only needs to
resemble one of them, at any moment, including in the wrong context.

## 2. Setup

The owner is enrolled with 40 windows of writing in an office application, 40 in a
game, and 20 typed in the chat of the game with the writing rhythm. The single model
recovers two modes. The usage-aware engine fits one mode for the office and two for
the game. No other person is enrolled.

## 3. Results

| Case | One model | One per usage |
|---|---|---|
| Owner writing | 0 % | 0 % |
| Owner playing | 0 % | 0 % |
| Owner chatting in a game | 0 % | 0 % |
| Impostor writing with the owner's playing rhythm | **0 %** | **100 %** |
| Impostor with a rhythm between the two, writing | 100 % | 100 % |
| Impostor with long holds and short gaps, writing | **3 %** | **100 %** |

The last case is less obvious. The measured latency is a hold plus a gap, so long
holds with short gaps land close to the playing rhythm on that signal. Against the
writing template alone, they are far.

Modes inside a usage remain necessary. A first version with a single template per
usage raised alarms on the owner typing in the chat of the game.

## 4. Implications

A usage gets its own templates after 30 windows and 1,500 keystrokes, 3,000 pointer
movements for the pointer. Until then, its windows are judged by the general model.
The method depends on the category being right: a browser covers very different
activities, and an unknown game falls into "other".

## 5. Limits

The two usages are far apart by construction, and sessions of one case share the same
enrolment. The intervals therefore reflect the sampling of sessions only.
