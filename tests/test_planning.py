import hashlib
from unittest.mock import MagicMock

import pytest

from skylog import planning
from skylog.planning import _manifest_sizes as resolve_sizes


def job(name, status=None, **fields):
    return dict(
        file_set=name,
        status=status,
        **{
            "uri": None,
            "sha256": None,
            "size_bytes": None,
            "reserved_bytes": None,
            "reserved_global": 0,
            "staged_global": 0,
            "unknown_staged": 0,
            **fields,
        },
    )


def ledger(*rows):
    conn = MagicMock()
    cursor = conn.cursor.return_value.__enter__.return_value
    cursor.fetchall.return_value = list(rows)
    return conn


@pytest.fixture(autouse=True)
def defaults(monkeypatch, tmp_path):
    monkeypatch.setenv("SKYLOG_CACHE_DIR", str(tmp_path))
    monkeypatch.delenv("SKYLOG_S3_BUCKET", raising=False)
    monkeypatch.setenv("SKYLOG_MAX_PRODUCT_BYTES", "30")
    monkeypatch.setenv("SKYLOG_CACHE_BYTES", "100")
    monkeypatch.setattr(
        planning, "_manifest_sizes", lambda names: dict.fromkeys(names, 20)
    )


def test_transfer_subtracts_hits_and_reservations(monkeypatch, tmp_path):
    digest = hashlib.sha256(b"abc").hexdigest()
    path = tmp_path / "sha256" / digest
    path.parent.mkdir()
    path.write_bytes(b"abc")
    lookup = MagicMock(return_value={"new": 20, "queued": 20})
    monkeypatch.setattr(planning, "_manifest_sizes", lookup)
    rows = [
        job("cached", "staged", size_bytes=3, sha256=digest, uri=path.as_uri()),
        job("active", "running", reserved_bytes=15),
        job("new"),
        job("queued", "queued"),
    ]
    for row in rows:
        row.update(staged_global=3, reserved_global=22)
    conn = ledger(*rows)
    plan = planning.plan_catalogs(
        conn, ["cached", "active", "new", "queued", "new"], 55
    )
    assert plan["eligible"] and plan["counts"]["verified_cache_hits"] == 1
    assert plan["counts"]["selected"] == 4
    assert plan["bytes"]["verified_cache_hits"] == 3
    assert plan["bytes"]["known_transfer"] == 55
    assert plan["bytes"]["additional_quota"] == 40
    lookup.assert_called_once_with(["new", "queued"])
    sql, params = conn.cursor.return_value.__enter__.return_value.execute.call_args.args
    assert sql.lstrip().startswith("SELECT") and params == (
        ["cached", "active", "new", "queued"],
    )
    assert str(tmp_path) not in str(plan)


def test_transfer_limits_and_retry(monkeypatch):
    conn = ledger(job("small", "failed", staged_global=71, reserved_global=10))
    monkeypatch.setenv("SKYLOG_MAX_PRODUCT_BYTES", "19")
    monkeypatch.setattr(planning, "_cache_free_bytes", lambda: 29)
    plan = planning.plan_catalogs(conn, ["small"], 19)
    assert not plan["eligible"]
    assert set(plan["blockers"]) == {
        "retry_required",
        "per_product_limit_exceeded",
        "cache_quota_exceeded",
        "insufficient_disk",
        "caller_budget_exceeded",
    }


def test_unknown_manifest_does_not_leak(monkeypatch):
    monkeypatch.setattr(planning, "_manifest_sizes", lambda _: {})
    plan = planning.plan_catalogs(ledger(job("pending", "running")), ["pending"], 10)
    assert plan["blockers"] == ["unknown_product_size"]
    assert plan["counts"]["unknown_sizes"] == 1 and "secret" not in str(plan)


def test_unusable_staged_files_charge_verification_budget(monkeypatch):
    monkeypatch.setattr(planning, "_MAX_VERIFY_BYTES", 5)
    verify = MagicMock(side_effect=OSError("secret"))
    monkeypatch.setattr(planning, "_cache_file", verify)
    rows = [
        job("s3", "staged", uri="s3://private", size_bytes=10),
        job("bad", "staged", uri="file:///secret", size_bytes=4),
        job("large", "staged", size_bytes=2),
    ]
    plan = planning.plan_catalogs(ledger(*rows), ["s3", "bad", "large"], 0)
    verify.assert_called_once()
    assert not plan["eligible"] and plan["counts"]["unverified_staged"] == 3
    assert set(plan["blockers"]) == {
        "remote_staged",
        "verification_budget_exceeded",
        "staged_verification_failed",
    }
    assert "private" not in str(plan) and "secret" not in str(plan)


def test_absent_cache_read_only(tmp_path, monkeypatch):
    absent = tmp_path / "future" / "cache"
    monkeypatch.setenv("SKYLOG_CACHE_DIR", str(absent))
    assert planning._cache_free_bytes() >= 0
    assert not absent.parent.exists()


@pytest.mark.parametrize(
    "names,budget", [([], 1), (["x"] * 151, 0), ([""], 1), (["x"], True), (["x"], -1)]
)
def test_bounds(names, budget):
    with pytest.raises(ValueError):
        planning.plan_catalogs(None, names, budget)


def test_batched_manifest_uses_worker_rules(monkeypatch):

    client = MagicMock()
    monkeypatch.setattr(planning.worker, "MastMissions", lambda mission: client)

    def row(name):
        return {
            "dataset": name,
            "filename": f"{name}_cat.parquet",
            "access": "PUBLIC",
            "uri": f"{name}/{name}_cat.parquet",
            "size": 12,
        }

    client.get_product_list.return_value = [
        row("first"),
        row("private") | {"access": "PRIVATE"},
        row("bad") | {"size": 0},
        row("duplicate"),
        row("duplicate"),
        row("second"),
    ]
    names = ["first", "second", "private", "bad", "duplicate", "absent"]
    assert resolve_sizes(names) == {"first": 12, "second": 12}
    client.get_product_list.assert_called_once_with(names, batch_size=25)
    client.get_product_list.side_effect = RuntimeError("secret URL")
    assert resolve_sizes(names) == {}


def test_respects_tokio_cap_even_with_higher_python_limit(monkeypatch):
    monkeypatch.setenv("SKYLOG_MAX_PRODUCT_BYTES", str(64 << 20))
    monkeypatch.setenv("SKYLOG_CACHE_BYTES", str(128 << 20))
    monkeypatch.setattr(planning, "_manifest_sizes", lambda _: {"large": 40 << 20})
    monkeypatch.setattr(planning, "_cache_free_bytes", lambda: 256 << 20)
    result = planning.plan_catalogs(ledger(job("large")), ["large"], 64 << 20)
    assert result["blockers"] == ["per_product_limit_exceeded"]


def test_manifest_batches_do_not_trigger_progress_bar(monkeypatch):
    client = MagicMock()
    monkeypatch.setattr(planning.worker, "MastMissions", lambda mission: client)
    client.get_product_list.return_value = []
    assert resolve_sizes([str(i) for i in range(51)]) == {}
    assert [len(call.args[0]) for call in client.get_product_list.call_args_list] == [
        25,
        25,
        1,
    ]
