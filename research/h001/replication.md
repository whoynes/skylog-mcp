# H-001 independent replication

The more mobile exposure has **26.8% fewer interior catalog entries** and stronger directional elongation. This supports a smearing interpretation for this pair. The inferred deficit changes sign under stricter detection cuts, so it cannot be treated as a measured fraction of real stars lost.

| Minimum det_significance | First | Second | Deficit relative to second | 95% spatial interval | Regions with fewer in first |
|---|---:|---:|---:|---:|---:|
| All (≥5) | 17,091 | 23,346 | 26.8% | 25.3 to 28.3% | 64/64 |
| 7 | 10,288 | 12,394 | 17.0% | 14.0 to 19.9% | 54/64 |
| 10 | 5,670 | 3,887 | −45.9% | −54.6 to −38.0% | 4/64 |
| 12 | 4,062 | 1,772 | −129.2% | −149.8 to −111.4% | 0/64 |

Both unguided, truncated WFI01 F146 exposures have 66.41188 s nominal integration. Full catalogs contain 19,158 and 26,172 entries. I compared equal detector areas with both centroid coordinates in [128, 3968), partitioned into 8 × 8 cells of 480 pixels. The ratio uses summed counts. Intervals are percentile ranges from 5,000 paired cell resamples with replacement, seed 1054. These measure spatial variation only. Neighboring cells may correlate, the sky footprints differ slightly, and there is only one exposure pair.

For each recorded start-to-end window, I normalized the four aligned quaternion components, aligned signs and measured twice their RMS Euclidean distance from the sample mean in arcseconds, a small-angle total attitude measure including roll. The 279 and 278 samples give 1.894 and 0.196 arcsec RMS. Removing eight samples from each end gives 1.940 and 0.187 arcsec. Seven initial SLEW samples in the first window therefore cannot alone explain the difference. Actual photon weighting and focal-plane projection remain unknown.

The modulus of the mean of ellipticity times exp(2i × pixel orientation in radians) measures coherent elongation while treating axes 180° apart as identical. It rises from 0.052 in the second exposure to 0.161 in the first. Median catalog FWHM rises from 0.285 to 0.329 in catalog units. Both differences persist at each cut. Blending and detection processing can affect both measurements. Significance depends on the observed image and cannot define an independent brightness sample. A deeper registered reference or injection and recovery tests on images would distinguish missed sources from changes in segmentation or false detections.

## Reproduction and harness lessons

Run `.venv/bin/python research/h001/replication.py` from the repository root. The JSON records the explicit exposure-to-SHA-256 mapping. A reusable harness should bind hashes to exposure identifiers explicitly, allow ±1 ms jitter at 4 Hz, preserve mode transitions, and report threshold sensitivity. Guard ratios against empty reference selections. Do not assume unique astrometric registration from the largest offset peak in a crowded field.
