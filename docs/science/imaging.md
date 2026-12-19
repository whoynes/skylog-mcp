# Explore a local sky field

This guide covers **registered FITS studies**. For a first look at a public Roman exposure, use [the detector cutout walkthrough](../bulge.md). That workflow uses native detector pixels. The FITS workflow below aligns calibrated images on a common grid.

Try the three-filter example before using your own images. From the Skylog checkout in a macOS or Linux terminal, run

```sh
export SKYLOG_STUDIES_DIR="$HOME/.local/share/skylog/studies"
uv run --locked --no-dev skylog science demo
```

Once dependencies are installed, the analysis works offline without an assistant. The command returns a run ID and output directory. Keep the same folder set for every `skylog science` command.

To enable the seven optional `science_*` tools, set `SKYLOG_STUDIES_DIR` to that same absolute path in your standalone MCP client's server environment, then restart the server. Check `science_status` for `synthetic-demo`. See [the connection example](../studies.md#ask-your-assistant) for settings and sharing limits.

The **synthetic** field contains two round spots and one long oval. The three filters start slightly offset from one another. Skylog aligns them and should return three peaks with one `elongated_candidate`. The oval illustrates why an arc-like appearance alone cannot establish a gravitational lens. The example contains no gravitational lens.

Open `observed.png` to see the aligned field, then `residual.png` to see compact positive features in cyan and negative contrast in amber. Missing or unscored pixels appear slate. A bright object can leave negative lobes after local background subtraction. Inspect `record.json` for measured positions, per-filter fluxes, input checksums, masks, limits and artifact digests. The aligned surface brightness and coverage mask are in `aligned.fits`.

## Bring a calibrated cutout

For example, replace the paths and sky coordinates below with values from your own files.

```sh
uv run --locked --no-dev skylog science register field-a \
  --image F106=blue.fits --image F158=red.fits \
  --ra 150.0 --dec 2.0 --width 10 --objective "Inspect elongated features"
uv run --locked --no-dev skylog science plan field-a
uv run --locked --no-dev skylog science run field-a
```

Registration saves private snapshots. Review the plan before running. Use a new identifier for a new crop or calibration. Only an operator at the local command line can supply file paths. The assistant works with registered identifiers.

- Provide one to five trusted uncompressed FITS files, one per band. Available labels are F062, F087, F106, F129, F146, F158, F184 and F213. Native Roman ASDF data require calibration and export to supported files separately.
- Each file must be at most 128 MiB and contain a two-dimensional floating point primary image or one `SCI` extension, up to 4096 pixels per side. The science header needs `BUNIT = 'MJy/sr'` and a rectified ICRS tangent projection with RA then Dec. A supplied `FILTER` header must match the band. Compare `CRDS_CTX` and `CAL_VER` across files and check known calibration limitations.
- When present, the integer `DQ` extension must match the science image. Every nonzero flag excludes that pixel. Missing DQ is recorded as a limitation. Nonfinite values are always masked.
- Give coordinates in ICRS degrees and the square width in arcseconds, up to 120″. The finest nominal input scale sets the output sampling. Skylog rounds up to an odd width of 15–1023 pixels. Reduce the width for an oversized request. Registration and execution check for a 5 GB disk reserve plus space for their outputs.
- This method, `wfi-cutout/1.1`, has no download step. It cannot correct an erroneous WCS or validate the accuracy of a calibration.

## Reading the measurements

The output tangent grid increases west and north. Candidate positions use zero-based FITS pixel centres. PNG rows run from north to south. Bilinear resampling requires every contributing native pixel to be usable. Each aligned FITS band preserves its own mask as NaNs. The `VALID` extension marks overlap across all bands. Each display band gets its own median subtraction and asinh stretch. The shortest and longest bands supply blue and red, with the mean supplying green. These are illustrative colours.

**Peak selection.** In each band subtract the 13 × 13 local mean from a 3 × 3 mean. Require complete inner coverage and at least 75% outer coverage across the filters. Divide each median-centred contrast by 1.4826 times its median absolute deviation, then take the median across filters. The score ranks contrast. It carries no calibrated probability. Fewer than 64 supported pixels or a zero scatter in any band leads to `insufficient_evidence`.

