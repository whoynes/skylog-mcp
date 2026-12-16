"""Read-only transfer estimates for a bounded selection of known imaging catalogs."""

import os
import shutil
from pathlib import Path

from psycopg.rows import dict_row

from . import worker
from .catalog import _cache_file

_MAX_VERIFY_BYTES = 64 * 1024 * 1024


def _cache_free_bytes():
    root = Path(os.getenv("SKYLOG_CACHE_DIR", "~/.cache/skylog")).expanduser().resolve()
    # A first-use cache may be absent. Inspect its future filesystem without mkdir.
    while not root.exists() and root != root.parent:
        root = root.parent
    if not root.is_dir():
        raise ValueError("Invalid cache directory")
    return shutil.disk_usage(root).free


def _storage_limit(name, default):
    try:
        value = int(os.getenv(name, default))
    except ValueError:
        raise ValueError("Invalid worker storage limit") from None
    if value < 0:
        raise ValueError("Invalid worker storage limit")
    return value


def _manifest_sizes(names):
    """Batch skycell manifests. Unknown sizes block the plan without retries."""
    if not names:
        return {}
    sizes = {}
    try:
        client = worker.MastMissions(mission="roman_wfi")
        # Keep each request within a single Astroquery batch. Its multi-batch
        # progress display can otherwise write to the MCP stdio stream.
        for start in range(0, len(names), 25):
            batch = names[start : start + 25]
            products = client.get_product_list(batch, batch_size=25)
            for name in batch:
                try:
                    _, sizes[name] = worker.catalog_product(name, products)
                except (ValueError, KeyError, TypeError, OverflowError):
                    continue
    except Exception:  # noqa: BLE001 - stop on archive failure, never expose signed URLs
        return sizes
    return sizes


def plan_catalogs(conn, file_sets: list[str], budget_bytes: int) -> dict:
    """Estimate work for validated imaging inputs without reserving or requesting it."""
    if (
        not isinstance(budget_bytes, int)
        or isinstance(budget_bytes, bool)
        or budget_bytes < 0
    ):
        raise ValueError("Supply a non-negative integer byte budget")
    if not 1 <= len(file_sets) <= 150 or any(
        not isinstance(name, str) or not name.strip() or len(name) > 512
        for name in file_sets
    ):
        raise ValueError("Supply 1–150 file set names")
    names = list(dict.fromkeys(file_sets))
    # Keep estimates usable by both the Python and Tokio workers.
    maximum = min(33554432, _storage_limit("SKYLOG_MAX_PRODUCT_BYTES", "33554432"))
    quota = _storage_limit("SKYLOG_CACHE_BYTES", "268435456")
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT selected.file_set, j.status, j.uri, j.sha256, j.size_bytes,
                   j.reserved_bytes, totals.*
            FROM unnest(%s::text[]) WITH ORDINALITY AS selected(file_set, position)
            LEFT JOIN retrieval_jobs j USING (file_set)
            CROSS JOIN (
                SELECT COALESCE(sum(size_bytes) FILTER (WHERE status='staged'),0)
                           AS staged_global,
                       COALESCE(sum(reserved_bytes) FILTER (WHERE status='running'),0)
                           AS reserved_global,
                       count(*) FILTER (WHERE status='staged' AND size_bytes IS NULL)
                           AS unknown_staged
                FROM retrieval_jobs
            ) totals
            ORDER BY selected.position
            """,
            (names,),
        )
        jobs = cur.fetchall()
    counts = dict.fromkeys(
        (
            "verified_cache_hits",
            "unverified_staged",
            "new",
            "queued",
            "running",
            "failed",
            "unknown_sizes",
            "over_product_limit",
        ),
        0,
    )
    counts["selected"] = len(jobs)
    blockers = set()
    staged = int(jobs[0]["staged_global"])
    reserved = int(jobs[0]["reserved_global"])
    verification_left = _MAX_VERIFY_BYTES
    hits = selected_reserved = transfer = 0
    sizes = _manifest_sizes(
        [
            job["file_set"]
            for job in jobs
            if job["status"] != "staged"
            and not (job["status"] == "running" and job["reserved_bytes"])
        ]
    )
    for job in jobs:
        status = job["status"] or "new"
        if status == "staged":
            size = job["size_bytes"]
            if (job["uri"] or "").startswith("s3:"):
                blockers.add("remote_staged")
            elif not size:
                blockers.add("invalid_staged_size")
            elif size > verification_left:
                blockers.add("verification_budget_exceeded")
            else:
                verification_left -= size
                try:
                    _cache_file(job)
                except (ValueError, OSError, RuntimeError):
                    blockers.add("staged_verification_failed")
                else:
                    counts["verified_cache_hits"] += 1
                    hits += size
                    continue
            counts["unverified_staged"] += 1
            continue

        counts[status] += 1
        if status == "failed":
            blockers.add("retry_required")
        if status == "running" and job["reserved_bytes"]:
            size = job["reserved_bytes"]
            selected_reserved += size
        else:
            size = sizes.get(job["file_set"])
            if size is None:
                counts["unknown_sizes"] += 1
                blockers.add("unknown_product_size")
                continue
        transfer += size
        if size > maximum:
            counts["over_product_limit"] += 1
            blockers.add("per_product_limit_exceeded")

    additional = transfer - selected_reserved
    if transfer > budget_bytes:
        blockers.add("caller_budget_exceeded")
    if additional and jobs[0]["unknown_staged"]:
        blockers.add("unknown_quota_usage")
    if additional and staged + reserved + additional > quota:
        blockers.add("cache_quota_exceeded")
    try:
        free = _cache_free_bytes()
    except (OSError, RuntimeError, ValueError):
        free = None
        if transfer:
            blockers.add("disk_space_unknown")
    # Allow for all pending writes, including reservations outside this selection.
    if transfer and free is not None and reserved + additional > free:
        blockers.add("insufficient_disk")
    if transfer and os.getenv("SKYLOG_S3_BUCKET"):
        blockers.add("remote_storage_configured")
    return {
        "dry_run": True,
        "eligible": not blockers,
        "blockers": sorted(blockers),
        "counts": counts,
        "bytes": {
            "budget": budget_bytes,
            "per_product_limit": maximum,
            "cache_quota": quota,
            "staged_global": staged,
            "reserved_global": reserved,
            "verified_cache_hits": hits,
            "selected_reserved": selected_reserved,
            "known_transfer": transfer,
            "additional_quota": additional,
            "disk_free": free,
            "verification_budget": _MAX_VERIFY_BYTES,
        },
        "scope": (
            "Committed snapshot only. Active work-once transfers can still appear queued. Known transfer includes pending selected reservations "
            "and excludes staged products and unresolved sizes. Disk estimate allows for "
            "all visible reservations. Other workers can change available capacity. "
            "This dry run reserves no space."
        ),
    }
