"""Package the reviewed Skylog runtime for Claude Desktop."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

# MCPB uses a script path. Keep package-relative imports inside skylog intact.
LAUNCHER = """from skylog.server import main

if __name__ == "__main__":
    main()
"""


def package(root, files, destination, version):
    """Build an MCPB from the same allowlisted inventory as the plugin."""
    template = root / "plugin/desktop.json"
    if template.resolve() != template or not template.is_file():
        raise ValueError("Missing or linked release input: plugin/desktop.json")
    manifest = json.loads(template.read_bytes())
    manifest["version"] = version

    if (
        destination.parent.is_symlink()
        or destination.is_symlink()
        or (
            destination.exists()
            and (not destination.is_file() or destination.stat().st_nlink != 1)
        )
    ):
        raise ValueError(
            "Unexpected desktop archive target. Move it aside before rebuilding."
        )

    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent) as staging:
        temporary = Path(staging) / destination.name
        with ZipFile(temporary, "w", compression=ZIP_DEFLATED) as archive:
            archive.writestr("manifest.json", json.dumps(manifest, indent=2) + "\n")
            archive.writestr("src/server.py", LAUNCHER)
            for name, path in sorted(files.items()):
                if name.startswith("src/skylog/") or name in {
                    "pyproject.toml",
                    "uv.lock",
                    "LICENSE",
                    "README.md",
                }:
                    archive.writestr(name, path.read_bytes())
        temporary.replace(destination)
    return destination
