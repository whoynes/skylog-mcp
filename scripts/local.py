"""Run a private development ledger. Only setup starts containers."""

import argparse
import json
import os
import secrets
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def state_dir(desktop):
    if desktop:
        return Path.home() / ".local" / "share" / "skylog" / "desktop"
    return ROOT / ".skylog" / "quickstart"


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
        flag = "--desktop " if home == state_dir(True) else ""
        raise SystemExit(
            f"Run uv run --locked python scripts/local.py {flag}setup first."
        )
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
    except (FileNotFoundError, subprocess.CalledProcessError) as exc:
        flag = "--desktop " if home == state_dir(True) else ""
        raise SystemExit(
            f"Check Docker Compose v2 and rerun scripts/local.py {flag}setup."
        ) from exc


def config():
    command, script = sys.executable, str(Path(__file__).resolve())
    args = [script, "serve"]
    print("Codex TOML\n")
    print(
        f"[mcp_servers.skylog]\ncommand = {json.dumps(command)}\nargs = {json.dumps(args)}\nstartup_timeout_sec = 30\ntool_timeout_sec = 180"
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
    parser.add_argument("action", choices=["setup", "config", "stop", "serve", "cli"])
    parser.add_argument("args", nargs=argparse.REMAINDER)
    opts = parser.parse_args()
    home = state_dir(opts.desktop)
    if opts.action == "config":
        if opts.desktop:
            parser.error("The desktop plugin supplies its own MCP configuration.")
        config()
        return
    setup = opts.action == "setup"
    secret = password(home, setup)
    if setup:
        try:
            with (home / "id").open("x") as f:
                f.write(secrets.token_hex(6))
        except FileExistsError:
            pass
        compose(home, secret, "up", "-d", "--wait", "--wait-timeout", "90", "db")
    if opts.action == "stop":
        compose(home, secret, "stop", "db")
        return
    addr = compose(home, secret, "port", "db", "5432", capture=True).strip()
    host, _, port = addr.rpartition(":")
    if host != "127.0.0.1" or not port.isdecimal():
        raise SystemExit("Expected a loopback PostgreSQL port. Rerun setup.")
    os.environ["SKYLOG_DATABASE_URL"] = (
        f"postgresql://skylog:{secret}@127.0.0.1:{port}/skylog"
    )
    os.environ["SKYLOG_CACHE_DIR"] = str(home / "cache")
    os.environ.pop("SKYLOG_S3_BUCKET", None)
    if opts.action == "serve":
        from skylog.server import main as serve

        os.environ.setdefault("SKYLOG_AGENT", "observer")
        serve()
        return
    from skylog.cli import main as cli

    if setup:
        cli(["init"])
        if not opts.desktop:
            config()
    else:
        cli(opts.args)


if __name__ == "__main__":
    main()
