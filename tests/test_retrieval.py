import hashlib

from skylog.retrieval import claim, enqueue, fail, finish, list_requests, reserve, retry


def test_enqueue_claim_reserve_finish(conn):
    file_set = "retrieval-test-set"
    # The shared fixture has already installed the ledger migrations.
    conn.execute("INSERT INTO observations (observation_id) VALUES (%s)", (file_set,))
    enqueue(conn, agent="pytest", file_set=file_set, purpose="archive")
    job = claim(conn)
    assert job and job["file_set"] == file_set
    assert reserve(conn, job_id=job["id"], size=12, max_bytes=100, quota_bytes=100)
    from skylog.retrieval import cache_status

    status = cache_status(conn, limit=1, quota=100)
    assert status["reserved_bytes"] == 12 and status["remaining_bytes"] == 88
    assert status["staged_bytes"] == 0 and status["largest"] == []
    finish(
        conn,
        job_id=job["id"],
        size=12,
        uri="s3://bucket/sha256/" + hashlib.sha256(b"x").hexdigest(),
        sha256=hashlib.sha256(b"x").hexdigest(),
    )
    assert list_requests(conn, limit=1)[0]["status"] == "staged"


def test_failed_job_can_be_retried(conn):
    file_set = "retrieval-test-failure"
    conn.execute("INSERT INTO observations (observation_id) VALUES (%s)", (file_set,))
    enqueue(conn, agent="pytest", file_set=file_set, purpose="retry")
    job = claim(conn)
    assert job
    fail(conn, job_id=job["id"], error="temporary")
    retry(conn, job_id=job["id"])
    retried = claim(conn)
    assert retried and retried["id"] == job["id"]


def test_reservation_rejects_oversized_file(conn):
    file_set = "retrieval-test-size"
    conn.execute("INSERT INTO observations (observation_id) VALUES (%s)", (file_set,))
    enqueue(conn, agent="pytest", file_set=file_set, purpose="limit")
    job = claim(conn)
    assert job
    assert (
        reserve(conn, job_id=job["id"], size=101, max_bytes=100, quota_bytes=100)
        is False
    )
