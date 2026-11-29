import json
import os
import plistlib
import re
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

from . import config as settings
from .config import Config
from .service import LOG, STATE
from .store import Item, Store

EPOCH = datetime.fromtimestamp(0, timezone.utc)
AGENTS = Path.home() / "Library/LaunchAgents"
SOURCE = Path(__file__).resolve().parents[2]
UNLOAD_SECONDS = 10
SCREENCAPTURE = "com.apple.screencapture"


def install(config: Config) -> None:
    if config.prefix is None:
        raise SystemExit("no prefix is set: run rm-markup install --prefix <name>")
    label = config.label
    binary = _install_tool()
    _name_screenshots(config.prefix)
    previous = _label()
    if previous != label:
        _unload(previous)
        (AGENTS / f"{previous}.plist").unlink(missing_ok=True)
    plist = AGENTS / f"{label}.plist"
    AGENTS.mkdir(parents=True, exist_ok=True)
    plist.write_bytes(
        plistlib.dumps(
            {
                "Label": label,
                "ProgramArguments": [str(binary), "run"],
                "RunAtLoad": config.start_at_login,
                "KeepAlive": config.start_at_login,
                "ThrottleInterval": 30,
                "EnvironmentVariables": {"PATH": "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"},
                "StandardOutPath": str(LOG.with_suffix(".launchd.log")),
                "StandardErrorPath": str(LOG.with_suffix(".launchd.log")),
            }
        )
    )
    (STATE / "label").write_text(label)
    _unload(label)
    _launchctl("bootstrap", _domain(), str(plist))
    if config.start_at_login:
        print(f"installed {label}; it starts at login and restarts if it stops")
    else:
        print(f"installed {label}; start it with launchctl kickstart {_domain()}/{label}")


def uninstall() -> None:
    label = _label()
    _launchctl("bootout", f"{_domain()}/{label}", check=False)
    (AGENTS / f"{label}.plist").unlink(missing_ok=True)
    (STATE / "label").unlink(missing_ok=True)
    _restore_screenshot_name()
    tool = subprocess.run(["uv", "tool", "uninstall", "rm-markup"], capture_output=True, text=True)
    if tool.returncode != 0:
        raise SystemExit(f"unloaded {label}, but uv tool uninstall failed: {tool.stderr.strip()}")
    print(f"uninstalled {label}; screenshots, their marked-up versions and the state in {STATE} stay")


def status() -> None:
    label = _label()
    agent = _launchctl("print", f"{_domain()}/{label}", check=False)
    pid = re.search(r"\bpid = (\d+)", agent.stdout)
    print(f"{label}: " + (f"running (pid {pid[1]})" if pid else "not running" if agent.returncode == 0 else "not installed"))
    try:
        settings.load()
        print(f"settings: {settings.PATH}")
    except settings.Invalid as error:
        print(f"settings: {error}")
    database = STATE / "state.sqlite"
    if not database.exists():
        return
    items = sorted(Store(database).items(), key=lambda item: item.seen_at or item.sent_at or EPOCH)
    active = [item for item in items if not item.gone]
    print(f"{len(active)} screenshots tracked, {len(items) - len(active)} deleted on the tablet")
    for item in active[-20:]:
        print(f"  {Path(item.path).name}: {_stage(item)}")


def _stage(item: Item) -> str:
    if item.retry_at:
        return f"failed {item.failures}×, retrying at {item.retry_at.astimezone():%H:%M}"
    if item.baseline is None:
        return "sending to the tablet"
    if item.staged:
        return "marked up, swapping in"
    if item.seen != item.baseline:
        return "drawn on, waiting for it to settle"
    return "on the tablet"


def _install_tool() -> Path:
    if (SOURCE / "pyproject.toml").exists():
        subprocess.run(["uv", "tool", "install", "--force", "--reinstall", str(SOURCE)], check=True)
    bin_dir = subprocess.run(["uv", "tool", "dir", "--bin"], capture_output=True, text=True, check=True).stdout.strip()
    binary = Path(bin_dir) / "rm-markup"
    if not binary.exists():
        raise SystemExit(f"no rm-markup at {binary}; run this from the source checkout")
    return binary


def _unload(label: str) -> None:
    """launchd finishes a bootout after the command returns; a bootstrap before then fails with EIO."""
    target = f"{_domain()}/{label}"
    _launchctl("bootout", target, check=False)
    deadline = time.monotonic() + UNLOAD_SECONDS
    while _launchctl("print", target, check=False).returncode == 0:
        if time.monotonic() > deadline:
            raise SystemExit(f"{label} is still loaded {UNLOAD_SECONDS} s after launchctl bootout")
        time.sleep(0.2)


def _name_screenshots(prefix: str) -> None:
    STATE.mkdir(parents=True, exist_ok=True)
    original = STATE / "screenshot-name.json"
    if not original.exists():
        before = _defaults("read", SCREENCAPTURE, "name")
        original.write_text(json.dumps(before.stdout.strip() if before.returncode == 0 else None))
    _defaults("write", SCREENCAPTURE, "name", prefix)


def _restore_screenshot_name() -> None:
    original = STATE / "screenshot-name.json"
    if not original.exists():
        return
    name = json.loads(original.read_text())
    if name is None:
        _defaults("delete", SCREENCAPTURE, "name")
    else:
        _defaults("write", SCREENCAPTURE, "name", name)
    original.unlink()


def _defaults(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["defaults", *args], capture_output=True, text=True)


def _label() -> str:
    path = STATE / "label"
    return path.read_text().strip() if path.exists() else Config().label


def _domain() -> str:
    return f"gui/{os.getuid()}"


def _launchctl(*args: str, check: bool = True) -> subprocess.CompletedProcess:
    result = subprocess.run(["launchctl", *args], capture_output=True, text=True)
    if check and result.returncode != 0:
        raise SystemExit(f"launchctl {args[0]} failed: {result.stderr.strip()}")
    return result
