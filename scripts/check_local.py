"""Check the local MCP connection and optionally search Roman metadata."""

import argparse
import asyncio
import json
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def search(client):
    result = await client.call_tool(
        "search_archive",
        {"program": 1054, "detector": "WFI01", "optical_element": "F146", "limit": 2},
    )
    if result.isError or not result.structuredContent:
        raise SystemExit(
            "Roman search failed. Check MAST availability and your connection."
        )
    data = result.structuredContent
    fields = ("fileSetName", "guide_mode", "exposure_truncated", "exposure_time")
    print(
        json.dumps(
            {
                "search_id": data["search_id"],
                "results": [{k: row.get(k) for k in fields} for row in data["results"]],
            },
            indent=2,
        )
    )


async def check(live=False):
    options = StdioServerParameters(
        command=sys.executable,
        args=[str(Path(__file__).resolve().with_name("local.py")), "serve"],
    )
    async with stdio_client(options) as streams, ClientSession(*streams) as client:
        await client.initialize()
        if live:
            await search(client)
            return
        tools = sorted(t.name for t in (await client.list_tools()).tools)
        result = await client.call_tool("read_ledger", {"limit": 1})
        if (
            result.isError
            or not result.structuredContent
            or "searches" not in result.structuredContent
        ):
            raise SystemExit("Ledger check failed. Rerun setup and check Docker.")
        print(f"Connected to Skylog. Ledger readable. {len(tools)} tools available.")
        print(", ".join(tools))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--search",
        action="store_true",
        help="Query MAST via MCP and record one metadata search in the local ledger.",
    )
    asyncio.run(check(parser.parse_args().search))
