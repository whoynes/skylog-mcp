"""Exploratory peak and aperture measurements, separate from image rendering."""

import numpy as np

THRESHOLD = 5.5
LIMIT = 300
MAX_AXIS_RATIO = 0.5
MIN_MAJOR_PX = 1.5
DETECTOR_ANGLE = "angle_from_y_toward_negative_x_deg"


def _box_sum(array, radius):
    """Centred box sums via a zero-padded summed area table."""
    a = np.pad(array.astype(float), (radius + 1, radius))
    np.cumsum(a, axis=0, out=a)
    np.cumsum(a, axis=1, out=a)
    d = 2 * radius + 1
    return a[d:, d:] - a[:-d, d:] - a[d:, :-d] + a[:-d, :-d]


def _contrast(stack, valid):
    """Remove a local background and combine bands by median robust contrast."""
    outer = _box_sum(valid, 6)
    good = (_box_sum(valid, 1) == 9) & (outer >= 0.75 * 13**2)
    score = np.full(valid.shape, np.nan)
    if good.sum() < 64:
        return score, "limited_coverage"
    planes = []
    for plane in stack:
        a = np.where(valid, plane.astype(float) - np.median(plane[valid]), 0)
        f = _box_sum(a, 1)[good] / 9 - _box_sum(a, 6)[good] / outer[good]
        f -= np.median(f)
        sigma = 1.4826 * np.median(abs(f))
        if sigma <= 0:
            return score, "zero_contrast_mad"
        planes.append(f / sigma)
    score[good] = np.median(planes, axis=0)
    return score, None


def _peaks(field):
    """One winner per local 3x3 maximum, breaking ties by row then column."""
    a = np.where(np.isfinite(field), field, -np.inf)
    maxima = a >= THRESHOLD
    for j, i in ((1, 0), (0, 1), (1, 1), (1, -1)):
        maxima &= a > np.roll(a, (j, i), axis=(0, 1))
        maxima &= a >= np.roll(a, (-j, -i), axis=(0, 1))
    return np.nonzero(maxima)


def _aperture(plane, radius, scale):
    inside = radius <= 3
    sky = (radius >= 5) & (radius < 7) & np.isfinite(plane)
    n = int(np.count_nonzero(inside & np.isfinite(plane)))
    m = int(sky.sum())
    counts = {"aperture_pixels": n, "sky_pixels": m}
    if n < 29 or m < 50:
        counts["status"] = "insufficient_evidence"
        if scale is not None:
            counts["flux_njy"] = None
        return counts
    level = np.median(plane[sky])
    if scale is None:
        return counts | {"status": "ok", "background": float(level)}
    gain = 1e15 * np.deg2rad(scale / 3600) ** 2
    net = plane[inside] - level
    return counts | {
        "status": "ok",
        "flux_njy": float(net.sum() * gain),
        "sky_MJy_sr": float(level),
        "sky_mad_MJy_sr": float(1.4826 * np.median(abs(plane[sky] - level))),
    }


def _shape(stamps, bands, distance, dx, dy, detector):
    """Local moment screen only. A blend or instrumental trail can pass it."""
    inner = distance < 5
    absent = {"status": "insufficient_evidence", "elongated": None}
    if inner.sum() != 69 or any(b["status"] != "ok" for b in bands.values()):
        return absent
    level = "background" if detector else "sky_MJy_sr"
    light = sum(stamp[inner] - bands[name][level] for name, stamp in stamps.items())
    weight = np.maximum(0, light)
    if not np.isfinite(weight).all() or weight.sum() <= 0:
        return absent
    weight /= weight.sum()
    xy = np.column_stack((-dx[inner], dy[inner]))
    delta = xy - weight @ xy
    values, axes = np.linalg.eigh((delta.T * weight) @ delta)
    if values[1] <= 0:
        return absent
    major = float(np.sqrt(values[1]))
    ratio = float(np.sqrt(max(values[0], 0) / values[1]))
    angle = float(np.degrees(np.arctan2(axes[0, 1], axes[1, 1])) % 180)
    return {
        "status": "partial",
        "axis_ratio": ratio,
        "major_sigma_px": major,
        "elongated": ratio <= MAX_AXIS_RATIO and major >= MIN_MAJOR_PX,
        (DETECTOR_ANGLE if detector else "pa_east_of_north_deg"): angle
        if ratio < 0.9
        else None,
    }


def _candidate(x, y, score, grid, planes, scale):
    # Use clipped coordinate ranges to avoid wrapping opposite edges.
    row = slice(max(0, y - 7), y + 8)
    col = slice(max(0, x - 7), x + 8)
    yy, xx = np.mgrid[
        row.start : min(row.stop, score.shape[0]),
        col.start : min(col.stop, score.shape[1]),
    ]
    distance = np.hypot(yy - y, xx - x)
    stamps = {band: plane[row, col].astype(float) for band, plane in planes.items()}
    bands = {band: _aperture(stamp, distance, scale) for band, stamp in stamps.items()}
    shape = _shape(stamps, bands, distance, xx - x, yy - y, grid is None)
    flags = []
    if any(b["status"] != "ok" for b in bands.values()):
        flags.append("incomplete_aperture")
    if shape["elongated"] is None:
        flags.append("shape_unavailable")
    if shape["elongated"]:
        flags.append("elongated_candidate")
    candidate = {
        "x": int(x),
        "y": int(y),
        "score": float(score[y, x]),
        "bands": bands,
        "shape": shape,
        "flags": flags,
    }
    if grid is not None:
        ra, dec = grid.all_pix2world([[x, y]], 0)[0]
        candidate.update(ra_deg=float(ra), dec_deg=float(dec))
    return candidate


def measure(planes, valid, grid, scale):
    """Omit both grid and scale (None) for native detector morphology only."""
    if (grid is None) != (scale is None):
        raise ValueError("Supply both sky grid and scale, or neither")
    score, reason = _contrast(planes.values(), valid)
    y, x = _peaks(score)
    order = np.argsort(-score[y, x], kind="stable")
    candidates = []
    for j in order[:LIMIT]:
        row = _candidate(x[j], y[j], score, grid, planes, scale)
        if np.count_nonzero((x - x[j]) ** 2 + (y - y[j]) ** 2 <= 10**2) > 1:
            row["flags"].append("nearby_peak")
        row["id"] = f"P{len(candidates) + 1:03}"
        candidates.append(row)
    counts = {
        "common_pixels": int(valid.sum()),
        "total_pixels": int(valid.size),
        "scored_pixels": int(np.count_nonzero(np.isfinite(score))),
        "positive_peaks": len(y),
        "negative_peaks": len(_peaks(-score)[0]),
        "returned": len(candidates),
        "elongated_returned": sum(c["shape"]["elongated"] is True for c in candidates),
    }
    return score, candidates, counts, reason
