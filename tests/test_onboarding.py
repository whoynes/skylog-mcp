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
    launch = " ".join([server["command"], *flags, '"$PWD"', command])
    assert f"codex mcp add skylog -- {launch}" in guide
    assert f"claude mcp add --transport stdio --scope user skylog -- {launch}" in guide
    assert "\n".join(server["args"]) in guide


def test_marketplace_installations_share_the_skill_and_pinned_runtime():
    if (ROOT / "PKG-INFO").is_file():
        # Git marketplace catalogs are not distributed in Python source packages.
        return
    readme = (ROOT / "README.md").read_text()
    marketplace = ROOT / ".agents/plugins/marketplace.json"
    codex = json.loads(marketplace.read_text())
    claude = json.loads((ROOT / ".claude-plugin/marketplace.json").read_text())
    assert codex["name"] == claude["name"] == "skylog-mcp"
    (openai_entry,) = codex["plugins"]
    (anthropic_entry,) = claude["plugins"]
    assert (
        openai_entry["source"]["path"]
        == anthropic_entry["source"]
        == "./src/skylog/plugin"
    )
    plugin = ROOT / anthropic_entry["source"]
    metadata = json.loads((plugin / "plugin.json").read_text())
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    assert (
        openai_entry["name"] == anthropic_entry["name"] == metadata["name"] == "skylog"
    )
    assert anthropic_entry["version"] == metadata["version"] == project["version"]
    assert anthropic_entry["mcpServers"] == "./mcp.json"
    server = json.loads((plugin / "mcp.json").read_text())["mcpServers"]["skylog"]
    assert (server["type"], server["command"]) == ("stdio", "uvx")
    archive = server["args"][2]
    assert re.fullmatch(
        r"https://github\.com/whoynes/skylog-mcp/archive/[0-9a-f]{40}\.zip", archive
    )
    assert server["args"] == ["--no-config", "--from", archive, "skylog-mcp"]
    assert (plugin / "skills/skylog-research/SKILL.md").is_file()
    assert "claude plugin install skylog --marketplace whoynes/skylog-mcp" in readme
    assert "codex plugin add skylog@skylog-mcp" in readme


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
        for target in re.findall(r'(?:\]\(|(?:href|src)=")([^")]+)', path.read_text()):
            if "://" in target:
                continue
            name, _, fragment = target.partition("#")
            destination = path.parent / name if name else path
            assert destination.exists(), (path, target)
            if fragment:
                headings = re.findall(
                    r"^#+ (.+)$", destination.read_text(), re.MULTILINE
                )
                assert fragment in {
                    re.sub(r"[^\w -]", "", title.lower()).replace(" ", "-")
                    for title in headings
                }, (path, target)
