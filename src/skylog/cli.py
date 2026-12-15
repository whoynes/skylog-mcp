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
    search.add_argument("--program", type=int, required=True)
    search.add_argument("--agent", required=True)
    search.add_argument("--detector")
    search.add_argument("--filter", dest="optical_element")
    search.add_argument("--limit", type=int, default=5)
    args = parser.parse_args(argv)
    url = os.getenv("SKYLOG_DATABASE_URL")
    if not url:
        parser.error("Set SKYLOG_DATABASE_URL first.")
    if args.command != "init" and not 1 <= args.limit <= 100:
        parser.error("Use --limit between 1 and 100.")
    if args.command == "search":
        if not args.agent.strip():
            parser.error("Supply a nonempty agent label.")
        try:
            params = roman.criteria(
                args.program,
                detector=args.detector,
                optical_element=args.optical_element,
                limit=args.limit,
            )
        except ValueError as exc:
            parser.error(str(exc))
    with psycopg.connect(url, connect_timeout=5) as conn:
        if args.command == "init":
            ledger.migrate(conn)
            output = {"initialized": True}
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
