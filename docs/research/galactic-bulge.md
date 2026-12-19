# Why did the star count change?

[Research gallery](README.md) · Galactic bulge · Roman program 1054 · Study H-001

![Crowded field toward the Galactic bulge and a magnified inset showing two nearby peaks.](../assets/bulge.png)

*One F146 exposure, with a 35 × 35 pixel inset. The two catalog entries are neighbors on the sky. We do not know whether they form a physical pair.*

Imagine counting stars twice in just over a minute of exposure time per frame. The first image has thousands fewer catalog entries than the second. Did telescope movement make faint stars harder to detect?

## Try it yourself

> Search Roman program 1054, detector WFI01, filter F146. Find visit 0105401002001001001, exposures 0001 and 0002. Compare their guide modes, truncation flags and exposure times. Give me the search criteria and file set names. Use metadata only.

Both observations on September 15, 2026 were unguided, both were flagged as truncated and each had a nominal integration of 66.41 seconds. To inspect the image, follow the [detector cutout walkthrough](../bulge.md). A detector position needs only the image. Centering on catalog labels also retrieves the catalog.

## Change one counting rule

| Discovery pair | First exposure | Second exposure |
| --- | ---: | ---: |
| Telescope attitude scatter, including roll | 1.894″ | 0.196″ |
| All catalog entries | 19,158 | 26,172 |
| Entries in the detector interior | 17,091 | 23,346 |
| Interior entries with detection significance at least 10 | 5,670 | 3,887 |

The first exposure had more motion and fewer detections overall. **The comparison reverses** when we count only detections above the stricter threshold in the interior. Motion can change the measured significance of a source. A single trailed star can also produce several detections. Counting entries cannot tell us how many real stars we missed.

## What happened on other visits?

In [29 follow-up pairs](../../research/h001/motion.json), the exposure with more estimated motion had fewer entries 28 times. The follow-up used projected telescope motion, a different measure from the total attitude scatter above. One detail limits the conclusion. The higher-motion exposure **always came first**. A change linked to exposure order could mimic the result.

The next useful comparison would be a similar visit in which the second exposure moved more. [Read the full study and reproduction steps](../../research/h001/README.md) · [Image and data credits](credits.md)
