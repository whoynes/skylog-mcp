"""Local immutable products shared by trusted Skylog processes on one machine.

The lock is scoped to one private cache directory. Holding it from the space
check through publication reserves the full transfer allowance for one
writer. A crash releases the OS lock. The next holder removes partial files.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from requests import RequestException

RESERVE_BYTES = 5_000_000_000
DEFAULT_QUOTA = 512 * 1024 * 1024
_MAX_RECORD = 64 * 1024
_HEADROOM = _MAX_RECORD + 64 * 1024
_DIGEST = re.compile(r"[0-9a-f]{64}")
_INDEX = re.compile(r"index-[0-9a-f]{64}\.json")


class LocalCacheError(ValueError):
    """Public errors must not expose paths, remote URLs or private metadata."""


@dataclass(frozen=True)
class Entry:
    path: Path
    sha256: str
    size: int
    metadata: dict
    cached_at: str
    reused: bool


def _file(path: Path) -> os.stat_result | None:
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise LocalCacheError("The cache contains a link or special file.")
    return info


def _digest(path: Path, size: int) -> str:
    before = _file(path)
    if not before or before.st_size != size:
        raise LocalCacheError("Missing or incomplete product. Refresh the cache.")
    with path.open("rb") as handle:
        digest = hashlib.file_digest(handle, "sha256").hexdigest()
    after = _file(path)
    if (
        not after
        or not os.path.samestat(before, after)
        or (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns)
    ):
        raise LocalCacheError("Product changed during verification.")
    return digest


def _encode(value: dict) -> bytes:
    try:
        return json.dumps(value, sort_keys=True, allow_nan=False).encode()
    except (ValueError, TypeError, RecursionError):
        raise LocalCacheError("Invalid cache metadata.") from None


def _lock(fd: int) -> None:
    """The OS releases the advisory lock when the descriptor is closed."""
    if os.name == "nt":
        import msvcrt
        import time

        deadline = time.monotonic() + 180
        while True:
            try:
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
                return
            except PermissionError:
                if time.monotonic() >= deadline:
                    raise LocalCacheError("Cache is busy. Try again shortly.") from None
                time.sleep(0.1)
    else:
        import fcntl

        fcntl.flock(fd, fcntl.LOCK_EX)


class Cache:
    def __init__(self, root: Path | None = None):
        if root is None:
            root = Path(os.getenv("SKYLOG_CACHE_DIR", "~/.cache/skylog"))
        self.root = root.expanduser().absolute() / "products-v1"
        try:
            self.quota = int(os.getenv("SKYLOG_CACHE_BYTES", str(DEFAULT_QUOTA)))
        except ValueError:
            raise LocalCacheError("Invalid SKYLOG_CACHE_BYTES.") from None
        if self.quota < 0:
            raise LocalCacheError("Invalid SKYLOG_CACHE_BYTES.")
        policy = os.getenv("SKYLOG_CACHE_ONLY", "0")
        if policy not in {"0", "1"}:
            raise LocalCacheError("SKYLOG_CACHE_ONLY must be 0 or 1.")
        self.cache_only = policy == "1"
        self._data_tmp = self.root / ".pending-product"
        self._index_tmp = self.root / ".pending-index"

    @contextmanager
    def _locked(self):
        try:
            if self.root.is_symlink() or self.root.parent.is_symlink():
                raise LocalCacheError("Use a private cache directory without links.")
            if not self.root.exists():
                ancestor = next(p for p in self.root.parents if p.exists())
                if shutil.disk_usage(ancestor).free < RESERVE_BYTES + _HEADROOM:
                    raise LocalCacheError("Insufficient space for the 5 GB reserve.")
                self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
            lock = self.root / ".lock"
            _file(lock)
            flags = os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0)
            with os.fdopen(os.open(lock, flags, 0o600), "r+b") as handle:
                _lock(handle.fileno())
                self._discard_pending()
                try:
                    yield
                finally:
                    self._discard_pending()
        except RequestException:
            # Requests derives from OSError. Let the MCP boundary report a
            # sanitized archive failure instead of blaming cache permissions.
            raise
        except OSError:
            raise LocalCacheError("Cannot access the local product cache.") from None

    def _discard_pending(self):
        self._data_tmp.unlink(missing_ok=True)
        self._index_tmp.unlink(missing_ok=True)

    def _index(self, kind: str, key: str) -> Path:
        if not all(isinstance(s, str) and 0 < len(s) <= 1024 for s in (kind, key)):
            raise LocalCacheError("Invalid product identity.")
        identity = hashlib.sha256(_encode({"kind": kind, "key": key})).hexdigest()
        return self.root / f"index-{identity}.json"

    def _read(
        self, index: Path, kind: str, key: str, limit: int | None
    ) -> Entry | None:
        info = _file(index)
        if info is None:
            return None
        try:
            if info.st_size > _MAX_RECORD:
                raise ValueError
            record = json.loads(index.read_bytes())
            checksum = record.pop("record_sha256")
            if (
                hashlib.sha256(_encode(record)).hexdigest() != checksum
                or record["kind"] != kind
                or record["key"] != key
                or not isinstance(record["metadata"], dict)
                or not isinstance(record["cached_at"], str)
                or not _DIGEST.fullmatch(record["sha256"])
                or type(record["size"]) is not int
                or record["size"] <= 0
            ):
                raise ValueError
            size, digest = record["size"], record["sha256"]
        except (ValueError, TypeError, AttributeError, KeyError, RecursionError):
            raise LocalCacheError("Invalid cache index. Refresh the product.") from None
        if limit is not None and size > limit:
            raise LocalCacheError("Cached product exceeds the requested size limit.")
        path = self.root / digest
        if _digest(path, size) != digest:
            raise LocalCacheError("Checksum mismatch. Refresh the product.")
        return Entry(path, digest, size, record["metadata"], record["cached_at"], True)

    def lookup(self, kind: str, key: str) -> Entry | None:
        with self._locked():
            return self._read(self._index(kind, key), kind, key, None)

    def _status(self) -> dict:
        sizes = []
        for path in self.root.iterdir():
            if _DIGEST.fullmatch(path.name) and (info := _file(path)):
                sizes.append(info.st_size)
        used = sum(sizes)
        free = shutil.disk_usage(self.root).free
        return {
            "quota_bytes": self.quota,
            "used_bytes": used,
            "reserve_bytes": RESERVE_BYTES,
            "free_bytes": free,
            "available_bytes": max(
                0, min(self.quota - used, free - RESERVE_BYTES - _HEADROOM)
            ),
            "product_count": len(sizes),
            "cache_only": self.cache_only,
        }

    def status(self) -> dict:
        with self._locked():
            return self._status()

    def get(
        self,
        kind: str,
        key: str,
        limit: int,
        producer: Callable[[Path], dict],
        *,
        refresh: bool = False,
    ) -> Entry:
        """Reuse a verified product or publish one complete transfer.

        A trusted producer must enforce limit *while* writing a new file and
        return JSON metadata. A refresh retains old blobs for existing readers.
        """
        if type(limit) is not int or limit <= 0:
            raise LocalCacheError("Invalid transfer limit.")
        index = self._index(kind, key)
        if refresh and self.cache_only:
            raise LocalCacheError("Refresh disabled by SKYLOG_CACHE_ONLY.")
        try:
            previous = _file(index) if refresh else None
        except OSError:
            raise LocalCacheError("Cannot inspect the product index.") from None
        with self._locked():
            # Another process may have replaced the index while we waited.
            if not refresh or _file(index) != previous:
                hit = self._read(index, kind, key, limit)
                if hit is not None:
                    return hit
            if self.cache_only:
                raise LocalCacheError("Product unavailable with SKYLOG_CACHE_ONLY.")
            if self._status()["available_bytes"] < limit:
                raise LocalCacheError(
                    "Transfer would exceed the quota or 5 GB reserve."
                )
            metadata = producer(self._data_tmp)
            info = _file(self._data_tmp)
            if not info or not 0 < info.st_size <= limit:
                raise LocalCacheError("Missing, empty or oversized product.")
            if not isinstance(metadata, dict):
                raise LocalCacheError("Expected a product metadata object.")
            if shutil.disk_usage(self.root).free < RESERVE_BYTES + _HEADROOM:
                raise LocalCacheError("Insufficient space for the 5 GB reserve.")
            digest = _digest(self._data_tmp, info.st_size)
            path = self.root / digest
            cached_at = datetime.now(UTC).isoformat()
            record = {
                "kind": kind,
                "key": key,
                "sha256": digest,
                "size": info.st_size,
                "metadata": metadata,
                "cached_at": cached_at,
            }
            record["record_sha256"] = hashlib.sha256(_encode(record)).hexdigest()
            raw = _encode(record)
            if len(raw) > _MAX_RECORD:
                raise LocalCacheError("Product metadata exceeds 64 KiB.")
            self._index_tmp.write_bytes(raw)
            # A reader can only discover the new file after publication of its index.
            current = _file(path)
            if (
                not current
                or current.st_size != info.st_size
                or _digest(path, info.st_size) != digest
            ):
                os.replace(self._data_tmp, path)
            os.replace(self._index_tmp, index)
            return Entry(path, digest, info.st_size, metadata, cached_at, False)

    def clear(self) -> dict:
        """Explicit operator action only. Stop readers before clearing this cache."""
        with self._locked():
            summary = self._status()
            for pattern in (_INDEX, _DIGEST):
                for path in self.root.iterdir():
                    if pattern.fullmatch(path.name) and _file(path):
                        path.unlink()
            return {
                "removed_products": summary["product_count"],
                "removed_bytes": summary["used_bytes"],
            }
