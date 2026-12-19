"""Check operator commands without touching a real client or cache."""

import os
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest

from skylog import cli
from skylog.local_cache import Cache

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("action", ["build", "install"])
def test_plugin_command(monkeypatch, tmp_path, action):
    execute = Mock()
    monkeypatch.setattr(os, "execv", execute)
    monkeypatch.chdir(tmp_path)
    cli.main(["plugin", action])
    execute.assert_called_once_with(
        sys.executable,
        [sys.executable, str(ROOT / "scripts/plugin.py"), action],
    )


def test_standalone_cli_never_runs_scripts_from_cwd(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts/plugin.py").write_text("raise RuntimeError()")
    monkeypatch.setattr(cli, "__file__", str(tmp_path / "lib/skylog/cli.py"))
    execute = Mock()
    monkeypatch.setattr(os, "execv", execute)
    with pytest.raises(SystemExit, match="source folder"):
        cli.main(["plugin", "install"])
    with pytest.raises(SystemExit, match="skylog plugin install claude-code'"):
        cli.main(["plugin", "install", "claude-code"])
    execute.assert_not_called()


def test_plugin_client_selection(monkeypatch):
    execute = Mock()
    monkeypatch.setattr(os, "execv", execute)
    cli.main(["plugin", "install", "claude-code"])
    assert execute.call_args.args[1][-2:] == ["install", "claude-code"]


def test_clear_cache_requires_confirmation(monkeypatch, tmp_path):
    monkeypatch.setenv("SKYLOG_CACHE_DIR", str(tmp_path))
    clear = Mock()
    monkeypatch.setattr(Cache, "clear", clear)
    with pytest.raises(SystemExit) as error:
        cli.main(["clear-cache"])
    assert error.value.code == 2
    clear.assert_not_called()
