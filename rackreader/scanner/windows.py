"""Windows: not built. The interface is the same as macOS; a WIA implementation goes here."""
from .base import Scanner, ScannerError, ScannerStatus


class WindowsScanner(Scanner):
    def status(self):
        return ScannerStatus(False, kind="unsupported", detail="Windows scanner control (WIA) is not implemented yet; use image upload")

    def scan(self, out_dir, name, dpi, area=None):
        raise ScannerError("unsupported", "Windows scanner control (WIA) is not implemented yet")
