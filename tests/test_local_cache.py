"""Exercise the default product cache with local synthetic bytes only."""

import hashlib
import json
import multiprocessing
import os
import time
from types import SimpleNamespace

import pytest
import requests

from skylog.local_cache import RESERVE_BYTES, Cache, LocalCacheError


def _payload(data=b"abc", **metadata):
    def write(path):
        assert not path.exists()
        path.write_bytes(data)
        return metadata

    return write


def _unexpected(_):
    pytest.fail("The producer should not have been called")


@pytest.fixture
def cache(tmp_path, monkeypatch):
    monkeypatch.setenv("SKYLOG_CACHE_DIR", str(tmp_path))
    monkeypatch.setenv("SKYLOG_CACHE_BYTES", "1024")
    monkeypatch.delenv("SKYLOG_CACHE_ONLY", raising=False)
    return Cache()


def test_reuse_across_sessions_and_kinds(cache, tmp_path):
    # Neither key nor kind may alter the product's local path.
    first = cache.get("../../image", "/a/../b", 6, _payload(filter="F062"))
    assert first.path == tmp_path / "products-v1" / hashlib.sha256(b"abc").hexdigest()
    assert first.size == 3 and not first.reused
    second = Cache().get("../../image", "/a/../b", 6, _unexpected)
    assert second.reused and first.cached_at == second.cached_at
    assert second.metadata == {"filter": "F062"}
    assert Cache().lookup("catalog", "/a/../b") is None
    third = Cache().get("catalog", "/a/../b", 6, _payload(filter="F158"))
    assert third.path == first.path
    assert cache.status()["used_bytes"] == 3
    assert cache.status()["product_count"] == 1
    with pytest.raises(LocalCacheError, match="size limit"):
        cache.get("catalog", "/a/../b", 2, _unexpected)


def test_cache_only_prevents_cold_and_refresh_transfers(cache, monkeypatch):
    cache.get("image", "one", 10, _payload())
    monkeypatch.setenv("SKYLOG_CACHE_ONLY", "1")
    offline = Cache()
    assert offline.status()["cache_only"]
    assert offline.get("image", "one", 10, _unexpected).path.read_bytes() == b"abc"
    with pytest.raises(LocalCacheError, match="SKYLOG_CACHE_ONLY"):
        offline.get("image", "different", 10, _unexpected)
    with pytest.raises(LocalCacheError, match="SKYLOG_CACHE_ONLY"):
        offline.get("image", "one", 10, _unexpected, refresh=True)


def test_refresh_keeps_prior_bytes_and_failed_refresh_preserves_index(cache):
    original = cache.get("image", "one", 10, _payload(epoch=1))

    def interrupted(path):
        path.write_bytes(b"bad")
        raise RuntimeError("disconnected")

    with pytest.raises(RuntimeError, match="disconnected"):
        cache.get("image", "one", 10, interrupted, refresh=True)
    assert not list(cache.root.glob(".pending-*"))
    assert cache.lookup("image", "one").metadata == {"epoch": 1}
    updated = cache.get("image", "one", 10, _payload(b"new", epoch=2), refresh=True)
    assert not updated.reused
    assert cache.lookup("image", "one").metadata == {"epoch": 2}
    assert original.path.read_bytes() == b"abc"
    assert updated.path.read_bytes() == b"new"
    assert cache.status()["used_bytes"] == 6


def test_producer_transport_failure_reaches_server_guard(cache):
    def interrupted(path):
        path.write_bytes(b"a")
        raise requests.Timeout("archive timed out")

    with pytest.raises(requests.Timeout):
        cache.get("catalog", "one", 10, interrupted)
    assert not list(cache.root.glob(".pending-*"))
    assert cache.lookup("catalog", "one") is None


def test_corrupt_products_and_index_require_explicit_repair(cache):
    item = cache.get("image", "one", 8, _payload())
    item.path.write_bytes(b"bad")
    with pytest.raises(LocalCacheError, match="Checksum"):
        cache.get("image", "one", 8, _unexpected)
    cache.get("image", "one", 8, _payload(), refresh=True)
    assert item.path.read_bytes() == b"abc"
    index = next(cache.root.glob("index-*.json"))
    record = json.loads(index.read_bytes())
    record["metadata"]["detector"] = "incorrect"
    index.write_text(json.dumps(record))
    with pytest.raises(LocalCacheError, match="Invalid cache index"):
        cache.lookup("image", "one")
    cache.get("image", "one", 8, _payload(), refresh=True)
    assert cache.lookup("image", "one").metadata == {}


@pytest.mark.parametrize("data", [b"", b"abcd"])
def test_no_publication_for_empty_or_oversized_product(cache, data):
    with pytest.raises(LocalCacheError, match="oversized"):
        cache.get("image", "bad", 3, _payload(data))
    assert not list(cache.root.glob(".pending-*"))
    assert cache.lookup("image", "bad") is None
    assert cache.status()["used_bytes"] == 0


