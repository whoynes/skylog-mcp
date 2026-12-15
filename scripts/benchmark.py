#!/usr/bin/env python3
"""Benchmark the Python and Rust catalog downloaders on a local HTTP server.

The benchmark deliberately uses a child process for each implementation.  That
makes ``ru_maxrss`` from ``wait4`` describe the downloader rather than this
driver (and also keeps each run's storage directory independent).
"""

from __future__ import annotations

import argparse
import hashlib
import http.server
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import median

import requests

PAYLOAD = b"Skylog synthetic Roman catalog\n"


class CatalogHandler(http.server.BaseHTTPRequestHandler):
    payload: bytes = b""
    delay: float = 0.002

    def do_GET(self):
        if self.path != "/catalog":
            self.send_error(404)
            return
        time.sleep(self.delay)
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Length", str(len(self.payload)))
        self.end_headers()
        self.wfile.write(self.payload)

    def log_message(self, *_args):
        pass


def _payload(size: int) -> bytes:
    if size < 0:
        raise ValueError("size must be non-negative")
    repeats, remainder = divmod(size, len(PAYLOAD))
    return PAYLOAD * repeats + PAYLOAD[:remainder]


def _rss_bytes(rusage) -> int:
    # Linux reports KiB; macOS reports bytes.
    return int(rusage.ru_maxrss * (1 if sys.platform == "darwin" else 1024))


def _python_download(url: str, root: Path, size: int) -> dict[str, str | int]:
    from skylog.storage import store

    with requests.get(url, stream=True, timeout=30) as response:
        response.raise_for_status()
        return store(
            response.iter_content(chunk_size=256 * 1024),
            root=root,
            expected_size=size,
            max_bytes=size,
        )


def _python_worker(
    url: str, root: Path, size: int, count: int, concurrency: int
) -> int:
    root.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        results = list(
            pool.map(lambda _: _python_download(url, root, size), range(count))
        )
    print(json.dumps({"results": results}, separators=(",", ":")), flush=True)
    return 0


def _run_child(command: list[str], output_dir: Path) -> dict[str, int | str]:
    stdout_path = output_dir / "stdout"
    stderr_path = output_dir / "stderr"
    started = time.perf_counter()
    with stdout_path.open("wb") as stdout, stderr_path.open("wb") as stderr:
        child = subprocess.Popen(command, stdout=stdout, stderr=stderr)
        _, status, usage = os.wait4(child.pid, 0)
    elapsed = time.perf_counter() - started
    result: dict[str, int | str] = {
        "elapsed_seconds": elapsed,
        "peak_rss_bytes": _rss_bytes(usage),
        "exit_code": os.waitstatus_to_exitcode(status),
    }
    result["stdout"] = stdout_path.read_text(errors="replace")
    result["stderr"] = stderr_path.read_text(errors="replace")[-2000:]
    return result


def _verify(root: Path, expected: bytes) -> dict[str, str | int | bool]:
    digest = hashlib.sha256(expected).hexdigest()
    path = root / "sha256" / digest
    actual = path.read_bytes() if path.is_file() else b""
    return {
        "valid": actual == expected,
        "size": len(actual),
        "sha256": hashlib.sha256(actual).hexdigest(),
        "expected_sha256": digest,
    }


def _check_run(
    run: dict[str, int | str], root: Path, expected: bytes, count: int, rust: bool
) -> None:
    if run["exit_code"] != 0:
        raise RuntimeError(f"child failed ({run['exit_code']}): {run['stderr']}")
    digest = hashlib.sha256(expected).hexdigest()
    if rust:
        digests = [
            line.strip() for line in str(run["stdout"]).splitlines() if line.strip()
        ]
        if len(digests) != count or any(value != digest for value in digests):
            raise RuntimeError(
                f"Rust returned {len(digests)} invalid digests (expected {count})"
            )
    else:
        try:
            output = json.loads(str(run["stdout"]))
            results = output["results"]
        except (json.JSONDecodeError, KeyError, TypeError) as error:
            raise RuntimeError(
                f"invalid Python worker output: {run['stdout']!r}"
            ) from error
        if len(results) != count or any(
            item.get("sha256") != digest or item.get("size") != len(expected)
            for item in results
        ):
            raise RuntimeError("Python returned incomplete or invalid transfer results")
    verification = _verify(root, expected)
    if not verification["valid"]:
        raise RuntimeError(f"stored bytes failed verification: {verification}")


def _summary(trials: list[dict], size: int, count: int) -> dict:
    elapsed = [float(trial["elapsed_seconds"]) for trial in trials]
    rss = [int(trial["peak_rss_bytes"]) for trial in trials]
    elapsed_median = float(median(elapsed))
    return {
        "trials": trials,
        "median_elapsed_seconds": elapsed_median,
        "median_peak_rss_bytes": int(median(rss)),
        "median_throughput_mib_per_second": (size * count / (1024 * 1024))
        / elapsed_median,
    }


def _benchmark(args: argparse.Namespace) -> dict:
    payload = _payload(args.size)
    CatalogHandler.payload = payload
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), CatalogHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    url = f"http://127.0.0.1:{server.server_port}/catalog"
    try:
        cases = []
        for concurrency in args.concurrency:
            case: dict = {"concurrency": concurrency}
            python_trials, rust_trials = [], []
            for _ in range(args.trials):
                with tempfile.TemporaryDirectory(prefix="skylog-python-") as temp:
                    root = Path(temp)
                    command = [
                        sys.executable,
                        str(Path(__file__).resolve()),
                        "--python-worker",
                        url,
                        str(root),
                        str(args.size),
                        str(args.count),
                        str(concurrency),
                    ]
                    run = _run_child(command, root)
                    _check_run(run, root, payload, args.count, rust=False)
                    run.pop("stdout", None)
                    run.pop("stderr", None)
                    python_trials.append(run)
                with tempfile.TemporaryDirectory(prefix="skylog-rust-") as temp:
                    root = Path(temp)
                    command = [
                        str(Path(args.rust_bin).resolve()),
                        "bench",
                        url,
                        str(root),
                        str(args.size),
                        str(args.count),
                        str(concurrency),
                    ]
                    run = _run_child(command, root)
                    _check_run(run, root, payload, args.count, rust=True)
                    run.pop("stdout", None)
                    run.pop("stderr", None)
                    rust_trials.append(run)
            case["python"] = _summary(python_trials, args.size, args.count)
            case["rust"] = _summary(rust_trials, args.size, args.count)
            cases.append(case)
        return {
            "url": url,
            "size": args.size,
            "count": args.count,
            "sha256": hashlib.sha256(payload).hexdigest(),
            "results": cases,
        }
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rust-bin", default="target/release/skylog-retrieve")
    parser.add_argument("--size", type=int, default=1024 * 1024)
    parser.add_argument("--count", type=int, default=8)
    parser.add_argument("--concurrency", type=int, nargs="+", default=[1, 4])
    parser.add_argument("--trials", type=int, default=3)
    parser.add_argument(
        "--python-worker",
        nargs=5,
        metavar=("URL", "ROOT", "SIZE", "COUNT", "CONCURRENCY"),
    )
    args = parser.parse_args(argv)
    if args.python_worker:
        url, root, size, count, concurrency = args.python_worker
        return _python_worker(url, Path(root), int(size), int(count), int(concurrency))
    if (
        args.size < 1
        or args.count < 1
        or args.trials < 1
        or any(value < 1 for value in args.concurrency)
    ):
        parser.error("size, count, trials, and concurrency must be positive")
    print(json.dumps(_benchmark(args), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
