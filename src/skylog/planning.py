"""Transfer estimates and atomic admission for bounded skycell selections."""

import os

import psycopg
from psycopg.rows import dict_row

from . import retrieval, worker
from .catalog import _cache_file
from .limits import cache_free_bytes as _cache_free_bytes
from .limits import storage_limit as _storage_limit

_MAX_VERIFY_BYTES = 64 * 1024 * 1024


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


def _validate(file_sets: list[str], budget_bytes: int) -> list[str]:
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
    return names


def _snapshot(conn, names):
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT selected.file_set, j.status, j.uri, j.sha256, j.size_bytes,
                   j.reserved_bytes, j.approved_bytes, totals.*
            FROM unnest(%s::text[]) WITH ORDINALITY AS selected(file_set, position)
            LEFT JOIN retrieval_jobs j USING (file_set)
            CROSS JOIN (
                SELECT COALESCE(sum(size_bytes) FILTER (WHERE status='staged'),0)
                           AS staged_global,
                       COALESCE(sum(reserved_bytes) FILTER (WHERE status IN ('queued','running')),0)
                           AS reserved_global,
                       count(*) FILTER (WHERE status='staged' AND size_bytes IS NULL)
                           AS unknown_staged
                FROM retrieval_jobs
            ) totals
            ORDER BY selected.position
            """,
            (names,),
        )
        return cur.fetchall()


def _prices(jobs):
    return _manifest_sizes(
        [
            job["file_set"]
            for job in jobs
            if job["status"] != "staged" and not job["reserved_bytes"]
        ]
    )


def plan_catalogs(conn, file_sets: list[str], budget_bytes: int) -> dict:
    """Estimate costs without reserving or requesting work."""
    names = _validate(file_sets, budget_bytes)
    jobs = _snapshot(conn, names)
    return _estimate(jobs, _prices(jobs), budget_bytes)


def _estimate(jobs, sizes, budget_bytes):
    # Keep estimates usable by both the Python and Tokio workers.
    maximum = min(33554432, _storage_limit("SKYLOG_MAX_PRODUCT_BYTES", "33554432"))
    quota = _storage_limit("SKYLOG_CACHE_BYTES", "268435456")
    operator_limit = _storage_limit("SKYLOG_MAX_REGION_BYTES", str(quota))
    minimum_free = _storage_limit("SKYLOG_MIN_FREE_BYTES", "0")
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
        if status in ("queued", "running") and job["reserved_bytes"]:
            size = job["reserved_bytes"]
            selected_reserved += size
        else:
            size = sizes.get(job["file_set"])
            if size is None:
                counts["unknown_sizes"] += 1
                blockers.add("unknown_product_size")
                continue
        if job.get("approved_bytes") is not None and job["approved_bytes"] != size:
            blockers.add("approved_size_changed")
        transfer += size
        if size > maximum:
            counts["over_product_limit"] += 1
            blockers.add("per_product_limit_exceeded")

    additional = transfer - selected_reserved
    if transfer > operator_limit:
        blockers.add("operator_budget_exceeded")
    if transfer > budget_bytes:
        blockers.add("caller_budget_exceeded")
    if transfer and jobs[0]["unknown_staged"]:
        blockers.add("unknown_quota_usage")
    if transfer and staged + reserved + additional > quota:
        blockers.add("cache_quota_exceeded")
    try:
        free = _cache_free_bytes()
    except (OSError, RuntimeError, ValueError):
        free = None
        if transfer:
            blockers.add("disk_space_unknown")
    # Allow for all pending writes, including reservations outside this selection.
    if transfer and free is not None and reserved + additional + minimum_free > free:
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
            "operator_region_limit": operator_limit,
            "minimum_free": minimum_free,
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


def admit_catalogs(conn, file_sets, budget_bytes, *, agent, purpose):
    """Recheck ledger state after network I/O. Admit all selected jobs or none."""
    names = _validate(file_sets, budget_bytes)
    if not 1 <= len(purpose.strip()) <= 500:
        raise ValueError("Supply a purpose of 1–500 characters")
    sizes = _prices(_snapshot(conn, names))
    # Take a fresh READ COMMITTED snapshot after obtaining the same quota lock
    # as reserve(). NOWAIT avoids waiting on a worker holding a row while it
    # resolves a product and tries to reserve. No archive I/O under either lock.
    try:
        with conn.transaction():
            if (
                conn.execute("SHOW transaction_isolation").fetchone()[0]
                != "read committed"
            ):
                raise ValueError("Regional admissions require READ COMMITTED")
            if not conn.execute(
                "SELECT pg_try_advisory_xact_lock(hashtext('skylog-retrieval-quota'))"
            ).fetchone()[0]:
                return _busy()
            conn.execute("LOCK TABLE retrieval_jobs IN EXCLUSIVE MODE NOWAIT")
            jobs = _snapshot(conn, names)
            plan = _estimate(jobs, sizes, budget_bytes)
            plan.update(
                dry_run=False,
                admitted=False,
                scope=(
                    "Regional admission checks pending catalog bytes against caller and operator limits. "
                    "Only an admitted request creates holds. Workers recheck sizes and capacity before transfer."
                ),
            )
            if any(
                row["status"] == "running" and not row["reserved_bytes"] for row in jobs
            ):
                plan["blockers"].append("worker_resolving_product")
                plan["eligible"] = False
            if not plan["eligible"]:
                return plan
            ids = []
            for row in jobs:
                name = row["file_set"]
                request = retrieval.enqueue(
                    conn, agent=agent, file_set=name, purpose=purpose
                )
                ids.append(request["id"])
                if row["status"] != "staged":
                    # Pin existing Tokio reservations too. A failed transfer
                    # releases its hold but retries must retain the same size.
                    size = row["reserved_bytes"] or sizes[name]
                    changed = conn.execute(
                        """UPDATE retrieval_jobs SET reserved_bytes=%s, approved_bytes=%s,
                           updated_at=now() WHERE id=%s AND status IN ('queued','running')
                           AND (approved_bytes IS NULL OR approved_bytes=%s)""",
                        (size, size, request["id"], size),
                    )
                    if changed.rowcount != 1:
                        raise ValueError("Job changed during admission")
            plan.update(admitted=True, job_ids=ids)
            return plan
    except psycopg.errors.LockNotAvailable:
        return _busy()


def _busy():
    return {
        "dry_run": False,
        "eligible": False,
        "admitted": False,
        "blockers": ["queue_busy"],
        "scope": "No jobs requested. Retry after active transfers.",
    }
