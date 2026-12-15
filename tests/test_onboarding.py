"""Keep the published quickstart consistent with the actual server."""

import asyncio
import json
import re
import subprocess
import sys
import tomllib
from pathlib import Path

from skylog.server import build

ROOT = Path(__file__).resolve().parents[1]


def run(*args):
    return subprocess.check_output([sys.executable, *args], cwd=ROOT, text=True)


def test_offline_replay():
    result = run("examples/replay.py")
    for expected in ("19,158", "26,172", "-26.8%", "+45.9%"):
        assert expected in result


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


def test_readme_tool_list():
    readme = (ROOT / "README.md").read_text()
    names = set(re.findall(r"^\| `(\w+)` \|", readme, re.MULTILINE))
    tools = asyncio.run(build("unused", "docs").list_tools())
    assert names == {tool.name for tool in tools}


def test_documentation_links():
    for path in [
        ROOT / "README.md",
        ROOT / "CONTRIBUTING.md",
        *(ROOT / "docs").glob("*.md"),
    ]:
        for target in re.findall(r"\]\(([^)]+)\)", path.read_text()):
            if "://" not in target and not target.startswith("#"):
                assert (path.parent / target.split("#")[0]).exists(), (path, target)
