# Which peaks deserve a closer look?

[Research gallery](README.md) · Abell 3128 field · Roman program 1061

Most distant galaxies look a little stretched even without gravitational lensing. One way to look for a lens is to ask whether many galaxies curve around the same point. Gravity can create a subtle pattern across a field much wider than any one galaxy.

[![The Abell 3128 field shows six labeled peaks in tangential alignment, a control map and a relative density estimate. P01 is brightest in the large panel.](../assets/abell-3128.jpg)](../assets/abell-3128.jpg)

*The colors represent calculations from galaxy shapes. Gray areas lack enough usable measurements. The small panels show the alignment at a 45° offset and an estimate of relative projected density.*

## Read the map

We started with **202,426** measured shapes. Matching to ESA's [Euclid DR1](https://arxiv.org/abs/2611.16510) helped us select likely background galaxies by their colors. We kept 29,304 rows after requiring a clean match within 0.35″, a galaxy classification, an estimated redshift above 0.8 and quality cuts. Retaining only the closest match for each Euclid object left 29,086 distinct matches.

At each point in the main panel we measured how strongly the galaxies lined up tangentially within six arcminutes. The strongest weighting falls about 4.24 arcminutes from the center. That's well outside a 45-arcsecond close-up.

To see how often a high peak could arise by chance, we shuffled the **directions** of the galaxy shapes while keeping their positions and elongations fixed. We recorded the highest peak anywhere in each randomized map.

| Peak | Score in the six-arcminute map | Randomized maps with a peak at least as high | Earlier search across four scales |
| --- | ---: | ---: | ---: |
| P02 | 4.42 | 0 of 199 | 27 of 199 |
| P03 | 4.03 | 8 of 199 | 64 of 199 |

Searching several scales gives chance alignments more opportunities to look convincing. Zero in 199 trials still leaves uncertainty. In an earlier check using two disjoint halves of the sample, **only P01** passed the search in both halves.

## Why distance matters

Several clusters overlap along this line of sight, as [Finner and colleagues](https://arxiv.org/abs/2612.25358) show with an independent analysis of the same field. Our shape calculation assumes how much ellipticity responds to lensing and combines galaxies at different distances. It can guide a closer look. It cannot give an absolute mass or establish that a particular feature is a lensed image.

For example, the optical center of [North](north-field.md) lies 32.2″ from P03. Treating the two centers as identical would move the center of a 45″ image outside its original frame.

## Find this field

> Use Skylog's survey_region to compare F106 and F158 skycell coverage in program 1061 within 6 arcminutes of ICRS RA 52.479167°, Dec −52.580556°. Set budget_bytes to 0. Explain any gaps and whether the search was complete.

This checks a small part of the mapped region. [How to read coverage estimates](../region-survey.md) · [Image and data credits](credits.md)
