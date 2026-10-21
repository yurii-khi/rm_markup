import os
import plistlib
import subprocess
from datetime import datetime, timezone

import pytest

from screen_markup import agent, rmcloud
from screen_markup.store import Item, Store


def test_install_registers_a_login_agent_that_restarts_and_finds_rmapi(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(agent, "AGENTS", tmp_path / "LaunchAgents")
    monkeypatch.setattr(agent, "STATE", tmp_path / "state")
    monkeypatch.setattr(agent, "_install_tool", lambda: tmp_path / "bin/screen-markup")
    monkeypatch.setattr(agent, "_launchctl", lambda *args, check=True: calls.append(args))
    monkeypatch.setattr(rmcloud, "RMAPI", "/opt/tools/rmapi")

    agent.install("com.example.screen-markup")

    plist = plistlib.loads((tmp_path / "LaunchAgents/com.example.screen-markup.plist").read_bytes())
    assert plist["ProgramArguments"] == [str(tmp_path / "bin/screen-markup"), "run"]
    assert plist["RunAtLoad"] and plist["KeepAlive"]
    assert plist["EnvironmentVariables"]["SCREEN_MARKUP_RMAPI"] == "/opt/tools/rmapi"
    assert calls[-1][0] == "bootstrap"
    assert (tmp_path / "state/label").read_text() == "com.example.screen-markup"


def test_status_lists_a_screenshot_that_was_never_sent(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(agent, "STATE", tmp_path)
    monkeypatch.setattr(agent, "_launchctl", lambda *args, check=True: subprocess.CompletedProcess(args, 0, "pid = 7", ""))
    store = Store(tmp_path / "state.sqlite")
    store.save(Item(str(tmp_path / "waiting.png"), "digest"))
    store.save(Item(str(tmp_path / "sent.png"), "digest", sent_at=datetime(2026, 10, 21, tzinfo=timezone.utc)))

    agent.status()

    assert "waiting.png: sending to the tablet" in capsys.readouterr().out


def test_installing_under_a_new_label_unloads_the_old_agent(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(agent, "AGENTS", tmp_path / "LaunchAgents")
    monkeypatch.setattr(agent, "STATE", tmp_path / "state")
    monkeypatch.setattr(agent, "_install_tool", lambda: tmp_path / "bin/screen-markup")
    monkeypatch.setattr(agent, "_launchctl", lambda *args, check=True: calls.append(args))
    agent.install("com.example.old")

    agent.install("com.example.new")

    assert ("bootout", f"gui/{os.getuid()}/com.example.old") in calls
    assert sorted(path.name for path in (tmp_path / "LaunchAgents").iterdir()) == ["com.example.new.plist"]


def test_a_failed_tool_uninstall_is_reported(tmp_path, monkeypatch):
    monkeypatch.setattr(agent, "AGENTS", tmp_path)
    monkeypatch.setattr(agent, "STATE", tmp_path)
    monkeypatch.setattr(agent, "_launchctl", lambda *args, check=True: None)
    monkeypatch.setattr(
        agent.subprocess, "run", lambda *args, **kwargs: subprocess.CompletedProcess(args, 2, "", "uv: not found")
    )

    with pytest.raises(SystemExit, match="uv: not found"):
        agent.uninstall()
