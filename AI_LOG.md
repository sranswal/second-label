# Second Label · AI usage log

OpenAI Codex assisted with CSV profiling, implementation, tests, interface design and documentation. The default workflow uses deterministic Python and SQL and requires no AI credentials.

[Open the live workspace](https://second-label-production.up.railway.app/) · [One-page proposal](docs/Second-Label-Proposal.pdf) · [Source and setup](README.md)

Choose **Explore as guest** to use the full synthetic research workspace for up to two hours. The hosted parser runs without a model. Codex helped build and test the software. It does not decide which patients match a live query.

## What changed after review

| Task | Initial suggestion or implementation | Correction and evidence |
|---|---|---|
| Choose the scope | Apply a real international medicine restriction to prescription records. | The synthetic records cannot establish regulatory status or batch exposure. Keep the formulation review hypothetical. |
| Choose the example | Compare metformin formulations. | Profiling found only one metformin presentation. Use acetaminophen combinations for the comparison and metformin for the required study. |
| Resolve medications | The first importer depended on the description. Removing names rejected 15 derived medication rows despite valid codes. | Resolve approved codes first. Test blank and altered labels, normalize salts and quarantine conflicts. Leave products with uncertain ingredients unresolved. |
| Protect descriptions | A test marker repeated in the input diagnosis text appeared in the dashboard vocabulary. | Replace input-derived display text with a fixed code dictionary from the supplied subset. Verify the marker never reaches the dashboard. |
| Explain counts | The proposed funnel displayed every stage that had at least ten matches. | Two large counts can reveal a small difference. Apply the same nested-set check to intermediate stages, API results and exports. Regression tests cover an adjacent threshold. |
| Validate the build | A successful frontend build missed a Windows access problem between the importer and server. | Build and serve from one account with a fresh writable state path. Confirm the dashboard in Chrome, including narrow screens. |

## Ask Second Label and the advanced builder

The original parser could misread an HbA1c range as an age range and reverse the order of an LDL test and a prescription. Codex separated age and measurement parsing, added explicit Boolean groups and applied each range to a single reading. The 40 research cases check interpretations against Python sets and calendar dates. Browser checks edit a nested expression and reject incomplete logic and reversed bounds.

Codex implemented the deterministic parser, optional loopback model adapter, editable clinical rules and parameterized queries. Both interfaces reuse the aggregate release ledger. The optional model can suggest filters only. The standard workflow runs without it.

Checks cover the reference study on shifted data, AND, OR, exclusions, invalid terms, date direction, withheld counts and browser interaction. Model calls use a test double to verify explicit opt-in and rejection of malformed or unsupported suggestions. Live model quality has not been evaluated.

## Research tools and deployment

| Work assisted by Codex | What needed review | Change and evidence |
|---|---|---|
| Automated insights and clinical timeline | A change between two group medians can differ from the typical change within a person. | Pair the nearest qualifying days for each patient, then take the median of individual changes. The simvastatin review includes 171 paired LDL histories at 365 days and 37 at 180 days. Show coverage and avoid causal claims. |
| Private Railway storage | The file transfer needed a running container, but application startup requires both private files. | Use a temporary container without a web server. Verify the snapshot and disclosure ledger checksums, revoke the transfer key and keep the original CSVs and identity key local. |
| Cloud startup | The first GitHub build selected the local entry point. Railway initially reported success while the website returned 502. | The local entry point refused cloud traffic. Set the authenticated cloud command and health check directly, then verify the external URL and API separately. |
| Guest access | A browser password prompt blocked visitors before they could see the product. A shared password would expose credentials. | Offer a two-hour guest session with an allowlist of aggregate research routes. Keep researcher sign-in separate. Every session uses the same persistent ledger and shared resource limits. |
| Session handling | A live Chrome check timed out. A retry succeeded, but review found a duplicate session request that could return after sign-in. | Remove the duplicate check and ignore stale responses. Verify guest entry from the landing page and the mobile dialog, then sign out. |
| Documentation | Older screenshots and the proposal described a local application and a limited static explorer. | Capture the deployed guest workspace in Chrome, link the full application and distinguish the separate static build. |

## Walkthrough and documentation

Codex captured the live guest interface and edited a [short walkthrough](https://youtu.be/wxoktXx6kDU) with a timed narration script. Review identified distracting camera movement and excessive length. The revised cut uses four focused close-ups and runs for two and a half minutes. The README trailer uses the local silent cut. The command output and AI correction are typeset inserts from a real local run and this log.

## How the result was checked

Live HTTPS checks returned 66 matches and 11 passing Privacy Lab checks. The dashboard returned 401 before guest entry and after sign-out. A guest request for the database path returned 403. Ask, the advanced builder, timeline, insights and researcher sign-in also responded successfully. Chrome checks covered viewport widths from 360 to 1,440 pixels. These checks do not prove resistance to every inference attack or guarantee cloud uptime.

Codex prepared a private query database for constrained hosting. Calendar dates became relative days, so the original comparison tests needed to handle integer intervals. The corrected tests compare cohort membership on both representations. A simulated HTTPS proxy exercised authenticated desktop and mobile sessions. The worker's measured Windows working set does not establish a Linux container memory limit.

Codex separated the public explorer from the local query engine. The earlier in-memory history reset on restart. The local engine now persists releases in SQLite. The public exporter checks joint group sizes before publishing any aggregate. Tests cover overlapping and complementary groups, restart behavior, browser requests and rejection of unrecognized input files.

Two exploratory calculations using Pandas and streaming CSV rows agreed on 66. The final DuckDB query derived the same count. The full test compares the qualifying pseudonyms before and after shifting, rather than comparing only totals. A smaller derived fixture exercises age, refills, same-day measurements, exact thresholds, invalid values and failed rebuilds.

The browser regression runs the actual Privacy Lab, checks all visible results, tests count suppression and narrows the medication review to the oxycodone combination. The fresh native installation passed. Docker configuration and Linux wheel availability were checked separately. No Docker runtime was available for a local image build. The [GitHub workflow](.github/workflows/build.yml) builds and exercises the container with fixtures.
