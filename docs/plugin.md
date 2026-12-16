# Skylog desktop plugin

The plugin bundles the Skylog research skill, MCP server source and launch configuration. It runs on the computer where you install it. This is a local marketplace package for Codex. It has no hosted endpoint or public directory listing.

**Already connected to Skylog?** The standalone server and the plugin both register as `skylog`. Keep your current connection to use its existing ledger. The installer checks for an enabled standalone server and stops before changing the setup. It does not migrate data or edit your existing server.

## Install

Install Git, [uv](https://docs.astral.sh/uv/getting-started/installation/), [Docker with Compose v2](https://docs.docker.com/compose/install/) and a current [Codex CLI](https://developers.openai.com/codex/cli/) with `codex plugin add`. Start Docker and make sure the desktop client can find `uv` and `docker` on PATH. Tested on macOS with Codex CLI 0.154.0.

From a trusted Git checkout, run

```sh
git clone https://github.com/whoynes/skylog-mcp.git
cd skylog-mcp
uv run --locked python scripts/plugin.py install
```

The installer builds from the checkout, initializes a private PostgreSQL 17 volume on a random loopback port, registers the local marketplace and installs `skylog@skylog-local` in the current Codex profile. It uses the locked Python dependencies. Initial setup and first launch require internet access. No model API key or AWS account is required by Skylog.

Restart your client or open a fresh session. Try the following prompt.

> Use Skylog to search Roman program 1054, WFI01, F146. Show two exposures with their guide modes, durations and search ID. Leave the download queue untouched.

To inspect the installation, run `codex plugin list --marketplace skylog-local` and `codex mcp list`. See [plugin packaging](https://developers.openai.com/plugins/build/plugins) for supported local marketplace workflows.

## Data and lifecycle

All projects using the desktop plugin under the same OS account share **one desktop ledger**. Its local password, Compose project ID and catalog cache live in `~/.local/share/skylog/desktop`, outside the versioned plugin directory. Keep this directory private and back it up with the Docker database volume. The ordinary quickstart uses its own checkout-local settings. See [security and transfer limits](../SECURITY.md).

From the checkout, use the desktop flag for all ledger and worker commands.

```sh
uv run --locked python scripts/local.py --desktop cli history --limit 1
uv run --locked python scripts/local.py --desktop cli work-once
```

Only run the second command when you want to stage the oldest queued catalog. Check `list_requests` first. Cutouts can transfer up to 73 MB directly on a cold read.

- **Update** the trusted checkout and rerun the install command. Keep the checkout and its generated marketplace in place.
- **Stop** PostgreSQL with `uv run --locked python scripts/local.py --desktop stop`. Resume with `uv run --locked python scripts/local.py --desktop setup` and restart the client. Use the same setup command if the container is stopped after a reboot.
- **Uninstall** by stopping the database, then running `codex plugin remove skylog@skylog-local` and `codex plugin marketplace remove skylog-local`. The database volume and local state remain available for recovery.

## Build without installing

```sh
uv run --locked python scripts/plugin.py build
```

This creates a portable ZIP under `dist/` and a marketplace under `dist/skylog-local/`. The ZIP contains root `plugin.json` and `mcp.json`, the skill, Python source, lockfile, Compose configuration and licenses. The Python packages and PostgreSQL image are downloaded separately. Building alone does not start Docker or change your Codex profile. Bump the plugin version in [plugin.json](../plugin/plugin.json) for a new distribution.