Skylog returns at most 300 local maxima above or equal to 5.5, with the total positive and inverted counts recorded separately. Inverted peaks include subtraction artifacts. Several peaks may describe the same object. A neighbouring peak within ten pixels triggers a crowding flag. The procedure has no deblender.

**Brightness.** The reported aperture flux adds the background-subtracted surface brightness inside a radius of three pixels. It uses the median from five to seven pixels as sky and converts to nJy with the grid pixel solid angle. A missing aperture pixel or fewer than 50 usable sky pixels gives a null flux. These measurements lack aperture corrections, point-spread-function matching and covariance-aware uncertainties.

**Shape.** Within five pixels of each peak, Skylog computes second moments of the positive part of the summed sky-subtracted light. The axis ratio is the minor spread divided by the major spread. An axis ratio at most 0.5 and a major spread of at least 1.5 pixels trigger `elongated_candidate`. The orientation runs east of north modulo 180°. Near-round features have no reported orientation. Missing shape support produces a null decision.

This is a simple visual screening rule. Trails, nearby components, diffraction spikes and edge-on galaxies can all pass. Check the original exposures, detector quality and telescope motion. Seek independent observations before making a physical claim.

## Look for curved groups

Many parts of an arc can be almost round. Skylog also checks for sequences of at least four peaks with measurable position angles, axis ratios at most 0.8 and major spreads of at least 1.5 pixels. These are looser shape requirements than the single-peak rule.

Two peaks must be within 39 pixels, agree with the connecting direction to within 20° at each end and be mutual nearest qualifying neighbors in that direction. Skylog samples the segment at half-pixel intervals and compares it to parallel paths four pixels away. The segment needs contrast of at least 3 throughout. At two thirds of samples or more the center must exceed both sides. A nonfinite sample breaks the link.

An open path must span at least 12 pixels and depart from its endpoint chord by at least 1.5 pixels. Its total change of direction must be 15–100°, with no bend greater than 30° or more than 15° of extra back-and-forth turning. Skylog reports the longest 12 groups and the total before that cap. Length is the sum of straight distances between peak centers at the output grid scale. It estimates the sampled path only. Nearby peaks, the input sampling and the peak cap can change the grouping. No mass or lens model enters this screen.

## Interpret the previews

Use `science_artifact` with `artifact_id="observed"` for the unmarked view first. Then set `markers` to `peaks`, `ridges` or `both`. A white outline indicates focus. Scales and orientation appear on marked previews at least 128 pixels across. `zoom` accepts integers 1–8. Skylog keeps group ends in frame, so a large group may reduce the requested zoom. Upscaling repeats pixels. Read the delivered angular width in `preview.width_arcsec`.

The optional `roman_rgb` preview requires complete common coverage and F062, F106, F158 and F213. It uses [Figure 1’s channel assignment](https://arxiv.org/html/2612.25143v1#S2.F1) and a Skylog display stretch. After subtracting the field median of each band, the red, green and blue planes are F213, F158 and F062 + F106. Each is smoothed with a five-sample Gaussian per axis (σ = 0.65 pixel), clipped below zero, multiplied by 6.5, 6.3 and 9 respectively, and displayed with an inverse hyperbolic sine stretch. These choices affect display alone.

## Check reference positions

Finish the run before bringing in external positions. Give `science_compare_positions` the run ID, a radius in (0, 5] arcseconds and one to 32 uniquely labeled ICRS positions. For example, use this reference list with the synthetic demo.

```json
[{"label":"center","ra_deg":150.0,"dec_deg":2.0}]
```

Coverage applies to the nearest native pixel in the aligned image. Masked or out-of-frame references are reported separately. The tool measures spherical distances to all retained positive peaks, counts all matches and lists up to five per position. The nearest reported peak can lie outside the radius. Check `within_radius`. Different references can share one peak. Distinct nearest peaks, alternative counts and the denominator matter. The comparison leaves the run unchanged.

## Python use

```python
from pathlib import Path
from skylog.science import analyze, inspect, plan

images = {"F106": Path("blue.fits"), "F158": Path("red.fits")}
field = dict(ra_deg=150.0, dec_deg=2.0, width_arcsec=10)
print(plan(images, **field))
record = analyze(images, **field, output=Path("new-study"))
if record["candidates"]:
    print(inspect(record, record["candidates"][0]["id"]))
```

Choose a new or empty output directory. The Python API creates a standalone record. Use the command-line workflow above to register and review studies through MCP.
