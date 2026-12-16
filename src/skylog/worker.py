"""One explicit work unit. Only public Roman detector source catalogs qualify."""

import os
from pathlib import Path

import requests
from astroquery.mast import MastMissions

from . import retrieval, storage

ENDPOINT = "https://mast.stsci.edu/search/roman_wfi/api/v0.1/retrieve_product"


def resolve(file_set):
    """Cross-check the identifier, filename, product type and access before staging."""
    products = MastMissions(mission="roman_wfi").get_product_list(file_set)
    return catalog_product(file_set, products)


def catalog_product(file_set, products):
    """Apply identical validation to individual and batched MAST manifests."""
    name = f"{file_set}_cat.parquet"
    matches = [
        row
        for row in products
        if row["dataset"] == file_set
        and row["filename"] == name
        and row["access"] == "PUBLIC"
        and row["uri"] == f"{file_set}/{name}"
    ]
    if len(matches) != 1 or int(matches[0]["size"]) <= 0:
        raise ValueError("No unambiguous public Roman source catalog")
    return str(matches[0]["uri"]), int(matches[0]["size"])


def stream(uri):
    with requests.get(
        ENDPOINT, params={"product_name": uri}, stream=True, timeout=(10, 45)
    ) as response:
        response.raise_for_status()
        yield from response.iter_content(chunk_size=256 * 1024)


def run_once(conn):
    if not conn.autocommit:
        raise ValueError(
            "Worker needs an autocommit connection for separate reservations"
        )
    # Keep the claim and its reservation in one transaction. If the process
    # disappears, PostgreSQL rolls both back. Transfers serialize at reserve().
    with conn.transaction():
        result = _process(conn)
    if "error" in result:
        raise RuntimeError(f"Job {result['job_id']} failed ({result['error']})")
    return result


def _process(conn):
    maximum = int(os.getenv("SKYLOG_MAX_PRODUCT_BYTES", "33554432"))
    quota = int(os.getenv("SKYLOG_CACHE_BYTES", "268435456"))
    root = Path(os.getenv("SKYLOG_CACHE_DIR", "~/.cache/skylog")).expanduser().resolve()
    job = retrieval.claim(conn)
    if job is None:
        return {"status": "idle"}
    job_id = job["id"]
    try:
        uri, size = resolve(job["file_set"])
        if not retrieval.reserve(
            conn, job_id=job_id, size=size, max_bytes=maximum, quota_bytes=quota
        ):
            raise ValueError("Reservation exceeds storage limits")
        stored = storage.store(
            stream(uri),
            root=root,
            expected_size=size,
            max_bytes=maximum,
            bucket=os.getenv("SKYLOG_S3_BUCKET") or None,
        )
    except Exception as exc:  # noqa: BLE001 - release reservation on any failure
        # Never log signed URLs, upstream response bodies, or connection details.
        retrieval.fail(conn, job_id=job_id, error=type(exc).__name__)
        return {"job_id": job_id, "error": type(exc).__name__}
    retrieval.finish(conn, job_id=job_id, **stored)
    return {"job_id": job_id, "source": uri, **stored}
