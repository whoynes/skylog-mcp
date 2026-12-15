import os
from concurrent.futures import ThreadPoolExecutor

import psycopg
import pytest

from skylog import retrieval, worker


def test_concurrent_claims(conn):
    schema = conn.execute("SHOW search_path").fetchone()[0]
    conn.execute("INSERT INTO observations VALUES ('same')")

    def participant(agent):
        with psycopg.connect(
            os.environ["SKYLOG_TEST_DATABASE_URL"],
            autocommit=True,
            options=f"-c search_path={schema}",
        ) as db:
            retrieval.enqueue(db, agent=agent, file_set="same", purpose="repeat")
            return retrieval.claim(db)

    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = list(pool.map(participant, ["first", "second"]))
    assert sum(job is not None for job in jobs) == 1
    assert len(retrieval.list_requests(conn)) == 2


def test_limit_before_transfer(conn, monkeypatch):
    conn.execute("INSERT INTO observations VALUES ('first'),('second')")
    for key in ("first", "second"):
        retrieval.enqueue(conn, agent="test", file_set=key, purpose="quota")
    first = retrieval.claim(conn)
    assert retrieval.reserve(
        conn, job_id=first["id"], size=7, max_bytes=10, quota_bytes=10
    )
    monkeypatch.setenv("SKYLOG_CACHE_BYTES", "10")
    monkeypatch.setattr(worker, "resolve", lambda key: ("fixture", 5))
    monkeypatch.setattr(
        worker, "stream", lambda uri: pytest.fail("no transfer allowed")
    )
    with pytest.raises(RuntimeError, match="failed"):
        worker.run_once(conn)
    assert retrieval.list_requests(conn)[0]["status"] == "failed"


def test_interrupted_worker_releases_claim(conn, monkeypatch):
    conn.execute("INSERT INTO observations VALUES ('lost')")
    retrieval.enqueue(conn, agent="test", file_set="lost", purpose="crash")
    monkeypatch.setattr(worker, "resolve", lambda key: ("fixture", 5))

    def interrupt(uri):
        raise KeyboardInterrupt

    monkeypatch.setattr(worker, "stream", interrupt)
    with pytest.raises(KeyboardInterrupt):
        worker.run_once(conn)
    assert retrieval.claim(conn)["file_set"] == "lost"
