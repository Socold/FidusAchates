# How this research is done

FidusAchates is an independent research project. This page explains where the results come from, how they are checked, and what can be done with them.

## Data

Error rates are measured on public corpora. The first studies use CMU for typing (51 people) and Balabit for the pointer (10 people). Since December 2026, Aalto, neuroQWERTY and Tappy are added for typing, and SapiMouse and a corpus of online tests (1,755 people) for the pointer. Anyone can download them and run the same calculation. They are not copied here.

A pilot with a single participant is used to measure daily use, such as the number of false alarms. It describes one case and does not apply to other people. Each article states which data it uses.

## Measurement

Each study starts from a question. The [evaluation protocol](EVALUATION-PROTOCOL.md) sets the rules: training data are kept apart from test data, no setting is chosen on the test data of a public corpus, and simulated impostors are reported separately from real people. When a study departs from the protocol, its limits section says so.

Results that do not work are published with the others.

## Verification

The code and the results are in the [public repository](https://github.com/Socold/FidusAchates). Each [results folder](results) gives the command, the random seeds and the limits of the study. The figures are drawn from these files, and an automatic test checks that they match. The [data dictionary](DATA-DICTIONARY.md) explains the fields.

The articles have not been peer reviewed, and the studies were not preregistered. For the two studies on transfer and on what a computer reveals, the analysis plan was committed to the repository before the first result.

## Personal data

Typing and pointer movements are biometric data. The pilot recordings stay on one machine, encrypted, and are never published. Only totals and averages are. A guest takes part only with explicit consent, given before the recording, and can have the session deleted. Details are in the [privacy document](../docs/05-PRIVACY.md).

## Use of AI

AI is used for the English translation and for proofreading the articles. Since 2026, AI has also assisted with writing and reviewing the code.

## Dates and corrections

Each article carries the month of its study. The exact day is in the [source files](https://github.com/Socold/FidusAchates/tree/main/research/articles). When the text was written or revised later, the article says so. To report an error, open an [issue](https://github.com/Socold/FidusAchates/issues). A correction that changes a result is stated in the article.

## Licence

Texts, figures and published results are under the [Creative Commons BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/) licence. They can be quoted, shared, translated and adapted for research and teaching, on three conditions: name the author and link to the source, make no commercial use, and share adapted versions under the same licence.

The code is under the [PolyForm Noncommercial 1.0.0](../LICENSE) licence. It can be studied, run and modified for research, but not used commercially.

For any other use, ask through the [repository](https://github.com/Socold/FidusAchates/issues).
