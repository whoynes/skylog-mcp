# Survey a Roman field

Use `survey_region` before choosing an exposure. It queries Roman WFI footprints at MAST without downloading images or catalogs. To check the center of the Whirlpool Galaxy in two filters, pass these arguments.

```json
{
  "target": "M51",
  "radius_arcmin": 1,
  "filters": ["F062", "F213"]
}
```

For stacked skycells near Abell 3128, use coordinates instead.

```json
{
  "ra": 52.479167,
  "dec": -52.580556,
  "radius_arcmin": 1,
  "program": 1061,
  "filters": ["F106", "F158"],
  "dataset_category": "skycell"
}
```

A name goes to STScI/SIMBAD for resolution. Check its returned identity and coordinates, especially for extended objects. Supply ICRS degrees for a fixed position. Use a positive radius up to 30 arcminutes. The default is 3. Omit `program` to search across programs.

The default survey uses individual detector exposures in all eight WFI imaging filters. Specify one to eight filters to narrow the search. Survey stacked skycells separately. GRISM and PRISM are available through `search_archive` as detector metadata.

## Choose an exposure

1. Check `complete` and each filter's `issues`. A failed filter has unknown coverage. A successful empty query has zero matching footprints. Results can change while the archive is updating.
2. Read `coverage.center_depth` and `center_file_sets`. The latter lists up to 20 distinct file sets whose usable footprints contain the exact center. `center_list_truncated` signals more. The separate `file_set_sample` can include exposures that overlap only the outer cone.
3. Call `search_archive` with the same position, radius, program and category plus one `optical_element`. Follow `next_offset` to inspect further matches. Check `covers_center`, guide mode, exposure duration, truncation, engineering quality and calibration. Pass a chosen `fileSetName` as `file_set` to product tools.

A survey reads at most five 100-row pages per filter in file name order. If all five are full, it probes one extra row to flag truncation. That row stays out of the coverage estimate. Repeated rows count once. Truncation, stalled paging or conflicting footprints make a band incomplete. Narrow the cone or program and repeat if necessary.

## Read the coverage

| Field in `coverage` | Interpretation |
| --- | --- |
| `center_depth` | Distinct file sets covering the exact center |
| `covered_fraction` | Fraction of sampled directions inside at least one usable footprint |
| `overlap_fraction` | Fraction inside at least two, already included in coverage |
| `gap_fraction` | Fraction outside every usable footprint |
| `unknown_footprint_count` | Missing or unsupported shapes excluded from the estimate |

The estimator samples 1,024 directions in equal-area radial bands with golden-angle spacing in azimuth. It tests spherical circles and convex polygons with great-circle edges. The center is checked separately. Example gap and overlap coordinates identify sampled points. Small gaps can fall between samples.

If all returned footprints are unusable, the depth and fractions are unknown. If only some are unusable, those missing shapes could hide additional coverage. Footprints describe geometry. Several file sets may come from one visit, and stacked products can share exposures. Check depth, usable pixels, sensitivity and image quality separately.

## Before retrieving products

Check `cache_status` for local capacity. A [catalog query](catalog-analysis.md) can fetch up to 32 MiB on a cache miss. See the [field guide](field-guide.md#control-downloads) for previews and image transfer costs and the [numerical checks](science-checks.md) for reference calculations.
