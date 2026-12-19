# H-001 — Does motion during unguided exposures reduce detections?

**The association repeats. Its cause is unresolved.** In the 15 September 2026 program 1054 WFI01 F146 sequence, the higher-motion frame yielded fewer catalog entries in 28 of 29 follow-up visits. The median deficit was 27.86% relative to the lower-motion frame. Visit 002 had 4.09% more entries. These are counts of catalog rows. We cannot infer the fraction of real stars missed.

## Discovery pair

Two separate investigators analyzed the same two truncated exposures, each with 66.41188 seconds nominal integration. The second investigator received the input identifiers without the first investigator's conclusions. Their agreement checks sensitivity to method. It contributes only one visit.

| Measurement | Exposure 0001 | Exposure 0002 |
|---|---:|---:|
| Total attitude RMS including roll, arcsec | 1.894 | 0.196 |
| Full catalog rows | 19,158 | 26,172 |
| Common 288 arcsec sky square | 8,176 | 11,123 |
| Detector interior | 17,091 | 23,346 |
| Interior at detection significance ≥10 | 5,670 | 3,887 |
| Coherent ellipticity in the interior | 0.161 | 0.052 |

The [common-sky analysis](catalogs.md) found stronger directional elongation and several competing alignment peaks. The [detector analysis](replication.md) found fewer entries in all 64 cells. Both found a reversal at high significance. Motion can change significance and split a trail into multiple detections. Neither selection identifies the same stars across exposures.

## Follow-up and next test

The [follow-up](motion.json) excludes visit 001. It uses full catalog row counts from 60 Parquet footers across six fields and a projected body-axis motion estimate from synchronized quaternions. This projection assumes a scalar-last convention and differs from total attitude RMS. Trimming the time window or ranking by total rotation span gives the same 28/29 result. Only the discovery pair received the detailed shape and threshold checks.

**Higher motion came first in all 29 pairs.** After subtracting field means separately by exposure position, the correlations of count with estimated motion were +0.037 and +0.147. There is no clear inverse relation within order. The fields repeat during one commissioning sequence. See the [STScI observing notes](https://roman-docs.stsci.edu/roman-news-hub/roman-commissioning-datasets/high-cadence-time-series-datasets).

Search first for comparable visits where the second frame moves more. Match field, detector, integration, filter, truncation and calibration. Predefine the selection and denominator before checking counts. For a completeness measurement, inject known stars into the same scene under different motion histories and run the same detection pipeline. Count recovery and splitting separately.

## Reproduce

1. Ask Skylog to run `query_data` for each `fileSetName` in [pointing.json](pointing.json) with `limit=1`. Both full catalogs are cached locally, up to 32 MiB each. Use the same `SKYLOG_CACHE_DIR` for the server and scripts. The analysis scripts check the pinned SHA-256 values before using the files. If the public data have changed, stop and review the new inputs separately.
2. Consult the [historical MCP results](mcp-results.json) for the original instrument checks and detector comparisons. The historical tool names describe the initial investigation. The scripts below reproduce the catalog and telemetry analyses independently.
3. From the repository root run the commands below. Acquisition contacts MAST for metadata, telemetry and byte ranges. It reuses local cached responses. Review changes to the recorded sample before drawing conclusions.

```sh
uv run python research/h001/acquire.py
uv run python research/h001/catalogs.py
uv run python research/h001/replication.py
uv run python research/h001/motion.py
```

For future replications, share immutable inputs, keep the initial interpretation blind, then record the input hashes, revisions, contrary evidence and next discriminating search in your own notebook. Use independent visits as the unit of replication. Simultaneous detectors share a motion event.
