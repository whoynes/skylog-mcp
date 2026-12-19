# Working on Skylog

- Read [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md) before changing data access.
- Keep the Python stdio server focused on Roman observations. Use the bundled skill for research guidance and coordination with optional external tools.
- Run `uv run --locked ruff check` and `uv run --locked pytest -q`. Use temporary cache and study directories for tests. Keep live archive access opt-in.
- Keep stdio stdout reserved for MCP messages. Update the README tool table and protocol tests when changing tools. Preserve source pins, checksums and third-party license files.
- For scientific investigations use the [research skill](src/skylog/plugin/skills/skylog-research/SKILL.md). Record contrary evidence and missing controls. Keep work from parallel investigations separate.
