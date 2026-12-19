# Count detections in a patch of sky

A catalog entry is a detection. One object may split into several detections, and several objects may blend into one. Use the same area, masks and catalog release for a comparison.

## Choose the catalog

Use `survey_region` and `search_archive` to select a public imaging file set covering the requested center. Check the entire cone for gaps and record the filter, exposure and processing version. Check `cache_status`. A first `query_data` call may retrieve a catalog up to 32 MiB. There is no need to download the image for this count.

## Define the count

Call `query_data` with these arguments, replacing the synthetic test ID `example-a` and center with your file set and position. The center uses ICRS degrees. The inclusive radius uses arcminutes.

```json
{
  "file_set": "example-a",
  "limit": 1,
  "selection": {
    "cone": {"ra": 30, "dec": -10, "radius_arcmin": 1},
    "columns": ["label", "ra", "dec"]
  }
}
```

`count` is the number passing all cuts. `total_count` is the number of rows in the entire catalog. Verify that `count` plus the sum of `rejection_counts` equals `total_count`. Each rejected row contributes to the first criterion it fails. `sample` shows at most 20 examples in label order. Changing `limit` changes the preview only.

Check column units and flag definitions for the actual release before applying `flag_masks` or numeric `cuts`. Vary one criterion at a time. Missing values can reject rows. `match_catalogs` uses the full catalogs independently of these cuts. Compare more than one matching radius and report invalid, ambiguous and unmatched detections as well as unique pairs.

## Repeat the measurement

Return the exact call, study tag, file set, `input.sha256`, filter, processing version, returned `selection`, selected and total counts, rejection counts, caveat and next check. Omit secrets and local paths. Save the record in the user's chosen notebook if requested, or return it in chat.

A second agent can repeat the query with `limit=20`. Compare the digest, selection and rejection breakdown before comparing counts. A changed digest means the input differs even if the preview looks identical. Repeating the same measurement checks reproducibility. Independent evidence requires another observation or external control.

## Further reading

- [STScI commissioning data guidance](https://archive.stsci.edu/blog/2026/12-Dec/roman-release.html) covers product availability and commissioning limitations.
- [Roman source catalog methods](https://github.com/spacetelescope/romancal/blob/61b45f1419b8ae5bc4a10f0482e0735d9308fa85/docs/roman/source_catalog/main.rst) describes detection, segmentation and quality flags for romancal 1.2.0. Check the release before applying these definitions.
- [Astropy angular separation](https://docs.astropy.org/en/stable/api/astropy.coordinates.angular_separation.html) provides a separate check on cone boundaries. Attach degree units and convert the output to arcminutes.
