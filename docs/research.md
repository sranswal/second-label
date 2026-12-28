# Research and data quality

[Second Label](../README.md) · [Live workspace](https://second-label-production.up.railway.app/) · [Watch the walkthrough](https://youtu.be/wxoktXx6kDU)

## Explore the workspace

The idea for the medication explorer came from a question about restrictions on different formulations of the same medicine. If a safety notice concerned one ingredient, how many people would a single-ingredient search miss? In this synthetic dataset, 455 of 2,133 people prescribed acetaminophen received it only through combination products. A narrower review of acetaminophen and oxycodone in the same product finds 386 people. These groups can overlap.

```mermaid
flowchart TD
  A["Question"] --> B["Offline parser"]
  B --> C["Review editable filters"]
  D["Build filters manually"] --> C
  C --> E["Validate clinical codes, units and timing"]
  E --> F["Execute parameterized query"]
  F --> G["Check disclosure history"]
```


1. Open **Research studio**. Inspect the featured study, cumulative counts and withheld step. Save the released criteria and results as JSON.
2. Open **Medications**. Find acetaminophen and select oxycodone. Follow **Refine in research studio** to add a diagnosis or lab test.
3. Open **Data quality**. Expand each source to inspect the import. Under **Privacy Lab**, run the checks and expand a result to see the mutation and the observed response.
4. Open **Insights** to see which ingredients a single-product search misses. Select **Inspect the timeline** and compare 180 with 365 days. The window changes who can be studied.

## Ask Second Label

Open [Ask Second Label](https://second-label-production.up.railway.app/#ask) and try “How many adults with diabetes had HbA1c above 5.7% after starting metformin?” Select **Review filters**, check the age, comparison and timing, then **Run study**. Editing a filter clears the previous answer. The featured study uses the same imported data and disclosure history as Research studio.

For a second example, ask “How many patients have both diabetes and hypertension?” Change **All must match** to **At least one** to count anyone with either diagnosis. Switch hypertension to **Exclude** to count people with diabetes who have no recorded hypertension.

The [Advanced builder](https://second-label-production.up.railway.app/#builder) also works from scratch. Combine up to eight diagnosis, prescription or measurement filters. Exclusions and the required prescription always apply, even in OR mode. A second ingredient in the same product restricts which prescriptions establish the first start. Ages are inclusive at that start. Lab windows include days 1 through the chosen limit on the selected side, skipping day zero. Each lab rule can match a different observation. Missing documentation cannot establish clinical absence.

**Nested groups.** Ask “How many patients have (diabetes or hypertension) and (metformin or lisinopril)?” In the builder, add filters and select **Group filters with AND, OR and NOT**. Edit the numbered expression, for example `(1 OR 2) AND NOT (3 OR 4)`. Use each number exactly once. Parentheses can nest eight levels deep. NOT precedes AND, then OR. Custom logic scopes exclusions to the specified group. The required prescription and age filters still apply to the whole expression.

**Measurements.** Ask “How many patients had a first-ever HbA1c between 5.7% and 6.4%?” Both bounds are inclusive and apply to one reading. First-ever means the earliest day with a valid numeric result for that test and unit in the imported records. Any reading tied on that day can qualify. The engine selects this day before applying value and medication timing filters. If that day precedes a prescription, a later reading cannot qualify as first-ever after the prescription.

**No key or model is needed.** The offline parser recognizes count questions using the imported vocabulary, common aliases, comparisons and simple timing. Review every rule, especially dates and negations. For multiple timed labs, use the builder to assign each window explicitly. Neither path offers arbitrary SQL, patient lookup or medical advice.

**Optional local assistance.** For native runs, set `SECOND_LABEL_MODEL` to the name of a model already served at `http://127.0.0.1:11434/v1/chat/completions` before starting Second Label. Set `SECOND_LABEL_MODEL_KEY` only if that server requires it. The default Compose setup uses the offline parser. With assistance explicitly enabled in Ask, a failed parse can send the question, schema and public vocabulary to that local service. The app supplies no patient rows, cohort counts or prior questions. Use only synthetic clinical terms and a trusted local service. Never enter identifiers. The server validates model suggestions against the same schema and vocabulary before review.

## Automated insights and clinical timeline

The engine ranks five prespecified ingredient and measurement pairs by the number of people with readings on both sides of the first prescription. It also ranks ingredients by the number of patients with combination-only prescriptions, requiring reportable counts for both groups. Rankings are descriptive and depend on what the privacy ledger can release.

The timeline accepts an ingredient, numeric measurement code, normalized unit and a symmetric window of 90, 180, 365 or 730 days. It includes all ages and diagnoses. Day zero is excluded. For each patient, the engine takes the closest qualifying day on either side, using the median of readings on that day. The change is the median of each person's later reading minus their earlier one. The timing labels are medians, not fixed appointments.

The reference data contains 171 paired LDL histories among 1,123 people prescribed simvastatin within a 365-day window on each side. At 180 days, just 37 qualify. Missing observations, different follow-up times and other treatments limit interpretation. This is not a controlled estimate of drug effectiveness.

## How the count is computed

Match diagnosis SNOMED 44054006 regardless of diagnosis date. Group metformin prescriptions by patient before applying age. Use the written calendar dates, with age advancing on the birthday (1 March for leap-day births in non-leap years). Require LOINC 4548-4 in percent on a strictly later day and a value strictly above 5.7. An existence test counts each patient once, regardless of refills or repeat labs.

| Source | Imported | Accepted |
|---|---:|---:|
| Patients | 3,539 | 3,539 |
| Conditions | 35,874 | 35,874 |
| Medications | 371,210 | 371,210 |
| Observations | 1,480,409 | 1,479,160 |
| Total | 1,891,032 | 1,889,783 |

### Import rules

- **Ingestion.** Read CSV fields as strings. Compare complete records before removing fields or truncating timestamps. Keep the earliest exact copy. Each rejection or removal has a private source, one-based data ordinal and reason in DuckDB's `audit` table. On the supplied files this removed 1,249 duplicates. A structurally unreadable file fails the rebuild before publication.
- **Dates and links.** Require known patient keys, valid birth and event dates and nonempty clinical codes. Quarantine conflicting keys. Missing death dates, stops, reasons and encounter references are optional. Clear and audit invalid stops while preserving valid starts (70 on this import). Quality flags can overlap. Inspect `import-report.json` privately for counts per rule.
- **Medicines.** Resolve approved product codes and normalized names against `second_label/vocabulary.json`. A valid code can recover a missing label. Conflicting recognized products and unknown products are quarantined. Ingredient parsing preserves same-product combinations. The source cannot establish generic ingredients for 1,431 prescriptions across 16 codes. They remain in the store but are excluded from ingredient queries.
- **Measurements.** Use `units.json` for accepted numeric units. For 10834-0 multiply g/dL by ten for g/L (10 rows). Map [iU]/L to U/L for 1742-6, 1920-8 and 6768-6 (30 rows). For 33914-3 separate absolute and indexed variants. Reject invalid numbers and unsupported numeric units. Preserve text events with approved smoking categories only (46,425 values retained, 61,883 redacted). Review new codes and units before extending these frozen dictionaries.

### Import flags in the supplied files

| Source | Recorded flags |
|---|---|
| Patients | 2,000 without a death date |
| Conditions | 22,007 without a stop date |
| Medications | 11,819 without a stop date, 371,077 labels normalized, 70 invalid stops cleared, 1,431 unresolved ingredients |
| Optional medication fields | 83,270 missing reason codes and 83,270 missing reason descriptions |
| Observation units | 10 conversions, 30 unit aliases, 14,640 absolute measurements separated from indexed values |
| Observation text | 46,425 approved categories, 61,883 redacted values, 51,831 text results without units |
| Observation links | 69,531 without an optional encounter reference |

These flags can overlap. Missing optional references differ from an unknown patient, which causes rejection. The private import report captures the counts for each new folder.
