"""What the web app needs from a scanner, whatever the OS."""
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
