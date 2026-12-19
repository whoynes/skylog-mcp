"""Offline, reproducible imaging of trusted local FITS files."""

import hashlib
import json
import math
import shutil
from collections.abc import Mapping
from pathlib import Path

import numpy as np
from astropy.io import fits
from PIL import Image
from PIL.PngImagePlugin import PngInfo

from ..upstream import IMAGING_FILTERS
from .imaging import align, composite, image, residual_rgb, roman_rgb, tangent
from .measurements import LIMIT, MAX_AXIS_RATIO, MIN_MAJOR_PX, THRESHOLD, measure
from .ridges import MAX_GROUPS, group_ridges

METHOD = "wfi-cutout/1.1"
DEMO_REQUEST = {"ra_deg": 150.0, "dec_deg": 2.0, "width_arcsec": 6.6}
ARC_REQUEST = {"ra_deg": 150.0, "dec_deg": 2.0, "width_arcsec": 19.2}
MAX_OUTPUT_BYTES = 64 * 1024**2


def _prepare(output):
    output = Path(output)
    if output.is_symlink() or (
        output.exists() and (not output.is_dir() or any(output.iterdir()))
    ):
        raise ValueError("Choose a new or empty output directory")
    parent = next(p for p in (output, *output.parents) if p.exists())
    if shutil.disk_usage(parent).free < 5_000_000_000 + MAX_OUTPUT_BYTES:
        raise OSError("Insufficient space for a study with a 5 GB reserve")
    output.mkdir(mode=0o700, parents=True, exist_ok=True)
    return output


def plan(
    images: Mapping[str, Path], *, ra_deg: float, dec_deg: float, width_arcsec: float
) -> dict:
    """Validate local headers and pin every input before producing any cutouts."""
    if not 1 <= len(images) <= 5 or not set(images).issubset(IMAGING_FILTERS):
        raise ValueError("Supply one to five distinct WFI imaging bands")
    for value in [ra_deg, dec_deg, width_arcsec]:
        if type(value) not in (int, float) or not math.isfinite(value):
            raise ValueError("Coordinates and width must be finite numbers")
    if not (0 <= ra_deg < 360 and -90 < dec_deg < 90 and 0 < width_arcsec <= 120):
        raise ValueError("Check ICRS degrees and width in (0,120] arcseconds")
    inputs = []
    for band, path in sorted(images.items()):
        with image(band, path) as (info, *_):
            inputs.append(info)
    if len({a["sha256"] for a in inputs}) != len(inputs):
        raise ValueError("One input was supplied under multiple bands")
    if len({a["synthetic"] for a in inputs}) > 1:
        raise ValueError("Keep synthetic experiments separate from observations")
    scale = min(a["scale_arcsec"] for a in inputs)
    # Smallest odd grid that covers the requested field at the finest pixel scale.
    size = 1 + 2 * math.ceil((width_arcsec / scale - 1) / 2 - 1e-8)
    if not 15 <= size <= 1023:
        raise ValueError(
            "Adjust width to cover 15–1023 pixels at the finest input scale"
        )
    return {
        "method": METHOD,
        "request": {
            "ra_deg": float(ra_deg),
            "dec_deg": float(dec_deg),
            "width_arcsec": float(width_arcsec),
        },
        "inputs": inputs,
        "shape": [size, size],
        "scale_arcsec": scale,
        "realized_width_arcsec": size * scale,
        "synthetic": inputs[0]["synthetic"],
        "max_output_bytes": MAX_OUTPUT_BYTES,
    }


def _artifact(path, mime):
    with path.open("rb") as stream:
        sha = hashlib.file_digest(stream, "sha256").hexdigest()
    return {
        "id": path.stem,
        "filename": path.name,
        "bytes": path.stat().st_size,
        "sha256": sha,
        "mime_type": mime,
    }


