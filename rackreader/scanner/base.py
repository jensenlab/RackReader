"""What the web app needs from a scanner, whatever the OS."""
import json
import subprocess
import sys
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path


class ScannerError(Exception):
    """kind is one of: none, busy, timeout, unsupported, failed."""

    def __init__(self, kind: str, message: str):
        super().__init__(message)
        self.kind = kind
        self.message = message


@dataclass
class ScannerStatus:
    ready: bool
    name: str = ""
    kind: str = ""  # why not ready: none | busy | unsupported | failed
    detail: str = ""


class Scanner(ABC):
    @abstractmethod
    def status(self) -> ScannerStatus:
        """Whether a scan could start now. Must not scan."""

    @abstractmethod
    def scan(self, out_dir: Path, name: str, dpi: int, area: "tuple | None" = None) -> Path:
        """Scan the glass into ``out_dir`` and return the image path. Raises ScannerError."""


EXIT_KINDS = {3: "timeout", 4: "busy", 5: "none"}


def run_helper(cmd, timeout) -> list:
    """Run a helper that prints one JSON event per line (``error`` events carry ``kind`` and ``message``;
    exit codes 3/4/5 mean timeout/busy/none). Returns the events, or raises ScannerError."""
    try:
        # on Windows the service runs without a console, so keep the helper from flashing a window open
        flags = 0x08000000 if sys.platform == "win32" else 0  # CREATE_NO_WINDOW
        p = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, timeout=timeout, creationflags=flags)
    except subprocess.TimeoutExpired:
        raise ScannerError("timeout", "the scanner helper did not respond")
    except OSError as e:
        raise ScannerError("unsupported", f"cannot run the scanner helper: {e}")
    events, error = [], None
    for line in p.stdout.splitlines():
        try:
            e = json.loads(line)
        except ValueError:
            continue
        events.append(e)
        if e.get("event") == "error":
            error = e
    if p.returncode and error is None:
        error = {"kind": EXIT_KINDS.get(p.returncode, "failed"), "message": p.stderr.strip()[-300:] or f"helper exited {p.returncode}"}
    if error:
        kind = error.get("kind")
        raise ScannerError(kind if kind in ("none", "busy", "timeout") else "failed", error.get("message", "scan failed"))
    return events
