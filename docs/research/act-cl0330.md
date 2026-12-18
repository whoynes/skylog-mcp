# How can one galaxy appear several times?

[Research gallery](README.md) · ACT-CL J0330−5227 · Roman program 1061

A massive cluster can bend light along several paths from the same background galaxy to our telescope. Each path can stretch the image in a different direction. In this field, two bright spots, or **knots**, give us a way to follow the pattern.

![Blue arc around the bright central galaxy in the 45 arcsecond Roman composite.](../assets/act.jpg)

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

One more caution is visible in the detection counts. Skylog matched light within 0.20″ of all 14 published positions, but 12 had multiple possible matches. Its arc search covered only eight positions and recovered no complete family automatically. The authors' assignments remain essential to this comparison.

## Find this field

> Use Skylog to search Roman program 1061 for F158 skycells within 1 arcminute of ICRS RA 52.737264°, Dec −52.4702655°. List the file sets and search IDs. Leave downloads unqueued.

[Compare the unresolved North case](north-field.md) · [Image and data credits](credits.md)
