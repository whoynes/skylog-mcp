import json

import duckdb
import pytest

from skylog import matching


def catalog(tmp_path, name, rows, *, flux=False):
    path = tmp_path / name
    with duckdb.connect() as db:
        extra = ", aper04_flux DOUBLE" if flux else ""
        db.execute(f"CREATE TABLE sources(label INTEGER, ra DOUBLE, dec DOUBLE{extra})")
        if rows:
            db.executemany(
                "INSERT INTO sources VALUES (" + ",".join("?" * len(rows[0])) + ")",
                rows,
            )
        db.execute("COPY sources TO ? (FORMAT PARQUET)", [str(path)])
    return path


def test_spherical_photometry_and_invalid_rows(tmp_path):
    first = catalog(
        tmp_path,
        "a",
        [
            (7, 359.9999, 0, 3),
            (7, 180, 89.9999, float("nan")),
            (8, 80, 0, None),
            (9, None, 0, 7),
            (10, 2, float("inf"), 8),
            (11, float("nan"), 0, 0),
        ],
        flux=True,
    )
    second = catalog(
        tmp_path, "b", [(1, 0.0001, 0), (2, 0, 89.9999), (3, 70, 0), (4, 0, -91)]
    )
    result = matching.match_sources(first, second, 1, 5)
    counts, samples = result["counts"], result["samples"]
    assert counts["first"] == {
        "total": 6,
        "matched": 2,
        "ambiguous": 0,
        "unmatched": 1,
        "invalid": 3,
    }
    assert counts["second"] == {
        "total": 4,
        "matched": 2,
        "ambiguous": 0,
        "unmatched": 1,
        "invalid": 1,
    }
    assert counts["candidate_pairs"] == counts["matched_pairs"] == 2
    pairs = samples["matched"]
    assert [pair["separation_arcsec"] for pair in pairs] == pytest.approx([0.72, 0.72])
    assert [pair["first"]["row_index"] for pair in pairs] == [0, 1]
    assert [pair["first"]["aper04_flux"] for pair in pairs] == [3, None]
    assert [row["label"] for row in samples["unmatched_first"]] == [8]
    assert [row["label"] for row in samples["unmatched_second"]] == [3]
    json.dumps(result, allow_nan=False)


def test_competition_in_both_directions(tmp_path):
    first = catalog(tmp_path, "a", [(1, 2, 0), (2, 10, 0), (3, 10.0001, 0)])
    second = catalog(tmp_path, "b", [(4, 2, 0), (5, 2, 0), (6, 10, 0)])
    result = matching.match_sources(first, second, 1, 3)
    counts = result["counts"]
    assert counts["first"]["ambiguous"] == counts["second"]["ambiguous"] == 3
    assert counts["matched_pairs"] == 0
    assert counts["candidate_pairs"] == 4
    samples = result["samples"]["ambiguous_first"]
    assert samples[0]["nearest"]["label"] == 4
    assert samples[0]["candidate_count"] == 2
    assert samples[2]["candidate_count"] == 1
    assert samples[2]["nearest_candidate_count"] == 2
    assert samples[2]["separation_arcsec"] == pytest.approx(0.36)
    bounded = matching.match_sources(first, second, 1, 1)
    assert bounded["counts"] == counts
    assert all(len(group) <= 1 for group in bounded["samples"].values())


def test_empty_catalog_and_limits(tmp_path, monkeypatch):
    first = catalog(tmp_path, "a", [])
    second = catalog(tmp_path, "b", [(2, 4, 90), (2, 50, 90)])
    result = matching.match_sources(first, second, 1, 0)
    assert result["counts"]["second"]["unmatched"] == 2
    assert all(not group for group in result["samples"].values())
    monkeypatch.setattr(matching, "_MAX_COMPARISONS", 2)
    with pytest.raises(ValueError, match="nearby comparisons"):
        matching.match_sources(second, second, 1, 0)
    monkeypatch.setattr(matching, "_MAX_ROWS", 1)
    with pytest.raises(ValueError, match="rows per catalog"):
        matching.match_sources(first, second, 1, 0)


@pytest.mark.parametrize(
    ("radius", "limit"), [(0, 1), (61, 0), (float("nan"), 1), (1, 101), (1, True)]
)
def test_invalid_bounds(radius, limit):
    with pytest.raises(ValueError):
        matching.match_sources(None, None, radius, limit)


def test_nearest_competitor_and_inclusive_radius(tmp_path):
    first = catalog(tmp_path, "a", [(1, 0, 0)])
    second = catalog(
        tmp_path, "b", [(2, 1 / 3600, 0), (3, 0.2 / 3600, 0), (4, 1.01 / 3600, 0)]
    )
    result = matching.match_sources(first, second, 1, 5)
    assert result["counts"]["candidate_pairs"] == 2
    ambiguous = result["samples"]["ambiguous_first"][0]
    assert ambiguous["nearest"]["label"] == 3
    assert ambiguous["separation_arcsec"] == pytest.approx(0.2)
    assert result["samples"]["unmatched_second"][0]["label"] == 4


def test_nonzero_longitude_radius_boundary(tmp_path):
    first = catalog(tmp_path, "a", [(1, 30, 0)])
    second = catalog(
        tmp_path, "b", [(2, 30 + 1 / 3600, 0), (3, 30 + 1.00001 / 3600, 0)]
    )
    result = matching.match_sources(first, second, 1, 1)
    assert result["counts"]["matched_pairs"] == 1
    assert result["samples"]["matched"][0]["second"]["label"] == 2


def test_pair_counts_against_astropy_all_pairs(tmp_path):
    import astropy.units as u
    import numpy as np
    from astropy.coordinates import SkyCoord

    rng = np.random.default_rng(817)

    # Compare the spatial index with an independent, exhaustive spherical test.
    def field():
        ra = (rng.normal(0, 0.001, 48) + np.repeat([0, 130, 314], 16)) % 360
        dec = rng.normal(0, 0.001, 48) + np.repeat([0, -42, 89.99], 16)
        return SkyCoord(ra=ra * u.deg, dec=dec * u.deg)

    left, right = field(), field()
    distance = left[:, None].separation(right[None, :]).arcsec
    paths = []
    for name, sky in (("left", left), ("right", right)):
        paths.append(
            catalog(
                tmp_path,
                name,
                [
                    (i, float(point.ra.deg), float(point.dec.deg))
                    for i, point in enumerate(sky)
                ],
            )
        )
    for radius in (0.1, 1.5, 10):
        near = distance <= radius
        pairs = near & (near.sum(0) == 1) & (near.sum(1)[:, None] == 1)
        report = matching.match_sources(*paths, radius, 100)
        assert report["counts"]["candidate_pairs"] == near.sum()
        assert report["counts"]["matched_pairs"] == pairs.sum()
        for side, axis in (("first", 1), ("second", 0)):
            assert report["counts"][side]["unmatched"] == (near.sum(axis) == 0).sum()
        for match in report["samples"]["matched"]:
            i, j = match["first"]["label"], match["second"]["label"]
            assert pairs[i, j]
            assert match["separation_arcsec"] == pytest.approx(distance[i, j], abs=1e-9)
