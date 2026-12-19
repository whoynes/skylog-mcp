# From an image to a question

**Can you tell a stretched object from a round one?** Try a practice field with three synthetic sources. The images are made on your computer. After the first dependency install, you can do this offline with [uv](https://docs.astral.sh/uv/getting-started/installation/) and the Skylog source folder.

Choose a private folder for the study. In a macOS or Linux terminal, open the source folder and run

```sh
export SKYLOG_STUDIES_DIR="$HOME/.local/share/skylog/studies"
uv run --locked --no-dev skylog science demo
```

The command prints a directory, a run ID and the number of peaks. Open **observed.png** and **residual.png** in that directory. Look for a long oval. One of the three measured shapes should carry the `elongated_candidate` flag. The simulation contains **no gravitational lens**.

## Ask your assistant

Skylog can inspect [Roman archive images](bulge.md) directly. To enable the seven optional tools for registered FITS studies, set `SKYLOG_STUDIES_DIR` to the **same absolute folder** in both the terminal that runs `skylog science` and your [MCP client's server environment](installation.md#control-downloads).

In the demo terminal, run `echo "$SKYLOG_STUDIES_DIR"`. Copy the printed path into the client's server settings. For a JSON client, merge this example into the existing Skylog server entry, replacing the example path with yours.

```json
{"env":{"SKYLOG_STUDIES_DIR":"/home/alex/.local/share/skylog/studies"}}
```

Restart the server and check for `science_status`. Every client connected to that server can inspect the registered studies. Client settings determine what is sent to the AI provider. Only register material you are comfortable sharing with those clients.

> Find synthetic-demo with science_status. Review its plan, reuse the completed run and show both previews. Which peak looks stretched? Give its axis ratio, describe how you measured it and suggest another explanation. Use only this local study.

A shape flag prioritizes closer inspection. It cannot tell a lens from a trail, blended neighbors or a galaxy seen edge-on.

## Follow a curve

Try a second exercise. This one contains a synthetic curved filament, a straight streak and a bright central source. It uses no gravitational model.

```sh
uv run --locked --no-dev skylog science demo --arc
```

With the same study folder connected, ask your assistant

> Use the synthetic-arc dataset. Show the observed image first. Describe the strongest curved and straight features. Inspect any curved groups. Show the same close-up twice, first clean and then with group markers. Which feature did the screen skip? What else might fool it?

Look for seven bright spots along one curve and a separate straight streak. The straight streak has elongated peaks too. The curve screen uses the pattern across several peaks. A spiral arm can pass this test, and a smooth arc with few peaks can fail it. [See the real ACT example](research/act-cl0330.md#what-skylog-can-find).

## Use your own data

The [FITS guide](science/imaging.md) lists supported inputs and a registration example. Registration is a local command that copies chosen files and fixes the field center, size and bands. Supply one to five calibrated FITS images with valid sky coordinates. Raw archive data and the JPEGs in the gallery need different workflows. Skylog will never derive calibrated brightness from those JPEGs.

1. Choose a short lowercase dataset ID beginning with a letter. You can also use digits, hyphens and underscores. Use a new ID for a change in input, field or calibration.
2. Run `science register` as shown in the guide. Include `--objective` to record the question. For a follow-up add `--parent RUN_ID` to the registration. Verify earlier evidence before continuing. Each registration owns a private copy of its inputs.
3. Ask the assistant to use `science_plan` with that dataset ID. Review the supplied filters, input hashes, sky region, pixel scale, resource limits and flags. A plan downloads nothing. It does not guarantee full coverage.
4. For an authorized analysis, `science_run` takes the ID and current plan digest. This synchronous operation writes a local result or reopens the matching run. `science_status` lists the latest 20 registrations and completed runs or reads one known run. Use `science_candidates` for pages of up to 20 measured peaks, then pass the exact returned candidate ID and run ID to `science_inspect`.
5. Open `science_artifact` with `observed` first. Record what you see before using overlays. For a close-up, pass `focus_id` from the same run and `zoom` from 1 to 8. Compare the clean image with `markers` set to `ridges`, `peaks` or `both`. Short labels such as `R001` are local to a run. Use full IDs in notes. The image starts at the top left. The original hash and the delivered preview hash are separate. The aligned FITS file stays on disk.
6. Look in `science_status` for curved groups. Pass a group ID to `science_inspect` for its ordered peak labels, length, turn and caveats. Check the total counts and any caps. Older runs have no curve screen. Plan the dataset again to use version 1.1 while retaining the original evidence.
7. Only after measuring the image, use `science_compare_positions` with your own reference coordinates. Report the search radius, misses, ambiguous matches and missing coverage. [Read the method](science/imaging.md#check-reference-positions).

## Return to an investigation

> Give me a note tagged [my study] with the dataset ID, run ID, record checksum, method, synthetic status, counts, filters, flags and the strongest alternative explanation. Include the next observation that could challenge it.

Keep the note in your project or notebook. Skylog saves study results without keeping a research journal. In another session, supply the actual `run_id` to `science_status` and check `record_sha256` against your note. Use `uv run --locked --no-dev skylog science show RUN_ID` in the same terminal to locate the saved files on your computer.

## Storage and recovery

The CLI defaults to `~/.local/share/skylog/studies`. The server requires an explicit `SKYLOG_STUDIES_DIR` to share studies with clients. If a saved run seems to be missing, check the folder in both places and run `uv run --locked --no-dev skylog science list` before registering more files. The [architecture guide](architecture.md#optional-fits-studies) covers storage.

Each registration copies up to 128 MiB per input. Each result allows up to 64 MiB. The workflow checks a 5 GB free-space reserve on the destination before writing. These files are separate from the archive product cache. Reusing an identical plan avoids creating another result. There is no automatic deletion. Only one writer is allowed at a time per study folder. If a process was killed, first stop all study writers and check for unfinished work. Back up the directory before removing any stale empty `.writing` lock. A `.partial-*` directory is never a completed observation.
