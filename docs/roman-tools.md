# Roman tools for Skylog

Reviewed 14 December 2026. The [keyword search](https://github.com/search?q=org%3ARomanSpaceTelescope+Roman&type=repositories) returned six repositories. The [public organization listing](https://github.com/orgs/RomanSpaceTelescope/repositories) included five more. This is a source and documentation review. Skylog now packages selected routines and reference tables. See the [source inventory](../src/skylog/upstream/NOTICE.md) for licenses and revisions.

## For the two Galactic Bulge exposures

Start with the archive metadata and PNGs for visit `0105401002001001001`,
exposures 1 and 2, detector WFI01, filter F146. Both are flagged as truncated
and unguided. The first has elongated sources. The [commissioning notes](https://roman-docs.stsci.edu/roman-news-hub/roman-commissioning-datasets/high-cadence-time-series-datasets)
report frequent motion in the first exposure. To test that explanation,
compare the recorded attitude over 2026-09-15 22:08:36–22:11:09 UTC against
the change in source shapes. This interval covers the gap between exposures.
Use the [telemetry workflow](https://github.com/RomanSpaceTelescope/roman-wfi-tools/blob/a27d6c722d5339b756406d270a7b73455e3eb495/docs/workflows/telemetry.md).
Guiding-error series may be unavailable during an unguided checkout.
A change in catalog row count alone is insufficient evidence for stellar variability.

## Six search matches

| Repository | Where it fits |
| --- | --- |
| [roman-wfi-tools](https://github.com/RomanSpaceTelescope/roman-wfi-tools/tree/a27d6c722d5339b756406d270a7b73455e3eb495) | First choice for exposure views, mosaics, browser zoom, photometry, catalog trends and attitude telemetry. Pin the reviewed revision and use a separate Python environment for experiments. |
| [RBVT](https://github.com/RomanSpaceTelescope/RBVT) | Background model with interactive views and export. Uses representative wavelengths and a 2024 reference calendar. It cannot measure the sky background on this 2026 exposure. |
| [JeffTools](https://github.com/RomanSpaceTelescope/JeffTools/blob/main/notebooks/Example.ipynb) | Instrument response, optical and filter simulations. Useful for testing instrumental explanations. |
| [RTVT](https://github.com/RomanSpaceTelescope/RTVT) | Prototype visibility calendars and roll geometry for a chosen target. For actual pointing use archive footprints and telemetry. |
| [roman-lolo](https://github.com/RomanSpaceTelescope/roman-lolo) | Lamp-on/off simulations and count-rate nonlinearity analysis for detector systematics. |
| [roman-apt-editor](https://github.com/RomanSpaceTelescope/roman-apt-editor) | Spreadsheet-driven observation planning files. |

## Five more public repositories

| Repository | Where it fits |
| --- | --- |
| [roman-technical-information](https://github.com/RomanSpaceTelescope/roman-technical-information) | Instrument characteristics and technical reference data. |
| [SOCReferenceFileCode](https://github.com/RomanSpaceTelescope/SOCReferenceFileCode) | Gain and nonlinearity calibration notebooks and code. |
| [GDPS_optical_model](https://github.com/RomanSpaceTelescope/GDPS_optical_model) | Grism and prism optical models for spectroscopy. |
| [rpub](https://github.com/RomanSpaceTelescope/rpub) | Publication tracking. The current examples reference TESS and Kepler, so verify coverage before using this for Roman literature. |
| [.github](https://github.com/RomanSpaceTelescope/.github) | Organization profile. |

## Data transfer decision

Use Skylog's bounded MAST metadata queries for routine searches. The upstream
[metadata export](https://github.com/RomanSpaceTelescope/roman-wfi-tools/blob/a27d6c722d5339b756406d270a7b73455e3eb495/src/roman_metadata.py#L359)
calls [stream_materialized](https://github.com/RomanSpaceTelescope/roman-wfi-tools/blob/a27d6c722d5339b756406d270a7b73455e3eb495/src/roman_fits.py),
which reads detector arrays into memory. Restrict it to selected detectors and
exposures after checking product sizes. For our first field the public preview
was 2,500,001 bytes, the catalog 8,605,223 bytes and the calibrated ASDF product
331,581,261 bytes. Streaming can still involve substantial transfer.
