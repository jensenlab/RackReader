import sys

from ..config import Settings
from .base import Scanner, ScannerError, ScannerStatus  # noqa: F401


def get_scanner(settings: Settings) -> Scanner:
    kind = settings.scanner
    if kind == "auto":
        kind = {"darwin": "macos", "win32": "windows"}.get(sys.platform, "unsupported")
    if kind == "macos":
        from .macos import MacScanner
        return MacScanner()
    if kind == "mock":
        from .mock import MockScanner
        return MockScanner(settings.mock_images)
    from .windows import WindowsScanner
    return WindowsScanner()