@pytest.mark.parametrize("metadata", [{"v": float("nan")}, {"v": "x" * 65536}])
def test_invalid_metadata_cannot_publish_product(cache, metadata):
    with pytest.raises(LocalCacheError, match="metadata"):
        cache.get("image", "bad", 6, _payload(**metadata))
    assert cache.lookup("image", "bad") is None
    assert cache.status()["used_bytes"] == 0


@pytest.mark.parametrize(
    "var,value",
    [
        ("SKYLOG_CACHE_BYTES", "-1"),
        ("SKYLOG_CACHE_BYTES", "unknown"),
        ("SKYLOG_CACHE_ONLY", "sometimes"),
    ],
)
def test_reject_invalid_policy(monkeypatch, var, value):
    monkeypatch.setenv(var, value)
    with pytest.raises(LocalCacheError, match=var):
        Cache()


def test_full_allowance_reserved_before_fetch_and_disk_floor_rechecked(
    cache, monkeypatch
):
    cache.get("catalog", "one", 3, _payload())
    assert cache.status()["available_bytes"] == 1021
    with pytest.raises(LocalCacheError, match="quota"):
        cache.get("image", "new", 1022, _unexpected)
    disk = SimpleNamespace(free=RESERVE_BYTES + 1)
    monkeypatch.setattr("skylog.local_cache.shutil.disk_usage", lambda _: disk)
    assert cache.status()["available_bytes"] == 0
    with pytest.raises(LocalCacheError, match="5 GB"):
        cache.get("image", "new", 3, _unexpected)
    assert cache.get("catalog", "one", 3, _unexpected).reused

    def disk_filled_elsewhere(path):
        disk.free = RESERVE_BYTES
        return _payload()(path)

    disk.free += 1_000_000
    with pytest.raises(LocalCacheError, match="5 GB"):
        cache.get("image", "new", 3, disk_filled_elsewhere)
    assert cache.lookup("image", "new") is None


def test_clear_preserves_sibling_storage_and_unrelated_files(cache, tmp_path):
    sibling = tmp_path / "sha256"
    sibling.mkdir()
    item = cache.get("image", "one", 3, _payload())
    (sibling / item.sha256).write_bytes(b"keep")
    notes = cache.root / "notes.json"
    notes.write_text("keep")
    assert cache.clear() == {"removed_products": 1, "removed_bytes": 3}
    assert not item.path.exists() and not cache.lookup("image", "one")
    assert (sibling / item.sha256).read_bytes() == b"keep"
    assert notes.read_text() == "keep"


@pytest.mark.skipif(os.name == "nt", reason="Windows symlink privileges vary")
def test_links_rejected_without_changing_target(cache, tmp_path):
    original = cache.get("image", "one", 3, _payload())
    outside = tmp_path / "private"
    outside.write_bytes(b"abc")
    original.path.unlink()
    original.path.symlink_to(outside)
    with pytest.raises(LocalCacheError, match="link"):
        cache.lookup("image", "one")
    with pytest.raises(LocalCacheError, match="link"):
        cache.clear()
    assert outside.read_bytes() == b"abc"


def _parallel_reader(root, barrier, key):
    def fetch(path):
        with (root / "calls").open("a") as calls:
            calls.write(key)
        # Make a partial write visible to expose incorrectly scoped locks.
        path.write_bytes(b"a")
        time.sleep(0.05)
        path.write_bytes(b"abc")
        return {}

    barrier.wait(timeout=20)
    try:
        entry = Cache(root).get("image", key, 3, fetch)
    except LocalCacheError as error:
        if "quota" not in str(error) or key == "same":
            raise
    else:
        assert entry.path.read_bytes() == b"abc"


@pytest.mark.parametrize("keys", [("same",) * 3, ("1", "2", "3")])
def test_concurrent_processes_share_transfers_and_reservations(
    cache, tmp_path, keys, monkeypatch
):
    monkeypatch.setenv("SKYLOG_CACHE_BYTES", "3")
    ctx = multiprocessing.get_context("spawn")
    barrier = ctx.Barrier(3)
    clients = [
        ctx.Process(target=_parallel_reader, args=(tmp_path, barrier, key))
        for key in keys
    ]
    for client in clients:
        client.start()
    for client in clients:
        client.join(timeout=25)
        assert client.exitcode == 0
    assert (tmp_path / "calls").read_text() in keys
    assert cache.status()["used_bytes"] == 3


def _abrupt_exit(path):
    path.write_bytes(b"a")
    os._exit(21)


def test_crashed_writer_releases_lock_and_unpublished_data(cache):
    ctx = multiprocessing.get_context("spawn")
    child = ctx.Process(target=cache.get, args=("image", "one", 3, _abrupt_exit))
    child.start()
    child.join(timeout=25)
    assert child.exitcode == 21
    assert cache.lookup("image", "one") is None
    assert not list(cache.root.glob(".pending-*"))
    assert cache.get("image", "one", 3, _payload()).path.read_bytes() == b"abc"
