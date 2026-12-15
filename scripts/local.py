"""Run a private development ledger. Only setup starts containers."""

import argparse
import json
import os
import secrets
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOME = ROOT / ".skylog" / "quickstart"
KEY = HOME / "password"


def password(create):
    if create:
        HOME.mkdir(parents=True, exist_ok=True, mode=0o700)
        try:
            with os.fdopen(
                os.open(KEY, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w"
            ) as f:
                f.write(secrets.token_hex(24))
        except FileExistsError:
            pass
    if not KEY.exists():
        raise SystemExit("Run uv run --locked python scripts/local.py setup first.")
    return KEY.read_text().strip()


def compose(secret, *args, capture=False):
    # Keep the Compose project unique to this local installation.
    cmd = [
        "docker",
        "compose",
        "-f",
        str(ROOT / "compose.yaml"),
        "-p",
        "skylog-" + (HOME / "id").read_text().strip(),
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
        raise SystemExit(
            "Check Docker Compose v2 and rerun scripts/local.py setup."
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
    parser.add_argument("action", choices=["setup", "config", "stop", "serve", "cli"])
    parser.add_argument("args", nargs=argparse.REMAINDER)
    opts = parser.parse_args()
    if opts.action == "config":
        config()
        return
    setup = opts.action == "setup"
    secret = password(setup)
    if setup:
        try:
            with (HOME / "id").open("x") as f:
                f.write(secrets.token_hex(6))
        except FileExistsError:
            pass
        compose(secret, "up", "-d", "--wait", "--wait-timeout", "90", "db")
    if opts.action == "stop":
        compose(secret, "stop", "db")
        return
    addr = compose(secret, "port", "db", "5432", capture=True).strip()
    host, _, port = addr.rpartition(":")
    if host != "127.0.0.1" or not port.isdecimal():
        raise SystemExit("Expected a loopback PostgreSQL port. Rerun setup.")
    os.environ["SKYLOG_DATABASE_URL"] = (
        f"postgresql://skylog:{secret}@127.0.0.1:{port}/skylog"
    )
    os.environ["SKYLOG_CACHE_DIR"] = str(HOME / "cache")
    os.environ.pop("SKYLOG_S3_BUCKET", None)
    if opts.action == "serve":
        from skylog.server import main as serve

        os.environ.setdefault("SKYLOG_AGENT", "observer")
        serve()
        return
    from skylog.cli import main as cli

    if setup:
        cli(["init"])
        config()
    else:
        cli(opts.args)


if __name__ == "__main__":
    main()
