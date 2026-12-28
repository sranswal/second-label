<p align="center">
  <img src="frontend/public/mark.svg" width="76" height="76" alt="">
</p>

<h1 align="center">Second Label</h1>

<p align="center">
  <strong>Explore prescriptions, combinations and lab results in synthetic clinical records.</strong><br>
  Ask a question, review the filters and count distinct patients without opening a patient chart.
</p>

<p align="center">
  <a href="https://second-label-production.up.railway.app/"><strong>Open Second Label ↗</strong></a> &nbsp;·&nbsp;
  <a href="#run-locally">Run locally</a> &nbsp;·&nbsp;
  <a href="#railway">Hosting</a> &nbsp;·&nbsp;
  <a href="#public-explorer">Static explorer</a> &nbsp;·&nbsp;
  <a href="#ask-second-label">Ask Second Label</a> &nbsp;·&nbsp;
  <a href="#privacy-model">Privacy</a> &nbsp;·&nbsp;
  <a href="#api-and-tests">API &amp; tests</a> &nbsp;·&nbsp;
  <a href="docs/Second-Label-Proposal.pdf">One-page proposal</a> &nbsp;·&nbsp;
  <a href="AI_LOG.md">AI usage log</a>
</p>

[![Second Label landing page with Explore as guest and researcher sign-in](docs/screenshots/landing.png)](https://second-label-production.up.railway.app/)

## Try the live workspace

[Open Second Label](https://second-label-production.up.railway.app/) and choose **Explore as guest**. No password, API key or download is required. A guest session lasts up to two hours. The service may take a moment to wake after inactivity.

1. **Research Studio** opens with the metformin study. Follow the cohort from 3,539 synthetic patients to **66 matches**. Change a criterion, inspect withheld steps and export the result as JSON.
2. **[Ask Second Label](https://second-label-production.up.railway.app/#ask)** turns a question into editable filters. Try “How many adults with diabetes had HbA1c above 5.7% after starting metformin?” Review the filters and run the study.
3. **[Insights](https://second-label-production.up.railway.app/#insights)** lets you compare paired lab readings. **[Privacy Lab](https://second-label-production.up.railway.app/#privacy)** runs 11 checks on isolated test data.

Guests and signed-in researchers share the same disclosure history. Signing out ends the session without resetting those checks. The database, patient histories and credentials stay out of the repository.

## What a medication search can miss

The idea for Second Label came from a question about medicine restrictions across countries. If a safety notice applies to one ingredient, how many people would a search limited to single-ingredient products miss?

Among 2,133 patients prescribed acetaminophen, **455 received it only in combination products**. A narrower review of products containing both acetaminophen and oxycodone finds 386 patients. The records show prescriptions. They cannot establish consumption, harm or exposure to a particular batch.

| Research Studio | Ask Second Label |
|:---:|:---:|
| [![Study criteria and 66 matching patients](docs/screenshots/studio.png)](docs/screenshots/studio.png) | [![Natural-language question and editable filters](docs/screenshots/ask.png)](docs/screenshots/ask.png) |
| Change the criteria and follow the count. | Review how the parser interpreted a question. |

| Clinical timeline | Privacy Lab |
|:---:|:---:|
| [![Paired LDL results before and after the first simvastatin prescription](docs/screenshots/timeline.png)](docs/screenshots/timeline.png) | [![Eleven checks passed with the wrong-unit test expanded](docs/screenshots/privacy-lab.png)](docs/screenshots/privacy-lab.png) |
| Compare readings from the same people. | See why an incompatible lab unit was rejected. |

### Reference study

**66 distinct patients** were at least 18 on their earliest metformin start, had diabetes recorded at any time and later had an HbA1c above 5.7%. This is a benchmark for the supplied archive. The engine recomputes it on each import.

## Run locally

Use the four-file **MITRE Coherent** subset linked on page 1 of the [Mini Clinical Data Platform brief](https://dumroo.ai/hackathon/). Extract `patients.csv`, `conditions.csv`, `medications.csv` and `observations.csv` directly into `data/coherent-clinical-data-csv/`. The repository excludes the source records. Use only synthetic data from this subset and tests derived from it. Run commands at the repository root.

### Native setup

Tested with Python 3.12 and Node 24. The first install needs internet access. Import and research work offline.

**Windows PowerShell**

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm.cmd ci --prefix frontend
npm.cmd run build --prefix frontend
.\.venv\Scripts\python.exe -m second_label start --data-dir data/coherent-clinical-data-csv --shift-dates
```

**Linux or macOS**

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
npm ci --prefix frontend
npm run build --prefix frontend
.venv/bin/python -m second_label start --data-dir data/coherent-clinical-data-csv --shift-dates
```

Open [Second Label](http://127.0.0.1:8787/) after startup. Use `--port 8788` if needed. Stop with Ctrl+C before rebuilding or switching datasets.

**One-command pipeline** after Python setup, independent of the frontend, using your environment's Python executable

```sh
python -m second_label run --data-dir "path/to/another/folder" --state data/review --shift-dates
```

This writes a private store, reports the reference query and exits. Use `python -m second_label serve --state data/review` to reopen it. The default state is `data/private`. Keep the local identity key for stable pseudonyms. If access is denied, use a new writable state directory under your own account. New keys generate new pseudonyms. Rebuild older stores after upgrading.

### Docker Compose

With Docker Engine and Compose v2 installed, run `docker compose up --build`. The image builds the UI, installs the Python dependencies and runs as an unprivileged user. Compose mounts the CSV directory read-only, persists private state in a named volume and binds the service to localhost. The importer runs at startup. Use `docker compose down` to stop it.

For a custom folder, set `SECOND_LABEL_DATA` to an absolute directory path and optionally set `SECOND_LABEL_PORT` before starting Compose. Use forward slashes in Windows paths. Avoid running the native and container services on the same port. The included CI workflow checks the container build and CLI without patient data.

## Railway

The [live service](https://second-label-production.up.railway.app/) has guest access enabled and runs the full React workspace, FastAPI, the built-in question parser, the visual builder, timelines and live Privacy Lab. By default, only the health check is anonymous. The optional loopback model stays local. Anyone with the live URL can start a guest session. The separate [public explorer](#public-explorer) offers a fixed set of precomputed results.

### Prepare private state on your computer

Confirm that private cloud processing is permitted before transferring data. Run the shifted import in [Run locally](#run-locally). Stop the local service before taking the snapshot so its disclosure history is current. From the repository root with the virtual environment active, run

```sh
python -m second_label.pack --state data/private
python -m second_label.cloud --issue researcher --days 7
```

The first command creates a fresh **private** folder at `data/railway-private/` and prints its database checksum. The packer checks reference cohort membership, keeps numeric observations and necessary clinical codes, replaces pseudonyms with snapshot keys and stores day offsets from each person's first retained medication or measurement. Birth and death dates, original calendar dates, source audit rows and the identity key stay local. The database still contains individual synthetic histories. Keep both files private.

The second command creates a random password and prints a JSON configuration containing its digest and UTC expiration. Run it privately, outside CI, once per person. Use an alias, share the password separately through a secure channel and keep the JSON out of Git. Merge the JSON objects for multiple accounts. Access lasts 1–30 days. Remove an account from the variable and redeploy to revoke it early.

### Configure one private volume and one service

1. Create a Railway project and an empty service. Attach a persistent [volume](https://docs.railway.com/volumes/reference) at `/state`. Generate a Railway HTTPS domain. Configure one replica. Use the repository's `railway.toml` and Dockerfile, with no custom build or pre-deploy import.
2. In the service variables, set `SECOND_LABEL_SHA256` to the printed checksum and `SECOND_LABEL_ACCESS` to the JSON object alone. Use sealed variables for access configuration. Railway supplies `PORT`, `RAILWAY_PUBLIC_DOMAIN` and `RAILWAY_VOLUME_MOUNT_PATH`. For a root-owned mount set `RAILWAY_RUN_UID=0` for initialization. The launcher assigns ownership of the volume and two files, clears supplementary groups and drops to UID/GID 10001 before opening the app.
3. For **first provisioning only**, link the Railway CLI to the correct empty service and volume. Volume file transfers require a running container. Start a temporary container with no web server (for example, BusyBox running `sleep 1800`) and register a temporary SSH key for the transfer. Check the volume name with `railway volume list`. Set the two destination paths relative to the volume root. Use the [volume file commands](https://docs.railway.com/cli/volume) from the repository root.

```sh
railway volume files upload ./data/railway-private/research.duckdb /research.duckdb
railway volume files upload ./data/railway-private/releases.sqlite3 /releases.sqlite3
railway volume files list /
```

4. Verify both remote checksums, revoke the temporary key and replace the temporary container with the GitHub service. Configure the cloud command and health check in the service settings, then deploy. The [start command](https://docs.railway.com/deployments/start-command) is `python -m second_label.cloud`. The [health check](https://docs.railway.com/deployments/healthchecks) is `/healthz`. Missing or mismatched state fails startup. With guest mode disabled, verify the root prompts for credentials and `/api/dashboard` returns HTTP 401 without credentials. Sign in over HTTPS, run the reference study and check Privacy Lab. Use a private browser window and close it after use because browsers can cache Basic credentials.

Keep the original volume on every code redeploy. Never replace a live ledger with the initial copy. Back up the private state together with the service stopped. Restoring an old ledger loses disclosure history. Avoid parallel independent services for the same data. Monitor [free usage](https://docs.railway.com/pricing/free-plan), including the transition from trial to Free. Idle services can sleep and exhausted credits can stop the service.

### Optional guest access

For the synthetic workspace, set `SECOND_LABEL_GUEST=1` and redeploy to enable a public landing page. **Explore as guest** starts a two-hour session and opens Research Studio. **Sign in** accepts researcher credentials. Both paths use the same disclosure history. Guests can use all current research tools through an explicit route list. No one receives database files or administrative access. Remove the variable and redeploy to restore the private sign-in prompt.

Anyone can create a guest session, including automated clients. The session cookie is HTTPS-only, HttpOnly and SameSite Strict. Sign-out invalidates the session on the server. A worker restart ends all sessions. Guests share a limit of 120 requests per minute and the entire service accepts 40 new sessions per minute. Heavy use can consume the hosting allowance or exhaust the shared disclosure budget. Never enable this mode for real patient data.

### Resource and access controls

One worker serializes research requests with an eight-second queue timeout. DuckDB uses one thread, a 144 MB buffer budget, up to 128 MB of temporary spill and an 18-second interrupt timer per research connection. The database budget does not cap total process memory. The gateway limits request bodies to 8 KiB, checks the exact Railway hostname and HTTPS proxy header, and requires the matching HTTPS Origin on POST requests. Per minute it permits 90 authenticated requests per account, 240 overall and five Privacy Lab runs. Failed authentication is limited separately. Rate windows reset on restart. The persistent disclosure budget does not.

To test the exact package under a Linux hard limit, run these commands in a POSIX shell with Docker. The test uses a temporary copy of the mounted files. The GitHub workflow uses only empty clinical tables and abstract memberships.

```sh
docker build -t second-label:check .
docker run --rm --memory=480m --memory-swap=480m --cpus=1 --network=none \
  --user "$(id -u):$(id -g)" -v "$PWD/data/railway-private:/snapshot:ro" \
  -v "$PWD/test_cloud.py:/app/test_cloud.py:ro" -v "$PWD/test_questions.py:/app/test_questions.py:ro" \
  -v "$PWD/test_engine.py:/app/test_engine.py:ro" -e SECOND_LABEL_SNAPSHOT=/snapshot \
  --entrypoint python second-label:check -m unittest test_cloud.CloudTests.test_clinical_snapshot
```

## Public explorer

This separate, optional build works on a static host. The live Railway link above runs the full application. Visitors can ask simple questions about diabetes, metformin, hypertension, the recorded BMI finding and the metformin follow-up study. They can combine these criteria with AND, OR and exclusions. Try “How many patients have diabetes without metformin?” The browser computes the result locally. Privacy Lab shows checks completed during the build. The full question parser, custom thresholds, timelines and database stay on the local machine.

After installing the native dependencies, run these commands from the repository root with the virtual environment active.

```sh
npm run build:public --prefix frontend
python -m second_label.public_site --data-dir data/coherent-clinical-data-csv
cd frontend
node check-public.mjs
cd ..
```

The Chrome check verifies the file list, network requests, selected counts and suppression. The exporter requires the original four files byte for byte. It uses a temporary shifted import, checks all intersections and reruns Privacy Lab. It refuses an existing output folder. For a fresh build use `--name public-site-v2` and pass `../publish/public-site-v2` to the browser check.

**Upload only `publish/public-site/`** to [Cloudflare Pages Direct Upload](https://developers.cloudflare.com/pages/get-started/direct-upload/). This folder includes the site, its local fonts, [response headers](https://developers.cloudflare.com/pages/configuration/headers/) and an aggregate JSON file. It needs no Git connection, server function, data credentials or API endpoint. Keep the repository root, `data/`, the state directory and the local service private. After publishing, run the same question and check the site's response headers.

## Explore the workspace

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

## Privacy model

Direct identifiers stay out of the research store. A local secret generates HMAC-SHA256 pseudonyms. With `--shift-dates`, all retained dates for one person move together by 1–365 days in either direction. Compute age before shifting. Keep the database, private reports, audit ledger and key out of version control and restrict filesystem access.

**Local workspace.** The API withholds counts of zero through nine. A private SQLite ledger serializes count releases across workers and restarts sharing the same state folder, identity key and population. It checks the symmetric difference of groups and their complements, blocking differences of one through nine members. Identical groups can be repeated. At 4,096 distinct releases the ledger stops admitting new sets. Keep `releases.sqlite3` and its sidecars private alongside the database. The history starts with the first use of this version. Changing the population or key creates a separate history.

**Public explorer.** Each person belongs to exactly one group defined by the five yes/no criteria. A build fails if a nonempty group contains fewer than ten people. Every supported answer combines whole groups, including when visitors apply exclusions. The counts, labels and check descriptions are public and downloadable. Empty combinations can be inferred. Compare new releases with prior publications before changing the data or criteria.

**Cloud workspace.** The server inherits the original release history at packaging time. It also checks a new group against pairs of previous groups. A symmetric difference across all three groups, or its complement, containing one through nine people blocks the new release. The cloud budget is 512 distinct memberships including initial dashboard counts. Existing groups remain available at the limit. The server disables the optional local model and uses read-only queries with external DuckDB access disabled.

**Limits.** These checks reduce disclosure risk but cannot prevent every multi-query inference. The public partition protects the supported combinations within a single release. No mode provides differential privacy or protects against all outside information. Keep local mode on loopback and use the authenticated entry point for hosted access. Use only the synthetic dataset.

## API and tests

| Route | Purpose |
|---|---|
| GET /session | Current access mode |
| POST /session/guest | Start a guest session on a guest-enabled host |
| POST /session/member | Start a researcher session with valid credentials on a guest-enabled host |
| POST /session/end | Invalidate the current session on a guest-enabled host |
| GET /api/dashboard | Aggregate import summary and visible vocabulary |
| GET /api/ask/status | Whether local model assistance is configured |
| POST /api/ask | Preview a plan or request clarification, e.g. `{"question":"patients with diabetes and hypertension","assist":false}` |
| POST /api/advanced | Submit the reviewed `plan` object directly for a count or suppression |
| GET /research/metformin | Reference result |
| POST /count | Distinct patient count or suppression |
| POST /api/explain | Same criteria with cumulative steps |
| POST /api/exposure | Single-product overlap and combination counts, e.g. `{"ingredient":"acetaminophen"}` |
| GET /api/insights | Ranked reportable studies, window sensitivity and combination-only search gap |
| POST /api/timeline | Paired medians and coverage, e.g. `{"drug":"simvastatin","lab":"18262-6","unit":"mg/dL","days":365}` |
| POST /api/privacy-lab | Isolated test imports, no request parameters |

Example body for `/count` or `/api/explain`

```json
{"diagnosis":"44054006","drug":"metformin","min_age_at_start":18,"lab":"4548-4","unit":"%","op":"gt","threshold":5.7,"after_start":true}
```

Use at least one diagnosis, drug or numeric lab. Optional `combined_with` matches the same product. Lab queries require the canonical unit and threshold. Operators are gt, ge, lt, le and eq. For new studies, use the available vocabulary from the dashboard.

**PowerShell regression run** with the original reference files

```powershell
$env:FULL_CHECK = '1'
.\.venv\Scripts\python.exe -m unittest -v
```

On Unix, use `FULL_CHECK=1 .venv/bin/python -m unittest -v`. Set `SECOND_LABEL_DATA` for a different location of the original files. The full test compares qualifying identities from shifted and unshifted imports and runs Privacy Lab. The smaller fixture changes dates, IDs and input quality. The lab needs a matching reference event and at least 20 source patients. Conversion testing requires an eligible source value.

The full test also runs [40 research questions](test_questions.py). It independently builds patient sets from the imported tables, compares exact membership locally and checks the public count or suppression response. Ambiguous questions must return clarification without a plan.

To check how Ask interprets timing, try “How many patients started simvastatin after an LDL test?” The review should place the test **before** the first prescription. Then add a threshold and time limit with “How many patients had LDL below 100 mg/dL in the 90 days before starting simvastatin?”

With Chrome and the reference workspace running, run `node check.mjs` inside `frontend`. Set `SECOND_LABEL_URL` if using a different origin. The browser test writes screenshots under ignored `data/`.

**Code map.** `pipeline.py` imports and reconciles rows. `rules.py` resolves products. `ask.py` interprets questions. `research.py` and `advanced.py` compile parameterized queries. `privacy.py` governs count releases. `dashboard.py` and `analysis.py` supply aggregates. `lab.py` runs isolated tests. React screens live in `frontend/src`. The [AI usage log](AI_LOG.md) documents development decisions and corrections.

**Data credit.** [MITRE Coherent Data Set](https://registry.opendata.aws/synthea-coherent-data/) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), via the Dumroo four-file subset. The code dictionaries, normalized labels, unit rules and aggregate findings are derived from that subset. No raw records are distributed.

