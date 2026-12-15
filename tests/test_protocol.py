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
async def client(agent, schema, root):
    options = StdioServerParameters(
        command=sys.executable,
        args=["-c", BOOT],
        env={
            "SKYLOG_DATABASE_URL": os.environ["SKYLOG_TEST_DATABASE_URL"],
            "PGOPTIONS": f"-c search_path={schema}",
            "SKYLOG_AGENT": agent,
            "SKYLOG_CACHE_DIR": str(root),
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
                "request_data",
                "query_data",
                "write_ledger",
                "read_ledger",
                "list_requests",
                "preview_cache_eviction",
                "compare_catalogs",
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
            await call(reviewer, "request_data", file_set="example", purpose="confirm")
            assert (await call(reviewer, "query_data"))["rows"][0][
                "exposure_count"
            ] == 1
            worker.run_once(conn)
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
