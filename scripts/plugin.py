"""Build a portable Skylog plugin and a local marketplace from tracked sources."""

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
MARKET = ROOT / "dist" / "skylog-local"


def package(destination):
    files = {
        name: ROOT / name
        for name in (
            "pyproject.toml",
            "uv.lock",
            "LICENSE",
            "README.md",
            "compose.yaml",
            "scripts/local.py",
        )
    }
    for manifest in ("plugin.json", "mcp.json"):
        files[manifest] = ROOT / "plugin" / manifest
    tracked = subprocess.check_output(
        ["git", "ls-files", "-z", "--", "src/skylog"], cwd=ROOT
    ).decode()
    for name in tracked.split("\0"):
        if not name:
            continue
        path = ROOT / name
        if path.is_symlink() or path.suffix not in {
            ".py",
            ".txt",
            ".json",
            ".sql",
            ".md",
            ".yaml",
        }:
            raise ValueError(f"Review new package file before distributing it: {name}")
        files[name] = path
        if name.startswith("src/skylog/skills/"):
            files[name.removeprefix("src/skylog/")] = path
    plugin = destination / "plugins/skylog"
    manifest = destination / ".agents/plugins/marketplace.json"
    # Codex installs the whole plugin directory. Refuse stale or linked files.
    if destination.is_symlink() or any(
        item.is_symlink()
        or (
            item.is_file()
            and item != manifest
            and (
                not item.is_relative_to(plugin)
                or item.relative_to(plugin).as_posix() not in files
            )
        )
        for item in destination.rglob("*")
    ):
        raise ValueError(
            "Unexpected files in the generated marketplace. Move it aside before rebuilding."
        )
    manifest.parent.mkdir(parents=True, exist_ok=True)
    manifest.write_bytes((ROOT / "plugin/marketplace.json").read_bytes())
    # Only include explicit components. Never ship a checkout's local cache or secrets.
    version = json.loads(files["plugin.json"].read_text())["version"]
    archive = destination.parent / f"skylog-{version}.zip"
    with ZipFile(archive, "w", compression=ZIP_DEFLATED) as z:
        for name, path in sorted(files.items()):
            data = path.read_bytes()
            target = plugin / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            z.writestr(name, data)
    return archive


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["build", "install"])
    opts = parser.parse_args()
    if opts.action == "install":
        for program in ("codex", "docker", "uv"):
            if not shutil.which(program):
                parser.error(
                    f"Install {program} and make it available on PATH before installing Skylog."
                )
        servers = json.loads(
            subprocess.check_output(["codex", "mcp", "list", "--json"])
        )
        for server in servers:
            if (
                server["name"] == "skylog"
                and server["enabled"]
                and "--desktop" not in server["transport"].get("args", [])
            ):
                parser.error(
                    "A standalone skylog MCP server is enabled. Keep it or disable it before installing the plugin. The plugin uses a separate ledger."
                )
    print(package(MARKET), flush=True)
    if opts.action == "install":
        subprocess.run(
            [sys.executable, str(ROOT / "scripts/local.py"), "--desktop", "setup"],
            check=True,
        )
        subprocess.run(
            ["codex", "plugin", "marketplace", "add", str(MARKET)], check=True
        )
        subprocess.run(["codex", "plugin", "add", "skylog@skylog-local"], check=True)


if __name__ == "__main__":
    main()
