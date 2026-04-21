#!/usr/bin/env python3
"""
Flask test server with Jidar middleware
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from flask import Flask, jsonify, request
from argos import create_client
from argos.middleware.flask import FlaskMiddleware
from argos.middleware.base import MiddlewareConfig

# Configuration
JIDAR_API_KEY = os.environ.get("JIDAR_API_KEY", "argos_env_491b41bcc413856f9429c22e6371adea")
JIDAR_BASE_URL = os.environ.get("JIDAR_BASE_URL", "http://argos-api.tachynoix.net")
PORT = int(os.environ.get("PORT", "8001"))

# Create Jidar client
argos_client = create_client(
    api_key=JIDAR_API_KEY,
    base_url=JIDAR_BASE_URL,
)

# Create Flask app
app = Flask(__name__)

# Add Jidar middleware using before_request
app.config["JIDAR_CLIENT"] = argos_client
app.config["JIDAR_CONFIG"] = MiddlewareConfig(
    mode="sync",
    include_headers=True,
    exclude_paths=["/health", "/static"],
)


@app.before_request
def argos_middleware():
    from argos.middleware.flask import FlaskMiddleware

    # Actually apply the middleware logic directly here
    from argos.middleware.base import MiddlewareConfig

    config = app.config.get("JIDAR_CONFIG", MiddlewareConfig())
    client = app.config.get("JIDAR_CLIENT")

    # Skip excluded paths
    if request.path.startswith(tuple(config.exclude_paths)):
        return None

    # Build payload
    payload = {
        "event_type": request.method.lower(),
        "path": request.path,
        "query": request.query_string.decode(),
        "user_id": request.headers.get("X-User-ID", "anonymous"),
        "ip_address": request.remote_addr,
        "user_agent": request.headers.get("User-Agent", ""),
    }

    if config.include_headers:
        payload["headers"] = dict(request.headers)

    # Ingest to Jidar
    try:
        event = client.ingest(payload, {"externalID": payload.get("user_id", "anonymous")})

        if event.signal == "BLOCK":
            return jsonify(
                {"error": "blocked", "reason": f"anomaly_score={event.anomaly_score}"}
            ), 403
    except Exception as e:
        pass  # Allow through on errors

    return None


@app.after_request
def add_argos_headers(response):
    response.headers["X-Jidar-Verdict"] = "allow"
    response.headers["X-Jidar-Reason"] = "processed"
    return response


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


@app.route("/test")
def test():
    return jsonify({"message": "Test endpoint"})


if __name__ == "__main__":
    print("=" * 50)
    print("Flask Test Server with Jidar Middleware")
    print(f"Port: {PORT}")
    print(f"Jidar: {JIDAR_BASE_URL}")
    print("Endpoints:")
    print("  GET /health      - Health (excluded)")
    print("  GET /             - Root")
    print("  GET /api/users   - Users list")
    print("  GET /api/protected - Protected")
    print("  GET /test        - Test")
    print("=" * 50)
    app.run(host="0.0.0.0", port=PORT, debug=False)
