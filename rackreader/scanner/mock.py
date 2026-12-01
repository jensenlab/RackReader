"""A scanner that replays images from a folder, for development, demos and tests."""
import itertools
import shutil
import time
from pathlib import Path

from .base import Scanner, ScannerError, ScannerStatus

SUFFIXES = {".png", ".jpg", ".jpeg", ".tif", ".tiff"}


class MockScanner(Scanner):
    def __init__(self, folder, delay: float = 1.5):
        self.folder = Path(folder)
        self.delay = delay
        self._cycle = None

    def _images(self):
        return sorted(p for p in self.folder.glob("*") if p.suffix.lower() in SUFFIXES)

    def status(self):
        n = len(self._images())
        return ScannerStatus(n > 0, name=f"mock scanner ({n} images)", kind="" if n else "none",
                             detail="" if n else f"no images in {self.folder}")

    def scan(self, out_dir, name, dpi, area=None):
        images = self._images()
        if not images:
            raise ScannerError("none", f"no images in {self.folder}")
        self._cycle = self._cycle or itertools.cycle(images)
        src = next(self._cycle)
        time.sleep(self.delay)
        out_dir.mkdir(parents=True, exist_ok=True)
        dst = out_dir / f"{name}{src.suffix}"
        shutil.copyfile(src, dst)
        return dst
