"""python -m rackreader  (serves the API and, if built, the web app)"""
import uvicorn

from .api import create_app
from .config import Settings

settings = Settings()
if __name__ == "__main__":
    uvicorn.run(create_app(settings), host=settings.host, port=settings.port)
