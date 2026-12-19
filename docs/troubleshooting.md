# Get Skylog working again

| Symptom | What to do |
| --- | --- |
| No tools appear | Restart the client. Verify it can find `uv`, that the path in its [configuration](installation.md) is absolute, and that the source folder contains `pyproject.toml` and `uv.lock`. Allow extra startup time on first use. |
| The terminal appears to wait | A stdio server waits for a client. Register the launch command in your MCP client and open a new session. |
| The seven study tools are missing | Set `SKYLOG_STUDIES_DIR` to the same absolute path in the CLI and client server environment. Restart the server and check `science_status`. [Study settings](studies.md#ask-your-assistant) |
| Two Skylog entries appear | Keep one registration. [Uninstall the previous plugin](plugin.md#updating) or remove the standalone server before switching routes. |
| Plugin packaging reports unexpected files | Inspect the generated marketplace under `dist/`. Move stale output aside before rebuilding. Keep credentials and local data out of that folder. |
| A target name fails | Use an unambiguous identifier or pass both `ra` and `dec` in ICRS degrees. Check the returned center. |
| No observations found | Check filter, radius, date and dataset category. Empty coverage differs from failed or incomplete archive queries. Try one filter and a smaller field. |
| No pixels appear | Use a detector exposure with center coverage. A skycell, an unavailable product or a position outside the detector can fail. For a missing WCS, supply known detector pixels or verified labels. Allow up to 180 seconds for cold image requests. |
| An image has black spots or magenta pixels | Magenta represents missing values in calibrated views. Dark pixels can also be real low values or detector defects. Inspect quality warnings and another visit. |
| A transfer is refused | Ask for `cache_status`. Check the quota, free-space reserve and cache-only mode. A cold transfer must fit at its maximum size. See [cache controls](installation.md#control-downloads). |
| The archive changed or a cached product fails verification | Inspect `check_updates` when available. Request an explicit refresh to replace the index. Save the original digest in your notes first. |
| The assistant forgot an earlier search | Skylog caches products without keeping a search journal. Give the assistant your saved file sets, coordinates, filters and cuts. [Repeat a measurement](field-guide.md#repeat-a-measurement) |

When reporting a problem, share the Skylog version, client, tool name and the smallest public or synthetic example that reproduces it. Omit passwords, private paths, settings and research notes. [Security guidance](../SECURITY.md)
