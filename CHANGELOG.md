# Changes

## 0.3.1

- Install Skylog and the shared research skill in Claude Code or Codex from GitHub. [Desktop setup](docs/plugin.md) covers ChatGPT local sessions and the new Claude Desktop extension.
- Build both locked plugins and an unsigned MCPB locally. Check for duplicate registrations before a source install.

## 0.3.0

- Connect a local Python MCP server or install the Codex plugin with the [research skill](src/skylog/plugin/skills/skylog-research/). The server exposes 13 [tools](README.md#tools). Seven more are available for explicitly approved FITS studies.
- Resolve targets, survey WFI imaging coverage, search by visit or file time, compare cache metadata and retrieve bounded public products directly from MAST.
- Inspect calibrated pixels at a sky position, detector pixel or catalog label. Compare native views and follow up on measured peaks and ridge candidates. Results include checksums, quality warnings and limits.
- Share verified downloads between trusted local agents. The product cache defaults to 512 MiB and checks a 5 GB free-space reserve.
- **Breaking change for earlier installations.** The PostgreSQL ledger, Docker setup and Rust transfer worker have been removed. Search history and notes belong to your host. This version never migrates or deletes existing data. Preserve prior settings and volumes with the [earlier code](https://github.com/whoynes/skylog-mcp/tree/518d14d62bf9832dbf26a785a87063f57f9efdfc) for access to historical work.

## 0.2.0 · Earlier development branch

- [#19](https://github.com/whoynes/skylog-mcp/issues/19) adds a public [research gallery](docs/research/README.md), [standalone setup](docs/installation.md), [Codex plugin](docs/plugin.md) installation from the source ZIP and automatic connection checks.
- [#20](https://github.com/whoynes/skylog-mcp/issues/20) adds a [synthetic practice field and local FITS analysis](docs/studies.md). Seven study tools are available in managed installations or by configuring a study folder. A run can be cited in a new ledger note. Elongation flags call attention to possible follow-ups. No gravitational lens model is fitted.
- [#22](https://github.com/whoynes/skylog-mcp/issues/22) marks missing detector pixels and adds optional markers, close-ups and preview checksums.
- [#23](https://github.com/whoynes/skylog-mcp/issues/23) adds a synthetic curve exercise, curved groups, a four-filter display and a comparison tool for positions supplied after detection. Existing 1.0 runs remain readable. Replan to use method 1.1.

## 0.1.0

Initial local MCP server, Roman archive discovery, ledger, staged catalogs, cutouts, instrument information, telemetry and optional Rust transfer worker.
