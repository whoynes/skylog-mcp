"""Display and comparison of completed measurements. Never change a detection."""

import hashlib
import io
import math

import numpy as np
from astropy.coordinates import SkyCoord
from astropy.io import fits
from astropy.wcs import WCS
from PIL import Image

from ..studies import StudyError
from .views import annotate


def _bounds(record, focus, zoom):
    size = record["shape"][0]
    side = math.ceil(size / zoom)
    center = (size - 1) / 2
    x = y = center
    if focus:
        groups = {r["id"]: r["member_ids"] for r in record.get("ridges", [])}
        members = set(groups.get(focus, [focus]))
        points = [p for p in record["candidates"] if p["id"] in members]
        xs = [p["x"] for p in points]
        ys = [size - 1 - p["y"] for p in points]
        x, y = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
        # Leave room for the ends of a long ridge even at high zoom.
        span = max(max(xs) - min(xs), max(ys) - min(ys))
        if focus in groups:
            side = min(size, max(side, span + 17))
    left, top = (max(0, min(round(z - (side - 1) / 2), size - side)) for z in (x, y))
    return left, top, left + side, top + side


def preview(raw, record, product, max_edge, markers, focus, zoom):
    if not 64 <= max_edge <= 1024 or not 1 <= zoom <= 8:
        raise StudyError("invalid_preview_size")
    if markers in ("ridges", "both") and "ridges" not in record:
        raise StudyError("ridge_screen_unavailable_replan_dataset")
    if focus and markers in ("peaks", "ridges") and focus[0].lower() != markers[0]:
        raise StudyError("focus_and_markers_disagree")
    bounds = _bounds(record, focus, zoom)
    with Image.open(io.BytesIO(raw), formats=["PNG"]) as source:
        if max(source.size) > 1024 or source.size != tuple(record["shape"][::-1]):
            raise StudyError("invalid_preview")
        pic = source.crop(bounds)
    native = pic.width
    if native > max_edge:
        pic.thumbnail((max_edge, max_edge))
    elif zoom > 1:
        pic = pic.resize((max_edge, max_edge), Image.Resampling.NEAREST)
    if markers != "none":
        pic = annotate(pic, record, markers=markers, focus=focus, crop=bounds)
    out = io.BytesIO()
    pic.save(out, format="PNG")
    data = out.getvalue()
    meta = {
        "sha256": hashlib.sha256(data).hexdigest(),
        "bytes": len(data),
        "shape": [pic.height, pic.width],
        "crop_xyxy": list(bounds),
        "coordinates": "Zero-based native PNG, left/top included and right/bottom excluded. North up, east left.",
        "native_arcsec_per_pixel": record["scale_arcsec"],
        "width_arcsec": native * record["scale_arcsec"],
        "display_arcsec_per_pixel": native * record["scale_arcsec"] / pic.width,
        "markers": markers,
        "ridge_screened": "ridges" in record,
        "focus_label": focus,
        "key": {
            "residual": "Cyan positive and orange negative local contrast. Rims can be subtraction artifacts.",
            "roman_rgb": "Red F213, green F158, blue F062 + F106. Smoothed 0.65 px sigma. Display only.",
            "observed": "Shortest band blue, longest red, average green. Per-band stretch for display only.",
        }[product],
    }
    if markers != "none":
        meta["marker_key"] = (
            "Cyan circles mark peaks, amber diamonds mark group members, white marks focus."
        )
    return meta, data


def _pixel_index(coord):
    # Match half-open pixel boundaries despite TAN round-trip noise.
    edge = coord + 0.5
    if not math.isfinite(edge):
        return -1
    nearest = round(edge)
    return nearest if abs(edge - nearest) < 1e-6 else math.floor(edge)


def compare_positions(record, aligned, references, radius):
    """Check coverage first. Report nearest neighbors without forcing assignments."""
    if len({p.label for p in references}) != len(references):
        raise StudyError("duplicate_reference_label")
    sky = SkyCoord(
        [p.ra_deg for p in references], [p.dec_deg for p in references], unit="deg"
    )
    peaks = record["candidates"]
    if peaks:
        targets = SkyCoord(
            [p["ra_deg"] for p in peaks], [p["dec_deg"] for p in peaks], unit="deg"
        )
        distances = sky[:, None].separation(targets[None, :]).arcsec
    else:
        distances = np.empty((len(references), 0))
    with fits.open(io.BytesIO(aligned), memmap=False) as hdus:
        x, y = WCS(hdus[1].header).world_to_pixel(sky)
        valid = hdus["VALID"].data
        h, w = valid.shape
        rows = []
        for point, xx, yy, d in zip(references, x, y, distances, strict=True):
            row = {"label": point.label, "coverage": "outside", "within_radius": 0}
            rows.append(row)
            col, line = _pixel_index(xx), _pixel_index(yy)
            if not (0 <= col < w and 0 <= line < h):
                continue
            if not valid[line, col]:
                row["coverage"] = "masked"
                continue
            row["coverage"] = "common"
            row["within_radius"] = int(np.count_nonzero(d <= radius))
            row["matches"] = [
                {"label": peaks[j]["id"], "separation_arcsec": float(d[j])}
                for j in np.argsort(d, kind="stable")[:5]
                if d[j] <= radius
            ]
            if peaks:
                j = int(np.argmin(d))
                row["nearest_label"] = peaks[j]["id"]
                row["separation_arcsec"] = float(d[j])
    matched = [r for r in rows if r["within_radius"]]
    unique = {r["nearest_label"] for r in matched}
    return {
        "reference_count": len(rows),
        "common_coverage": sum(r["coverage"] == "common" for r in rows),
        "radius_arcsec": radius,
        "matched": len(matched),
        "distinct_nearest_peaks": len(unique),
        "multiple_matches": sum(r["within_radius"] > 1 for r in rows),
        "rows": rows,
        "interpretation": (
            "Nearest retained peaks only. References may share a peak. Coverage tests the central pixel, "
            "not the full aperture. Positional agreement alone cannot identify a source or confirm a lens."
        ),
    }