def analyze(
    images: Mapping[str, Path],
    *,
    ra_deg: float,
    dec_deg: float,
    width_arcsec: float,
    output: Path,
) -> dict:
    """Write a cutout and its evidence into a fresh directory. No database required."""
    record = plan(images, ra_deg=ra_deg, dec_deg=dec_deg, width_arcsec=width_arcsec)
    output = _prepare(output)
    size = record["shape"][0]
    scale = record["scale_arcsec"]
    grid = tangent(ra_deg, dec_deg, size, scale)
    inputs = record["inputs"]
    planes = {a["band"]: align(images[a["band"]], a, grid, size) for a in inputs}
    valid = np.logical_and.reduce([np.isfinite(plane) for plane in planes.values()])
    score, candidates, counts, reason = measure(planes, valid, grid, scale)
    groups = group_ridges(score, candidates, scale, limit=None)
    ridges = groups[:MAX_GROUPS]
    counts["ridge_groups"] = len(groups)
    counts["ridges_returned"] = len(ridges)
    counts["unavailable_shapes"] = sum(
        "shape_unavailable" in c["flags"] for c in candidates
    )
    flags = []
    if not valid.all():
        flags.append("incomplete_common_coverage")
    if not all(a["has_dq"] for a in inputs):
        flags.append("missing_quality_mask")
    if not all(a["has_filter"] for a in inputs):
        flags.append("operator_supplied_filter")
    if not all(a["crds_context"] for a in inputs):
        flags.append("missing_calibration_context")
    if counts["positive_peaks"] > LIMIT:
        flags.append("candidate_limit")
    if len(groups) > MAX_GROUPS:
        flags.append("ridge_limit")
    if reason:
        flags.append(reason)

    primary = fits.PrimaryHDU()
    primary.header["SYNTHET"] = record["synthetic"]
    primary.header["METHOD"] = METHOD
    hdus = fits.HDUList([primary])
    for item in inputs:
        band = item["band"]
        plane = planes[band]
        item["usable_pixels"] = int(np.isfinite(plane).sum())
        h = fits.ImageHDU(plane, grid.to_header(), name=band)
        h.header["BUNIT"] = "MJy/sr"
        h.header["FILTER"] = band
        h.header["INHASH"] = item["sha256"]
        hdus.append(h)
    hdus.append(fits.ImageHDU(valid.astype("uint8"), grid.to_header(), name="VALID"))
    hdus.writeto(output / "aligned.fits")
    artifacts = [_artifact(output / "aligned.fits", "application/fits")]
    kind = "Synthetic demonstration" if record["synthetic"] else "Local FITS"
    displays = [
        ("observed", composite(planes.values(), valid)),
        ("residual", residual_rgb(score)),
    ]
    if valid.all() and {"F062", "F106", "F158", "F213"} <= planes.keys():
        displays.append(("roman_rgb", roman_rgb(planes)))
    for name, raster in displays:
        path = output / (name + ".png")
        info = PngInfo()
        info.add_text(
            "Description", f"Skylog {METHOD} / {kind} / {name} / display only"
        )
        with path.open("xb") as stream:
            Image.fromarray(raster).save(stream, format="PNG", pnginfo=info)
        artifacts.append(_artifact(path, "image/png"))

    record.update(
        schema="skylog.imaging/1",
        status="insufficient_evidence" if reason else "partial" if flags else "ok",
        flags=flags,
        counts=counts,
        candidates=candidates,
        ridges=ridges,
        artifacts=artifacts,
        parameters={
            "threshold": THRESHOLD,
            "limit": LIMIT,
            "ridge_limit": MAX_GROUPS,
            "aperture_px": 3,
            "sky_annulus_px": [5, 7],
            "max_axis_ratio": MAX_AXIS_RATIO,
            "min_major_sigma_px": MIN_MAJOR_PX,
        },
        assumptions=[
            "Grid x increases west, y north, with zero-based FITS pixel centres. PNG rows run north to south.",
            "Bilinear resampling of calibrated MJy/sr. DQ must be zero where supplied.",
            "A score is median local contrast in robust scatter units. It is not a probability.",
            "Peaks can blend or fragment. Aperture fluxes lack PSF and aperture corrections.",
            "Elongation is a visual follow-up flag. Trails, blends and edge-on galaxies can mimic arcs.",
            "Curved groups link peaks by light and geometry alone. Spiral arms can pass. Faint, smooth or fragmented arcs can be missed.",
            "A single field cannot establish a common source, distance, redshift or lens mass.",
            "Resampling correlates noise. No calibrated flux uncertainties are available.",
        ],
        next_tests=[
            "Check detector masks, calibration and alignment.",
            "Compare independent exposures and nearby sources.",
            "Test against unrelated fields, diffraction spikes, trails and spiral arms.",
        ],
    )
    # This completion marker is deliberately last.
    with (output / "record.json").open("x", encoding="utf-8") as stream:
        json.dump(record, stream, allow_nan=False, sort_keys=True, indent=2)
        stream.write("\n")
    return record


