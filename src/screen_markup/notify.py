import logging
import shlex
import subprocess
from pathlib import Path

log = logging.getLogger(__name__)

TITLE = "Screen markup"


def send(message: str, open_path: Path | None = None) -> None:
    """terminal-notifier can open the file on click; osascript still works when its notifications are off."""
    clickable = ["terminal-notifier", "-title", TITLE, "-message", message, "-group", "screen-markup"]
    if open_path:
        clickable += ["-execute", f"open {shlex.quote(str(open_path))}"]
    plain = ["osascript", "-e", f"display notification {_quoted(message)} with title {_quoted(TITLE)}"]
    for command in (clickable, plain):
        try:
            subprocess.run(command, capture_output=True, timeout=10, check=True)
            return
        except (OSError, subprocess.SubprocessError) as error:
            log.info("%s could not notify: %s", command[0], error)
    log.warning("no notification shown: %s", message)


def _quoted(text: str) -> str:
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'
