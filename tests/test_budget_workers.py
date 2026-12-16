import hashlib
import sys

import pytest

from skylog import retrieval, tokio_worker, worker


def queue_job(conn, file_set, approved=None):
    conn.execute("INSERT INTO observations (observation_id) VALUES (%s)", (file_set,))
    return conn.execute(
        """INSERT INTO retrieval_jobs (file_set, approved_bytes, reserved_bytes)
           VALUES (%s, %s, %s) RETURNING id""",
        (file_set, approved, approved),
    ).fetchone()[0]


def job_state(conn, job_id):
    return conn.execute(
        "SELECT status, approved_bytes, reserved_bytes FROM retrieval_jobs WHERE id=%s",
        (job_id,),
    ).fetchone()


@pytest.fixture(params=["python", "tokio"])
def run_worker(request, conn, tmp_path, monkeypatch):
    monkeypatch.setenv("SKYLOG_CACHE_DIR", str(tmp_path))
    monkeypatch.setenv("SKYLOG_CACHE_BYTES", "10")
    monkeypatch.setenv("SKYLOG_MAX_PRODUCT_BYTES", "10")
    monkeypatch.setenv("SKYLOG_MIN_FREE_BYTES", "0")
    monkeypatch.setenv("SKYLOG_RETRIEVER", sys.executable)
    monkeypatch.delenv("SKYLOG_S3_BUCKET", raising=False)

    def run(file_set, size, *, allow_transfer):
        source = f"{file_set}/{file_set}_cat.parquet"
        payload = b"x" * size
        digest = hashlib.sha256(payload).hexdigest()

        def resolve(key):
            assert key == file_set
            return source, size

        def stream(uri):
            if not allow_transfer:
                pytest.fail(
                    "Worker started a transfer after admission should have failed"
                )
            assert uri == source
            return [payload]

        def transfer(binary, root, jobs):
            assert len(jobs) == 1
            assert jobs[0]["size"] == size
            (root / "sha256").mkdir(exist_ok=True)
            (root / "sha256" / digest).write_bytes(b"".join(stream(jobs[0]["source"])))
            return [digest]

        monkeypatch.setattr(worker, "resolve", resolve)
        monkeypatch.setattr(worker, "stream", stream)
        monkeypatch.setattr(tokio_worker, "_transfer", transfer)
        if request.param == "tokio":
            (result,) = tokio_worker.run_batch(conn, parallel=1)["jobs"]
            assert ("error" in result) == (not allow_transfer)
        elif allow_transfer:
            assert worker.run_once(conn)["sha256"] == digest
        else:
            with pytest.raises(RuntimeError, match="failed"):
                worker.run_once(conn)

    return run


def test_worker_uses_own_hold_at_full_quota(conn, run_worker):
    current = queue_job(conn, "first", approved=3)
    other = queue_job(conn, "second", approved=7)
    run_worker("first", 3, allow_transfer=True)
    assert job_state(conn, current) == ("staged", 3, None)
    assert job_state(conn, other) == ("queued", 7, 7)


def test_worker_preserves_other_queued_hold(conn, run_worker):
    legacy = queue_job(conn, "legacy")
    other = queue_job(conn, "regional", approved=7)
    run_worker("legacy", 4, allow_transfer=False)
    assert job_state(conn, legacy) == ("failed", None, None)
    assert job_state(conn, other) == ("queued", 7, 7)


def test_worker_rechecks_approved_size_after_retry(conn, run_worker):
    job_id = queue_job(conn, "regional", approved=5)
    for resolved in (4, 6):
        run_worker("regional", resolved, allow_transfer=False)
        assert job_state(conn, job_id) == ("failed", 5, None)
        retrieval.retry(conn, job_id=job_id)
    run_worker("regional", 5, allow_transfer=True)
    assert job_state(conn, job_id) == ("staged", 5, None)


def test_worker_checks_disk_floor_before_transfer(conn, run_worker, monkeypatch):
    job_id = queue_job(conn, "regional", approved=5)
    monkeypatch.setenv("SKYLOG_MIN_FREE_BYTES", str(2**60))
    run_worker("regional", 5, allow_transfer=False)
    assert job_state(conn, job_id) == ("failed", 5, None)
