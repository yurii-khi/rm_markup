import logging
import subprocess
from pathlib import Path

log = logging.getLogger(__name__)

TITLE = "Screen markup"
TERMINAL_NOTIFIER = "/opt/homebrew/bin/terminal-notifier"


def send(message: str, open_path: Path | None = None) -> None:
    """terminal-notifier can open the file on click; osascript still works when its notifications are off."""
    clickable = [TERMINAL_NOTIFIER, "-title", TITLE, "-message", message, "-group", "screen-markup"]
    if open_path:
        clickable += ["-execute", f"open {_shell_quoted(open_path)}"]
    plain = ["osascript", "-e", f"display notification {_quoted(message)} with title {_quoted(TITLE)}"]
    for command in (clickable, plain):
        try:
            subprocess.run(command, capture_output=True, timeout=10, check=True)
            return
        except (OSError, subprocess.SubprocessError) as error:
            log.info("%s could not notify: %s", Path(command[0]).name, error)
    log.warning("no notification shown: %s", message)


def _shell_quoted(path: Path) -> str:
    return "'" + str(path).replace("'", "'\\''") + "'"


def _quoted(text: str) -> str:
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'
