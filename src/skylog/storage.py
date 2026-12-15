"""Bounded, content-addressed storage for streamed upstream bytes."""

from __future__ import annotations

import base64
import hashlib
import os
import tempfile
from collections.abc import Iterable
from pathlib import Path

import boto3
from botocore.exceptions import ClientError


def _checked_stream(
    chunks: Iterable[bytes], *, expected_size: int, max_bytes: int, path: Path
) -> tuple[str, int]:
    digest = hashlib.sha256()
    size = 0
    with path.open("wb") as output:
        for chunk in chunks:
            if not isinstance(chunk, bytes):
                raise TypeError("chunks must contain bytes")
            size += len(chunk)
            if size > max_bytes or size > expected_size:
                raise ValueError("stream exceeds its permitted size")
            output.write(chunk)
            digest.update(chunk)
    if size != expected_size:
        raise ValueError(f"expected {expected_size} bytes, received {size}")
    return digest.hexdigest(), size


def _valid_file(path: Path, digest: str, size: int) -> bool:
    if not path.is_file() or path.stat().st_size != size:
        return False
    hasher = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest() == digest


def store(
    chunks: Iterable[bytes],
    *,
    root: Path,
    expected_size: int,
    max_bytes: int,
    bucket: str | None = None,
    client=None,
) -> dict[str, str | int]:
    """Store a bounded byte stream locally, or in an explicitly selected S3 bucket."""
    if expected_size < 0 or max_bytes < 0 or expected_size > max_bytes:
        raise ValueError("expected_size must be between zero and max_bytes")
    root = Path(root).resolve()
    root.mkdir(parents=True, exist_ok=True)
    fd, temporary_name = tempfile.mkstemp(prefix=".skylog-", dir=root)
    os.close(fd)
    temporary = Path(temporary_name)
    try:
        digest, size = _checked_stream(
            chunks,
            expected_size=expected_size,
            max_bytes=max_bytes,
            path=temporary,
        )
        key = f"sha256/{digest}"
        if bucket is None:
            destination = root / key
            destination.parent.mkdir(parents=True, exist_ok=True)
            if not _valid_file(destination, digest, size):
                os.replace(temporary, destination)
            return {"uri": destination.as_uri(), "sha256": digest, "size": size}

        s3 = client if client is not None else boto3.client("s3")
        expected_checksum = base64.b64encode(bytes.fromhex(digest)).decode()
        # A matching object is already the desired content-addressed result.
        try:
            existing = s3.head_object(Bucket=bucket, Key=key)
        except ClientError as error:
            if error.response.get("ResponseMetadata", {}).get("HTTPStatusCode") != 404:
                raise
            existing = None
        if existing is not None:
            existing_checksum = existing.get("Metadata", {}).get("sha256")
            if existing_checksum is None:
                existing_checksum = existing.get("ChecksumSHA256")
            if existing.get("ContentLength") == size and existing_checksum in (
                digest,
                expected_checksum,
            ):
                return {"uri": f"s3://{bucket}/{key}", "sha256": digest, "size": size}
            raise ValueError("content-addressed S3 object does not match its digest")
        with temporary.open("rb") as source:
            try:
                response = s3.put_object(
                    Bucket=bucket,
                    Key=key,
                    Body=source,
                    IfNoneMatch="*",
                    ChecksumAlgorithm="SHA256",
                    ChecksumSHA256=expected_checksum,
                    Metadata={"sha256": digest},
                )
            except ClientError as error:
                # Another writer may have won the conditional create. Verify it
                # before treating that race as a successful deduplicated write.
                if (
                    error.response.get("ResponseMetadata", {}).get("HTTPStatusCode")
                    != 412
                ):
                    raise
                winner = s3.head_object(Bucket=bucket, Key=key)
                winner_checksum = winner.get("Metadata", {}).get(
                    "sha256"
                ) or winner.get("ChecksumSHA256")
                if winner.get("ContentLength") != size or winner_checksum not in (
                    digest,
                    expected_checksum,
                ):
                    raise ValueError(
                        "conditional S3 upload found corrupt content"
                    ) from error
                return {"uri": f"s3://{bucket}/{key}", "sha256": digest, "size": size}
        returned_checksum = response.get("ChecksumSHA256")
        if returned_checksum is not None and returned_checksum != expected_checksum:
            raise ValueError("S3 returned an invalid SHA-256 checksum")
        return {"uri": f"s3://{bucket}/{key}", "sha256": digest, "size": size}
    finally:
        temporary.unlink(missing_ok=True)
