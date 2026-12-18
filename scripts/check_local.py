"""Check the local MCP connection and optionally search Roman metadata."""

import argparse
import asyncio
import json
import os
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


async def check(live=False, *, desktop=False, quiet=False):
    script = Path(__file__).resolve().with_name("local.py")
    # The SDK drops Docker settings by default. Probe the same local context
    # used by setup without copying the shell's credentials into the server.
    settings = (
        "DOCKER_CONFIG",
        "DOCKER_CONTEXT",
        "DOCKER_HOST",
        "DOCKER_TLS_VERIFY",
        "DOCKER_CERT_PATH",
        "SKYLOG_STUDIES_DIR",
    )
    options = StdioServerParameters(
        command=sys.executable,
        args=[str(script), *(["--desktop"] if desktop else []), "serve"],
        env={key: os.environ[key] for key in settings if key in os.environ},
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
            raise RuntimeError("Ledger check failed.")
        if quiet:
            label = "Plugin" if desktop else "Standalone"
            print(
                f"Skylog is ready. {label} ledger connected. {len(tools)} tools available."
            )
        else:
            print(
                f"Connected to Skylog. Ledger readable. {len(tools)} tools available."
            )
            print(", ".join(tools))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--desktop", action="store_true", help="Use the plugin ledger.")
    parser.add_argument("--quiet", action="store_true", help="Show only readiness.")
    parser.add_argument(
        "--search",
        action="store_true",
        help="Query MAST via MCP and record one metadata search in the local ledger.",
    )
    args = parser.parse_args()
    try:
        asyncio.run(check(args.search, desktop=args.desktop, quiet=args.quiet))
    except (ExceptionGroup, OSError, RuntimeError):
        raise SystemExit(
            "Skylog could not verify the connection. Start Docker and rerun "
            "'uv run --locked --no-dev skylog setup"
            f"{' --desktop' if args.desktop else ''}'."
        ) from None
