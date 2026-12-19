# Roman tools for follow-up work

Start with [Skylog’s archive search](field-guide.md#find-a-field). Keep the file set, detector, filter, exposure times and calibration version when moving to another tool.

| Task | Resource |
| --- | --- |
| Inspect mosaics, photometry or telescope motion | [roman-wfi-tools](https://github.com/RomanSpaceTelescope/roman-wfi-tools/tree/a27d6c722d5339b756406d270a7b73455e3eb495) includes a [telemetry workflow](https://github.com/RomanSpaceTelescope/roman-wfi-tools/blob/a27d6c722d5339b756406d270a7b73455e3eb495/docs/workflows/telemetry.md). Check which channels exist for unguided exposures. |
| Check filter response | [Roman technical information](https://github.com/RomanSpaceTelescope/roman-technical-information) provides instrument reference data. [JeffTools](https://github.com/RomanSpaceTelescope/JeffTools/blob/9ade63976b00ddbb4943c714419b9939fec5b5c6/notebooks/Example.ipynb) demonstrates filter and optical simulations. |
| Investigate detector effects | [SOCReferenceFileCode](https://github.com/RomanSpaceTelescope/SOCReferenceFileCode) covers gain and nonlinearity calibration. [roman-lolo](https://github.com/RomanSpaceTelescope/roman-lolo) models count-rate nonlinearity. |
| Interpret GRISM or PRISM metadata | [GDPS optical model](https://github.com/RomanSpaceTelescope/GDPS_optical_model) describes the spectroscopic optics. Extracting a spectrum requires additional processing. |

Check transfer sizes before running an external workflow. For example, the [WFI metadata export](https://github.com/RomanSpaceTelescope/roman-wfi-tools/blob/a27d6c722d5339b756406d270a7b73455e3eb495/src/roman_metadata.py#L359) can [read detector arrays into memory](https://github.com/RomanSpaceTelescope/roman-wfi-tools/blob/a27d6c722d5339b756406d270a7b73455e3eb495/src/roman_fits.py). Skylog’s [download controls](installation.md#control-downloads) apply only to Skylog.

[Source credits and revisions](../src/skylog/upstream/NOTICE.md) · [Research checklist](mcp-checklist.md)
