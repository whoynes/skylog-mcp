"""Exercise approval, storage, evidence and the two-client experience offline."""

import asyncio
import base64
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from test_local_protocol import call, client

from skylog import cli, science, studies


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


def test_study_root_default_and_absolute_override(tmp_path, monkeypatch):
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.delenv("SKYLOG_STUDIES_DIR", raising=False)
    assert studies.configured_root() == tmp_path / ".local/share/skylog/studies"
    monkeypatch.setenv("SKYLOG_STUDIES_DIR", "relative/path")
    with pytest.raises(studies.StudyError, match="must be absolute"):
        studies.configured_root()
    monkeypatch.setenv("SKYLOG_STUDIES_DIR", str(tmp_path / "custom"))
    assert studies.configured_root() == tmp_path / "custom"


def test_offline_cli(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("SKYLOG_STUDIES_DIR", str(tmp_path / "studies"))

    def run(*args):
        cli.main(["science", *args])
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
    curve = run("demo", "--arc")
    assert curve["synthetic"] and curve["dataset_id"] == "synthetic-arc"
    assert curve["run_id"] != item["run_id"] and "roman_rgb" in curve["artifacts"]
    assert run("demo", "--arc")["reused"]
    assert run("demo")["run_id"] == item["run_id"]


def test_curve_behind_mcp(tmp_path):
    root = tmp_path / "local"
    images = science.arc_demo(tmp_path / "arc")
    plan = studies.register(root, "arc", images, science.ARC_REQUEST)
    run = plan["plan_sha256"]

    async def exercise():
        async with client(tmp_path, cached=True, studies=root) as session:
            await call(session, "science_run", dataset_id="arc", plan_sha256=run)
            status = await call(session, "science_status", run_id=run)
            assert status["ridge_screened"] and status["synthetic"]
            (group,) = status["ridges"]
            assert group["member_count"] == 7 and group["label"] == "R001"
            result = await call(
                session, "science_inspect", run_id=run, candidate_id="R001"
            )
            assert result["ridge"] == group
            assert all(p["y"] < 96 for p in result["members"])
            for key in [group["id"], group["label"]]:
                view = await session.call_tool(
                    "science_artifact",
                    {
                        "run_id": run,
                        "artifact_id": "roman_rgb",
                        "focus_id": key,
                        "markers": "ridges",
                        "zoom": 8,
                    },
                )
                assert not view.isError
                meta = json.loads(view.content[0].text)
                assert meta["synthetic"] and meta["preview"]["shape"] == [512, 512]
                left, top, right, bottom = meta["preview"]["crop_xyxy"]
                for peak in result["members"]:
                    x, y = peak["png_xy"]
                    assert left <= x < right and top <= y < bottom
            args = {
                "run_id": run,
                "references": [{"label": "A", "ra_deg": 150.0, "dec_deg": 2.0}],
                "radius_arcsec": 5,
            }
            check = await call(session, "science_compare_positions", **args)
            assert check["multiple_matches"] == 1
            assert (
                check["rows"][0]["within_radius"]
                > len(check["rows"][0]["matches"])
                == 5
            )
            path = root / "runs" / run / "aligned.fits"
            path.write_bytes(path.read_bytes() + b" ")
            assert (await session.call_tool("science_compare_positions", args)).isError

    asyncio.run(exercise())


def test_science_over_stdio(field, tmp_path):
    root, run = field

    async def exercise():
        async with client(tmp_path, cached=True, studies=root) as session:
            tools = {tool.name for tool in (await session.list_tools()).tools}
            assert {
                "science_plan",
                "science_run",
                "science_status",
                "science_inspect",
                "science_candidates",
                "science_artifact",
                "science_compare_positions",
            } <= tools
            assert (await call(session, "science_status"))["datasets"] == ["field"]
            info = await call(session, "science_plan", dataset_id="field")
            assert str(tmp_path) not in json.dumps(info)
            assert info["plan_sha256"] == run
            params = {"dataset_id": "field", "plan_sha256": run}
            result = await call(session, "science_run", **params)
            assert result["synthetic"] and result["run_id"] == run
            for guide in ["imaging", "investigations"]:
                page = await session.read_resource(
                    "skill://skylog-research/references/" + guide + ".md"
                )
                assert "science_status" in page.contents[0].text
        async with client(tmp_path, cached=True, studies=root) as session:
            assert run in (await call(session, "science_status"))["runs"]
            status = await call(session, "science_status", run_id=run)
            assert (
                status["synthetic"]
                and status["record_sha256"] == result["record_sha256"]
            )
            assert (await call(session, "science_run", **params))["reused"]
            rows = await call(session, "science_candidates", run_id=run, limit=2)
            assert rows["total"] == 3 and len(rows["candidates"]) == 2
            peak = rows["candidates"][0]
            assert rows["next_offset"] == 2
            assert peak["png_xy"] == [peak["x"], 60 - peak["y"]]
            obj = await call(
                session, "science_inspect", run_id=run, candidate_id=peak["id"]
            )
            assert obj["candidate"]["shape"] == peak["shape"]
            img = await session.call_tool(
                "science_artifact", {"run_id": run, "artifact_id": "observed"}
            )
            assert not img.isError and img.content[-1].type == "image"
            view = await session.call_tool(
                "science_artifact",
                {
                    "run_id": run,
                    "artifact_id": "observed",
                    "markers": "peaks",
                    "zoom": 3,
                    "focus_id": peak["id"],
                },
            )
            assert not view.isError
            meta = json.loads(view.content[0].text)
            data = base64.b64decode(view.content[1].data)
            preview = meta["preview"]
            assert preview["focus_label"] == peak["label"]
            assert preview["sha256"] == hashlib.sha256(data).hexdigest()
            assert preview["bytes"] == len(data)
            assert preview["width_arcsec"] < 6.6
            assert meta["sha256"] == json.loads(img.content[0].text)["sha256"]
            refs = [
                {"label": label, "ra_deg": peak["ra_deg"], "dec_deg": peak["dec_deg"]}
                for label in ("1.1", "1.2")
            ] + [{"label": "far", "ra_deg": 1, "dec_deg": 3}]
            compare = {"run_id": run, "references": refs, "radius_arcsec": 0.1}
            matches = await call(session, "science_compare_positions", **compare)
            assert matches["matched"] == matches["common_coverage"] == 2
            assert matches["distinct_nearest_peaks"] == 1
            assert matches["rows"][2]["coverage"] == "outside"
            assert matches["synthetic"]
            for tool, args in [
                ("science_compare_positions", dict(compare, references=refs * 12)),
                ("science_compare_positions", dict(compare, references=refs[:1] * 2)),
                ("science_compare_positions", dict(compare, radius_arcsec=0)),
                (
                    "science_artifact",
                    {"run_id": run, "artifact_id": "aligned", "zoom": 2},
                ),
                (
                    "science_artifact",
                    {"run_id": run, "artifact_id": "observed", "zoom": 9},
                ),
                (
                    "science_artifact",
                    {
                        "run_id": run,
                        "artifact_id": "observed",
                        "focus_id": "other.P001",
                    },
                ),
                (
                    "science_artifact",
                    {
                        "run_id": run,
                        "artifact_id": "observed",
                        "markers": "ridges",
                        "focus_id": peak["id"],
                    },
                ),
                ("science_run", dict(params, plan_sha256="no")),
                ("science_candidates", {"run_id": run, "limit": True}),
                ("science_artifact", {"run_id": run, "artifact_id": "../foo"}),
                ("science_plan", {"dataset_id": "../private"}),
                ("science_plan", {"dataset_id": "field", "path": "other.fits"}),
            ]:
                failure = await session.call_tool(tool, args)
                assert failure.isError and str(tmp_path) not in str(failure.content)

    asyncio.run(exercise())
