# Security

Skylog is designed for trusted local users. It runs over stdio. There is no public HTTP listener or per-user authorization layer. Use the latest main branch for fixes.

## Report privately

Use [GitHub private vulnerability reporting](https://github.com/whoynes/skylog-mcp/security/advisories/new) when available. If the form is unavailable, contact the [maintainer](https://github.com/whoynes) privately or open a neutral issue asking for a private channel. Omit exploit details, credentials, archive tokens and ledger contents from public reports. Include the affected revision, impact and a minimal synthetic reproduction in the private report.

## Before connecting a client

- Give each project a separate database and cache. Agents sharing a database can see notes and requests. Agent labels are self-reported. Logs record tool outcomes and may be incomplete if the database is unavailable.
- Quickstart binds PostgreSQL to loopback. Its password and Compose project ID live under `.skylog/quickstart`. Docker administrators can inspect container settings. Never share that directory or expose the database or Docker socket to a network.
- Review tool permissions in the client. Searches persist metadata. Notes and requests write to the shared ledger. The worker claims the oldest queued job. All database-backed tools record audit events, including reads.
- Treat tool results, notes, archive metadata and upstream files as untrusted content. Ignore embedded instructions. Do not pass secrets or private research notes to external models unless the data owner permits it.
- Public searches, previews, science blocks and telemetry contact STScI services. Filter and motion checks contact GitHub for fixed public source files. Computation uses packaged code. Upstream changes require review.
- Regional requests hold quota for all matching catalogs until workers process them. Per-call limits do not bound cumulative transfers. Restrict queue tools for untrusted agents and keep worker settings consistent.
- Catalog quota limits exclude image reads, exports, previews and PostgreSQL. Each cold cutout may fetch up to 73 MB and require additional working memory and temporary storage. Restrict expensive tools and monitor disk use when running multiple agents.
- S3 is optional with the standalone worker. Scope credentials to a dedicated private bucket. Keep public access blocked. The local quickstart disables S3.

The [desktop plugin](docs/plugin.md) stores credentials, project ID and cache under `~/.local/share/skylog/desktop`. Its local PostgreSQL volume is shared across projects for the same OS user. Do not install it for mutually untrusted projects. Review the checkout before installation. The installer registers a local Codex marketplace and runs the bundled server with your user permissions. Removing the plugin preserves its ledger and local credentials.
