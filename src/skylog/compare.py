"""Bounded, descriptive comparisons of two staged Roman source catalogs.

The comparison intentionally operates on detector coordinates, matching the
H-001 replication.  Catalog paths are never SQL text: they are resolved from
the ledger's staged jobs and bound to DuckDB's ``read_parquet`` parameter.
"""

from __future__ import annotations

import math
from typing import Any

import duckdb
from psycopg.rows import dict_row

from .catalog import _cache_file

_LOW = 128.0
_HIGH = 3968.0
_CELL_SIZE = 480.0
_CELLS_PER_SIDE = 8
_CELL_COUNT = _CELLS_PER_SIDE * _CELLS_PER_SIDE
_THRESHOLDS = (0, 5, 7, 10, 12)

# Keep this query fixed.  In particular, neither paths nor expressions supplied
# by a caller may become SQL.  ``isfinite`` reproduces replication.py's
# ``np.isfinite`` handling for significance and shape values.
_CELL_QUERY = """
WITH source AS (
    SELECT
        CAST(floor((x_centroid - 128.0) / 480.0) AS INTEGER)
          + 8 * CAST(floor((y_centroid - 128.0) / 480.0) AS INTEGER) AS cell,
        det_significance AS significance,
        ellipticity,
        orientation_pix
    FROM read_parquet(?)
    WHERE x_centroid >= 128.0 AND x_centroid < 3968.0
      AND y_centroid >= 128.0 AND y_centroid < 3968.0
),
thresholds(threshold) AS (
    VALUES (0.0), (5.0), (7.0), (10.0), (12.0)
)
SELECT
    threshold,
    cell,
    count(*) FILTER (
        WHERE isfinite(significance) AND significance >= threshold
    ) AS selected_count,
    avg(CASE
        WHEN isfinite(significance) AND significance >= threshold
         AND isfinite(ellipticity) AND isfinite(orientation_pix)
        THEN ellipticity * cos(orientation_pix * pi() / 90.0)
    END) AS coherent_x,
    avg(CASE
        WHEN isfinite(significance) AND significance >= threshold
         AND isfinite(ellipticity) AND isfinite(orientation_pix)
        THEN ellipticity * sin(orientation_pix * pi() / 90.0)
    END) AS coherent_y,
    median(CASE
        WHEN isfinite(significance) AND significance >= threshold
         AND isfinite(ellipticity)
        THEN ellipticity
    END) AS median_ellipticity
FROM source
CROSS JOIN thresholds
GROUP BY threshold, cell
ORDER BY threshold, cell
"""

_MORPHOLOGY_QUERY = """
WITH source AS (
    SELECT det_significance AS significance, ellipticity, orientation_pix
    FROM read_parquet(?)
    WHERE x_centroid >= 128.0 AND x_centroid < 3968.0
      AND y_centroid >= 128.0 AND y_centroid < 3968.0
),
thresholds(threshold) AS (
    VALUES (0.0), (5.0), (7.0), (10.0), (12.0)
)
SELECT
    threshold,
    avg(CASE
        WHEN isfinite(significance) AND significance >= threshold
         AND isfinite(ellipticity) AND isfinite(orientation_pix)
        THEN ellipticity * cos(orientation_pix * pi() / 90.0)
    END) AS coherent_x,
    avg(CASE
        WHEN isfinite(significance) AND significance >= threshold
         AND isfinite(ellipticity) AND isfinite(orientation_pix)
        THEN ellipticity * sin(orientation_pix * pi() / 90.0)
    END) AS coherent_y,
    median(CASE
        WHEN isfinite(significance) AND significance >= threshold
         AND isfinite(ellipticity)
        THEN ellipticity
    END) AS median_ellipticity
FROM source
CROSS JOIN thresholds
GROUP BY threshold
ORDER BY threshold
"""

_COUNT_QUERY = """
SELECT
    count(*) AS rows,
    count(*) FILTER (
        WHERE x_centroid >= 128.0 AND x_centroid < 3968.0
          AND y_centroid >= 128.0 AND y_centroid < 3968.0
    ) AS interior_rows
FROM read_parquet(?)
"""

_LIMITATIONS = (
    "This is an observational catalog comparison and does not establish causality.",
    "Detection significance, blending, segmentation, background, and footprint differences can affect counts and shapes.",
    "Paired cells describe spatial variation only; neighboring cells may correlate and exposure-level uncertainty is not estimated.",
)


def _file_set(value: str, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} must be a non-empty string")
    if len(value) > 512:
        raise ValueError(f"{label} is too long")
    return value


def _jobs(conn, first: str, second: str) -> dict[str, dict[str, Any]]:
    """Resolve exactly the two requested staged jobs using bound parameters."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT file_set, uri, sha256, size_bytes
            FROM retrieval_jobs
            WHERE file_set IN (%s, %s) AND status = 'staged'
              AND NOT EXISTS (
                SELECT 1 FROM events WHERE observation_id = retrieval_jobs.file_set
                AND metadata->>'dataset_category' = 'skycell'
              )
            """,
            (first, second),
        )
        rows = cur.fetchall()
    jobs = {row["file_set"]: row for row in rows}
    missing = [name for name in (first, second) if name not in jobs]
    if missing:
        raise ValueError("both file sets must be known and staged detector exposures")
    return jobs


