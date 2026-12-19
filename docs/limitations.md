# How much does the evidence support?

Skylog can help you find an observation, measure a feature and keep enough detail to challenge a result. A persuasive explanation from an AI assistant can still be wrong.

| What you have | What you can say | What to check next |
| --- | --- | --- |
| Archive footprint | A region may be covered | Depth, filter, quality mask and actual usable pixels |
| Catalog entry | A pipeline reported a detection | Blending, duplicated entries, flags and detection thresholds |
| Image peak | A local contrast maximum passed the selection | Exposure splits, motion, neighboring sources and background |
| Elongated shape | A feature deserves a closer look | Trails, diffraction, spiral structure and independent images |
| GRISM exposure | Spectroscopy was taken | Trace geometry, contamination and independent line identifications |
| Model overlay | The adopted model predicts a feature | Excluded observations and alternative models |
| Insufficient evidence | The available data cannot settle the question | Missing coverage, sensitivity or a stronger control |

### Commissioning observations

Consult [STScI’s WFI known issues](https://roman-docs.stsci.edu/roman-news-hub/known-issues/known-issues-for-wfi-exposure-level-data-products) and [commissioning release notes](https://roman-docs.stsci.edu/roman-news-hub/roman-commissioning-datasets) for your processing version. Record the pipeline and reference-file context. Time-dependent flat-field calibration, pointing changes, unstable pixels and mask limitations can mimic changes in brightness or shape. Avoid applying a single correction to every source. Compare similar stars in the same detector region and look for repeats at different detector positions.

### Local image products

The local workflow measures simple shapes, positions and background-subtracted aperture fluxes. Resampling correlates neighboring pixels. Differences in optical blur across bands affect apparent shapes and colors. A contrast score has no calibrated probability of discovery. Missing measurements stay empty. Color, zoom and stretch affect display alone. [Method and thresholds](science/imaging.md)

Skylog cannot certify a new object, determine a gravitational mass or establish a spectroscopic redshift with these tools. The [research gallery](research/README.md) identifies external studies, fitted models and inconclusive results. A second calculation with the same data adds a method check, not an independent observation.
