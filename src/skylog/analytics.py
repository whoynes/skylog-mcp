"""Small, bounded analytical reports for Roman metadata.

The SQL in this module is deliberately fixed.  Callers provide metadata and
report parameters, never SQL fragments, table names, or expressions.
"""

from __future__ import annotations

import math
import re
from pathlib import Path
from typing import Any

import duckdb

_MAX_ROWS = 10_000
_MAX_LIMIT = 100
_DETECTOR = re.compile(r"WFI(?:0[1-9]|1[0-8])\Z")
_COLUMNS = (
    "fileSetName",
    "detector",
    "productLevel",
    "optical_element",
    "exposure_time",
    "exposure_start_time",
    "exposure_end_time",
    "program",
    "ArchiveFileID",
    "s_region",
    "dataset_category",
    "visit_id",
    "visit_start_time",
    "pa_aperture",
)


def _rows(rows: list[dict]) -> list[tuple[Any, ...]]:
    if not isinstance(rows, list):
        raise TypeError("rows must be a list of dictionaries")
    if len(rows) > _MAX_ROWS:
        raise ValueError(f"at most {_MAX_ROWS} rows are supported")
    result: list[tuple[Any, ...]] = []
    seen: set[str] = set()
    for row in rows:
        if not isinstance(row, dict):
            raise TypeError("each row must be a dictionary")
        name = row.get("fileSetName")
        if not isinstance(name, str) or not name.strip() or len(name) > 512:
            raise ValueError("each row requires a nonempty fileSetName")
        if name in seen:  # The ledger's identity is one row per fileSetName.
            continue
        seen.add(name)
        values = []
        for column in _COLUMNS:
            value = row.get(column)
            if value is not None and not isinstance(value, (str, int, float, bool)):
                raise ValueError(f"unsupported value for {column}")
            if isinstance(value, float) and not math.isfinite(value):
                value = None
            values.append(value)
        values[_COLUMNS.index("dataset_category")] = (
            row.get("dataset_category") or "detector"
        )
        if values[1] is not None and (
            not isinstance(values[1], str) or not _DETECTOR.fullmatch(values[1].upper())
        ):
            raise ValueError("detector must be WFI01 through WFI18")
        if values[4] is not None:
            if isinstance(values[4], bool) or not isinstance(values[4], (int, float)):
                raise ValueError("exposure_time must be numeric")
            values[4] = float(values[4])
        result.append(tuple(values))
    return result


def _connection(data: list[tuple[Any, ...]]) -> duckdb.DuckDBPyConnection:
    conn = duckdb.connect(":memory:")
    conn.execute(
        """CREATE TEMP TABLE observations (
          fileSetName VARCHAR, detector VARCHAR, productLevel VARCHAR,
          optical_element VARCHAR, exposure_time DOUBLE,
          exposure_start_time VARCHAR, exposure_end_time VARCHAR,
          program BIGINT, ArchiveFileID VARCHAR, s_region VARCHAR,
          dataset_category VARCHAR, visit_id VARCHAR, visit_start_time VARCHAR, pa_aperture DOUBLE
        )"""
    )
    if data:
        conn.executemany(
            "INSERT INTO observations VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            data,
        )
    return conn


def analyze(
    rows: list[dict],
    *,
    report: str = "summary",
    detector: str | None = None,
    limit: int = 20,
) -> list[dict]:
    """Return a fixed, bounded report over normalized Roman metadata."""
    if report not in {"summary", "exposures"}:
        raise ValueError("report must be 'summary' or 'exposures'")
    if (
        isinstance(limit, bool)
        or not isinstance(limit, int)
        or not 1 <= limit <= _MAX_LIMIT
    ):
        raise ValueError(f"limit must be between 1 and {_MAX_LIMIT}")
    if detector is not None:
        if not isinstance(detector, str) or not _DETECTOR.fullmatch(detector.upper()):
            raise ValueError("detector must be WFI01 through WFI18")
        detector = detector.upper()
    data = _rows(rows)
    conn = _connection(data)
    try:
        if report == "summary":
            query = """SELECT detector, optical_element,
                COUNT(*)::BIGINT AS exposure_count,
                COALESCE(SUM(exposure_time), 0)::DOUBLE AS total_exposure_time
                FROM observations WHERE (? IS NULL OR detector = ?)
                GROUP BY detector, optical_element
                ORDER BY detector NULLS LAST, optical_element NULLS LAST
                LIMIT ?"""
        else:
            query = """SELECT fileSetName, detector, optical_element, exposure_time,
                exposure_start_time, exposure_end_time, program
                FROM observations WHERE (? IS NULL OR detector = ?)
                ORDER BY fileSetName LIMIT ?"""
        result = conn.execute(query, [detector, detector, limit]).fetchall()
        names = (
            ("detector", "optical_element", "exposure_count", "total_exposure_time")
            if report == "summary"
            else (
                "fileSetName",
                "detector",
                "optical_element",
                "exposure_time",
                "exposure_start_time",
                "exposure_end_time",
                "program",
            )
        )
        return [dict(zip(names, row)) for row in result]
    finally:
        conn.close()


def export_parquet(rows: list[dict], path: str | Path) -> None:
    """Export normalized metadata to Parquet for trusted local CLI use."""
    if not isinstance(path, (str, Path)) or not str(path):
        raise ValueError("path must be a nonempty path")
    conn = _connection(_rows(rows))
    try:
        # DuckDB binds the destination, so metadata cannot become SQL syntax.
        conn.execute("COPY observations TO ? (FORMAT PARQUET)", [str(path)])
    finally:
        conn.close()
