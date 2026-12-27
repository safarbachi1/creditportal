"""Vercel Python serverless entrypoint wrapping the Rasa HTTP request handler."""

from __future__ import annotations

import mimetypes
import os
import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

mimetypes.add_type("font/woff2", ".woff2")
mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("text/css", ".css")

os.environ.setdefault("RASA_ENV", "development")
if os.environ.get("VERCEL"):
    os.environ.setdefault("RASA_DB_PATH", "/tmp/rasa_credit.db")

from backend.config import load_settings  # noqa: E402
from backend.server import RasaApplication, make_handler  # noqa: E402

_settings = load_settings()
_app = RasaApplication(_settings)
_BaseHandler = make_handler(_app)


class handler(_BaseHandler, BaseHTTPRequestHandler):
    pass
