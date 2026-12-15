# Skylog MCP

At 11, [Nancy Grace Roman](https://science.nasa.gov/mission/roman-space-telescope/who-is-nancy-grace-roman/) started an astronomy club with her classmates in Reno, Nevada. They learned the constellations together from a book. She went on to become NASA’s first Chief of Astronomy and helped make the Hubble Space Telescope possible.

**Skylog is a space club for the telescope that bears her name.** Ask an AI assistant to search the public Roman archive, zoom in on a pair of stars, or compare two exposures. Each search goes into a shared ledger so the next person can pick up where you left off.

[![Tests](https://github.com/whoynes/skylog-mcp/actions/workflows/test.yml/badge.svg?branch=main)](https://github.com/whoynes/skylog-mcp/actions/workflows/test.yml)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776ab)](pyproject.toml)
[![MCP stdio](https://img.shields.io/badge/MCP-stdio-087e75)](#connect-your-assistant)

[Quickstart](#quickstart) · [Tools](#tools) · [Worked example](research/h001/README.md) · [Operations](docs/operations.md) · [Contributing](CONTRIBUTING.md)

![Roman WFI Galactic bulge field with a 35 by 35 pixel inset around catalog labels 1771 and 2176](docs/assets/bulge.png)

*Roman program 1054, retrieved from [MAST](https://mast.stsci.edu/). The inset enlarges two detections. Their physical relationship is unknown. [Image provenance](docs/bulge.md)*

<!-- Demo video goes here. Keep the still and the text walkthrough accessible. -->

## Try a real result

Why did two exposures of the same field yield different source counts? Replay the saved measurements with Python 3.11+ and no other dependencies.

```sh
git clone https://github.com/whoynes/skylog-mcp.git
cd skylog-mcp
python3 examples/replay.py
```

The higher-motion exposure had **26.8% fewer detections** in the detector interior. At detection significance ≥10 it had **45.9% more**. The reversal is why the [investigation](research/h001/README.md) reports both cuts and leaves the cause open.

## Quickstart

**Using Codex locally?** [Install the Skylog desktop plugin](docs/plugin.md) to get the research skill and all ten tools without editing client configuration. The plugin requires Git, uv, Docker Compose and a recent Codex CLI. If you already have a working Skylog MCP connection, keep it to continue using the same ledger.

### Standalone MCP server

Skylog runs locally over [Model Context Protocol](https://modelcontextprotocol.io/) stdio. Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and [Docker with Compose v2](https://docs.docker.com/compose/install/). From the cloned repository, run

```sh
uv run --locked python scripts/local.py setup
uv run --locked python scripts/check_local.py
```

Expect **Connected to Skylog. Ledger readable. 10 tools available.** Setup starts PostgreSQL 17 on a random loopback port, generates a local password, applies migrations and prints client configuration. Your existing database stays separate. No model API key or AWS account is required by Skylog.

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
3. Ask your assistant to run a small search.

> Use Skylog to search Roman program 1054, detector WFI01, filter F146. Return two observations. Compare guide mode, truncation and exposure time. Give me the search ID and file set names. Leave the transfer queue unchanged.

For a complete walk-through, [inspect a pair of sources](docs/bulge.md).

### Research skill

In a trusted checkout, Codex can discover [`$skylog-research`](src/skylog/skills/skylog-research/SKILL.md) through `.agents/skills`. Other MCP clients can request the `investigate` prompt or read `skill://skylog-research/SKILL.md`. The original `skylog://skills/skylog-research` resource remains available. These are ordinary resources. This release does not advertise `skills/list` or `skills/get` from the [MCP Skills extension](https://modelcontextprotocol.io/extensions/skills/overview).

### Control downloads

Archive searches retrieve metadata. Agents can queue catalogs. Inspect `list_requests` first, then run this command once per job you want to process. It takes the **oldest queued job**.

```sh
uv run --locked python scripts/local.py cli work-once
```

The default catalog limit is 32 MiB per product and 256 MiB total. **Image calls fetch pixels directly** and may transfer up to 73 MB per cold read, outside the catalog quota. A server process reuses its most recent science plane.

Stop the local database with `uv run --locked python scripts/local.py stop`. Run setup again to resume. Keep the ignored `.skylog/quickstart` directory and Docker volume together. [Storage, backups and the optional Rust worker](docs/operations.md#storage-and-recovery)

## Tools

| Tool | What your assistant can do |
| --- | --- |
| `search_archive` | Search public Roman WFI observations and record returned metadata. |
| `read_ledger` | Read recent searches and shared notes. |
| `write_ledger` | Append a finding, caveat or follow-up linked to a search. |
| `request_data` | Queue a catalog and reuse existing jobs for the same file set. |
| `list_requests` | Check requests, job IDs and transfer status. |
| `query_data` | Summarize metadata or sample a staged local catalog with DuckDB. |
| `roman_filter` | Look up detector-specific band edges and modeled effective area. |
| `measure_motion` | Measure attitude scatter from five public telemetry channels. |
| `compare_catalogs` | Compare two staged catalogs across detector regions and selection cuts. |
| `roman_cutout` | Inspect calibrated pixels around one or two catalog labels. |

## Research and development

- [Roman sources and licenses](src/skylog/upstream/NOTICE.md) · [Upstream project guide](docs/roman-tools.md)
- [Reproduce H-001](research/h001/README.md) · [Transfer benchmarks](docs/benchmark.md)
- [Contributing](CONTRIBUTING.md) · [Report a bug or propose a study](https://github.com/whoynes/skylog-mcp/issues/new/choose) · [Security](SECURITY.md)

Skylog is an independent, experimental project. NASA and STScI do not maintain it. Scientific results require independent validation.

## License

Skylog's original code is [MIT licensed](LICENSE). Bundled third-party code and reference data retain their [upstream terms](src/skylog/upstream/NOTICE.md). Credit the original archive when using Roman observations.
