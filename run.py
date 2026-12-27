"""Entrypoint to launch the Rasa corporate credit platform server."""

from __future__ import annotations

import sys

from backend.config import load_settings
from backend.server import create_server


def main() -> int:
    settings = load_settings()
    server, _ = create_server(settings)
    print(f"Rasa Credit Platform listening on http://{settings.host}:{settings.port} (env={settings.env})")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down...")
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
