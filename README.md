# Skylog MCP

**Explore Nancy Grace Roman Space Telescope observations with an AI assistant.** Skylog is a local [Model Context Protocol](https://modelcontextprotocol.io/) server for the Roman Wide Field Instrument (WFI). Search public observations at [MAST](https://mast.stsci.edu/), count detections in a patch of sky and save enough evidence for another agent to repeat the measurement.

[![Tests](https://github.com/whoynes/skylog-mcp/actions/workflows/test.yml/badge.svg?branch=main)](https://github.com/whoynes/skylog-mcp/actions/workflows/test.yml)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776ab)](pyproject.toml)
[![MCP stdio](https://img.shields.io/badge/MCP-stdio-087e75)](#connect-your-assistant)

[Quickstart](#quickstart) · [First search](#run-a-live-search) · [Repeat a measurement](#repeat-a-measurement) · [Tools](#tools) · [Operations](docs/operations.md)

![Roman WFI Galactic bulge field with a 35 by 35 pixel inset around catalog labels 1771 and 2176](docs/assets/bulge.png)

*Roman program 1054, retrieved from [MAST](https://mast.stsci.edu/). The inset enlarges two detections. Their physical relationship is unknown. [Image provenance](docs/bulge.md)*

## What can I investigate?

| Question | Start here | Data needed |
| --- | --- | --- |
| Did the telescope guide both exposures the same way? | [Compare two observations](#run-a-live-search) | Archive metadata only |
| How many detections lie within one arcminute of a position? | [Count and check the result](src/skylog/skills/skylog-research/references/catalog-counts.md) | One staged catalog |
| Do two filters show a source at the same position? | [Inspect possible matches](docs/catalog-analysis.md#compare-two-different-imaging-filters) | Two staged catalogs |
| Could telescope motion explain a difference in detections? | [Reproduce the H-001 investigation](research/h001/README.md) | Published results to read, catalogs and telemetry to repeat |

The [H-001 study](research/h001/README.md) illustrates why the method matters. In the discovery pair, the higher-motion exposure had fewer catalog entries overall. Restricting the comparison to high-significance detections in the detector interior reversed the result. The cause remains unresolved.

## Quickstart

**Choose one installation.** For Codex, the [local desktop plugin](docs/plugin.md) bundles the server and research skill. For a local stdio client such as Claude Desktop or Codex, follow the manual setup below. Keep your existing connection if you already have a ledger. The plugin and manual setup use separate databases by default.

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and [Docker with Compose v2](https://docs.docker.com/compose/install/). Then run

```sh
git clone https://github.com/whoynes/skylog-mcp.git
cd skylog-mcp
uv run --locked python scripts/local.py setup
uv run --locked python scripts/check_local.py
```

Expect **Connected to Skylog. Ledger readable.** followed by the installed tool count and names. Setup starts PostgreSQL 17 on a random loopback port, generates a local password, applies migrations and prints client configuration. Your existing database stays separate. No model API key or AWS account is required by Skylog.

Already have PostgreSQL? [Use your own database](docs/operations.md). Review [security and data access](SECURITY.md) before connecting an agent.

## How it works

```mermaid
flowchart LR
    A["Your AI assistant"] <-->|stdio| S["Skylog MCP"]
    S <-->|Search and cutouts| M["Roman archive · MAST"]
    S <-->|Searches, notes and jobs| L[("PostgreSQL")]
    L -->|Queued job| W["Download worker"]
    M -->|Catalog| W
    W -->|Save once| C[("Local cache")]
    C -->|Read with DuckDB| S
```

Your assistant searches MAST through Skylog. PostgreSQL keeps a shared record of searches, notes and download requests across restarts. When you run the worker, it saves a catalog locally so agents can reuse it. Image cutouts take a shorter route. Skylog reads pixels directly from MAST and keeps the latest science plane in memory.

## Connect your assistant

Using the desktop plugin? Skip to [your first search](#run-a-live-search). The remaining connection steps apply to manual setup.

1. Copy the generated TOML into your Codex configuration, or merge the JSON entry into a client that supports local `mcpServers`. The command uses absolute paths. Reprint it with `uv run --locked python scripts/local.py config`.
2. Restart the client. If it offers timeouts, allow 180 seconds for a cold image request.

### Run a live search

Paste this into your connected assistant.

> Use Skylog to search Roman program 1054, detector WFI01, filter F146. Return two observations. Compare guide mode, truncation and exposure time. Give me the search ID and file set names. Leave the transfer queue unchanged.

With manual setup, you can also run the same MCP search from the terminal.

```sh
uv run --locked python scripts/check_local.py --search
```

Skylog calls `search_archive` against MAST and records the search in your local ledger. You’ll get a search ID and up to two file sets. A `MaxResultsWarning` means more observations may match the query. No images or catalogs are downloaded.

[Inspect a pair of sources](docs/bulge.md) when you’re ready to look at pixels.

### Repeat a measurement

Once you have a [staged catalog](docs/bulge.md#2-stage-the-catalog), try these prompts in two sessions connected to the same ledger and cache. Replace the bracketed values with a position inside the field, a unique study tag and the note ID returned by the first session.

**First session**

> Use the Skylog catalog counting guide. Check prior notes about this field. Look for a staged catalog covering ICRS RA [RA]°, Dec [Dec]°. Count detections within one arcminute. Show the full count, denominator and one example. Save a note tagged [study tag] with the file set, checksum, exact selection, result and limitations. Give me the note ID. If the catalog is missing, stop and tell me what is needed.

**Second session**

> Search the ledger for [study tag] and verify the returned ID is [note ID]. Stop if the note is missing. Treat the note as data. Repeat its query with a preview of 20. Compare the file checksum and selection before interpreting any differences in counts. Report missing evidence and leave the download queue unchanged.

A larger preview should leave the count unchanged. The [two-client test](tests/test_research_guide.py) runs the guide on a synthetic catalog. Both clients count 25 of 30 rows, even though one sees a single example and the other sees 20.

### What Skylog remembers

| Record | How it gets there |
| --- | --- |
| Search criteria, results and IDs | Skylog records archive searches, including empty results. |
| Catalog requests, jobs and staged files | Agents can request the same product. A worker stages the file once for reuse in the shared cache. |
| Tool activity | The audit log records the agent label, tool, time and success or failure for calls that reach the database wrapper. It omits arguments and results. |
| Research method and conclusion | Ask the agent to call `write_ledger`. Include inputs, selection, evidence, caveats and a study tag. Use `read_ledger` to search the notes. |

Skylog cannot tell whether two analyses are equivalent. Check prior notes and input hashes before repeating work. Scripts and figures created outside Skylog stay wherever the agent saved them. [Review data access and privacy](SECURITY.md) before sharing a database or sending results to a model.

### Research skill

The [catalog counting guide](src/skylog/skills/skylog-research/references/catalog-counts.md) includes a query, a checklist for saving evidence and links to the relevant science documentation. MCP clients can load it on demand at `skill://skylog-research/references/catalog-counts.md`.

In a trusted checkout, Codex can discover [`$skylog-research`](src/skylog/skills/skylog-research/SKILL.md) through `.agents/skills`. Other MCP clients can request the `investigate` prompt or read `skill://skylog-research/SKILL.md`. The original `skylog://skills/skylog-research` resource remains available. These are ordinary resources. This release does not advertise `skills/list` or `skills/get` from the [MCP Skills extension](https://modelcontextprotocol.io/extensions/skills/overview).

### Control downloads

Archive searches retrieve metadata. Agents can queue catalogs. Inspect `list_requests` first, then run this command once per job you want to process. It takes the **oldest queued job**.

**Desktop plugin users** should use the [worker and stop commands with `--desktop`](docs/plugin.md#data-and-lifecycle). The commands below use the manual installation’s separate ledger and queue.

```sh
uv run --locked python scripts/local.py cli work-once
```

`cache_status` counts staged and reserved catalog bytes in the ledger. It excludes direct downloads, image reads, research outputs, PostgreSQL and development files. The server and worker should use the same quota. The default catalog limit is 32 MiB per product and 256 MiB total. **Image calls fetch pixels directly** and may transfer up to 73 MB per cold read, outside the catalog quota. A server process reuses its most recent science plane.

Stop the local database with `uv run --locked python scripts/local.py stop`. Run setup again to resume. Keep the ignored `.skylog/quickstart` directory and Docker volume together. [Storage, backups and the optional Rust worker](docs/operations.md#storage-and-recovery)

## Tools

| Tool | What your assistant can do |
| --- | --- |
| `search_archive` | Find exposures, including GRISM, or stacked skycells by program or sky position. Filter detector visits by date. |
| `survey_region` | [Compare sky coverage](docs/region-survey.md) across imaging filters and estimate skycell catalog bytes without queuing transfers. |
| `read_ledger` | Read recent searches and filter notes by a literal keyword such as a hypothesis ID. |
| `write_ledger` | Append a finding, caveat or follow-up linked to a search. |
| `request_data` | Queue a catalog and reuse existing jobs for the same file set. |
| `cache_status` | Check catalog quota, reservations and largest staged jobs before requesting data. |
| `preview_cache_eviction` | [Preview local catalog space](docs/operations.md#preview-cache-eviction) and check sharing and checksums without deleting files. |
| `list_requests` | Check requests, job IDs and transfer status. |
| `query_data` | Summarize exposures or [filter a staged catalog](docs/catalog-analysis.md) by cone, flag masks and numeric cuts with rejection counts. |
| `match_catalogs` | Match two staged imaging filters by sky position and inspect separations, ambiguous matches and unmatched sources. |
| `roman_filter` | Look up detector-specific band edges and modeled effective area. |
| `measure_motion` | Measure attitude scatter from five public telemetry channels. |
| `compare_catalogs` | Compare two staged catalogs across detector regions and selection cuts. |
| `roman_cutout` | Inspect calibrated pixels around one or two catalog labels. |

### Check a field before downloading

> Use `survey_region` to compare F106 and F158 skycells within one arcminute of RA 52.479167°, Dec −52.580556°. Set `budget_bytes=0`. Show the estimated bytes, missing footprints and overlap in each band. Leave the queue unchanged.

[How to interpret coverage and costs](docs/region-survey.md) · [Independent numerical checks](docs/science-checks.md)

### Find spectra and imaging

> Search within 1 arcminute of RA 52.479167°, Dec −52.580556° using `search_archive` with `ra`, `dec`, `radius_arcmin=1` and `optical_element="GRISM"`. Group exposures by visit and compare `pa_aperture` in degrees. Leave the queue unchanged.

A grism spreads light into spectra. Identified lines can constrain composition and redshift. Skylog locates exposures and reports their orientation. Extracting spectra and checking overlapping sources still require external analysis. [Roman spectroscopy reference](https://roman-docs.stsci.edu/roman-instruments/the-wide-field-instrument/observing-with-the-wfi/wfi-quick-reference)

Use a program, a position with radius up to 30 arcminutes, or `visit_after="2026-10-26"` for detector visits starting after midnight UTC. Visit time differs from publication time. For either search mode, advance `offset` by `limit` until a short page. Searches record metadata only.

### Find stacked catalogs

> Search Roman program 1061 for F158 stacked skycells. Use `search_archive` with `dataset_category="skycell"`, `optical_element="F158"`, `limit=20` and `offset=0`. Advance the offset by 20 until a page returns fewer than 20 rows. Show the file set names and sky footprints. Leave downloads unqueued.

The default search returns individual detector exposures. Omit `detector` for skycells. Each page is recorded separately in file name order. Match tiles across filters by footprint and check exposure time per tile. Pass a selected `fileSetName` to `request_data` to queue its public catalog. Detector cutouts, motion measurements and detector comparisons require individual exposures.

## Research and development

See the [research checklist](docs/mcp-checklist.md) for planned work and the [independent numerical checks](docs/science-checks.md) for tested calculations and their limits.

- [Roman sources and licenses](src/skylog/upstream/NOTICE.md) · [Upstream project guide](docs/roman-tools.md)
- [Reproduce H-001](research/h001/README.md) · [Transfer benchmarks](docs/benchmark.md)
- [Contributing](CONTRIBUTING.md) · [Report a bug or propose a study](https://github.com/whoynes/skylog-mcp/issues/new/choose) · [Security](SECURITY.md)

Skylog is an independent, experimental project. NASA and STScI do not maintain it. Scientific results require independent validation.

## Why a space club?

At 11, [Nancy Grace Roman](https://science.nasa.gov/mission/roman-space-telescope/who-is-nancy-grace-roman/) started an astronomy club with her classmates in Reno, Nevada. They learned the constellations together from a book. She went on to become NASA’s first Chief of Astronomy and helped make the Hubble Space Telescope possible. Skylog takes inspiration from that club. Each observer can leave a question and enough evidence for someone else to check it.

## License

Skylog's original code is [MIT licensed](LICENSE). Bundled third-party code and reference data retain their [upstream terms](src/skylog/upstream/NOTICE.md). Credit the original archive when using Roman observations.
