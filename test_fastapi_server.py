#!/usr/bin/env python3
"""FastAPI test server with Jidar middleware"""

import os
import sys
from contextlib import asynccontextmanager

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "src"))

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from argos import create_client
from argos.middleware.fastapi import FastAPIMiddleware
from argos.middleware.base import MiddlewareConfig
from fastapi.testclient import TestClient

JIDAR_API_KEY = os.environ.get("JIDAR_API_KEY", "argos_env_491b41bcc413856f9429c22e6371adea")
JIDAR_BASE_URL = os.environ.get("JIDAR_BASE_URL", "http://argos-api.tachynoix.net")
PORT = int(os.environ.get("PORT", "8002"))

argos_client = create_client(api_key=JIDAR_API_KEY, base_url=JIDAR_BASE_URL)
app = FastAPI(title="Test API")

config = MiddlewareConfig(mode="async", include_headers=True, exclude_paths=["/health", "/static"])
app.add_middleware(FastAPIMiddleware, client=argos_client, config=config)


@app.get("/")
async def root(request: Request):
    return {"message": "FastAPI with Jidar middleware", "ip": request.client.host}


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/api/users")
async def users():
    return {"users": [{"id": 1, "name": "Alice"}, {"id": 2, "name": "Bob"}]}


@app.get("/api/protected")
async def protected():
    return {"message": "Protected endpoint", "data": "secret"}


if __name__ == "__main__":
    import uvicorn

    print(f"Starting FastAPI server on port {PORT}")
    uvicorn.run(app, host="0.0.0.0", port=PORT)
