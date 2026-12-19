"""Keep the published quickstart consistent with the actual server."""

import asyncio
import json
import re
import tomllib
from pathlib import Path, PurePosixPath

from skylog.server import build

ROOT = Path(__file__).resolve().parents[1]


def test_documented_clients_launch_the_installed_stdio_entry_point():
    guide = (ROOT / "docs/installation.md").read_text()
    block = re.search(r"```json\n(.*?)\n```", guide, re.DOTALL)
    assert block
    server = json.loads(block[1])["mcpServers"]["skylog"]
    assert server["command"] == "uv"
    *flags, path, command = server["args"]
    assert flags == ["run", "--locked", "--no-dev", "--directory"]
    assert PurePosixPath(path).is_absolute()
    scripts = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["scripts"]
    assert scripts[command] == "skylog.server:main"
    quickstart = (ROOT / "README.md").read_text()
    launch = " ".join([server["command"], *flags, '"$PWD"', command])
    assert f"codex mcp add skylog -- {launch}" in quickstart


def test_readme_tool_list(tmp_path, monkeypatch):
    readme = (ROOT / "README.md").read_text()
    names = set(re.findall(r"^\| `(\w+)` \|", readme, re.MULTILINE))
    monkeypatch.delenv("SKYLOG_STUDIES_DIR", raising=False)
    tools = asyncio.run(build().list_tools())
    assert {n for n in names if not n.startswith("science_")} == {
        tool.name for tool in tools
    }
    monkeypatch.setenv("SKYLOG_STUDIES_DIR", str(tmp_path))
    tools = asyncio.run(build().list_tools())
    assert names == {tool.name for tool in tools}


def test_documentation_links():
    for path in [
        ROOT / "README.md",
        ROOT / "CONTRIBUTING.md",
        ROOT / "SECURITY.md",
        ROOT / "CHANGELOG.md",
        *(ROOT / "docs").rglob("*.md"),
    ]:
        for target in re.findall(r"\]\(([^)]+)\)", path.read_text()):
            if "://" not in target and not target.startswith("#"):
                assert (path.parent / target.split("#")[0]).exists(), (path, target)
