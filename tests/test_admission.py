"""Exercise regional transactions with independent PostgreSQL sessions."""

import hashlib
import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import psycopg
import pytest

from skylog import ledger, planning, retrieval


@pytest.fixture
def queue(conn, monkeypatch, tmp_path):
    for key, value in {
        "SKYLOG_CACHE_DIR": str(tmp_path),
        "SKYLOG_CACHE_BYTES": "100",
        "SKYLOG_MAX_REGION_BYTES": "100",
        "SKYLOG_MAX_PRODUCT_BYTES": "100",
        "SKYLOG_MIN_FREE_BYTES": "0",
    }.items():
        monkeypatch.setenv(key, value)
    monkeypatch.delenv("SKYLOG_S3_BUCKET", raising=False)
    monkeypatch.setattr(
        planning, "_manifest_sizes", lambda names: dict.fromkeys(names, 40)
    )
    ledger.record_search(
        conn,
        agent="fixture",
        criteria={},
        results=[
            {
                "fileSetName": name,
                "dataset_category": "skycell",
                "optical_element": "F158",
            }
            for name in ("a", "b", "c", "d")
        ],
    )
    return conn


def admit(db, names, budget=100):
    return planning.admit_catalogs(db, names, budget, agent="observer", purpose="test")


def connect(schema):
    return psycopg.connect(
        os.environ["SKYLOG_TEST_DATABASE_URL"],
        autocommit=True,
        options=f"-c search_path={schema}",
    )


def test_concurrent_disjoint_batches_cannot_oversubscribe(queue, monkeypatch):
    barrier = Barrier(2)
    schema = queue.execute("SHOW search_path").fetchone()[0]

    def prices(names):
        barrier.wait(timeout=10)
        return dict.fromkeys(names, 40)

    monkeypatch.setattr(planning, "_manifest_sizes", prices)

    def attempt(names):
        with connect(schema) as db:
            return admit(db, names)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(attempt, (["a", "b"], ["c", "d"])))
    assert sum(plan["admitted"] for plan in results) == 1
    denied = next(plan for plan in results if not plan["admitted"])
    assert set(denied["blockers"]) & {"cache_quota_exceeded", "queue_busy"}
    assert queue.execute(
        "SELECT count(*),sum(reserved_bytes) FROM retrieval_jobs"
    ).fetchone() == (2, 80)
    assert len(retrieval.list_requests(queue)) == 2


def test_recheck_after_manifest_changes(queue, monkeypatch):
    schema = queue.execute("SHOW search_path").fetchone()[0]

    def race(names):
        with connect(schema) as db:
            db.execute(
                "INSERT INTO retrieval_jobs(file_set,status,reserved_bytes) VALUES ('d','running',50)"
            )
        return dict.fromkeys(names, 40)

    monkeypatch.setattr(planning, "_manifest_sizes", race)
    plan = admit(queue, ["a", "b"])
    assert plan["blockers"] == ["cache_quota_exceeded"]
    assert not retrieval.list_requests(queue)


def test_legacy_job_gets_hold_and_staged_hits_cost_nothing(queue, tmp_path):
    first = retrieval.enqueue(queue, agent="prior", file_set="a", purpose="single")
    digest = hashlib.sha256(b"catalog").hexdigest()
    path = tmp_path / "sha256" / digest
    path.parent.mkdir()
    path.write_bytes(b"catalog")
    queue.execute(
        "INSERT INTO retrieval_jobs(file_set,status,size_bytes,sha256,uri) VALUES ('b','staged',7,%s,%s)",
        (digest, path.as_uri()),
    )
    assert admit(queue, ["b"], 0)["admitted"]
    plan = admit(queue, ["a", "b", "a"], 40)
    assert plan["job_ids"][0] == first["id"] and len(plan["job_ids"]) == 2
    assert plan["bytes"]["additional_quota"] == 40
    status = retrieval.cache_status(queue, limit=10, quota=100)
    assert status["queued_reserved_bytes"] == 40 and status["remaining_bytes"] == 53
    assert (
        planning.plan_catalogs(queue, ["a", "b"], 40)["bytes"]["additional_quota"] == 0
    )
    path.write_bytes(b"changed")
    assert admit(queue, ["b", "c"])["blockers"] == ["staged_verification_failed"]
    assert queue.execute("SELECT count(*) FROM retrieval_jobs").fetchone() == (2,)


