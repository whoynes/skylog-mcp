"""Check the Claude Desktop bundle without downloading a runtime in CI."""

import asyncio
import json
import runpy
import sys
import tomllib
from pathlib import Path
from zipfile import ZipFile

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]
INVENTORY = runpy.run_path(str(ROOT / "scripts/plugin.py"))["inventory"]
PACKAGE = runpy.run_path(str(ROOT / "scripts/desktop.py"))["package"]
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]


def test_desktop_bundle(tmp_path):
    extension = tmp_path / "Claude Extension"
    archive = PACKAGE(ROOT, INVENTORY(ROOT), tmp_path / "skylog.mcpb", VERSION)
    with ZipFile(archive) as bundle:
        manifest = json.loads(bundle.read("manifest.json"))
        assert manifest["manifest_version"] == "0.4"
        assert manifest["version"] == VERSION
        server = manifest["server"]
        assert server["type"] == "uv"
        assert server["mcp_config"] == {
            "command": "uv",
            "args": [
                "run",
                "--locked",
                "--no-dev",
                "--directory",
                "${__dirname}",
                server["entry_point"],
            ],
        }
        runtime = (ROOT / "plugin/files.txt").read_text().splitlines()
        assert set(bundle.namelist()) == {
            *runtime,
            "manifest.json",
            "src/server.py",
            "LICENSE",
            "README.md",
            "pyproject.toml",
            "uv.lock",
        }
        bundle.extractall(extension)

    # Exercise the packaged launch script using the test environment's dependencies.
    params = StdioServerParameters(
        command=sys.executable,
        args=[server["entry_point"]],
        cwd=extension,
        env={
            "HOME": str(tmp_path),
            "SKYLOG_CACHE_DIR": str(tmp_path / "cache"),
            "SKYLOG_CACHE_ONLY": "1",
            "SKYLOG_STUDIES_DIR": "",
        },
    )

    async def check_server():
        async with stdio_client(params) as streams, ClientSession(*streams) as client:
            await client.initialize()
            assert len((await client.list_tools()).tools) == 13
            skill = await client.read_resource("skill://skylog-research/SKILL.md")
            assert "skylog-research" in skill.contents[0].text
            assert not (await client.call_tool("cache_status", {})).isError

    asyncio.run(check_server())


def test_desktop_rejects_linked_manifest(tmp_path):
    (tmp_path / "plugin").mkdir()
    (tmp_path / "plugin/desktop.json").symlink_to(ROOT / "plugin/desktop.json")
    destination = tmp_path / "skylog.mcpb"
    with pytest.raises(ValueError, match="linked release input"):
        PACKAGE(tmp_path, {}, destination, VERSION)
    assert not destination.exists()


@pytest.mark.parametrize("link", ["symlink", "hardlink", "directory"])
def test_desktop_rejects_linked_outputs(tmp_path, link):
    target = tmp_path / "skylog.mcpb"
    target.write_text("private")
    destination = tmp_path / "output.mcpb"
    if link == "directory":
        destination.symlink_to(tmp_path, target_is_directory=True)
        destination = destination / target.name
    elif link == "hardlink":
        destination.hardlink_to(target)
    else:
        destination.symlink_to(target)
    with pytest.raises(ValueError, match="Unexpected"):
        PACKAGE(ROOT, {}, destination, VERSION)
    assert target.read_text() == "private"
