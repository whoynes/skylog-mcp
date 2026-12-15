import os
import uuid

import psycopg
import pytest

from skylog import ledger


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
