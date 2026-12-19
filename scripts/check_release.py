"""Check that both Python archives carry exactly the reviewed plugin runtime."""

import tarfile
import tomllib
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]


def verify(label, files, expected):
    if files.keys() != expected.keys():
        missing = sorted(expected.keys() - files.keys())
        extra = sorted(files.keys() - expected.keys())
        raise SystemExit(f"{label} runtime mismatch. Missing {missing}, extra {extra}")
    for name, data in expected.items():
        if files[name] != data:
            raise SystemExit(f"{label} contents differ for {name}")
    print(f"{label} matches all {len(files)} reviewed runtime files.")


def main():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    release = f"skylog_mcp-{project['version']}"
    dist = ROOT / "dist"
    expected = {
        name.removeprefix("src/"): (ROOT / name).read_bytes()
        for name in (ROOT / "plugin/files.txt").read_text().splitlines()
    }
    with tarfile.open(dist / f"{release}.tar.gz") as source:
        files = {
            item.name.removeprefix(f"{release}/src/"): source.extractfile(item).read()
            for item in source
            if item.isfile() and item.name.startswith(f"{release}/src/skylog/")
        }
        verify("Source distribution", files, expected)
    with ZipFile(dist / f"{release}-py3-none-any.whl") as wheel:
        files = {
            name: wheel.read(name)
            for name in wheel.namelist()
            if name.startswith("skylog/") and not name.endswith("/")
        }
        verify("Wheel", files, expected)


if __name__ == "__main__":
    main()
