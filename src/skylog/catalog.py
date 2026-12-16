"""Safe, read-only reports over staged Roman source catalogs."""

from __future__ import annotations

import hashlib
import math
import os
import stat
from pathlib import Path
from urllib.parse import urlparse

import duckdb
from psycopg.rows import dict_row


class CatalogInputError(ValueError):
    """Safe client guidance. Use only controlled text and allowlisted fields."""


def _cache_file(job: dict) -> Path:
    digest = job.get("sha256")
    if (
        not isinstance(digest, str)
        or len(digest) != 64
        or any(char not in "0123456789abcdefABCDEF" for char in digest)
    ):
        raise ValueError("staged job has an invalid sha256")
    root = Path(os.getenv("SKYLOG_CACHE_DIR", "~/.cache/skylog")).expanduser().resolve()
    path = root / "sha256" / digest.lower()
    if path.resolve() != path:
        raise ValueError("cache path escapes cache root")
    uri = job.get("uri")
    if not isinstance(uri, str) or urlparse(uri).scheme == "s3":
        raise ValueError("S3 catalog reading is not supported yet")
    if uri != path.as_uri():
        raise ValueError("staged URI does not match its content-addressed cache path")
    size = job.get("size_bytes")
    if not isinstance(size, int) or isinstance(size, bool) or size < 0:
        raise ValueError("staged job has an invalid size")
    if not path.is_file() or path.stat().st_size != size:
        raise ValueError("staged catalog is missing or has the wrong size")
    digestor = hashlib.sha256()
    # Bound reads even if a local writer grows or replaces the file. Compare
    # the open descriptor with the final directory entry before trusting it.
    with path.open("rb", buffering=0) as source:
        before = os.fstat(source.fileno())
        if not stat.S_ISREG(before.st_mode) or before.st_size != size:
            raise ValueError("staged catalog changed before verification")
        remaining = size
        while remaining:
            chunk = source.read(min(1024 * 1024, remaining))
            if not chunk:
                raise ValueError("staged catalog truncated during verification")
            digestor.update(chunk)
            remaining -= len(chunk)
        after = os.fstat(source.fileno())
        if (
            after.st_size != size
            or before.st_mtime_ns != after.st_mtime_ns
            or before.st_ctime_ns != after.st_ctime_ns
            or not os.path.samestat(after, path.lstat())
            or path.resolve() != path
        ):
            raise ValueError("staged catalog changed during verification")
    if digestor.hexdigest() != digest.lower():
        raise ValueError("staged catalog checksum does not match")
    return path


def staged_catalog(conn, file_set: str) -> tuple[Path, dict]:
    """Resolve a verified local job and the latest search metadata for its file set."""
    if not isinstance(file_set, str) or not file_set.strip() or len(file_set) > 512:
        raise ValueError("Invalid file set")
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT j.file_set, j.uri, j.sha256, j.size_bytes, e.request_id AS search_id,
                   upper(e.metadata->>'optical_element') AS optical_element,
                   e.metadata->>'dataset_category' AS dataset_category,
                   e.metadata->>'calibration_software_version' AS calibration_software_version,
                   e.metadata->>'crds_context' AS crds_context
            FROM retrieval_jobs j LEFT JOIN events e ON e.observation_id = j.file_set
            WHERE j.file_set = %s AND j.status = 'staged'
            ORDER BY e.id DESC LIMIT 1
            """,
            (file_set,),
        )
        job = cur.fetchone()
    if job is None:
        raise CatalogInputError(
            "No staged catalog. Check list_requests and wait for the worker."
        )
    try:
        path = _cache_file(job)
    except (ValueError, OSError, RuntimeError):
        raise CatalogInputError(
            "Local catalog verification failed. Check for S3 storage, missing files or a checksum mismatch."
        ) from None
    del job["uri"]
    job["metadata_scope"] = (
        "Latest search only. The staged digest identifies the bytes. "
        "Their calibration and archive revision are unverified."
    )
    return path, job


def matched_catalogs(conn, first: str, second: str, radius_arcsec: float, limit: int):
    """Require two distinct recorded imaging bands before comparing positions."""
    from .instruments import AREA
    from .matching import match_sources

    if first == second or not 0 < radius_arcsec <= 60:
        raise ValueError("Choose different catalogs and a radius in (0, 60] arcsec")
    a, left = staged_catalog(conn, first)
    b, right = staged_catalog(conn, second)
    bands = [item["optical_element"] for item in (left, right)]
    known = {
        band for detector in AREA["detectors"].values() for band in detector["peak_m2"]
    }
    if len(set(bands)) != 2 or not known.issuperset(bands):
        raise CatalogInputError(
            "Two distinct recorded WFI imaging filters are required."
        )
    if left["sha256"].lower() == right["sha256"].lower():
        raise CatalogInputError("Both jobs refer to the same catalog.")
    return {
        "inputs": {"first": left, "second": right},
        "coordinates": "Catalog ra, dec assumed ICRS degrees",
        "photometry": "Unconverted catalog values. Verify flux units, AB magnitudes and errors against the product schema.",
        "limitations": (
            "Positional candidates only. No epoch propagation, astrometric correction, "
            "quality cuts or depth and footprint matching. Check flags and uncertainties."
        ),
        **match_sources(a, b, radius_arcsec, limit),
    }


def catalog_report(conn, *, file_set: str, limit: int = 10) -> dict:
    """Return a count and small coordinate sample from one staged catalog."""
    if isinstance(limit, bool) or not isinstance(limit, int) or not 0 <= limit <= 100:
        raise ValueError("limit must be between 0 and 100")
    path, _ = staged_catalog(conn, file_set)
    db = duckdb.connect(":memory:")
    try:
        count = db.execute(
            "SELECT count(*) FROM read_parquet(?)", [str(path)]
        ).fetchone()[0]
        sample = db.execute(
            "SELECT label, ra, dec FROM read_parquet(?) ORDER BY label LIMIT ?",
            [str(path), limit],
        ).fetchall()
    finally:
        db.close()
    cleaned = []
    for label, ra, dec in sample:
        cleaned.append(
            {
                "label": label,
                "ra": ra if ra is None or math.isfinite(float(ra)) else None,
                "dec": dec if dec is None or math.isfinite(float(dec)) else None,
            }
        )
    return {"file_set": file_set, "count": int(count), "sample": cleaned}