def inspect(record: dict, candidate_id: str) -> dict:
    """Return one measured peak and its limits from a supplied record."""
    for row in record["candidates"]:
        if row["id"] == candidate_id:
            return {
                **row,
                "method": record["method"],
                "study_flags": record["flags"],
                "synthetic": record["synthetic"],
                "assumptions": record["assumptions"],
                "next_tests": record["next_tests"],
            }
    raise ValueError("unknown_candidate")


def demo(directory: Path) -> dict[str, Path]:
    """Create three small, explicitly synthetic images of the same three sources."""
    target = _prepare(directory)
    rng = np.random.default_rng(1917)
    yy, xx = np.indices((81, 81))
    images = {}
    for band, dx, dy, amplitudes in [
        ("F062", 2, -1, (1.2, 0.8, 0.3)),
        ("F158", 0, 0, (0.8, 1.5, 0.4)),
        ("F213", -1, 2, (0.5, 1.4, 1.0)),
    ]:
        a = 0.2 + rng.normal(0, 0.008, size=xx.shape)
        sources = [(0, 0, 1.25, 1.25), (-14, 10, 2.5, 0.75), (15, 5, 1.25, 1.25)]
        for (x, y, sx, sy), amp in zip(sources, amplitudes, strict=True):
            r2 = ((xx - 40 - dx - x) / sx) ** 2 + ((yy - 40 - dy - y) / sy) ** 2
            a += amp * np.exp(-r2 / 2)
        grid = tangent(DEMO_REQUEST["ra_deg"], DEMO_REQUEST["dec_deg"], 81, 0.11)
        grid.wcs.crpix += [dx, dy]
        hdu = fits.PrimaryHDU(a.astype("f4"), grid.to_header())
        hdu.header.update(
            BUNIT="MJy/sr", FILTER=band, SYNTHET=True, CRDS_CTX="synthetic"
        )
        mask = fits.ImageHDU(np.zeros(a.shape, dtype="uint8"), name="DQ")
        path = target / f"{band}.fits"
        fits.HDUList([hdu, mask]).writeto(path)
        images[band] = path
    return images


def arc_demo(directory: Path) -> dict[str, Path]:
    """A curved filament and a straight streak. No lens or sky data."""
    target = _prepare(directory)
    rng = np.random.default_rng(145)
    y, x = np.mgrid[-100:101, -100:101]
    grid = tangent(ARC_REQUEST["ra_deg"], ARC_REQUEST["dec_deg"], len(y), 0.1)
    knots = 1 + 0.5 * np.cos(np.pi * x / 6)
    taper = np.exp(-0.5 * (np.maximum(abs(x) - 37, 0) / 2) ** 2)
    curve = knots * taper * np.exp(-0.5 * ((y + 36 - 0.008 * x**2) / 1.1) ** 2)
    streak = knots * taper * np.exp(-0.5 * ((y - 56) / 1.1) ** 2)
    center = np.exp(-(x**2 + y**2) / 72)
    images = {}
    for band, blue in zip(
        ("F062", "F106", "F158", "F213"), (1.0, 0.85, 0.6, 0.4), strict=True
    ):
        field = blue * curve + 0.5 * streak + (2 - blue) * center
        field += rng.normal(0, 0.01, field.shape)
        hdu = fits.PrimaryHDU(field.astype("f4"), grid.to_header())
        hdu.header.update(
            BUNIT="MJy/sr", FILTER=band, SYNTHET=True, CRDS_CTX="synthetic"
        )
        path = target / f"{band}.fits"
        mask = fits.ImageHDU(np.zeros(field.shape, dtype="uint8"), name="DQ")
        fits.HDUList([hdu, mask]).writeto(path)
        images[band] = path
    return images
