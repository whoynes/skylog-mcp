# How Skylog fits together

An MCP client launches `skylog-mcp`, a local Python process, over stdio. The [13 Roman tools](../README.md#tools) search public observations and inspect selected products. The Codex and Claude Code source installers package the same server with the [research skill](../src/skylog/plugin/skills/skylog-research/SKILL.md). The assistant can use other connected tools for external catalog checks and research notes.

```mermaid
flowchart TD
    A["Assistant and optional research skill"] -->|stdio| B["Skylog MCP"]
    B --> C["Resolve names and search Roman WFI"]
    C --> D["STScI resolver and MAST metadata"]
    B --> E["Verify or fetch a public product"]
    E -->|cache miss or explicit refresh| F["MAST manifest and product service"]
    E --> G["Shared local cache with SHA-256 checks"]
    G --> H["DuckDB in memory for catalog selections and matches"]
    G --> I["Pillow for previews, ASDF and GWCS for native detector views"]
    H --> A
    I --> A
    B -. optional .-> J["Registered FITS studies"]
```

## Roman observations

| Responsibility | Implementation and boundaries |
| --- | --- |
| Tool schemas and client errors | [Server](../src/skylog/server.py) rejects unknown arguments. Responses include data and safe errors. Stdout is reserved for MCP. |
| Discovery | [Discovery](../src/skylog/discovery.py) resolves individual names and uses [Roman search](../src/skylog/roman.py). Visit start and product creation dates have separate meanings. A failed query leaves coverage unknown. |
| Transfer and reuse | [Cache](../src/skylog/local_cache.py) serializes writers with an OS file lock. A transfer validates the product before publishing its digest and then its index atomically. Each read verifies the digest. |
| Catalogs and previews | [Product tools](../src/skylog/local_products.py) select public manifest entries. DuckDB runs fixed, bounded queries in memory. |
| Calibrated images | [Range reader](../src/skylog/cutout.py) checks exact ranges and block integrity. [Detector analysis](../src/skylog/local_imaging.py) uses native pixels and checks coordinate round trips. It retains no full ASDF file or quality mask. |
| Method | [Skill and prompt](../src/skylog/research.py) guide the assistant through limitations, alternative explanations and evidence to save. The user chooses where to keep notes. |

### One or many agents

Trusted local processes can share a private cache. A product download holds the cache lock until it finishes. Other clients wait and check again before downloading. A refresh can leave older files in place so active readers can finish. The cache keeps no search history and never evicts products automatically. For separate projects, set different [cache directories](installation.md#control-downloads).

## Optional FITS studies

Set an absolute `SKYLOG_STUDIES_DIR` on the server to enable seven [study tools](studies.md). Register trusted files and a fixed crop with `skylog science` in the same directory. Clients use dataset IDs, plan digests and run IDs. They cannot choose filesystem paths or execute arbitrary analysis code.

[Study storage](../src/skylog/studies.py) publishes outputs by directory rename and verifies them on reuse. The formats `skylog.dataset/1`, `skylog.study/1` and `skylog.imaging/1` preserve the input, run and measurement records. [Security and data handling](../SECURITY.md)
