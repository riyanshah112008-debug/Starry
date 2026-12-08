"""ASGI production entrypoint for the Python runtime."""

from __future__ import annotations

import uvicorn

from starry_py.config import Settings


def main() -> None:
    settings = Settings.from_env()
    uvicorn.run(
        "starry_py.app:app",
        host=settings.bind_host,
        port=settings.port,
        proxy_headers=False,
        log_level="info",
    )


if __name__ == "__main__":
    main()
