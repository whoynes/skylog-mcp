"""Estimate the coverage of one filter from bounded, deduplicated WFI metadata."""

import math

import numpy as np

_SAMPLE_COUNT = 1024
_MAX_VERTICES = 64


def _vectors(ra, dec):
    lon, lat = np.deg2rad(ra), np.deg2rad(dec)
    return np.stack(
        (np.cos(lat) * np.cos(lon), np.cos(lat) * np.sin(lon), np.sin(lat)), axis=-1
    )


def _samples(ra, dec, radius_arcmin):
    center = _vectors(ra, dec)
    east = _vectors(ra + 90, 0)
    north = np.cross(center, east)
    index = np.arange(_SAMPLE_COUNT)
    # Equal-area strata in 1 - cos(theta), with golden-angle azimuths.
    half_sine = np.sqrt((index + 0.5) / _SAMPLE_COUNT) * math.sin(
        math.radians(radius_arcmin / 120)
    )
    angle = index * (math.pi * (3 - math.sqrt(5)))
    tangent = np.cos(angle)[:, None] * east + np.sin(angle)[:, None] * north
    samples = (1 - 2 * half_sine**2)[:, None] * center + (
        2 * half_sine * np.sqrt(1 - half_sine**2)
    )[:, None] * tangent
    return np.vstack((center, samples))


def _contains(region, points):
    if not isinstance(region, str) or not region.strip() or len(region) > 8192:
        raise ValueError
    shape, *fields = region.upper().split()
    if fields[:1] == ["ICRS"]:
        fields = fields[1:]
    if shape == "CIRCLE" and len(fields) == 3:
        ra, dec, radius = map(float, fields)
        if not (0 <= ra <= 360 and -90 <= dec <= 90 and 0 < radius <= 180):
            raise ValueError
        chord = 2 * math.sin(math.radians(radius / 2))
        return np.linalg.norm(points - _vectors(ra, dec), axis=1) <= chord + 1e-14
    if (
        shape != "POLYGON"
        or len(fields) % 2
        or not 6 <= len(fields) <= 2 * (_MAX_VERTICES + 1)
    ):
        raise ValueError
    coordinates = np.array(fields, dtype=float).reshape(-1, 2)
    ra, dec = coordinates.T
    if not np.all((0 <= ra) & (ra <= 360) & (-90 <= dec) & (dec <= 90)):
        raise ValueError
    vertices = _vectors(ra, dec)
    if np.linalg.norm(vertices[0] - vertices[-1]) < 1e-14:
        vertices = vertices[:-1]
    if not 3 <= len(vertices) <= _MAX_VERTICES:
        raise ValueError
    # Restrict polygons to convex footprints with a consistent edge order inside one hemisphere.
    middle = vertices.mean(axis=0)
    if np.any(vertices @ middle <= 0):
        raise ValueError
    normals = np.cross(vertices, np.roll(vertices, -1, axis=0))
    lengths = np.linalg.norm(normals, axis=1)
    if np.any(lengths < 1e-14):
        raise ValueError
    normals /= lengths[:, None]
    if normals[0] @ middle < 0:
        normals *= -1
    sides = normals @ vertices.T
    for i in range(len(vertices)):
        sides[i, [i, (i + 1) % len(vertices)]] = 1
    if np.any(sides <= 1e-12):
        raise ValueError
    return np.all(points @ normals.T >= -1e-12, axis=1)


def _example(points, mask):
    indices = np.flatnonzero(mask)
    if not len(indices):
        return None
    x, y, z = points[indices[len(indices) // 2]]
    return {
        "ra_deg": math.degrees(math.atan2(y, x)) % 360,
        "dec_deg": math.degrees(math.atan2(z, math.hypot(x, y))),
    }


def summarize_footprints(
    rows: list[dict], ra: float, dec: float, radius_arcmin: float
) -> dict:
    """Summarize a spherical cone using one metadata footprint per supplied file set."""
    if len(rows) > 500:
        raise ValueError("Supply at most 500 deduplicated file sets.")
    if not (0 <= ra <= 360 and -90 <= dec <= 90 and 0 < radius_arcmin <= 10800):
        raise ValueError("Invalid cone coordinates or angular radius.")
    points = _samples(ra, dec, radius_arcmin)
    depth = np.zeros(len(points), dtype=int)
    unknown = 0
    for row in rows:
        try:
            depth += _contains(row.get("s_region"), points)
        except ValueError:
            unknown += 1
    samples = depth[1:]
    unavailable = bool(rows) and unknown == len(rows)
    return {
        "footprint_count": len(rows),
        "usable_footprint_count": len(rows) - unknown,
        "unknown_footprint_count": unknown,
        "sample_count": _SAMPLE_COUNT,
        "center_depth": None if unavailable else int(depth[0]),
        "max_sample_depth": None if unavailable else int(samples.max()),
        "covered_fraction": None if unavailable else float(np.mean(samples > 0)),
        "gap_fraction": None if unavailable else float(np.mean(samples == 0)),
        "overlap_fraction": None if unavailable else float(np.mean(samples >= 2)),
        "example_gap": None if unavailable else _example(points[1:], samples == 0),
        "example_overlap": _example(points[1:], samples >= 2),
        "method": "Deterministic equal-area cone sampling. Depth counts usable file sets.",
        "limitations": "Fractions estimate area within the cone from supplied metadata only. "
        "Small gaps and overlaps can fall between samples. Unusable footprints or "
        "omitted rows may cover apparent gaps or increase depth. Detector masks "
        "and pixel-level exposure are unavailable. Supports ICRS circles and "
        "strictly convex, single-hemisphere great-circle polygons up to 64 vertices.",
    }
