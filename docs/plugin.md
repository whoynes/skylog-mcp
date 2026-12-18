# Skylog for Codex

The local plugin brings the Skylog research skill and MCP server into Codex. You install it from a trusted source folder on your computer. It has no public directory listing or hosted endpoint.

**Already connected?** The plugin and standalone server both register as `skylog`. They keep separate ledgers. Keep your existing connection to use its history. Installation stops if Codex already has an enabled standalone Skylog server. It leaves that connection in place.

## Install

1. Install [uv](https://docs.astral.sh/uv/getting-started/installation/), [Docker with Compose v2](https://docs.docker.com/compose/install/) and a [Codex CLI](https://developers.openai.com/codex/cli/) that supports `codex plugin add`. Start Docker. Your desktop app must be able to find both `uv` and `docker` on PATH.
2. From the [repository](https://github.com/whoynes/skylog-mcp), choose **Code → Download ZIP** and extract it to a permanent location, or use a trusted checkout. The ZIP route works without Git.
3. Open a terminal in the folder containing `pyproject.toml` and run

```sh
uv run --locked --no-dev skylog plugin install
```

The installer builds a local marketplace, starts PostgreSQL 17 on a random loopback port, checks that the ledger is readable and adds `skylog@skylog-local` to the current Codex profile. Keep the source directory and its generated marketplace in place. Initial setup and first launch need internet access.

Open a new session and ask

> Use Skylog to search Roman program 1054, WFI01, F146. Show two exposures with their guide modes, durations and search ID. Leave the download queue untouched.

For the installed plugin list, run `codex plugin list --marketplace skylog-local`. See the [Codex plugin guide](https://developers.openai.com/plugins/build/plugins) for local marketplace details.

## Data and lifecycle

All projects using the plugin under the same OS account share **one desktop ledger**. Keep `~/.local/share/skylog/desktop` private. Back up this folder together with its Docker database volume. It holds the password, Compose project ID, cache and default local studies. [Review the security notes](../SECURITY.md) before sharing a computer.

Run the following commands from the original source folder. The `--desktop` flag selects the plugin's data.

| Goal | Command |
| --- | --- |
| Check readiness | `uv run --locked --no-dev skylog status --desktop` |
| Stage the oldest catalog request | `uv run --locked --no-dev skylog stage --desktop` |
| Stop the database | `uv run --locked --no-dev skylog stop --desktop` |
| Resume or apply database updates | `uv run --locked --no-dev skylog setup --desktop` |

Check `list_requests` before staging. Cutouts can transfer up to 73 MB directly on a cold read.

- **Update** the trusted source in place and repeat the install command. Reopen Codex.
- **Uninstall** by stopping the desktop database, then running `codex plugin remove skylog@skylog-local` and `codex plugin marketplace remove skylog-local`. Local settings and the database volume remain available for recovery.

## Build without installing

```sh
uv run --locked --no-dev skylog plugin build
```

This writes a versioned ZIP under `dist/` and a local marketplace under `dist/skylog-local/`. Building leaves Docker and your Codex profile untouched. The ZIP contains the manifests, packaged skill, Python source, lockfile, Compose file and licenses. Python dependencies and the PostgreSQL image are fetched separately. Use the source folder for installation.

Maintainers should review [the plugin source list](../plugin/files.txt) when adding modules, migrations or skill references. The builder reads the same explicit inputs from a checkout and an extracted archive. Keep the plugin and project versions aligned.

[Connection troubleshooting](troubleshooting.md) · [Standalone MCP setup](installation.md)
