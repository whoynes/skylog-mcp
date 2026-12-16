# Select and match staged Roman sources

Start with `list_requests`. Choose local jobs marked `staged` and copy their exact
file set names. Both tools verify the size, local URI and SHA-256 before reading
Parquet. Neither tool queues a job or calls the archive. Keep each returned
digest with your result. The search ID, filter and calibration context come from
the latest recorded search for the file set. They may be missing or newer than
the staged bytes. Check the original product before interpreting calibration.

## Count detections inside a cone

Call `query_data` with an input like this. Substitute a staged file set and a
position inside its footprint. The numbers illustrate syntax only.

```json
{
  "report": "catalog",
  "file_set": "example-a",
  "limit": 5,
  "selection": {
    "cone": {"ra": 30, "dec": -10, "radius_arcmin": 1},
    "flag_masks": {"image_flags": 3},
    "cuts": [{"column": "det_significance", "min": 10}],
    "columns": ["label", "ra", "dec", "det_significance", "image_flags"]
  }
}
```

Omit `selection` for the original count and coordinate sample. An empty
selection returns the full count with provenance. Each selection field is
optional. The cone uses an inclusive spherical distance with ICRS coordinates
in degrees, RA in [0, 360), Dec in [−90, 90] and a positive radius up to 30
arcminutes. The sample contains at most `limit` rows (1–20) sorted by integer
label then projected values. Counts cover every row, including duplicate labels.

`total_count` equals `count` selected plus `rejected_count`. Each rejected row
counts once in `rejection_counts`, at the first failed test. Order is cone,
flag columns alphabetically, then cuts in input order. A mask rejects rows
with any requested bit set. For example, 3 excludes either of the two lowest
bits. By default, missing or negative flags fail an applied mask. Missing or nonfinite
measurements fail a cut and appear as null in samples. A missing required
column fails the query. No flag interpretation or quality cut is automatic.

Use up to 16 distinct numeric cuts with inclusive `min`, `max` or both. The
tool schema lists allowed columns. Use 0 or 1 for `is_extended`. Project
`label`, numeric fields or flag words (`image_flags`, `image_flags2`,
`warning_flags`, `psf_flags`). Values retain their product units. Check the
product schema and pipeline version before choosing thresholds. Compare
counts with and without each mask to show selection effects.

## Explain a source catalog column

Check the file's processing history first. Supply the exact romancal release
(`0.20.2` or `1.2.0`) and product level (`L2` exposure or `L3` mosaic) to
`explain_column`. The tool works offline and covers the single-band WFI source
catalog fields offered by `query_data` for these releases. It cannot infer which
pipeline produced a file or confirm that a particular column is present.
Keep the returned [source pins](../src/skylog/upstream/catalog_sources.json)
with your selection. Record missing provenance instead of guessing a release.

```json
{"column":"image_flags","romancal_version":"1.2.0","level":"L2","value":16512}
```

This word contains pixel DQ `OUTLIER` (128) and an undocumented bit
(`unknown_mask` 16384). Keep both in your record. Omit `value` to list
definitions. For scalar columns such as `aper04_flux` (nJy in a 0.4 arcsec
radius) omit it to get units and measurement details. A null unit indicates
a flag, index, Boolean or dimensionless measurement. Pixel DQ names follow
the upstream enum. Other short flag names are Skylog labels.

- In 0.20.2, the implementation returns zero for every `image_flags` entry
  despite the documented mask. In 1.2.0, missing DQ arrays yield zeros.
  Standard L3 processing carries only weight into this step. A zero alone
  cannot establish good pixel quality.
- `warning_flags` bit 0 covers nonfinite centroid coordinates. At a finite
  rounded position, L2 checks DO_NOT_USE and L3 checks zero weight.
  `image_flags2` propagates extra reference-file bits. Their meanings are
  unresolved. Never decode them with the pixel DQ table.
- For a **verified signed int32** 1.2.0 image flag word, set
  `signed_int32: true` in `explain_column`. For example, −2147483648
  represents mask 2147483648 (`REFERENCE_PIXEL` in `image_flags`). To apply
  this interpretation, put both fields inside `query_data.selection` and
  check the selection echoed in the result. For example, include
  `{"selection":{"flag_masks":{"image_flags":128},"signed_int32_flags":["image_flags"]}}`
  alongside the report and file set.
  Only `image_flags` and `image_flags2` stored as signed 32-bit integers
  qualify. Each needs a matching mask. Samples retain native signed values.
- Roman's ellipticity description reverses the axes relative to the two
  reviewed Photutils implementations. Those calculate 1 − minor/major
  in the pixel frame. Confirm the dependency version and compare the
  catalog axes before using this quantity. A PSF model and shear calibration
  are still needed for lensing.

## Compare two different imaging filters

Call `match_catalogs` with two overlapping file sets and an explicit radius.

```json
{"first":"example-a","second":"example-b","radius_arcsec":0.3,"limit":5}
```

The radius must be positive and at most 60 arcseconds. Choose it from the
astrometric uncertainties and source density. Matching uses all detections
from each input, independent of earlier selections. It searches neighboring
cells in three-dimensional unit-vector space and tests angular distance on
the sphere. Both sides must have exactly one candidate for a unique match.

- `counts` splits each catalog into invalid coordinates, matched, ambiguous
  and unmatched detections. `candidate_pairs` includes competing pairs.
- `samples` contains up to `limit` rows **per group**. Each entry identifies
  a zero-based Parquet row. Ambiguous examples give the nearest candidate,
  the separation in arcseconds and the number of candidates in both directions.
  Exact ties use file order. Matching also supports text labels up to 128 characters.
- Available aperture and Kron fluxes, AB magnitudes and their errors are copied
  in catalog units. No conversion or extinction correction is applied. Check
  [romancal source catalog definitions](https://roman-pipeline.readthedocs.io/en/0.20.2/roman/source_catalog/main.html)
  against the actual product. Missing error estimates remain unknown.

Each catalog can contain up to 100,000 rows. More than one million nearby
comparisons stops the call without a partial result. Try a smaller radius
in a crowded field and report the change. Neither matching nor selection
uses disk spill. DuckDB has a 256 MB memory limit for each operation.
Python data structures require additional memory.

A positional match alone cannot establish identity. Check epochs, proper
motion, registration, blends, flags, coverage and depth. Unmatched sources
can reflect different sensitivities or footprints. Compare alternative radii
and a shifted control before interpreting associations.
