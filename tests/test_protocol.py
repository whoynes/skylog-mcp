"""Two independent stdio clients share one test database and one product."""

import asyncio
import os
import sys
from contextlib import asynccontextmanager

import duckdb
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from skylog import worker

BOOT = """
from skylog import roman, server
roman.search=lambda params: [{"fileSetName":"example","program":1054,
    "exposure_time":66.41,"detector":"WFI01","optical_element":"F146"}]
server.main()
"""


@asynccontextmanager
async def client(agent, schema, root, *, studies=None):
    options = StdioServerParameters(
        command=sys.executable,
        args=["-c", BOOT],
        env={
            "SKYLOG_DATABASE_URL": os.environ["SKYLOG_TEST_DATABASE_URL"],
            "PGOPTIONS": f"-c search_path={schema}",
            "SKYLOG_AGENT": agent,
            "SKYLOG_CACHE_DIR": str(root),
            "SKYLOG_STUDIES_DIR": str(studies) if studies else "",
        },
    )
    async with stdio_client(options) as streams, ClientSession(*streams) as session:
        initialized = await session.initialize()
        assert "skill://skylog-research/SKILL.md" in initialized.instructions
        assert len(initialized.instructions) <= 512
        yield session


async def call(session, tool, **kwargs):
    result = await session.call_tool(tool, kwargs)
    assert not result.isError, result.content
    return result.structuredContent


def test_club(conn, tmp_path, monkeypatch):
    schema = conn.execute("SHOW search_path").fetchone()[0]
    path = tmp_path / "data.parquet"
    with duckdb.connect() as db:
        db.execute(
            "COPY (SELECT 1 AS label, 12.0 AS ra, -4.0 AS dec) TO ? (FORMAT PARQUET)",
            [str(path)],
        )
    monkeypatch.setenv("SKYLOG_CACHE_DIR", str(tmp_path))
    monkeypatch.delenv("SKYLOG_S3_BUCKET", raising=False)
    monkeypatch.setattr(
        worker, "resolve", lambda name: ("fixture", path.stat().st_size)
    )
    monkeypatch.setattr(worker, "stream", lambda uri: [path.read_bytes()])

    async def exercise():
        async with client("scout", schema, tmp_path) as scout:
            assert {t.name for t in (await scout.list_tools()).tools} == {
                "search_archive",
                "survey_region",
                "request_data",
                "query_data",
                "write_ledger",
                "read_ledger",
                "list_requests",
                "preview_cache_eviction",
                "cache_status",
                "compare_catalogs",
                "match_catalogs",
                "measure_motion",
                "roman_filter",
                "roman_cutout",
            }
            guide = await scout.read_resource("skylog://skills/skylog-research")
            assert "measure_motion" in guide.contents[0].text
            current = await scout.read_resource("skill://skylog-research/SKILL.md")
            assert current.contents[0].text == guide.contents[0].text
            metadata = await scout.read_resource(
                "skill://skylog-research/agents/openai.yaml"
            )
            assert "$skylog-research" in metadata.contents[0].text
            prompt = await scout.get_prompt(
                "investigate", {"question": "Check these exposures"}
            )
            assert "Check these exposures" in prompt.messages[0].content.text
            found = await call(scout, "search_archive", program=1054)
            await call(
                scout,
                "write_ledger",
                note="Verify this field",
                search_id=found["search_id"],
            )
            await call(scout, "request_data", file_set="example", purpose="sample")
            assert (
                await scout.call_tool(
                    "request_data", {"file_set": "unknown", "purpose": "bad"}
                )
            ).isError
        async with client("reviewer", schema, tmp_path) as reviewer:
            log = await call(reviewer, "read_ledger")
            assert log["notes"][0]["agent"] == "scout"
            await call(reviewer, "write_ledger", note="Another entry")
            filtered = await call(reviewer, "read_ledger", keyword="VERIFY", limit=1)
            assert filtered["notes"] == log["notes"]
            assert (await call(reviewer, "read_ledger", keyword="%"))["notes"] == []
            await call(reviewer, "request_data", file_set="example", purpose="confirm")
            assert (await call(reviewer, "query_data"))["rows"][0][
                "exposure_count"
            ] == 1
            worker.run_once(conn)
            status = await call(reviewer, "cache_status")
            assert status["staged_bytes"] == path.stat().st_size
            assert status["largest"][0]["file_set"] == "example"
            assert (
                status["remaining_bytes"]
                == status["quota_bytes"] - status["staged_bytes"]
            )
            assert worker.run_once(conn) == {"status": "idle"}
            preview = await call(
                reviewer, "preview_cache_eviction", file_sets=["example"]
            )
            assert preview["dry_run"] and preview["candidate_bytes"] == 0
            assert preview["items"][0]["reason"] == "shared"
            assert "uri" not in preview["items"][0]
            assert (
                await reviewer.call_tool("preview_cache_eviction", {"file_sets": []})
            ).isError
            requests = (await call(reviewer, "list_requests"))["requests"]
            assert {r["agent"] for r in requests} == {"scout", "reviewer"}
            assert len({r["id"] for r in requests}) == 1
            assert all(r["status"] == "staged" for r in requests)
            assert await call(
                reviewer, "query_data", report="catalog", file_set="example"
            )

    asyncio.run(exercise())
    assert (
        conn.execute("SELECT count(*) FROM tool_log WHERE NOT succeeded").fetchone()[0]
        == 2
    )


