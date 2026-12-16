# Skylog MCP research checklist

This checklist keeps the original feature numbers so later runs can refer to them. Checked boxes describe working capabilities. A parent stays open until its full test passes.

## Next research run

Start with a position, search one filter and inspect the footprint. Check the cache budget before requesting a catalog. Save the search ID, file set, method, counterevidence and unresolved questions. Keep scheduling outside the server.

- [x] Search single exposures and stacked skycells separately. Page in file name order, retain the search criteria and exclude stacks from detector comparisons.
- [x] **4** Summarize coverage per filter across all pages, including gaps and overlapping tiles.
  - [x] Search by ICRS position and radius across programs for exposures or stacks.
- [ ] **5** Track newly released data using an archive publication timestamp and a deduplicated cursor. Late releases can have old observation dates.
  - [x] Search detector visits starting after a UTC date without a program number.
- [x] **19** Add a dry run for operator-approved eviction. Verify hashes and preserve provenance and shared files.
  - [x] Show the staged and reserved byte totals, remaining catalog quota, queue count and largest jobs. Direct downloads and temporary files fall outside this accounting.
- [ ] **6** Plan a region across filters. Deduplicate tiles, estimate bytes from product manifests, subtract cache hits and reject over-budget plans before queueing.
  - [x] Estimate local skycell catalog costs against a supplied budget with verified cache hits. Queue admission and reservations remain open.
- [x] **7** Count and filter staged sources by cone, flags and allowlisted columns. Return bounded samples and rejection counts.
- [x] **8** Join filters by position with separation, unmatched rows and ambiguous matches.
- [ ] **16** Attach figures, code and results to ledger entries in managed storage. Verify checksums on read, enforce size limits and test recovery after restart.
- [ ] **40** Explain product columns, units and flag bits using versioned archive definitions. Report unknown bits explicitly.
  - [x] [Explain single-band WFI selection fields](catalog-analysis.md#explain-a-source-catalog-column) for romancal 0.20.2 and 1.2.0, including signed image flags, unknown masks and conflicts between documentation and code. Other products and releases remain open.

## From exposures to spectra

- [x] **34a** Discover GRISM exposures, return aperture angles and visit times and prevent mistaken imaging catalog requests.
- [ ] **34** Extract a target spectrum with a calibrated trace, wavelength and flux units, errors, quality masks and contamination estimates. Validate on stars and compare independent rolls. Preserve upper limits and failed extractions.

Check repeatability across orientations and retain inconclusive results. A footprint match alone cannot establish trace coverage. See the [STScI WFI reference](https://roman-docs.stsci.edu/roman-instruments/the-wide-field-instrument/observing-with-the-wfi/wfi-quick-reference).

## Images and identification

- [ ] **1** Return a one-arcminute skycell cutout with WCS and quality masks. Measure bytes transferred and abort if a server ignores a range request.
- [ ] **2** Align three filters on one grid and export a color PNG with optional contours and a documented stretch.
- [ ] **3** Align two exposures of one position and show a shared scale and invalid pixels.
- [ ] **9** List overlapping observations from other missions with instrument, filter and duration.
- [ ] **10** Query SIMBAD, NED and VizieR by cone. Cite identifiers and redshifts and distinguish outages from empty results.
- [ ] **11** Cross-match staged sources to a reference catalog and report angular separations and competing matches.
- [ ] **12** Pin reusable cluster, group and bright-star lists with versions and checksums.
- [ ] **37** Expose star labels, flags and segmentation. Apply the same glare mask to sources and random points.
- [ ] **38** Browse Roman CGI separately by star, date and visit type. Preview a processed frame with its product level.

## Research continuity

- [ ] **13** Store candidate positions, pictures, checks and status changes with an audit trail.
- [ ] **14** Resolve aliases to one coordinate record with a source and epoch.
- [ ] **15** Search prior entries by object, cone, keyword and status with stable IDs.
  - [x] Search the full note history for a literal keyword, ignoring case. Return the most recent matching entries with IDs.
- [ ] **17** Link corrections to the original entry and show both the current conclusion and history.
- [ ] **18** Generate a handoff with inputs, methods, rejected claims, missing controls and next test.
- [ ] **20** Register a prediction and pass criteria before recording a test result. Preserve the timestamps.
- [ ] **30** Count trials per dataset and label exploratory and confirmatory analyses.
- [ ] **35** Compare epochs with matched depth, alignment and motion controls.
- [ ] **36** Save positions and list new coverage since a supplied timestamp on request.
- [ ] **39** Rerun a saved method on new data on request and record the change from the prior result.

## Weak lensing

A detectable shear signal does not establish a displaced mass center. Record how the center changes with selection and noise assumptions.

- [ ] **21** Audit selection cuts for stars, blends and false detections near bright galaxies.
- [ ] **22** Measure shapes from pixels with a point-spread-function model, flags and uncertainties.
- [ ] **23** Calibrate each shape method against simulations and require versioned response factors for fits. Avoid a universal correction from one field.
- [ ] **24** Estimate source redshift distributions using matched optical and Roman photometry and propagate uncertainty.
- [ ] **25** Fit tangential and cross shear with single and multiple halos and spatially correlated errors.
- [ ] **27** Return star, cross-shear, random-position, rotation, shift and split-sample controls alongside every fit.
- [ ] **26** Pair each mass map with its noise map, mask, smoothing scale and coordinate grid.
- [ ] **28** Stack a registered lens sample with weights and per-lens contributions.
- [ ] **29** Compare aperture light, member selection and available gas maps on a common sky grid.
- [ ] **31** Provide simulation predictions with source, cosmology and applicable mass and redshift range.
- [ ] **32** Estimate enclosed mass under an explicit lens model using arc radius and both redshifts.
- [ ] **33** Repeat a measurement with independent shape catalogs and identify shared inputs.

## Optional merger studies

- [ ] **41** Detect map peaks with positional uncertainty and a search-wide false-alarm estimate.
- [ ] **42** Compare mass, galaxy-light and X-ray centers with registration errors and joint uncertainty.
- [ ] **43** Subtract a stated mass-to-light prediction and map residuals and noise.
- [ ] **44** Match an independently selected merger list to Roman footprints.
- [ ] **45** Compare offsets with cited cold-dark-matter predictions and published constraints.

## Engineering handoff

[Catalog selection and matching](catalog-analysis.md) and the
[cache preview](operations.md#preview-cache-eviction) are available. Keep each
file digest with the selection criteria and check ambiguity in both directions.
[Regional coverage and dry-run estimates](region-survey.md) preserve page IDs and
flag incomplete selections. Next, revalidate costs at queue admission under
concurrent workers and pin flag definitions before interpreting masks.
Keep the [independent numerical checks](science-checks.md) with each method.
Test grouped uncertainty estimates before reporting any lensing significance.

## End-to-end check

A fresh agent should recover the field from the ledger, identify the input tiles, reproduce the shear measurement and its controls, and explain which claims changed. Record elapsed time, transferred bytes, peak storage and any step that still required an external script. A different result is useful if the inputs and reasoning are traceable.
