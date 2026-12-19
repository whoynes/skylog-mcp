"""Group locally aligned peaks for visual review. No assumed lens center."""

import numpy as np

from .measurements import DETECTOR_ANGLE, LIMIT, MIN_MAJOR_PX

MAX_GROUPS = 12
MAX_GAP = 39  # Three outer windows of the contrast filter, in grid pixels.
MAX_MEMBER_RATIO = 0.8
MIN_MEMBERS = 4
MIN_BRIDGE = 3
MIN_TURN = 15
MAX_TURN = 100


def criteria():
    """Selection limits for the group screen, separate from single-peak shape."""
    return {
        "min_members": MIN_MEMBERS,
        "max_member_axis_ratio": MAX_MEMBER_RATIO,
        "min_major_sigma_px": MIN_MAJOR_PX,
        "max_gap_px": MAX_GAP,
        "min_bridge_score": MIN_BRIDGE,
        "turn_range_deg": [MIN_TURN, MAX_TURN],
    }


def _bridge(score, start, end, length):
    """Sample a chord and two flanks at half-pixel intervals."""
    spine = np.linspace(start, end, 1 + int(np.ceil(2 * length)))
    dx, dy = (end - start) / length
    offset = 4 * np.array([-dy, dx])
    samples = np.rint([spine, spine + offset, spine - offset]).astype(int)
    if np.any(samples < 0) or np.any(samples >= score.shape[::-1]):
        return None
    values = score[samples[..., 1], samples[..., 0]]
    if not np.isfinite(values).all():
        return None
    center, left, right = values
    floor = float(center.min())
    if floor < MIN_BRIDGE or np.mean(center > np.maximum(left, right)) < 2 / 3:
        return None
    return floor


def _chains(score, xy, angles):
    # Angles increase from +y toward -x (east of north on a sky grid).
    tangent = np.column_stack((-np.sin(angles), np.cos(angles)))
    delta = xy[None, :, :] - xy[:, None, :]
    distance = np.linalg.norm(delta, axis=2)
    along = np.einsum("ijk,ik->ij", delta, tangent)
    aligned = np.abs(along) >= np.cos(np.deg2rad(20)) * distance
    pairs = np.triu(aligned & aligned.T & (distance > 0) & (distance <= MAX_GAP))
    a, b = np.nonzero(pairs)
    nearest = {}
    for k in np.argsort(distance[a, b], kind="stable"):
        i, j = a[k], b[k]
        first = (i, along[i, j] > 0)
        second = (j, along[j, i] > 0)
        if first in nearest and second in nearest:
            continue
        floor = _bridge(score, xy[i], xy[j], distance[i, j])
        if floor is not None:
            nearest.setdefault(first, (second, floor))
            nearest.setdefault(second, (first, floor))

    # Mutual choices yield disjoint paths or loops. Only walk open paths.
    links = [{} for _ in xy]
    for key, (other, floor) in nearest.items():
        if nearest[other][0] == key:
            links[key[0]][other[0]] = floor
    for start, edges in enumerate(links):
        if len(edges) != 1:
            continue
        path = [start]
        previous, current = None, start
        floor = np.inf
        while True:
            following = next((i for i in links[current] if i != previous), None)
            if following is None:
                break
            floor = min(floor, links[current][following])
            previous, current = current, following
            path.append(current)
        if len(path) >= MIN_MEMBERS and start < current:
            yield path, floor


def _bend(points):
    steps = np.diff(points, axis=0)
    length = float(np.linalg.norm(steps, axis=1).sum())
    heading = np.unwrap(np.arctan2(steps[:, 1], steps[:, 0]))
    bends = np.rad2deg(np.diff(heading))
    turn = abs(float(bends.sum()))
    # Reject corners, zigzags and apparent bends caused by pixel rounding.
    if (
        length < 12
        or not MIN_TURN <= turn <= MAX_TURN
        or np.abs(bends).max() > 30
        or np.abs(bends).sum() - turn > 15
    ):
        return None
    dx, dy = points[-1] - points[0]
    sag = np.abs((points - points[0]) @ [-dy, dx]).max()
    if sag < 1.5 * np.hypot(dx, dy):
        return None
    return length, turn


def group_ridges(score, candidates, scale, *, limit=MAX_GROUPS):
    """Find open curved chains among measured peaks, longest first.

    A spiral arm can pass. A smooth arc with few peaks can fail. The input
    peak limit always applies, even when counting all groups with limit=None.
    """
    angle = DETECTOR_ANGLE if scale is None else "pa_east_of_north_deg"
    length_key = "length_px" if scale is None else "length_arcsec"
    peaks = []
    for peak in candidates[:LIMIT]:
        shape = peak["shape"]
        if (
            shape.get(angle) is not None
            and shape["axis_ratio"] <= MAX_MEMBER_RATIO
            and shape["major_sigma_px"] >= MIN_MAJOR_PX
        ):
            peaks.append(peak)
    if len(peaks) < MIN_MEMBERS:
        return []
    peaks.sort(key=lambda p: (p["x"], p["y"], p["id"]))
    xy = np.array([[p["x"], p["y"]] for p in peaks], dtype=float)
    angles = np.deg2rad([p["shape"][angle] for p in peaks])
    groups = []
    for indices, floor in _chains(score, xy, angles):
        bend = _bend(xy[indices])
        if bend is None:
            continue
        length, turn = bend
        members = [peaks[i] for i in indices]
        close = any("nearby_peak" in p["flags"] for p in members)
        groups.append(
            {
                "member_ids": [p["id"] for p in members],
                length_key: length if scale is None else length * scale,
                "turn_deg": turn,
                "min_bridge_score": floor,
                "flags": ["nearby_peak"] if close else [],
            }
        )
    groups.sort(key=lambda g: -g[length_key])
    return [
        {"id": f"R{i:03}", **group} for i, group in enumerate(groups[:limit], start=1)
    ]
