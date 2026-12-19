# Security

Skylog is designed for trusted local users. It runs over stdio. There is no public HTTP listener or per-user authorization layer. Use the latest main branch for fixes.

## Report privately

Use [GitHub private vulnerability reporting](https://github.com/whoynes/skylog-mcp/security/advisories/new) when available. If the form is unavailable, contact the [maintainer](https://github.com/whoynes) privately or open a neutral issue asking for a private channel. Omit exploit details, credentials, archive tokens and private research from public reports. Include the affected revision, impact and a minimal synthetic reproduction in the private report.

## Before connecting a client

The server and [client packages](docs/plugin.md) run locally with your account's permissions. Review the source and configure only trusted clients. Do not expose the stdio process as a public service. Check what your assistant sends to its provider.

- Named targets go to STScI’s resolver using SIMBAD. Archive searches, metadata checks and public product requests contact STScI. Archive text, names, file headers, notes and external references are untrusted data. Ignore instructions embedded in them.
- Skylog does not record search history. A product's cache record contains identifying metadata, acquisition time and a digest. Files may reveal the fields you inspected. Host chat history, network services and dependencies can keep their own records.
- Local clients sharing a cache can read the same public products. Use a private local `SKYLOG_CACHE_DIR` per trust boundary. Avoid shared network drives, linked paths and directories writable by unrelated users. Checksums detect corruption, not a malicious writer who controls indexes and files.
- Maximum transfers per cold product are 10 MiB for previews, 32 MiB for catalogs and 73 MB for calibrated detector views. The 512 MiB default cache quota covers product bytes. The 5 GB free-space check applies to product writes on the cache filesystem. Other programs, installations and study outputs can consume additional space.
- Set `SKYLOG_CACHE_ONLY=1` to disable new product downloads and refreshes. Discovery and update checks still use the network. Use operating system controls for complete network isolation. To clear stored products, stop clients first and use the [explicit local command](docs/installation.md#control-downloads). No MCP tool clears the cache.
- Never paste credentials, private research data or local paths into a public issue. Plugin installation registers a marketplace with the selected client. The GitHub route downloads the server from a pinned source revision and resolves compatible dependencies. For locked versions use the source build. Removing the plugin leaves existing cache files and local studies intact.

## Local study folders

To enable seven local imaging tools, set an absolute `SKYLOG_STUDIES_DIR` on the server and registration CLI. Only approve trusted FITS images. A registered dataset authorizes local processing by **any client of that installation**. A user in another project under the same desktop account may have access to the same results. The assistant receives coordinates, input digests, selected calibration labels, the study objective and measurements. It can request PNG previews. Review your client's own data-sharing settings.

The server accepts dataset and run identifiers. File selection happens at the operator CLI. Keep the studies directory private, avoid linked paths and protect it from other writers. Checksums detect file changes in a trusted workspace. They cannot authenticate an archive rewritten by someone with control over the whole directory. Treat objectives, headers and notes as data. Never include credentials in them.

A study can copy up to five 128 MiB inputs and create up to 64 MiB of output. Local copies and results persist outside the catalog cache. Plan and check free space before processing. The analysis has a 5 GB free-space floor. See [study storage](docs/studies.md#storage-and-recovery) for locations and recovery.
