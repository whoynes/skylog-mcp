"""Opt-in local catalog staging. Keep archive discovery and ledger writes in Python."""

import os
import re
import shutil
import subprocess
from pathlib import Path

from . import retrieval, worker


def _recover(conn):
    # Negative job IDs are reserved for this worker. A dead backend releases
    # its session locks. SKIP LOCKED leaves uncommitted Python jobs alone.
    with conn.transaction():
        rows = conn.execute(
            "SELECT id FROM retrieval_jobs WHERE status='running' FOR UPDATE SKIP LOCKED"
        ).fetchall()
        for (key,) in rows:
            if conn.execute(
                "SELECT pg_try_advisory_xact_lock(%s::bigint)", (-key,)
            ).fetchone()[0]:
                retrieval.fail(conn, job_id=key, error="InterruptedTransfer")


def _claim(conn):
    with conn.transaction():
        job = retrieval.claim(conn)
        if job:
            conn.execute("SELECT pg_advisory_lock(%s::bigint)", (-job["id"],))
        return job


def _transfer(binary, root, jobs):
    arguments = [binary, "fetch", str(root)]
    for job in jobs:
        arguments.extend([job["source"], str(job["size"])])
    result = subprocess.run(
        arguments,
        capture_output=True,
        text=True,
        timeout=105,
        check=True,
        env={
            key: os.environ[key]
            for key in ("PATH", "HOME", "SSL_CERT_FILE", "SSL_CERT_DIR")
            if key in os.environ
        },
    )
    digests = result.stdout.splitlines()
    if len(digests) != len(jobs):
        raise ValueError("Incomplete transfer report")
    return digests


def run_batch(conn, *, parallel: int):
    """Run at most one bounded batch on a dedicated autocommit connection."""
    if not conn.autocommit or not 1 <= parallel <= 8:
        raise ValueError("Use a dedicated autocommit connection and 1–8 jobs.")
    if os.getenv("SKYLOG_S3_BUCKET"):
        raise ValueError("Use work-once for S3 targets.")
    binary = shutil.which(os.getenv("SKYLOG_RETRIEVER", "skylog-retrieve"))
    if not binary:
        raise ValueError(
            "Set SKYLOG_RETRIEVER to the built skylog-retrieve executable."
        )
    root = Path(os.getenv("SKYLOG_CACHE_DIR", "~/.cache/skylog")).expanduser().resolve()
    maximum = min(33554432, int(os.getenv("SKYLOG_MAX_PRODUCT_BYTES", "33554432")))
    quota = int(os.getenv("SKYLOG_CACHE_BYTES", "268435456"))
    _recover(conn)
    active, ready, results = [], [], []

    def failed(key, reason):
        retrieval.fail(conn, job_id=key, error=reason)
        results.append({"job_id": key, "error": reason})

    try:
        for _ in range(parallel):
            job = _claim(conn)
            if not job:
                break
            key = job["id"]
            active.append(key)
            try:
                uri, size = worker.resolve(job["file_set"])
            except Exception as exc:  # noqa: BLE001 - never persist an upstream URL
                failed(key, type(exc).__name__)
                continue
            if not retrieval.reserve(
                conn, job_id=key, size=size, max_bytes=maximum, quota_bytes=quota
            ):
                failed(key, "QuotaExceeded")
                continue
            ready.append({"id": key, "source": uri, "size": size})
        if ready:
            digests = _transfer(binary, root, ready)
            for job, digest in zip(ready, digests, strict=True):
                key = job["id"]
                if not re.fullmatch("[0-9a-f]{64}", digest):
                    failed(key, "TransferFailed")
                    continue
                path = root / "sha256" / digest
                if not path.is_file() or path.stat().st_size != job["size"]:
                    failed(key, "InvalidFile")
                    continue
                retrieval.finish(
                    conn, job_id=key, uri=path.as_uri(), sha256=digest, size=job["size"]
                )
                results.append({"job_id": key, "sha256": digest, "size": job["size"]})
    finally:
        if not conn.closed:
            for key in active:
                conn.execute(
                    """UPDATE retrieval_jobs SET status='failed',reserved_bytes=NULL,
                    error='InterruptedTransfer', updated_at=now() WHERE id=%s AND status='running'""",
                    (key,),
                )
                conn.execute("SELECT pg_advisory_unlock(%s::bigint)", (-key,))
    return {"jobs": results}
