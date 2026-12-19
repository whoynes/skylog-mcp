# Skylog MCP

**Explore the Nancy Grace Roman Space Telescope archive with your AI assistant.** Find exposures that cover your target, compare calibrated images at the same sky position and check the flags behind each view.

> [!IMPORTANT]
> Skylog is an independent, experimental project. NASA and STScI do not maintain or endorse it. Coverage depends on what MAST has released. Commissioning images may contain artifacts, missing pixels and calibration errors. A curved feature can be a spiral arm. Skylog cannot confirm gravitational lensing or measure halo mass. [Scientific limits](docs/limitations.md)

[Explore the gallery](docs/research/README.md) · [Install](#quickstart) · [Try a question](#run-a-live-search) · [Documentation](docs/README.md)

## It started with an astronomy club

When [Nancy Grace Roman](https://science.nasa.gov/mission/roman-space-telescope/who-is-nancy-grace-roman/) was eleven, she organized a club with her classmates in Reno, Nevada. They used a book to learn the constellations together. She went on to become NASA’s first Chief of Astronomy and helped make the Hubble Space Telescope possible.

Imagine what that club could have done with a space telescope’s archive. Here’s a question to start with. **Can you find the thin blue arc below the bright galaxies?**

[![A slender blue arc curls around two golden galaxies in the Roman view of ACT-CL J0330−5227.](docs/assets/act.jpg)](docs/research/act-cl0330.md)

*ACT-CL J0330−5227, a patch of sky about 45 arcseconds across. A massive cluster bends light from more distant galaxies. [Follow two bright knots through three views of one galaxy](docs/research/act-cl0330.md). Gallery composite prepared with additional image processing from NASA Roman WFI program 1061 via MAST/STScI. [Image credits](docs/research/credits.md)*

## What can I explore?

| Start with a question | Try it |
| --- | --- |
| Has Roman looked at this part of the sky? | [Compare filters and coverage before downloading](docs/region-survey.md) |
| Why did the number of catalog detections change between observations? | [Investigate a Galactic bulge field](docs/research/galactic-bulge.md) |
| Are these two bright spots separate detections? | [Inspect a cutout from the telescope](docs/bulge.md) |
| Could that faint streak be an arc? | [Compare an observation with marked candidates](docs/research/north-field.md) |
| Can someone else repeat my count? | [Repeat a count using the file set, checksum and cuts](docs/catalog-analysis.md) |

### Where Skylog fits

Skylog is a local MCP server for Roman WFI images and catalogs from [MAST](https://mast.stsci.edu/). The bundled [research skill](src/skylog/skills/skylog-research/) guides your assistant through exposure selection, image checks and alternative explanations. You can connect [NASA IMPACT’s Astroquery MCP](https://github.com/NASA-IMPACT/astroquery-mcp) alongside it for other catalogs and literature, then keep the findings in your own notebook.

## Quickstart

With [uv](https://docs.astral.sh/uv/getting-started/installation/) installed, extract a trusted Skylog source archive and open a terminal in the folder containing `pyproject.toml`. **Pick one connection.** No Docker, database, archive account or separate model key is required.

**Codex MCP** · Run once in a macOS or Linux shell, then start a new session.

```sh
codex mcp add skylog -- uv run --locked --no-dev --directory "$PWD" skylog-mcp
```

**Codex plugin** · To install the server and research skill together instead, run `uv run --locked --no-dev skylog plugin install`. [Plugin guide](docs/plugin.md)

**Other clients** · Copy the [MCP configuration](docs/installation.md#standalone-server) for your client. If you already have a release wheel, use [the wheel instructions](docs/installation.md#install-from-a-wheel). Keep your chosen source folder or wheel in place.

**Just browsing?** Read [five investigations](docs/research/README.md) or give your agent the [skill folder](src/skylog/skills/skylog-research/). The skill gives guidance. Live data access requires an archive tool. Standalone MCP clients can also use the `investigate` prompt or read `skill://skylog-research/SKILL.md`.

### Run a live search

> Use Skylog to find the Whirlpool Galaxy (M51). Check whether Roman program 1089 covers its center in F062 and F213 within one arcminute. Give me the file set names and exposure flags. Use metadata only.

If both filters cover the center, try a follow-up.

> Show me both views at the same sky position, 257 pixels wide. Which structures are easier to see in each? Tell me what the flags and different filters prevent us from concluding.

![Two Roman views of the center of M51. Dark lanes surround the bright core on the left. The center appears smoother on the right.](docs/assets/m51-comparison.png)

*Skylog output from Roman WFI, program 1089 via MAST/STScI. F062 is on the left and F213 on the right. Both panels use the same display stretch. MAST flags both exposures as truncated. The image headers disagree, so Skylog reports both. The filters differ and these views cannot establish variability. [Inputs and checksums](docs/research/credits.md#whirlpool-galaxy) · [More prompts](docs/field-guide.md)*

### What gets saved?

A search reads current archive metadata. Skylog keeps no search history. Ask your assistant to save important inputs, checksums and findings in your own notes. Trusted agents on one computer can reuse verified products from a shared 512 MiB cache. Each uncached preview can transfer up to 10 MiB, each catalog 32 MiB and each calibrated image 73 MB. A two-panel view can fetch two images. Skylog checks a 5 GB free-space reserve before writing products.

[Storage and privacy](SECURITY.md) · [Control downloads](docs/installation.md#control-downloads) · [Troubleshooting](docs/troubleshooting.md)

## Tools

| Tool | What your assistant can do |
| --- | --- |
| `resolve_target` | Resolve a named object through STScI/SIMBAD or validate ICRS coordinates. |
| `survey_region` | Compare imaging coverage by filter and find files that cover the center. |
| `search_archive` | Find detector images, slitless spectroscopy metadata and stacked skycells. |
| `latest_observations` | Sort by visit start or file creation time. Neither gives a release timestamp. |
| `preview_observation` | Show a public archive thumbnail and exposure flags. |
| `roman_cutout` | Inspect native calibrated pixels around a sky position, detector position or source labels. |
| `render_image` | Show a clean detector image or mark peaks and curves. |
| `analyze_image` | Measure local peaks and highlight possible curved groups for follow-up. |
| `compare_epochs` | View two exposures at one sky position on a shared stretch, with native grids. |
| `query_data` | Count detections and inspect a sample with optional sky, flag and numeric cuts. |
| `match_catalogs` | Compare positions in two filters and report ambiguous and missing matches. |
| `cache_status` | Check product count, storage, transfer policy and free space. |
| `check_updates` | Compare a cached product with current archive metadata before choosing to refresh. |

For your own calibrated FITS images, enable [local studies](docs/studies.md) with a private `SKYLOG_STUDIES_DIR`. Try a synthetic field offline with `uv run --locked --no-dev skylog science demo --arc`. It contains a curve and a straight streak without a gravitational lens.

<details>
<summary>Seven optional tools for approved FITS studies</summary>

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
