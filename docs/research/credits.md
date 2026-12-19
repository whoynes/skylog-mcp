# Image credits and data sources

[Research gallery](README.md) · December 17, 2026

Skylog prepared these displays from public astronomical observations. The images illustrate past analyses. To measure brightness or position, start from the calibrated data and check the quality flags. The display colors, smoothing and compression affect the apparent shape and intensity of faint objects.

## Roman observations

These studies use NASA Nancy Grace Roman Space Telescope commissioning observations from programs **1049, 1054, 1061 and 1089**. We obtained the data through the [Mikulski Archive for Space Telescopes](https://mast.stsci.edu/) at the Space Telescope Science Institute (STScI). The Association of Universities for Research in Astronomy operates STScI under NASA contract NAS5-26555 for Roman.

See the [public commissioning release](https://archive.stsci.edu/blog/2026/12-Dec/roman-release.html), [MAST data use policy](https://archive.stsci.edu/publishing/data-use) and [mission acknowledgments](https://archive.stsci.edu/publishing/mission-acknowledgements). The observations and third-party model products retain their own terms. Skylog's software license covers its original code.

| Study | Program | Where to look |
| --- | --- | --- |
| [Galactic bulge](galactic-bulge.md) | 1054 | WFI01, F146, visit 0105401002001001001. Catalogs from exposures 0001 and 0002. [Image and display method for exposure 0002](../bulge.md#figure-provenance) |
| [ACT-CL J0330−5227](act-cl0330.md) | 1061 | ICRS 52.737264°, −52.4702655°. Skycells 054m53x60y62, 60y63, 61y62 and 61y63 with the same prefix. |
| [North](north-field.md) | 1061 | ICRS 52.486665°, −52.364095°. Skycell 054m53x63y64. |
| [Abell 3128 field](abell-3128.md) | 1061 | Map origin ICRS 52.479167°, −52.580556°. [STScI observation history](https://roman-docs.stsci.edu/roman-news-hub/roman-commissioning-datasets/image-mosaics-datasets) |
| [COSMOS Group 193](cosmos.md) | 1049 | ICRS 150.092250°, +2.392956°. F062 and F158 catalogs, 26 skycells per filter. |

## Whirlpool Galaxy

The [side-by-side view of M51](../assets/m51-comparison.png) is the PNG returned by Skylog 0.3.0 `compare_epochs` for program 1089. Each WFI02 panel shows 257 detector pixels per side at ICRS 202.469575°, +47.195258°, magnified twice for display. Both observations began on 16 December 2026. Use the file sets in the order shown.

| Panel | File set | Science block SHA-256 |
| --- | --- | --- |
| F062, left | `r0108906044001001001_0003_wfi02_f062` | `4e35942a179711fc61a310b4477d7fedde32879d789948c23a4ceebbe2db7226` |
| F213, right | `r0108906044001003001_0003_wfi02_f213` | `86daf20f9e929719d5dcc4cfb2713abd8e25db63aaba780c41756338db16b911` |

The view uses a shared inverse hyperbolic sine stretch. A WCS transform selects the center on each native grid. The images have no relative registration, point-spread function correction or data quality mask. MAST marked both exposures truncated while both ASDF headers reported no truncation. Skylog flags this disagreement and retains the caution. Dark specks in both views also warrant a detector check. The infrared and visible bands sample different light, so the contrast differences cannot establish a change over time. The checksums identify compressed science blocks, not complete archive products.

For the README catalog count, we ran `query_data` on the F062 file set above with a 0.25 arcminute radius around the same center. With no flag or brightness cuts, 422 of 34,293 detections fell inside the circle. These are catalog entries, which can include artifacts or blends. The catalog SHA-256 was `e9eb3f6bcb370d50da2d358d1101416a4d9f2414c2cbaea26fbc023944b635cd`.

## Color and scale

[ACT](../assets/act.jpg) and [North](../assets/north.jpg) show 45.045″ squares, north up and east left. Each uses Roman WFI Level 3 stacks registered to a common grid of 819 × 819 samples at 0.055″ per sample. The gallery previews are resized to 800 × 800 pixels. The processing removes a sky estimate, smooths color differences and compresses the brightness range with an inverse hyperbolic sine stretch.

| Display channel | Relative input weights |
| --- | --- |
| Red | 0.41 × F158 + 0.59 × F213 |
| Green | 0.36 × F146 + 0.64 × F158 |
| Blue | 1.48 × F062 + 0.50 × F106 |

For example, one ACT input is `r01061_p_v01001001004001_054m53x60y62_f062`. The observation numbers for F062, F106, F146, F158 and F213 are 004, 005, 007, 006 and 003, all with visit 001. Use the product identifiers when repeating the search. Reprocessing can change the calibration and pixel values.

The [North detection panel](../assets/north-detections.jpg) adds selected outlines, fitted light components and two 10″ views of the central region. The marked regions came from a separate search for tangential blue features. Removing foreground light can also remove real source light.

## ACT field comparison

The [ridge view](../assets/act-ridge.png) is a Skylog MCP preview of the five-filter observation, with a nearest-neighbor 2× crop and open markers at measured peak centers. The [reference plate](../assets/act-reference.png) uses the four-filter channel assignment from Figure 1 of [Furtak et al. (2026)](https://arxiv.org/html/2612.25143v1). The [reference list](act-positions.json) transcribes the IDs and decimal ICRS coordinates from Table 1. It is used only after detection.

For the plate, Skylog used median-subtracted F213 in red, F158 in green and F062 + F106 in blue. Skylog chose the smoothing and stretch. We projected and cropped the authors’ released critical curves for redshifts 1.454 and 10 into the image coordinates and styled the overlays. The curves depend on their lens model, which also used Euclid data. The [model attribution and CC BY 4.0 license](#the-two-knot-comparison) apply to these overlays. The plate contains no raster from the paper.

## The two-knot comparison

The [ACT illustration](../assets/act-knots.png) is a Skylog rendering from Roman observations and a public model. Its left panel uses F213, F158 and F062 + F106 for red, green and blue, respectively. Its small cutouts show F062 + F106. This is a different display recipe from the five-filter gallery image.

**Model and image identifications** — Lukas J. Furtak, Vasily Kokorev, Pierluigi Rinaldi, John Chisholm, Joseph F. V. Allingham, Adi Zitrin, Miriam Golubchik and Steven L. Finkelstein (2026), [*A new era in strong gravitational lensing*](https://arxiv.org/abs/2612.25143v1). The team used Roman and Euclid observations.

**Model products** — [*Strong-lensing mass model of ACT-CL J0330−5227 from the first Roman data*, version 1.0](https://doi.org/10.5281/zenodo.25246156), Furtak and colleagues, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Skylog scaled the deflection, convergence and shear maps for the source distances, selected the main critical curves, transformed coordinates, measured peak separations, traced them to the source and plotted the results. The comparison contains no raster from the paper. No endorsement is implied.

## Other surveys and comparisons

- The [Abell 3128 map](../assets/abell-3128.jpg) summarizes Roman shapes selected with catalog matches and photometric redshifts from [Data Release 1 of ESA's Euclid mission](https://arxiv.org/abs/2611.16510). Skylog computed the alignment scores, randomized controls and relative map. No Euclid image or catalog is redistributed. [Finner et al.](https://arxiv.org/abs/2612.25358) analyzed the field separately.
- For COSMOS, the [IRSA X-ray group catalog](https://irsa.ipac.caltech.edu/data/COSMOS/gator_docs/cosmos_xgroups_colDescriptions.html) supplied the center and redshift. [Weaver et al., COSMOS2020](https://arxiv.org/abs/2110.13923) supplied the Classic catalog used for background selection through NASA's Infrared Science Archive (IRSA).
