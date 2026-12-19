# Skylog for desktop assistants

Choose one connection per client. [Remove an existing registration](#updating) before switching routes. Every option launches the same local Python server with 13 Roman tools. The plugins include the research skill. The server also offers the `investigate` prompt and the skill as an MCP resource.

## ChatGPT desktop and Codex

For a local session on the same host, ChatGPT desktop and Codex [share MCP settings](https://learn.chatgpt.com/docs/extend/mcp). With [uv](https://docs.astral.sh/uv/getting-started/installation/), Git and the [Codex CLI](https://developers.openai.com/codex/cli/) installed, run these commands once.

```sh
codex plugin marketplace add https://github.com/whoynes/skylog-mcp.git
codex plugin add skylog@skylog-mcp
```

Restart the desktop app and start a local session. Check the Plugins list or run `codex plugin list --marketplace skylog-mcp`. In a trusted checkout, Codex can also find the skill under `.agents/skills/`.

**Desktop without the CLI.** Follow [the local server setup](installation.md#chatgpt-desktop) to add Skylog in Settings. ChatGPT web and cloud-only chats cannot launch this local process. Skylog does not run a hosted connector.

## Claude Code

With Git, [uv](https://docs.astral.sh/uv/getting-started/installation/) and a current Claude Code CLI, install the [plugin](https://code.claude.com/docs/en/plugins) in a terminal.

```sh
claude plugin install skylog --marketplace whoynes/skylog-mcp
```

Start a fresh session. Use `/mcp` to check the connection and `/skylog:skylog-research` to invoke the skill. In a trusted checkout, the same skill is linked under `.claude/skills/`. For a standalone server, use [Claude Code MCP](installation.md#claude-code).

The GitHub marketplace routes above install a small plugin and use `uvx` to download an immutable Skylog source revision. Dependencies resolve on first launch. For a fully locked environment, use the [source install](#install-from-source).

## Claude Desktop

Use a version that supports [custom desktop extensions](https://support.claude.com/en/articles/10949351-getting-started-with-local-mcp-servers-on-claude-desktop) with the [MCPB uv runtime](https://github.com/modelcontextprotocol/mcpb/blob/main/MANIFEST.md#uv-runtime-v04). Your organization may restrict unsigned extensions.

1. Extract the [source ZIP](https://github.com/whoynes/skylog-mcp/archive/refs/heads/main.zip). In the folder containing `pyproject.toml`, run `uv run --locked --no-dev skylog plugin build`.
2. Open **Settings → Desktop app → Extensions → Manage**. Under **Advanced settings**, choose **Install Extension** and select `dist/skylog-0.3.1.mcpb`. Review the package before enabling it.
3. Start a new chat and try the [offline check](#check-the-connection). The extension exposes the research workflow through MCP. It does not register Claude Code slash commands.

If you already have a trusted build, skip step 1. For clients using JSON configuration, see [manual setup](installation.md#manual-stdio-configuration).

## Install from source

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and the CLI for your client. Extract the [source ZIP](https://github.com/whoynes/skylog-mcp/archive/refs/heads/main.zip) to a permanent folder. Run one command from the folder containing `pyproject.toml`.

| Client | Command |
| --- | --- |
| Codex and ChatGPT desktop | `uv run --locked --no-dev skylog plugin install` |
| Claude Code | `uv run --locked --no-dev skylog plugin install claude-code` |

These commands build a local marketplace and install `skylog@skylog-local`. Keep the source directory and the generated marketplace in place. The installer checks for a standalone entry named `skylog` before registering the plugin. Remove a previous installation before switching routes. The first launch needs internet access for Python and dependencies. Desktop clients must be able to find `uv` or `uvx` on their PATH.

## Check the connection

> Use Skylog to check the cache and resolve RA 30°, Dec 2° as ICRS coordinates. Skip archive requests and downloads.

Expect a cache summary and the original position. Then try the [field guide](field-guide.md). Named targets contact STScI. Products are downloaded only on demand and reused from a private cache. [Download settings](installation.md#control-downloads) · [Privacy](../SECURITY.md)

## Updating

Remove the old plugin and its marketplace registration before changing the source or reinstalling. Choose the commands for your client. For a source install, substitute `skylog-local` for `skylog-mcp`.

```sh
codex plugin remove skylog@skylog-mcp
codex plugin marketplace remove skylog-mcp
```

```sh
claude plugin uninstall skylog@skylog-mcp --scope user
claude plugin marketplace remove skylog-mcp --scope user
```

In Claude Desktop, manage the extension in Settings. After installing the new build, open a new session. These steps leave cached products and study folders in place.

## Build without installing

```sh
uv run --locked --no-dev skylog plugin build
```

This writes a portable plugin ZIP, an unsigned Claude Desktop extension and a local marketplace under `dist/`. Building does not register anything in a client profile. The [release checklist](../CONTRIBUTING.md#packaging-review) covers the package inventory and smoke tests.
