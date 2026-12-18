"""User-facing onboarding with fake services and private temporary settings."""

import asyncio
import json
import os
import runpy
import subprocess
import sys
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import psycopg
import pytest

from skylog import cli, ledger

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize(
    "command, script, options",
    [
        (["setup"], "local", ["setup"]),
        (["connect"], "local", ["config"]),
        (["serve"], "local", ["serve"]),
        (["stop"], "local", ["stop"]),
        (["status", "--desktop"], "local", ["--desktop", "status"]),
        (["stage", "--desktop"], "local", ["--desktop", "cli", "work-once"]),
        (["plugin", "build"], "plugin", ["build"]),
        (["plugin", "install"], "plugin", ["install"]),
    ],
)
def test_managed_commands(monkeypatch, tmp_path, command, script, options):
    execute = Mock()
    monkeypatch.setattr(os, "execv", execute)
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("SKYLOG_DATABASE_URL", raising=False)
    cli.main(command)
    execute.assert_called_once_with(
        sys.executable,
        [sys.executable, str(ROOT / "scripts" / f"{script}.py"), *options],
    )


def test_standalone_cli_never_runs_scripts_from_cwd(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts/local.py").write_text("raise RuntimeError()")
    monkeypatch.setattr(cli, "__file__", str(tmp_path / "lib/skylog/cli.py"))
    execute = Mock()
    monkeypatch.setattr(os, "execv", execute)
    with pytest.raises(SystemExit, match="source folder"):
        cli.main(["setup"])
    execute.assert_not_called()


@pytest.fixture
def local(tmp_path, monkeypatch):
    script = runpy.run_path(str(ROOT / "scripts/local.py"))
    monkeypatch.setitem(script["main"].__globals__, "ROOT", tmp_path)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("SKYLOG_DATABASE_URL", "never-use-the-operator-database")
    monkeypatch.setenv("SKYLOG_CACHE_DIR", "never-use-the-operator-cache")
    monkeypatch.setenv("SKYLOG_S3_BUCKET", "never-upload")
    monkeypatch.delenv("SKYLOG_STUDIES_DIR", raising=False)
    port = "127.0.0.1:43210"
    mock = Mock(return_value=SimpleNamespace(stdout=port, returncode=0))
    monkeypatch.setattr(subprocess, "run", mock)
    connect = Mock(return_value=nullcontext("temporary-database"))
    monkeypatch.setattr(psycopg, "connect", connect)
    monkeypatch.setattr(ledger, "migrate", Mock())

    def run(*args):
        monkeypatch.setattr(sys, "argv", ["local.py", *args])
        script["main"]()

    return run, script["state_dir"], mock, connect


@pytest.mark.parametrize("desktop", [False, True])
def test_setup_status_and_stop_reuse_state(local, capsys, desktop):
    run, state_dir, service, connect = local
    home = state_dir(desktop)
    flag = ["--desktop"] if desktop else []
    run(*flag, "setup")
    secret = (home / "password").read_text()
    project = (home / "id").read_text()
    connect.assert_called_once_with(
        f"postgresql://skylog:{secret}@127.0.0.1:43210/skylog",
        connect_timeout=5,
        autocommit=True,
    )
    ledger.migrate.assert_called_once_with("temporary-database")
    assert os.environ["SKYLOG_STUDIES_DIR"] == str(home / "studies")
    assert os.environ["SKYLOG_CACHE_DIR"] == str(home / "cache")
    assert "SKYLOG_S3_BUCKET" not in os.environ
    calls = [call.args[0] for call in service.call_args_list]
    assert len(calls) == 3
    assert "skylog-" + project in calls[0] and "--wait" in calls[0]
    assert calls[1][-3:] == ["port", "db", "5432"]
    assert calls[2] == [
        sys.executable,
        str(ROOT / "scripts/check_local.py"),
        "--quiet",
        *flag,
    ]
    messages = capsys.readouterr()
    assert secret not in messages.out + messages.err
    assert ("MCP client JSON" in messages.out) == (not desktop)
    service.reset_mock()
    run(*flag, "status")
    assert service.call_count == 1 and service.call_args.args[0] == calls[2]
    run(*flag, "stop")
    assert service.call_args.args[0][-2:] == ["stop", "db"]
    run(*flag, "setup")
    assert (home / "id").read_text() == project
    assert (home / "password").read_text() == secret


def test_status_cannot_initialize_a_ledger(local):
    run, state_dir, service, _ = local
    with pytest.raises(SystemExit, match="skylog setup --desktop"):
        run("--desktop", "status")
    assert not state_dir(True).exists()
    service.assert_not_called()


def test_partial_state_preserved(local):
    run, state_dir, service, _ = local
    home = state_dir(False)
    home.mkdir(parents=True)
    (home / "id").write_text("existing-project")
    with pytest.raises(SystemExit, match="incomplete"):
        run("setup")
    assert not (home / "password").exists()
    service.assert_not_called()


def test_setup_fails_closed_on_external_database(local):
    run, _, service, connect = local
    service.return_value.stdout = "0.0.0.0:5432"
    with pytest.raises(SystemExit, match="local PostgreSQL"):
        run("setup")
    connect.assert_not_called()


def test_setup_stops_before_config_on_failed_probe(local, capsys):
    run, _, service, _ = local
    service.return_value.returncode = 1
    with pytest.raises(SystemExit) as failed:
        run("setup")
    assert failed.value.code == 1
    assert "MCP client JSON" not in capsys.readouterr().out


def test_connection_reprints_valid_json(capsys, local):
    run, _, mock, _ = local
    run("config")
    settings = capsys.readouterr().out
    assert "never-use-the-operator-database" not in settings
    assert json.loads(settings.split("MCP client JSON")[1])["mcpServers"]["skylog"]
    mock.assert_not_called()


def test_readiness_uses_desktop_stdio_and_only_reads_ledger(monkeypatch, capsys):
    monkeypatch.setenv("DOCKER_CONFIG", "/example/docker-config")
    monkeypatch.setenv("SKYLOG_STUDIES_DIR", "/example/fields")
    monkeypatch.setenv("SKYLOG_DATABASE_URL", "private")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "private")
    check = runpy.run_path(str(ROOT / "scripts/check_local.py"))["check"]
    start = Mock(return_value=nullcontext(("incoming", "outgoing")))
    client = AsyncMock()
    client.list_tools.return_value = SimpleNamespace(
        tools=[SimpleNamespace(name="test")]
    )
    client.call_tool.return_value = SimpleNamespace(
        isError=False, structuredContent={"searches": [], "notes": ["private"]}
    )
    monkeypatch.setitem(check.__globals__, "stdio_client", start)
    monkeypatch.setitem(
        check.__globals__, "ClientSession", lambda *_: nullcontext(client)
    )
    asyncio.run(check(desktop=True, quiet=True))
    assert start.call_args.args[0].args[-2:] == ["--desktop", "serve"]
    env = start.call_args.args[0].env
    assert env["DOCKER_CONFIG"] == "/example/docker-config"
    assert env["SKYLOG_STUDIES_DIR"] == "/example/fields"
    assert "SKYLOG_DATABASE_URL" not in env and "AWS_SECRET_ACCESS_KEY" not in env
    client.initialize.assert_awaited_once()
    client.call_tool.assert_awaited_once_with("read_ledger", {"limit": 1})
    output = capsys.readouterr().out
    assert "Skylog is ready" in output and "private" not in output
