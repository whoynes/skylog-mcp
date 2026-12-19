"""Exercise the distributed files offline."""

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
    archive, _ = PACKAGE(market)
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
        assert server["args"] == [
            "run",
            "--locked",
            "--no-dev",
            "--directory",
            "${PLUGIN_ROOT}",
            "skylog-mcp",
        ]
        assert server["cwd"] == "${PLUGIN_ROOT}"
        assert not server.get("env")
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
            "src/skylog/discovery.py",
            "src/skylog/local_cache.py",
            "src/skylog/local_products.py",
            "src/skylog/server.py",
            "src/skylog/local_imaging.py",
            "src/skylog/science/imaging.py",
            "src/skylog/science_tools.py",
            "src/skylog/studies.py",
            "src/skylog/upstream/wfi/LICENSE.txt",
            "src/skylog/upstream/jeff/LICENSE.txt",
        ):
            assert z.read(name)
        runtime = (ROOT / "plugin/files.txt").read_text().splitlines()
        assert not any(
            name.startswith(("src/skylog/scene/", "src/skylog/training/"))
            for name in runtime
        )
        skills = [
            n.removeprefix("src/skylog/")
            for n in runtime
            if n.startswith("src/skylog/skills/")
        ]
        assert set(z.namelist()) == {
            *runtime,
            *skills,
            "LICENSE",
            "README.md",
            "mcp.json",
            "plugin.json",
            "pyproject.toml",
            "uv.lock",
        }


def test_unexpected_file_cannot_enter_install(tmp_path):
    market = tmp_path / "market"
    PACKAGE(market)
    extra = market / "plugins/skylog/.env"
    extra.write_text("private")
    with pytest.raises(ValueError, match="Unexpected"):
        PACKAGE(market)
    assert extra.read_text() == "private"


def test_install_uses_only_local_marketplace(monkeypatch, tmp_path):
    root = release_files(tmp_path)
    old = root / "dist/skylog-local"
    old.mkdir(parents=True)
    (old / "old-script.py").write_text("keep")
    script = runpy.run_path(str(root / "scripts/plugin.py"))
    monkeypatch.setattr(
        shutil, "which", lambda name: name if name in {"codex", "uv"} else None
    )
    monkeypatch.setattr(subprocess, "check_output", lambda cmd: "[]")
    calls = []
    monkeypatch.setattr(
        subprocess, "run", lambda cmd, *, check: calls.append((cmd, check))
    )
    monkeypatch.setattr(sys, "argv", ["plugin.py", "install"])
    script["main"]()
    version = json.loads((root / "plugin/plugin.json").read_text())["version"]
    market = root / "dist" / f"skylog-local-{version}"
    assert (market / "plugins/skylog/mcp.json").is_file()
    assert (old / "old-script.py").read_text() == "keep"
    assert calls == [
        (["codex", "plugin", "marketplace", "add", str(market)], True),
        (["codex", "plugin", "add", "skylog@skylog-local"], True),
    ]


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


def test_extracted_server_loads_only_packaged_sources(tmp_path):
    market = tmp_path / "local market"
    plugin = tmp_path / "extracted plugin"
    path, _ = PACKAGE(market)
    with ZipFile(path) as archive:
        archive.extractall(plugin)
    subprocess.run(
        [
            sys.executable,
            "-I",
            "-B",
            "-c",
            """import asyncio, os, sys
from pathlib import Path
sys.path.insert(0, str(Path("src").resolve()))
os.environ["SKYLOG_CACHE_DIR"] = str(Path("cache").resolve())
os.environ.pop("SKYLOG_STUDIES_DIR", None)
from skylog import server
assert Path(server.__file__).is_relative_to(Path.cwd())
tools = {t.name for t in asyncio.run(server.build().list_tools())}
assert {"search_archive", "roman_cutout", "cache_status", "resolve_target"} <= tools
assert len(tools) == 13
assert not {"skylog.local_imaging", "skylog.roman", "skylog.science", "duckdb"} & sys.modules.keys()
os.environ["SKYLOG_STUDIES_DIR"] = str(Path("studies").resolve())
enabled = {t.name for t in asyncio.run(server.build().list_tools())}
assert tools < enabled and len(enabled - tools) == 7
assert {"science_plan", "science_run", "science_status"} <= enabled - tools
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
    server = {"name": "skylog", "enabled": True, "transport": {"command": "skylog-mcp"}}
    monkeypatch.setattr(subprocess, "check_output", lambda cmd: json.dumps([server]))
    with pytest.raises(ValueError, match="standalone"):
        preflight()
    server["transport"]["env"] = {"PLUGIN_ROOT": "/plugins/skylog"}
    preflight()
    server["enabled"] = False
    del server["transport"]["env"]
    preflight()
