"""Check the generated local stdio connection without querying MAST."""

import asyncio
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def check():
    options = StdioServerParameters(
        command=sys.executable,
        args=[str(Path(__file__).resolve().with_name("local.py")), "serve"],
    )
    async with stdio_client(options) as streams, ClientSession(*streams) as client:
        await client.initialize()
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
    asyncio.run(check())
