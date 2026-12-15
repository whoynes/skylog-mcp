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


def catalog_report(conn, *, file_set: str, limit: int = 10) -> dict:
    """Return a count and small coordinate sample from one staged catalog."""
    if not isinstance(file_set, str) or not file_set.strip():
        raise ValueError("file_set must be a non-empty string")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 0 <= limit <= 100:
        raise ValueError("limit must be between 0 and 100")
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            "SELECT file_set, uri, sha256, size_bytes FROM retrieval_jobs "
            "WHERE file_set = %s AND status = 'staged'",
            (file_set,),
        )
        job = cur.fetchone()
    if job is None:
        raise ValueError("no staged catalog for file_set")
    path = _cache_file(job)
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
