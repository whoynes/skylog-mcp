"""Exercise both ends of stdio against small public-product stand-ins."""

import asyncio
import base64
import io
import json
import sys
from contextlib import asynccontextmanager
from importlib.metadata import version

import duckdb
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from PIL import Image

from skylog.cli import main
from skylog.local_cache import Cache

TOOLS = {
    "resolve_target",
    "search_archive",
    "survey_region",
    "latest_observations",
    "check_updates",
    "cache_status",
    "preview_observation",
    "query_data",
    "match_catalogs",
    "roman_cutout",
    "render_image",
    "analyze_image",
    "compare_epochs",
}

# Replace only network boundaries and the large 4088 x 4088 ASDF input.
BOOT = """
import os
from pathlib import Path
import numpy as np
import requests
from skylog import cutout, discovery, local_products, roman, server

def deny(*args, **kwargs):
    raise AssertionError("unexpected network access")
requests.sessions.Session.request = deny
root = Path(os.environ["SKYLOG_CACHE_DIR"])
def metadata(key):
    return {"fileSetName":key,"optical_element":{"a":"F106","b":"F158"}[key],
            "s_region":"CIRCLE ICRS 30 2 1", "exposure_truncated":True, "program":1054}
def search(params, client=None):
    filters = params["optical_element"]
    rows = [row for row in map(metadata, ("a", "b")) if row["optical_element"] in filters]
    return rows[params["offset"]:][:params["limit"]]
def manifest(key, kind):
    if key == "error":
        raise requests.RequestException("https://example.invalid/secret")
    if key == "failure":
        raise RuntimeError("secret-path")
    name = key + "-" + kind
    return {"file_set":key,"uri":name,"size":(root/name).stat().st_size, "crds_context_used":kind}
def download(source, path, limit):
    path.write_bytes((root/source['uri']).read_bytes())
if os.environ['SKYLOG_CACHE_ONLY']=='0':
    discovery.public_product = manifest
    discovery.observation = metadata
    local_products._download = download
else:
    discovery.observation = discovery.public_product = deny
    local_products._download = deny
roman.search = search
cutout.science_bytes=lambda uri,size,reader:(b'header',uri.encode())
class WCS:
    def world_to_pixel(self, target):
        self.target=target
        return (40.,45.)
    def pixel_to_world(self,x,y):
        return self.target
def decode(path,filename):
    return np.indices((101,101),dtype=float)[0], {
        'filename':filename,'wcs':WCS(),
        'instrument': {'optical_element': metadata(filename[0])['optical_element']}}
cutout.decode_plane=decode
server.main()
"""


@asynccontextmanager
async def client(root, *, cached=False, studies=None):
    params = StdioServerParameters(
        command=sys.executable,
        args=["-c", BOOT],
        env={
            "SKYLOG_STUDIES_DIR": str(studies) if studies else "",
            "SKYLOG_CACHE_DIR": str(root),
            "SKYLOG_CACHE_ONLY": str(int(cached)),
            "HOME": str(root),
        },
    )
    async with stdio_client(params) as streams, ClientSession(*streams) as session:
        hello = await session.initialize()
        assert hello.serverInfo.version == version("skylog-mcp")
        assert "skill://skylog-research/SKILL.md" in hello.instructions
        assert len(hello.instructions) <= 512
        yield session


async def call(session, name, **params):
    result = await session.call_tool(name, params)
    assert not result.isError, result.content[0].text
    if result.structuredContent is not None:
        return result.structuredContent
    text, image = result.content
    assert image.mimeType == "image/png"
    with Image.open(io.BytesIO(base64.b64decode(image.data))) as png:
        png.verify()
    return json.loads(text.text)


def inputs(root):
    Image.new("RGB", (16, 16), "gold").save(root / "a-preview", format="PNG")
    for key, offset in [("a", 0), ("b", 0.00001)]:
        (root / f"{key}-image").write_bytes(key.encode())
        with duckdb.connect() as db:
            db.execute(
                f"""COPY (SELECT i AS label,
                       (30+i*0.01+{offset})::DOUBLE AS ra, 2.0::DOUBLE AS dec,
                       i+40 AS x_centroid, i+45 AS y_centroid, i-1 AS image_flags
                    FROM range(1,4) AS t(i)) TO ? (FORMAT PARQUET)""",
                [str(root / f"{key}-catalog")],
            )


