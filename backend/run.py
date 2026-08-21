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
    # Render (and most PaaS hosts) assign a dynamic port via $PORT and
    # route external traffic to it -- FLASK_PORT stays as the local-dev
    # override so an existing .env with FLASK_PORT set keeps working.
    port = int(os.environ.get("PORT") or os.environ.get("FLASK_PORT", "5000"))
    # 0.0.0.0, not 127.0.0.1: a host container only forwards traffic to a
    # process listening on all interfaces, not just loopback. Harmless for
    # local dev too -- it just also accepts connections from other devices
    # on your network, not only the current machine.
    app.run(host="0.0.0.0", port=port, debug=debug)
