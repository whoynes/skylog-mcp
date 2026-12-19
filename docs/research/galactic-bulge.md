# How a selection changes a catalog count

[Research gallery](README.md) · Galactic bulge · Roman program 1054

![Crowded field toward the Galactic bulge and a magnified inset showing two nearby peaks.](../assets/bulge.png)

*One F146 exposure, with a 35 × 35 pixel inset. The two catalog entries are neighbors on the sky. We do not know whether they form a physical pair.*

Two exposures of the same field each had a nominal integration of 66.41 seconds. The second catalog contained 7,014 more entries. Applying a detection threshold inside the detector reversed the result.

## Find the exposures

> Search Roman program 1054, detector WFI01, filter F146. Find visit 0105401002001001001, exposures 0001 and 0002. Compare their guide modes, truncation flags and exposure times. Give me the search criteria and file set names. Use metadata only.

MAST flagged both observations from September 15, 2026 as unguided and truncated. Both used calibration software 1.2.0 and reference context `roman_0104.pmap`.

## Change one counting rule

| Selection | Exposure 0001 | Exposure 0002 |
| --- | ---: | ---: |
| All catalog entries | 19,158 | 26,172 |
| Entries in the detector interior | 17,091 | 23,346 |
| Interior entries with detection significance at least 10 | 5,670 | 3,887 |

Telescope motion can change a measurement’s significance or split one trailed star into several detections. These counts alone cannot establish how many stars were missed or whether a star varied.

## Repeat the count

Check `cache_status` first. Each [catalog query](../catalog-analysis.md) can fetch up to 32 MiB on a cache miss. Run `query_data` with `limit=1` for each file set. Check `input.sha256` against the recorded digest before comparing counts.

| File set | Catalog SHA-256 |
| --- | --- |
| `r0105401002001001001_0001_wfi01_f146` | `08e8d2fa742275e5c96385b7fd4fec282aa5a51da6eb2c02ec6edb109a02195c` |
| `r0105401002001001001_0002_wfi01_f146` | `43d63ce544ed7b0015e2017724b4a9f46f82634e589b979395a3ddcd40130b45` |

Read `total_count` for the full catalog. To repeat the interior measurements, use this `selection` with and without the final cut. Compare `count` for each run. The upper bound is the largest double below 3968 because the tool includes both endpoints.

```json
{
  "cuts": [
    {"column": "x_centroid", "min": 128, "max": 3967.9999999999995},
    {"column": "y_centroid", "min": 128, "max": 3967.9999999999995},
    {"column": "det_significance", "min": 10}
  ]
}
```

[Inspect the two peaks](../bulge.md) · [Image and data credits](credits.md)
