"""
Jidar Test App - FastAPI with Jidar SDK Middleware

This is a test application that demonstrates how to integrate the jidar-py SDK
as middleware over FastAPI endpoints.

Requirements:
    - Jidar backend running on http://localhost:7656
    - An API key from the Jidar environment

Usage:
    1. Start the Jidar backend: docker-compose up
    2. Get an API key from the Jidar dashboard or create one
    3. Update JIDAR_API_KEY below
    4. Run: python test_app.py
"""

import os
import sys
from contextlib import asynccontextmanager
from typing import Any, AsyncGenerator

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
import uvicorn

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from jidar import create_client
from jidar.middleware.fastapi import FastAPIMiddleware
from jidar.middleware.base import MiddlewareConfig


JIDAR_API_KEY = os.environ.get(
    "JIDAR_API_KEY", "jidar_env_d9b611b55cffeef00ec43c02d8134ed41f5c29d17996b9080659a7e3f8751071"
)
JIDAR_BASE_URL = os.environ.get("JIDAR_BASE_URL", "http://localhost:7656")
APP_HOST = os.environ.get("APP_HOST", "0.0.0.0")
APP_PORT = int(os.environ.get("APP_PORT", "8000"))


jidar_client = create_client(
    api_key=JIDAR_API_KEY,
    base_url=JIDAR_BASE_URL,
    max_retries=3,
    retry_jitter=True,
)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[Any, None]:
    print(f"Connecting to Jidar at {JIDAR_BASE_URL}...")
    try:
        health = jidar_client.health_check()
        print(f"Jidar backend connected: {health}")
    except Exception as e:
        print(f"Warning: Could not connect to Jidar backend: {e}")
        print("Middleware will operate in degraded mode")
    yield
    print("Shutting down...")
    jidar_client.close()


app = FastAPI(
    title="Jidar Test App",
    description="FastAPI app with Jidar security middleware",
    version="1.0.0",
    lifespan=lifespan,
)


app.add_middleware(
    FastAPIMiddleware,
    client=jidar_client,
    config=MiddlewareConfig(
        mode="sync",
        include_headers=True,
        exclude_paths=["/health", "/docs", "/openapi.json", "/jidar-status"],
    ),
)


@app.get("/")
async def root() -> JSONResponse:
    return JSONResponse({"message": "Jidar Test App is running!"})


@app.get("/health")
async def health() -> JSONResponse:
    return JSONResponse({"status": "ok"})


@app.get("/jidar-status")
async def jidar_status() -> JSONResponse:
    try:
        health = jidar_client.health_check()

        test_event = jidar_client.ingest(
            payload={"event_type": "health_check", "status": "success"},
            metadata={"source": "test-app"},
        )

        decision = jidar_client.get_decision(test_event.id)

        return JSONResponse(
            {
                "status": "connected",
                "backend_health": health,
                "test_event": {
                    "id": test_event.id,
                    "decision": decision.verdict,
                    "reason": decision.reason,
                },
            }
        )
    except Exception as e:
        return JSONResponse(
            {
                "status": "error",
                "error": str(e),
            }
        )


@app.get("/api/users")
async def list_users() -> JSONResponse:
    return JSONResponse(
        {
            "users": [
                {"id": 1, "name": "Alice", "email": "alice@example.com"},
                {"id": 2, "name": "Bob", "email": "bob@example.com"},
            ]
        }
    )


@app.get("/api/users/{user_id}")
async def get_user(user_id: int) -> JSONResponse:
    return JSONResponse(
        {
            "id": user_id,
            "name": f"User {user_id}",
            "email": f"user{user_id}@example.com",
        }
    )


@app.post("/api/users")
async def create_user(request: Request) -> JSONResponse:
    body = await request.json()
    return JSONResponse(
        {
            "message": "User created",
            "user": body,
        },
        status_code=201,
    )


@app.get("/api/protected")
async def protected_endpoint() -> JSONResponse:
    return JSONResponse(
        {
            "message": "This is a protected endpoint",
            "data": {"secret": "sensitive information"},
        }
    )


@app.post("/api/login")
async def login(request: Request) -> JSONResponse:
    body = await request.json()
    username = body.get("username", "")
    password = body.get("password", "")

    if username == "admin" and password == "admin":
        return JSONResponse(
            {
                "success": True,
                "token": "fake-jwt-token",
                "user": {"username": "admin", "role": "admin"},
            }
        )

    return JSONResponse(
        {
            "success": False,
            "error": "Invalid credentials",
        },
        status_code=401,
    )


@app.post("/api/payment")
async def payment(request: Request) -> JSONResponse:
    body = await request.json()
    amount = body.get("amount", 0)

    return JSONResponse(
        {
            "success": True,
            "transaction_id": "txn_123456",
            "amount": amount,
        }
    )


@app.get("/api/admin/dashboard")
async def admin_dashboard() -> JSONResponse:
    return JSONResponse(
        {
            "stats": {
                "total_users": 1234,
                "total_revenue": 56789,
            },
        }
    )


@app.get("/api/admin/settings")
async def admin_settings() -> JSONResponse:
    return JSONResponse(
        {
            "settings": {
                "theme": "dark",
                "notifications": True,
            },
        }
    )


if __name__ == "__main__":
    print("=" * 60)
    print("Jidar Test App")
    print("=" * 60)
    print(f"Jidar API: {JIDAR_BASE_URL}")
    print(f"API Key: {JIDAR_API_KEY[:20]}...")
    print(f"Server: http://{APP_HOST}:{APP_PORT}")
    print()
    print("Endpoints:")
    print("  GET  /                 - Root")
    print("  GET  /health           - Health check")
    print("  GET  /jidar-status     - Jidar connection status")
    print("  GET  /api/users        - List users")
    print("  GET  /api/users/:id    - Get user")
    print("  POST /api/users        - Create user")
    print("  GET  /api/protected    - Protected endpoint")
    print("  POST /api/login        - Login (test: admin/admin)")
    print("  POST /api/payment      - Payment endpoint")
    print("  GET  /api/admin/dashboard - Admin dashboard")
    print("  GET  /api/admin/settings   - Admin settings")
    print()
    print("Note: All /api/* endpoints go through Jidar middleware")
    print("=" * 60)

    uvicorn.run(app, host=APP_HOST, port=APP_PORT)
