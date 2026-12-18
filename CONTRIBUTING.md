# Contributing to Skylog

Start with the [quickstart](README.md#quickstart). The connection check reads the local ledger. The optional [live search](README.md#run-a-live-search) contacts MAST.

Small fixes can go straight to a pull request. For a new tool, archive or investigation, [open an issue](https://github.com/whoynes/skylog-mcp/issues/new/choose) first so others can check the scope, data volume and proposed evidence.

## Development

Use Python 3.11 or later and uv. CI exercises PostgreSQL 17. Rust is optional for Python changes.

```sh
uv sync --locked
uv run --locked ruff check
uv run --locked pytest -q
```

Database tests skip unless `SKYLOG_TEST_DATABASE_URL` points to a **disposable** database whose role can create and drop schemas. Never point tests at a research ledger. Each test creates and removes its own schema. Use synthetic data for automated tests. Keep live archive checks opt-in and include their transfer sizes in the PR.

For changes in [the transfer worker](crates/retrieval) use stable Rust.

```sh
cargo fmt --check
cargo clippy --locked --all-targets -- -D warnings
cargo test --locked
```

## Where to make a change

| Area | Start here |
| --- | --- |
| MCP contracts and audit | [server](src/skylog/server.py), [research tools](src/skylog/research.py), [stdio test](tests/test_protocol.py) |
| Archive, ledger and migrations | [Roman connector](src/skylog/roman.py), [ledger](src/skylog/ledger.py), [SQL](src/skylog/migrations) |
| Catalogs and pixels | [comparison](src/skylog/compare.py), [cutouts](src/skylog/cutout.py) |
| Reproducible studies | [H-001](research/h001/README.md), [research skill](src/skylog/skills/skylog-research/SKILL.md) |
| Third-party routines | [source inventory](src/skylog/upstream/NOTICE.md), [file checks](src/skylog/source_review.py) |

Keep MCP inputs bounded. Preserve existing tool names and return shapes. Add an idempotent numbered migration for schema changes. For a new download, document the host, byte limit, cache lifetime and behavior on partial failure. See [security](SECURITY.md).

## Scientific contributions

Give each study a question, falsifiable prediction, input manifest and executable method. Specify units, masks, reference sample and exclusion rules. Separate the discovery sample from follow-up visits. Report negative results and sensitivity to plausible cuts. A second analysis of the same observation checks the method without adding an independent observation.

Commit small derived summaries and instructions. Keep raw detector files, private notes, client configs and credentials out of Git. Cite upstream datasets and include licenses for redistributed routines. Do not present an exploratory candidate as a confirmed discovery.

## Review

Submit a focused branch with a summary, verification commands and known limitations. Call out changes to transfer costs, permissions or stored data. Be respectful, credit prior work, and keep discussion focused on evidence and code. Contributions to Skylog's original code use the [MIT license](LICENSE).

## Keeping public issues useful

Search existing issues and pull requests before filing. Choose **Bug**, **Feature**, or **Research**. A good report describes one observable problem, the smallest example that shows it and how someone else can verify the result. For a proposed change, name the surfaces it touches, the scope it excludes, dependencies, likely failures and any migration or rollback needs. Keep follow-ups separate from the original acceptance criteria.

For a science issue, identify the public observation or synthetic fixture, calibration, units, selection and denominator. Name a result that could disprove the interpretation. Never paste private notes, full terminal logs, secrets, database URLs or personal file paths. Report security concerns privately via [SECURITY.md](SECURITY.md).

Link related work by number in a pull request. Use closing keywords only for issues the change fully resolves. For a PR stacked on another branch, list the prerequisite and retarget after it lands. Record commands, the disposable database used, platform coverage, live archive access and anything unverified. Include image credits and alt text with gallery changes.

## Packaging review

Build from a clean checkout and check the packaged runtime against the inventory in `plugin/files.txt`.

```sh
uv build
uv run --locked python scripts/check_release.py
uv run --locked --no-dev skylog plugin build
```

Review the wheel, source archive and plugin ZIP for private data and unexpected files. Update the inventory for each public runtime file. Keep the package, plugin, citation and lockfile versions consistent. Verify the [offline demo](docs/studies.md), standalone setup and plugin packaging from an extracted source ZIP. Do not run an install against someone else's Codex profile.
