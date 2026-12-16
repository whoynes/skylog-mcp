# Survey a Roman field

Call `survey_region` to compare WFI imaging filters before requesting catalogs.
For example, this query estimates costs without allowing any new transfer budget.

```json
{
  "ra": 52.479167,
  "dec": -52.580556,
  "radius_arcmin": 1,
  "program": 1061,
  "filters": ["F106", "F158"],
  "dataset_category": "skycell",
  "budget_bytes": 0
}
```

Use ICRS degrees and a positive radius up to 30 arcminutes. Omit the program
to search across programs. Supply one to five WFI imaging filters. The default
category is stacked skycells. For individual exposures choose `detector`
and omit the byte budget. Compare the two categories in separate calls.

## Read the coverage

Each filter has a sample of up to 20 file sets, search IDs for all pages and
a count of duplicates removed by file set name. The query reads up to five
100-row pages per filter in file name order, plus a one-row probe for overflow.
The probe is recorded and excluded from coverage. Empty results are recorded.
A failed archive search rolls back the call. Truncation, stalled paging or
conflicting footprints make `complete` false. Narrow the region or program
before relying on the result. Even complete page sequences can change while
the archive is being updated.

`covered_fraction` counts sampled directions inside one or more footprints.
`overlap_fraction` counts directions inside at least two and is a subset of
coverage. `gap_fraction` counts directions outside every usable footprint.
`center_depth` counts distinct file sets covering the exact center. A stack
can share exposures with other stacks. Depth does not measure independent
visits, exposure time, sensitivity or valid pixels.

The estimator samples 1,024 directions in equal-area radial strata with
golden-angle spacing in azimuth. It tests spherical circles and convex polygons
with great-circle edges. Unsupported or missing shapes contribute to
`unknown_footprint_count`. Fractions then describe the usable subset only.
All unknown shapes give null fractions. Zero returned rows give zero observed
coverage. Small gaps can fall between samples. Example coordinates identify
sampled points, with no guarantee of the extent of a gap or overlap.

## Read the cost estimate

Omit `budget_bytes` to avoid product manifest requests. For a nonnegative
budget, up to 150 distinct skycells can be priced. The server queries public
MAST product metadata in batches of at most 25. It uses the same public
catalog filename, access, URI and size checks as the transfer worker.
It verifies up to 64 MiB of staged local files by size and SHA-256.
No product is downloaded, requested, deleted or reserved. Searches and the
usual tool audit are recorded in PostgreSQL.

- `known_transfer` includes selected pending jobs, including running
  reservations, and excludes verified staged hits. Unknown sizes make this
  a lower bound. Any unresolved or unverifiable product blocks eligibility.
- `additional_quota` subtracts selected reservations already included in
  global usage. The check includes global staged and reserved bytes.
  The product limit is the smaller of the configured limit and 32 MiB so
  both worker paths can accept the estimate.
- The disk check allows for all visible reservations. A Python work-once
  transaction may still appear queued until commit. Other queued jobs,
  concurrent writers and worker settings can change the available space.
  Keep extra room for temporary files and database growth.
- `eligible` describes the selected catalog costs at this instant. An empty
  filter or a coverage gap can coexist with an affordable selection. Check
  each filter before requesting data. Use `request_data` for individual jobs.
  For a whole skycell selection use the separate request below.

See [numerical checks](science-checks.md) for the reference implementations.

## Request a region

Only after reviewing the estimate and getting authority to queue work, call
`request_region` with the same cone, imaging filters and optional program.
Omit `dataset_category`. Supply a purpose and a nonnegative budget in bytes.

```json
{
  "ra": 52.479167,
  "dec": -52.580556,
  "radius_arcmin": 1,
  "program": 1061,
  "filters": ["F106", "F158"],
  "budget_bytes": 16777216,
  "purpose": "Compare coverage and source counts in overlapping tiles"
}
```

The server searches again, so compare the new search IDs and counts with the
preview. It checks the selected pending bytes including shared queued and
running reservations. Verified local hits cost zero. A budget of zero admits
only verified hits. A band with no rows can coexist with matches in another
band. The request covers the returned catalogs without guaranteeing coverage.

Read `plan.admitted` before assuming work was accepted. When false, inspect
`plan.blockers`. No new jobs, holds or retrieval requests were committed.
Search pages and the usual audit outcome may still be recorded. A busy queue
can be retried after the active worker finishes. A failed job needs operator
review. If a product changes size, investigate its revision before retrying.

When true, `plan.job_ids` contains the shared jobs. An agent request is recorded
for each selected file set, including existing jobs. Repeating the request adds
attribution without duplicating jobs or reservations. Only the operator runs
transfers. Check `cache_status` for `queued_reserved_bytes`, which is already
included in `reserved_bytes`. The plan reports costs immediately before admission.

### Operator settings

Use identical settings for the MCP process and workers. Stop older workers and
apply migrations with setup or `skylog init` before running the new code.
The desktop plugin uses its own setup and ledger.

| Setting | Default | Scope |
| --- | --- | --- |
| `SKYLOG_MAX_REGION_BYTES` | Catalog cache quota | Pending bytes per regional call, even if the agent supplies a larger budget |
| `SKYLOG_MIN_FREE_BYTES` | 0 | Space to leave free on the cache filesystem after pending writes |
| `SKYLOG_MAX_PRODUCT_BYTES` | 32 MiB | Per catalog, capped at 32 MiB for regional plans |
| `SKYLOG_CACHE_BYTES` | 256 MiB | Total staged and reserved catalog bytes per ledger |

These are local catalog checks. A per-call allowance does not cap cumulative
network traffic, retries, individual `request_data` calls, or image reads.
Set a disk floor that leaves room for other work. Filesystem checks cannot
prevent other applications from consuming space after the check. Regional
requests support the local cache only.

The server obtains product metadata before taking a transaction-scoped quota
lock. During admission a PostgreSQL EXCLUSIVE table lock permits ordinary
reads while preventing conflicting job changes. A busy queue returns
`queue_busy` without waiting on a worker. The server rechecks committed jobs
and capacity before recording requests and holds together. Use PostgreSQL's
default READ COMMITTED isolation so each recheck sees current committed rows.
See [locking](https://www.postgresql.org/docs/17/explicit-locking.html)
and [isolation](https://www.postgresql.org/docs/17/transaction-iso.html).

Both workers compare the fresh manifest size with the approved size before
starting a transfer. On success the hold becomes staged usage. A failed job
releases its hold and retains the approved byte count. An operator retry
must pass the same size and capacity checks again. A queued hold persists
until a worker processes the job. The eviction preview never releases it.