def test_skycell_search_and_request(conn, tmp_path, monkeypatch):
    schema = conn.execute("SHOW search_path").fetchone()[0]
    monkeypatch.setattr(
        sys.modules[__name__],
        "BOOT",
        """
from skylog import roman, server
def search(params):
    assert params["dataset_category"] == "skycell" and params["offset"] == 20
    return [{"fileSetName":"tile","detector":None,"dataset_category":"skycell"}]
roman.search = search
server.main()
""",
    )

    async def exercise():
        async with client("mapper", schema, tmp_path) as session:
            args = {
                "program": 1061,
                "dataset_category": "skycell",
                "optical_element": "F158",
                "limit": 20,
                "offset": 20,
            }
            result = await call(session, "search_archive", **args)
            key = result["results"][0]["fileSetName"]
            page = (await call(session, "read_ledger"))["searches"][0]
            assert page["id"] == result["search_id"]
            assert page["criteria"] == {
                "mission": "roman_wfi",
                "sort_by": "fileSetName",
                **args,
            }
            request = await call(session, "request_data", file_set=key, purpose="test")
            assert request["file_set"] == "tile"
            assert (await call(session, "query_data"))["rows"] == []
            invalid = await session.call_tool(
                "search_archive", dict(args, detector="WFI01")
            )
            assert invalid.isError
            assert len((await call(session, "read_ledger"))["searches"]) == 1

    asyncio.run(exercise())


def test_grism_search_only(conn, tmp_path, monkeypatch):
    schema = conn.execute("SHOW search_path").fetchone()[0]
    monkeypatch.setattr(
        sys.modules[__name__],
        "BOOT",
        """
from skylog import roman, server
def search(params):
    assert params["radius"] == 1 and "program" not in params
    assert params["visit_start_time"] == ">2026-10-26"
    return [{"fileSetName":"spectrum","optical_element":"GRISM","pa_aperture":104.86}]
roman.search = search
server.main()
""",
    )

    async def exercise():
        async with client("spectra", schema, tmp_path) as session:
            result = await call(
                session,
                "search_archive",
                ra=52.48,
                dec=-52.58,
                radius_arcmin=1,
                visit_after="2026-10-26",
                optical_element="GRISM",
            )
            assert result["results"][0]["pa_aperture"] == 104.86
            assert (
                await session.call_tool(
                    "request_data", {"file_set": "spectrum", "purpose": "test"}
                )
            ).isError
            assert (
                await session.call_tool(
                    "request_data", {"file_set": " spectrum ", "purpose": "test"}
                )
            ).isError
            status = await call(session, "cache_status")
            assert status["queued_jobs"] == 0 and status["largest"] == []
            assert (await session.call_tool("cache_status", {"limit": 21})).isError

    asyncio.run(exercise())


