import hashlib

import pytest

from skylog import eviction, retrieval


def stage(conn, root, name, data):
    digest = hashlib.sha256(data).hexdigest()
    path = root / "sha256" / digest
    path.parent.mkdir(exist_ok=True)
    path.write_bytes(data)
    conn.execute("INSERT INTO observations(observation_id) VALUES (%s)", (name,))
    job = retrieval.enqueue(conn, agent="test", file_set=name, purpose="fixture")
    conn.execute(
        "UPDATE retrieval_jobs SET status='staged',uri=%s,size_bytes=%s,sha256=%s WHERE id=%s",
        (path.as_uri(), len(data), digest, job["id"]),
    )
    return path


def test_only_verified_unshared_bytes(conn, tmp_path, monkeypatch):
    monkeypatch.setenv("SKYLOG_CACHE_DIR", str(tmp_path))
    valid = stage(conn, tmp_path, "valid", b"abc")
    stage(conn, tmp_path, "shared", b"same")
    stage(conn, tmp_path, "unlisted", b"same")
    stage(conn, tmp_path, "bad", b"abcd").write_bytes(b"xxxx")
    stage(conn, tmp_path, "missing", b"missing").unlink()
    stage(conn, tmp_path, "remote", b"s3")
    conn.execute(
        "UPDATE retrieval_jobs SET uri='s3://private/location' WHERE file_set='remote'"
    )
    link = stage(conn, tmp_path, "linked", b"link")
    (tmp_path / "another").hardlink_to(link)
    conn.execute("INSERT INTO observations(observation_id) VALUES ('pending')")
    retrieval.enqueue(conn, agent="test", file_set="pending", purpose="fixture")
    before = retrieval.list_requests(conn)
    files = {p: p.read_bytes() for p in valid.parent.iterdir()}
    names = [
        "valid",
        "shared",
        "bad",
        "missing",
        "remote",
        "linked",
        "pending",
        "absent",
        "valid",
    ]
    report = eviction.preview_eviction(conn, names)
    assert report["candidate_bytes"] == 3
    assert [row["reason"] for row in report["items"]] == [
        "candidate",
        "shared",
        "unverified",
        "unverified",
        "remote",
        "shared",
        "not_staged",
        "unknown",
    ]
    assert report["items"][0]["sha256"] == valid.name
    assert "private" not in str(report) and str(tmp_path) not in str(report)
    assert retrieval.list_requests(conn) == before
    assert files == {p: p.read_bytes() for p in valid.parent.iterdir()}


def test_verification_budget_and_bad_inputs(conn, tmp_path, monkeypatch):
    monkeypatch.setenv("SKYLOG_CACHE_DIR", str(tmp_path))
    monkeypatch.setattr(eviction, "_MAX_VERIFY_BYTES", 5)
    stage(conn, tmp_path, "first", b"123").write_bytes(b"456")
    stage(conn, tmp_path, "next", b"abc")
    stage(conn, tmp_path, "last", b"ab")
    plan = eviction.preview_eviction(conn, ["first", "next", "last"])
    assert plan["candidate_bytes"] == 2
    assert [item["reason"] for item in plan["items"]] == [
        "unverified",
        "verification_budget_exceeded",
        "candidate",
    ]
    for names in ([], [" "], ["a"] * 21, ["z" * 513]):
        with pytest.raises(ValueError):
            eviction.preview_eviction(conn, names)


def test_symlinked_directory_is_not_a_candidate(conn, tmp_path, monkeypatch):
    monkeypatch.setenv("SKYLOG_CACHE_DIR", str(tmp_path))
    path = stage(conn, tmp_path, "link", b"abc")
    target = path.parent.rename(tmp_path / "other")
    path.parent.symlink_to(target, target_is_directory=True)
    result = eviction.preview_eviction(conn, ["link"])
    assert result["items"][0]["reason"] == "unverified"
    assert result["candidate_bytes"] == 0


@pytest.mark.parametrize("change", ["grow", "replace"])
def test_change_during_verification(conn, tmp_path, monkeypatch, change):
    monkeypatch.setenv("SKYLOG_CACHE_DIR", str(tmp_path))
    path = stage(conn, tmp_path, "changing", b"abcd")
    factory = hashlib.sha256
    seen = []

    class ChangingHash:
        def __init__(self):
            self.digest = factory()

        def update(self, chunk):
            seen.append(chunk)
            self.digest.update(chunk)
            if change == "grow":
                with path.open("ab") as output:
                    output.write(b"extra")
            else:
                other = tmp_path / "replacement"
                other.write_bytes(b"xxxx")
                other.replace(path)

        def hexdigest(self):
            return self.digest.hexdigest()

    monkeypatch.setattr(hashlib, "sha256", ChangingHash)
    result = eviction.preview_eviction(conn, ["changing"])
    assert result["items"][0]["reason"] == "unverified"
    assert seen == [b"abcd"]


def test_invalid_digest_is_redacted(conn, tmp_path, monkeypatch):
    monkeypatch.setenv("SKYLOG_CACHE_DIR", str(tmp_path))
    stage(conn, tmp_path, "invalid", b"abc")
    conn.execute("UPDATE retrieval_jobs SET sha256='private/invalid'")
    result = eviction.preview_eviction(conn, ["invalid"])
    assert result["items"][0]["sha256"] is None
    assert "private/invalid" not in str(result)
