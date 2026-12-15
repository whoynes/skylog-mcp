# Working on Skylog

- Read [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md) before changing data access.
- Python owns MCP, ledger transactions and science analysis. The optional Rust worker handles local batch transfers. Keep both worker paths compatible with the same staged job records.
- Run `uv run --locked ruff check` and `uv run --locked pytest -q`. State whether database tests ran. Use a disposable test database. Run Rust checks from the contributing guide when changing the worker.
- Keep stdio stdout reserved for MCP messages. Update the README tool table and protocol tests when changing tools. Preserve source pins, checksums and third-party license files.
- For scientific investigations use the [research skill](src/skylog/skills/skylog-research/SKILL.md). Record contrary evidence and missing controls. Keep work from parallel investigations separate.
