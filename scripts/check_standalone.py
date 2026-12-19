"""Launch trusted Skylog builds over stdio without registering a client."""

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


def launch(artifact, directory):
    if artifact.suffix == ".whl":
        return "uvx", [
            "--python",
            sys.executable,
            "--from",
            str(artifact),
            "skylog-mcp",
        ]
    root = Path(directory, "installed package")
    with ZipFile(artifact) as bundle:
        bundle.extractall(root)
        if artifact.suffix == ".mcpb":
            server = json.loads(bundle.read("manifest.json"))["server"]["mcp_config"]
            placeholder = "${__dirname}"
        else:
            server = json.loads(bundle.read("mcp.json"))["mcpServers"]["skylog"]
            placeholder = "${PLUGIN_ROOT}"
    return server["command"], [
        arg.replace(placeholder, str(root)) for arg in server["args"]
    ]


async def check(artifact, directory):
    command, args = launch(artifact, directory)
    params = StdioServerParameters(
        command=command,
        args=args,
        cwd=directory,
        env={
            "SKYLOG_CACHE_ONLY": "1",
            "SKYLOG_CACHE_DIR": str(Path(directory, "products")),
            "SKYLOG_STUDIES_DIR": "",
            "UV_PYTHON": sys.executable,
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
        version = hello.serverInfo.version
        if artifact.suffix == ".whl":
            assert artifact.name.startswith(f"skylog_mcp-{version}-")
        else:
            assert artifact.stem == f"skylog-{version}"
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
    parser.add_argument("artifacts", type=Path, nargs="+")
    args = parser.parse_args()
    for artifact in args.artifacts:
        with TemporaryDirectory() as directory:
            asyncio.run(check(artifact.resolve(strict=True), directory))
