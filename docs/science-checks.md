# Independent checks for astronomical calculations

Run `uv run --locked pytest -q tests/test_science_references.py tests/test_matching.py`.
These offline tests use synthetic inputs and the repository lock file. The
links identify the upstream implementations reviewed for comparison. No
downloaded notebooks or repository scripts run in the server.

| Quantity | Independent calculation | What remains untested |
| --- | --- | --- |
| Sky footprint | Transform 1,025 directions per field through [Astropy WCS](https://github.com/astropy/astropy/blob/v8.0.3/astropy/wcs/wcs.py) and compare pixel inclusion with spherical polygon membership across RA zero and near both poles. | Real distortion, invalid pixels, irregular footprints and gaps smaller than the sampling interval. |
| Cones and cross-filter neighbors | Compare circle membership, DuckDB cuts and indexed pairs with [Astropy angular separations](https://github.com/astropy/astropy/blob/v8.0.3/astropy/coordinates/angles/utils.py#L31-L67). The match test enumerates all pairs at three radii. | Registration errors, epoch differences, blends and completeness. |
| Coherent ellipticity | Compare the magnitude of the detector-frame mean with [Astropy's second circular moment](https://github.com/astropy/astropy/blob/v8.0.3/astropy/stats/circstats.py#L273) weighted by ellipticity and rescaled by its mean. The factor of two reflects the 180-degree orientation period. | PSF correction, shear response and physical interpretation of catalog shapes. |
| Attitude RMS | Compare a symmetric synthetic rotation sequence from −30 to +30 arcseconds with [ERFA rotation vectors](https://github.com/liberfa/erfa/blob/v2.0.1/src/rm2v.c). Include quaternion sign changes and two-second trimming. | Asymmetric large slews, telemetry calibration, image motion and roll removal. |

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

## Requirements for future lensing fits

Check the uncertainty estimator independently of the best-fit coefficients.
For a per-galaxy sandwich estimator, sum both shape-component score vectors
within a galaxy before taking their outer product. Treating the components
as independent drops covariance terms and can bias uncertainty in either
direction. For spatial clusters, sum the scores within each cluster first.
Compare with [statsmodels group sums and cluster covariance](https://github.com/statsmodels/statsmodels/blob/v0.14.5/statsmodels/stats/sandwich_covariance.py#L475-L554)
using the same weighting and finite-sample correction. Report the number of
clusters, alternate cell sizes, null rotations and control positions. These
are validation requirements for future fits. Skylog does not yet estimate
lensing masses or their significance.
