"""python -m rackreader  (serves the API and, if built, the web app)"""
import sys

import uvicorn

from .api import create_app
from .config import Settings

settings = Settings()


def ensure_streams(data_dir):
    """pythonw.exe (how the Windows logon task starts the service) has no stdout/stderr, which breaks uvicorn's logging.
    Point them at service.log in the data folder, like the macOS launch agent does."""
    if sys.stdout is None or sys.stderr is None:
        data_dir.mkdir(parents=True, exist_ok=True)
        log = open(data_dir / "service.log", "a", buffering=1, encoding="utf-8")
        sys.stdout = sys.stdout or log
        sys.stderr = sys.stderr or log


if __name__ == "__main__":
    ensure_streams(settings.data_dir)
    uvicorn.run(create_app(settings), host=settings.host, port=settings.port)
