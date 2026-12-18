"""Keep the published quickstart consistent with the actual server."""

import asyncio
import json
import re
import runpy
import subprocess
import sys
import tomllib
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

from skylog.server import build

ROOT = Path(__file__).resolve().parents[1]


def run(*args):
    return subprocess.check_output([sys.executable, *args], cwd=ROOT, text=True)


def test_live_search_example(capsys):
    search = runpy.run_path(str(ROOT / "scripts/check_local.py"))["search"]
    row = {
        "fileSetName": "demo",
        "guide_mode": "NONE",
        "exposure_truncated": True,
        "exposure_time": 66.4,
    }
    client = AsyncMock()
    client.call_tool.return_value = SimpleNamespace(
        isError=False, structuredContent={"search_id": 7, "results": [row]}
    )
    asyncio.run(search(client))
    client.call_tool.assert_awaited_once_with(
        "search_archive",
        {"program": 1054, "detector": "WFI01", "optical_element": "F146", "limit": 2},
    )
    assert json.loads(capsys.readouterr().out) == {"search_id": 7, "results": [row]}


def test_config_is_local_and_secret_free(monkeypatch):
    monkeypatch.setenv(
        "SKYLOG_DATABASE_URL", "postgresql://example:never-print@example.invalid/skylog"
    )
    output = run("scripts/local.py", "config")
    assert "never-print" not in output
    toml, raw = output.split("MCP client JSON")
    codex = tomllib.loads(toml.split("Codex TOML")[1])["mcp_servers"]["skylog"]
    generic = json.loads(raw)["mcpServers"]["skylog"]
    assert Path(generic["command"]).is_absolute()
    assert generic["args"] == [str(ROOT / "scripts/local.py"), "serve"]
    assert all(codex[k] == v for k, v in generic.items())


def test_readme_tool_list(tmp_path, monkeypatch):
    readme = (ROOT / "README.md").read_text()
    names = set(re.findall(r"^\| `(\w+)` \|", readme, re.MULTILINE))
    monkeypatch.delenv("SKYLOG_STUDIES_DIR", raising=False)
    tools = asyncio.run(build("unused", "docs").list_tools())
    assert {n for n in names if not n.startswith("science_")} == {
        tool.name for tool in tools
    }
    monkeypatch.setenv("SKYLOG_STUDIES_DIR", str(tmp_path))
    tools = asyncio.run(build("unused", "docs").list_tools())
    assert names == {tool.name for tool in tools}


def test_documentation_links():
    for path in [
        ROOT / "README.md",
        ROOT / "CONTRIBUTING.md",
        *(ROOT / "docs").rglob("*.md"),
    ]:
        for target in re.findall(r"\]\(([^)]+)\)", path.read_text()):
            if "://" not in target and not target.startswith("#"):
                assert (path.parent / target.split("#")[0]).exists(), (path, target)


def test_config_supports_non_bmp_checkout(monkeypatch, capsys):
    config = runpy.run_path(str(ROOT / "scripts/local.py"))["config"]
    monkeypatch.setitem(config.__globals__, "__file__", str(ROOT / "🔭" / "local.py"))
    config()
    config_toml, raw = capsys.readouterr().out.split("MCP client JSON")
    parsed = tomllib.loads(config_toml.split("Codex TOML")[1])["mcp_servers"]["skylog"]
    assert parsed["args"] == json.loads(raw)["mcpServers"]["skylog"]["args"]
    assert "🔭" in parsed["args"][0]
