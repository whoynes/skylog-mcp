# Skylog for Codex

The local plugin installs the Skylog research skill and MCP server together. Codex runs Skylog on your computer. You need [uv](https://docs.astral.sh/uv/getting-started/installation/) and a [Codex CLI](https://developers.openai.com/codex/cli/) that supports `codex plugin add`. Your desktop app must be able to find `uv` on its PATH.

**Already connected?** Choose one Skylog connection. The plugin and standalone server both register as `skylog`. The installer stops if an enabled standalone server would conflict. It leaves that connection in place. For a previous plugin version, see [Updating](#updating).

## Install

From the [repository](https://github.com/whoynes/skylog-mcp), choose **Code → Download ZIP** and extract it to a permanent location, or use a trusted checkout. Open a terminal in the folder containing `pyproject.toml` and run

```sh
uv run --locked --no-dev skylog plugin install
```

The installer creates a local marketplace and adds `skylog@skylog-local` to your current Codex profile. Keep the source directory and generated marketplace in place. Initial setup and first launch need internet access for the locked Python dependencies.

Open a new session and ask

> Use Skylog to find the Whirlpool Galaxy. Which Roman filters cover its center? Show me a preview if one exists and include its observation ID.

For a metadata-only check, ask

> Search Roman program 1054, WFI01, F146. Compare two exposures by duration and guide mode. Skip image and catalog downloads.

For the installed plugin list, run `codex plugin list --marketplace skylog-local`. See the [Codex plugin guide](https://developers.openai.com/plugins/build/plugins) for local marketplace details.

## Your data

By default, trusted agents under the same OS account share verified products in `~/.cache/skylog/products-v1`. Named targets go to STScI’s resolver. Archive searches and public product requests contact STScI. An uncached detector image can transfer up to 73 MB. Ask Skylog for its cache status before a large investigation. [Control downloads](installation.md#control-downloads)

Save findings and the exact inputs for important measurements in your project. The [research skill](field-guide.md#use-the-research-skill) can guide an assistant through external catalog checks and saving notes with other connected tools. [Review the security notes](../SECURITY.md) before sharing a computer.

## Updating

To switch versions, remove the plugin and its marketplace registration, then [install](#install) from the new trusted source folder and reopen Codex. These commands leave cached products, studies and older build folders in place.

```sh
codex plugin remove skylog@skylog-local
codex plugin marketplace remove skylog-local
```

## Build without installing

```sh
uv run --locked --no-dev skylog plugin build
```

This writes a ZIP and a local marketplace under `dist/`, both named for the package version. For 0.3.0 the marketplace path is `dist/skylog-local-0.3.0/`. Building leaves your Codex profile untouched. The ZIP contains the manifests, packaged skill, Python source, lockfile and licenses. Use the source folder for installation.

Maintainers should review [the plugin source list](../plugin/files.txt) when adding modules or skill references. The builder reads the same explicit inputs from a checkout and an extracted archive. Keep the plugin and project versions aligned.

[Connection troubleshooting](troubleshooting.md) · [Standalone MCP setup](installation.md)
