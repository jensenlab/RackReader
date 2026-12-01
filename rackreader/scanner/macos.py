"""macOS: Apple's ImageCaptureCore through a small compiled Swift helper (native/macos_scan.swift)."""
import hashlib
import os
import subprocess
from pathlib import Path

from .base import Scanner, ScannerError, ScannerStatus, run_helper

SOURCE = Path(__file__).parent / "native" / "macos_scan.swift"


def _cache_dir() -> Path:
    d = Path(os.environ.get("RACKREADER_CACHE", Path.home() / "Library" / "Caches" / "rackreader"))
    d.mkdir(parents=True, exist_ok=True)
    return d


def helper_path() -> Path:
    """Compile the helper on first use; the binary name carries a hash of the source so edits rebuild it."""
    digest = hashlib.sha256(SOURCE.read_bytes()).hexdigest()[:10]
    exe = _cache_dir() / f"macos_scan-{digest}"
    if not exe.exists():
        r = subprocess.run(["swiftc", "-O", str(SOURCE), "-o", str(exe)], capture_output=True, text=True)
        if r.returncode:
            raise ScannerError("unsupported", "could not build the scanner helper (is Xcode's swiftc installed?): " + r.stderr[-300:])
    return exe


def _run(args, timeout):
    return run_helper([helper_path(), *args], timeout)


class MacScanner(Scanner):
    def status(self) -> ScannerStatus:
        try:
            events = _run(["probe"], timeout=30)
        except ScannerError as e:
            return ScannerStatus(False, kind=e.kind, detail=e.message)
        ready = next((e for e in events if e.get("event") == "ready"), {})
        return ScannerStatus(True, name=ready.get("name", "scanner"))

    def scan(self, out_dir, name, dpi, area=None):
        out_dir.mkdir(parents=True, exist_ok=True)
        args = ["scan", "--dpi", str(dpi), "--out", str(out_dir), "--name", name]
        if area:
            args += ["--area", ",".join(str(v) for v in area)]
        events = _run(args, timeout=300)
        saved = next((e["path"] for e in events if e.get("event") == "saved"), None)
        if not saved or not Path(saved).exists():
            raise ScannerError("failed", "the scanner finished but no image was produced")
        return Path(saved)
