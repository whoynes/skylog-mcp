"""Local utilities for the Skylog plugin, product cache and approved FITS studies."""

import argparse
import json
import os
import sys
from pathlib import Path


def _plugin(action, client):
    command = [action]
    if client:
        command.append(client)
    # Only execute a script from our own source tree, never the caller's directory.
    module = Path(__file__).resolve()
    root = module.parents[2]
    script = root / "scripts/plugin.py"
    if (
        module != root / "src/skylog/cli.py"
        or not script.is_file()
        or script.resolve() != script
    ):
        raise SystemExit(
            "This command needs the Skylog source folder. Extract the source ZIP "
            f"and run 'uv run --locked --no-dev skylog plugin {' '.join(command)}' there."
        )
    os.execv(sys.executable, [sys.executable, str(script), *command])


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] == "science":
        from .study_cli import main as study_main

        return study_main(argv[1:])
    parser = argparse.ArgumentParser(
        prog="skylog",
        description="Run skylog-mcp from your MCP client to explore Roman observations.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    plugin = commands.add_parser(
        "plugin", help="Build client packages or install a local plugin"
    )
    plugin.add_argument("action", choices=["build", "install"])
    plugin.add_argument(
        "client",
        nargs="?",
        choices=["codex", "claude-code"],
        help="Install target (default codex)",
    )
    commands.add_parser(
        "science", help="Try a demo or manage approved local FITS studies"
    )
    clear = commands.add_parser(
        "clear-cache",
        help="Remove cached Roman products after all clients have stopped",
    )
    clear.add_argument("--confirm", action="store_true", required=True)
    args = parser.parse_args(argv)
    if args.command == "plugin":
        return _plugin(args.action, args.client)
    if args.command == "clear-cache":
        from .local_cache import Cache, LocalCacheError

        try:
            print(json.dumps(Cache().clear()))
        except LocalCacheError as error:
            parser.error(str(error))
