import hashlib

import duckdb
import pytest

from skylog.compare import compare_catalogs


def _catalog(tmp_path, file_set, rows):
    source = tmp_path / f"{file_set}.parquet"
    with duckdb.connect() as db:
        db.execute(
            "CREATE TABLE fixture(x_centroid DOUBLE, y_centroid DOUBLE, det_significance DOUBLE, ellipticity DOUBLE, orientation_pix DOUBLE, fwhm DOUBLE)"
        )
        db.executemany("INSERT INTO fixture VALUES (?, ?, ?, ?, ?, ?)", rows)
        db.execute("COPY fixture TO ? (FORMAT PARQUET)", [str(source)])
    return source


def test_compare_catalogs_fixed_cuts_shapes_and_reversal(tmp_path):
    first = [
        (128.0, 128.0, 0.0, 0.2, 0.0, 1.0),
        (608.0, 128.0, 10.0, 0.4, 45.0, 1.0),
        (128.0, 608.0, 12.0, 0.6, 90.0, 1.0),
        (3968.0, 3968.0, 99.0, 0.8, 0.0, 1.0),  # upper edge is excluded
        (100.0, 128.0, 99.0, 0.9, 0.0, 1.0),  # outside the interior square
    ]
    second = [
        (128.0, 128.0, 0.0, 0.1, 0.0, 1.0),
        (608.0, 128.0, 5.0, 0.2, 0.0, 1.0),
        (128.0, 608.0, 7.0, 0.3, 0.0, 1.0),
        (608.0, 608.0, 12.0, 0.4, 0.0, 1.0),
    ]
    left = _catalog(tmp_path, "first", first)
    right = _catalog(tmp_path, "second", second)
    result = compare_catalogs(left, right)

    assert [(item["filename"], item["sha256"]) for item in result["catalogs"]] == [
        (path.name, hashlib.sha256(path.read_bytes()).hexdigest())
        for path in (left, right)
    ]
    assert result["catalogs"][0]["rows"] == 5
    assert result["catalogs"][0]["interior_rows"] == 3
    assert result["geometry"] == {
        "x_range": [128.0, 3968.0],
        "y_range": [128.0, 3968.0],
        "cells": 64,
        "cell_size": 480.0,
    }

    zero = result["minimum_significance"][0]
    assert zero["counts"] == [3, 4]
    assert zero["relative_deficit"] == pytest.approx(0.25)
    assert zero["paired_cells"]["fewer_in_first"] == 1
    assert zero["morphology"][0]["coherent_ellipticity"] == pytest.approx(
        abs((0.2 + 0.4j + -0.6) / 3), rel=1e-6
    )

    high = result["minimum_significance"][10]
    assert high["counts"] == [2, 1]
    assert high["relative_deficit"] == pytest.approx(-1.0)
    reverse = compare_catalogs(right, left)
    assert reverse["reversal_thresholds"] == result["reversal_thresholds"]
    assert high["reversal"] is True
    assert result["reversal"] is True


def test_compare_catalogs_null_denominator_and_input_validation(tmp_path):
    first = _catalog(tmp_path, "a", [(128.0, 128.0, 10.0, 0.2, 0.0, 1.0)])
    second = _catalog(tmp_path, "b", [(128.0, 128.0, -1.0, 0.2, 0.0, 1.0)])
    result = compare_catalogs(first, second)
    assert result["minimum_significance"][0]["counts"] == [1, 0]
    assert result["minimum_significance"][0]["relative_deficit"] is None
    assert result["minimum_significance"][0]["morphology"][1] == {
        "coherent_ellipticity": None,
        "median_ellipticity": None,
    }

    with pytest.raises(ValueError, match="distinct"):
        compare_catalogs(first, first)
