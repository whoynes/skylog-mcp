# How can one galaxy appear several times?

[Research gallery](README.md) · ACT-CL J0330−5227 · Roman program 1061

A massive cluster can bend light along several paths from the same background galaxy to our telescope. Each path can stretch the image in a different direction. In this field, two bright spots, or **knots**, give us a way to follow the pattern.

![Blue arc around the bright central galaxy in the 45 arcsecond Roman composite.](../assets/act.jpg)

## What Skylog can find

Follow the thin blue curve below the bright center. Does the computer see a single stretched object or several small peaks?

| [What Skylog grouped](../assets/act-ridge.png) | [What the paper adds](../assets/act-reference.png) |
| --- | --- |
| [![Eleven white diamonds trace only the lower arc.](../assets/act-ridge.png)](../assets/act-ridge.png) | [![Roman composite with published image labels and two sets of model curves.](../assets/act-reference.png)](../assets/act-reference.png) |
| A 2× view centered on group R001. The marks show measured peaks. | The full 45″ field. The authors supplied the identifications and model curves. |

Skylog found **one sequence of 11 peaks** along the lower curve. The path through their centers spans 5.24″ and changes direction by 31°. None of those eleven peaks individually passed the elongation rule. The blue streaks farther up the right side remain unlinked. The same group appeared with a 30″ crop and when we omitted F146. These views reuse the same light.

### Check the positions

We ran `wfi-cutout/1.1` on five previously resampled Roman bands at 0.055″ per pixel. It returned 237 positive peaks, counted 292 negative peaks and lacked usable shapes for five. Missing detector masks and calibration context limit the interpretation. The algorithm never receives paper coordinates during detection.

Only **after** the run, we compared the peaks with [14 positions from Table 1](act-positions.json) of [Furtak et al.](https://arxiv.org/html/2612.25143v1#S2.T1). At 0.20″, all 14 had distinct nearest peaks, with a median offset of 0.030″. The count held at 0.10″ and 0.33″. Rotating the positions around the field center by 90°, 180° or 270° gave zero matches at 0.20″. The older 100-peak limit omitted position 3.3, whose nearest peak ranked 109th.

These are 14 locations in 11 image regions assigned to three sources by the paper. Proximity alone cannot recover those assignments. The group screen was developed with this field in view. A synthetic spiral arm also passed, and faint injected arcs sometimes failed. This exercise measures agreement on one example. It cannot estimate survey accuracy.

To repeat the comparison, [register your own supported FITS export](../science/imaging.md) centered at ICRS (52.737264°, −52.4702655°) with width 45″. Use F062, F106, F146, F158 and F213. The images above and the reference list are examples. The calibrated input planes are external. Resampling, masks and calibration changes may affect the result.

> First show the unmarked observation. Find curved groups and show the same 2× close-up with and without markers. Report breaks and alternative explanations. Then use science_compare_positions with the positions in docs/research/act-positions.json at 0.20 arcseconds. Report all misses and multiple matches.

[Image credits and reconstruction method](credits.md#act-field-comparison) · [Try a synthetic curve without telescope files](../studies.md#follow-a-curve)

## Follow the two knots

[Furtak and colleagues](https://arxiv.org/html/2612.25143v1) identified three views in which both knots appear. They used Roman spectra to measure a redshift of **1.454 ± 0.004** for the source. Redshift tells us how much the expanding universe has stretched the wavelengths of its light.

We detected local brightness peaks in the combined F062 and F106 images, then matched the peaks to the six published locations. The gold arrows below run from the first knot to the second in each view. The turquoise arrows trace those same endpoints back through the authors' [lens model](https://doi.org/10.5281/zenodo.25246156).

[![Three pairs of Roman image peaks with measured separations of 0.785, 1.422 and 0.677 arcseconds. The three reconstructed arrows point in similar directions.](../assets/act-knots.png)](../assets/act-knots.png)

*Select the image to enlarge it. The reconstructed arrows use five times the scale of the measured arrows. The colored curves show where the model predicts extreme stretching at two source distances. [Figure sources and changes](credits.md#the-two-knot-comparison).*

| View | Separation on the sky | Inferred separation at the source |
| --- | ---: | ---: |
| 1 | 0.785″ | 0.243″ |
| 2 | 1.422″ | 0.264″ |
| 3 | 0.677″ | 0.206″ |

The first two arrows differ by **175°** on the sky and **14°** after tracing the light back. The three inferred distances correspond to about 1.7–2.2 kiloparsecs. The spread shows how much the reconstructions disagree. The third pair is especially sensitive to how the peaks are measured.

## Could we predict another image?

We tried two ways to estimate the **effective Einstein radius**, the radius of a circle enclosing the same area as the main outer lensing curve.

| Source redshift | Recalculated from the released maps | Simple model using published positions | [Paper, section III](https://arxiv.org/html/2612.25143v1#S3) |
| --- | ---: | ---: | ---: |
| 2 | 7.66″ | 6.82″ | 7.9 ± 0.8″ |
| 10 | 11.83″ | 9.02″ | 12 ± 1″ |

Using the released maps checks our calculations against the team's own model. The paper's abstract gives 7.6 ± 0.8″ at redshift 2. Both published intervals include 7.66″.

For the simpler model, we used 11 labeled positions from galaxies 1 and 2, assumed a common redshift of 1.454, and fitted a spherical lens with a uniform stretching effect called shear. We kept **all three images of galaxy 3** out of that fit. Starting with its first image, the model missed the other two by **1.96″ and 0.59″**. A model can recover a plausible overall scale and still put an image in the wrong place.

An earlier research experiment used a different, more permissive peak list. It matched light within 0.20″ of all 14 published positions, but 12 had multiple possible matches. Its arc search covered only eight positions and recovered no complete family automatically. The difference illustrates how the peak definition affects ambiguity.

## Find this field

> Use Skylog to search Roman program 1061 for F158 skycells within 1 arcminute of ICRS RA 52.737264°, Dec −52.4702655°. List the file sets and search IDs. Leave downloads unqueued.

[Compare the unresolved North case](north-field.md) · [Image and data credits](credits.md)
