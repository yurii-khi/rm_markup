import os
import plistlib
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

import pytest

from rm_markup import agent, config
from rm_markup.config import Config
from rm_markup.store import Item, Store


class Launchd:
    """Takes `lingers` print calls after a bootout before the agent is really gone, as launchd does."""

    def __init__(self, lingers=0):
        self.calls, self.loaded, self.lingering, self.lingers = [], set(), {}, lingers

    def __call__(self, verb, *args, check=True):
        self.calls.append((verb, *args))
        if verb == "bootstrap":
            target = f"{args[0]}/{Path(args[1]).stem}"
            if target in self.loaded:
                raise SystemExit("launchctl bootstrap failed: Bootstrap failed: 5: Input/output error")
            self.loaded.add(target)
        elif verb == "bootout":
            self.lingering[args[0]] = self.lingers
            if not self.lingers:
                self.loaded.discard(args[0])
        elif verb == "print" and self.lingering.get(args[0]):
            self.lingering[args[0]] -= 1
            if not self.lingering[args[0]]:
                self.loaded.discard(args[0])
        return subprocess.CompletedProcess(args, 0 if args and args[0] in self.loaded else 113, "", "")


class Defaults:
    def __init__(self):
        self.values = {}

    def __call__(self, verb, domain, key, *value):
        if verb == "write":
            self.values[key] = value[0]
        elif verb == "delete":
            self.values.pop(key, None)
        found = key in self.values
        return subprocess.CompletedProcess(verb, 0 if found or verb != "read" else 1, self.values.get(key, ""), "")


@pytest.fixture
def defaults(monkeypatch):
    fake = Defaults()
    monkeypatch.setattr(agent, "_defaults", fake)
    return fake


@pytest.fixture
def launchd(tmp_path, monkeypatch, defaults):
    fake = Launchd(lingers=3)
    monkeypatch.setattr(agent, "AGENTS", tmp_path / "LaunchAgents")
    monkeypatch.setattr(agent, "STATE", tmp_path / "state")
    monkeypatch.setattr(agent, "_install_tool", lambda: tmp_path / "bin/rm-markup")
    monkeypatch.setattr(agent, "_launchctl", fake)
    monkeypatch.setattr(time, "sleep", lambda seconds: None)
    return fake


def test_install_registers_a_login_agent_that_restarts_and_reads_its_settings(tmp_path, launchd):
    agent.install(Config(prefix="mac1", label="com.example.rm-markup"))

    plist = plistlib.loads((tmp_path / "LaunchAgents/com.example.rm-markup.plist").read_bytes())
    assert plist["ProgramArguments"] == [str(tmp_path / "bin/rm-markup"), "run"]
    assert plist["RunAtLoad"] and plist["KeepAlive"]
    assert list(plist["EnvironmentVariables"]) == ["PATH"]
    assert f"gui/{os.getuid()}/com.example.rm-markup" in launchd.loaded
    assert (tmp_path / "state/label").read_text() == "com.example.rm-markup"


def test_an_agent_that_does_not_start_at_login_is_not_kept_alive_either(tmp_path, launchd):
    agent.install(Config(prefix="mac1", label="com.example.rm-markup", start_at_login=False))

    plist = plistlib.loads((tmp_path / "LaunchAgents/com.example.rm-markup.plist").read_bytes())
    assert not plist["RunAtLoad"] and not plist["KeepAlive"]


def test_install_refuses_without_a_prefix(launchd):
    with pytest.raises(SystemExit, match="no prefix"):
        agent.install(Config())


def test_status_lists_a_screenshot_that_was_never_sent(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(agent, "STATE", tmp_path)
    monkeypatch.setattr(config, "PATH", tmp_path / "config.json")
    monkeypatch.setattr(agent, "_launchctl", lambda *args, check=True: subprocess.CompletedProcess(args, 0, "pid = 7", ""))
    store = Store(tmp_path / "state.sqlite")
    store.save(Item(str(tmp_path / "waiting.png"), "digest"))
    store.save(Item(str(tmp_path / "sent.png"), "digest", sent_at=datetime(2026, 10, 21, tzinfo=timezone.utc)))

    agent.status()

    out = capsys.readouterr().out
    assert "waiting.png: sending to the tablet" in out
    assert f"settings: {tmp_path / 'config.json'}" in out


def test_status_reports_an_invalid_settings_file_instead_of_failing(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(agent, "STATE", tmp_path)
    monkeypatch.setattr(config, "PATH", tmp_path / "config.json")
    (tmp_path / "config.json").write_text("{")
    monkeypatch.setattr(agent, "_launchctl", lambda *args, check=True: subprocess.CompletedProcess(args, 0, "pid = 7", ""))

    agent.status()

    assert f"settings: {tmp_path / 'config.json'}: Expecting" in capsys.readouterr().out


def test_installing_under_a_new_label_unloads_the_old_agent(tmp_path, launchd):
    agent.install(Config(prefix="mac1", label="com.example.old"))

    agent.install(Config(prefix="mac1", label="com.example.new"))

    assert launchd.loaded == {f"gui/{os.getuid()}/com.example.new"}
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


def test_reinstalling_waits_for_launchd_to_unload_the_running_agent(launchd):
    agent.install(Config(prefix="mac1", label="com.example.rm-markup"))

    agent.install(Config(prefix="mac1", label="com.example.rm-markup"))

    assert launchd.loaded == {f"gui/{os.getuid()}/com.example.rm-markup"}


@pytest.mark.parametrize("before", [{}, {"name": "Shot"}])
def test_install_names_screenshots_after_the_prefix_and_uninstall_puts_the_name_back(
    launchd, defaults, monkeypatch, before
):
    defaults.values.update(before)
    monkeypatch.setattr(agent.subprocess, "run", lambda *args, **kwargs: subprocess.CompletedProcess(args, 0, "", ""))

    agent.install(Config(prefix="mac1", label="com.example.rm-markup"))
    agent.install(Config(prefix="mac1", label="com.example.rm-markup"))
    assert defaults.values["name"] == "mac1"

    agent.uninstall()
    assert defaults.values == before