def test_staged_catalog_tools(conn, tmp_path):
    import hashlib

    from skylog import ledger

    schema = conn.execute("SHOW search_path").fetchone()[0]
    inputs = [
        ("blue", "F106", [(1, 359.9999, 0, 0, 10), (2, 1, 0, 1, 30), (3, 0, 0, 2, 9)]),
        ("red", "F158", [(4, 0.00001, 0, 0, 7), (5, 1, 0, 0, 30), (6, 5, 0, 0, 9)]),
        ("other", "F158", [(7, 0, 0, 0, 9)]),
        ("spectrum", "GRISM", [(8, 0, 0, 0, 9)]),
        ("unknown", "F999", [(9, 0, 0, 0, 9)]),
    ]
    search_id = ledger.record_search(
        conn,
        agent="fixture",
        criteria={},
        results=[
            {"fileSetName": name, "optical_element": band} for name, band, _ in inputs
        ],
    )
    cache = tmp_path / "sha256"
    cache.mkdir()
    paths = {}
    for name, _, rows in inputs:
        source = tmp_path / name
        with duckdb.connect() as db:
            db.execute(
                "CREATE TABLE cat(label INT, ra DOUBLE, dec DOUBLE, image_flags INT, det_significance DOUBLE)"
            )
            db.executemany("INSERT INTO cat VALUES (?, ?, ?, ?, ?)", rows)
            db.execute("COPY cat TO ? (FORMAT PARQUET)", [str(source)])
        digest = hashlib.sha256(source.read_bytes()).hexdigest()
        path = paths[name] = source.rename(cache / digest)
        conn.execute(
            "INSERT INTO retrieval_jobs(file_set,status,size_bytes,uri,sha256) "
            "VALUES (%s,'staged',%s,%s,%s)",
            (name, path.stat().st_size, path.as_uri(), digest),
        )

    async def exercise():
        async with client("analyst", schema, tmp_path) as session:
            tools = {
                tool.name: tool.inputSchema
                for tool in (await session.list_tools()).tools
            }
            assert "selection" in tools["query_data"]["properties"]
            assert "radius_arcsec" in tools["match_catalogs"]["required"]
            query = {"report": "catalog", "file_set": "blue", "limit": 1}
            legacy = await call(session, "query_data", **query)
            assert set(legacy) == {"file_set", "count", "sample"}
            assert legacy["count"] == 3
            selection = {
                "cone": {"ra": 0, "dec": 0, "radius_arcmin": 1},
                "flag_masks": {"image_flags": 2},
                "cuts": [{"column": "det_significance", "min": 10}],
                "columns": ["label", "image_flags"],
            }
            result = await call(session, "query_data", **query, selection=selection)
            assert result["sample"] == [{"label": 1, "image_flags": 0}]
            assert result["count"] == 1 and result["total_count"] == 3
            assert result["input"]["sha256"] == paths["blue"].name
            assert result["input"]["search_id"] == search_id
            assert "uri" not in result["input"]
            match = {"first": "blue", "second": "red", "radius_arcsec": 0.5, "limit": 1}
            pairs = await call(session, "match_catalogs", **match)
            assert pairs["inputs"]["second"]["optical_element"] == "F158"
            assert pairs["counts"]["matched_pairs"] == 1
            assert pairs["counts"]["first"]["ambiguous"] == 2
            assert pairs["counts"]["second"]["unmatched"] == 1
            assert pairs["samples"]["matched"][0]["first"]["label"] == 2
            for values in (
                {"selection": selection},
                dict(query, selection={"columns": ["ra; DROP TABLE events"]}),
                dict(
                    query, selection={"cone": {"ra": 360, "dec": 0, "radius_arcmin": 1}}
                ),
                dict(query, selection={"columns": ["psf_flags"]}),
                dict(query, selection={"flag_masks": {"image_flags": -1}}),
            ):
                assert (await session.call_tool("query_data", values)).isError
            for change in (
                {"first": "other"},
                {"first": "spectrum"},
                {"first": "unknown"},
                {"radius_arcsec": True},
                {"limit": True},
                {"first": "red"},
                {"first": "missing"},
                {"radius_arcsec": 0},
                {"limit": 21},
            ):
                assert (
                    await session.call_tool("match_catalogs", match | change)
                ).isError
            missing = await session.call_tool(
                "query_data", dict(query, selection={"columns": ["psf_flags"]})
            )
            assert missing.isError and "psf_flags" in str(missing.content)
            path = paths["blue"]
            path.write_bytes(b"x" * path.stat().st_size)
            for tool, args in (
                ("query_data", dict(query, selection=selection)),
                ("match_catalogs", match),
            ):
                failure = await session.call_tool(tool, args)
                assert failure.isError and str(tmp_path) not in str(failure.content)

    asyncio.run(exercise())
    assert conn.execute(
        "SELECT count(*) FROM retrieval_jobs WHERE status='staged'"
    ).fetchone() == (5,)


