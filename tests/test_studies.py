"""Exercise approval, storage, evidence and the two-client experience offline."""

import asyncio
import json
from types import SimpleNamespace

import pytest
from test_protocol import call, client

from skylog import science, studies, study_cli


@pytest.fixture
def field(tmp_path):
    root = tmp_path / "studies"
    images = science.demo(tmp_path / "inputs")
    info = studies.register(
        root, "field", images, science.DEMO_REQUEST, objective="Inspect shapes"
    )
    return root, info["plan_sha256"]


def test_reuse_parent_and_discovery(field, tmp_path):
    root, run = field
    assert not studies.inventory(root)["runs"]
    first = studies.execute(root, "field", run)
    assert first["candidate_count"] == 3 and not first["reused"]
    assert studies.status(root, run)["counts"]["elongated_returned"] == 1
    assert studies.execute(root, "field", run)["reused"]
    assert studies.inventory(root)["runs"] == [run]
    images = science.demo(tmp_path / "other")
    info = studies.register(
        root, "child", images, science.DEMO_REQUEST, parent_run_id=run
    )
    other = info["plan_sha256"]
    assert studies.execute(root, "child", other)["parent_run_id"] == run
    peak = studies.candidates(root, run, 0, 1)["candidates"][0]
    with pytest.raises(studies.StudyError, match="unknown_candidate"):
        studies.inspect(root, other, peak["id"])
    with pytest.raises(studies.StudyError, match="already_registered"):
        studies.register(root, "field", images, science.DEMO_REQUEST)
    assert not (root / ".writing").exists()


def test_missing_space_and_failed_run_leave_no_result(field, monkeypatch):
    root, run = field
    with monkeypatch.context() as patch:
        patch.setattr(
            studies.shutil, "disk_usage", lambda _: SimpleNamespace(free=5_000_000_000)
        )
        with pytest.raises(studies.StudyError, match="disk_space"):
            studies.execute(root, "field", run)

    def interrupted(*args, **kwargs):
        (kwargs["output"] / "private").write_text("unfinished")
        raise OSError("interrupted")

    monkeypatch.setattr(science, "analyze", interrupted)
    with pytest.raises(OSError):
        studies.execute(root, "field", run)
    assert not list(root.glob(".partial-*"))
    assert not (root / ".writing").exists()
    assert studies.inventory(root)["runs"] == []


def test_bad_inputs_and_plan_changes(field):
    root, run = field
    for name in ("../field", "/tmp", "x:y", "", "FIELD", "a" * 49):
        with pytest.raises(studies.StudyError):
            studies.prepare(root, name)
    with pytest.raises(studies.StudyError, match="stale_plan"):
        studies.execute(root, "field", "0" * 64)
    path = root / "datasets" / "field" / "F062.fits"
    # Change one byte in the last data block without corrupting FITS framing.
    contents = bytearray(path.read_bytes())
    contents[-2880] ^= 1
    path.write_bytes(contents)
    with pytest.raises(studies.StudyError, match="input_checksum_mismatch"):
        studies.execute(root, "field", run)
    with pytest.raises(studies.StudyError, match="invalid_run_id"):
        studies.status(root, "../field")
    (root / "datasets" / "link").symlink_to(
        root / "datasets" / "field", target_is_directory=True
    )
    with pytest.raises(studies.StudyError):
        studies.prepare(root, "link")


@pytest.mark.parametrize(
    "name", ["record.json", "plan.json", "index.json", "observed.png"]
)
def test_corruption(field, name):
    root, run = field
    studies.execute(root, "field", run)
    path = root / "runs" / run / name
    if name == "index.json":
        data = json.loads(path.read_bytes())
        data["synthetic"] = False
        path.write_text(json.dumps(data))
    else:
        path.write_bytes(path.read_bytes() + b" ")
    with pytest.raises(studies.StudyError):
        studies.execute(root, "field", run)
    with pytest.raises(studies.StudyError):
        studies.artifact(root, run, "observed")


def test_offline_cli(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("SKYLOG_STUDIES_DIR", str(tmp_path / "studies"))
    monkeypatch.delenv("SKYLOG_DATABASE_URL", raising=False)

    def run(*args):
        study_cli.main(args)
        return json.loads(capsys.readouterr().out)

    item = run("demo")
    assert item["synthetic"] and run("demo")["reused"]
    assert run("list")["runs"] == [item["run_id"]]
    assert run("show", item["run_id"])["status"] == "ok"
    local = science.demo(tmp_path / "my-data")
    p = run(
        "register",
        "mine",
        "--image",
        f"F062={local['F062']}",
        "--ra",
        "150",
        "--dec",
        "2",
        "--width",
        "6.6",
    )
    assert p == run("plan", "mine") | {"free_bytes": p["free_bytes"]}
    assert run("run", "mine")["run_id"] == p["plan_sha256"]


def test_science_over_stdio(conn, field, tmp_path):
    root, run = field
    schema = conn.execute("SHOW search_path").fetchone()[0]

    async def exercise():
        async with client("begin", schema, tmp_path, studies=root) as session:
            tools = {tool.name for tool in (await session.list_tools()).tools}
            assert {
                "science_plan",
                "science_run",
                "science_status",
                "science_inspect",
                "science_candidates",
                "science_artifact",
            } <= tools
            assert (await call(session, "science_status"))["datasets"] == ["field"]
            info = await call(session, "science_plan", dataset_id="field")
            assert str(tmp_path) not in json.dumps(info)
            assert info["plan_sha256"] == run
            params = {"dataset_id": "field", "plan_sha256": run}
            result = await call(session, "science_run", **params)
            assert result["synthetic"] and result["run_id"] == run
            await call(session, "write_ledger", run_id=run, note="Demo check")
            for guide in ["imaging", "investigations"]:
                page = await session.read_resource(
                    "skill://skylog-research/references/" + guide + ".md"
                )
                assert "science_status" in page.contents[0].text
        async with client("resume", schema, tmp_path, studies=root) as session:
            notes = (await call(session, "read_ledger", keyword="Demo check"))["notes"]
            assert (
                "synthetic" in notes[0]["note"]
                and result["record_sha256"] in notes[0]["note"]
            )
            assert run in notes[0]["note"]
            assert (await call(session, "science_run", **params))["reused"]
            rows = await call(session, "science_candidates", run_id=run, limit=2)
            assert rows["total"] == 3 and len(rows["candidates"]) == 2
            peak = rows["candidates"][0]
            obj = await call(
                session, "science_inspect", run_id=run, candidate_id=peak["id"]
            )
            assert obj["candidate"]["shape"] == peak["shape"]
            img = await session.call_tool(
                "science_artifact", {"run_id": run, "artifact_id": "observed"}
            )
            assert not img.isError and img.content[-1].type == "image"
            for tool, args in [
                ("science_run", dict(params, plan_sha256="no")),
                ("science_candidates", {"run_id": run, "limit": True}),
                ("science_artifact", {"run_id": run, "artifact_id": "../foo"}),
                ("science_plan", {"dataset_id": "../private"}),
                ("write_ledger", {"run_id": "x", "note": "do not store"}),
            ]:
                failure = await session.call_tool(tool, args)
                assert failure.isError and str(tmp_path) not in str(failure.content)

    asyncio.run(exercise())
    assert conn.execute("SELECT count(*) FROM research_notes").fetchone() == (1,)
    assert conn.execute("SELECT count(*) FROM retrieval_requests").fetchone() == (0,)
