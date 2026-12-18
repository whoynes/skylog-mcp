"""Read bounded local surface-brightness images and align them on one TAN grid."""

import hashlib
import re
from contextlib import contextmanager
from pathlib import Path

import numpy as np
from astropy.io import fits
from astropy.wcs import WCS
from astropy.wcs.utils import proj_plane_pixel_scales

BANDS = ("F062", "F087", "F106", "F129", "F146", "F158", "F184", "F213")
MAX_INPUT_BYTES = 128 * 1024**2
MISSING = (30, 41, 59)


def tangent(ra_deg, dec_deg, size, scale_arcsec):
    grid = WCS(naxis=2)
    grid.wcs.ctype = ["RA---TAN", "DEC--TAN"]
    grid.wcs.crpix = [(size + 1) / 2] * 2
    grid.wcs.crval = [ra_deg, dec_deg]
    grid.wcs.cdelt = [-scale_arcsec / 3600, scale_arcsec / 3600]
    return grid


def _calibration(header, key):
    value = header.get(key)
    return (
        value
        if isinstance(value, str) and re.fullmatch(r"[\w.-]{1,64}", value)
        else None
    )


@contextmanager
def image(band, path):
    """Plan and execution share the exact same input checks. Never follow a URL."""
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise ValueError("Use a regular local FITS file")
    with path.open("rb") as stream:
        length = stream.seek(0, 2)
        stream.seek(0)
        if length > MAX_INPUT_BYTES or stream.read(9) != b"SIMPLE  =":
            raise ValueError("Expected uncompressed FITS of at most 128 MiB per band")
        stream.seek(0)
        sha = hashlib.file_digest(stream, "sha256").hexdigest()
        stream.seek(0)
        with fits.open(stream, memmap=False) as hdus:
            science = [h for h in hdus if h.name == "SCI"]
            quality = [h for h in hdus if h.name == "DQ"]
            if len(science) > 1 or len(quality) > 1:
                raise ValueError("Expected one science plane and at most one DQ plane")
            plane = science[0] if science else hdus[0]
            dq = quality[0] if quality else None
            for h in [plane, *quality]:
                if type(h) not in (fits.PrimaryHDU, fits.ImageHDU) or len(h.shape) != 2:
                    raise ValueError("Expected 2D FITS image planes")
                if not all(2 <= n <= 4096 for n in h.shape) or h.shape != plane.shape:
                    raise ValueError(
                        "Use matching SCI and DQ images up to 4096 pixels per side"
                    )
            if dq is not None and dq.header["BITPIX"] < 0:
                raise ValueError("DQ must contain integer quality flags")
            header = plane.header
            if str(header.get("BUNIT", "")).replace(" ", "") != "MJy/sr":
                raise ValueError(
                    "A calibrated surface brightness BUNIT of MJy/sr is required"
                )
            if header["BITPIX"] not in (-32, -64):
                raise ValueError("Use floating-point calibrated science images")
            markers = []
            for h in (hdus[0].header, header):
                if h.get("FILTER", band) != band:
                    raise ValueError("FILTER disagrees with the supplied band")
                if "SYNTHET" in h:
                    if type(h["SYNTHET"]) is not bool:
                        raise ValueError("SYNTHET must be a FITS logical value")
                    markers.append(h["SYNTHET"])
            if len(set(markers)) > 1:
                raise ValueError("Conflicting SYNTHET markers")
            if not all(
                key in header for key in ("CRVAL1", "CRVAL2", "CRPIX1", "CRPIX2")
            ):
                raise ValueError("Missing WCS reference coordinates or pixels")
            native = WCS(header)
            if (
                not native.is_celestial
                or native.wcs.radesys != "ICRS"
                or list(native.wcs.ctype) != ["RA---TAN", "DEC--TAN"]
                or native.has_distortion
            ):
                raise ValueError("Expected a rectified ICRS RA/Dec TAN WCS")
            scales = proj_plane_pixel_scales(native) * 3600
            if not np.all((scales >= 0.001) & (scales <= 5)):
                raise ValueError("Unsupported plate scale")
            metadata = hdus[0].header.copy()
            metadata.update(header)
            info = {
                "band": band,
                "sha256": sha,
                "bytes": length,
                "shape": list(plane.shape),
                "scale_arcsec": float(min(scales)),
                "has_dq": dq is not None,
                "has_filter": "FILTER" in metadata,
                "crds_context": _calibration(metadata, "CRDS_CTX"),
                "calibration_version": _calibration(metadata, "CAL_VER"),
                "synthetic": any(markers),
            }
            yield info, native, plane, dq


