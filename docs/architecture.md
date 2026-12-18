# How Skylog fits together

The local Codex plugin packages the same stdio MCP server, connection settings and research skill as a standalone installation. It keeps its own private database and storage. Only a configured operator can share state between installations.

| Task | Owner | Persistence |
| --- | --- | --- |
| Observation search, footprints and telemetry | Python MCP tools in `server.py` and `research.py` | PostgreSQL search events and audit records |
| Catalog transfers | Operator-triggered Python worker or optional Rust worker | Existing staged job format and bounded catalog cache |
| Catalog queries | DuckDB over verified files | Samples and counts returned to the caller |
| Detector cutouts | Direct bounded archive reads | Last science plane in process memory |
| Image measurements | `skylog.science` in the CLI or local MCP process | Operator-approved files, plans, derived records and images |
| Scientific handoff | Explicit `write_ledger` action | Append-only PostgreSQL notes with optional run and search citations |

## Local FITS provider

Managed setup configures a study root. A manually configured database server retains the original 14 tools unless `SKYLOG_STUDIES_DIR` selects a directory. Seven additional tools expose local inspections and post-run position checks. The CLI's standalone imaging commands run without PostgreSQL. MCP calls use the existing audited database wrapper. Tool stdout is reserved for MCP.

The operator registers vetted local files and a fixed crop. The MCP client has no API for specifying files, remote URLs, arbitrary crops or executable methods. It can request an analysis within a registered plan. Products live in a private directory named by the SHA-256 digest of the plan. Reuse checks the plan, record and artifact hashes. The directory rename publishes a complete run locally. If a client call fails after that rename, retrying the identical plan can retrieve the result. Local filesystem output and the database audit are separate operations.

`skylog.dataset/1` carries the input snapshot and optional parent. `skylog.study/1` summarizes execution and links to the `skylog.imaging/1` measurements. A parent ID describes provenance, and a new registration leaves its parent intact. A completed run may have status `partial` or `insufficient_evidence`. See [local studies](studies.md) for storage, quotas and examples.

## Deployment choices

The managed MCP retains PostgreSQL 17. Its concurrent workers, transactional audit entries, triggers and shared notes would require a separate implementation and migration plan for an embedded database. Offline inspection and the local image CLI already work without a database. They offer a lightweight entry point while preserving existing histories.

The [public gallery](research/README.md) contains curated exports with references. Private caches, experimental training datasets, historical model fits and personal run records are outside the distribution. There is no automatic import of an existing investigation. To continue a historical case, register a reviewed set of supported inputs, check the results and cite the original study in an explicit note. Back up both PostgreSQL and the matching local files. See [operations](operations.md) and [security](../SECURITY.md).
