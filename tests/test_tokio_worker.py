import hashlib
import os
import sys

import psycopg
import pytest

from skylog import retrieval
from skylog import tokio_worker as batch


@pytest.fixture
def queue(conn, tmp_path, monkeypatch):
    monkeypatch.setenv("SKYLOG_CACHE_DIR", str(tmp_path))
    monkeypatch.setenv("SKYLOG_RETRIEVER", sys.executable)
    monkeypatch.delenv("SKYLOG_S3_BUCKET", raising=False)
    monkeypatch.setattr(batch.worker, "resolve", lambda key: (key, 3))
    for key in ("one", "two"):
        conn.execute("INSERT INTO observations VALUES (%s)", (key,))
        retrieval.enqueue(conn, agent="me", file_set=key, purpose="check")
    return conn


def test_partial(queue, monkeypatch):
    def transfer(binary, root, jobs):
        assert len(jobs) == 2
        digest = hashlib.sha256(b"abc").hexdigest()
        (root / "sha256").mkdir()
        (root / "sha256" / digest).write_bytes(b"abc")
        return [digest, "ERROR"]

    monkeypatch.setattr(batch, "_transfer", transfer)
    batch.run_batch(queue, parallel=2)
    assert sorted(j["status"] for j in retrieval.list_requests(queue)) == [
        "failed",
        "staged",
    ]


def test_bounds_and_cleanup(queue, monkeypatch):
    monkeypatch.setenv("SKYLOG_CACHE_BYTES", "4")

    def crash(binary, root, jobs):
        assert len(jobs) == 1
        raise TimeoutError

    monkeypatch.setattr(batch, "_transfer", crash)
    with pytest.raises(TimeoutError):
        batch.run_batch(queue, parallel=2)
    assert {j["error"] for j in retrieval.list_requests(queue)} == {
        "QuotaExceeded",
        "InterruptedTransfer",
    }
    assert (
        queue.execute("SELECT sum(reserved_bytes) FROM retrieval_jobs").fetchone()[0]
        is None
    )


def test_session_lock_recovery(queue):
    schema = queue.execute("SHOW search_path").fetchone()[0]
    with psycopg.connect(
        os.environ["SKYLOG_TEST_DATABASE_URL"],
        autocommit=True,
        options=f"-c search_path={schema}",
    ) as other:
        key = batch._claim(other)["id"]
        batch._recover(queue)
        assert (
            queue.execute(
                "SELECT status FROM retrieval_jobs WHERE id=%s", (key,)
            ).fetchone()[0]
            == "running"
        )
    batch._recover(queue)
    assert (
        queue.execute(
            "SELECT status FROM retrieval_jobs WHERE id=%s", (key,)
        ).fetchone()[0]
        == "failed"
    )
