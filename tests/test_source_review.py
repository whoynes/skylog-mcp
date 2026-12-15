import hashlib

import requests

from skylog import source_review as review


def test_reread_and_drift(monkeypatch):
    reads = []

    class Response:
        status_code = 200

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def iter_content(self, size):
            yield b"official" if len(reads) == 1 else b"changed"

    def read(url, **kwargs):
        assert url.startswith("https://raw.githubusercontent.com/RomanSpaceTelescope/")
        assert kwargs["allow_redirects"] is False
        reads.append(url)
        return Response()

    monkeypatch.setattr(requests, "get", read)
    monkeypatch.setattr(
        review,
        "TELEMETRY",
        [
            (
                "roman-wfi-tools",
                "pin",
                "example",
                hashlib.sha256(b"official").hexdigest(),
            )
        ],
    )
    for expected in ("matched", "changed"):
        result = review.reviewed({"samples": 50})
        assert result["source_review"]["files"][0]["status"] == expected
        assert result["samples"] == 50
    assert len(reads) == 2


def test_offline_filter_keeps_pinned_result(monkeypatch):
    def offline(*args, **kwargs):
        raise requests.Timeout()

    monkeypatch.setattr(requests, "get", offline)
    result = review.reviewed(
        {"reference_file": "test.ecsv", "reference_sha256": "test"}
    )
    files = result["source_review"]["files"]
    assert len(files) == 6
    assert all(item["status"] == "unavailable" for item in files)
    assert result["reference_file"] == "test.ecsv"
