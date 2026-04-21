#!/usr/bin/env python3
"""Flask test server with Jidar middleware (async mode)"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "src"))

from flask import Flask, jsonify, request
from argos import create_client
from argos.middleware.flask import FlaskMiddleware
from argos.middleware.base import MiddlewareConfig

JIDAR_API_KEY = os.environ.get("JIDAR_API_KEY", "argos_env_491b41bcc413856f9429c22e6371adea")
JIDAR_BASE_URL = os.environ.get("JIDAR_BASE_URL", "http://argos-api.tachynoix.net")
PORT = int(os.environ.get("PORT", "8001"))

argos_client = create_client(api_key=JIDAR_API_KEY, base_url=JIDAR_BASE_URL)
app = Flask(__name__)

# Use async mode to allow requests through
config = MiddlewareConfig(mode="async", include_headers=True, exclude_paths=["/health", "/static"])
FlaskMiddleware(app, argos_client, config)


@app.route("/")
def index():
    return jsonify({"message": "Flask with Jidar middleware", "ip": request.remote_addr})


@app.route("/health")
def health():
    return jsonify({"status": "ok"})


@app.route("/api/users")
def users():
    return jsonify({"users": [{"id": 1, "name": "Alice"}, {"id": 2, "name": "Bob"}]})


@app.route("/api/protected")
def protected():
    return jsonify({"message": "Protected endpoint", "data": "secret"})


if __name__ == "__main__":
    print(f"Starting Flask server on port {PORT}")
    app.run(host="0.0.0.0", port=PORT, debug=False, threaded=True)
