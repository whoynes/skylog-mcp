"""Exercise the release check without installing or building packages."""

import runpy
import tarfile
import tomllib
from pathlib import Path
from zipfile import ZipFile

import pytest

ROOT = Path(__file__).resolve().parents[1]
check = runpy.run_path(str(ROOT / "scripts/check_release.py"))["main"]


@pytest.mark.parametrize("source", [True, False], ids=["sdist", "wheel"])
@pytest.mark.parametrize(
    "extra",
    [
        "docs/.DS_Store",
        "docs/research/._credits.md",
        "docs/README.md~",
        "scripts/__pycache__/plugin.pyc",
        "tests/test_training.py",
        "research/private/notes.md",
        "obsolete/service.sql",
    ],
)
def test_unexpected_files_outside_runtime(tmp_path, source, extra):
    project = (ROOT / "pyproject.toml").read_text()
    (tmp_path / "pyproject.toml").write_text(project)
    release = f"skylog_mcp-{tomllib.loads(project)['project']['version']}"
    (tmp_path / "plugin").mkdir()
    (tmp_path / "plugin/files.txt").write_text("")
    dist = tmp_path / "dist"
    dist.mkdir()
    with tarfile.open(dist / f"{release}.tar.gz", "w:gz") as archive:
        archive.addfile(tarfile.TarInfo(f"{release}/docs/research/credits.md"))
        if source:
            archive.addfile(tarfile.TarInfo(f"{release}/{extra}"))
    with ZipFile(dist / f"{release}-py3-none-any.whl", "w") as wheel:
        wheel.writestr(f"{release}.dist-info/licenses/LICENSE", "")
        if not source:
            wheel.writestr(extra, "")
    with pytest.raises(SystemExit) as exc:
        check(tmp_path)
    assert extra in str(exc.value)
