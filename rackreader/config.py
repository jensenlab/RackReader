"""Settings, read from the environment so the lab computer can be configured without code changes."""
import os
from dataclasses import dataclass, field
from pathlib import Path


def _env(name, default=None):
    v = os.environ.get(name)
    return v if v not in (None, "") else default


@dataclass
class Settings:
    data_dir: Path = field(default_factory=lambda: Path(_env("RACKREADER_DATA", Path.home() / "RackReaderData")).expanduser().resolve())
    scanner: str = field(default_factory=lambda: _env("RACKREADER_SCANNER", "auto"))  # auto | macos | windows | mock
    mock_images: str = field(default_factory=lambda: _env("RACKREADER_MOCK_IMAGES", "testImages"))
    scan_dpi: int = field(default_factory=lambda: int(_env("RACKREADER_DPI", "300")))
    # inches x,y,w,h of the rack holder on the glass; empty scans the whole bed
    scan_area: str = field(default_factory=lambda: _env("RACKREADER_SCAN_AREA", ""))
    # a sleeping scanner may need to be asked more than once: tries per scan, and seconds between them
    wake_attempts: int = field(default_factory=lambda: int(_env("RACKREADER_WAKE_ATTEMPTS", "3")))
    wake_pause: float = field(default_factory=lambda: float(_env("RACKREADER_WAKE_PAUSE", "4")))
    host: str = field(default_factory=lambda: _env("RACKREADER_HOST", "127.0.0.1"))
    port: int = field(default_factory=lambda: int(_env("RACKREADER_PORT", "8000")))
    inventory_url: str = field(default_factory=lambda: _env("CHESSINV_URL", ""))  # e.g. http://labpc:8080
    inventory_token: str = field(default_factory=lambda: _env("CHESSINV_TOKEN", ""))
    frontend_dir: Path = field(default_factory=lambda: Path(_env("RACKREADER_FRONTEND",
                               str(Path(__file__).resolve().parent.parent / "frontend" / "dist"))))
    # browser origins allowed to call the API (the GitHub Pages site); localhost is always allowed
    origins: str = field(default_factory=lambda: _env("RACKREADER_ORIGINS", "https://jensenlab.github.io"))
