# Changes

## 0.2.0 · Unreleased

- [#19](https://github.com/whoynes/skylog-mcp/issues/19) adds a public [research gallery](docs/research/README.md), [standalone setup](docs/installation.md), [Codex plugin](docs/plugin.md) installation from the source ZIP and automatic connection checks. Existing operator commands remain available.
- [#20](https://github.com/whoynes/skylog-mcp/issues/20) adds a [synthetic practice field and local FITS analysis](docs/studies.md). Seven study tools are available in managed installations or by configuring a study folder. A run can be cited in a new ledger note. Elongation flags call attention to possible follow-ups. No gravitational lens model is fitted.
- [#22](https://github.com/whoynes/skylog-mcp/issues/22) marks missing detector pixels and adds optional markers, close-ups and preview checksums.
- [#23](https://github.com/whoynes/skylog-mcp/issues/23) adds a synthetic curve exercise, curved groups, a four-filter display and a comparison tool for positions supplied after detection. Existing 1.0 runs remain readable. Replan to use method 1.1.
- Keep your existing checkout settings and database volume together. Reconnect to the same ledger to keep your notes. This version adds no database migration. Local study files have their own storage budget outside the catalog quota.

## 0.1.0

Initial local MCP server, Roman archive discovery, ledger, staged catalogs, cutouts, instrument information, telemetry and optional Rust transfer worker.
