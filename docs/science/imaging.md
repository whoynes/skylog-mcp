# Explore a local sky field

Try the three-filter example before using your own images. From the Skylog checkout run

```sh
uv run --locked --no-dev skylog science demo
```

Once dependencies are installed, the analysis works offline without an assistant or database. The command returns a run ID and output directory. Use `--desktop` after `demo` for the desktop plugin's study directory.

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
- This method, `wfi-cutout/1.0`, has no download step. It cannot correct an erroneous WCS or validate the accuracy of a calibration.

## Reading the measurements

The output tangent grid increases west and north. Candidate positions use zero-based FITS pixel centres. PNG rows run from north to south. Bilinear resampling requires every contributing native pixel to be usable. Each aligned FITS band preserves its own mask as NaNs. The `VALID` extension marks overlap across all bands. Each display band gets its own median subtraction and asinh stretch. The shortest and longest bands supply blue and red, with the mean supplying green. These are illustrative colours.

**Peak selection.** In each band subtract the 13 × 13 local mean from a 3 × 3 mean. Require complete inner coverage and at least 75% outer coverage across the filters. Divide each median-centred contrast by 1.4826 times its median absolute deviation, then take the median across filters. The score ranks contrast. It carries no calibrated probability. Fewer than 64 supported pixels or a zero scatter in any band leads to `insufficient_evidence`.

Skylog returns at most 100 local maxima above or equal to 5.5, with the total positive and inverted counts recorded separately. Inverted peaks include subtraction artifacts. Several peaks may describe the same object. A neighbouring peak within ten pixels triggers a crowding flag. The procedure has no deblender.

**Brightness.** The reported aperture flux adds the background-subtracted surface brightness inside a radius of three pixels. It uses the median from five to seven pixels as sky and converts to nJy with the grid pixel solid angle. A missing aperture pixel or fewer than 50 usable sky pixels gives a null flux. These measurements lack aperture corrections, point-spread-function matching and covariance-aware uncertainties.

**Shape.** Within five pixels of each peak, Skylog computes second moments of the positive part of the summed sky-subtracted light. The axis ratio is the minor spread divided by the major spread. An axis ratio at most 0.5 and a major spread of at least 1.5 pixels trigger `elongated_candidate`. The orientation runs east of north modulo 180°. Near-round features have no reported orientation. Missing shape support produces a null decision.

This is a simple visual screening rule. Trails, nearby components, diffraction spikes and edge-on galaxies can all pass. Check the original exposures, detector quality and telescope motion. Seek independent observations before making a physical claim.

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
