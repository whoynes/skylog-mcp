# Select and match Roman sources

Use `survey_region` to check coverage and `search_archive` to select an imaging
exposure or stacked skycell. Copy each exact `fileSetName`. For a worked
example, [check a Galactic bulge catalog](bulge.md#2-check-the-catalog).

Check `cache_status` before continuing. Skylog retrieves public
Parquet catalogs directly from MAST, up to 32 MiB each. A two-filter match may
need two downloads. The server verifies the size and SHA-256 of each cached
product before reuse. Set `SKYLOG_CACHE_ONLY=1` in the server environment to
block new product transfers. Archive searches still contact MAST.

Keep `input.sha256` for a count or both digests under `inputs` for a match,
along with the selection, filter, calibration and observation metadata.
The archive may replace products. Use `check_updates` with `kind="catalog"`
to compare metadata. Matching metadata cannot establish byte equality.
Set `refresh=true` on a product tool only when you want a fresh download.

## Count detections inside a cone

Call `query_data` with an input like this. Substitute your file set and a
position inside its footprint. The numbers illustrate syntax only.

```json
{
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
bits. Missing or negative flags fail an applied mask. Missing or nonfinite
measurements fail a cut and appear as null in samples. A missing required
column fails the query. No flag interpretation or quality cut is automatic.

Use up to 16 distinct numeric cuts with inclusive `min`, `max` or both. The
tool schema lists allowed columns. Use 0 or 1 for `is_extended`. Project
`label`, numeric fields or flag words (`image_flags`, `image_flags2`,
`warning_flags`, `psf_flags`). Values retain their product units. Check the
product schema and pipeline version before choosing thresholds. Compare
counts with and without each mask to show selection effects.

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
  Exact ties use file order. The catalog reader requires integer labels.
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

For a counterpart in another survey, use a separate catalog service through
your assistant. Follow the [research skill’s catalog checks](../src/skylog/plugin/skills/skylog-research/references/investigations.md#has-anyone-cataloged-it)
and record that service’s coverage and source identifiers separately.
