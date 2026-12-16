"""Transactional retrieval queue and storage reservation ledger."""

from __future__ import annotations

import os
import re
from typing import Any

from psycopg.rows import dict_row

from .limits import cache_free_bytes, storage_limit

_SHA256 = re.compile(r"^[0-9a-fA-F]{64}$")


def _text(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string")
    return value.strip()


def _limit(limit: int) -> int:
    if not isinstance(limit, int) or isinstance(limit, bool) or limit < 0:
        raise ValueError("limit must be a non-negative integer")
    return limit


def enqueue(conn: Any, *, agent: str, file_set: str, purpose: str) -> dict:
    """Create one queue job per known file set and record each request separately."""
    agent, file_set, purpose = (
        _text(agent, "agent"),
        _text(file_set, "file_set"),
        _text(purpose, "purpose"),
    )
    with conn.transaction(), conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
                INSERT INTO retrieval_jobs (file_set) VALUES (%s)
                ON CONFLICT (file_set) DO NOTHING
                RETURNING id
                """,
            (file_set,),
        )
        inserted = cur.fetchone()
        if inserted:
            job_id = inserted["id"]
        else:
            cur.execute(
                "SELECT id FROM retrieval_jobs WHERE file_set = %s", (file_set,)
            )
            job_id = cur.fetchone()["id"]
        cur.execute(
            """
                INSERT INTO retrieval_requests (job_id, agent, purpose)
                VALUES (%s, %s, %s) RETURNING id, created_at
                """,
            (job_id, agent, purpose),
        )
        request = cur.fetchone()
    return {
        "id": job_id,
        "file_set": file_set,
        "agent": agent,
        "purpose": purpose,
        "request_id": request["id"],
    }


def list_requests(conn: Any, *, limit: int = 20) -> list[dict]:
    limit = _limit(limit)
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT r.id AS request_id, r.agent, r.purpose, r.created_at,
                   j.id, j.file_set, j.status, j.attempts, j.size_bytes,
                   j.uri, j.sha256, j.error, j.approved_bytes, j.reserved_bytes
            FROM retrieval_requests r JOIN retrieval_jobs j ON j.id = r.job_id
            ORDER BY r.created_at DESC, r.id DESC LIMIT %s
            """,
            (limit,),
        )
        return cur.fetchall()


