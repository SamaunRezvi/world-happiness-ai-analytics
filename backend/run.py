"""Dev server entry point for the dashboard API.

Usage (from backend/):
    python run.py
"""

from __future__ import annotations

import os

from api.app import create_app

app = create_app()

if __name__ == "__main__":
    debug = os.environ.get("FLASK_DEBUG", "false").strip().lower() == "true"
    port = int(os.environ.get("FLASK_PORT", "5000"))
    app.run(host="127.0.0.1", port=port, debug=debug)
