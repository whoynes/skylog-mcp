# When should we stop measuring?

[Research gallery](README.md) · COSMOS Group 193 · Roman program 1049

We aimed to estimate a galaxy group's mass from tiny changes in the shapes of more distant galaxies. Before measuring that signal, we asked whether we had enough background galaxies, spread in enough directions, to detect it reliably.

## A field can be covered and still be too sparse

Roman's F062 and F158 images covered every sampled sky position in our footprint check. But only some sources had shapes and distance estimates suitable for the calculation. We used [COSMOS2020 Classic](https://arxiv.org/abs/2110.13923) to estimate which objects lay behind the group.

| Selection or check | Result |
| --- | ---: |
| Shapes in the ten rings around the group | 2,968 |
| Eligible background matches | 929 |
| Distinct background objects after duplicate removal | 909 |
| Rings with usable galaxies in fewer than 10 of 12 directions | 5 of 10 |

## How likely were we to detect a signal?

We chose a hypothetical mass contrast of **50 trillion solar masses** between the center and a surrounding region of sky. We required an 80% chance of detecting that signal above a fixed threshold. This was a design target, independent of the group's actual mass.

Given the measured shape noise and the assumed response to gravitational distortion, the forecast was **46.4%**. Tightening the matching radius from 1″ to 0.5″ changed it to 46.0%. A more optimistic response assumption improved the forecast but left the directional gaps.

We stopped the mass calculation. **No mass or upper limit follows from this exercise.** A real group could remain below the sensitivity of this method. More independent background shapes in the sparsely sampled directions would improve the experiment.

## Find this field

> Compare Roman F062 and F158 detector coverage for program 1049 within 6.36 arcminutes of ICRS RA 150.092250°, Dec +2.392956°. Use survey_region and show center file sets and any gaps. Use metadata only.

Try explaining why the footprint alone can't answer the question. [Group catalog fields at IRSA](https://irsa.ipac.caltech.edu/data/COSMOS/gator_docs/cosmos_xgroups_colDescriptions.html) · [Data credits](credits.md)
