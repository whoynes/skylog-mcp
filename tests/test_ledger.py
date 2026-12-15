import json
import os
import uuid

import psycopg
import pytest

from skylog import cli, ledger


@pytest.fixture
def conn():
    url = os.environ.get("SKYLOG_TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set SKYLOG_TEST_DATABASE_URL for integration tests")
    schema = "test_" + uuid.uuid4().hex
    with psycopg.connect(url, autocommit=True) as db:
        db.execute(f"CREATE SCHEMA {schema}")
        try:
            db.execute(f"SET search_path TO {schema}")
            ledger.migrate(db)
            yield db
        finally:
            db.execute(f"DROP SCHEMA {schema} CASCADE")


def test_history(conn):
    ledger.migrate(conn)
    row = {"fileSetName": "set-a", "s_region": "first"}
    updated = dict(row, s_region="second")
    for agent, rows in [("a", [row, row]), ("b", [updated]), ("c", [])]:
        ledger.record_search(
            conn, agent=agent, criteria={"program": 1054}, results=rows
        )
    assert conn.execute("SELECT count(*) FROM observations").fetchone()[0] == 1
    assert conn.execute("SELECT count(*) FROM events").fetchone()[0] == 3
    records = ledger.history(conn)
    assert [r["agent"] for r in records] == ["c", "b", "a"]
    assert [r["results"] for r in records] == [[], [updated], [row]]
    for table in ("requests", "events"):
        with pytest.raises(psycopg.errors.RaiseException, match="append-only"):
            conn.execute(f"DELETE FROM {table}")


def test_atomic(conn):
    with pytest.raises(psycopg.errors.CheckViolation):
        ledger.record_search(
            conn,
            agent="test",
            criteria={},
            results=[{"fileSetName": "valid"}, {"fileSetName": ""}],
        )
    assert ledger.history(conn) == []
    assert conn.execute("SELECT count(*) FROM observations").fetchone()[0] == 0


def test_cli(conn, monkeypatch, capsys):
    schema = conn.execute("SHOW search_path").fetchone()[0]
    monkeypatch.setenv("SKYLOG_DATABASE_URL", os.environ["SKYLOG_TEST_DATABASE_URL"])
    monkeypatch.setenv("PGOPTIONS", f"-c search_path={schema}")
    monkeypatch.setattr(cli.roman, "search", lambda params: [{"fileSetName": "demo"}])
    cli.main(["search", "--agent", "alice", "--program", "1054"])
    saved = json.loads(capsys.readouterr().out)
    cli.main(["history"])
    (record,) = json.loads(capsys.readouterr().out)
    assert record["id"] == saved["request_id"]
    assert record["criteria"]["mission"] == "roman_wfi"
    assert record["results"] == saved["results"]
