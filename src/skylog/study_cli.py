"""Operator interface. Only a local user can register source files."""

import argparse
import json
import tempfile
from pathlib import Path

from . import studies


def main(argv):
    parser = argparse.ArgumentParser(prog="skylog science")
    actions = parser.add_subparsers(dest="action", required=True)
    sub = {
        name: actions.add_parser(name, help=help_text)
        for name, help_text in (
            ("demo", "Generate and analyze a synthetic sky field without a database"),
            ("register", "Approve a fixed crop of local calibrated FITS images"),
            ("list", "List approved datasets and saved runs"),
            ("plan", "Review processing and storage for an approved dataset"),
            ("run", "Analyze an approved dataset offline"),
            ("show", "Locate the record and products of a previous run"),
        )
    }
    for action in sub.values():
        action.add_argument(
            "--desktop", action="store_true", help="Use the plugin study folder"
        )
    for name in ("register", "plan", "run"):
        sub[name].add_argument("dataset_id")
    sub["show"].add_argument("run_id")
    sub["demo"].add_argument(
        "--arc",
        action="store_true",
        help="Compare a curved filament and a straight streak",
    )
    reg = sub["register"]
    reg.add_argument("--image", action="append", metavar="FILTER=FILE", required=True)
    reg.add_argument("--ra", type=float, required=True, help="ICRS degrees")
    reg.add_argument("--dec", type=float, required=True, help="ICRS degrees")
    reg.add_argument(
        "--width", type=float, required=True, help="Square field in arcseconds"
    )
    reg.add_argument("--objective", default="")
    reg.add_argument("--parent", help="Run ID of the previous study")
    opts = parser.parse_args(argv)
    try:
        root = studies.configured_root(opts.desktop)
        if opts.action == "list":
            result = studies.inventory(root)
        elif opts.action == "show":
            result = studies.status(root, opts.run_id)
        elif opts.action == "register":
            files = {}
            for arg in opts.image:
                key, sep, path = arg.partition("=")
                if not sep or not path or key.upper() in files:
                    parser.error("Use one --image FILTER=FILE for each distinct band.")
                files[key.upper()] = Path(path).expanduser()
            result = studies.register(
                root,
                opts.dataset_id,
                files,
                {"ra_deg": opts.ra, "dec_deg": opts.dec, "width_arcsec": opts.width},
                objective=opts.objective,
                parent_run_id=opts.parent,
            )
        else:
            if opts.action == "demo":
                from .science import ARC_REQUEST, DEMO_REQUEST, arc_demo, demo

                opts.dataset_id = "synthetic-arc" if opts.arc else "synthetic-demo"
                generate, request = (
                    (arc_demo, ARC_REQUEST) if opts.arc else (demo, DEMO_REQUEST)
                )
                if not (root / "datasets" / opts.dataset_id).exists():
                    with tempfile.TemporaryDirectory() as tmp:
                        studies.register(
                            root,
                            opts.dataset_id,
                            generate(Path(tmp)),
                            request,
                            objective="Practice on a synthetic field",
                        )
            result = studies.prepare(root, opts.dataset_id)
            if opts.action == "demo" and not result["analysis"]["synthetic"]:
                parser.error("The demo name is already used by another dataset.")
            if opts.action != "plan":
                result = studies.execute(root, opts.dataset_id, result["plan_sha256"])
        if "run_id" in result:
            result["directory"] = str(root / "runs" / result["run_id"])
        print(json.dumps(result, indent=2, allow_nan=False))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
