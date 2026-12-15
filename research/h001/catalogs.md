# H-001 · Roman 1054 WFI01 F146 catalog comparison

Exposure 0001 has fewer catalog entries and stronger directional elongation than 0002. This supports a smearing contribution. It does **not** measure how many distinct stars were missed. Both 66.41188 s exposures were truncated and unguided, with the same calibration version and context. The good-pixel fractions were 98.65% and 98.45%.

## Shared sky

The full catalogs have 19,158 and 26,172 rows. A 288″ square centered between the pointing centers, checked against both footprint polygons in a local east/north projection, gives the following results. Each pair lists 0001 first. R is the length of the mean unit vector at twice the catalog sky angle, from zero for no net alignment to one for perfect alignment. The mean axis is half its argument, modulo 180°.

| Selection | Rows | Median ellipticity | R | Mean axis (°) |
|---|---:|---:|---:|---:|
| All | 8,176 / 11,123 | .288 / .194 | .454 / .190 | 3.7 / −20.2 |
| warning_flags = 0 | 8,140 / 10,803 | .287 / .190 | .454 / .204 | 3.7 / −21.3 |
| det_template = 0 | 7,904 / 9,940 | .284 / .178 | .448 / .221 | 3.6 / −21.9 |
| nn_distance > 1 | 3,289 / 6,111 | .270 / .154 | .599 / .284 | 4.3 / −29.9 |
| 16 ≤ Kron AB mag < 17 | 1,780 / 3,717 | .335 / .223 | .479 / .167 | 6.9 / −15.2 |
| det_significance ≥ 10 | 2,687 / 1,739 | .337 / .150 | .539 / .550 | 11.3 / −61.6 |

The first catalog has **26.5% fewer entries** in the square and fewer in every one of 36 paired 48″ cells. Resampling cells jointly 5,000 times gives a 95% spatial percentile interval of 24.0–28.9% for 1 − N₁/N₂. This describes field variation only. It cannot capture exposure-level uncertainty or establish causality. Median semimajor axes differ more (.162 / .134 in catalog units) than semiminor axes (.111 / .105).

The count difference comes from entries below significance 10 (5,489 / 9,384). Above that cut the ordering reverses and both samples align strongly along different axes. Detection significance, isolation and brightness are themselves sensitive to smearing, deblending and background. Even within the magnitude bin, median aper04_flux differs by a factor of 1.8. These cuts test sensitivity, not completeness at fixed true brightness.

## Repeated detections and matching

Cross-correlating 0.25″ count grids gives several peaks in 0001 minus 0002 coordinates. The strongest is at (east, north) = (0, −2.5)″ with 755 ordered pairs, followed by (+0.25, 0)″ with 485 and (−0.25, −6)″ with 482. A single translation cannot resolve these ambiguities. Within 0001, the (+0.25, +2.5)″ lag has 430 pairs versus 48 at the perpendicular lag (+2.5, −0.25)″. In 0002 these counts are 102 and 83. This exploratory, peak-selected comparison is consistent with multiple detections along a trail. Pair counts include chance neighbors and cannot be subtracted as duplicates. Image inspection and recovery against independent reference stars would distinguish splitting, blending and genuine losses.

Run `.venv/bin/python research/h001/catalogs.py` from the repository root with both digest-named Parquet files cached. The output `catalogs.json` lists lag peaks as east, north and pair count for 0001 auto, 0002 auto and cross, with 1.25″ peak suppression. Autocorrelation origins include self-pairs.

## Harness debrief and next search

The cached catalogs and footprints were sufficient for counting. This run needed custom code for common-area selection, axial statistics and repeated-offset diagnostics. A reusable paired-catalog check that reports competing alignment peaks before matching would prevent misleading recovery rates.

Search 1054 WFI01 F146 for repeat footprints at the same exposure duration and calibration context. Group by field and truncation status, then compare independently measured within-exposure motion against recovery of stars from a low-motion reference. Include several independent visits and count simultaneous detectors as one motion event.
