import base64
import hashlib

import pytest
from botocore.exceptions import ClientError

from skylog.storage import store


class FakeS3:
    def __init__(self, head=None, put=None):
        self.head = head
        self.put = put
        self.head_calls = []
        self.put_calls = []

    def head_object(self, **kwargs):
        self.head_calls.append(kwargs)
        if isinstance(self.head, Exception):
            raise self.head
        if self.head is None:
            raise ClientError(
                {
                    "Error": {"Code": "NoSuchKey"},
                    "ResponseMetadata": {"HTTPStatusCode": 404},
                },
                "HeadObject",
            )
        return self.head

    def put_object(self, **kwargs):
        self.put_calls.append(kwargs)
        if isinstance(self.put, Exception):
            raise self.put
        return self.put or {}


def test_store_is_content_addressed_and_deduplicates(tmp_path):
    payload = b"hello streamed world"
    expected = hashlib.sha256(payload).hexdigest()
    first = store(
        (part for part in (b"hello ", b"streamed ", b"world")),
        root=tmp_path,
        expected_size=len(payload),
        max_bytes=100,
    )
    destination = tmp_path / "sha256" / expected
    assert first == {
        "uri": destination.as_uri(),
        "sha256": expected,
        "size": len(payload),
    }
    mtime = destination.stat().st_mtime_ns
    second = store([payload], root=tmp_path, expected_size=len(payload), max_bytes=100)
    assert second == first
    assert destination.stat().st_mtime_ns == mtime
    assert destination.read_bytes() == payload


@pytest.mark.parametrize(
    ("chunks", "expected", "maximum"),
    [([b"abc"], 2, 10), ([b"abc"], 3, 2), ([b"a", b"b"], 3, 10)],
)
def test_store_rejects_wrong_or_oversized_stream(tmp_path, chunks, expected, maximum):
    with pytest.raises(ValueError):
        store(chunks, root=tmp_path, expected_size=expected, max_bytes=maximum)
    assert list(tmp_path.iterdir()) == []


def test_store_rejects_non_bytes(tmp_path):
    with pytest.raises(TypeError):
        store(["not bytes"], root=tmp_path, expected_size=1, max_bytes=10)
    assert list(tmp_path.iterdir()) == []


def test_store_s3_upload_uses_conditional_sha256(tmp_path):
    payload = b"s3 payload"
    digest = hashlib.sha256(payload).hexdigest()
    client = FakeS3(
        put={"ChecksumSHA256": base64.b64encode(bytes.fromhex(digest)).decode()}
    )
    result = store(
        [payload],
        root=tmp_path,
        expected_size=len(payload),
        max_bytes=100,
        bucket="private",
        client=client,
    )
    assert result["uri"].startswith("s3://private/sha256/")
    assert client.put_calls[0]["IfNoneMatch"] == "*"
    assert (
        client.put_calls[0]["ChecksumSHA256"]
        == base64.b64encode(bytes.fromhex(digest)).decode()
    )
    assert "ACL" not in client.put_calls[0]


def test_store_s3_reuses_matching_object(tmp_path):
    payload = b"existing"
    digest = hashlib.sha256(payload).hexdigest()
    client = FakeS3(
        head={
            "ContentLength": len(payload),
            "Metadata": {"sha256": digest},
            "ChecksumSHA256": base64.b64encode(bytes.fromhex(digest)).decode(),
        }
    )
    result = store(
        [payload],
        root=tmp_path,
        expected_size=len(payload),
        max_bytes=100,
        bucket="private",
        client=client,
    )
    assert result["sha256"] == digest
    assert not client.put_calls


def test_store_s3_rejects_corrupt_existing_object(tmp_path):
    payload = b"expected"
    client = FakeS3(
        head={
            "ContentLength": len(payload),
            "Metadata": {"sha256": hashlib.sha256(payload).hexdigest()},
            "ChecksumSHA256": "bad",
        }
    )
    with pytest.raises(ValueError, match="does not match"):
        store(
            [payload],
            root=tmp_path,
            expected_size=len(payload),
            max_bytes=100,
            bucket="private",
            client=client,
        )


def test_store_s3_propagates_head_failure(tmp_path):
    error = ClientError(
        {
            "Error": {"Code": "InternalError"},
            "ResponseMetadata": {"HTTPStatusCode": 500},
        },
        "HeadObject",
    )
    with pytest.raises(ClientError):
        store(
            [b"x"],
            root=tmp_path,
            expected_size=1,
            max_bytes=10,
            bucket="private",
            client=FakeS3(head=error),
        )