def _catalog_stats(
    path,
) -> tuple[int, int, dict[int, dict[int, dict[str, Any]]], dict[int, dict[str, Any]]]:
    """Read bounded aggregate rows from one local staged Parquet catalog."""
    db = duckdb.connect(":memory:")
    try:
        counts_row = db.execute(_COUNT_QUERY, [str(path)]).fetchone()
        rows, interior_rows = (int(counts_row[0]), int(counts_row[1]))
        aggregate_rows = db.execute(_CELL_QUERY, [str(path)]).fetchall()
        morphology_rows = db.execute(_MORPHOLOGY_QUERY, [str(path)]).fetchall()
    except duckdb.Error as exc:
        # Avoid exposing DuckDB's SQL/path details at the application boundary.
        raise ValueError(
            "staged catalog is not a compatible Roman source catalog"
        ) from exc
    finally:
        db.close()

    # Empty interiors produce no aggregate rows; initialize the complete fixed
    # 64-cell grid so paired-cell output remains stable and JSON-friendly.
    stats: dict[int, dict[int, dict[str, Any]]] = {
        threshold: {
            cell: {
                "count": 0,
                "coherent_x": None,
                "coherent_y": None,
                "median_ellipticity": None,
            }
            for cell in range(_CELL_COUNT)
        }
        for threshold in _THRESHOLDS
    }
    for (
        threshold,
        cell,
        count,
        coherent_x,
        coherent_y,
        median_ellipticity,
    ) in aggregate_rows:
        threshold = int(threshold)
        cell = int(cell)
        if threshold not in stats or not 0 <= cell < _CELL_COUNT:
            continue
        stats[threshold][cell] = {
            "count": int(count),
            "coherent_x": coherent_x,
            "coherent_y": coherent_y,
            "median_ellipticity": median_ellipticity,
        }
    morphology = {
        threshold: {
            "coherent_x": None,
            "coherent_y": None,
            "median_ellipticity": None,
        }
        for threshold in _THRESHOLDS
    }
    for threshold, coherent_x, coherent_y, median_ellipticity in morphology_rows:
        morphology[int(threshold)] = {
            "coherent_x": coherent_x,
            "coherent_y": coherent_y,
            "median_ellipticity": median_ellipticity,
        }
    return rows, interior_rows, stats, morphology


def _finite_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) else None


def _threshold_report(
    first: dict[int, dict[str, Any]],
    second: dict[int, dict[str, Any]],
    first_morphology: dict[str, Any],
    second_morphology: dict[str, Any],
) -> dict[str, Any]:
    first_cells = [first[cell]["count"] for cell in range(_CELL_COUNT)]
    second_cells = [second[cell]["count"] for cell in range(_CELL_COUNT)]
    first_count = sum(first_cells)
    second_count = sum(second_cells)
    deficit = None if second_count == 0 else 1.0 - first_count / second_count
    return {
        "counts": [first_count, second_count],
        # ``deficit`` follows the H-001 replication report; the longer alias
        # makes the signed denominator explicit for API consumers.
        "deficit": deficit,
        "relative_deficit": deficit,
        "paired_cells": {
            "first": first_cells,
            "second": second_cells,
            "fewer_in_first": sum(a < b for a, b in zip(first_cells, second_cells)),
            "equal": sum(a == b for a, b in zip(first_cells, second_cells)),
            "more_in_first": sum(a > b for a, b in zip(first_cells, second_cells)),
        },
        "morphology": [
            _morphology(first_morphology),
            _morphology(second_morphology),
        ],
    }


def _morphology(values: dict[str, Any]) -> dict[str, float | None]:
    coherent_x = _finite_float(values.get("coherent_x"))
    coherent_y = _finite_float(values.get("coherent_y"))
    coherent = (
        math.hypot(coherent_x, coherent_y)
        if coherent_x is not None and coherent_y is not None
        else None
    )
    return {
        "coherent_ellipticity": coherent,
        "median_ellipticity": _finite_float(values.get("median_ellipticity")),
    }


def compare_catalogs(conn, first: str, second: str) -> dict[str, Any]:
    """Compare two distinct staged local Roman catalogs.

    The result is descriptive only.  It uses the H-001 interior detector
    square, 64 paired cells, and fixed minimum-significance thresholds.
    """
    first = _file_set(first, "first")
    second = _file_set(second, "second")
    if first == second:
        raise ValueError("first and second file sets must be distinct")

    jobs = _jobs(conn, first, second)
    paths = {name: _cache_file(jobs[name]) for name in (first, second)}
    reports = {}
    for name in (first, second):
        rows, interior_rows, stats, morphology = _catalog_stats(paths[name])
        reports[name] = {
            "file_set": name,
            "sha256": jobs[name]["sha256"],
            "rows": rows,
            "interior_rows": interior_rows,
            "stats": stats,
            "morphology": morphology,
        }

    thresholds = {
        threshold: _threshold_report(
            reports[first]["stats"][threshold],
            reports[second]["stats"][threshold],
            reports[first]["morphology"][threshold],
            reports[second]["morphology"][threshold],
        )
        for threshold in _THRESHOLDS
    }
    a, b = thresholds[0]["counts"]
    for report in thresholds.values():
        x, y = report["counts"]
        report["reversal"] = (a - b) * (x - y) < 0
    reversal_thresholds = [
        threshold for threshold, report in thresholds.items() if report["reversal"]
    ]
    return {
        "catalogs": [
            {
                key: reports[name][key]
                for key in ("file_set", "sha256", "rows", "interior_rows")
            }
            for name in (first, second)
        ],
        "geometry": {
            "x_range": [_LOW, _HIGH],
            "y_range": [_LOW, _HIGH],
            "cells": _CELL_COUNT,
            "cell_size": _CELL_SIZE,
        },
        "minimum_significance": thresholds,
        "reversal": bool(reversal_thresholds),
        "reversal_thresholds": reversal_thresholds,
        "limitations": list(_LIMITATIONS),
    }