def test_admission_rolls_back_on_mid_batch_error(queue, monkeypatch):
    original = retrieval.enqueue

    def enqueue(conn, **kwargs):
        if kwargs["file_set"] == "b":
            raise RuntimeError("synthetic failure")
        return original(conn, **kwargs)

    monkeypatch.setattr(retrieval, "enqueue", enqueue)
    with pytest.raises(RuntimeError, match="synthetic"):
        admit(queue, ["a", "b"])
    assert queue.execute("SELECT count(*) FROM retrieval_jobs").fetchone() == (0,)
    assert not retrieval.list_requests(queue)


def test_operator_controls_and_migration(queue, monkeypatch):
    ledger.migrate(queue)
    monkeypatch.setenv("SKYLOG_MAX_REGION_BYTES", "39")
    assert admit(queue, ["a"], 10**6)["blockers"] == ["operator_budget_exceeded"]
    monkeypatch.setenv("SKYLOG_MAX_REGION_BYTES", "40")
    monkeypatch.setattr(planning, "_cache_free_bytes", lambda: 44)
    monkeypatch.setenv("SKYLOG_MIN_FREE_BYTES", "5")
    assert admit(queue, ["a"])["blockers"] == ["insufficient_disk"]
    assert not retrieval.list_requests(queue)
    monkeypatch.setenv("SKYLOG_MIN_FREE_BYTES", "4")
    assert admit(queue, ["a"])["admitted"]


def test_locked_worker_is_a_retryable_refusal(queue):
    schema = queue.execute("SHOW search_path").fetchone()[0]
    retrieval.enqueue(queue, agent="worker", file_set="a", purpose="single")
    with connect(schema) as db, db.transaction():
        retrieval.claim(db)
        assert admit(queue, ["a", "b"])["blockers"] == ["queue_busy"]
    assert len(retrieval.list_requests(queue)) == 1


def test_claim_row_lock_does_not_deadlock_admission(queue):
    schema = queue.execute("SHOW search_path").fetchone()[0]
    retrieval.enqueue(queue, agent="worker", file_set="a", purpose="single")
    with connect(schema) as db, db.transaction(), queue.transaction():
        db.execute("SELECT id FROM retrieval_jobs WHERE file_set='a' FOR UPDATE")
        queue.execute("SET LOCAL statement_timeout='2s'")
        assert admit(queue, ["a", "b"])["blockers"] == ["queue_busy"]


def test_active_hold_reused_then_retained_after_failure(queue):
    queue.execute(
        "INSERT INTO retrieval_jobs(file_set,status,reserved_bytes) VALUES ('a','running',35)"
    )
    result = admit(queue, ["a"], 35)
    assert result["admitted"] and result["bytes"]["additional_quota"] == 0
    key = result["job_ids"][0]
    retrieval.fail(queue, job_id=key, error="interrupted")
    retrieval.retry(queue, job_id=key)
    assert admit(queue, ["a"])["blockers"] == ["approved_size_changed"]
    retrieval.claim(queue)
    assert not retrieval.reserve(
        queue, job_id=key, size=36, max_bytes=100, quota_bytes=100
    )


def test_lowered_limit_and_changed_storage_destination(queue, monkeypatch):
    key = admit(queue, ["a"])["job_ids"][0]
    monkeypatch.setenv("SKYLOG_CACHE_BYTES", "39")
    assert admit(queue, ["a"])["blockers"] == ["cache_quota_exceeded"]
    monkeypatch.setenv("SKYLOG_S3_BUCKET", "private")
    retrieval.claim(queue)
    assert not retrieval.reserve(
        queue, job_id=key, size=40, max_bytes=100, quota_bytes=100
    )


def test_nondefault_snapshot_fails_closed(queue):
    key = admit(queue, ["a"])["job_ids"][0]
    retrieval.claim(queue)
    with queue.transaction():
        queue.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
        assert not retrieval.reserve(
            queue, job_id=key, size=40, max_bytes=100, quota_bytes=100
        )
        with pytest.raises(ValueError, match="READ COMMITTED"):
            admit(queue, ["b"])
