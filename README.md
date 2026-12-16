# Skylog MCP

At 11, [Nancy Grace Roman](https://science.nasa.gov/mission/roman-space-telescope/who-is-nancy-grace-roman/) started an astronomy club with her classmates in Reno, Nevada. They learned the constellations together from a book. She went on to become NASA’s first Chief of Astronomy and helped make the Hubble Space Telescope possible.

**Skylog is a space club for the telescope that bears her name.** Ask an AI assistant to search the public Roman archive, zoom in on a pair of stars, or compare two exposures. Each search goes into a shared ledger so the next person can pick up where you left off.

**Using Codex?** [Install the local desktop plugin](docs/plugin.md) for the research skill and the MCP tools without editing client configuration. Already connected to Skylog? Keep your existing setup to use the same ledger.

[![Tests](https://github.com/whoynes/skylog-mcp/actions/workflows/test.yml/badge.svg?branch=main)](https://github.com/whoynes/skylog-mcp/actions/workflows/test.yml)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776ab)](pyproject.toml)
[![MCP stdio](https://img.shields.io/badge/MCP-stdio-087e75)](#connect-your-assistant)

[Quickstart](#quickstart) · [Tools](#tools) · [First search](#run-a-live-search) · [Operations](docs/operations.md) · [Contributing](CONTRIBUTING.md)

![Roman WFI Galactic bulge field with a 35 by 35 pixel inset around catalog labels 1771 and 2176](docs/assets/bulge.png)

*Roman program 1054, retrieved from [MAST](https://mast.stsci.edu/). The inset enlarges two detections. Their physical relationship is unknown. [Image provenance](docs/bulge.md)*

<!-- Demo video goes here. Keep the still and the text walkthrough accessible. -->

## Quickstart

Skylog runs locally over [Model Context Protocol](https://modelcontextprotocol.io/) stdio. Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and [Docker with Compose v2](https://docs.docker.com/compose/install/). Then run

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

1. Copy the generated TOML into your Codex configuration, or merge the JSON entry into a client that supports local `mcpServers`. The command uses absolute paths. Reprint it with `uv run --locked python scripts/local.py config`.
2. Restart the client. If it offers timeouts, allow 180 seconds for a cold image request.

### Run a live search

Paste this into your connected assistant.

> Use Skylog to search Roman program 1054, detector WFI01, filter F146. Return two observations. Compare guide mode, truncation and exposure time. Give me the search ID and file set names. Leave the transfer queue unchanged.

Or run the same MCP search from the terminal.

```sh
uv run --locked python scripts/check_local.py --search
```

Skylog calls `search_archive` against MAST and records the search in your local ledger. You’ll get a search ID and up to two file sets. A `MaxResultsWarning` means more observations may match the query. No images or catalogs are downloaded.

[Inspect a pair of sources](docs/bulge.md) when you’re ready to look at pixels.

### Research skill

In a trusted checkout, Codex can discover [`$skylog-research`](src/skylog/skills/skylog-research/SKILL.md) through `.agents/skills`. Other MCP clients can request the `investigate` prompt or read `skill://skylog-research/SKILL.md`. The original `skylog://skills/skylog-research` resource remains available. These are ordinary resources. This release does not advertise `skills/list` or `skills/get` from the [MCP Skills extension](https://modelcontextprotocol.io/extensions/skills/overview).

### Control downloads

Archive searches retrieve metadata. Agents can queue catalogs. After updating, run setup again to apply migrations and restart all workers. Inspect `list_requests` first, then run this command once per job you want to process. It takes the **oldest queued job**.

```sh
uv run --locked python scripts/local.py cli work-once
```

`cache_status` counts staged and reserved catalog bytes in the ledger. It excludes direct downloads, image reads, research outputs, PostgreSQL and development files. Use the same quota on the server and workers. Regional requests reserve quota before staging. Operators can set `SKYLOG_MAX_REGION_BYTES` per request and `SKYLOG_MIN_FREE_BYTES` for disk headroom. The default catalog limit is 32 MiB per product and 256 MiB total. **Image calls fetch pixels directly** and may transfer up to 73 MB per cold read, outside the catalog quota. A server process reuses its most recent science plane.

Stop the local database with `uv run --locked python scripts/local.py stop`. Run setup again to resume. Keep the ignored `.skylog/quickstart` directory and Docker volume together. [Storage, backups and the optional Rust worker](docs/operations.md#storage-and-recovery)

## Tools

| Tool | What your assistant can do |
| --- | --- |
| `search_archive` | Find exposures, including GRISM, or stacked skycells by program or sky position. Filter detector visits by date. |
| `survey_region` | [Compare sky coverage](docs/region-survey.md) across imaging filters and estimate skycell catalog bytes without queuing transfers. |
| `read_ledger` | Read recent searches and filter notes by a literal keyword such as a hypothesis ID. |
| `write_ledger` | Append a finding, caveat or follow-up linked to a search. |
| `request_data` | Queue a catalog and reuse existing jobs for the same file set. |
| `request_region` | [Request a skycell region](docs/region-survey.md) with a byte limit. Reserve quota for the complete selection or queue nothing. |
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

[Research checklist](docs/mcp-checklist.md)

- [Roman sources and licenses](src/skylog/upstream/NOTICE.md) · [Upstream project guide](docs/roman-tools.md)
- [Reproduce H-001](research/h001/README.md) · [Transfer benchmarks](docs/benchmark.md)
- [Contributing](CONTRIBUTING.md) · [Report a bug or propose a study](https://github.com/whoynes/skylog-mcp/issues/new/choose) · [Security](SECURITY.md)

Skylog is an independent, experimental project. NASA and STScI do not maintain it. Scientific results require independent validation.

## License

Skylog's original code is [MIT licensed](LICENSE). Bundled third-party code and reference data retain their [upstream terms](src/skylog/upstream/NOTICE.md). Credit the original archive when using Roman observations.
