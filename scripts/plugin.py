"""Build the local Skylog marketplace from an extracted release or source tree."""

import argparse
import json
import re
import runpy
import shutil
import subprocess
import tomllib
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]


def source(root, name):
    """Do not follow symlinks out of or within the reviewed source tree."""
    path = root / name
    if path.resolve() != path or not path.is_file():
        raise ValueError(f"Missing or linked release input: {name}")
    return path


def inventory(root):
    # The same reviewed allowlist is required in a ZIP and a Git checkout.
    files = {
        name: source(root, name) for name in ("pyproject.toml", "uv.lock", "LICENSE")
    }
    for name in ("plugin.json", "README.md"):
        files[name] = source(root, f"src/skylog/plugin/{name}")
    files["mcp.json"] = source(root, "plugin/mcp.json")
    source_list = source(root, "plugin/files.txt").read_text(encoding="utf-8")
    for name in source_list.splitlines():
        if name in files or not re.fullmatch(
            r"src/skylog/(?:[\w-]+/)*[\w-]+\.(?:py|txt|json|md|yaml)", name
        ):
            raise ValueError(f"Review the path in plugin/files.txt: {name}")
        files[name] = source(root, name)
        if name.startswith("src/skylog/plugin/skills/"):
            files[name.removeprefix("src/skylog/plugin/")] = files[name]
    return files


def claude_catalog(files):
    """Give Claude Code the same skill and locked launch as the portable plugin."""
    plugin = json.loads(files["plugin.json"].read_bytes())
    server = json.loads(files["mcp.json"].read_bytes())["mcpServers"]["skylog"]
    # Claude may run directly from the marketplace. Keep its venv and
    # bytecode outside the distributed directory, including on repeat builds.
    server.pop("cwd")
    server["args"] = [
        arg.replace("${PLUGIN_ROOT}", "${CLAUDE_PLUGIN_ROOT}") for arg in server["args"]
    ]
    server["env"] = {
        "UV_PROJECT_ENVIRONMENT": "${CLAUDE_PLUGIN_DATA}/venv",
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    return {
        "name": "skylog-local",
        "owner": {"name": "Skylog contributors"},
        "description": plugin["description"],
        "plugins": [
            {
                "name": "skylog",
                "source": "./plugins/skylog",
                "version": plugin["version"],
                "description": plugin["description"],
                "strict": False,
                "mcpServers": {"skylog": server},
            }
        ],
    }


def package(destination=None, *, root=ROOT, desktop=False):
    root = root.resolve()
    files = inventory(root)
    metadata = source(root, "plugin/marketplace.json")
    version = json.loads(files["plugin.json"].read_bytes())["version"]
    project = tomllib.loads(files["pyproject.toml"].read_text(encoding="utf-8"))
    if (
        not re.fullmatch(r"\d+\.\d+\.\d+", version)
        or version != project["project"]["version"]
    ):
        raise ValueError(
            "Use matching release versions in plugin.json and pyproject.toml."
        )
    if destination is None:
        destination = root / "dist" / f"skylog-local-{version}"
    plugin = destination / "plugins/skylog"
    manifest = destination / ".agents/plugins/marketplace.json"
    claude = destination / ".claude-plugin/marketplace.json"
    archive = destination.parent / f"skylog-{version}.zip"

    # Codex installs the entire directory. Reject stale files or links rather
    # than installing them or overwriting their targets during a rebuild.
    allowed = {manifest, claude, *(plugin / name for name in files)}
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
    claude.parent.mkdir(parents=True, exist_ok=True)
    claude.write_text(
        json.dumps(claude_catalog(files), indent=2) + "\n", encoding="utf-8"
    )
    with ZipFile(archive, "w", compression=ZIP_DEFLATED) as z:
        for name, path in sorted(files.items()):
            data = path.read_bytes()
            target = plugin / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            z.writestr(name, data)
    if desktop:
        builder = runpy.run_path(str(source(root, "scripts/desktop.py")))["package"]
        builder(root, files, archive.with_suffix(".mcpb"), version)
    return archive, destination


def preflight(client="codex"):
    for program in (client, "uv"):
        if not shutil.which(program):
            raise ValueError(f"Install {program} and make it available on PATH.")
    if client == "claude":
        check = subprocess.run(
            ["claude", "mcp", "get", "skylog"],
            check=False,
            capture_output=True,
            text=True,
        )
        if check.returncode == 0:
            raise ValueError(
                "A standalone skylog MCP server is already configured in Claude Code."
            )
        if (
            check.returncode != 1
            or "No MCP server named" not in check.stdout + check.stderr
        ):
            raise ValueError("Check your Claude Code MCP settings.")
    try:
        if client == "claude":
            # Plugin servers are namespaced and invisible to "mcp get skylog".
            plugins = json.loads(
                subprocess.check_output(["claude", "plugin", "list", "--json"])
            )
            duplicate = any(
                plugin["enabled"] and plugin["id"].startswith("skylog@")
                for plugin in plugins
            )
        else:
            servers = json.loads(
                subprocess.check_output(["codex", "mcp", "list", "--json"])
            )
            duplicate = any(
                server["name"] == "skylog" and server["enabled"] for server in servers
            )
    except (
        AttributeError,
        KeyError,
        TypeError,
        json.JSONDecodeError,
        subprocess.CalledProcessError,
    ):
        raise ValueError(
            f"Check your {client} CLI installation and MCP settings."
        ) from None
    if duplicate:
        raise ValueError(
            "An existing skylog plugin or standalone server is enabled. "
            "Remove it before switching installations. No settings were changed."
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["build", "install"])
    parser.add_argument("client", nargs="?", choices=["codex", "claude-code"])
    opts = parser.parse_args()
    if opts.client and opts.action != "install":
        parser.error("Build creates packages for all clients. Omit the client name.")
    client = "claude" if opts.client == "claude-code" else "codex"
    try:
        if opts.action == "install":
            preflight(client)
        archive, market = package(desktop=opts.action == "build")
        print(archive, flush=True)
        if opts.action == "build":
            print(archive.with_suffix(".mcpb"))
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    if opts.action == "install":
        try:
            subprocess.run(
                [client, "plugin", "marketplace", "add", str(market)], check=True
            )
            subprocess.run(
                [
                    client,
                    "plugin",
                    "install" if client == "claude" else "add",
                    "skylog@skylog-local",
                ],
                check=True,
            )
        except subprocess.CalledProcessError:
            parser.error(
                "Installation stopped. Check client plugin support and any existing "
                "skylog-local marketplace. See docs/plugin.md for recovery."
            )
        print("Skylog plugin installed. Open a new session to start exploring.")


if __name__ == "__main__":
    main()
