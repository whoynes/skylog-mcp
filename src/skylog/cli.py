"""Skylog's first interface is a local command line."""

import argparse
import json
import os

import psycopg

from . import ledger, roman


def main(argv=None):
    parser = argparse.ArgumentParser(prog="skylog")
    commands = parser.add_subparsers(dest="command", required=True)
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
            from pathlib import Path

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
            from pathlib import Path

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
