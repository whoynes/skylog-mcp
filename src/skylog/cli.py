"""Skylog commands for managed installations and operator-configured databases."""

import argparse
import json
import os
import sys
from pathlib import Path

from . import roman

MANAGED = {
    "setup": "Start the local ledger, check the server and show connection settings",
    "connect": "Show connection settings for your local MCP client",
    "status": "Check the local server and ledger without starting containers",
    "serve": "Run the managed MCP server over stdio",
    "stage": "Download the oldest queued catalog to the managed cache",
    "stop": "Stop the managed database and retain your work",
}


def managed(args):
    # Use the scripts belonging to this installation. Never execute code from
    # an unrelated current directory when invoked from a standalone wheel.
    module = Path(__file__).resolve()
    root = module.parents[2]
    desktop = getattr(args, "desktop", False)
    if args.command == "plugin":
        name, options = "plugin", [args.action]
    else:
        name = "local"
        options = ["--desktop"] if desktop else []
        options.extend(
            {"connect": ["config"], "stage": ["cli", "work-once"]}.get(
                args.command, [args.command]
            )
        )
    script = root / "scripts" / f"{name}.py"
    if (
        module != root / "src/skylog/cli.py"
        or not script.is_file()
        or script.resolve() != script
    ):
        command = "plugin " + args.action if name == "plugin" else args.command
        raise SystemExit(
            "This command needs the Skylog source folder. Extract the source ZIP "
            "and run 'uv run --locked --no-dev skylog "
            f"{command}{' --desktop' if desktop else ''}' there."
        )
    os.execv(sys.executable, [sys.executable, str(script), *options])


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] == "science":
        from .study_cli import main as study_main

        return study_main(argv[1:])
    parser = argparse.ArgumentParser(prog="skylog")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, help_text in MANAGED.items():
        command = commands.add_parser(name, help=help_text)
        if name != "connect":
            command.add_argument(
                "--desktop", action="store_true", help="Use the plugin ledger"
            )
    plugin = commands.add_parser("plugin", help="Build or install the Codex plugin")
    plugin.add_argument("action", choices=["build", "install"])
    commands.add_parser("science", help="Manage local research studies")
    commands.add_parser("init", help="Install the PostgreSQL schema")
    history = commands.add_parser("history", help="Show recent logged searches")
    history.add_argument("--limit", type=int, default=5)
    search = commands.add_parser(
        "search", help="Search MAST and record a successful response"
    )
    search.add_argument("--program", type=int)
    search.add_argument("--ra", type=float)
    search.add_argument("--dec", type=float)
    search.add_argument("--radius-arcmin", type=float)
    search.add_argument("--visit-after", help="UTC visit start after YYYY-MM-DD")
    search.add_argument("--agent", required=True)
    search.add_argument(
        "--dataset-category", choices=("detector", "skycell"), default="detector"
    )
    search.add_argument("--offset", type=int, default=0, help="Skip this many matches")
    search.add_argument("--detector")
    search.add_argument("--filter", dest="optical_element")
    search.add_argument("--limit", type=int, default=5)
    commands.add_parser(
        "work-once", help="Stage at most one queued Roman source catalog"
    )
    batch = commands.add_parser(
        "work-batch", help="Stage up to eight catalogs through Tokio"
    )
    batch.add_argument("--parallel", type=int, default=2, choices=range(1, 9))
    preview = commands.add_parser(
        "preview", help="Save a known Roman observation's PNG preview"
    )
    preview.add_argument("file_set")
    preview.add_argument("destination")
    preview.add_argument("--agent", required=True)
    retry = commands.add_parser("retry", help="Requeue a failed retrieval")
    retry.add_argument("job_id", type=int)
    export = commands.add_parser(
        "export", help="Export collected metadata to a local Parquet file"
    )
    export.add_argument("path")
    args = parser.parse_args(argv)
    if args.command in MANAGED or args.command == "plugin":
        return managed(args)

    import psycopg

    from . import ledger

    url = os.getenv("SKYLOG_DATABASE_URL")
    if not url:
        parser.error("Set SKYLOG_DATABASE_URL first.")
    if args.command in ("history", "search") and not 1 <= args.limit <= 100:
        parser.error("Use --limit between 1 and 100.")
    if args.command == "search":
        if not args.agent.strip():
            parser.error("Supply a nonempty agent label.")
        try:
            params = roman.criteria(
                args.program,
                detector=args.detector,
                dataset_category=args.dataset_category,
                offset=args.offset,
                ra=args.ra,
                dec=args.dec,
                radius_arcmin=args.radius_arcmin,
                visit_after=args.visit_after,
                optical_element=args.optical_element,
                limit=args.limit,
            )
        except ValueError as exc:
            parser.error(str(exc))
    with psycopg.connect(url, connect_timeout=5, autocommit=True) as conn:
        if args.command == "init":
            ledger.migrate(conn)
            output = {"initialized": True}
        elif args.command == "work-once":
            from .worker import run_once

            output = run_once(conn)
        elif args.command == "work-batch":
            from .tokio_worker import run_batch

            output = run_batch(conn, parallel=args.parallel)
        elif args.command == "preview":
            from .preview import fetch_preview

            output = fetch_preview(
                conn,
                file_set=args.file_set,
                destination=Path(args.destination),
                agent=args.agent,
            )
        elif args.command == "retry":
            from .retrieval import retry

            retry(conn, job_id=args.job_id)
            output = {"queued": args.job_id}
        elif args.command == "export":
            from .analytics import export_parquet

            path = Path(args.path).resolve()
            if path.exists():
                parser.error("Choose a new file for export")
            export_parquet(ledger.latest(conn), path)
            output = {"path": str(path)}
        elif args.command == "history":
            output = ledger.history(conn, limit=args.limit)
        else:
            rows = roman.search(params)
            request = ledger.record_search(
                conn,
                agent=args.agent.strip(),
                criteria={"mission": "roman_wfi", **params},
                results=rows,
            )
            output = {"request_id": request, "results": rows}
    print(json.dumps(output, indent=2, allow_nan=False))
