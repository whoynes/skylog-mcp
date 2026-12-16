import hashlib

import duckdb
import pytest

from skylog import ledger
from skylog.catalog import catalog_report, staged_catalog


def test_catalog_report(conn, tmp_path, monkeypatch):
    file_set = "catalog-report-test"
    data = tmp_path / "catalog.parquet"
    duckdb.connect().execute(
        "COPY (SELECT * FROM (VALUES (2, 1.0, 2.0), (1, 3.0, 4.0)) t(label, ra, dec)) TO ? (FORMAT PARQUET)",
        [str(data)],
    )
    digest = hashlib.sha256(data.read_bytes()).hexdigest()
    root = tmp_path / "cache"
    destination = root / "sha256" / digest
    destination.parent.mkdir(parents=True)
    destination.write_bytes(data.read_bytes())
    monkeypatch.setenv("SKYLOG_CACHE_DIR", str(root))
    with conn.transaction():
        conn.execute(
            "INSERT INTO observations (observation_id) VALUES (%s)", (file_set,)
        )
        conn.execute(
            "INSERT INTO retrieval_jobs (file_set, status, size_bytes, uri, sha256) VALUES (%s, 'staged', %s, %s, %s)",
            (file_set, destination.stat().st_size, destination.as_uri(), digest),
        )
    report = catalog_report(conn, file_set=file_set, limit=1)
    later = ledger.record_search(
        conn,
        agent="later",
        criteria={},
        results=[{"fileSetName": file_set, "crds_context": "new"}],
    )
    _, metadata = staged_catalog(conn, file_set)
    assert metadata["sha256"] == digest and metadata["search_id"] == later
    assert metadata["crds_context"] == "new"
    assert "unverified" in metadata["metadata_scope"]
    assert report["count"] == 2
    assert report["sample"] == [{"label": 1, "ra": 3.0, "dec": 4.0}]


def test_catalog_rejects_s3(conn):
    conn.execute(
        "INSERT INTO observations (observation_id) VALUES (%s)", ("s3-catalog",)
    )
    conn.execute(
        "INSERT INTO retrieval_jobs (file_set,status,size_bytes,uri,sha256) VALUES (%s, 'staged', 0, %s, %s)",
        ("s3-catalog", "s3://bucket/sha256/x", "0" * 64),
    )
    with pytest.raises(ValueError, match="S3"):
        catalog_report(conn, file_set="s3-catalog")
