"""Build the local Skylog marketplace from an extracted release or source tree."""

import argparse
import json
import re
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
MARKET = ROOT / "dist" / "skylog-local"


def source(root, name):
    """Do not follow symlinks out of or within the reviewed source tree."""
    path = root / name
    if path.resolve() != path or not path.is_file():
        raise ValueError(f"Missing or linked release input: {name}")
    return path


def inventory(root):
    # The same reviewed allowlist is required in a ZIP and a Git checkout.
    files = {
        name: source(root, name)
        for name in (
            "pyproject.toml",
            "uv.lock",
            "LICENSE",
            "compose.yaml",
            "scripts/local.py",
            "scripts/check_local.py",
        )
    }
    for name in ("plugin.json", "mcp.json", "README.md"):
        files[name] = source(root, f"plugin/{name}")
    source_list = source(root, "plugin/files.txt").read_text(encoding="utf-8")
    for name in source_list.splitlines():
        if name in files or not re.fullmatch(
            r"src/skylog/(?:[\w-]+/)*[\w-]+\.(?:py|txt|json|sql|md|yaml)", name
        ):
            raise ValueError(f"Review the path in plugin/files.txt: {name}")
        files[name] = source(root, name)
        if name.startswith("src/skylog/skills/"):
            files[name.removeprefix("src/skylog/")] = files[name]
    return files


def package(destination, *, root=ROOT):
    root = root.resolve()
    files = inventory(root)
    metadata = source(root, "plugin/marketplace.json")
    plugin = destination / "plugins/skylog"
    manifest = destination / ".agents/plugins/marketplace.json"
    version = json.loads(files["plugin.json"].read_bytes())["version"]
    project = tomllib.loads(files["pyproject.toml"].read_text(encoding="utf-8"))
    if (
        not re.fullmatch(r"\d+\.\d+\.\d+", version)
        or version != project["project"]["version"]
    ):
        raise ValueError(
            "Use matching release versions in plugin.json and pyproject.toml."
        )
    archive = destination.parent / f"skylog-{version}.zip"

    # Codex installs the entire directory. Reject stale files or links rather
    # than installing them or overwriting their targets during a rebuild.
    allowed = {manifest, *(plugin / name for name in files)}
    if (
        destination.parent.is_symlink()
        or destination.is_symlink()
        or any(
            path.is_symlink()
            or (
                path.exists()
                and not path.is_dir()
                and (
                    path not in allowed
                    or not path.is_file()
                    or path.stat().st_nlink != 1
                )
            )
            for path in destination.rglob("*")
        )
    ):
        raise ValueError(
            "Unexpected files in the generated marketplace. Move it aside before rebuilding."
        )
    if archive.is_symlink() or (
        archive.exists() and (not archive.is_file() or archive.stat().st_nlink != 1)
    ):
        raise ValueError("Unexpected archive target. Move it aside before rebuilding.")

    manifest.parent.mkdir(parents=True, exist_ok=True)
    manifest.write_bytes(metadata.read_bytes())
    with ZipFile(archive, "w", compression=ZIP_DEFLATED) as z:
        for name, path in sorted(files.items()):
            data = path.read_bytes()
            target = plugin / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            z.writestr(name, data)
    return archive


def preflight():
    for program in ("codex", "docker", "uv"):
        if not shutil.which(program):
            raise ValueError(f"Install {program} and make it available on PATH.")
    try:
        servers = json.loads(
            subprocess.check_output(["codex", "mcp", "list", "--json"])
        )
        duplicate = any(
            server["name"] == "skylog"
            and server["enabled"]
            and "--desktop" not in (server["transport"].get("args") or [])
            for server in servers
        )
    except (KeyError, TypeError, json.JSONDecodeError, subprocess.CalledProcessError):
        raise ValueError(
            "Check your Codex CLI installation and MCP settings."
        ) from None
    if duplicate:
        raise ValueError(
            "A standalone skylog MCP server is enabled. Keep it or disable it "
            "before installing the plugin. The plugin uses a separate ledger."
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["build", "install"])
    opts = parser.parse_args()
    try:
        if opts.action == "install":
            preflight()
        print(package(MARKET), flush=True)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    if opts.action == "install":
        try:
            subprocess.run(
                [sys.executable, str(ROOT / "scripts/local.py"), "--desktop", "setup"],
                check=True,
            )
            subprocess.run(
                ["codex", "plugin", "marketplace", "add", str(MARKET)], check=True
            )
            subprocess.run(
                ["codex", "plugin", "add", "skylog@skylog-local"], check=True
            )
        except subprocess.CalledProcessError:
            parser.error(
                "Installation stopped. Check Docker and Codex plugin support. "
                "See docs/troubleshooting.md for recovery."
            )
        print("Skylog plugin installed. Open a new Codex session to start exploring.")


if __name__ == "__main__":
    main()