def test_default_tools_and_metadata(tmp_path):
    async def exercise():
        async with client(tmp_path, cached=True) as user:
            tools = (await user.list_tools()).tools
            assert {tool.name for tool in tools} == TOOLS
            assert (await user.call_tool("science_status", {})).isError
            assert all(t.inputSchema["additionalProperties"] is False for t in tools)
            schemas = {tool.name: tool.inputSchema for tool in tools}
            assert "selection" in schemas["query_data"]["properties"]
            assert "radius_arcsec" in schemas["match_catalogs"]["required"]
            assert "investigate" in {
                p.name for p in (await user.list_prompts()).prompts
            }
            guide = await user.read_resource("skill://skylog-research/SKILL.md")
            assert "survey_region" in guide.contents[0].text
            alias = await user.read_resource("skylog://skills/skylog-research")
            assert alias.contents[0].text == guide.contents[0].text
            metadata = await user.read_resource(
                "skill://skylog-research/agents/openai.yaml"
            )
            assert "$skylog-research" in metadata.contents[0].text
            prompt = await user.get_prompt(
                "investigate", {"question": "Check these exposures"}
            )
            assert "Check these exposures" in prompt.messages[0].content.text
            position = await call(user, "resolve_target", ra=30, dec=2)
            assert position["frame"] == "ICRS"
            survey = await call(
                user, "survey_region", ra=30, dec=2, filters=["F106", "F158"]
            )
            assert survey["complete"] and survey["unique_file_sets"] == 2
            assert survey["filters"]["F106"]["center_file_sets"] == ["a"]
            assert survey["filters"]["F158"]["center_file_sets"] == ["b"]
            page = await call(user, "search_archive", program=1054, limit=1)
            assert page["next_offset"] == 1
            followup = await call(
                user,
                "search_archive",
                program=1054,
                limit=1,
                offset=page["next_offset"],
            )
            assert followup["next_offset"] is None
            assert followup["results"][0]["fileSetName"] == "b"
            latest = await call(user, "latest_observations", program=1054)
            assert latest["criteria"]["sort_by"][0] == "visit_start_time"
            for name, params in (
                ("survey_region", {"ra": 30, "dec": 2, "filters": ["GRISM"]}),
                (
                    "search_archive",
                    {
                        "program": 1054,
                        "dataset_category": "skycell",
                        "detector": "WFI01",
                    },
                ),
                ("latest_observations", {"program": 1054, "limit": 21}),
            ):
                assert (await user.call_tool(name, params)).isError
            assert (await call(user, "cache_status"))["product_count"] == 0

    asyncio.run(exercise())


