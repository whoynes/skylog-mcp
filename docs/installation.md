# Connect Skylog to your assistant

Choose one connection per client. The [client packages](plugin.md) and standalone configurations launch the same Python server on your computer over stdio. Standalone clients can use the `investigate` prompt or read `skill://skylog-research/SKILL.md` for the same workflow.

## Standalone server

Install [uv](https://docs.astral.sh/uv/getting-started/installation/), extract a trusted Skylog source archive to a permanent folder and locate `pyproject.toml` and `uv.lock`. The first launch needs internet access for Python 3.11 or newer and the locked dependencies. On macOS or Linux, open a terminal in that folder and register the command in Codex.

```sh
codex mcp add skylog -- uv run --locked --no-dev --directory "$PWD" skylog-mcp
```

### ChatGPT desktop

In [Settings → MCP servers → Add server](https://learn.chatgpt.com/docs/extend/mcp), select **STDIO**. Name the server `skylog`. Set the command to the absolute path of `uv` (run `command -v uv` on macOS or Linux). Enter each argument separately, including the full path to your extracted source folder as one argument.

```text
run
--locked
--no-dev
--directory
/absolute/path/to/skylog
skylog-mcp
```

Save and select **Restart**. Check `/mcp` in a local session. If Codex on the same host already has Skylog, use that connection. A cloud-only conversation cannot start a local process.

### Claude Code

From that same source folder, use the [stdio installer](https://code.claude.com/docs/en/mcp) to register the server for your user account.

```sh
claude mcp add --transport stdio --scope user skylog -- uv run --locked --no-dev --directory "$PWD" skylog-mcp
```

Check `claude mcp get skylog`. To remove this standalone registration, use `claude mcp remove --scope user skylog`.

### Manual stdio configuration

For JSON clients, add this server to your existing MCP configuration. Replace the directory with the absolute path to that folder. Use the absolute path to `uv` if your desktop app cannot find it.

```json
{
  "mcpServers": {
    "skylog": {
      "command": "uv",
      "args": ["run", "--locked", "--no-dev", "--directory", "/absolute/path/to/skylog", "skylog-mcp"]
    }
  }
}
```

Start a new client session and look for [13 Roman tools](../README.md#tools). Ask **“Use Skylog to check which Roman filters cover M51. Use metadata only.”** The assistant can follow a promising result with a preview or calibrated cutout. [Try a second question](field-guide.md)

The client starts and stops the server. A terminal running `skylog-mcp` directly waits for MCP messages. There is no browser address or interactive shell. Keep development and user installations in separate folders because uv syncs the selected dependency groups in each environment.

## Install from a wheel

If you already have the built wheel, use it directly. For instance, set the MCP command to `uvx` and use these arguments, replacing the path with the absolute path to your file.

```json
["--from", "/absolute/path/to/skylog_mcp-0.3.1-py3-none-any.whl", "skylog-mcp"]
```

A wheel resolves compatible dependencies on first use. The source route pins the full environment. The local package builder requires the source tree.

## Control downloads

Set environment variables on the MCP **server** in your client and restart it. Keep the default settings for routine use.

| Setting | Default and behavior |
| --- | --- |
| `SKYLOG_CACHE_DIR` | `~/.cache/skylog`. A private `products-v1` subdirectory holds verified files and provenance. |
| `SKYLOG_CACHE_BYTES` | `536870912` (512 MiB). Stops new transfers at the quota. Existing products remain readable. |
| `SKYLOG_CACHE_ONLY` | `0`. With `1`, product tools reject cache misses and refreshes. Name resolution, discovery and update checks can still contact STScI. |
| `SKYLOG_STUDIES_DIR` | Unset. An absolute path enables seven optional [FITS study tools](studies.md). Use the same setting on the registration CLI. |

The cache checks space for the entire transfer limit plus a 5 GB reserve and small metadata allowance. Allow 10 MiB per preview, 32 MiB per catalog and 73 MB per image. A label-centered cutout may need both a catalog and an image. Large matching jobs and comparisons can require two products. Archive products unavailable publicly or exceeding the supported limits will fail.

Independent clients using the same private local folder share completed bytes and serialize transfers. Each cache hit verifies its checksum. `check_updates` compares archive metadata. Matching metadata leaves the current byte identity **unknown**. Use `refresh=true` on a product tool to fetch a fresh copy. Superseded bytes may remain so active readers can finish.

To free the entire local product cache, stop all its clients, select the same cache directory in your shell and run `uv run --locked --no-dev skylog clear-cache --confirm` from the source folder. This removes local product blobs and indexes only. Keep separate notes and copies of any indispensable research inputs.

## Try image analysis

Try the [synthetic curve exercise](studies.md#follow-a-curve) with a straight streak as a control. To share the results with your assistant, [set the same private study directory](studies.md#ask-your-assistant) in the terminal and on the server.

[Security and data handling](../SECURITY.md) · [Troubleshooting](troubleshooting.md)
