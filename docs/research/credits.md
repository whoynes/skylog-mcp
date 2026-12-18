# Image credits and data sources

[Research gallery](README.md) · December 17, 2026

Skylog prepared these displays from public astronomical observations. The images illustrate past analyses. To measure brightness or position, start from the calibrated data and check the quality flags. The display colors, smoothing and compression affect the apparent shape and intensity of faint objects.

## Roman observations

These studies use NASA Nancy Grace Roman Space Telescope commissioning observations from programs **1049, 1054 and 1061**. We obtained the data through the [Mikulski Archive for Space Telescopes](https://mast.stsci.edu/) at the Space Telescope Science Institute (STScI). The Association of Universities for Research in Astronomy operates STScI under NASA contract NAS5-26555 for Roman.

See the [public commissioning release](https://archive.stsci.edu/blog/2026/12-Dec/roman-release.html), [MAST data use policy](https://archive.stsci.edu/publishing/data-use) and [mission acknowledgments](https://archive.stsci.edu/publishing/mission-acknowledgements). The observations and third-party model products retain their own terms. Skylog's software license covers its original code.

| Study | Program | Where to look |
| --- | --- | --- |
| [Galactic bulge](galactic-bulge.md) | 1054 | WFI01, F146, visit 0105401002001001001, exposure 0002. [File name, checksum and display method](../bulge.md#figure-provenance) |
| [ACT-CL J0330−5227](act-cl0330.md) | 1061 | ICRS 52.737264°, −52.4702655°. Skycells 054m53x60y62, 60y63, 61y62 and 61y63 with the same prefix. |
| [North](north-field.md) | 1061 | ICRS 52.486665°, −52.364095°. Skycell 054m53x63y64. |
| [Abell 3128 field](abell-3128.md) | 1061 | Map origin ICRS 52.479167°, −52.580556°. [STScI observation history](https://roman-docs.stsci.edu/roman-news-hub/roman-commissioning-datasets/image-mosaics-datasets) |
| [COSMOS Group 193](cosmos.md) | 1049 | ICRS 150.092250°, +2.392956°. F062 and F158 catalogs, 26 skycells per filter. |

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