def test_product_tools_and_offline_reuse(tmp_path, monkeypatch, capsys):
    inputs(tmp_path)

    async def exercise():
        async with client(tmp_path) as user:
            preview = await call(user, "preview_observation", file_set="a")
            assert not preview["input"]["reused"]
            assert preview["input"]["observation"]["exposure_truncated"]
            count = await call(
                user,
                "query_data",
                file_set="a",
                limit=1,
                selection={"flag_masks": {"image_flags": 1}},
            )
            assert (count["count"], count["total_count"], len(count["sample"])) == (
                2,
                3,
                1,
            )
            pairs = await call(
                user, "match_catalogs", first="a", second="b", radius_arcsec=0.1
            )
            assert pairs["counts"]["matched_pairs"] == 3
            assert pairs["inputs"]["first"]["sha256"] == count["input"]["sha256"]
            assert pairs["inputs"]["second"]["optical_element"] == "F158"
            stamp = await call(
                user, "roman_cutout", file_set="a", labels=[2, 1], width=35
            )
            assert "catalog_image_mismatch_crds_context_used" in stamp["warnings"]
            assert stamp["catalog"]["check_flags"]
            assert stamp["catalog"]["sources"] == [
                {"label": 2, "image_flags": 1},
                {"label": 1, "image_flags": 0},
            ]
            assert stamp["targets"][0]["x"] == 42
            assert stamp["catalog"]["input"]["sha256"] == count["input"]["sha256"]
            assert (await call(user, "check_updates", file_set="a", kind="catalog"))[
                "changes"
            ] == {}
            epochs = await call(
                user, "compare_epochs", first="a", second="b", ra=30, dec=2, width=35
            )
            assert "different_filters" in epochs["warnings"]
            assert (await call(user, "cache_status"))["product_count"] == 5
        async with client(tmp_path, cached=True, studies=tmp_path / "studies") as other:
            assert len((await other.list_tools()).tools) == len(TOOLS) + 7
            assert (await call(other, "cache_status"))["cache_only"]
            assert (await call(other, "preview_observation", file_set="a"))["input"][
                "reused"
            ]
            assert (await call(other, "query_data", file_set="a"))["input"]["reused"]
            for name in ("analyze_image", "render_image", "roman_cutout"):
                view = await call(other, name, file_set="a", ra=30, dec=2, width=35)
                assert view["reused"] and view["center"] == "icrs_wcs"
                if name == "analyze_image":
                    assert "counts" in view["analysis"]
            for kwargs in ({"file_set": "b"}, {"file_set": "a", "refresh": True}):
                result = await other.call_tool("preview_observation", kwargs)
                assert result.isError and "CACHE_ONLY" in result.content[0].text
            missing = await other.call_tool(
                "roman_cutout", {"file_set": "a", "labels": [9]}
            )
            assert missing.isError and "Missing" in missing.content[0].text
            # A same-sized replacement must fail verification in every catalog tool.
            entry = Cache(tmp_path).lookup("catalog", "a")
            entry.path.write_bytes(b"x" * entry.size)
            for name, args in (
                ("query_data", {"file_set": "a"}),
                ("roman_cutout", {"file_set": "a", "labels": [1]}),
                ("match_catalogs", {"first": "a", "second": "b", "radius_arcsec": 0.1}),
            ):
                failed = await other.call_tool(name, args)
                assert failed.isError and "Checksum" in failed.content[0].text
                assert str(tmp_path) not in failed.content[0].text

    asyncio.run(exercise())
    monkeypatch.setenv("SKYLOG_CACHE_DIR", str(tmp_path))
    main(["clear-cache", "--confirm"])
    assert json.loads(capsys.readouterr().out)["removed_products"] == 5
    assert (tmp_path / "a-preview").exists()


def test_errors_before_transfer_and_sanitized_upstream(tmp_path):
    inputs(tmp_path)

    async def exercise():
        async with client(tmp_path) as user:
            for name, params in [
                ("roman_cutout", {"ra_deg": 10, "dec_deg": 2}),
                ("roman_cutout", {"width": 18}),
                ("roman_cutout", {"x": 1}),
                ("roman_cutout", {"labels": []}),
                ("roman_cutout", {"labels": [1, 1]}),
                ("roman_cutout", {"labels": [1, 2, 3]}),
                ("roman_cutout", {"labels": [2], "ra": 30, "dec": 2}),
                ("query_data", {"limit": True}),
                ("query_data", {"selection": {"sql": "arbitrary"}}),
                ("query_data", {"selection": {"flag_masks": {"image_flags": -1}}}),
                ("preview_observation", {"cached_only": True}),
                ("query_data", {"file_set": "error"}),
                ("preview_observation", {"file_set": "failure"}),
                ("query_data", {"file_set": "../a"}),
            ]:
                result = await user.call_tool(name, {"file_set": "a", **params})
                assert result.isError, (name, params)
                assert "secret" not in result.content[0].text
                assert str(tmp_path) not in result.content[0].text
            assert (await call(user, "cache_status"))["product_count"] == 0

    asyncio.run(exercise())
