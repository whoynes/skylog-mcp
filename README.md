# Skylog MCP

Skylog is a local MCP server for the Nancy Grace Roman Space Telescope archive. Your AI assistant can find exposures, compare calibrated images and match catalog sources across filters.

[Quickstart](#quickstart) · [Research skill](src/skylog/plugin/skills/skylog-research/) · [Gallery](docs/research/README.md) · [Docs](docs/README.md)

<p align="center">
  <a href="docs/assets/north.jpg"><img src="docs/assets/north.jpg" width="160" alt="Five-filter research composite of the North field with two bright central peaks."></a>
  <a href="docs/assets/act-ridge.png"><img src="docs/assets/act-ridge.png" width="160" alt="Skylog marked 11 peaks along a blue arc in ACT-CL J0330−5227."></a>
  <a href="docs/assets/m51-comparison.png"><img src="docs/assets/m51-comparison.png" width="324" alt="Skylog comparison of the Whirlpool Galaxy in F062 and F213 at the same sky position."></a>
  <br>
  <sub><a href="docs/research/north-field.md">North field</a> · <a href="docs/research/act-cl0330.md#what-skylog-can-find">11 peaks on an arc</a> · <a href="docs/research/credits.md#whirlpool-galaxy">M51 in two filters</a></sub>
</p>

> **Experimental.** Skylog flags possible arcs. It cannot confirm lensing or measure halo mass. [Limits](docs/limitations.md)

## Quickstart

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and choose your client. Use one Skylog connection per client. Open a new local session after setup.

| Client | Install |
| --- | --- |
| [ChatGPT desktop and Codex](docs/plugin.md#chatgpt-desktop-and-codex) | Run `codex plugin marketplace add https://github.com/whoynes/skylog-mcp.git` then `codex plugin add skylog@skylog-mcp`. [Desktop without the CLI](docs/installation.md#chatgpt-desktop) |
| [Claude Code](docs/plugin.md#claude-code) | Run `claude plugin install skylog --marketplace whoynes/skylog-mcp`. |
| [Claude Desktop](docs/plugin.md#claude-desktop) | Build the extension from the [source ZIP](https://github.com/whoynes/skylog-mcp/archive/refs/heads/main.zip) with `uv run --locked --no-dev skylog plugin build`. Install the `.mcpb` in Settings. |

[Locked source install](docs/plugin.md#install-from-source) · [Standalone MCP](docs/installation.md#standalone-server) · [Other clients](docs/installation.md#manual-stdio-configuration) · [Troubleshooting](docs/troubleshooting.md)

## What Skylog can do

| Ask your assistant | M51 results from Roman program 1089 |
| --- | --- |
| [Check coverage](docs/region-survey.md) at the center of M51 in F062 and F213. | One exposure in each filter covered the center. |
| [Compare the images](docs/research/credits.md#whirlpool-galaxy) at the same position. | MAST flagged both exposures as truncated. The image headers disagreed. |
| [Count detections](docs/research/credits.md#whirlpool-galaxy) within 15 arcseconds in F062. | 422 of 34,293 detections fell inside the circle before quality cuts. |

The [research skill](src/skylog/plugin/skills/skylog-research/) guides your assistant through quality checks and alternative explanations. Standalone clients can use the `investigate` prompt. Connect [NASA IMPACT’s Astroquery MCP](https://github.com/NASA-IMPACT/astroquery-mcp) for other catalogs and literature.

Skylog reuses verified files in a 512 MiB cache and keeps no search history. Each new image can transfer up to 73 MB. Skylog checks for a 5 GB free-space reserve. [Download controls](docs/installation.md#control-downloads) · [More prompts](docs/field-guide.md)

## Tools

<details>
<summary>13 Roman archive and image tools</summary>

| Tool | Purpose |
| --- | --- |
| `resolve_target` | Resolve an object name or validate sky coordinates. |
| `survey_region` | Check coverage by filter and position. |
| `search_archive` | Find images, spectroscopy metadata and skycells. |
| `latest_observations` | Sort observations by visit or file creation time. |
| `preview_observation` | Show an archive preview and exposure flags. |
| `roman_cutout` | Extract calibrated pixels by position or catalog label. |
| `render_image` | Show a clean image or overlay peaks and curves. |
| `analyze_image` | Measure peaks and flag curved groups. |
| `compare_epochs` | Compare two exposures on a shared brightness scale. |
| `query_data` | Count and sample catalog detections. |
| `match_catalogs` | Find positional matches and ambiguities between filters. |
| `cache_status` | Check storage, free space and download settings. |
| `check_updates` | Compare cached product metadata with MAST. |

</details>

<details>
<summary>7 optional tools for local FITS studies</summary>

Set `SKYLOG_STUDIES_DIR` to a private folder for [approved local studies](docs/studies.md).

| Tool | Purpose |
| --- | --- |
| `science_status` | List approved datasets or review a result. |
| `science_plan` | Check the sky region, inputs and storage. |
| `science_run` | Analyze a dataset or reuse its result. |
| `science_candidates` | Browse measured peaks and shape flags. |
| `science_inspect` | Inspect one peak or a curve. |
| `science_artifact` | Show a field, zoom in or mark peaks. |
| `science_compare_positions` | Check results against reference positions. |

</details>

## About Skylog

At age eleven, [Nancy Grace Roman](https://science.nasa.gov/mission/roman-space-telescope/who-is-nancy-grace-roman/) started an astronomy club with her classmates to learn the constellations. Skylog is an independent project built to help people explore data from the telescope named for her.

[Contributor guide](CONTRIBUTING.md) · [Architecture](docs/architecture.md) · [Changes](CHANGELOG.md) · [Report an issue](https://github.com/whoynes/skylog-mcp/issues/new/choose) · [Security](SECURITY.md)

[MIT license](LICENSE) · [Third-party terms](src/skylog/upstream/NOTICE.md) · [NASA Roman WFI images via MAST/STScI](docs/research/credits.md) · [Cite Skylog](CITATION.cff)
