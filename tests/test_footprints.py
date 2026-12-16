import pytest

from skylog.footprints import summarize_footprints


def summary(regions, ra=0, dec=0, radius=60):
    return summarize_footprints([{"s_region": r} for r in regions], ra, dec, radius)


def test_equal_area_and_overlap():
    result = summary(["circle ICRS 0 0 1", "CIRCLE 0 0 .5"])
    assert result["covered_fraction"] == 1
    assert result["gap_fraction"] == 0
    assert result["overlap_fraction"] == pytest.approx(0.25, abs=0.002)
    assert result["center_depth"] == result["max_sample_depth"] == 2
    assert result["example_gap"] is None
    assert result["example_overlap"] is not None


@pytest.mark.parametrize(
    "corners", ["359 -2 2 -2 2 2 359 2 359 -2", "359 2 2 2 2 -2 359 -2"]
)
def test_wrapped_polygon(corners):
    result = summary(["POLYGON ICRS " + corners], radius=30)
    assert result["usable_footprint_count"] == 1
    assert result["covered_fraction"] == 1
    assert result["overlap_fraction"] == 0


def test_polar_polygon_and_distant_circle():
    regions = ["POLYGON 0 88 120 88 240 88", "CIRCLE 0 -90 1"]
    assert summary(regions, dec=90, radius=30)["covered_fraction"] == 1
    assert summary(regions, dec=-80, radius=30)["gap_fraction"] == 1


def test_disjoint_halves_and_unknown_footprints():
    regions = [
        "POLYGON 0 -1 2 -1 2 1 0 1",
        None,
        "",
        "UNION ICRS",
        "CIRCLE 0 nan 1",
        "POLYGON 359 -1 1 1 359 1 1 -1",
        "POLYGON 0 0 1 0 2 0",
        "CIRCLE FK5 0 0 1",
    ]
    result = summary(regions, radius=30)
    assert result["unknown_footprint_count"] == 7
    assert result["covered_fraction"] == pytest.approx(0.5, abs=0.01)
    assert result["center_depth"] == 1
    assert result["example_gap"]["ra_deg"] > 359
    assert result == summary(regions, radius=30)


def test_empty_result_and_bounds():
    result = summary([])
    assert result["gap_fraction"] == 1
    assert result["center_depth"] == 0
    with pytest.raises(ValueError):
        summary([None] * 501)
    with pytest.raises(ValueError):
        summary([], dec=95)


def test_unknown_is_not_empty_sky():
    result = summary(["UNION ICRS", None])
    assert result["gap_fraction"] is None and result["center_depth"] is None
    assert result["unknown_footprint_count"] == 2 and result["example_gap"] is None
