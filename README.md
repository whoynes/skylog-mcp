# Skylog

A shared notebook for Roman Space Telescope searches. Skylog queries the public
MAST archive, records the search and each matching detector dataset in PostgreSQL,
and prints JSON. This first release has a CLI. MCP, image retrieval and cloud
storage are future work.

[See two real Roman results](examples/roman-1054.json) from program 1054,
detector WFI01, filter F146. The sample contains exposure times, archive IDs
and sky footprints. The request ID belongs to the disposable test database.
These commissioning observations are metadata matches, not scientific findings.

## First search

Use uv, Python 3.11+ (tested on 3.13), and a dedicated PostgreSQL 17 database.
For a local database with Docker, run the following from the repository root.
The example password is for loopback-only development. The named volume retains
the ledger across container restarts.

```sh
uv sync --locked
docker run -d --name skylog-db -p 127.0.0.1:55432:5432 \
  -v skylog-data:/var/lib/postgresql/data \
  -e POSTGRES_DB=skylog -e POSTGRES_PASSWORD=local_dev postgres:17-alpine
export SKYLOG_DATABASE_URL=postgresql://postgres:local_dev@127.0.0.1:55432/skylog
until docker exec skylog-db pg_isready -U postgres -d skylog; do sleep 1; done
uv run skylog init
uv run skylog search --agent observer --program 1054 --detector WFI01 --filter F146 --limit 2
uv run skylog history --limit 1
```

Use `docker stop skylog-db` and `docker start skylog-db` between sessions.
With an existing database, set SKYLOG_DATABASE_URL yourself and skip Docker.
Run init once per database. It is safe to repeat on the same schema.

## What gets recorded

- Search requires a positive program ID and a self-reported agent label.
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

## Verify

```sh
uv run ruff check
uv run pytest -q
```

Set SKYLOG_TEST_DATABASE_URL to a disposable PostgreSQL database to include
the three integration tests. Each creates and removes a unique schema. CI uses
a fresh PostgreSQL service. Tests use synthetic archive responses and make
no MAST calls. The first-search example above is the live smoke test.
