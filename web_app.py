"""
RAG Master 1 -- Web application entry point.

Usage:
    python web_app.py
"""

import logging
import os

from core.constants import FLASK_HOST, FLASK_PORT
from api import create_app

# Configure root logger
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)

app = create_app()

if __name__ == "__main__":
    debug = os.getenv("FLASK_DEBUG", "0").lower() in ("1", "true", "yes")
    host = os.getenv("FLASK_HOST") or FLASK_HOST
    separator = "=" * 55
    print(separator)
    print("  RAG Master 1 - Interface Web")
    print(f"  http://localhost:{FLASK_PORT}")
    if host not in ("127.0.0.1", "localhost", "::1"):
        print(f"  ATTENTION : ouvert au réseau ({host}), sans authentification")
    if debug:
        print("  WARNING: Debug mode is ON — do not use in production")
    print(separator)
    app.run(debug=debug, host=host, port=FLASK_PORT)
