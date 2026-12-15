# Transfer benchmark

The Python MCP server and its six tools stay in place. At four concurrent
transfers the Tokio downloader used about 68% less peak resident memory in this
test. Its median throughput was lower. Keep it opt-in for memory-constrained
local batches. This test does not measure the MCP server or justify replacing it.

## Results

Apple Silicon, macOS, Python 3.13, Rust 1.100.1 release build. Five cold child
processes per case, eight 8,605,223-byte transfers each. Values are medians.
[Raw trials](transfer-results.json)

| Downloader | Concurrency | Seconds | Peak RSS (MiB) | MiB/s |
| --- | ---: | ---: | ---: | ---: |
| Python | 1 | 0.832 | 50.5 | 78.9 |
| Tokio | 1 | 1.382 | 12.5 | 47.5 |
| Python | 4 | 0.659 | 56.0 | 99.6 |
| Tokio | 4 | 0.835 | 17.8 | 78.6 |

## Reproduce

```sh
uv sync --locked
cargo build --release --locked
uv run python scripts/benchmark.py --size 8605223 --trials 5
```

A threaded loopback HTTP server returns identical synthetic bytes with a 2 ms
delay. Each run has a fresh temporary cache. The benchmark checks the number of
digests, their values and the final stored bytes. Identical content exercises
cache reuse and concurrent writes. Time includes child startup, imports, hashing
and file writes. Peak RSS comes from wait4 for each downloader process. It
excludes the server, the Python orchestrator and PostgreSQL. The Python baseline
uses threaded requests and the existing storage function. The previous queue
worker is serial. Real network, archive discovery, database and S3 performance
can differ. No production bandwidth projection should be made from these trials.
