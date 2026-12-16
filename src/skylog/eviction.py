"""Read-only, operator-facing estimates for selected local catalog jobs."""

import re

from psycopg.rows import dict_row

from .catalog import _cache_file

# Cap local reads independently of the worker's configurable transfer quota.
_MAX_VERIFY_BYTES = 64 * 1024 * 1024


def _inspect(job, remaining):
    size = job["size_bytes"]
    if job["status"] != "staged":
        return "not_staged", 0
    if (job["uri"] or "").startswith("s3:"):
        return "remote", 0
    if job["shared"] or job["requests"] > 1:
        return "shared", 0
    if not size or not job["sha256"]:
        return "unverified", 0
    if size > remaining:
        return "verification_budget_exceeded", 0
    try:
        path = _cache_file(job)
        if path.stat().st_nlink != 1:
            return "shared", size
    except (ValueError, OSError, RuntimeError):
        # Reserve the whole attempted size even on checksum failure.
        return "unverified", size
    return "candidate", size


def preview_eviction(conn, file_sets: list[str]) -> dict:
    """Check one ledger snapshot. No deletion, job changes or worker locks."""
    if not 1 <= len(file_sets) <= 20 or any(
        not name.strip() or len(name) > 512 for name in file_sets
    ):
        raise ValueError("Supply 1–20 file set names")
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT j.id, j.file_set, j.status, j.size_bytes, j.sha256, j.uri,
                   (SELECT count(*) FROM retrieval_requests r WHERE r.job_id=j.id) AS requests,
                   EXISTS (
                       SELECT 1 FROM retrieval_jobs other WHERE other.id <> j.id
                       AND (lower(other.sha256)=lower(j.sha256) OR other.uri=j.uri)
                   ) AS shared
            FROM retrieval_jobs j WHERE j.file_set = ANY(%s)
            """,
            (file_sets,),
        )
        jobs = {row["file_set"]: row for row in cur.fetchall()}
    remaining = _MAX_VERIFY_BYTES
    candidates = 0
    items = []
    for name in dict.fromkeys(file_sets):
        job = jobs.get(name)
        if not job:
            items.append({"file_set": name, "reason": "unknown"})
            continue
        reason, charged = _inspect(job, remaining)
        remaining -= charged
        if reason == "candidate":
            candidates += job["size_bytes"]
        items.append(
            {
                "file_set": name,
                "job_id": job["id"],
                "status": job["status"],
                "sha256": job["sha256"]
                if re.fullmatch(r"[a-fA-F0-9]{64}", job["sha256"] or "")
                else None,
                "size_bytes": job["size_bytes"],
                "requests": job["requests"],
                "reason": reason,
            }
        )
    return {
        "dry_run": True,
        "candidate_bytes": candidates,
        "verification_budget_bytes": _MAX_VERIFY_BYTES,
        "items": items,
        "scope": (
            "Snapshot of this ledger only. Candidate bytes are logical file sizes. "
            "Other ledgers, active readers, backups and filesystem sharing may be invisible. "
            "Operator review required. Never delete files while jobs remain staged."
        ),
    }
