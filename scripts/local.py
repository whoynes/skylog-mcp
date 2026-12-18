"""Manage one local Skylog installation. Only setup starts containers."""

import argparse
import json
import os
import secrets
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]


def state_dir(desktop):
    if desktop:
        return Path.home() / ".local" / "share" / "skylog" / "desktop"
    return ROOT / ".skylog" / "quickstart"


def setup_command(home):
    suffix = " --desktop" if home == state_dir(True) else ""
    return f"uv run --locked --no-dev skylog setup{suffix}"


def password(home, create):
    key = home / "password"
    if create:
        home.mkdir(parents=True, exist_ok=True, mode=0o700)
        try:
            with os.fdopen(
                os.open(key, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w"
            ) as f:
                f.write(secrets.token_hex(24))
        except FileExistsError:
            pass
    if not key.exists():
        raise SystemExit(f"Run '{setup_command(home)}' first.")
    return key.read_text().strip()


def compose(home, secret, *args, capture=False):
    # Keep the Compose project unique to this local installation.
    cmd = [
        "docker",
        "compose",
        "-f",
        str(ROOT / "compose.yaml"),
        "-p",
        "skylog-" + (home / "id").read_text().strip(),
        *args,
    ]
    try:
        return subprocess.run(
            cmd,
            check=True,
            env={**os.environ, "SKYLOG_LOCAL_PASSWORD": secret},
            stdout=subprocess.PIPE if capture else sys.stderr,
            text=True,
        ).stdout
    except (FileNotFoundError, subprocess.CalledProcessError):
        raise SystemExit(
            f"Start Docker with Compose v2 and rerun '{setup_command(home)}'."
        ) from None


def verify(desktop):
    # Probe a fresh stdio session using exactly the local service entry point.
    check = Path(__file__).resolve().with_name("check_local.py")
    command = [sys.executable, str(check), "--quiet"]
    if desktop:
        command.append("--desktop")
    try:
        result = subprocess.run(command, timeout=60, check=False)
    except subprocess.TimeoutExpired:
        raise SystemExit(
            "Connection timed out. Check Docker and try status again."
        ) from None
    if result.returncode:
        raise SystemExit(result.returncode)


def config():
    command, script = sys.executable, str(Path(__file__).resolve())
    args = [script, "serve"]
    print("Codex TOML\n")
    print(
        f"[mcp_servers.skylog]\ncommand = {json.dumps(command, ensure_ascii=False)}\nargs = {json.dumps(args, ensure_ascii=False)}\nstartup_timeout_sec = 30\ntool_timeout_sec = 180"
    )
    print("\nMCP client JSON\n")
    print(
        json.dumps(
            {"mcpServers": {"skylog": {"command": command, "args": args}}}, indent=2
        )
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--desktop",
        action="store_true",
        help="Use the persistent desktop plugin ledger",
    )
    parser.add_argument(
        "action", choices=["setup", "config", "status", "stop", "serve", "cli"]
    )
    parser.add_argument("args", nargs=argparse.REMAINDER)
    opts = parser.parse_args()
    home = state_dir(opts.desktop)
    if opts.action == "config":
        if opts.desktop:
            parser.error("The desktop plugin supplies its own MCP configuration.")
        config()
        return
    setup = opts.action == "setup"
    if any(p.is_symlink() for p in (home, home / "id", home / "password")):
        raise SystemExit(
            "Linked local settings are unsafe. Restore the original settings folder."
        )
    settings = (home / "id", home / "password")
    if any(p.exists() for p in settings) and not all(
        p.is_file() and p.read_text().strip() for p in settings
    ):
        raise SystemExit(
            "Local settings are incomplete. Restore both the id and password "
            "files for this ledger from the same backup before continuing."
        )
    secret = password(home, setup)
    if opts.action == "status":
        verify(opts.desktop)
        return
    if setup:
        try:
            with (home / "id").open("x") as f:
                f.write(secrets.token_hex(6))
        except FileExistsError:
            pass
        compose(home, secret, "up", "-d", "--wait", "--wait-timeout", "90", "db")
    if opts.action == "stop":
        compose(home, secret, "stop", "db")
        print("Skylog stopped. Your ledger and cache are preserved.")
        return
    addr = compose(home, secret, "port", "db", "5432", capture=True).strip()
    host, _, port = addr.rpartition(":")
    if host != "127.0.0.1" or not port.isdecimal() or not 1 <= int(port) <= 65535:
        raise SystemExit(
            f"Expected a local PostgreSQL port. Rerun '{setup_command(home)}'."
        )
    os.environ["SKYLOG_DATABASE_URL"] = (
        f"postgresql://skylog:{quote(secret, safe='')}@127.0.0.1:{port}/skylog"
    )
    os.environ["SKYLOG_CACHE_DIR"] = str(home / "cache")
    os.environ.setdefault("SKYLOG_STUDIES_DIR", str(home / "studies"))
    os.environ.pop("SKYLOG_S3_BUCKET", None)
    if opts.action == "serve":
        from skylog.server import main as serve

        os.environ.setdefault("SKYLOG_AGENT", "observer")
        serve()
        return
    if setup:
        import psycopg

        from skylog import ledger

        try:
            with psycopg.connect(
                os.environ["SKYLOG_DATABASE_URL"], connect_timeout=5, autocommit=True
            ) as db:
                ledger.migrate(db)
        except psycopg.Error:
            raise SystemExit(
                "Skylog could not initialize PostgreSQL. Check Docker and the "
                "saved ledger settings. Keep your existing password and volume."
            ) from None
        verify(opts.desktop)
        if not opts.desktop:
            print(
                "Use one of these configurations in your MCP client, then restart it."
            )
            config()
    else:
        from skylog.cli import main as cli

        cli(opts.args)


if __name__ == "__main__":
    main()
