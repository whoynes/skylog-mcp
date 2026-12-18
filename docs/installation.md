# Connect Skylog to your assistant

Choose one connection. Both use a private PostgreSQL database on your computer. The plugin and standalone server keep **separate research histories**. If Skylog is already connected, keep using that installation to retain access to your work.

| What you want | Route |
| --- | --- |
| Install the research skill and server together in Codex | [Install the local plugin](plugin.md) |
| Connect a local MCP client such as Claude Desktop or Codex | [Set up the standalone server](#standalone-server) |
| Try image analysis with no Docker or client | [Run a synthetic example](#try-image-analysis) |
| Use your own PostgreSQL instance | [Operations guide](operations.md) |
| Browse example images and learn the methods | [Explore the project](../README.md) without installing anything |

## Try image analysis

Download the source folder and install [uv](https://docs.astral.sh/uv/getting-started/installation/). In the folder containing `pyproject.toml`, run

```sh
uv run --locked --no-dev skylog science demo
```

This generates a synthetic field and saves a local analysis. It uses no telescope observations and needs no PostgreSQL database. Use `uv run --locked --no-dev skylog science list` to find the saved run.

## Standalone server

### 1. Get the source folder

Download the **source ZIP** from the [Skylog repository](https://github.com/whoynes/skylog-mcp) using **Code → Download ZIP** or take a trusted checkout. Extract the archive to a permanent location. Open a terminal in the folder containing `pyproject.toml` and `compose.yaml`.

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and [Docker with Compose v2](https://docs.docker.com/compose/install/). Start Docker. You can skip Git when using the ZIP. The commands below use the source distribution. Keep the folder and its hidden `.skylog` settings private.

### 2. Start Skylog

```sh
uv run --locked --no-dev skylog setup
```

The first run requires internet access for packages and the PostgreSQL image. Setup creates a local password, starts PostgreSQL 17 on a random loopback port, applies schema updates and checks that a new MCP session can read the ledger. That read creates an audit entry. No Roman observations are requested during setup. Skylog needs no separate model API key or AWS account.

### 3. Connect your client

Wait for **Skylog is ready**. Setup prints two configurations. Use only the format your client accepts.

- **Codex** — add the printed TOML block to your Codex configuration.
- **Other local MCP clients** — merge the printed `skylog` entry under `mcpServers` in the client's JSON configuration. Keep all existing entries.

Restart the client. The generated configuration uses absolute paths and contains no database password. The client launches the server over standard input and output. It needs access to Docker on its PATH. Allow 180 seconds for an image request if the client supports a tool timeout.

### 4. Ask your first question

> Use Skylog to search Roman program 1054, detector WFI01 and filter F146. Show two observations with their guide modes, durations and search ID. Explain the differences in plain language. Leave the transfer queue unchanged.

A search records archive metadata. It does not download image pixels or catalogs. For a first look at the pixels, try the [Galactic bulge walkthrough](bulge.md).

## Everyday commands

Run these in the same source folder. The desktop plugin uses [its own commands](plugin.md#data-and-lifecycle).

| Goal | Command |
| --- | --- |
| Check readiness without starting containers | `uv run --locked --no-dev skylog status` |
| Print the client settings again | `uv run --locked --no-dev skylog connect` |
| Stage the oldest queued catalog | `uv run --locked --no-dev skylog stage` |
| Stop PostgreSQL and retain data | `uv run --locked --no-dev skylog stop` |
| Resume after stopping or rebooting | `uv run --locked --no-dev skylog setup` |

Ask your assistant to check `list_requests` and `cache_status` before staging. One invocation of `stage` handles at most one job. A cold image cutout may transfer up to 73 MB outside the catalog quota.

## Updates and removal

Back up the Docker volume, local `.skylog/quickstart` settings, studies and cache together. Stop the client and database before moving the project. Update the trusted source in place, retaining your hidden settings. Rerun setup and restart the assistant. If you move to a different folder or recreate the environment, update the connection using the freshly printed paths. Extracting a fresh copy in another location gives you a separate standalone ledger unless you restore the matching state.

To disconnect, stop Skylog and remove only its entry from your MCP client. Stopping preserves the database and cache. Keep your settings and backups for future access.

[Fix a connection problem](troubleshooting.md) · [Storage and recovery](operations.md#storage-and-recovery) · [Review data access](../SECURITY.md)
