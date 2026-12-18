# Get Skylog working again

Run commands in your original Skylog source folder. Use `uv run --locked --no-dev skylog status` for a standalone connection, or append `--desktop` for the Codex plugin. Status opens one local MCP session, checks the ledger and records a read audit event. It leaves the download queue untouched.

| Symptom | What to do |
| --- | --- |
| The terminal cannot find uv or Docker | Follow the [installation guide](installation.md), reopen the terminal and start Docker. Check that `docker compose version` works. |
| The command needs a source folder | Extract the complete source ZIP. Look for `pyproject.toml`, `scripts/`, `plugin/` and `compose.yaml` together. Use the documented `uv run` invocation there. |
| The database is stopped | Repeat `uv run --locked --no-dev skylog setup`, adding `--desktop` for the plugin. Retry after Docker finishes starting. |
| Setup reports incomplete settings | Restore the original pair of `id` and `password` files from the backup corresponding to your Docker volume. Keep the volume intact. |
| Standalone setup succeeds but the assistant cannot connect | Reprint the settings with `uv run --locked --no-dev skylog connect`. Verify the absolute paths, check that the desktop client can find Docker and restart it. |
| Docker works only in your terminal | Use the same local Docker context and Compose configuration in your assistant. Check any custom `DOCKER_CONFIG`, `DOCKER_CONTEXT` or `SKYLOG_STUDIES_DIR` settings. Keep secrets out of client configuration. |
| Codex already has a Skylog connection | Keep it to retain access to its history. For an intentional switch, back up your data and disable the standalone entry before installing the plugin. |
| Plugin installation stops partway through | Run `codex plugin --help` to verify CLI support. Inspect `codex plugin list --marketplace skylog-local`. Setup may have completed before registration. Check the desktop ledger separately. |
| The marketplace contains unexpected files | Inspect the generated directory under `dist/`. Move the affected output aside before rebuilding. Never put private data or settings in that directory. |
| The ledger looks empty | Check the original source folder and the desktop flag. Each standalone source folder gets its own ledger. The plugin uses a separate shared desktop ledger. |
| Search works but no pixels appear | Check the staged catalog, detector file set and source labels. Set a 180-second tool timeout if available. See the [cutout example](bulge.md). |

When reporting a problem, include the command and a short description of the failure. Omit your password, connection strings, local settings, database exports and private notes. [Security guidance](../SECURITY.md)
