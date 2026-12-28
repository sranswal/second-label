<p align="center">
  <img src="frontend/public/mark.svg" width="70" alt="">
</p>

<h1 align="center">Second Label</h1>

<p align="center">
  <strong>Which prescriptions would a single-ingredient search miss?</strong><br>
  Explore medication combinations and follow-up labs in synthetic clinical records.
</p>

<p align="center">
  <a href="https://second-label-production.up.railway.app/"><img alt="Explore as guest" src="https://img.shields.io/badge/Explore_as_guest-087564?style=for-the-badge"></a>
  <a href="https://youtu.be/wxoktXx6kDU"><img alt="Watch the 2 minute 30 second walkthrough" src="https://img.shields.io/badge/YouTube-2m_30s-103F38?style=for-the-badge&amp;logo=youtube&amp;logoColor=white"></a>
  <a href="https://github.com/sranswal/second-label/actions/workflows/build.yml"><img alt="Build status" src="https://github.com/sranswal/second-label/actions/workflows/build.yml/badge.svg?branch=main"></a>
</p>

<p align="center">
  <a href="#run-locally">Quick start</a> ·
  <a href="docs/Second-Label-Proposal.pdf">One-page proposal</a> ·
  <a href="docs/research.md">Research guide</a> ·
  <a href="docs/engineering.md">API &amp; tests</a> ·
  <a href="AI_LOG.md">AI usage log</a>
</p>

[![15-second preview of the medication search, metformin study and disclosure checks. Play the full walkthrough on YouTube.](docs/second-label-trailer.gif)](https://youtu.be/wxoktXx6kDU)

<p align="center">
  <a href="https://youtu.be/wxoktXx6kDU">Watch the full walkthrough</a> ·
  <a href="https://raw.githubusercontent.com/sranswal/second-label/main/docs/second-label-trailer.mp4">15-second trailer (MP4)</a>
</p>

## Try the live workspace

[Open Second Label](https://second-label-production.up.railway.app/) and choose **Explore as guest**. No account or API key is required. Sessions last up to two hours. The service may take a moment to wake.

| Start with a question | What the supplied records show |
|---|---|
| [Who would a search miss?](https://second-label-production.up.railway.app/#medications/acetaminophen) | **455 of 2,133** people prescribed acetaminophen received it only in combination products. |
| [Who qualifies for the study?](https://second-label-production.up.railway.app/#studio) | **66 distinct patients** had diabetes at any time, were at least 18 at their first metformin start and had HbA1c above 5.7% on a later day. |
| [Does the follow-up window matter?](https://second-label-production.up.railway.app/#timeline) | **171 → 37** people had paired LDL readings when the window around the first simvastatin prescription narrowed from 365 to 180 days on each side. |

These are prescription and measurement records. They cannot establish whether someone took a medicine or whether it caused a change.

### Ask your own question

> How many adults with diabetes had HbA1c above 5.7% after starting metformin?

[Ask Second Label](https://second-label-production.up.railway.app/#ask) → **Review filters** → **Run study**. Check the timing and the strict cutoff. Try the [advanced builder](https://second-label-production.up.railway.app/#builder) for nested logic, ranges and first-ever measurements.

<details>
<summary><strong>See the workspace in four screenshots</strong></summary>

| Research Studio | Ask Second Label |
|:---:|:---:|
| [![Study criteria and 66 matching patients](docs/screenshots/studio.png)](docs/screenshots/studio.png) | [![Natural-language question and editable filters](docs/screenshots/ask.png)](docs/screenshots/ask.png) |
| Change the criteria and follow the count. | Review how the parser interpreted a question. |

| Clinical timeline | Privacy Lab |
|:---:|:---:|
| [![Paired LDL results before and after the first simvastatin prescription](docs/screenshots/timeline.png)](docs/screenshots/timeline.png) | [![Eleven checks passed with the wrong-unit test expanded](docs/screenshots/privacy-lab.png)](docs/screenshots/privacy-lab.png) |
| Compare readings from the same people. | See why an incompatible lab unit was rejected. |
</details>

## How the count is computed

```mermaid
flowchart LR
  A["Four CSV files"] --> B["Validate and normalize"]
  B --> C["Private DuckDB"]
  B --> D["Audit log"]
  C --> E["Count distinct patients"]
  E --> F{"Safe to release?"}
  G["SQLite release history"] --> F
  F -->|Yes| H["Show count"]
  F -->|No| I["Withhold"]
  style H fill:#d5f4e5,stroke:#087564,color:#103f38
  style I fill:#fff1d9,stroke:#b0792c,color:#643e15
```

[Data quality](https://second-label-production.up.railway.app/#quality) shows how the pipeline processed **1,891,032 rows**, including 1,249 exact duplicates. The [research guide](docs/research.md#how-the-count-is-computed) explains the clinical codes, calendar-day rules and import totals.

## Privacy model

Counts below ten, including zero, are withheld. A second answer can also reveal a small difference between two large groups. The hosted API checks earlier releases across guest and researcher sessions. Signing out does not reset that history.

Open [Privacy Lab](https://second-label-production.up.railway.app/#privacy) → **Run all checks**. Expand **Wrong unit**, **Impossible date** and **Unknown patient** to inspect the audit reasons. **Date shifting** checks that moving a person's dates together preserves the intervals and cohort.

[Explore the 11 checks](https://second-label-production.up.railway.app/#privacy) · [Read the safeguards and limits](docs/engineering.md#privacy-model) · [See the import rules](docs/research.md#import-rules)

## Run locally

Use the four-file **MITRE Coherent** subset linked on page 1 of the [Mini Clinical Data Platform brief](https://dumroo.ai/hackathon/). Extract `patients.csv`, `conditions.csv`, `medications.csv` and `observations.csv` directly into `data/coherent-clinical-data-csv/`. The repository excludes the source records. Use only synthetic data from this subset and tests derived from it. Run commands at the repository root.

**Start the full app** with Docker Compose, then open [localhost:8787](http://127.0.0.1:8787/).

```sh
docker compose up --build
```

**Run just the pipeline** after [Python setup](docs/setup.md#native-setup). Supply another folder with the same layout to recompute the study.

```sh
python -m second_label run --data-dir "path/to/csv-folder" --state data/review --shift-dates
```

[Windows, Linux and macOS setup](docs/setup.md#native-setup) · [Docker options](docs/setup.md#docker-compose) · [Railway hosting](docs/setup.md#railway) · [Static explorer](docs/setup.md#public-explorer)

## API and tests

With the local server running, try the reference study.

```sh
curl http://127.0.0.1:8787/research/metformin
```

```json
{"status":"ok","patients":66}
```

The count is recomputed from the input folder. The [full regression suite](docs/engineering.md#api-and-tests) compares qualifying patient sets before and after shifting and checks [40 research questions](test_questions.py). CI uses synthetic fixtures without the full archive.

[API reference](docs/engineering.md#api-and-tests) · [Code map](docs/engineering.md#code-map) · [Automated insights](https://second-label-production.up.railway.app/#insights) · [Methods](https://second-label-production.up.railway.app/#guide)

---

**Data credit.** [MITRE Coherent Data Set](https://registry.opendata.aws/synthea-coherent-data/) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), via the Dumroo four-file subset. The code dictionaries, normalized labels, unit rules and aggregate findings are derived from that subset. No raw records are distributed.
