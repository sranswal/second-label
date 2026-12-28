# Setup and hosting

[Second Label](../README.md) · [Live workspace](https://second-label-production.up.railway.app/) · [Watch the walkthrough](https://youtu.be/wxoktXx6kDU)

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
3. For **first provisioning only**, link the Railway CLI to the correct empty service and volume. Volume file transfers require a running container. Start a temporary container with no web server (for example, BusyBox running `sleep 1800`) and register a temporary SSH key for the transfer. Check the volume name with `railway volume list`. Set `VOLUME_ID` to the intended volume ID in your shell. Set the two destination paths relative to the volume root. Use the [volume file commands](https://docs.railway.com/cli/volume) from the repository root.

```sh
railway volume files --volume "$VOLUME_ID" upload ./data/railway-private/research.duckdb /research.duckdb
railway volume files --volume "$VOLUME_ID" upload ./data/railway-private/releases.sqlite3 /releases.sqlite3
railway volume files --volume "$VOLUME_ID" list /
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
