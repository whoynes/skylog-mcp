"""Single-band WFI detector views for the local, database-free MCP tools."""

import hashlib
import io
import json

import numpy as np
from astropy.coordinates import SkyCoord
from gwcs import NoConvergence
from mcp.server.fastmcp import Image
from PIL import Image as Raster
from PIL import ImageDraw

from . import cutout, discovery
from .science.measurements import LIMIT, THRESHOLD, measure
from .science.ridges import MAX_GROUPS, criteria, group_ridges

SHOW_PEAKS = 20
MAX_ROUNDTRIP_ARCSEC = 0.01
MAX_ROUNDTRIP_PX = 0.1
_WCS_ERRORS = (
    AttributeError,
    ValueError,
    TypeError,
    NotImplementedError,
    NoConvergence,
)


class ImageInputError(ValueError):
    """User guidance for a known selection problem, safe to display over MCP."""


class MissingWCS(ValueError):
    """Product cannot supply a reliable sky-to-detector transform."""


def _load(cache, file_set, refresh):
    decoded = None
    filename = f"{file_set}_cal.asdf"

    def produce(path):
        nonlocal decoded
        observation = discovery.observation(file_set)
        if observation.get("dataset_category") == "skycell" or observation.get(
            "optical_element"
        ) in ("PRISM", "GRISM"):
            raise ImageInputError(
                "Use an individual WFI imaging detector exposure for a calibrated cutout."
            )
        source = discovery.public_product(file_set, "image")
        header, block = cutout.science_bytes(
            source["uri"], source["size"], cutout._part
        )
        with path.open("xb") as stream:
            stream.write(header)
            stream.write(block)
        # Check identity, shape and decoding before publishing this subset.
        decoded = cutout.decode_plane(path, filename)
        return {
            "source": source,
            "observation": observation,
            "science_block_sha256": hashlib.sha256(block).hexdigest(),
        }

    entry = cache.get(
        "image", file_set, cutout.MAX_IMAGE_BYTES, produce, refresh=refresh
    )
    pixels, meta = decoded or cutout.decode_plane(entry.path, filename)
    return pixels, meta, entry


def _validate(file_set, width, positions, ra, dec):
    discovery.validate_file_set(file_set)
    if type(width) is not int or not 17 <= width <= 257 or width % 2 == 0:
        raise ValueError("Choose an odd native width from 17 to 257 pixels.")
    if ra is not None or dec is not None:
        if positions is not None:
            raise ValueError("Choose detector positions or sky coordinates.")
        discovery.resolve_target(ra=ra, dec=dec)
    elif positions is not None:
        if (
            not isinstance(positions, (list, tuple))
            or not 1 <= len(positions) <= 2
            or any(
                not isinstance(point, (list, tuple))
                or len(point) != 2
                or any(
                    type(x) not in (int, float) or not 0 <= x < cutout.SIDE
                    for x in point
                )
                for point in positions
            )
        ):
            raise ValueError("Supply one or two finite detector (x, y) pairs.")
        cutout.crop_origin((cutout.SIDE, cutout.SIDE), positions, width)


def _project(wcs, ra, dec):
    """Check transform self-consistency. Absolute astrometric errors remain."""
    target = SkyCoord(ra, dec, unit="deg", frame="icrs")
    try:
        x, y = map(float, wcs.world_to_pixel(target))
        residual = float(target.separation(wcs.pixel_to_world(x, y)).arcsec)
    except _WCS_ERRORS:
        raise MissingWCS(
            "No supported celestial WCS. Supply detector pixels."
        ) from None
    if not (0 <= x < cutout.SIDE and 0 <= y < cutout.SIDE):
        raise ImageInputError(
            "Sky position outside this detector or its calibrated WCS. Check covers_center and choose a different file set."
        )
    if not 0 <= residual <= MAX_ROUNDTRIP_ARCSEC:
        raise MissingWCS("WCS failed its inverse check. Supply detector pixels.")
    return x, y, residual


def _sky_positions(wcs, points, warnings):
    """Attach follow-up coordinates only for displayed peaks with a consistent inverse."""
    if not points:
        return
    x, y = np.array([(p["x"], p["y"]) for p in points.values()]).T
    try:
        sky = wcs.pixel_to_world(x, y).icrs
        u, v = wcs.world_to_pixel(sky)
        residual = np.hypot(u - x, v - y)
        coordinates = np.column_stack((sky.ra.deg, sky.dec.deg, residual))
    except _WCS_ERRORS:
        warnings.append("peak_sky_positions_unavailable")
        return
    for point, (ra, dec, error) in zip(points.values(), coordinates, strict=True):
        if np.isfinite([ra, dec, error]).all() and error <= MAX_ROUNDTRIP_PX:
            point.update(
                ra_deg=float(ra), dec_deg=float(dec), wcs_roundtrip_px=float(error)
            )
    if any("ra_deg" not in p for p in points.values()):
        warnings.append("peak_sky_positions_incomplete")


