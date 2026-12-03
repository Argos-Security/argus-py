"""Starlette + Argos smoke test.

Run:  uvicorn app:app --port 18303
"""
import logging
import os
import json
from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.routing import Route
from starlette.responses import JSONResponse

from argos import create_client
from argos.middleware.starlette import StarletteMiddleware
from argos.middleware.base import MiddlewareConfig

logging.basicConfig(level=logging.INFO)

API_KEY = os.environ.get("ARGOS_API_KEY", "test-key")
BASE_URL = os.environ.get("ARGOS_BASE_URL", "http://127.0.0.1:19090")
ENV_ID = os.environ.get("ARGOS_ENVIRONMENT_ID", "11111111-1111-1111-1111-111111111111")

client = create_client(api_key=API_KEY, base_url=BASE_URL, environment_id=ENV_ID)
mw_config = MiddlewareConfig(mode="sync")

_todos = [
    {"id": 1, "text": "Learn Python", "completed": False},
    {"id": 2, "text": "Integrate Argos", "completed": True},
]
_next = [3]


async def root(request):
    return JSONResponse({"ok": True, "framework": "starlette"})


async def list_todos(request):
    return JSONResponse(_todos)


async def create_todo(request):
    body = await request.json()
    todo = {"id": _next[0], "text": body.get("text", ""), "completed": False}
    _next[0] += 1
    _todos.append(todo)
    return JSONResponse(todo)


routes = [
    Route("/", root),
    Route("/api/todos", list_todos, methods=["GET"]),
    Route("/api/todos", create_todo, methods=["POST"]),
]

app = Starlette(
    routes=routes,
    middleware=[Middleware(StarletteMiddleware, client=client, config=mw_config)],
)
