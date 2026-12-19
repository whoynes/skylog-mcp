"""Check archive boundaries and compare packaged runtime bytes with the source."""

import re
import tarfile
import tomllib
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]

# Only the source distribution carries docs, build helpers and public tests.
SOURCE_ONLY = re.compile(
    r"\.gitignore|PKG-INFO|LICENSE|CITATION\.cff|uv\.lock|pyproject\.toml"
    r"|(?:CHANGELOG|CONTRIBUTING|README|SECURITY)\.md"
    r"|plugin/(?:files\.txt|(?:marketplace|mcp|desktop)\.json)"
    r"|src/skylog/plugin/(?:README\.md|(?:mcp|plugin)\.json)"
    r"|docs/(?:[\w-]+/)*[\w-]+\.(?:md|json|png|jpg)"
    r"|scripts/\w+\.py|tests/test_\w+\.py"
)


def verify(label, files, expected):
    if files.keys() != expected.keys():
        missing = sorted(expected.keys() - files.keys())
        extra = sorted(files.keys() - expected.keys())
        raise SystemExit(f"{label} runtime mismatch. Missing {missing}, extra {extra}")
    for name, data in expected.items():
        if files[name] != data:
            raise SystemExit(f"{label} contents differ for {name}")
    print(f"{label} matches all {len(files)} reviewed runtime files.")


def main(root=ROOT):
    config = tomllib.loads((root / "pyproject.toml").read_text())
    release = f"skylog_mcp-{config['project']['version']}"
    excluded = config["tool"]["hatch"]["build"]["targets"]["sdist"]["exclude"]
    dist = root / "dist"
    expected = {
        name.removeprefix("src/"): (root / name).read_bytes()
        for name in (root / "plugin/files.txt").read_text().splitlines()
    }
    with tarfile.open(dist / f"{release}.tar.gz") as source:
        files = {}
        for item in source:
            if item.isdir():
                continue
            if not item.isfile() or not item.name.startswith(f"{release}/"):
                raise SystemExit(f"Unexpected source member: {item.name}")
            name = item.name.removeprefix(f"{release}/")
            if SOURCE_ONLY.fullmatch(name) and f"/{name}" not in excluded:
                continue
            if name.startswith("src/skylog/"):
                files[name.removeprefix("src/")] = source.extractfile(item).read()
            else:
                raise SystemExit(f"Unexpected source file: {name}")
        verify("Source distribution", files, expected)
    with ZipFile(dist / f"{release}-py3-none-any.whl") as wheel:
        metadata = {
            "METADATA",
            "WHEEL",
            "entry_points.txt",
            "RECORD",
            "licenses/LICENSE",
        }
        metadata.update(
            f"licenses/src/{name}" for name in expected if name.endswith("/LICENSE.txt")
        )
        allowed = {f"{release}.dist-info/{name}" for name in metadata}
        if unexpected := set(wheel.namelist()) - expected.keys() - allowed:
            raise SystemExit(f"Unexpected wheel files: {sorted(unexpected)}")
        files = {
            name: wheel.read(name)
            for name in wheel.namelist()
            if name.startswith("skylog/") and not name.endswith("/")
        }
        verify("Wheel", files, expected)


if __name__ == "__main__":
    main()
