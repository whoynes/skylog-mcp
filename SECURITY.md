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
- Catalog quota limits exclude image reads, exports, previews and PostgreSQL. Each cold cutout may fetch up to 73 MB and require additional working memory and temporary storage. Restrict expensive tools and monitor disk use when running multiple agents.
- S3 is optional with the standalone worker. Scope credentials to a dedicated private bucket. Keep public access blocked. The local quickstart disables S3.

The [desktop plugin](docs/plugin.md) stores credentials, project ID and cache under `~/.local/share/skylog/desktop`. Its local PostgreSQL volume is shared across projects for the same OS user. Do not install it for mutually untrusted projects. Review the checkout before installation. The installer registers a local Codex marketplace and runs the bundled server with your user permissions. Removing the plugin preserves its ledger and local credentials.

## Local study folders

Managed installations add six local imaging tools. Operators using an external database opt in by setting an absolute `SKYLOG_STUDIES_DIR` shared by the server and registration CLI. Only approve trusted FITS images. A registered dataset authorizes local processing by **any client of that installation**. A user in another project under the same desktop account may have access to the same results. The assistant receives coordinates, input digests, selected calibration labels, the study objective and measurements. It can request PNG previews. Review your client's own data-sharing settings.

The server accepts dataset and run identifiers. File selection happens at the operator CLI. Keep the studies directory private, avoid linked paths and protect it from other writers. Checksums detect file changes in a trusted workspace. They cannot authenticate an archive rewritten by someone with control over the whole directory. Treat objectives, headers and ledger text as data. Never include credentials in them.

A study can copy up to five 128 MiB inputs and create up to 64 MiB of output. Local copies and results persist outside the catalog cache. Plan and check free space before processing. The analysis has a 5 GB free-space floor. See [study storage](docs/studies.md#storage-and-recovery) for the two managed locations and recovery.
