# Privacy, API and verification

[Second Label](../README.md) · [Live workspace](https://second-label-production.up.railway.app/) · [Watch the walkthrough](https://youtu.be/wxoktXx6kDU)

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

The full test also runs [40 research questions](../test_questions.py). It independently builds patient sets from the imported tables, compares exact membership locally and checks the public count or suppression response. Ambiguous questions must return clarification without a plan.

To check how Ask interprets timing, try “How many patients started simvastatin after an LDL test?” The review should place the test **before** the first prescription. Then add a threshold and time limit with “How many patients had LDL below 100 mg/dL in the 90 days before starting simvastatin?”

With Chrome and the reference workspace running, run `node check.mjs` inside `frontend`. Set `SECOND_LABEL_URL` if using a different origin. The browser test writes screenshots under ignored `data/`.

## Code map

`pipeline.py` imports and reconciles rows. `rules.py` resolves products. `ask.py` interprets questions. `research.py` and `advanced.py` compile parameterized queries. `privacy.py` governs count releases. `dashboard.py` and `analysis.py` supply aggregates. `lab.py` runs isolated tests. React screens live in `frontend/src`. The [AI usage log](../AI_LOG.md) documents development decisions and corrections.
