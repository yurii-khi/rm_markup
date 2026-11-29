import json
import re
import subprocess
import uuid
import zipfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from .config import Config

TIMEOUT_SECONDS = 300
LISTING_LINE = re.compile(r"^(\w{3}) +(\d{1,2}) (\d{4}) +(\d{2}:\d{2})  (.*)$")


class RmapiError(RuntimeError):
    pass


@dataclass(frozen=True)
class Cloud:
    config: Config

    def listing(self) -> dict[str, datetime]:
        """Each document's last change, to the minute."""
        return parse_listing(self._run("ls", "-l", f"/{self.config.tablet_folder}"))

    def modified(self, name: str) -> datetime:
        stat = json.loads(self._run("stat", self._remote(name)))
        return datetime.fromisoformat(stat["ModifiedClient"])

    def put(self, pdf: Path) -> None:
        """Uploads the page as a document that opens with the configured pen."""
        rmdoc = pdf.with_suffix(".rmdoc")
        document = uuid.uuid4()
        tool, color, size = self.config.pen.tool, self.config.pen.color, self.config.pen.size
        pen = {"LastTool": tool, "LastPen": tool, f"Last{tool}Color": color, f"Last{tool}Size": size}
        with zipfile.ZipFile(rmdoc, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr(f"{document}.content", json.dumps({"fileType": "pdf", "extraMetadata": pen}))
            archive.write(pdf, f"{document}.pdf")
        self._run("put", str(rmdoc), f"/{self.config.tablet_folder}")

    def get(self, name: str, into: Path) -> Path:
        into.mkdir(parents=True, exist_ok=True)
        self._run("get", self._remote(name), cwd=into)
        return into / f"{name}.rmdoc"

    def replace(self, rmdoc: Path, pdf: Path) -> None:
        """Swaps the document's PDF and drops its strokes."""
        baked = rmdoc.parent / "baked" / rmdoc.name
        baked.parent.mkdir(exist_ok=True)
        with zipfile.ZipFile(rmdoc) as source, zipfile.ZipFile(baked, "w", zipfile.ZIP_DEFLATED) as target:
            for entry in source.namelist():
                if entry.endswith(".pdf"):
                    target.write(pdf, entry)
                elif not entry.endswith(".rm"):
                    target.writestr(entry, source.read(entry))
        self._run("put", "--force", str(baked), f"/{self.config.tablet_folder}")

    def _remote(self, name: str) -> str:
        if "/" in name:
            raise ValueError(f"document name must not contain '/': {name!r}")
        return f"/{self.config.tablet_folder}/{name}"

    def _run(self, *args: str, cwd: Path | None = None) -> str:
        try:
            result = subprocess.run(
                [str(self.config.rmapi), *args],
                cwd=cwd,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=TIMEOUT_SECONDS,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            raise RmapiError(f"rmapi {args[0]}: {error}") from error
        if result.returncode != 0:
            raise RmapiError(f"rmapi {args[0]} failed: {result.stderr.strip() or result.stdout.strip()}")
        return result.stdout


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
