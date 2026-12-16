import hashlib

import duckdb
import pytest

from skylog.compare import compare_catalogs


def _stage(conn, tmp_path, monkeypatch, file_set, rows, cache):
    source = tmp_path / f"{file_set}.parquet"
    with duckdb.connect() as db:
        db.execute(
            "CREATE TABLE fixture(x_centroid DOUBLE, y_centroid DOUBLE, det_significance DOUBLE, ellipticity DOUBLE, orientation_pix DOUBLE, fwhm DOUBLE)"
        )
        db.executemany("INSERT INTO fixture VALUES (?, ?, ?, ?, ?, ?)", rows)
        db.execute("COPY fixture TO ? (FORMAT PARQUET)", [str(source)])
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    destination = cache / "sha256" / digest
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(source.read_bytes())
    monkeypatch.setenv("SKYLOG_CACHE_DIR", str(cache))
    conn.execute("INSERT INTO observations (observation_id) VALUES (%s)", (file_set,))
    conn.execute(
        "INSERT INTO retrieval_jobs (file_set, status, size_bytes, uri, sha256) "
        "VALUES (%s, 'staged', %s, %s, %s)",
        (file_set, destination.stat().st_size, destination.as_uri(), digest),
    )
    return digest


def test_compare_catalogs_fixed_cuts_shapes_and_reversal(conn, tmp_path, monkeypatch):
    cache = tmp_path / "cache"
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
    first_hash = _stage(conn, tmp_path, monkeypatch, "first", first, cache)
    second_hash = _stage(conn, tmp_path, monkeypatch, "second", second, cache)

    result = compare_catalogs(conn, "first", "second")

    assert [(item["file_set"], item["sha256"]) for item in result["catalogs"]] == [
        ("first", first_hash),
        ("second", second_hash),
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
    reverse = compare_catalogs(conn, "second", "first")
    assert reverse["reversal_thresholds"] == result["reversal_thresholds"]
    assert high["reversal"] is True
    assert result["reversal"] is True


def test_compare_catalogs_null_denominator_and_input_validation(
    conn, tmp_path, monkeypatch
):
    cache = tmp_path / "cache"
    digest_a = _stage(
        conn,
        tmp_path,
        monkeypatch,
        "a",
        [(128.0, 128.0, 10.0, 0.2, 0.0, 1.0)],
        cache,
    )
    _stage(
        conn,
        tmp_path,
        monkeypatch,
        "b",
        [(128.0, 128.0, -1.0, 0.2, 0.0, 1.0)],
        cache,
    )
    result = compare_catalogs(conn, "a", "b")
    assert result["minimum_significance"][0]["counts"] == [1, 0]
    assert result["minimum_significance"][0]["relative_deficit"] is None
    assert result["minimum_significance"][0]["morphology"][1] == {
        "coherent_ellipticity": None,
        "median_ellipticity": None,
    }
    assert result["catalogs"][0]["sha256"] == digest_a

    with pytest.raises(ValueError, match="distinct"):
        compare_catalogs(conn, "a", "a")
    with pytest.raises(ValueError, match="staged"):
        compare_catalogs(conn, "a", "missing")


def test_skycells_are_not_detector_exposures(conn, tmp_path, monkeypatch):
    from skylog import instruments, ledger
    from skylog.compare import _jobs

    _stage(conn, tmp_path, monkeypatch, "tile", [(200, 200, 10, 0.1, 0, 1)], tmp_path)
    ledger.record_search(
        conn,
        agent="mapper",
        criteria={"dataset_category": "skycell"},
        results=[{"fileSetName": "tile", "dataset_category": "skycell"}],
    )
    assert ledger.latest(conn)[0]["fileSetName"] == "tile"
    assert not ledger.latest(conn, detector_only=True)
    with pytest.raises(ValueError, match="detector"):
        instruments.exposure(conn, "tile")
    # Both detector comparisons and calibrated cutouts resolve jobs here.
    with pytest.raises(ValueError, match="detector"):
        _jobs(conn, "tile", "tile")
