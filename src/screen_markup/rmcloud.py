import os
import subprocess
from pathlib import Path

RMAPI = os.environ.get("SCREEN_MARKUP_RMAPI", str(Path.home() / ".local/bin/rmapi"))
FOLDER = "screenshots"


class RmapiError(RuntimeError):
    pass


def _run(*args: str, cwd: Path | None = None) -> str:
    result = subprocess.run(
        [RMAPI, *args], cwd=cwd, capture_output=True, text=True, timeout=300
    )
    if result.returncode != 0:
        raise RmapiError(f"rmapi {args[0]} failed: {result.stderr.strip() or result.stdout.strip()}")
    return result.stdout


def _remote(name: str) -> str:
    if "/" in name:
        raise ValueError(f"document name must not contain '/': {name!r}")
    return f"/{FOLDER}/{name}"


def put(pdf: Path) -> None:
    _run("put", str(pdf), f"/{FOLDER}")


def get(name: str, into: Path) -> Path:
    into.mkdir(parents=True, exist_ok=True)
    _run("get", _remote(name), cwd=into)
    return into / f"{name}.rmdoc"