def claim(conn: Any) -> dict | None:
    """Atomically claim the oldest queued job, safely across workers."""
    with conn.transaction(), conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
                SELECT id, file_set FROM retrieval_jobs
                WHERE status = 'queued' ORDER BY created_at, id
                FOR UPDATE SKIP LOCKED LIMIT 1
                """
        )
        job = cur.fetchone()
        if not job:
            return None
        cur.execute(
            """
                UPDATE retrieval_jobs
                SET status = 'running', attempts = attempts + 1, updated_at = now()
                WHERE id = %s
                """,
            (job["id"],),
        )
        return dict(job)


def reserve(
    conn: Any, *, job_id: int, size: int, max_bytes: int, quota_bytes: int
) -> bool:
    """Reserve bytes if both per-file and total staged/reserved quotas permit it."""
    if not isinstance(job_id, int) or isinstance(job_id, bool) or job_id <= 0:
        raise ValueError("job_id must be a positive integer")
    for value, name in (
        (size, "size"),
        (max_bytes, "max_bytes"),
        (quota_bytes, "quota_bytes"),
    ):
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            raise ValueError(f"{name} must be a non-negative integer")
    if size > max_bytes:
        return False
    with conn.transaction(), conn.cursor(row_factory=dict_row) as cur:
        cur.execute("SHOW transaction_isolation")
        if cur.fetchone()["transaction_isolation"] != "read committed":
            return False
        # A transaction-scoped advisory lock serializes all quota calculations.
        cur.execute("SELECT pg_advisory_xact_lock(hashtext('skylog-retrieval-quota'))")
        cur.execute(
            "SELECT status, reserved_bytes, approved_bytes FROM retrieval_jobs WHERE id = %s FOR UPDATE",
            (job_id,),
        )
        job = cur.fetchone()
        if not job or job["status"] != "running":
            return False
        approved = job["approved_bytes"]
        if approved is not None and (size != approved or os.getenv("SKYLOG_S3_BUCKET")):
            return False
        if job["reserved_bytes"] is not None and job["reserved_bytes"] != approved:
            return False
        # Do not count the selected job's own regional hold twice. Legacy
        # single-job requests still have to leave room for every other hold.
        cur.execute(
            """
            SELECT coalesce(sum(size_bytes) FILTER (WHERE status='staged'),0) AS staged,
                   coalesce(sum(reserved_bytes) FILTER (WHERE status IN ('queued','running')),0) AS pending,
                   count(*) FILTER (WHERE status='staged' AND size_bytes IS NULL) AS unknown
            FROM retrieval_jobs WHERE id <> %s
            """,
            (job_id,),
        )
        usage = cur.fetchone()
        pending = int(usage["pending"]) + size
        if usage["unknown"] or usage["staged"] + pending > quota_bytes:
            return False
        try:
            if (
                pending + storage_limit("SKYLOG_MIN_FREE_BYTES", "0")
                > cache_free_bytes()
            ):
                return False
        except (OSError, ValueError, RuntimeError):
            return False
        cur.execute(
            "UPDATE retrieval_jobs SET reserved_bytes = %s, updated_at = now() WHERE id = %s",
            (size, job_id),
        )
        return True


def finish(conn: Any, *, job_id: int, uri: str, sha256: str, size: int) -> None:
    uri, sha256 = _text(uri, "uri"), _text(sha256, "sha256")
    if not uri.endswith("/sha256/" + sha256) or not uri.startswith(
        ("s3://", "file:///")
    ):
        raise ValueError("URI must identify the stored digest")
    if not _SHA256.fullmatch(sha256):
        raise ValueError("sha256 must be 64 hexadecimal characters")
    with conn.transaction(), conn.cursor() as cur:
        cur.execute(
            """
            UPDATE retrieval_jobs SET status = 'staged', size_bytes = reserved_bytes,
                reserved_bytes = NULL, uri = %s, sha256 = lower(%s), error = NULL, updated_at = now()
            WHERE id = %s AND status = 'running' AND reserved_bytes = %s
            """,
            (uri, sha256, job_id, size),
        )
        if cur.rowcount != 1:
            raise ValueError("job is not running with a reservation")


def fail(conn: Any, *, job_id: int, error: str) -> None:
    error = _text(error, "error")
    with conn.transaction(), conn.cursor() as cur:
        cur.execute(
            """
                UPDATE retrieval_jobs SET status = 'failed', reserved_bytes = NULL,
                    error = %s, updated_at = now()
                WHERE id = %s AND status = 'running'
                """,
            (error, job_id),
        )
        if cur.rowcount != 1:
            raise ValueError("job is not running")


def retry(conn: Any, *, job_id: int) -> None:
    if not isinstance(job_id, int) or isinstance(job_id, bool) or job_id <= 0:
        raise ValueError("job_id must be a positive integer")
    with conn.transaction(), conn.cursor() as cur:
        cur.execute(
            """
                UPDATE retrieval_jobs SET status = 'queued', error = NULL,
                    reserved_bytes = NULL, updated_at = now()
                WHERE id = %s AND status = 'failed'
                """,
            (job_id,),
        )
        if cur.rowcount != 1:
            raise ValueError("job is not failed")


def cache_status(conn, *, limit: int, quota: int) -> dict:
    """Use the same job accounting as reserve, once per job regardless of requests."""
    if quota < 0 or not 1 <= limit <= 20:
        raise ValueError("Invalid cache quota or report limit")
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT count(*) FILTER (WHERE status='queued') AS queued_jobs,
                   count(*) FILTER (WHERE status='staged') AS staged_jobs,
                   coalesce(sum(size_bytes) FILTER (WHERE status='staged'),0)::bigint AS staged_bytes,
                   coalesce(sum(reserved_bytes) FILTER (WHERE status IN ('queued','running')),0)::bigint AS reserved_bytes,
                   coalesce(sum(reserved_bytes) FILTER (WHERE status='queued'),0)::bigint AS queued_reserved_bytes,
                   coalesce((SELECT json_agg(item) FROM (
                       SELECT file_set, size_bytes FROM retrieval_jobs
                       WHERE status='staged' ORDER BY size_bytes DESC, id LIMIT %s
                   ) item), '[]'::json) AS largest
            FROM retrieval_jobs
        """,
            (limit,),
        )
        result = cur.fetchone()
    result["quota_bytes"] = quota
    result["remaining_bytes"] = max(
        0, quota - result["staged_bytes"] - result["reserved_bytes"]
    )
    result["scope"] = (
        "Committed catalog jobs only. An active work-once transfer may still look queued until commit. Excludes images, exports and database storage."
    )
    return result
