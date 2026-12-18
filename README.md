# Skylog

**Explore the universe with your AI assistant.** Search public observations from NASA’s Nancy Grace Roman Space Telescope, look at real images and keep a record of what you find.

> [!IMPORTANT]
> Skylog is an independent, experimental project. NASA and STScI do not maintain or endorse it. Roman commissioning images can contain detector artifacts and calibration errors. A flagged shape is a lead to investigate. Check the evidence before claiming a discovery. [Scientific limits](docs/limitations.md)

[Explore the gallery](docs/research/README.md) · [Install](#quickstart) · [Try a question](#run-a-live-search) · [Documentation](docs/README.md)

## It started with an astronomy club

When [Nancy Grace Roman](https://science.nasa.gov/mission/roman-space-telescope/who-is-nancy-grace-roman/) was eleven, she organized a club with her classmates in Reno, Nevada. They used a book to learn the constellations together. She went on to become NASA’s first Chief of Astronomy and helped make the Hubble Space Telescope possible.

Imagine what that club could have done with a space telescope’s archive. Here’s a question to start with. **Can you find the thin blue arc below the bright galaxies?**

[![A slender blue arc curls around two golden galaxies in the Roman view of ACT-CL J0330−5227.](docs/assets/act.jpg)](docs/research/act-cl0330.md)

*ACT-CL J0330−5227, a patch of sky about 45 arcseconds across. A massive cluster bends light from more distant galaxies. [Follow two bright knots through three views of one galaxy](docs/research/act-cl0330.md). Skylog color composite from NASA Roman WFI program 1061 via MAST/STScI. [Image credits](docs/research/credits.md)*

## What can I explore?

| Start with a question | Try it |
| --- | --- |
| Has Roman looked at this part of the sky? | [Compare filters and coverage before downloading](docs/region-survey.md) |
| Why did the number of stars change between observations? | [Investigate a Galactic bulge field](docs/research/galactic-bulge.md) |
| Are these two bright spots separate detections? | [Inspect a cutout from the telescope](docs/bulge.md) |
| Could that faint streak be an arc? | [Compare an observation with marked candidates](docs/research/north-field.md) |
| Can someone else repeat my count? | [Save a measurement and revisit it in another session](docs/field-guide.md#repeat-a-measurement) |

Skylog runs locally. Your assistant uses the Model Context Protocol (MCP) to search [MAST](https://mast.stsci.edu/), inspect observations and share notes across sessions. A separate local image workflow measures bright features and marks elongated shapes for closer inspection. The gallery explains where past investigations used additional scientific software.

## Quickstart

**Just looking?** Browse the [five case studies](docs/research/README.md) or give your coding agent the [research guide](src/skylog/skills/skylog-research/SKILL.md). No installation needed.

To connect an assistant, download this repository using **Code → Download ZIP**, extract it to a permanent folder, then open a terminal there. Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and start [Docker with Compose v2](https://docs.docker.com/compose/install/). Choose **one** route. The two installations have separate research histories.

| Connection | Run once from the source folder |
| --- | --- |
| [Codex local plugin](docs/plugin.md) · requires Codex CLI | `uv run --locked --no-dev skylog plugin install` |
| [Standalone MCP](docs/installation.md) · Claude Desktop, Codex or another local client | `uv run --locked --no-dev skylog setup` |

For the plugin, open a new session. For standalone MCP, add the configuration that setup prints and restart your client. Skylog checks the connection during setup. No separate model key or AWS account is needed. [Already connected or stuck?](docs/troubleshooting.md)

### Run a live search

Paste this into your assistant.

> Use Skylog to find two Roman observations from program 1054, detector WFI01, filter F146. How long was each exposure, and how did the telescope stay pointed? Give me the search ID and file names. Leave the download queue alone.

The search saves metadata locally. Staging a catalog takes a separate action. An image request can transfer up to 73 MB directly. [Storage and privacy](SECURITY.md) · [More prompts](docs/field-guide.md)

### Try image analysis without Docker

With uv and the source folder, run `uv run --locked --no-dev skylog science demo`. For the plugin, add `--desktop` after `demo`. Open `observed.png` and `residual.png` in the printed directory. The demo contains three **synthetic** sources, including an oval that looks interesting even though there is no lens. [Analyze your own FITS images](docs/studies.md)

**Try the arc screen.** Run `uv run --locked --no-dev skylog science demo --arc` (add `--desktop` for the plugin). Ask your assistant to compare the curved and straight features in `synthetic-arc` and show both clean and marked close-ups. The field contains no lens. [See what the same screen found in a real cluster](docs/research/act-cl0330.md#what-skylog-can-find).

## Tools

<details>
<summary>14 archive and research tools</summary>

| Tool | What your assistant can do |
| --- | --- |
| `search_archive` | Find detector exposures, GRISM observations and stacked skycells. |
| `survey_region` | Compare footprints and estimate catalog costs. |
| `read_ledger` | List recent searches and filter notes by keyword. |
| `write_ledger` | Append a finding with an optional search or local study reference. |
| `request_data` | Queue an available catalog. |
| `cache_status` | Review catalog storage and reservations. |
| `preview_cache_eviction` | Preview space that could be recovered without deleting files. |
| `list_requests` | Check the transfer queue. |
| `query_data` | Count detections and inspect a sample. |
| `match_catalogs` | Compare detections between filters. |
| `roman_filter` | Inspect modeled filter response. |
| `measure_motion` | Measure pointing scatter from spacecraft telemetry. |
| `compare_catalogs` | Compare staged catalogs across detector regions and selection cuts. |
| `roman_cutout` | Inspect calibrated pixels around catalog labels. |

</details>

<details>
<summary>7 local imaging tools in managed installs and configured study folders</summary>

| Tool | What your assistant can do |
| --- | --- |
| `science_status` | List approved datasets or find curved groups and limitations in a result. |
| `science_plan` | Check the approved sky region, inputs and storage. |
| `science_run` | Analyze a pinned local dataset or reuse its result. |
| `science_candidates` | Browse measured peaks and shape flags. |
| `science_inspect` | Inspect one peak or a sequence of peaks along a curve. |
| `science_artifact` | Show a field, zoom in or mark peaks and curved groups. |
| `science_compare_positions` | Compare a completed run with reference coordinates and report misses. |

</details>

## Contributing

[Contributor guide](CONTRIBUTING.md) · [Architecture](docs/architecture.md) · [Changes](CHANGELOG.md) · [Report an issue](https://github.com/whoynes/skylog-mcp/issues/new/choose) · [Security](SECURITY.md)

Skylog’s original code is [MIT licensed](LICENSE). [Third-party terms](src/skylog/upstream/NOTICE.md) and [image credits](docs/research/credits.md) apply separately. [Cite Skylog](CITATION.cff).
