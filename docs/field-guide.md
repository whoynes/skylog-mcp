# A field guide for connected assistants

After [connecting Skylog](installation.md), try these prompts in your assistant. Skylog searches Roman WFI metadata live and caches products you retrieve. Your assistant can keep the research record in chat or in a notebook you choose.

## Find a field

> Has Roman imaged the Whirlpool Galaxy, M51? Use Skylog to survey a one-arcminute radius in F062 and F213. Show the resolved coordinates, the number of exposures covering the center in each filter, and any gaps or missing data. Check promising exposures for quality warnings. Stop at metadata.

`survey_region` gives a quick view across filters. `search_archive` gives the details of individual exposures. A detector can overlap the search area and still miss the galaxy's center. Check `covers_center` before asking for a close-up. [How to read coverage](region-survey.md)

If name lookup times out or gives an ambiguous result, replace `target` with [M51’s coordinates](research/credits.md#whirlpool-galaxy) for this example. Use `ra=202.469575` and `dec=47.195258` in ICRS degrees. Keep the radius in arcminutes.

## See the pixels

> Pick one exposure that covers M51's center. Tell me the filter, date and quality warnings. Check the cache, show the archive preview, then show a clean 257-pixel cutout at M51's sky position. Mark any curved groups in a second view of the same pixels. Explain what else could produce those shapes.

`preview_observation` gives an overview. For `roman_cutout`, `render_image` or `analyze_image`, pass the actual sky position or zero-based detector pixels. Omitting a center shows the middle of the detector, which may be far from the target. A label-based cutout also reads that exposure's catalog.

Skylog stretches the display to show faint detail. Magenta marks missing or nonfinite pixels. The stamp lacks a pixel quality mask. Spiral arms can trigger the curve screen, while a smooth, faint arc can pass undetected. A marked group warrants inspection. Shape alone cannot establish lensing, source distance or mass.

## Check a second observation

> Look for another visit in the same filter covering the same position. Compare the two stamps with a common stretch and report whether the feature persists. Include dates, orientation, exposure duration and any missing controls. If there is no suitable second visit, say so.

`compare_epochs` shows native detector grids. Pointing, orientation and resolution can differ. A brightness difference by eye needs calibration and image registration before interpreting it as variability.

For a possible counterpart, ask your assistant to check identifiers, sky position and positional uncertainty in independent catalogs. The [investigation guide](../src/skylog/plugin/skills/skylog-research/references/investigations.md) covers SIMBAD, NED, Gaia, published catalogs and literature searches through other tools. A missing catalog match alone cannot establish novelty.

## Repeat a measurement

**First session**

> Choose one imaging catalog covering this field. Count detections within one arcminute of my target. Report how much of the area this exposure covers. Show one example, the full count, the denominator and rejected counts. Give me a short record to paste into a second session, including the exact query, file set, filter, processing version and catalog checksum.

**Second session**

> Repeat this Skylog query using the same file set and selection. Change only the sample limit to 20. Verify the input checksum and selection before comparing counts. Report differences or missing evidence.

A larger sample leaves the full count unchanged. The [automated replay](../tests/test_research_guide.py) uses a synthetic catalog with 25 of 30 rows inside the cone. See the [catalog counting guide](../src/skylog/plugin/skills/skylog-research/references/catalog-counts.md) for a worked query.

For a cross-filter comparison, `match_catalogs` uses the full catalogs independently of earlier selections. Ask for ambiguous and unmatched detections in each direction. Vary the matching radius in **arcseconds** and check overlap, depth and crowding.

## Check recent observations

> Find recent detector visits for M51 with Skylog. Compare the visit date and the file creation date. For one observation I used before, check whether its catalog metadata changed. Leave cached products alone.

`latest_observations` can sort by visit start or file creation. Neither date establishes when a file became public. `check_updates` compares one product's metadata with the cache. Equal metadata can hide changes to the bytes. To retrieve the current product again, ask for an explicit refresh and compare digests.

## Find spectra and stacked catalogs

> Search within one arcminute of RA 52.479167°, Dec −52.580556° for GRISM detector exposures. Group results by visit and compare orientations. Show metadata only.

Skylog locates slitless exposures. Extracting spectra and separating overlapping sources require external analysis. [Roman WFI observing reference](https://roman-docs.stsci.edu/roman-instruments/the-wide-field-instrument/observing-with-the-wfi/wfi-quick-reference)

> Search program 1061 for F158 skycells in the same region. Follow the returned next offsets, deduplicate file set names and show their footprints. Leave products untouched.

Stacked skycells combine exposures and may reuse the same input pixels. Use `dataset_category="skycell"` without a detector for these searches. Use individual detector exposures for the image tools.

## Control downloads

| Request | Maximum per uncached input |
| --- | --- |
| Name resolution, archive search, coverage survey, update check | Metadata only |
| Archive preview | 10 MiB |
| Catalog query or cross-filter match | 32 MiB per catalog |
| Calibrated detector stamp, analysis or epoch comparison | 73 MB per image |

A narrow crop still needs the detector science plane. Two exposures can cost twice as much. Use `cache_status` to check capacity and the 5 GB free-space reserve. Trusted agents sharing a cache can reuse verified products. Setting `SKYLOG_CACHE_ONLY=1` prevents new product transfers and refreshes. Metadata queries still contact external services. [Storage and privacy](../SECURITY.md)

## Use the research skill

The [plugins](plugin.md) include [the research skill](../src/skylog/plugin/skills/skylog-research/SKILL.md). Invoke `$skylog-research` in Codex or `/skylog:skylog-research` in Claude Code. Trusted checkouts link the same skill under `.agents/skills` and `.claude/skills`. Other MCP clients can request the `investigate` prompt or read `skill://skylog-research/SKILL.md`.

If your assistant has a separate catalog MCP, try combining the two.

> Look up M51 in the connected catalog. Give its identifier and ICRS position, then use those coordinates in Skylog to check Roman coverage within one arcminute. Cite the catalog and Roman file sets separately. Give me a note to keep with the exact queries, dates and uncertainties. Use metadata only.

Your assistant calls each server separately. Skylog keeps no search journal. Save the note in your project or ask your assistant to use an authorized notebook.