def _point(info, x, y):
    left, bottom = info["detector_origin_lower_left"]
    factor = info["display_zoom"]
    return {
        "x": x,
        "y": y,
        "display_x": (x - left + 0.5) * factor - 0.5 + info["display_offset_x"],
        "display_y": (bottom + info["native_width"] - 0.5 - y) * factor - 0.5,
    }


def _quality_warnings(exposure, observation):
    """Retain concerns from either source, including older cache entries."""
    warnings = []
    truncation = set()
    engineering = set()
    for origin, truncated, quality in (
        ("header", exposure.get("truncated"), exposure.get("engineering_quality")),
        (
            "archive",
            observation.get("exposure_truncated"),
            observation.get("engineering_quality"),
        ),
    ):
        flag = str(truncated).strip().lower()
        status = str(quality or "").strip().upper()
        if flag in ("true", "1", "t"):
            warnings.append("truncated_exposure")
            truncation.add(True)
        elif flag in ("false", "0", "f"):
            truncation.add(False)
        if status and status != "UNKNOWN":
            engineering.add(status)
        if status and status != "OK":
            warnings.append("check_engineering_quality")
        if flag not in ("true", "1", "t", "false", "0", "f") or status in (
            "",
            "UNKNOWN",
        ):
            warnings.append(f"{origin}_quality_unknown")
    if len(truncation) > 1:
        warnings.append("archive_header_truncation_disagreement")
    if len(engineering) > 1:
        warnings.append("archive_header_engineering_disagreement")
    return list(dict.fromkeys(warnings))


