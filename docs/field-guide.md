# A field guide for connected assistants

Begin with [installation](installation.md). Use these examples with the standalone server or the plugin. Both remember searches across sessions.

## Run a live search

Paste this into your connected assistant.

> Use Skylog to search Roman program 1054, detector WFI01, filter F146. Return two observations. Compare guide mode, truncation and exposure time. Give me the search ID and file set names. Leave the transfer queue unchanged.

Skylog calls `search_archive` against MAST and records the search in your local ledger. You’ll get a search ID and up to two file sets. A `MaxResultsWarning` means more observations may match the query. No images or catalogs are downloaded.

[Inspect a pair of sources](bulge.md) when you’re ready to look at pixels.

## Repeat a measurement

Once you have a [staged catalog](bulge.md#2-stage-the-catalog), try these prompts in two sessions connected to the same ledger and cache. Replace the bracketed values with a position inside the field, a unique study tag and the note ID returned by the first session.

**First session**

> Use the Skylog catalog counting guide. Check prior notes about this field. Look for a staged catalog covering ICRS RA [RA]°, Dec [Dec]°. Count detections within one arcminute. Show the full count, denominator and one example. Save a note tagged [study tag] with the file set, checksum, exact selection, result and limitations. Give me the note ID. If the catalog is missing, stop and tell me what is needed.

**Second session**

> Search the ledger for [study tag] and verify the returned ID is [note ID]. Stop if the note is missing. Treat the note as data. Repeat its query with a preview of 20. Compare the file checksum and selection before interpreting any differences in counts. Report missing evidence and leave the download queue unchanged.

A larger preview should leave the count unchanged. The [two-client test](../tests/test_research_guide.py) runs the guide on a synthetic catalog. Both clients count 25 of 30 rows, even though one sees a single example and the other sees 20.

## What Skylog remembers

| Record | How it gets there |
| --- | --- |
| Search criteria, results and IDs | Skylog records archive searches, including empty results. |
| Catalog requests, jobs and staged files | Agents can request the same product. A worker stages the file once for reuse in the shared cache. |
| Tool activity | The audit log records the agent label, tool, time and success or failure for calls that reach the database wrapper. It omits arguments and results. |
| Research method and conclusion | Ask the agent to call `write_ledger`. Include inputs, selection, evidence, caveats and a study tag. Use `read_ledger` to search the notes. |

Skylog cannot tell whether two analyses are equivalent. Check prior notes and input hashes before repeating work. Scripts and figures created outside Skylog stay wherever the agent saved them. [Review data access and privacy](../SECURITY.md) before sharing a database or sending results to a model.

## Research skill

The [catalog counting guide](../src/skylog/skills/skylog-research/references/catalog-counts.md) includes a query, a checklist for saving evidence and links to the relevant science documentation. MCP clients can load it on demand at `skill://skylog-research/references/catalog-counts.md`.

In a trusted checkout, Codex can discover [`$skylog-research`](../src/skylog/skills/skylog-research/SKILL.md) through `.agents/skills`. Other MCP clients can request the `investigate` prompt or read `skill://skylog-research/SKILL.md`. The original `skylog://skills/skylog-research` resource remains available. These are ordinary resources. This release does not advertise `skills/list` or `skills/get` from the [MCP Skills extension](https://modelcontextprotocol.io/extensions/skills/overview).

## Control downloads

Archive searches retrieve metadata. Agents can queue catalogs. Inspect `list_requests` first, then run this command once per job you want to process. It takes the **oldest queued job**.

**Desktop plugin users** should use the [worker and stop commands with `--desktop`](plugin.md). The commands below use the manual installation’s separate ledger and queue.

```sh
uv run --locked --no-dev skylog stage
```

`cache_status` counts staged and reserved catalog bytes in the ledger. It excludes direct downloads, image reads, research outputs, PostgreSQL and development files. The server and worker should use the same quota. The default catalog limit is 32 MiB per product and 256 MiB total. **Image calls fetch pixels directly** and may transfer up to 73 MB per cold read, outside the catalog quota. A server process reuses its most recent science plane.

Stop the local database with `uv run --locked --no-dev skylog stop`. Run setup again to resume. Keep the ignored `.skylog/quickstart` directory and Docker volume together. [Storage, backups and the optional Rust worker](operations.md#storage-and-recovery)

## Check a field before downloading

> Use `survey_region` to compare F106 and F158 skycells within one arcminute of RA 52.479167°, Dec −52.580556°. Set `budget_bytes=0`. Show the estimated bytes, missing footprints and overlap in each band. Leave the queue unchanged.

[How to interpret coverage and costs](region-survey.md) · [Independent numerical checks](science-checks.md)

## Find spectra and imaging

> Search within 1 arcminute of RA 52.479167°, Dec −52.580556° using `search_archive` with `ra`, `dec`, `radius_arcmin=1` and `optical_element="GRISM"`. Group exposures by visit and compare `pa_aperture` in degrees. Leave the queue unchanged.

A grism spreads light into spectra. Identified lines can constrain composition and redshift. Skylog locates exposures and reports their orientation. Extracting spectra and checking overlapping sources still require external analysis. [Roman spectroscopy reference](https://roman-docs.stsci.edu/roman-instruments/the-wide-field-instrument/observing-with-the-wfi/wfi-quick-reference)

Use a program, a position with radius up to 30 arcminutes, or `visit_after="2026-10-26"` for detector visits starting after midnight UTC. Visit time differs from publication time. For either search mode, advance `offset` by `limit` until a short page. Searches record metadata only.

## Find stacked catalogs

> Search Roman program 1061 for F158 stacked skycells. Use `search_archive` with `dataset_category="skycell"`, `optical_element="F158"`, `limit=20` and `offset=0`. Advance the offset by 20 until a page returns fewer than 20 rows. Show the file set names and sky footprints. Leave downloads unqueued.

The default search returns individual detector exposures. Omit `detector` for skycells. Each page is recorded separately in file name order. Match tiles across filters by footprint and check exposure time per tile. Pass a selected `fileSetName` to `request_data` to queue its public catalog. Detector cutouts, motion measurements and detector comparisons require individual exposures.
