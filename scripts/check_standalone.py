"""Check a built wheel in an isolated uvx process. No archive or database access."""

import argparse
import asyncio
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def check(wheel, directory):
    # Same entry point as standalone client configuration. Select the CI
    # interpreter so each matrix job exercises its own Python version.
    params = StdioServerParameters(
        command="uvx",
        args=["--python", sys.executable, "--from", str(wheel), "skylog-mcp"],
        cwd=directory,
        env={
            "SKYLOG_CACHE_ONLY": "1",
            "SKYLOG_CACHE_DIR": directory,
            "SKYLOG_STUDIES_DIR": "",
            **{
                k: os.environ[k]
                for k in ("UV_CACHE_DIR", "UV_OFFLINE")
                if k in os.environ
            },
        },
    )
    async with stdio_client(params) as streams, ClientSession(*streams) as session:
        hello = await session.initialize()
        assert hello.serverInfo.name == "skylog"
        assert wheel.name.startswith(f"skylog_mcp-{hello.serverInfo.version}-")
        names = {t.name for t in (await session.list_tools()).tools}
        assert len(names) == 13 and {"compare_epochs", "preview_observation"} <= names
        status = await session.call_tool("cache_status", {})
        assert not status.isError and status.structuredContent["cache_only"]
        assert status.structuredContent["product_count"] == 0
        position = await session.call_tool("resolve_target", {"ra": 30, "dec": 2})
        assert not position.isError and position.structuredContent["frame"] == "ICRS"
        guide = await session.read_resource("skill://skylog-research/SKILL.md")
        skill = guide.contents[0].text
        assert "survey_region" in skill
        question = "Which exposures cover the center of M51?"
        prompt = await session.get_prompt("investigate", {"question": question})
        text = prompt.messages[0].content.text
        assert question in text and skill.split("---", 2)[-1].strip() in text
        for name in ("catalog-counts", "imaging", "investigations"):
            ref = await session.read_resource(
                f"skill://skylog-research/references/{name}.md"
            )
            assert ref.contents[0].text.strip()
        print(
            f"Skylog {hello.serverInfo.version}: {len(names)} tools, empty cache, ICRS, skill, references and prompt verified."
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wheel", type=Path)
    args = parser.parse_args()
    wheel = args.wheel.resolve(strict=True)
    with TemporaryDirectory() as directory:
        asyncio.run(check(wheel, directory))
