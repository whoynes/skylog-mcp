"""Synthetic image controls for grouping peaks, including a positive mimic."""

import json

import numpy as np
import pytest

from skylog.science.imaging import tangent
from skylog.science.measurements import measure
from skylog.science.ridges import MAX_GROUPS, group_ridges

Y, X = np.mgrid[-60:61, -60:61]
SCALE = 0.1


def detect(light):
    field = light + np.random.default_rng(3).normal(0, 0.02, X.shape)
    grid = tangent(150, 2, len(X), SCALE)
    score, peaks, _, _ = measure({"F106": field}, np.isfinite(field), grid, SCALE)
    return score, peaks


def trail(angle=0, curvature=0.008):
    a = np.deg2rad(angle)
    u = X * np.cos(a) + Y * np.sin(a)
    v = Y * np.cos(a) - X * np.sin(a)
    knots = 1 + 0.5 * np.cos(np.pi * u / 6)
    ends = np.maximum(abs(u) - 37, 0) / 2
    return knots * np.exp(-0.5 * (((v - curvature * u**2) / 1.1) ** 2 + ends**2))


@pytest.mark.parametrize("angle", [0, 30, 45, 90])
def test_curve_is_ordered_and_reproducible(angle):
    score, peaks = detect(trail(angle))
    groups = group_ridges(score, peaks, SCALE)
    assert groups == group_ridges(score, peaks[::-1], SCALE)
    assert json.loads(json.dumps(groups, allow_nan=False)) == groups
    (group,) = groups
    assert group["id"] == "R001"
    assert len(set(group["member_ids"])) == len(peaks) == 7
    assert 7 < group["length_arcsec"] < 8
    assert 40 < group["turn_deg"] < 55
    assert group["min_bridge_score"] >= 3


def test_straight_spikes_and_noise_do_not_form_arcs():
    straight = trail(curvature=0)
    star = straight + straight.T + 3 * np.exp(-(X**2 + Y**2) / 14)
    for light in (straight, star, 0):
        score, peaks = detect(light)
        assert not group_ridges(score, peaks, SCALE)


def test_bridge_needs_signal_and_finite_measurements():
    score, peaks = detect(trail())
    for fill in (np.nan, 0):
        broken = score.copy()
        broken[:, 58:63] = fill
        assert not group_ridges(broken, peaks, SCALE)
    # A broad, flat sheet of light offers no contrast against its flanks.
    assert not group_ridges(np.full_like(score, 50), peaks, SCALE)
    for peak in peaks:
        peak["shape"] = {"status": "insufficient_evidence", "elongated": None}
    assert not group_ridges(score, peaks, SCALE)


def test_spiral_arm_is_a_positive_mimic():
    azimuth = np.arctan2(Y, X)
    radius = 34 * np.exp(0.2 * azimuth)
    arm = np.exp(-0.5 * ((np.hypot(X, Y) - radius) / 1.2) ** 2)
    light = arm * (1 + 0.5 * np.cos(22 * azimuth)) * (abs(azimuth) < 0.95)
    score, peaks = detect(light)
    (group,) = group_ridges(score, peaks, SCALE)
    assert len(group["member_ids"]) >= 4
    assert "nearby_peak" in group["flags"]


def test_count_before_display_limit():
    score, peaks = detect(trail())
    field = np.tile(score, (4, 4))
    shifted = []
    for i in range(16):
        for p in peaks:
            shifted.append(
                dict(
                    p,
                    x=p["x"] + (i % 4) * len(X),
                    y=p["y"] + (i // 4) * len(Y),
                    id=f"P{len(shifted) + 1:03}",
                )
            )
    all_groups = group_ridges(field, shifted, SCALE, limit=None)
    assert len(all_groups) == 16
    assert group_ridges(field, shifted, SCALE) == all_groups[:MAX_GROUPS]