def _stamp(cache, file_set, width, positions, ra, dec, refresh, panel=0):
    pixels, meta, entry = _load(cache, file_set, refresh)
    sky = {}
    if ra is not None:
        x, y, residual = _project(meta.get("wcs"), ra, dec)
        positions = [(x, y)]
        sky = {"ra_deg": ra, "dec_deg": dec, "wcs_roundtrip_arcsec": residual}
        center = "icrs_wcs"
    elif positions is None:
        positions = [((cutout.SIDE - 1) / 2,) * 2]
        center = "detector_center"
    else:
        center = "detector_pixels"

    patch, origin = cutout.crop(pixels, positions, width)
    missing = int((~np.isfinite(patch)).sum())
    if missing == patch.size:
        raise ImageInputError("No finite pixels in this cutout.")
    warnings = ["missing_quality_mask"]
    if missing:
        warnings.append("nonfinite_pixels")
    instrument = meta.get("instrument", {})
    exposure = meta.get("exposure", {})
    warnings.extend(_quality_warnings(exposure, entry.metadata.get("observation", {})))
    start = exposure.get("start_time")
    factor = max(2, 512 // width)
    info = {
        "file_set": file_set,
        "product": meta["filename"],
        **entry.metadata,
        "cache_sha256": entry.sha256,
        "cached_at": entry.cached_at,
        "reused": entry.reused,
        "detector": instrument.get("detector"),
        "optical_element": instrument.get("optical_element"),
        "exposure_start_time": str(start) if start is not None else None,
        "header_quality": {
            k: exposure.get(k) for k in ("truncated", "engineering_quality")
        },
        "calibration_software_version": meta.get("calibration_software_version"),
        "crds_context": meta.get("ref_file", {}).get("crds", {}).get("context"),
        "center": center,
        "native_width": width,
        "detector_origin_lower_left": origin,
        "nonfinite_pixels": missing,
        "nonfinite_rgb": cutout.MISSING_RGB,
        "warnings": warnings,
        "display_zoom": factor,
        "display_offset_x": panel * factor * width,
        "display_coordinates": "Zero-based PNG pixel centers from top left, +Y down. Detector +Y up.",
    }
    info["targets"] = [_point(info, x, y) | sky for x, y in positions]
    # Release the full science array before loading a second epoch.
    return patch.copy(), info, meta.get("wcs")


def _analyze(patch, info, raster, markers, wcs):
    score, peaks, counts, reason = measure(
        {"science": patch}, np.isfinite(patch), grid=None, scale=None
    )
    groups = group_ridges(score, peaks, scale=None, limit=None)
    counts["ridge_groups"] = len(groups)
    counts["peaks_tested"] = counts.pop("returned")
    counts["elongated_tested"] = counts.pop("elongated_returned")
    counts["unavailable_shapes"] = sum("shape_unavailable" in p["flags"] for p in peaks)
    counts["peaks_shown"] = min(len(peaks), SHOW_PEAKS)
    counts["ridges_shown"] = min(len(groups), MAX_GROUPS)
    if reason:
        info["warnings"].append(reason)
    if counts["positive_peaks"] > LIMIT:
        info["warnings"].append("candidate_limit")
    left, bottom = info["detector_origin_lower_left"]
    ridges = groups[:MAX_GROUPS]
    visible = {p["id"] for p in peaks[:SHOW_PEAKS]}
    visible.update(pid for group in ridges for pid in group["member_ids"])
    points = {
        p["id"]: _point(info, left + p["x"], bottom + p["y"])
        for p in peaks
        if p["id"] in visible
    }
    _sky_positions(wcs, points, info["warnings"])
    rows = [
        {key: p[key] for key in ("id", "score", "shape", "flags")} | points[p["id"]]
        for p in peaks[:SHOW_PEAKS]
    ]
    for group in ridges:
        group["members"] = [points[pid] for pid in group["member_ids"]]

    draw = ImageDraw.Draw(raster)
    if markers == "peaks":
        for row in rows:
            draw.circle(
                (row["display_x"], row["display_y"]), 6, outline="cyan", width=2
            )
    elif markers == "ridges":
        for group in ridges:
            xy = [(m["display_x"], m["display_y"]) for m in group["members"]]
            draw.line(xy, fill="gold", width=1)
            for point in xy:
                draw.circle(point, 5, outline="gold", width=2)

    return {
        "status": "insufficient_evidence" if reason else "partial",
        "counts": counts,
        "threshold": THRESHOLD,
        "ridge_criteria": criteria(),
        "peaks": rows,
        "ridges": ridges,
        "limits": (
            "Single exposure. Scores measure local contrast in robust scatter units. "
            "Reported ICRS positions use the product WCS. Round trips check internal "
            "consistency only. Absolute astrometry is unverified. "
            "Peaks and curved chains use detector pixels. Blends, trails and spiral arms "
            "can pass. Smooth or faint arcs may be missed. No lens confirmation or mass inference."
        ),
    }


def _output(info, raster):
    out = io.BytesIO()
    raster.save(out, format="PNG")
    info["preview_sha256"] = hashlib.sha256(out.getbuffer()).hexdigest()
    return [json.dumps(info, allow_nan=False), Image(data=out.getvalue(), format="png")]


def image(
    cache,
    file_set,
    *,
    width=129,
    positions=None,
    ra=None,
    dec=None,
    markers="none",
    analyze=False,
    refresh=False,
):
    """Render one native cutout. Optional markers use measurements before stretch."""
    _validate(file_set, width, positions, ra, dec)
    if markers not in ("none", "peaks", "ridges"):
        raise ValueError("Choose none, peaks or ridges for markers.")
    patch, info, wcs = _stamp(cache, file_set, width, positions, ra, dec, refresh)
    size = width * info["display_zoom"]
    raster = cutout.stretch(patch).resize((size, size), Raster.Resampling.NEAREST)
    info["display"] = (
        "Local asinh stretch. Magenta marks nonfinite pixels. No DQ mask. "
        "Inspect flags before interpretation. Unsuitable for photometry."
    )
    info["markers"] = markers
    if analyze or markers != "none":
        info["analysis"] = _analyze(patch, info, raster, markers, wcs)
    return _output(info, raster)


def compare_epochs(
    cache,
    first,
    second,
    *,
    width=129,
    first_positions=None,
    second_positions=None,
    ra=None,
    dec=None,
    refresh=False,
):
    """Compare two native views on one stretch without pretending they are registered."""
    if first == second:
        raise ValueError("Choose two different calibrated images.")
    _validate(first, width, first_positions, ra, dec)
    _validate(second, width, second_positions, ra, dec)
    if ra is None and (first_positions is None or second_positions is None):
        raise ValueError(
            "Supply a common sky position or detector pixels in both images."
        )
    a, left, _ = _stamp(cache, first, width, first_positions, ra, dec, refresh)
    b, right, _ = _stamp(
        cache, second, width, second_positions, ra, dec, refresh, panel=1
    )
    size = width * left["display_zoom"]
    raster = cutout.stretch(np.hstack((a, b))).resize(
        (2 * size, size), Raster.Resampling.NEAREST
    )
    warnings = [
        "unregistered_detector_grids",
        *dict.fromkeys(left["warnings"] + right["warnings"]),
    ]
    if ra is None:
        warnings.append("sky_match_unverified")
    if not left["optical_element"] or not right["optical_element"]:
        warnings.append("filter_unknown")
    elif left["optical_element"] != right["optical_element"]:
        warnings.append("different_filters")
    if not left["exposure_start_time"] or not right["exposure_start_time"]:
        warnings.append("epoch_unknown")
    elif left["exposure_start_time"] == right["exposure_start_time"]:
        warnings.append("same_epoch")
    return _output(
        {
            "panels": [left, right],
            "warnings": warnings,
            "display": (
                "First image left, second right. Shared asinh stretch. Magenta marks "
                "nonfinite pixels. Native grids may differ in orientation, scale and centering. "
                "No registration, PSF matching, DQ or photometric correction. "
                "Visual comparison alone cannot establish variability or motion."
            ),
        },
        raster,
    )