def test_region_over_stdio(conn, tmp_path, monkeypatch):
    import hashlib

    schema = conn.execute("SHOW search_path").fetchone()[0]
    data = b"fixture"
    digest = hashlib.sha256(data).hexdigest()
    path = tmp_path / "sha256" / digest
    path.parent.mkdir()
    path.write_bytes(data)
    conn.execute(
        "INSERT INTO observations(observation_id) VALUES ('cached'),('reserved')"
    )
    conn.execute(
        "INSERT INTO retrieval_jobs(file_set,status,uri,sha256,size_bytes) VALUES ('cached','staged',%s,%s,%s)",
        (path.as_uri(), digest, len(data)),
    )
    conn.execute(
        "INSERT INTO retrieval_jobs(file_set,status,reserved_bytes) VALUES ('reserved','running',10)"
    )
    monkeypatch.setattr(
        sys.modules[__name__],
        "BOOT",
        """
from skylog import roman, server, regions, worker
regions._PAGE = 2
def search(params):
    band=params["optical_element"]
    if band=="F062":
        raise RuntimeError("private upstream detail")
    keys={"F106":["cached","reserved","reserved","fresh"],"F158":["red"],"F087":[]}
    return [{"fileSetName":name,"optical_element":band,"s_region":"CIRCLE ICRS 0 0 1",
             "dataset_category":params["dataset_category"]}
            for name in keys[band][params["offset"]:][:params["limit"]]]
class Client:
    def get_product_list(self,names,batch_size):
        assert names == ["fresh","red"]
        return [{"dataset":key,"filename":key+"_cat.parquet","access":"PUBLIC",
                 "uri":key+"/"+key+"_cat.parquet","size":20} for key in names]
worker.MastMissions=lambda mission:Client()
roman.search=search
server.main()
""",
    )

    async def exercise():
        async with client("coverage", schema, tmp_path) as session:
            args = {
                "ra": 0,
                "dec": 0,
                "radius_arcmin": 1,
                "filters": ["f106", "F106", "F158"],
            }
            result = await call(session, "survey_region", **args, budget_bytes=50)
            assert result["complete"] and result["unique_file_sets"] == 4
            blue = result["filters"]["F106"]
            assert len(blue["search_ids"]) == 3 and blue["duplicates"] == 1
            assert blue["coverage"]["center_depth"] == 3
            assert result["filters"]["F158"]["coverage"]["center_depth"] == 1
            plan = result["plan"]
            assert plan["eligible"] and plan["dry_run"]
            assert plan["bytes"]["known_transfer"] == 50
            assert plan["bytes"]["additional_quota"] == 40
            assert plan["bytes"]["verified_cache_hits"] == len(data)
            limited = await call(session, "survey_region", **args, budget_bytes=49)
            assert limited["plan"]["blockers"] == ["caller_budget_exceeded"]
            empty = await call(
                session,
                "survey_region",
                **(args | {"filters": ["F087"]}),
                budget_bytes=100,
            )
            assert empty["plan"]["blockers"] == ["empty_region"]
            detector = await call(
                session, "survey_region", **args, dataset_category="detector"
            )
            assert "plan" not in detector
            for changes in (
                {"filters": []},
                {"filters": ["GRISM"]},
                {"budget_bytes": -1},
                {"filters": ["F106", "F062"]},
                {"ra": True},
                {"radius_arcmin": 31},
                {"dataset_category": "detector", "budget_bytes": 1},
            ):
                error = await session.call_tool("survey_region", args | changes)
                assert error.isError and "private upstream detail" not in str(
                    error.content
                )

    asyncio.run(exercise())
    assert conn.execute("SELECT count(*) FROM retrieval_requests").fetchone() == (0,)
    assert conn.execute("SELECT count(*) FROM retrieval_jobs").fetchone() == (2,)
    # Four pages per two-band call, one empty page. Failed requests roll back.
    assert conn.execute("SELECT count(*) FROM requests").fetchone() == (13,)
