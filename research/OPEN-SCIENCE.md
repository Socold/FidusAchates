# Open science and data management plan

How this project produces, shares and preserves its data, code and results. It
follows the structure of an Open Science and Data Management Plan as taught in
NASA's [Open Science 101](https://science.nasa.gov/open-science/training/)
(curriculum version 1.0.0, [doi:10.5281/zenodo.10161527](https://doi.org/10.5281/zenodo.10161527)).
The project is independent and has no link with NASA.

## 1. Status

| Practice | Status | Where |
|---|---|---|
| Code under version control, public | Done | [Repository](https://github.com/Socold/FidusAchates) |
| Tests and continuous integration | Done | [Workflow](../.github/workflows/ci.yml) |
| Results in open, machine-readable formats (JSON, SVG, Markdown) | Done | [results](results), [figures](figures) |
| Metadata and data dictionary | Done | [DATA-DICTIONARY.md](DATA-DICTIONARY.md) |
| Exact commands, seeds and corpus checksums | Done | README of each results folder |
| Negative results and limits published | Done | Every article, [report](report/README.md) |
| Uncertainty reported | Partial | Intervals are missing where results per person were not kept |
| Citation file | Done | [CITATION.cff](../CITATION.cff) |
| Contribution guide and code of conduct | Done | [CONTRIBUTING.md](../CONTRIBUTING.md), [CODE_OF_CONDUCT.md](../CODE_OF_CONDUCT.md) |
| Licence stated | Done, not an open licence | PolyForm Noncommercial, see section 4 |
| Persistent identifier (DOI) and long-term archive | **Not done** | A repository address is not persistent; an archive with a DOI is planned |
| Author identifier (ORCID) | **Not done** | |
| Peer review | **Not done** | Every publication says so |
| Preregistration | **Not done** | Planned for the confirmation study |

## 2. Data

| Data | Shared | Reason and access |
|---|---|---|
| CMU keystroke benchmark | Not redistributed | Available from [its authors](https://www.cs.cmu.edu/~keystroke/); checksum in the results folder |
| Balabit mouse challenge | Not redistributed | Available from [its repository](https://github.com/balabit/Mouse-Dynamics-Challenge); checksum in the results folder |
| Pilot traces, participant and guest | **Never** | Biometric personal data. Kept on one machine, sealed, for 30 days |
| Aggregates of the pilot | Yes | Means, counts and rates that cannot be split back into events |
| Results on public corpora | Yes | `metrics.json`, per person where they were kept |

The rule is "as open as possible, as closed as necessary". Processing of personal
data is described in [docs/05-PRIVACY.md](../docs/05-PRIVACY.md). A guest's
participation requires explicit consent, recorded before collection, and can be
withdrawn, which deletes the session.

### FAIR principles

- **Findable**: one dated folder per study, an index, a citation file. Missing: a DOI.
- **Accessible**: plain files over HTTPS, without an account.
- **Interoperable**: JSON, SVG and Markdown, documented vocabulary (ISO/IEC 19795).
- **Reusable**: licence, seeds, commands, limits and data dictionary.

## 3. Code

- Analysis code: [`lab/`](../lab), Python standard library only, version 3.12 or later.
- Recorder and engine: [`crates/`](../crates), Rust, with a lock file.
- Figures and web site are rebuilt from committed files by two scripts, and the test
  suite fails when a figure no longer matches its data.

## 4. Licence and reuse

Code, texts, figures and derived data are under the
[PolyForm Noncommercial License 1.0.0](../LICENSE): study, reproduction and
non-commercial reuse are permitted, commercial use is not. It is a source-available
licence, not an open-source one. Elements from other projects are listed in
[THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md).

## 5. Publications

- Each publication opens with a one-page summary, followed by the full detail.
- Each states its status, date, data, method, limits and references.
- **Corrections** are made in the open: the history of each file is public, and a
  correction that changes a result is stated in the text.
- Reports of errors are welcome as [issues](https://github.com/Socold/FidusAchates/issues).

## 6. Roles

Roles follow the [CRediT taxonomy](https://credit.niso.org/).

| Contributor | Roles |
|---|---|
| Socold | Conceptualization, methodology, software, investigation, data curation, visualization, writing |

Anyone whose contribution is accepted is added here, whatever its nature: code,
review, replication or documentation. Guests who take part in recordings are not
named.
