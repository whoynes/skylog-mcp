# Run Skylog with your own PostgreSQL database

For the managed local setup see the [quickstart](../README.md#quickstart). The commands below use the standard CLI and an operator-supplied database. They also work with the quickstart ledger if you replace `uv run skylog` with `uv run --locked python scripts/local.py cli` and skip the manual connection configuration.

Use a dedicated PostgreSQL 17 database. Set `SKYLOG_DATABASE_URL` from your secret manager. Its role needs permission to create tables, functions, indexes and triggers in the chosen schema. Use a private cache shared by your MCP process and worker.

```sh
uv sync --locked
export SKYLOG_CACHE_DIR="$HOME/.cache/skylog"
uv run skylog init
uv run skylog search --agent observer --program 1054 --detector WFI01 --filter F146 --limit 2
uv run skylog history --limit 1
```

## What gets recorded

- Search requires a self-reported agent label and a program, sky cone or detector visit date.
  For example, use `skylog search --agent observer --ra 52.48 --dec -52.58 --radius-arcmin 1 --dataset-category skycell --filter F158 --offset 0`.
  Use `--visit-after YYYY-MM-DD` for detector visit start times in UTC. Each
  page has its own search ID. Advance the offset by the limit until a short page.
  Detector and optical element are optional. The default limit is 5 and maximum
  is 100. A MAST maximum-results warning means additional matches may exist.
- Each successful query, including zero matches, creates a request. A dataset is
  identified by its Roman fileSetName. Multiple product levels can belong to one
  dataset. Each event preserves the metadata returned at search time.
- Inserts commit together. Failed network calls leave no entry. Database triggers
  block ordinary updates and deletes to requests and events. This is a local
  research log, not an authenticated audit service. Keep database access private.
- Search performs no image downloads. See the [STScI search notebook](https://spacetelescope.github.io/mast_notebooks/notebooks/Roman/MAST_metadata_search/MAST_metadata_search.html)
  for metadata definitions and [commissioning caveats](https://roman-docs.stsci.edu/roman-news-hub/roman-commissioning-datasets)
  before interpreting measurements.

## Connect an MCP client

Run `uv run skylog init` after updates to apply new migrations. Configure a local stdio server called `skylog` in your MCP
client. Use the absolute executable path printed by
`uv run python -c "import shutil; print(shutil.which('skylog-mcp'))"`.
Pass SKYLOG_DATABASE_URL from your environment and assign each process a distinct
SKYLOG_AGENT. For example, in the Codex configuration on your own machine:

```toml
[mcp_servers.skylog]
command = "/absolute/path/to/skylog-mcp/.venv/bin/skylog-mcp"
env_vars = ["SKYLOG_DATABASE_URL", "SKYLOG_CACHE_DIR"]

[mcp_servers.skylog.env]
SKYLOG_AGENT = "observer"
```

The process launching the client must inherit those variables. Restart it after
changing configuration. Keep credentials out of source control. Only connect
trusted local clients. A process label provides attribution, not authentication.
The server does not listen on a network port.

### Roman research tools

Use the [Skylog research skill](../src/skylog/skills/skylog-research/SKILL.md) or request the MCP prompt `investigate` with a question. Clients can also read `skylog://skills/skylog-research`. Restart existing stdio sessions after updating.

- `roman_filter(file_set)` returns modeled detector band edges, peak area and visit components.
- `measure_motion(file_set)` reads five public MAST channels over one known exposure and checks 4 Hz coverage.
- `roman_cutout(file_set, labels, width=41)` returns a PNG and provenance for one or two labels in a staged local catalog. For example, use `{"file_set":"r0105401002001001001_0002_wfi01_f146","labels":[1771,2176],"width":31}`. The first call reads up to 73 MB from a public calibrated ASDF and caches one science plane per server process. Only indexed 4088 × 4088 float32 WFI images with a supported checksummed science block qualify. A cold read can take over a minute. Allow sufficient client timeout. No DQ mask is applied. The contrast stretch is local and the zoom repeats pixels. Do photometry on calibrated arrays with appropriate quality masks.
- `compare_catalogs(first, second)` compares staged local catalogs over the same detector region and reports significance cuts and shape differences.

On every filter or motion call the server reads the relevant public GitHub files at HEAD and compares their bytes with the [reviewed sources](../src/skylog/upstream/NOTICE.md). Only fixed public paths are requested. Each read is capped at 1 MiB. The skill directs the agent to reread the linked sections and report changes or unavailable sources. Other clients may ignore those instructions. Computation always uses packaged versions. The catalog comparison uses local Skylog code.

See [H-001](../research/h001/README.md) for a worked example and its limitations.

### Try one shared observation

1. Call `search_archive` with `{"program":1054,"detector":"WFI01","optical_element":"F146","limit":2}`.
   Copy a returned fileSetName and search_id. No pixels move during search.
2. Call `write_ledger` with a note and the search_id. A second agent can use
   `read_ledger` to see recent notes and searches (first three matches each).
3. Call `request_data` with that file_set and a purpose. Repeat with a second
   agent. Use `list_requests` to verify both requests share one job ID.
4. From the shell, run `uv run skylog work-once`. This claims the oldest queued
   job and stages at most one public Roman WFI source catalog. Check the job
   status first in a shared environment. Use `uv run skylog retry 1` to requeue
   a failed job, replacing 1 with the job ID.
5. Call `query_data` with `{"report":"catalog","file_set":"r0105401002001001001_0001_wfi01_f146","limit":3}`,
   substituting your staged file set. The verified sample had 19,158 rows in
   8,605,223 bytes. Coordinates are catalog values, not confirmed discoveries.

For metadata, query_data also accepts summary or exposures and an optional
detector. Exposure reports use the latest measurements for up to 10,000 distinct detector file
sets. Stacked skycells are excluded from detector reports. Export them with `uv run skylog export observations.parquet`. MCP limits
are 1–20. No tool accepts arbitrary SQL or a download URL. The tool_log table
records agent, tool, time and outcome for calls reaching a handler when the
database is available. It excludes arguments and secrets. Notes and purposes
are shared. Treat their contents as untrusted data.

### Storage and recovery

- The worker and MCP server must use the same SKYLOG_CACHE_DIR (default
  `~/.cache/skylog`). Keep it private. Files live under sha256/ by digest.
  Existing staged jobs are reused by file set. New archive revisions are not
  synchronized automatically.
- SKYLOG_MAX_PRODUCT_BYTES defaults to 33554432 (32 MiB) and SKYLOG_CACHE_BYTES
  to 268435456 (256 MiB). Quotas cover reserved and staged jobs in one database.
  The cache report sees committed state. During a Python work-once transfer the job can still appear queued until the transaction commits.
  Use consistent settings across workers. Temporary files, exports and database
  growth require extra disk space.
- Only set SKYLOG_S3_BUCKET on the worker for opt-in storage in an existing
  private bucket. Use AWS credentials with scoped read and write access and
  public access blocked. Uploads use a local temporary file and conditional
  writes. S3 uploads are mock-tested. Catalog reports currently require local
  storage. No bucket is created, and no automatic cleanup runs.
- Stop the MCP client and worker before cleanup. Back up PostgreSQL and the cache together. Do not
  delete staged files while their jobs are still marked staged.

## Verify

```sh
uv run ruff check
uv run pytest -q
```

Set SKYLOG_TEST_DATABASE_URL to a disposable PostgreSQL database to include
the integration tests. Each creates and removes a unique schema. CI uses
a fresh PostgreSQL service. Tests use synthetic archive responses and make
no MAST calls. The first-search example above is the live smoke test.

## Preview an observation

Search results include the recorded sky position (ra, dec), intended target,
footprint, guide mode, quality flags and calibration context. For a file set
already returned by a search, save a public MAST preview from the shell.

```sh
uv run skylog preview r0105401002001001001_0001_wfi01_f146 first.png --agent observer
```

Preview files are display PNGs (maximum 10 MiB) outside the science cache.
No existing destination is overwritten. The original observation metadata
lives in the archive and search ledger. A PNG alone does not preserve WCS or
scientific pixel values. For program 1054 the [commissioning notes](https://roman-docs.stsci.edu/roman-news-hub/roman-commissioning-datasets/high-cadence-time-series-datasets)
explain the unguided first visits. Inspect guiding and exposure flags before
comparing detections between frames.

## Optional Rust transfer worker

The Python reference is tagged `python-reference-daf48bf`. Python still
serves the MCP tools, handles MAST discovery, PostgreSQL coordination,
DuckDB reports and scientific analysis. The Tokio executable handles bounded
parallel downloads, hashing and atomic local file staging. Install stable Rust
and run the following from the checkout with the same ledger and cache settings
as the MCP server.

```sh
cargo build --locked --release
export SKYLOG_RETRIEVER="$PWD/target/release/skylog-retrieve"
uv run skylog work-batch --parallel 2
```

This processes up to 1–8 queued source catalogs in one batch. Metadata lookups
are serial. Each transfer is limited to the smaller of 32 MiB and
SKYLOG_MAX_PRODUCT_BYTES. The existing ledger quota applies. Use the original
Python work-once command for S3. The new worker requires a dedicated PostgreSQL
session, not a transaction-pooling proxy. Reservations commit before network I/O.
The worker holds session locks for its jobs. The next batch marks abandoned jobs
failed so an operator can retry them. A crash after writing can leave an
unreferenced cache file. Check free disk space as well as the logical quota.
No process watches the queue automatically.

Run `cargo test --locked` and see the [transfer benchmark](benchmark.md)
for performance measurements and the migration decision.

See the [Roman tools guide](roman-tools.md) for the public organization inventory, viewing workflows and telemetry options.

## Troubleshooting the local quickstart

| Symptom | Check |
| --- | --- |
| Docker unavailable | Start Docker and check `docker compose version`. The quickstart needs Compose v2 with `up --wait`. |
| Assistant cannot find Skylog | Run `uv run --locked python scripts/check_local.py` from the checkout. If that succeeds, reprint the client config and verify the client can run Docker on its PATH. |
| Old tools after an update | Run setup again to update the environment and migrations. Restart the stdio client. |
| Search succeeds but a cutout fails | Verify the exact file set, staged local catalog, supported ASDF layout, label IDs and client timeout. S3-only catalogs cannot serve cutouts. |
| Unexpectedly empty ledger | Check which checkout and client configuration you used. The quickstart has a separate Compose project and cache. The standalone CLI uses SKYLOG_DATABASE_URL. |

The helper uses a random project ID stored alongside the password. Back up the ignored `.skylog/quickstart` directory and the database separately. Deleting the checkout can disconnect you from your Docker volume. Do not share the password, inspect logs publicly or commit local configuration. Run `uv run --locked python scripts/local.py stop` before moving the checkout. If you move it, recreate the Python environment and reprint the absolute client paths.

For multiple agents using one quickstart ledger, set a distinct `SKYLOG_AGENT` in each client's server environment. The default is `observer`. For a second independent ledger, use a separate checkout or a separate PostgreSQL database.

### Preview cache eviction

Use `list_requests` to choose up to 20 file sets, then call
`preview_cache_eviction` with `{"file_sets":["example-a","example-b"]}`.
The preview runs locally and records the usual audit outcome. It never deletes
files, changes a job, contacts S3 or releases quota.

Only `candidate` rows contribute to `candidate_bytes`. Each requires a staged
local file with matching URI, size and SHA-256. Multiple requests, a second
job referencing the same digest or URI, or multiple hard links protect a file
as `shared`. Unknown, non-staged, remote and unverified files contribute zero.
Duplicate names count once. Verification has a 64 MiB budget in input order.
A failed check may consume its full declared size. Try a smaller batch if the
budget is exhausted. A single larger file cannot qualify through this tool.

Review the snapshot with the operator. It covers one ledger and cannot see
other projects using the same cache or concurrent readers. Logical file sizes
may differ from disk space recovered. Keep the ledger and cache together.
There is no eviction command. Never remove a file while its job is staged.
