"""Windows: WIA (built into Windows) through a PowerShell helper (native/windows_scan.ps1).

Written without a Windows machine to test on: the command line and event parsing are covered by tests
with a stand-in helper, but the WIA calls themselves have not run against a real scanner.
"""
import time
from pathlib import Path

from .base import Scanner, ScannerError, ScannerStatus, run_helper

SCRIPT = Path(__file__).parent / "native" / "windows_scan.ps1"


def _cmd(*args):
    return ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", SCRIPT, *args]


class WindowsScanner(Scanner):
    CACHE = 8  # seconds: the web app asks every few seconds and starting PowerShell each time is slow

    def __init__(self):
        self._seen = None  # (time, status)

    def status(self) -> ScannerStatus:
        if self._seen and time.monotonic() - self._seen[0] < self.CACHE:
            return self._seen[1]
        st = self._probe()
        self._seen = (time.monotonic(), st)
        return st

    def _probe(self) -> ScannerStatus:
        try:
            events = run_helper(_cmd("probe"), timeout=30)
        except ScannerError as e:
            return ScannerStatus(False, kind=e.kind, detail=e.message)
        ready = next((e for e in events if e.get("event") == "ready"), {})
        return ScannerStatus(True, name=ready.get("name", "scanner"))

    def scan(self, out_dir, name, dpi, area=None):
        self._seen = None
        out_dir.mkdir(parents=True, exist_ok=True)
        out = out_dir / f"{name}.png"
        args = ["scan", "-Dpi", str(dpi), "-Out", str(out)]
        if area:
            args += ["-Area", ",".join(str(v) for v in area)]
        events = run_helper(_cmd(*args), timeout=300)
        saved = next((e["path"] for e in events if e.get("event") == "saved"), None)
        if not saved or not Path(saved).exists():
            raise ScannerError("failed", "the scanner finished but no image was produced")
        return Path(saved)
