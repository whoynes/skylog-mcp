# From an archive search to a detector cutout

Start with the [quickstart](../README.md#quickstart). The example uses a public Galactic bulge exposure from 15 September 2026. A label identifies a row in one catalog version. Check the file set and digest before borrowing labels.

## 1. Find the exposure

Ask the assistant to call `search_archive` with

```json
{"program":1054,"detector":"WFI01","optical_element":"F146","limit":2}
```

Look for `r0105401002001001001_0002_wfi01_f146`. Search order may change. If the file set is missing, increase the limit up to 20 and verify the identifier. Preserve the search ID for your note.

## 2. Stage the catalog

Ask the assistant to check `list_requests`. If the product is absent, use `request_data` with

```json
{"file_set":"r0105401002001001001_0002_wfi01_f146","purpose":"Inspect catalog labels 1771 and 2176"}
```

If the job is queued and first in line, use the [desktop worker command](plugin.md) for the plugin. For the manual quickstart, run the following in the checkout.

```sh
uv run --locked --no-dev skylog stage
```

Confirm the job is staged before continuing. The example catalog has 26,172 rows and SHA-256 `43d63ce544ed7b0015e2017724b4a9f46f82634e589b979395a3ddcd40130b45`.

## 3. Read the pixels

Call `roman_cutout` with

```json
{"file_set":"r0105401002001001001_0002_wfi01_f146","labels":[1771,2176],"width":35}
```

The first call can take over a minute. The PNG uses local contrast and nearest-neighbor magnification. Detector +Y points up. Check the returned catalog hash, nonfinite count and image flags. Both example labels have image flags of 6. Check the display key. Current cutouts mark nonfinite pixels in magenta, while older displays used black. Each target includes display_x and display_y, measured from the top left of the enlarged PNG. The server reads the science plane without a data-quality mask.

Two visible peaks alone cannot establish a binary, variability or gravitational lensing. Before reporting a candidate, inspect the quality array, model the point-spread function and verify the positions in independently registered visits. Use `write_ledger` to record the search ID, product, cuts, caveats and next test.

## Figure provenance

The [README figure](assets/bulge.png) uses Roman WFI F146 data from [MAST](https://mast.stsci.edu/), program 1054. The source is `r0105401002001001001_0002_wfi01_f146_cal.asdf`. The science block SHA-256 is `134c2ca8933e7e64b3e307aa4b877be7f2bad0a8c42c7472eb3937563e20ea2d`. The left field is a false-color display of one band. The inset independently stretches 35 × 35 pixels. Neither panel is suitable for photometry.

Regenerate the plot with `uv run --locked python scripts/figure.py /path/to/font.ttf`. This downloads public data and overwrites the figure. Follow the [MAST publication guidance](https://archive.stsci.edu/publishing) when using archive data in research.
