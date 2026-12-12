"""`python -m app` starts the API server."""

import uvicorn

from app.config import Settings
from app.main import create_app


def main() -> None:
    settings = Settings()
    uvicorn.run(create_app(settings), host=settings.host, port=settings.backend_port)


if __name__ == "__main__":
    main()
