# Roman research checklist

Use this checklist to repeat a measurement with [Skylog](../README.md#tools). Keep a separate record for each investigation in your chat or notebook.

## Choose the field

- [ ] Record the question, expected result, sample, denominator and a result that would challenge the interpretation. For a blind test, record the measurement before consulting published positions.
- [ ] Verify the target identifier, ICRS coordinates and epoch. If a separate catalog supplied the position, cite the catalog entry.
- [ ] Check [coverage by filter](region-survey.md). Record incomplete searches, missing footprints and whether the chosen exposure covers the center. Distinguish individual exposures from stacks that may share pixels.
- [ ] Save the exact search, query time, file sets, visit dates, filters, exposure times, guide modes, truncation flags and calibration versions. File creation and visit times cannot establish the public release date.
- [ ] Check `cache_status` and [transfer limits](field-guide.md#control-downloads) before requesting products. Keep the input checksums.

## Check the measurement

- [ ] For a [catalog count](catalog-analysis.md), verify units and flag definitions. Save the selected and total counts, cuts and rejection breakdown. Change one cut at a time.
- [ ] For a position match, report the radius in arcseconds, competing matches and missed detections in each direction. Repeat with a plausible alternate radius and a shifted control.
- [ ] For an [image](bulge.md), inspect a clean view before overlays. Check bright neighbors, missing pixels and detector artifacts. Compare a separate visit and a control field with similar depth and crowding. Native detector views can differ in orientation and sampling.
- [ ] For a [registered FITS study](studies.md), save the run ID, record checksum, input masks and synthetic status. Compare reference positions only after measurement. Include masked locations and ambiguous matches.
- [ ] For GRISM or PRISM metadata, check visits and aperture angles. Trace coverage, contamination and line identification require a separate spectral analysis.

## Hand off the result

- [ ] Report the strongest competing explanation, contrary evidence, missing controls and next test. Distinguish an analysis of the same observations from an independent observation. [Scientific limits](limitations.md)
- [ ] Give a fresh session the query, IDs, hashes and selection. [Replay a count](field-guide.md#repeat-a-measurement), check the same pixels and explain any differences. Keep the earlier record if inputs or conclusions change.

[Independent numerical checks](science-checks.md) · [Research skill](../src/skylog/plugin/skills/skylog-research/SKILL.md)
