import json
import os
import re
import subprocess
import uuid
import zipfile
from datetime import datetime
from pathlib import Path

RMAPI = os.environ.get("SCREEN_MARKUP_RMAPI", str(Path.home() / ".local/bin/rmapi"))
FOLDER = "screenshots"
TIMEOUT_SECONDS = 300
PEN = {
    "LastTool": "Finelinerv2",
    "LastPen": "Finelinerv2",
    "LastFinelinerv2Color": "Red",
    "LastFinelinerv2Size": "1",
}
LISTING_LINE = re.compile(r"^(\w{3}) +(\d{1,2}) (\d{4}) +(\d{2}:\d{2})  (.*)$")


class RmapiError(RuntimeError):
    pass


def _run(*args: str, cwd: Path | None = None) -> str:
    try:
        result = subprocess.run(
            [RMAPI, *args], cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=TIMEOUT_SECONDS
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise RmapiError(f"rmapi {args[0]}: {error}") from error
    if result.returncode != 0:
        raise RmapiError(f"rmapi {args[0]} failed: {result.stderr.strip() or result.stdout.strip()}")
    return result.stdout


def _remote(name: str) -> str:
    if "/" in name:
        raise ValueError(f"document name must not contain '/': {name!r}")
    return f"/{FOLDER}/{name}"


def listing() -> dict[str, datetime]:
    """Each document's last change, to the minute."""
    return parse_listing(_run("ls", "-l", f"/{FOLDER}"))


def parse_listing(output: str) -> dict[str, datetime]:
    """An unrecognised line means rmapi changed its format; reading it as an empty folder would drop every document."""
    documents = {}
    for line in filter(None, output.splitlines()):
        match = LISTING_LINE.match(line)
        if not match:
            raise RmapiError(f"unexpected rmapi ls line: {line!r}")
        if not match[5].endswith("/"):
            stamp = datetime.strptime(" ".join(match.groups()[:4]), "%b %d %Y %H:%M")
            documents[match[5]] = stamp.astimezone()
    return documents


def modified(name: str) -> datetime:
    stat = json.loads(_run("stat", _remote(name)))
    return datetime.fromisoformat(stat["ModifiedClient"])


def put(pdf: Path) -> None:
    """Uploads the page as a document that opens with the red fine liner."""
    rmdoc = pdf.with_suffix(".rmdoc")
    document = uuid.uuid4()
    with zipfile.ZipFile(rmdoc, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(f"{document}.content", json.dumps({"fileType": "pdf", "extraMetadata": PEN}))
        archive.write(pdf, f"{document}.pdf")
    _run("put", str(rmdoc), f"/{FOLDER}")


def get(name: str, into: Path) -> Path:
    into.mkdir(parents=True, exist_ok=True)
    _run("get", _remote(name), cwd=into)
    return into / f"{name}.rmdoc"


def replace(rmdoc: Path, pdf: Path) -> None:
    """Swaps the document's PDF and drops its strokes."""
    baked = rmdoc.parent / "baked" / rmdoc.name
    baked.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(rmdoc) as source, zipfile.ZipFile(baked, "w", zipfile.ZIP_DEFLATED) as target:
        for entry in source.namelist():
            if entry.endswith(".pdf"):
                target.write(pdf, entry)
            elif not entry.endswith(".rm"):
                target.writestr(entry, source.read(entry))
    _run("put", "--force", str(baked), f"/{FOLDER}")
