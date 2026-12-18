"""Exercise the distributed files without connecting to an archive or database."""

import json
import runpy
import shutil
import subprocess
import sys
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
        for path in (
            "SKILL.md",
            "agents/openai.yaml",
            "references/catalog-counts.md",
            "references/imaging.md",
            "references/investigations.md",
        ):
            name = f"skills/skylog-research/{path}"
            assert z.read(name) == z.read("src/skylog/" + name)
        for name in (
            "LICENSE",
            "uv.lock",
            "compose.yaml",
            "scripts/check_local.py",
            "src/skylog/science/imaging.py",
            "src/skylog/science_tools.py",
            "src/skylog/studies.py",
            "src/skylog/migrations/003_research.sql",
            "src/skylog/upstream/wfi/LICENSE.txt",
            "src/skylog/upstream/jeff/LICENSE.txt",
        ):
            assert z.read(name)
        assert not any(
            name.startswith(
                (
                    ".skylog/",
                    ".env",
                    ".git/",
                    "research/",
                    "tests/",
                    ".venv/",
                    "src/skylog/scene/",
                    "src/skylog/training/",
                )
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


def release_files(tmp_path):
    """Mirror only public source inputs, with no .git or private workspace."""
    root = tmp_path / "source ZIP"
    for item in [
        "plugin/files.txt",
        "plugin/plugin.json",
        "plugin/README.md",
        "plugin/mcp.json",
        "plugin/marketplace.json",
        "pyproject.toml",
        "uv.lock",
        "LICENSE",
        "compose.yaml",
        "scripts/local.py",
        "scripts/check_local.py",
        "scripts/plugin.py",
        *(ROOT / "plugin/files.txt").read_text().splitlines(),
    ]:
        target = root / item
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / item, target)
    return root


def test_source_zip_build_has_no_git_or_unlisted_files(tmp_path, monkeypatch):
    root = release_files(tmp_path)
    for name in ("secret.py", "private.json", ".env"):
        (root / "src/skylog" / name).write_text("private")
    monkeypatch.setenv("PATH", "")
    subprocess.run(
        [
            sys.executable,
            "-I",
            "-S",
            "-B",
            "-c",
            (
                "import sys; sys.path.insert(0, sys.argv[1]); "
                "from skylog.cli import main; main(['plugin', 'build'])"
            ),
            str(root / "src"),
        ],
        cwd=tmp_path,
        check=True,
    )
    (archive,) = (root / "dist").glob("*.zip")
    with ZipFile(archive) as z:
        assert z.read("README.md") == (root / "plugin/README.md").read_bytes()
        for name in ("secret.py", "private.json", ".env"):
            assert f"src/skylog/{name}" not in z.namelist()
        assert (
            archive.name == f"skylog-{json.loads(z.read('plugin.json'))['version']}.zip"
        )


def test_marketplace_server_loads_only_packaged_sources(tmp_path):
    market = tmp_path / "local market"
    PACKAGE(market)
    plugin = market / "plugins/skylog"
    subprocess.run(
        [
            sys.executable,
            "-I",
            "-B",
            "-c",
            """import asyncio, os, sys
from pathlib import Path
sys.path.insert(0, str(Path("src").resolve()))
os.environ["SKYLOG_STUDIES_DIR"] = str(Path("no-study-data").resolve())
from skylog.server import build
from skylog import science, study_cli
assert Path(science.__file__).is_relative_to(Path.cwd())
tools = asyncio.run(build("unused", "package").list_tools())
assert {"science_status", "search_archive", "roman_cutout"} <= {t.name for t in tools}
""",
        ],
        cwd=plugin,
        check=True,
    )


def test_source_links_refused_before_packaging(tmp_path):
    root = release_files(tmp_path)
    private = tmp_path / "private"
    (root / "src/skylog/upstream").rename(private)
    (root / "src/skylog/upstream").symlink_to(private, target_is_directory=True)
    with pytest.raises(ValueError, match="linked release input"):
        PACKAGE(tmp_path / "market", root=root)
    assert not (tmp_path / "market").exists()


def test_output_links_refused_before_writes(tmp_path):
    market = tmp_path / "market"
    (market / "plugins").mkdir(parents=True)
    private = tmp_path / "unrelated"
    private.mkdir()
    (market / "plugins/skylog").symlink_to(private, target_is_directory=True)
    with pytest.raises(ValueError, match="Unexpected"):
        PACKAGE(market)
    assert not list(private.iterdir())


def test_duplicate_server_refused_before_install(monkeypatch):
    preflight = runpy.run_path(str(ROOT / "scripts/plugin.py"))["preflight"]
    monkeypatch.setattr(shutil, "which", lambda name: name)
    server = {"name": "skylog", "enabled": True, "transport": {"args": ["serve"]}}
    monkeypatch.setattr(subprocess, "check_output", lambda cmd: json.dumps([server]))
    with pytest.raises(ValueError, match="separate ledger"):
        preflight()
    server["transport"]["args"].insert(0, "--desktop")
    preflight()
