"""Exercise the distributed files without connecting to an archive or database."""

import json
import runpy
from pathlib import Path
from zipfile import ZipFile

import pytest

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = runpy.run_path(str(ROOT / "scripts/plugin.py"))["package"]


def test_portable_package(tmp_path):
    market = tmp_path / "market"
    archive = PACKAGE(market)
    entry = json.loads((market / ".agents/plugins/marketplace.json").read_text())[
        "plugins"
    ][0]
    plugin = market / entry["source"]["path"]
    with ZipFile(archive) as z:
        assert z.testzip() is None
        assert {
            p.relative_to(plugin).as_posix() for p in plugin.rglob("*") if p.is_file()
        } == set(z.namelist())
        assert json.loads(z.read("plugin.json"))["name"] == entry["name"] == "skylog"
        server = json.loads(z.read("mcp.json"))["mcpServers"]["skylog"]
        assert server["type"] == "stdio"
        assert server["command"] == "uv"
        assert "--locked" in server["args"]
        assert server["args"][-3:] == ["scripts/local.py", "--desktop", "serve"]
        assert z.read("scripts/local.py") == (ROOT / "scripts/local.py").read_bytes()
        for path in ("SKILL.md", "agents/openai.yaml"):
            name = f"skills/skylog-research/{path}"
            assert z.read(name) == z.read("src/skylog/" + name)
        for name in (
            "LICENSE",
            "uv.lock",
            "compose.yaml",
            "src/skylog/migrations/003_research.sql",
            "src/skylog/upstream/wfi/LICENSE.txt",
            "src/skylog/upstream/jeff/LICENSE.txt",
            "src/skylog/dictionary.py",
            "src/skylog/dictionary_sources.py",
            "src/skylog/column_units.py",
            "src/skylog/upstream/catalog_sources.json",
            "src/skylog/upstream/romancal/LICENSE.txt",
            "src/skylog/upstream/roman_datamodels/LICENSE.txt",
        ):
            assert z.read(name)
        assert not any(
            name.startswith(
                (".skylog/", ".env", ".git/", "research/", "tests/", ".venv/")
            )
            for name in z.namelist()
        )


def test_unexpected_file_cannot_enter_install(tmp_path):
    market = tmp_path / "market"
    PACKAGE(market)
    extra = market / "plugins/skylog/.env"
    extra.write_text("private")
    with pytest.raises(ValueError, match="Unexpected"):
        PACKAGE(market)
    assert extra.read_text() == "private"


def test_plugin_state_survives_install_location(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    local = runpy.run_path(str(ROOT / "scripts/local.py"))
    home = local["state_dir"](True)
    assert home == tmp_path / ".local/share/skylog/desktop"
    assert local["state_dir"](False) == ROOT / ".skylog/quickstart"
    secret = local["password"](home, True)
    assert local["password"](home, True) == secret
    assert local["password"](home, False) == secret