def _sample(data, quality, x, y):
    """Bilinear surface brightness. Reject any positively weighted bad input."""
    height, width = data.shape
    # Round away coordinate noise at exact pixel centres, including image edges.
    x, y = (np.where(abs(p - np.rint(p)) < 1e-6, np.rint(p), p) for p in (x, y))
    good = (x >= 0) & (y >= 0) & (x <= width - 1) & (y <= height - 1)
    i = np.minimum(np.where(good, x, 0).astype(int), width - 2)
    j = np.minimum(np.where(good, y, 0).astype(int), height - 2)
    dx, dy = np.where(good, x - i, 0), np.where(good, y - j, 0)
    result = np.zeros_like(x)
    for row, wy in ((j, 1 - dy), (j + 1, dy)):
        for col, wx in ((i, 1 - dx), (i + 1, dx)):
            weight = wx * wy
            v = data[row, col]
            use = np.isfinite(v)
            if quality is not None:
                use &= quality[row, col] == 0
            good &= use | (weight == 0)
            result += weight * np.where(use, v, 0)
    return np.where(good, result, np.nan)


def align(path, expected, grid, size):
    """Reopen the pinned file and process in strips to bound WCS memory."""
    with image(expected["band"], path) as (info, native, plane, dq):
        if expected != info:
            raise ValueError("FITS input changed after planning")
        data = plane.data
        quality = dq.data if dq is not None else None
        result = np.empty((size, size), dtype="f4")
        for first in range(0, size, 64):
            end = min(size, first + 64)
            yy, xx = np.mgrid[first:end, :size]
            sky = grid.all_pix2world(xx, yy, 0)
            x, y = native.all_world2pix(*sky, 0)
            result[first:end] = _sample(data, quality, x, y)
        return result


def composite(stack, valid):
    """Display-only asinh stretch. Sorted bands run from blue to red."""
    rgb = np.zeros((*valid.shape, 3), dtype=np.uint8)
    if valid.any():
        levels = []
        for plane in stack:
            a = plane[valid].astype(float)
            a -= np.median(a)
            high = np.percentile(a, 99.8)
            high = high if high > 0 else max(1e-12, np.max(a))
            levels.append(np.arcsinh(10 * a / high) / np.arcsinh(10))
        channels = np.column_stack([levels[-1], np.mean(levels, axis=0), levels[0]])
        rgb[valid] = np.clip(12 + 243 * channels, 0, 255).astype("uint8")
    rgb[~valid] = MISSING
    return rgb[::-1]


def roman_rgb(planes):
    """Display only, with the Figure 1 band assignment and a Skylog stretch."""

    def smooth(a):
        k = np.exp(-0.5 * (np.arange(-2, 3) / 0.65) ** 2)
        k /= k.sum()
        for axis in (0, 1):
            pad = [(0, 0), (0, 0)]
            pad[axis] = (2, 2)
            a = (
                np.lib.stride_tricks.sliding_window_view(
                    np.pad(a, pad, mode="reflect"), 5, axis=axis
                )
                @ k
            )
        return a

    def sky(band):
        a = planes[band].astype(float)
        return a - np.median(a)

    rgb = np.dstack(
        [smooth(sky("F213")), smooth(sky("F158")), smooth(sky("F062") + sky("F106"))]
    )
    display = 57 * np.arcsinh(np.maximum(0, rgb[::-1]) * [6.5, 6.3, 9]) + [9, 13, 19]
    return np.clip(display, 0, 255).astype("uint8")


def residual_rgb(score):
    a = np.tanh(np.nan_to_num(score) / 7)[..., None]
    color = (
        [13, 18, 26]
        + np.maximum(a, 0) * [65, 180, 229]
        + np.maximum(-a, 0) * [240, 147, 32]
    )
    color[~np.isfinite(score)] = MISSING
    return color[::-1].astype("uint8")
