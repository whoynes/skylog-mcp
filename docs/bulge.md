# From an archive search to a detector cutout

Start with the [quickstart](../README.md#quickstart). The example uses a public Galactic bulge exposure from 15 September 2026. A label identifies a row in one catalog version. Check the file set and digest before borrowing labels.

**Want to see the field first?** Ask your assistant to show a 35 × 35 pixel `roman_cutout` centered at detector `x=1449`, `y=3804` in `r0105401002001001001_0002_wfi01_f146`. This uses the center of the inset below and skips the catalog. The first image request can transfer up to 73 MB. Follow the steps below to check the two detections.

## 1. Find the exposure

Ask the assistant to call `search_archive` with

```json
{"program":1054,"detector":"WFI01","optical_element":"F146","limit":2}
```

Look for `r0105401002001001001_0002_wfi01_f146`. Search order may change. Follow `next_offset` if necessary. Save the exact `fileSetName`, query and `checked_at` time. Check guide mode and truncation before interpreting the image. [Compare the two exposures](research/galactic-bulge.md) to see how the selection changes the count.

## 2. Check the catalog

Check `cache_status`. Skylog retrieves a public catalog on the first `query_data` call (up to 32 MiB) and reuses verified bytes. Ask your assistant to call `query_data` with

```json
{"file_set":"r0105401002001001001_0002_wfi01_f146","limit":1}
```

The sample has one row. The original catalog had `total_count` **26,172** and `input.sha256` `43d63ce544ed7b0015e2017724b4a9f46f82634e589b979395a3ddcd40130b45`. If the digest differs, verify the current centroids before reusing the labels. You can still inspect the specified pixel position.

## 3. Read the pixels

Call `roman_cutout` with

```json
{"file_set":"r0105401002001001001_0002_wfi01_f146","labels":[1771,2176],"width":35}
```

The first image call can take over a minute. Check `catalog.input.sha256`, `science_block_sha256`, the nonfinite count and the image flags. Both original labels had image flags of 6. The server reads the science plane without a data-quality mask.

The PNG uses local contrast and nearest-neighbor magnification. Detector +Y points up. Check the display key. Current cutouts mark nonfinite pixels in magenta, while older displays used black. Each target includes `display_x` and `display_y`, measured from the top left of the enlarged PNG.

Two visible peaks alone cannot establish a binary, variability or gravitational lensing. Before reporting a candidate, inspect the quality array, model the point-spread function and verify the positions in independently registered visits. Keep the query, file set, product hashes, cuts, caveats and next test in your own research notes.

## Figure provenance

![A crowded Roman WFI field toward the Galactic bulge, with a box marking the two peaks enlarged at right.](assets/bulge.png)

The figure uses Roman WFI F146 data from [MAST](https://mast.stsci.edu/), program 1054. The source is `r0105401002001001001_0002_wfi01_f146_cal.asdf`. The science block SHA-256 is `134c2ca8933e7e64b3e307aa4b877be7f2bad0a8c42c7472eb3937563e20ea2d`. The left field is a false-color display of one band. The inset independently stretches 35 × 35 pixels. Neither panel is suitable for photometry.

Regenerate the plot with `uv run --locked python scripts/figure.py /path/to/font.ttf`. This downloads public data and overwrites the figure. Follow the [MAST publication guidance](https://archive.stsci.edu/publishing) when using archive data in research.
