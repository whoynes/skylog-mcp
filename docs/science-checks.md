# Independent checks for astronomical calculations

Run `uv run --locked pytest -q tests/test_science_references.py tests/test_matching.py`.
These offline tests use synthetic inputs and the repository lock file. The
links identify the upstream implementations reviewed for comparison. No
downloaded notebooks or repository scripts run in the server.

| Quantity | Independent calculation | What remains untested |
| --- | --- | --- |
| Sky footprint | Transform 1,025 directions per field through [Astropy WCS](https://github.com/astropy/astropy/blob/v8.0.3/astropy/wcs/wcs.py) and compare pixel inclusion with spherical polygon membership across RA zero and near both poles. | Real distortion, invalid pixels, irregular footprints and gaps smaller than the sampling interval. |
| Cones and cross-filter neighbors | Compare circle membership, DuckDB cuts and indexed pairs with [Astropy angular separations](https://github.com/astropy/astropy/blob/v8.0.3/astropy/coordinates/angles/utils.py#L31-L67). The match test enumerates all pairs at three radii. | Registration errors, epoch differences, blends and completeness. |

## Pixel edges

The first comparison found six differing directions per synthetic field.
Astropy's [coordinate containment helper](https://github.com/astropy/astropy/blob/v8.0.3/astropy/coordinates/sky_coordinate.py#L1506-L1517)
uses zero and the image dimension as limits. The test polygon comes from
`calc_footprint(center=False)`, which traces the outer edges of pixels.
Those edges are −0.5 and the image dimension minus 0.5 in zero-based coordinates.
The test therefore projects each direction with `world_to_pixel` and compares
against those edges. All 3,075 sample and center classifications agree under
that convention. This comparison checks the geometry for the specified polygon.
It does not establish the archive's pixel validity or astrometric accuracy.

[Coverage estimates](region-survey.md) · [Catalog selections and matches](catalog-analysis.md) · [Scientific limits](limitations.md)
